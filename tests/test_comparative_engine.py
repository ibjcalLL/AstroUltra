"""Comparative astrology and divination engine tests."""
import unittest
from datetime import date

from comparative_engine import (
    _datetime_input, _nakshatra, _vimshottari_lords, _numerology,
    _palmistry, comparative_reading,
)

class ComparativeEngineTests(unittest.TestCase):
    def test_timezone_conversion_and_second_precision(self):
        local, utc = _datetime_input("1990-01-01", "12:34:56", "Asia/Kolkata")
        self.assertEqual(local.second, 56)
        self.assertEqual(utc.hour, 7)
        self.assertEqual(utc.minute, 4)
        self.assertEqual(utc.second, 56)

    def test_invalid_nonexistent_local_time_rejected(self):
        with self.assertRaises(ValueError):
            _datetime_input("2024-03-10", "02:30:00", "America/New_York")

    def test_nakshatra_and_kp_lords_are_complete(self):
        result = _vimshottari_lords(0.0)
        self.assertEqual(result["nakshatra"], "Ashwini")
        self.assertEqual(result["star_lord"], "Ketu")
        self.assertTrue(result["sub_lord"])
        self.assertTrue(result["sub_sub_lord"])

    def test_numerology_returns_five_methods(self):
        results = _numerology("Asha Sharma", "1990-01-01")
        self.assertEqual(len(results), 5)
        self.assertEqual(len(results[-1]["grid"]), 3)

    def test_master_life_path_and_indian_root_numbers_are_distinguished(self):
        results = _numerology("Asha Sharma", "1982-11-29")
        self.assertEqual(results[2]["life_path"], 33)
        self.assertEqual(results[3]["mulank"], 2)
        self.assertEqual(results[3]["bhagyank"], 6)

    def test_palmistry_returns_five_traditional_methods(self):
        results = _palmistry({
            "hand_shape":"air","finger_length":"long","thumb_style":"balanced",
            "mounts":{"Jupiter":"prominent"},
            "lines":{"heart":"clear","head":"straight","life":"deep","fate":"faint","sun":"clear"}
        })
        self.assertEqual(len(results), 5)
        self.assertIn("not a lifespan", results[3]["traditional_reading"])

    def test_empty_palmistry_observations_are_optional(self):
        results = _palmistry({"hand_shape": "", "finger_length": "", "thumb_style": ""})
        self.assertEqual(len(results), 5)
        self.assertEqual(results[0]["observation"], "not supplied")

    def test_kp_lord_subdivisions_are_defined_across_zodiac(self):
        for longitude in range(360):
            result = _vimshottari_lords(float(longitude))
            self.assertTrue(result["star_lord"])
            self.assertTrue(result["sub_lord"])
            self.assertTrue(result["sub_sub_lord"])

    def test_invalid_palmistry_values_rejected(self):
        with self.assertRaises(ValueError):
            _palmistry({"hand_shape":"unknown"})

    def test_comparative_report_has_four_disciplines_and_one_second_resolution(self):
        report = comparative_reading({
            "full_name":"Asha Sharma",
            "birth_date":"1990-01-01",
            "birth_time":"12:34:56",
            "timezone":"Asia/Kolkata",
            "latitude":22.5726,
            "longitude":88.3639,
            "target_year":2026,
            "palmistry":{"hand_shape":"air","finger_length":"long","thumb_style":"balanced",
                         "mounts":{"Jupiter":"prominent"},
                         "lines":{"heart":"clear","head":"straight","life":"deep","fate":"faint"}}
        })
        self.assertEqual(len(report["astrology_methods"]), 6)
        self.assertEqual(len(report["kp_methods"]), 5)
        self.assertEqual(len(report["numerology_methods"]), 5)
        self.assertEqual(len(report["palmistry_methods"]), 5)
        self.assertEqual(report["time_sensitivity"]["input_resolution_seconds"], 1)
        self.assertEqual(report["time_sensitivity"]["comparison_interval_seconds"], 1)
        self.assertIn("kp_cuspal_sub_lord_changes", report["time_sensitivity"])
        self.assertIn("lahiri_sidereal_ascendant_sign_changes", report["time_sensitivity"])
        self.assertTrue(report["calculation_notes"])

if __name__ == "__main__":
    unittest.main()
