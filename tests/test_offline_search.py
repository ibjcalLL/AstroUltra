import unittest

from folk_myths import search_stories


class OfflineSearchTests(unittest.TestCase):
    def test_search_finds_bundled_regional_story(self):
        rows = search_stories("Sundarbans")
        self.assertTrue(rows)
        self.assertEqual(rows[0]["id"], "bonbibi")

    def test_search_is_case_insensitive(self):
        self.assertEqual(
            [row["id"] for row in search_stories("BONBIBI")],
            ["bonbibi"],
        )

    def test_empty_query_returns_local_index(self):
        self.assertEqual(len(search_stories("", limit=3)), 3)

    def test_unmatched_query_returns_empty_list(self):
        self.assertEqual(search_stories("not-a-real-story"), [])


if __name__ == "__main__":
    unittest.main()
