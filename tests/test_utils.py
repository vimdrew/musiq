"""Tests for shared filename helpers."""

import unittest

from musiq.utils import strip_track_prefix


class StripTrackPrefixTest(unittest.TestCase):
    def test_removes_two_digit_prefix(self):
        self.assertEqual(strip_track_prefix("01 - Artist - Title"), "Artist - Title")

    def test_removes_three_digit_prefix(self):
        self.assertEqual(strip_track_prefix("123 - Artist - Title"), "Artist - Title")

    def test_removes_prefix_without_space_before_dash(self):
        self.assertEqual(strip_track_prefix("7- Artist - Title"), "Artist - Title")

    def test_leaves_new_style_stem_untouched(self):
        self.assertEqual(strip_track_prefix("Artist - Title"), "Artist - Title")

    def test_leaves_four_digit_year_untouched(self):
        self.assertEqual(strip_track_prefix("2020 - Song"), "2020 - Song")

    def test_leaves_prefix_without_trailing_space_untouched(self):
        self.assertEqual(strip_track_prefix("01-Artist - Title"), "01-Artist - Title")


if __name__ == "__main__":
    unittest.main()
