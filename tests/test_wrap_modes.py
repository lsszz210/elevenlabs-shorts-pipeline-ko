"""Tests for the v1.1.0 subtitle wrap modes (Korean char wrap vs Latin word wrap)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.models import Scene, SubtitleSettings  # noqa: E402
from shorts_pipeline.subtitles import (  # noqa: E402
    SceneTiming,
    build_cues,
    resolve_wrap_mode,
    split_cue_spans,
)
from shorts_pipeline.timing import estimate_alignment  # noqa: E402


def _clean(token: str) -> str:
    return token.strip(".,!?;:\"'()")


def _timing(text: str, duration: float = 4.0, scene_id: str = "s1") -> SceneTiming:
    return SceneTiming(
        scene=Scene(id=scene_id, text=text),
        offset_raw=0.0,
        duration_raw=duration,
        alignment=estimate_alignment(text, duration),
    )


class ResolveWrapModeTests(unittest.TestCase):
    def test_auto_char_for_hangul_and_word_for_latin(self):
        self.assertEqual(resolve_wrap_mode("한국어 문장입니다.", "auto"), "char")
        self.assertEqual(resolve_wrap_mode("This is English.", "auto"), "word")
        self.assertEqual(resolve_wrap_mode("Korean 한국어 mix", "auto"), "char")

    def test_explicit_mode_wins(self):
        self.assertEqual(resolve_wrap_mode("English", "char"), "char")
        self.assertEqual(resolve_wrap_mode("한국어", "word"), "word")

    def test_unknown_mode_raises(self):
        with self.assertRaises(ValueError):
            resolve_wrap_mode("text", "syllable")


class WordWrapTests(unittest.TestCase):
    def test_no_latin_word_is_split_across_lines(self):
        text = "Welcome back! Today we test the new ElevenLabs voice model for short videos."
        cues = build_cues(
            [_timing(text)],
            SubtitleSettings(max_chars=18, max_lines=2, wrap_mode="word"),
            atempo=1.0,
            total_seconds=4.0,
        )
        self.assertGreater(len(cues), 1)
        words = {_clean(w) for w in text.split()}
        for cue in cues:
            for line in cue.lines:
                self.assertLessEqual(len(line), 18, line)
                for token in line.split():
                    self.assertIn(_clean(token), words, f"split token {token!r} in line {line!r}")
        joined = " ".join(" ".join(c.lines) for c in cues)
        self.assertEqual(joined.split(), text.split())

    def test_word_wrap_is_greedy_and_keeps_inner_spaces(self):
        spans = split_cue_spans(
            "alpha beta gamma delta", max_chars=11, max_lines=1, wrap_mode="word"
        )
        text = "alpha beta gamma delta"
        pieces = [text[s:e] for s, e in spans]
        self.assertEqual(pieces, ["alpha beta", "gamma delta"])

    def test_overlong_token_is_hard_split(self):
        text = "See https://example.com/a/very/long/path now"
        spans = split_cue_spans(text, max_chars=12, max_lines=1, wrap_mode="word")
        pieces = [text[s:e] for s, e in spans]
        self.assertTrue(all(len(piece) <= 12 for piece in pieces))
        self.assertEqual("".join(pieces).replace(" ", ""), text.replace(" ", ""))

    def test_char_mode_still_breaks_mid_word(self):
        spans = split_cue_spans("abcdefghijklmnopqrstuvwxyz", max_chars=10, max_lines=1, wrap_mode="char")
        text = "abcdefghijklmnopqrstuvwxyz"
        pieces = [text[s:e] for s, e in spans]
        self.assertEqual(pieces, ["abcdefghij", "klmnopqrst", "uvwxyz"])

    def test_decimals_and_versions_do_not_split_sentences(self):
        text = "Version v1.1 is out. Try it at 3.5 speed now!"
        spans = split_cue_spans(text, max_chars=40, max_lines=2, wrap_mode="word")
        pieces = [text[s:e] for s, e in spans]
        self.assertEqual(pieces, ["Version v1.1 is out.", "Try it at 3.5 speed now!"])

    def test_korean_sentence_split_unchanged(self):
        text = "첫 문장입니다. 두 번째 문장입니다! 마지막이에요?"
        spans = split_cue_spans(text, max_chars=16, max_lines=2)
        pieces = [text[s:e] for s, e in spans]
        self.assertEqual(pieces, ["첫 문장입니다.", "두 번째 문장입니다!", "마지막이에요?"])


class AutoModeCueTests(unittest.TestCase):
    def test_auto_uses_word_wrap_for_english_script(self):
        text = "First, soak it in warm water with one spoon of baking soda for ten minutes."
        cues = build_cues(
            [_timing(text, duration=5.0)],
            SubtitleSettings(max_chars=20, max_lines=2, wrap_mode="auto"),
            atempo=1.0,
            total_seconds=5.0,
        )
        self.assertGreaterEqual(len(cues), 1)
        words = {_clean(w) for w in text.split()}
        for cue in cues:
            for line in cue.lines:
                for token in line.split():
                    self.assertIn(_clean(token), words)

    def test_auto_uses_char_wrap_for_korean_script(self):
        text = "첫 번째 문장입니다. 두 번째 문장입니다."
        cues = build_cues(
            [_timing(text, duration=4.0)],
            SubtitleSettings(max_chars=14, max_lines=2, wrap_mode="auto"),
            atempo=1.0,
            total_seconds=4.0,
        )
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].lines[0][:2], "첫 ")


if __name__ == "__main__":
    unittest.main()
