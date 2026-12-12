import unittest
from android_alarm import normalize_reminders, sync_reminders


class AndroidAlarmTests(unittest.TestCase):
    def test_normalizes_supported_weekly_reminder(self):
        rows = normalize_reminders([{
            "id": "abc123", "kind": "mantra", "title": "Morning mantra",
            "local_time": "06:15", "timezone": "Asia/Kolkata",
            "days": [0, 2, 4], "duration_minutes": 15, "enabled": True,
        }])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["days"], [0, 2, 4])
        self.assertEqual(rows[0]["kind"], "mantra")

    def test_skips_disabled_or_invalid_rows(self):
        rows = normalize_reminders([
            {"id": "off", "kind": "yoga", "enabled": False},
            {"id": "bad", "kind": "other", "local_time": "06:00",
             "timezone": "Asia/Kolkata", "days": [1], "duration_minutes": 20},
            {"id": "badtime", "kind": "yoga", "local_time": "25:00",
             "timezone": "Asia/Kolkata", "days": [1], "duration_minutes": 20},
        ])
        self.assertEqual(rows, [])

    def test_rejects_duplicate_weekdays_and_bad_duration(self):
        rows = normalize_reminders([{
            "id": "bad", "kind": "yoga", "local_time": "06:00",
            "timezone": "Asia/Kolkata", "days": [1, 1],
            "duration_minutes": 200,
        }])
        self.assertEqual(rows, [])

    def test_desktop_mode_is_safe_noop(self):
        result = sync_reminders([])
        self.assertFalse(result["supported"])


if __name__ == "__main__":
    unittest.main()
