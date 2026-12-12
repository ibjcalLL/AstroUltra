"""Tests for cloud-backed Destini chat, shared knowledge and FAQ moderation."""
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import destini_cloud


class DestiniCloudTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "DESTINI_DB_PATH": os.path.join(self.temp.name, "destini.db"),
            "DESTINI_LLM_API_KEY": "test-provider-key",
            "DESTINI_LLM_MODEL": "test-model",
        })
        self.env.start()
        destini_cloud.init_destini_cloud_db()
        self.customer_router = destini_cloud.create_destini_customer_router(
            lambda token: ("hashed-token", {"customer_id": 7})
        )
        self.admin_router = destini_cloud.create_destini_admin_router(lambda token: None)
        self.chat = next(r.endpoint for r in self.customer_router.routes if r.path == "/destini/chat")
        self.conversations = next(r.endpoint for r in self.customer_router.routes if r.path == "/destini/conversations")
        self.export = next(r.endpoint for r in self.customer_router.routes if r.path == "/destini/export")
        self.conversation = next(r.endpoint for r in self.customer_router.routes if r.path == "/destini/conversations/{conversation_id}")
        self.delete_conversation = next(r.endpoint for r in self.customer_router.routes if r.path.endswith("/{conversation_id}") and r.methods == {"DELETE"})
        self.pending = next(r.endpoint for r in self.admin_router.routes if r.path == "/admin/destini/pending")
        self.review = next(r.endpoint for r in self.admin_router.routes if r.path.endswith("/review"))
        self.audit = next(r.endpoint for r in self.admin_router.routes if r.path == "/admin/destini/audit")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_shared_cloud_database_seeds_all_curated_faqs(self):
        with destini_cloud._db() as db:
            count = db.execute("SELECT COUNT(*) FROM destini_faq WHERE source='curated'").fetchone()[0]
        self.assertEqual(count, 200)

    def test_premium_gate_blocks_destini_chat_before_provider_call(self):
        def deny_premium(customer_id):
            self.assertEqual(customer_id, 7)
            raise HTTPException(status_code=403, detail="Premium required.")
        router = destini_cloud.create_destini_customer_router(
            lambda token: ("hashed-token", {"customer_id": 7}),
            require_premium=deny_premium,
        )
        endpoint = next(r.endpoint for r in router.routes if r.path == "/destini/chat")
        with patch.object(destini_cloud, "_call_llm") as provider:
            with self.assertRaises(HTTPException) as raised:
                endpoint(destini_cloud.ChatRequest(message="Premium feature"), "Bearer customer")
        self.assertEqual(raised.exception.status_code, 403)
        provider.assert_not_called()

    def test_customer_chat_is_persisted_and_restorable(self):
        with patch.object(destini_cloud, "_call_llm", return_value="A thoughtful answer in English."):
            result = self.chat(
                destini_cloud.ChatRequest(message="Can you explain a rare comet in my chart?", language="en"),
                "Bearer customer"
            )
        self.assertEqual(result["answer"], "A thoughtful answer in English.")
        restored = self.conversation(result["conversation_id"], "Bearer customer")
        self.assertEqual(len(restored["messages"]), 2)
        self.assertEqual(restored["messages"][0]["role"], "user")
        self.assertEqual(restored["messages"][1]["role"], "assistant")

    def test_customer_can_export_only_their_destini_data(self):
        with patch.object(destini_cloud, "_call_llm", return_value="Exportable answer"):
            self.chat(
                destini_cloud.ChatRequest(message="Please export my astrology question"),
                "Bearer customer"
            )
        exported = self.export("Bearer customer")
        self.assertEqual(exported["format"], "astro-ultra-destini-export-v1")
        self.assertEqual(exported["customer_id"], 7)
        self.assertEqual(len(exported["conversations"]), 1)
        self.assertEqual(len(exported["messages"]), 2)
        self.assertEqual(exported["messages"][0]["content"], "Please export my astrology question")

        other_router = destini_cloud.create_destini_customer_router(
            lambda token: ("another-hash", {"customer_id": 8})
        )
        other_export = next(r.endpoint for r in other_router.routes if r.path == "/destini/export")
        other_data = other_export("Bearer other")
        self.assertEqual(other_data["conversations"], [])
        self.assertEqual(other_data["messages"], [])

    def test_conversations_are_scoped_to_the_authenticated_customer(self):
        with patch.object(destini_cloud, "_call_llm", return_value="Answer"):
            result = self.chat(destini_cloud.ChatRequest(message="New question"), "Bearer customer")
        other_router = destini_cloud.create_destini_customer_router(
            lambda token: ("another-hash", {"customer_id": 8})
        )
        endpoint = next(r.endpoint for r in other_router.routes if r.path == "/destini/conversations/{conversation_id}")
        with self.assertRaises(HTTPException) as raised:
            endpoint(result["conversation_id"], "Bearer other")
        self.assertEqual(raised.exception.status_code, 404)

    def test_admin_must_approve_multilingual_faq_before_it_is_shared(self):
        with destini_cloud._db() as db:
            cursor = db.execute(
                "INSERT INTO destini_pending(question, language, customer_id, created) VALUES (?, ?, ?, 1)",
                ("A new community question", "en", 7)
            )
            pending_id = cursor.lastrowid
        result = self.review(
            pending_id,
            destini_cloud.FAQReviewRequest(
                decision="approve",
                questions={"en": "A new FAQ?", "bn": "নতুন প্রশ্ন?", "hi": "नया प्रश्न?"},
                answers={"en": "Reviewed answer.", "bn": "পর্যালোচিত উত্তর।", "hi": "समीक्षित उत्तर।"}
            ),
            "Bearer admin"
        )
        self.assertEqual(result["status"], "approved")
        with destini_cloud._db() as db:
            row = db.execute("SELECT source, active FROM destini_faq WHERE source='admin-reviewed'").fetchone()
        self.assertEqual(row["source"], "admin-reviewed")
        self.assertEqual(row["active"], 1)

    def test_admin_can_reject_pending_question(self):
        with destini_cloud._db() as db:
            cursor = db.execute(
                "INSERT INTO destini_pending(question, language, created) VALUES ('spam question', 'en', 1)"
            )
            pending_id = cursor.lastrowid
        result = self.review(
            pending_id, destini_cloud.FAQReviewRequest(decision="reject"), "Bearer admin"
        )
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(self.pending("pending", 50, "Bearer admin")["items"], [])

    def test_missing_provider_configuration_returns_service_unavailable(self):
        with patch.dict(os.environ, {"DESTINI_LLM_API_KEY": "", "DESTINI_LLM_MODEL": ""}):
            with self.assertRaises(HTTPException) as raised:
                destini_cloud._call_llm([])
        self.assertEqual(raised.exception.status_code, 503)

    def test_admin_authentication_is_required_for_moderation(self):
        router = destini_cloud.create_destini_admin_router(
            lambda token: (_ for _ in ()).throw(PermissionError())
        )
        endpoint = next(r.endpoint for r in router.routes if r.path == "/admin/destini/pending")
        with self.assertRaises(HTTPException) as raised:
            endpoint("pending", 20, "Bearer invalid")
        self.assertEqual(raised.exception.status_code, 401)

    def test_moderation_actions_are_audited(self):
        with destini_cloud._db() as db:
            cursor = db.execute("INSERT INTO destini_pending(question, language, created) VALUES ('audit me', 'en', 1)")
            pending_id = cursor.lastrowid
        self.review(pending_id, destini_cloud.FAQReviewRequest(decision='reject', note='Not appropriate'), 'Bearer admin')
        entries = self.audit(20, 'Bearer admin')['items']
        self.assertEqual(entries[0]['pending_id'], pending_id)
        self.assertEqual(entries[0]['decision'], 'reject')

    def test_account_privacy_cleanup_removes_customer_cloud_data(self):
        with patch.object(destini_cloud, '_call_llm', return_value='Answer'):
            self.chat(destini_cloud.ChatRequest(message='A private question about a rare comet'), 'Bearer customer')
        destini_cloud.purge_customer_data(7)
        self.assertEqual(self.conversations('Bearer customer')['items'], [])
        with destini_cloud._db() as db:
            pending = db.execute('SELECT COUNT(*) FROM destini_pending WHERE customer_id=7').fetchone()[0]
        self.assertEqual(pending, 0)

    def test_customer_can_delete_own_cloud_conversation(self):
        with patch.object(destini_cloud, "_call_llm", return_value="Answer"):
            result = self.chat(destini_cloud.ChatRequest(message="A private question"), "Bearer customer")
        deleted = self.delete_conversation(result["conversation_id"], "Bearer customer")
        self.assertEqual(deleted["status"], "deleted")
        with self.assertRaises(HTTPException):
            self.conversation(result["conversation_id"], "Bearer customer")


if __name__ == "__main__":
    unittest.main()
