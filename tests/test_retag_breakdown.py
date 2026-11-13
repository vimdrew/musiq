"""Tests for the per-field retag comparison and override UI.

Covers the candidate grouping shown in the comparison table, the 
near-duplicate collapse that keeps low-stakes fields compact, the letter
(upper-level) / number (per-field candidate) selection split, and the
per-field override flows. Provider dicts are synthetic so the assertions
are deterministic — no network calls.

Two known real-world disagreements are exercised:
  * "Wyclef Jean" — Young Thug: a weak iTunes album pick vs a confident
    Deezer one ("J'ouvert (Deluxe Edition)" vs "JEFFERY").
  * "You Was Right" — Lil Uzi Vert: iTunes says the album is "Luv Is Rage
    2" (2017), Deezer + Last.fm say "Lil Uzi Vert vs. The World" (2016);
    the genre values "Hip-Hop/Rap" vs "Rap/Hip Hop" are the same genre
    written differently and must collapse to one line.
"""

import io
import unittest
from unittest import mock

from rich.console import Console

from musiq.cli import (
    _propose_metadata,
    _retag_action,
    _retag_breakdown_text,
    _retag_field_candidates,
    _retag_prompt_field,
    _retag_table,
)

TAGS = {
    "title": "Wyclef Jean",
    "artist": "Young Thug",
    "artists": ["Young Thug"],
    "album": "JEFFERY",
    "track_num": 0,
    "year": "2016",
    "genre": "Hip-Hop",
    "composer": "",
}


def _providers_wyclef():
    """Weak iTunes "J'ouvert (Deluxe Edition)" vs confident Deezer "JEFFERY"."""
    mb = {
        "ok": False, "error": "", "album": "", "year": "", "genre": "",
        "genres": [], "match": False, "reason": "", "candidates": 0,
        "rg_title": "", "release_title": "", "primary_type": "",
        "secondary_types": [], "first_release_date": "", "recording_title": "",
    }
    itunes = {
        "genre": "Hip-Hop/Rap", "year": "2016", "artwork_url": "",
        "album": "J'ouvert (Deluxe Edition)", "confidence": 0.19,
    }
    deezer = {
        "ok": True, "confidence": 1.0, "title": "Wyclef Jean",
        "artist": "Young Thug", "album": "JEFFERY", "year": "2016",
        "genre": "Rap/Hip Hop", "track_num": 0, "duration_ms": 236000,
        "artwork_url": "", "id": "130914062", "url": "", "error": "",
    }
    lastfm = {"title": "", "artist": "", "album": "", "track_num": 0,
              "duration_ms": 0, "toptags": [], "mbid": "", "url": ""}
    return mb, itunes, deezer, lastfm


def _providers_you_was_right():
    """iTunes "Luv Is Rage 2" (2017) vs Deezer+Last.fm "Lil Uzi Vert vs. The World" (2016)."""
    mb = {
        "ok": False, "error": "no matching recording", "album": "", "year": "",
        "genre": "", "match": False, "reason": "", "candidates": 0,
        "rg_title": "", "release_title": "", "primary_type": "",
        "secondary_types": [], "first_release_date": "", "recording_title": "",
    }
    itunes = {
        "genre": "Hip-Hop/Rap", "year": "2017", "artwork_url": "",
        "album": "Luv Is Rage 2", "confidence": 1.0,
    }
    deezer = {
        "ok": True, "confidence": 1.0, "title": "You Was Right",
        "artist": "Lil Uzi Vert", "album": "Lil Uzi Vert vs. The World",
        "year": "2016", "genre": "Rap/Hip Hop", "track_num": 0,
        "duration_ms": 189000, "artwork_url": "", "id": "130914362",
        "url": "", "error": "",
    }
    lastfm = {
        "title": "", "artist": "", "album": "Lil Uzi Vert vs. the World",
        "track_num": 0, "duration_ms": 189000, "toptags": [],
        "mbid": "", "url": "",
    }
    return mb, itunes, deezer, lastfm


_WY = dict(TAGS, album="You Was Right - Single", title="You Was Right")


def _providers_now():
    """MB unavailable; iTunes weak (all its values) vs Deezer confident.

    Real "Now (feat. 21 Savage)" — Young Thug: iTunes confidence 0.19
    ("beerbongs & bentleys", 2017, Hip-Hop/Rap), Deezer 1.0 ("Hear No
    Evil", 2018, Rap/Hip Hop).
    """
    mb = {
        "ok": False, "error": "no matching recording", "album": "", "year": "",
        "genre": "", "match": False, "reason": "", "candidates": 0,
        "rg_title": "", "release_title": "", "primary_type": "",
        "secondary_types": [], "first_release_date": "", "recording_title": "",
    }
    itunes = {
        "genre": "Hip-Hop/Rap", "year": "2017", "artwork_url": "",
        "album": "beerbongs & bentleys", "confidence": 0.19047619047619047,
    }
    deezer = {
        "ok": True, "confidence": 1.0, "title": "Now (feat. 21 Savage)",
        "artist": "Young Thug", "album": "Hear No Evil", "year": "2018",
        "genre": "Rap/Hip Hop", "track_num": 0, "duration_ms": 204000,
        "artwork_url": "", "id": "130917062", "url": "", "error": "",
    }
    lastfm = {
        "title": "", "artist": "", "album": "Hear No Evil - Single",
        "track_num": 0, "duration_ms": 204000, "toptags": [],
        "mbid": "", "url": "",
    }
    return mb, itunes, deezer, lastfm


_NOW = dict(TAGS, album="Now (feat. 21 Savage) - Single", title="Now (feat. 21 Savage)")


def _providers_do_for_love():
    """MB unavailable; iTunes year weak (2015) vs confident Deezer (2011).

    The file's own year tag is 1997 — which no provider returns — so a
    "keep current" override has to surface 1997 itself in the breakdown.
    """
    mb = {
        "ok": False, "error": "no matching recording", "album": "", "year": "",
        "genre": "", "match": False, "reason": "", "candidates": 0,
        "rg_title": "", "release_title": "", "primary_type": "",
        "secondary_types": [], "first_release_date": "", "recording_title": "",
    }
    itunes = {
        "genre": "Hip-Hop/Rap", "year": "2015", "artwork_url": "",
        "album": "The Very Best Of 2pac", "confidence": 0.4,
    }
    deezer = {
        "ok": True, "confidence": 1.0, "title": "Do For Love",
        "artist": "2Pac", "album": "R U Still Down? [Remember Me]",
        "year": "2011", "genre": "Rap/Hip Hop", "track_num": 3,
        "duration_ms": 285000, "artwork_url": "", "id": "130917162",
        "url": "", "error": "",
    }
    lastfm = {
        "title": "", "artist": "", "album": "R U Still Down? [Remember Me]",
        "track_num": 3, "duration_ms": 285000, "toptags": [],
        "mbid": "", "url": "",
    }
    return mb, itunes, deezer, lastfm


_DFL = dict(TAGS, album="Do For Love - Single", title="Do For Love", year="1997")


class RetagDisagreementTest(unittest.TestCase):
    def test_album_disagreement_surfaces(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = {"album": "JEFFERY"}
        cands = _retag_field_candidates(
            _WY, proposed, "album", mb, itunes, deezer, lastfm
        )
        self.assertTrue(cands["disputed"])
        values = [g["display"] for g in cands["groups"]]
        self.assertEqual(
            set(values), {"JEFFERY", "J'ouvert (Deluxe Edition)"}
        )
        by_value = {g["display"]: g for g in cands["groups"]}
        self.assertEqual(by_value["JEFFERY"]["providers"], ["Deezer"])
        self.assertIn("weak match", by_value["J'ouvert (Deluxe Edition)"]["caveats"])
        self.assertEqual(by_value["JEFFERY"]["caveats"], [])

    def test_proposing_group_comes_first(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        cands = _retag_field_candidates(
            _WY, {"album": "JEFFERY"}, "album", mb, itunes, deezer, lastfm
        )
        self.assertEqual(cands["proposing"], 0)
        self.assertEqual(cands["groups"][0]["display"], "JEFFERY")

    def test_you_was_right_deezer_wins_when_mb_unavailable(self):
        mb, itunes, deezer, lastfm = _providers_you_was_right()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "You Was Right", "Lil Uzi Vert"
        )
        for field, expected_set in (
            ("album", {"Luv Is Rage 2", "Lil Uzi Vert vs. The World"}),
            ("year", {"2016", "2017"}),
        ):
            cands = _retag_field_candidates(
                _WY, proposed, field, mb, itunes, deezer, lastfm
            )
            self.assertTrue(cands["disputed"], field)
            self.assertEqual(
                {g["display"] for g in cands["groups"]}, expected_set
            )
        self.assertEqual(proposed["album"], "Lil Uzi Vert vs. The World")
        self.assertEqual(proposed["year"], "2016")

    def test_now_weak_itunes_loses_to_confident_deezer_for_all_fields(self):
        mb, itunes, deezer, lastfm = _providers_now()
        proposed = _propose_metadata(
            dict(_NOW), mb, itunes, deezer, lastfm,
            "Now (feat. 21 Savage)", "Young Thug",
        )
        self.assertEqual(proposed["album"], "Hear No Evil")
        self.assertEqual(proposed["year"], "2018")
        self.assertEqual(proposed["genre"], "Rap/Hip Hop")
        for field, proposal, expected_groups, disputed in (
            ("year", "2018", {"2018", "2017"}, True),
            ("genre", "Rap/Hip Hop", {"Rap/Hip Hop", "Hip-Hop"}, False),
            ("album", "Hear No Evil",
             {"Hear No Evil", "Hear No Evil - Single", "beerbongs & bentleys"}, True),
        ):
            cands = _retag_field_candidates(
                _NOW, proposed, field, mb, itunes, deezer, lastfm
            )
            self.assertEqual(cands["disputed"], disputed, field)
            self.assertEqual(
                {g["display"] for g in cands["groups"]}, expected_groups
            )
            proposing = cands["groups"][cands["proposing"]]["display"]
            self.assertEqual(proposing, proposal)

    def test_now_weak_itunes_still_shown_as_alternative(self):
        mb, itunes, deezer, lastfm = _providers_now()
        proposed = _propose_metadata(
            dict(_NOW), mb, itunes, deezer, lastfm,
            "Now (feat. 21 Savage)", "Young Thug",
        )
        cands = _retag_field_candidates(
            _NOW, proposed, "year", mb, itunes, deezer, lastfm
        )
        by_value = {g["display"]: g for g in cands["groups"]}
        self.assertIn("weak match", by_value["2017"]["caveats"])
        self.assertEqual(by_value["2017"]["providers"], ["iTunes"])
        self.assertEqual(by_value["2018"]["caveats"], [])
        self.assertEqual(cands["groups"][cands["proposing"]]["display"], "2018")

    def test_weak_value_is_fallback_only_when_nothing_stronger(self):
        mb, itunes, deezer, lastfm = _providers_now()
        deezer = {"ok": False, "confidence": 0.0, "error": "unavailable"}
        proposed = _propose_metadata(
            dict(_NOW), mb, itunes, deezer, lastfm,
            "Now (feat. 21 Savage)", "Young Thug",
        )
        self.assertEqual(proposed["year"], "2017")
        self.assertEqual(proposed["genre"], "Hip-Hop")

    def test_keep_current_marks_existing_tag_with_arrowed_kept_line(self):
        mb, itunes, deezer, lastfm = _providers_do_for_love()
        proposed = _propose_metadata(
            dict(_DFL), mb, itunes, deezer, lastfm, "Do For Love", "2Pac"
        )
        self.assertEqual(proposed["year"], "2011")
        proposed["year"] = _DFL["year"]
        cands = _retag_field_candidates(
            _DFL, proposed, "year", mb, itunes, deezer, lastfm
        )
        self.assertTrue(cands["disputed"])
        self.assertTrue(cands["kept"])
        self.assertEqual(cands["groups"][cands["proposing"]]["display"], "1997")
        text = _retag_breakdown_text(cands)
        self.assertIn("1997", text)
        self.assertIn("(kept)", text)
        self.assertRegex(text, r"→.*1997.*\(kept\)")

    def test_keep_current_table_shows_kept_value_clearly(self):
        mb, itunes, deezer, lastfm = _providers_do_for_love()
        proposed = _propose_metadata(
            dict(_DFL), mb, itunes, deezer, lastfm, "Do For Love", "2Pac"
        )
        proposed["year"] = _DFL["year"]
        out = io.StringIO()
        Console(file=out, width=200).print(
            _retag_table(_DFL, proposed, mb, itunes, deezer, lastfm),
            no_wrap=True,
        )
        text = out.getvalue()
        self.assertRegex(text, r"→.*1997.*\(kept\)")
        self.assertIn("2011", text)
        self.assertNotIn("discogs", text.lower())

    def test_keep_current_when_current_value_is_a_candidate(self):
        mb, itunes, deezer, lastfm = _providers_you_was_right()
        itunes = dict(itunes, year="2016", confidence=1.0)
        tags = dict(_WY, year="2016")
        proposed = {"year": "2016", "album": "proposed-album", "track_num": 0}
        cands = _retag_field_candidates(
            tags, proposed, "year", mb, itunes, deezer, lastfm
        )
        self.assertTrue(cands["kept"])
        text = _retag_breakdown_text(cands)
        arrowed = cands["groups"][cands["proposing"]]["display"]
        self.assertEqual(arrowed, "2016")
        self.assertRegex(text, r"→.*2016.*\(kept\)")

    def test_near_similar_genres_collapse(self):
        mb, itunes, deezer, lastfm = _providers_you_was_right()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "You Was Right", "Lil Uzi Vert"
        )
        cands = _retag_field_candidates(
            _WY, proposed, "genre", mb, itunes, deezer, lastfm
        )
        self.assertFalse(cands["disputed"])
        self.assertEqual(
            {g["display"] for g in cands["groups"]},
            {"Hip-Hop", "Rap/Hip Hop"},
        )

    def test_years_differing_is_a_real_disagreement(self):
        mb, itunes, deezer, lastfm = _providers_you_was_right()
        cands = _retag_field_candidates(
            _WY, {"year": "2016"}, "year", mb, itunes, deezer, lastfm
        )
        self.assertTrue(cands["disputed"])

    def test_agreed_field_is_compact(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = {"album": "JEFFERY", "year": "2016", "genre": "Hip-Hop"}
        itunes.update(confidence=1.0, album="JEFFERY")
        deezer["album"] = "JEFFERY"
        mb.update(ok=True, match=True, album="JEFFERY")
        cands = _retag_field_candidates(
            TAGS, proposed, "album", mb, itunes, deezer, lastfm
        )
        self.assertFalse(cands["disputed"])
        self.assertEqual(len(cands["groups"]), 1)
        self.assertEqual(cands["groups"][0]["display"], "JEFFERY")
        self.assertEqual(
            set(cands["groups"][0]["providers"]),
            {"MusicBrainz", "iTunes", "Deezer"},
        )

    def test_table_renders_arrow_marked_breakdown_without_discogs(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "You Was Right", "Lil Uzi Vert"
        )
        out = io.StringIO()
        Console(file=out, width=200).print(
            _retag_table(_WY, proposed, mb, itunes, deezer, lastfm),
            no_wrap=True,
        )
        text = out.getvalue()
        self.assertIn("J'ouvert (Deluxe Edition)", text)
        self.assertIn("[iTunes — weak match]", text)
        self.assertNotRegex(text, r"(?i)discogs")
        self.assertNotIn("1)", text)


class RetagActionTest(unittest.TestCase):
    def test_yes_fastpath_actions(self):
        for c in ("", "y", "Y", "yes", "YES"):
            self.assertEqual(_retag_action(c), "yes")
        for c in ("s", "skip", "Skip"):
            self.assertEqual(_retag_action(c), "skip")

    def test_field_selected_by_letter(self):
        letters = "abcdefg"
        fields = ["title", "artist", "album", "track_num", "year", "genre", "composer"]
        for letter, field in zip(letters, fields):
            self.assertEqual(_retag_action(letter), field)
            self.assertEqual(_retag_action(letter.upper()), field)

    def test_field_selected_by_name_or_prefix(self):
        self.assertEqual(_retag_action("album"), "album")
        self.assertEqual(_retag_action("Genre"), "genre")
        self.assertEqual(_retag_action("track"), "track_num")
        self.assertEqual(_retag_action("composer"), "composer")

    def test_numbers_are_not_field_selectors(self):
        for c in ("1", "2", "9", "0"):
            self.assertIsNone(_retag_action(c))

    def test_ambiguous_and_unknown_rejected(self):
        self.assertIsNone(_retag_action("t"))
        self.assertIsNone(_retag_action("bogus"))


class RetagOverrideTest(unittest.TestCase):
    def _prompt(self, answers):
        return mock.patch("musiq.cli._prompt", side_effect=answers)

    def _quiet(self):
        return mock.patch("musiq.cli.console.print")

    def test_pick_alternative_candidate_by_number(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        with self._prompt(["2"]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "album", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["album"], "J'ouvert (Deluxe Edition)")

    def test_keep_current_value(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        with self._prompt(["0"]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "album", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["album"], _WY["album"])

    def test_type_custom_value(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        with self._prompt(["Gangsta Rap"]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "genre", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["genre"], "Gangsta Rap")

    def test_year_validation_loops(self):
        mb, itunes, deezer, lastfm = _providers_you_was_right()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "You Was Right", "Lil Uzi Vert"
        )
        with self._prompt(["nope", "2017"]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "year", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["year"], "2017")

    def test_artist_override_syncs_artists(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        with self._prompt(["Bob, Alice"]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "artist", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["artist"], "Bob, Alice")
        self.assertEqual(out["artists"], ["Bob, Alice"])

    def test_empty_entry_keeps_proposal(self):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        proposed = _propose_metadata(
            dict(_WY), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        original = dict(proposed)
        with self._prompt([""]), self._quiet():
            out = _retag_prompt_field(
                _WY, proposed, "album", mb, itunes, deezer, lastfm
            )
        self.assertEqual(out["album"], original["album"])


class DeezerTitleArtistConfidenceTest(unittest.TestCase):
    """A weak Deezer hit must not override the existing title/artist."""

    def _providers(self, confidence, *, title, artist):
        mb, itunes, deezer, lastfm = _providers_wyclef()
        deezer = dict(deezer, confidence=confidence, title=title, artist=artist)
        return mb, itunes, deezer, lastfm

    def test_weak_deezer_title_artist_is_ignored(self):
        mb, itunes, deezer, lastfm = self._providers(
            0.4, title="Wrong Song", artist="Wrong Artist"
        )
        proposed = _propose_metadata(
            dict(TAGS), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        self.assertEqual(proposed["title"], "Wyclef Jean")
        self.assertEqual(proposed["artist"], "Young Thug")

    def test_confident_deezer_title_artist_is_used(self):
        mb, itunes, deezer, lastfm = self._providers(
            1.0, title="Correct Song", artist="Correct Artist"
        )
        proposed = _propose_metadata(
            dict(TAGS), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        self.assertEqual(proposed["title"], "Correct Song")
        self.assertEqual(proposed["artist"], "Correct Artist")

    def test_lastfm_beats_a_weak_deezer(self):
        mb, itunes, deezer, lastfm = self._providers(
            0.4, title="Wrong Song", artist="Wrong Artist"
        )
        lastfm = dict(lastfm, title="Fixed Song", artist="Fixed Artist")
        proposed = _propose_metadata(
            dict(TAGS), mb, itunes, deezer, lastfm, "Wyclef Jean", "Young Thug"
        )
        self.assertEqual(proposed["title"], "Fixed Song")
        self.assertEqual(proposed["artist"], "Fixed Artist")


if __name__ == "__main__":
    unittest.main()