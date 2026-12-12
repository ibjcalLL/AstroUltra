import unittest

from folk_myths import GENRES, STORIES, list_stories, search_stories


class FolkMythsExplorerTests(unittest.TestCase):
    def test_starter_collection_has_25_entries_and_five_genres(self):
        self.assertEqual(len(STORIES), 25)
        self.assertEqual(len(GENRES), 5)
        self.assertEqual(len({story["id"] for story in STORIES}), 25)

    def test_all_genres_are_paginated_five_at_a_time(self):
        first = list_stories(page=1, page_size=5)
        second = list_stories(page=2, page_size=5)
        last = list_stories(page=5, page_size=5)
        self.assertEqual(len(first["stories"]), 5)
        self.assertEqual(len(second["stories"]), 5)
        self.assertEqual(len(last["stories"]), 5)
        self.assertEqual(first["pages"], 5)
        self.assertEqual(last["page"], 5)
        self.assertEqual(last["stories"][0]["id"], "chhath")

    def test_genre_filter_returns_only_matching_stories(self):
        genre = GENRES[0]
        result = list_stories(genre=genre, page=1, page_size=5)
        self.assertEqual(len(result["stories"]), 5)
        self.assertTrue(all(item["genre"] == genre for item in result["stories"]))
        self.assertEqual(result["total"], 5)

    def test_page_bounds_and_invalid_inputs_are_safe(self):
        result = list_stories(page=999, page_size=5)
        self.assertEqual(result["page"], 5)
        self.assertEqual(len(result["stories"]), 5)
        invalid = list_stories(page="not-a-page", page_size="bad")
        self.assertEqual(invalid["page"], 1)
        self.assertEqual(invalid["page_size"], 5)

    def test_search_and_region_filters_cover_entire_catalogue(self):
        result = search_stories(query="Chhath", page=1, page_size=5)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["stories"][0]["id"], "chhath")
        region = search_stories(region="Rajasthan", page=1, page_size=5)
        self.assertEqual(region["total"], 2)
        self.assertTrue(all("Rajasthan" in item["region"] for item in region["stories"]))
        last = search_stories(page=5, page_size=5)
        self.assertEqual(last["stories"][0]["id"], "chhath")

    def test_every_entry_has_short_description_and_region(self):
        for story in STORIES:
            self.assertTrue(story["title"])
            self.assertTrue(story["region"])
            self.assertTrue(story["description"])
            self.assertLessEqual(len(story["description"]), 260)
            self.assertIn(story["genre"], GENRES)


if __name__ == "__main__":
    unittest.main()
