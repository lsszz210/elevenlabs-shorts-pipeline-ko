"""Tests for subtitle cue building and SRT/ASS output."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.models import OutputSettings, Scene, SubtitleSettings  # noqa: E402
from shorts_pipeline.subtitles import (  # noqa: E402
    Cue,
    SceneTiming,
    build_cues,
    escape_ass_text,
    format_ass,
    format_ass_timestamp,
    format_srt,
    format_srt_timestamp,
    split_cue_spans,
)
from shorts_pipeline.timing import estimate_alignment  # noqa: E402


def make_timing(text: str, offset: float = 0.0, duration: float = 3.0, scene_id: str = "s1") -> SceneTiming:
    return SceneTiming(
        scene=Scene(id=scene_id, text=text),
        offset_raw=offset,
        duration_raw=duration,
        alignment=estimate_alignment(text, duration),
    )


class SpanTests(unittest.TestCase):
    def test_sentence_split(self):
        text = "첫 문장입니다. 두 번째 문장입니다! 마지막이에요?"
        spans = split_cue_spans(text, max_chars=16, max_lines=2)
        pieces = [text[s:e] for s, e in spans]
        self.assertEqual(pieces, ["첫 문장입니다.", "두 번째 문장입니다!", "마지막이에요?"])

    def test_long_phrase_splits_without_losing_text(self):
        text = "아침에 일어나면 가장 먼저 따뜻한 물 한 잔을 마시고 창문을 열어 환기를 시킨 다음에 하루 일정을 정리하면 머리가 맑아집니다."
        spans = split_cue_spans(text, max_chars=16, max_lines=2)
        self.assertGreater(len(spans), 1)
        joined = "".join(text[s:e] for s, e in spans)
        self.assertEqual(joined.replace(" ", ""), text.replace(" ", ""))
        for s, e in spans:
            self.assertLessEqual(e - s, 16 * 2 + 2)

    def test_latin_wrapping(self):
        spans = split_cue_spans("This is a fairly long English sentence for wrapping.", max_chars=12, max_lines=2)
        self.assertGreater(len(spans), 1)


class CueTimingTests(unittest.TestCase):
    def test_cues_follow_alignment_and_atempo(self):
        timing = make_timing("첫 문장입니다. 두 번째 문장입니다.", offset=2.0, duration=4.0)
        settings = SubtitleSettings(max_chars=14, max_lines=2)
        cues = build_cues([timing], settings, atempo=2.0, total_seconds=4.0)
        self.assertEqual(len(cues), 2)
        # first cue starts after offset / atempo = 1.0 (plus small alignment margin)
        self.assertGreaterEqual(cues[0].start, 1.0)
        self.assertLess(cues[0].start, 1.3)
        # cues don't overlap and stay within total
        self.assertLessEqual(cues[0].end, cues[1].start + 1e-6)
        self.assertLessEqual(cues[1].end, 4.0)

    def test_min_duration_and_total_clamp(self):
        timing = make_timing("짧음.", offset=0.0, duration=0.9)
        cues = build_cues([timing], SubtitleSettings(), atempo=1.0, min_duration=0.6, total_seconds=0.8)
        self.assertEqual(len(cues), 1)
        self.assertLessEqual(cues[0].end, 0.8)
        self.assertLess(cues[0].start, cues[0].end)

    def test_decreasing_alignment_falls_back_to_estimate(self):
        timing = SceneTiming(
            scene=Scene(id="s", text="두 문장입니다. 다시 확인합니다."),
            offset_raw=0.0,
            duration_raw=3.0,
            alignment=estimate_alignment("다른 텍스트", 3.0),  # wrong length → fallback
        )
        cues = build_cues([timing], SubtitleSettings(max_chars=16, max_lines=2), atempo=1.0, total_seconds=3.0)
        self.assertEqual(len(cues), 2)

    def test_two_scenes_have_distinct_times(self):
        timings = [
            make_timing("첫 장면 문장입니다.", offset=0.0, duration=2.0, scene_id="a"),
            make_timing("둘째 장면 문장입니다.", offset=2.2, duration=2.0, scene_id="b"),
        ]
        cues = build_cues(timings, SubtitleSettings(), atempo=1.0, total_seconds=4.2)
        self.assertEqual(len(cues), 2)
        self.assertLess(cues[0].end, cues[1].start + 1e-6)
        self.assertGreaterEqual(cues[1].start, 2.2)

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            build_cues([], SubtitleSettings(), atempo=0)
        with self.assertRaises(ValueError):
            build_cues([], SubtitleSettings(), min_duration=0)


class FormatTests(unittest.TestCase):
    def test_srt_timestamp(self):
        self.assertEqual(format_srt_timestamp(0), "00:00:00,000")
        self.assertEqual(format_srt_timestamp(3661.234), "01:01:01,234")

    def test_ass_timestamp(self):
        self.assertEqual(format_ass_timestamp(0), "0:00:00.00")
        self.assertEqual(format_ass_timestamp(61.239), "0:01:01.24")

    def test_format_srt(self):
        cues = [Cue(0.0, 1.5, ("첫 줄", "둘째 줄")), Cue(1.6, 2.5, ("다음 자막",))]
        out = format_srt(cues)
        self.assertIn("1\n00:00:00,000 --> 00:00:01,500\n첫 줄\n둘째 줄\n", out)
        self.assertIn("2\n00:00:01,600 --> 00:00:02,500\n다음 자막\n", out)

    def test_escape_ass_text(self):
        self.assertEqual(escape_ass_text("{\\b1}공격"), "｛＼b1｝공격")

    def test_format_ass_header_and_events(self):
        settings = SubtitleSettings(font_name="Noto, Sans", font_size=62, margin_v=260)
        output = OutputSettings(width=1080, height=1920, fps=30)
        cues = [Cue(0.0, 1.5, ("첫 줄", "둘째 줄"))]
        ass = format_ass(cues, settings, output)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("Style: Default,Noto Sans,62,", ass)
        self.assertIn(",2,60,60,260,1", ass)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.50,Default,,0,0,0,,첫 줄\\N둘째 줄", ass)


if __name__ == "__main__":
    unittest.main()
