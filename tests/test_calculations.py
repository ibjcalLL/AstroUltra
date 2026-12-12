"""Regression tests for AstroUltra's pure calculation layer."""
import unittest

from astrotrinity import life_path_number, name_number


class CalculationTests(unittest.TestCase):
    def test_name_number_single_letter(self):
        self.assertEqual(name_number("A"), 1)

    def test_name_number_reduces_total(self):
        self.assertEqual(name_number("ABC"), 6)

    def test_life_path_number_valid_date(self):
        self.assertEqual(life_path_number("14021990"), 8)

    def test_life_path_accepts_separators(self):
        self.assertEqual(life_path_number("14-02-1990"), 8)

    def test_life_path_rejects_invalid_date(self):
        self.assertIsNone(life_path_number("31022000"))

    def test_life_path_rejects_wrong_length(self):
        self.assertIsNone(life_path_number("123"))


if __name__ == "__main__":
    unittest.main()
