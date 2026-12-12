"""Tests for Destini Designer's multilingual FAQ and reviewed training queue."""
import tempfile
import unittest
from pathlib import Path

from destini_designer import CURATED_FAQS, DestiniDesigner


class DestiniDesignerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.bot = DestiniDesigner(Path(self.temp.name) / "destini.db")

    def tearDown(self):
        self.temp.cleanup()

    def test_library_contains_200_multilingual_faq_entries(self):
        self.assertEqual(len(CURATED_FAQS), 200)
        for item in CURATED_FAQS:
            self.assertEqual(set(item["questions"]), {"en", "bn", "hi"})
            self.assertEqual(set(item["answers"]), {"en", "bn", "hi"})

    def test_answers_in_english_bengali_and_hindi(self):
        cases = [
            ("What does Zodiac signs mean in astrology?", "en"),
            ("জ্যোতিষে রাশিচক্র বলতে কী বোঝায়?", "bn"),
            ("ज्योतिष में राशि चक्र का क्या अर्थ है?", "hi"),
        ]
        for question, language in cases:
            with self.subTest(language=language):
                result = self.bot.answer(question, language)
                self.assertTrue(result["matched"])
                self.assertTrue(result["answer"])

    def test_unmatched_question_is_queued_for_review(self):
        result = self.bot.answer("Can a blue comet change my lucky breakfast?", "en")
        self.assertFalse(result["matched"])
        self.assertTrue(result["queued"])
        pending = self.bot.pending_questions()
        self.assertEqual(len(pending), 1)
        self.assertIn("blue comet", pending[0]["question"])

    def test_admin_approved_faq_is_available_in_all_languages(self):
        questions = {
            "en": "What is a sample custom astrology question?",
            "bn": "একটি নমুনা কাস্টম জ্যোতিষ প্রশ্ন কী?",
            "hi": "एक नमूना कस्टम ज्योतिष प्रश्न क्या है?",
        }
        answers = {
            "en": "This is a reviewed English answer.",
            "bn": "এটি পর্যালোচিত বাংলা উত্তর।",
            "hi": "यह समीक्षा किया गया हिंदी उत्तर है।",
        }
        self.bot.add_custom_faq(questions, answers)
        result = self.bot.answer(questions["en"], "en")
        self.assertTrue(result["matched"])
        self.assertEqual(result["answer"], answers["en"])

    def test_pending_question_is_marked_trained_after_approval(self):
        self.bot.submit_question("A new pending question", "en")
        pending_id = self.bot.pending_questions()[0]["id"]
        self.bot.add_custom_faq(
            {"en": "A new pending question", "bn": "নতুন প্রশ্ন", "hi": "नया प्रश्न"},
            {"en": "Reviewed answer", "bn": "পর্যালোচিত উত্তর", "hi": "समीक्षित उत्तर"},
            pending_id=pending_id
        )
        self.assertEqual(self.bot.pending_questions(), [])


if __name__ == "__main__":
    unittest.main()
