"""Tests for alignment parsing and timing estimation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.timing import (  # noqa: E402
    Alignment,
    AlignmentError,
    alignment_from_dict,
    estimate_alignment,
    estimate_duration,
    estimate_syllables,
)


class AlignmentParsingTests(unittest.TestCase):
    def test_valid_alignment(self):
        raw = {
            "characters": ["안", "녕"],
            "character_start_times_seconds": [0.0, 0.2],
            "character_end_times_seconds": [0.2, 0.5],
        }
        alignment = alignment_from_dict(raw)
        self.assertIsInstance(alignment, Alignment)
        self.assertEqual(len(alignment), 2)
        self.assertEqual(alignment.ends, (0.2, 0.5))

    def test_none_returns_none(self):
        self.assertIsNone(alignment_from_dict(None))

    def test_malformed(self):
        bad_cases = [
            "not a dict",
            {"characters": ["a"]},
            {"characters": ["a", "b"], "character_start_times_seconds": [0.0], "character_end_times_seconds": [0.1, 0.2]},
            {"characters": [], "character_start_times_seconds": [], "character_end_times_seconds": []},
            {"characters": [1], "character_start_times_seconds": [0.0], "character_end_times_seconds": [0.1]},
            {"characters": ["a"], "character_start_times_seconds": ["0"], "character_end_times_seconds": [0.1]},
            {"characters": ["a"], "character_start_times_seconds": [-0.1], "character_end_times_seconds": [0.1]},
            {"characters": ["a"], "character_start_times_seconds": [0.2], "character_end_times_seconds": [0.1]},
            {"characters": ["a", "b"], "character_start_times_seconds": [0.5, 0.1], "character_end_times_seconds": [0.6, 0.2]},
            {"characters": ["a"], "character_start_times_seconds": [float("nan")], "character_end_times_seconds": [0.1]},
        ]
        for raw in bad_cases:
            with self.subTest(raw=raw):
                with self.assertRaises(AlignmentError):
                    alignment_from_dict(raw)


class EstimationTests(unittest.TestCase):
    def test_syllables(self):
        self.assertEqual(estimate_syllables("안녕하세요"), 5)
        self.assertGreaterEqual(estimate_syllables("API 123"), 2)
        self.assertGreaterEqual(estimate_syllables(""), 1)

    def test_duration(self):
        self.assertGreaterEqual(estimate_duration("안녕"), 0.8)
        self.assertGreater(estimate_duration("안녕하세요 " * 10), estimate_duration("안녕하세요"))
        with self.assertRaises(ValueError):
            estimate_duration("안녕", chars_per_second=0)

    def test_estimate_alignment_shape_and_order(self):
        text = "오늘은 12월 26일입니다."
        alignment = estimate_alignment(text, 2.4)
        self.assertEqual(len(alignment), len(text))
        self.assertEqual("".join(alignment.characters), text)
        for start, end in zip(alignment.starts, alignment.ends):
            self.assertGreaterEqual(start, 0.0)
            self.assertGreaterEqual(end, start)
            self.assertLessEqual(end, 2.4)
        self.assertEqual(list(alignment.starts), sorted(alignment.starts))
        self.assertAlmostEqual(alignment.ends[-1], 2.4 - min(0.08, 2.4 * 0.05), places=2)

    def test_estimate_alignment_validates(self):
        with self.assertRaises(ValueError):
            estimate_alignment("", 1.0)
        with self.assertRaises(ValueError):
            estimate_alignment("hi", 0)


if __name__ == "__main__":
    unittest.main()
