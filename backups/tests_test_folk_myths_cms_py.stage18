import tempfile
import unittest
from pathlib import Path

from folk_myths import GENRES
from folk_myths_cms import list_stories, save_story, get_story, set_story_status, delete_story, localize_story

class FolkloreCMSStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "folk.db")
    def tearDown(self):
        self.tmp.cleanup()
    def payload(self, **extra):
        value = {"id":"test-story","title":"Test Story","region":"West Bengal",
                 "state":"West Bengal","genre":GENRES[0],"description":"A short cultural story."}
        value.update(extra)
        return value
    def test_seeded_catalogue_is_five_per_page_and_public_only(self):
        result = list_stories(page=1,page_size=5,db_path=self.db)
        self.assertEqual(result["total"],25)
        self.assertEqual(len(result["stories"]),5)
        self.assertTrue(all(x["status"]=="published" for x in result["stories"]))
    def test_new_story_starts_as_draft_and_requires_publish(self):
        saved = save_story(self.payload(),db_path=self.db)
        self.assertEqual(saved["status"],"draft")
        self.assertIsNone(get_story("test-story",db_path=self.db))
        set_story_status("test-story","published",db_path=self.db)
        self.assertEqual(get_story("test-story",db_path=self.db)["title"],"Test Story")
    def test_search_region_and_state_filters(self):
        save_story(self.payload(),db_path=self.db)
        result = list_stories(search="Test Story",state="West Bengal",
                              include_drafts=True,db_path=self.db)
        self.assertEqual([x["id"] for x in result["stories"]],["test-story"])
    def test_localized_fields_fallback_and_translation(self):
        save_story(self.payload(title_bn="পরীক্ষা",description_hi="एक कथा"),
                   db_path=self.db)
        bn = list_stories(search="Test Story",language="bn",include_drafts=True,db_path=self.db)
        self.assertEqual(bn["stories"][0]["display_title"],"পরীক্ষা")
        hi = list_stories(search="Test Story",language="hi",include_drafts=True,db_path=self.db)
        self.assertEqual(hi["stories"][0]["display_description"],"एक कथा")
    def test_detail_localization_and_english_fallback(self):
        story = save_story(self.payload(title_bn="লোককথা", description_hi="एक लोककथा"),
                           db_path=self.db)
        self.assertEqual(localize_story(story, "bn")["display_title"], "লোককথা")
        self.assertEqual(localize_story(story, "hi")["display_description"], "एक लोककथा")
        self.assertEqual(localize_story(story, "hi")["display_title"], "Test Story")
        with self.assertRaises(ValueError):
            localize_story(story, "fr")

    def test_validation_and_delete(self):
        with self.assertRaises(ValueError):
            save_story(self.payload(genre="Unknown"),db_path=self.db)
        save_story(self.payload(),db_path=self.db)
        self.assertTrue(delete_story("test-story",db_path=self.db))
        self.assertFalse(delete_story("test-story",db_path=self.db))

if __name__ == "__main__":
    unittest.main()
