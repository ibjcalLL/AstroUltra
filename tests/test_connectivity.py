import unittest

from connectivity import capabilities_have_validated_internet


class ConnectivityTests(unittest.TestCase):
    def test_requires_both_internet_and_validation(self):
        self.assertTrue(capabilities_have_validated_internet(True, True))
        self.assertFalse(capabilities_have_validated_internet(True, False))
        self.assertFalse(capabilities_have_validated_internet(False, True))
        self.assertFalse(capabilities_have_validated_internet(False, False))


if __name__ == "__main__":
    unittest.main()
