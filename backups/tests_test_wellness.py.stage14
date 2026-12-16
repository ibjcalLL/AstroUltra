"""Tests for customer wellness planning and reminder isolation."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import wellness


class WellnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "wellness.db"
        self.patch = patch.object(wellness, "DB_PATH", self.path)
        self.patch.start()
        self.router = wellness.create_wellness_router(
            lambda token: ("token-hash", {"customer_id": 41 if token == "Bearer one" else 42})
        )
        self.endpoints = {route.path: route.endpoint for route in self.router.routes}
        self.admin_router = wellness.create_wellness_admin_router(lambda token: None)
        self.admin_endpoints = {route.path: route.endpoint for route in self.admin_router.routes}

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_reminder_create_and_customer_scoped_dashboard(self):
        result = self.endpoints["/wellness/reminders"](
            wellness.ReminderCreate(kind="yoga", title="Morning yoga",
                                    local_time="06:30", timezone="Asia/Kolkata",
                                    days=[0, 2, 4], duration_minutes=30),
            "Bearer one"
        )
        self.assertEqual(result["status"], "created")
        dashboard = self.endpoints["/wellness/dashboard"]("Bearer one")
        self.assertEqual(len(dashboard["reminders"]), 1)
        self.assertEqual(dashboard["reminders"][0]["days"], [0, 2, 4])
        self.assertEqual(self.endpoints["/wellness/dashboard"]("Bearer two")["reminders"], [])

    def test_invalid_reminder_time_and_timezone_are_rejected(self):
        with self.assertRaises(Exception):
            wellness.ReminderCreate(kind="mantra", title="Japa", local_time="25:61")
        with self.assertRaises(Exception):
            wellness.ReminderCreate(kind="meditation", title="Sit", local_time="06:00",
                                    timezone="Not/AZone")

    def test_music_url_requires_https(self):
        with self.assertRaises(Exception):
            wellness.PreferencesUpdate(music_url="http://example.com/audio")
        saved = self.endpoints["/wellness/preferences"](
            wellness.PreferencesUpdate(timezone="Asia/Kolkata",
                                       music_url="https://example.com/meditation"),
            "Bearer one"
        )
        self.assertEqual(saved["status"], "saved")

    def test_consultation_request_is_stored_pending_confirmation(self):
        result = self.endpoints["/wellness/consultations"](
            wellness.ConsultationCreate(topic="Meditation guidance",
                                        preferred_date="2099-01-01",
                                        preferred_time="18:00",
                                        timezone="Asia/Kolkata"),
            "Bearer one"
        )
        self.assertEqual(result["status"], "requested")
        dashboard = self.endpoints["/wellness/dashboard"]("Bearer one")
        self.assertEqual(dashboard["consultations"][0]["status"], "requested")

    def test_reminder_deletion_is_customer_scoped(self):
        created = self.endpoints["/wellness/reminders"](
            wellness.ReminderCreate(kind="mantra", title="Evening mantra",
                                    local_time="19:00"), "Bearer one"
        )
        with self.assertRaises(HTTPException) as caught:
            self.endpoints["/wellness/reminders/{reminder_id}"](
                created["reminder_id"], "Bearer two"
            )
        self.assertEqual(caught.exception.status_code, 404)


    def test_admin_can_review_consultation_request(self):
        created = self.endpoints["/wellness/consultations"](
            wellness.ConsultationCreate(topic="Yoga guidance",
                                        preferred_date="2099-01-01",
                                        preferred_time="07:00"),
            "Bearer one"
        )
        reviewed = self.admin_endpoints[
            "/admin/wellness/consultations/{consultation_id}/review"
        ](created["request_id"], wellness.ConsultationReview(status="confirmed"), "Bearer admin")
        self.assertEqual(reviewed["status"], "confirmed")
        dashboard = self.endpoints["/wellness/dashboard"]("Bearer one")
        self.assertEqual(dashboard["consultations"][0]["status"], "confirmed")

    def test_account_purge_removes_wellness_records(self):
        self.endpoints["/wellness/reminders"](
            wellness.ReminderCreate(kind="meditation", title="Quiet time",
                                    local_time="07:00"), "Bearer one"
        )
        wellness.purge_customer_data(41)
        self.assertEqual(self.endpoints["/wellness/dashboard"]("Bearer one")["reminders"], [])


if __name__ == "__main__":
    unittest.main()
