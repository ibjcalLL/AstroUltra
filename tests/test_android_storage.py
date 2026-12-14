"""Regression tests for Android app-private database storage."""
import tempfile
import unittest
from pathlib import Path

import astrotrinity


class AndroidStorageTests(unittest.TestCase):
    def test_configure_app_data_directory_uses_private_path(self):
        old_data_dir = astrotrinity.DATA_DIR
        old_db_path = astrotrinity.DB_PATH
        try:
            with tempfile.TemporaryDirectory() as temporary:
                private_path = Path(temporary) / "files" / "astro"
                configured = astrotrinity.configure_app_data_directory(private_path)
                self.assertEqual(configured, private_path)
                self.assertTrue(private_path.is_dir())
                self.assertEqual(astrotrinity.DATA_DIR, private_path)
                self.assertEqual(
                    astrotrinity.DB_PATH,
                    str(private_path / "auth.db"),
                )
        finally:
            astrotrinity.DATA_DIR = old_data_dir
            astrotrinity.DB_PATH = old_db_path


if __name__ == "__main__":
    unittest.main()
