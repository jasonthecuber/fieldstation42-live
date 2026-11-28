"""
Tests for a folder that only groups things ("TV Movies", "Christmas Episodes", "Sunday Night at the
Movies"): the guide lists what's in it by its own name, not the folder's, while a show's own folder
still titles its episodes.

Running
-------
    python3 -m unittest test.test_grouping_titles -v
"""

import unittest

from fs42_live.guide import show_title, subtitle, tidy

MOVIES = {"content_dir": "catalog/movies"}
SITCOMS = {"content_dir": "catalog/sitcoms"}


class GroupingTitles(unittest.TestCase):
    def test_a_movie_loose_in_a_grouping_folder_is_titled_by_its_file(self):
        path = "catalog/movies/movies/TV Movies/Fresno (1986).mp4"
        self.assertEqual(show_title(MOVIES, "Fresno", path), "Fresno")

    def test_a_movie_in_its_own_folder_in_a_grouping_folder_by_that_folder(self):
        path = "catalog/movies/Christmas Movies/Home Alone (1990)/Home.Alone.1990.1080p.BluRay.x264.mp4"
        self.assertEqual(show_title(MOVIES, "Home Alone 1990 1080p Bluray X264", path), "Home Alone")

    def test_episodes_of_different_shows_are_titled_by_their_show(self):
        path = "catalog/sitcoms/Christmas Episodes/WKRP S2E11 (Jennifer's Home for Christmas).mp4"
        self.assertEqual(show_title(SITCOMS, "WKRP S2E11", path), "WKRP")
        path = "catalog/sitcoms/Christmas Episodes/The Andy Griffith Show - S01E11 - Christmas Story.mkv"
        self.assertEqual(show_title(SITCOMS, "x", path), "The Andy Griffith Show")

    def test_an_episode_with_no_shows_name_keeps_the_folders(self):
        path = "catalog/sitcoms/Christmas Episodes/S06E12 - 'Twas the Pie Before Christmas.mkv"
        self.assertEqual(show_title(SITCOMS, "x", path), "Christmas Episodes")

    def test_a_shows_own_folder_still_titles_it(self):
        path = "catalog/sitcoms/Cheers/Season 1/Cheers S01E01 Give Me a Ring Sometime.mkv"
        self.assertEqual(show_title(SITCOMS, "x", path), "Cheers")
        path = "catalog/sitcoms/The Simpsons/Simpsons S01E01.mkv"  # (the file's name for it is shorter)
        self.assertEqual(show_title(SITCOMS, "x", path), "The Simpsons")
        path = "catalog/sitcoms/Night Court (1984) Season 1-9/Night Court S01E02.mkv"
        self.assertEqual(show_title(SITCOMS, "x", path), "Night Court")

    def test_a_season_range_comes_off_a_shows_title(self):
        self.assertEqual(tidy("Magnum PI S01-S08 (1980-)"), "Magnum PI")

    def test_a_movie_has_no_subtitle_of_its_own_name(self):
        self.assertEqual(subtitle("Fresno", "Fresno (1986)"), "")


if __name__ == "__main__":
    unittest.main()
