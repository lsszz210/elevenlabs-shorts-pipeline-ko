"""Tests for the thumbnail template and font helpers."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.models import ThumbnailSettings  # noqa: E402
from shorts_pipeline import thumbnail as thumb  # noqa: E402
from shorts_pipeline.thumbnail import (  # noqa: E402
    build_thumbnail_png_command,
    find_korean_font,
    render_thumbnail_svg,
    resolve_subtitle_font,
    wrap_text,
)


class WrapTextTests(unittest.TestCase):
    def test_korean_wrap(self):
        self.assertEqual(wrap_text("텀블러 냄새 없애는 3단계", 10), ["텀블러 냄새 없애는", "3단계"])
        self.assertEqual(wrap_text("가나다라마바사아자차카타", 5), ["가나다라마", "바사아자차", "카타"])

    def test_long_token_split(self):
        self.assertEqual(wrap_text("abcdefghij", 4), ["abcd", "efgh", "ij"])

    def test_empty(self):
        self.assertEqual(wrap_text("   ", 8), [""])
        with self.assertRaises(ValueError):
            wrap_text("x", 0)


class SvgTests(unittest.TestCase):
    def test_svg_contains_text_and_escapes_xml(self):
        settings = ThumbnailSettings(
            headline="텀블러 <냄새> 없애는 3단계",
            subheadline="베이킹소다 & 고무패킹",
            badge="살림 꿀팁",
            accent_color="#FFD400",
        )
        svg = render_thumbnail_svg(settings, title="fallback", width=1080, height=1920)
        self.assertIn('width="1080"', svg)
        self.assertIn('height="1920"', svg)
        self.assertIn("#FFD400", svg)
        self.assertIn("살림 꿀팁", svg)
        self.assertIn("&lt;냄새&gt;", svg)
        self.assertIn("&amp;", svg)
        self.assertTrue(svg.startswith("<svg"))

    def test_svg_uses_title_when_headline_empty(self):
        svg = render_thumbnail_svg(ThumbnailSettings(), title="제목만 있음")
        self.assertIn("제목만 있음", svg)


class PngCommandTests(unittest.TestCase):
    def test_command_contains_textfiles_and_font(self):
        cmd = build_thumbnail_png_command(
            ffmpeg="ffmpeg",
            background="backgrounds/bg_default.png",
            headline_file="thumbnail_headline.txt",
            subheadline_file="thumbnail_subheadline.txt",
            badge_file="thumbnail_badge.txt",
            font_file="/fonts/Noto Sans KR.ttf",
            out_file="thumbnail.png",
            width=1080,
            height=1920,
            accent_color="#FFD400",
        )
        self.assertEqual(cmd[0], "ffmpeg")
        self.assertEqual(cmd[-1], "thumbnail.png")
        vf = cmd[cmd.index("-vf") + 1]
        self.assertIn("textfile=thumbnail_headline.txt", vf)
        self.assertIn("textfile=thumbnail_subheadline.txt", vf)
        self.assertIn("textfile=thumbnail_badge.txt", vf)
        self.assertIn("fontfile='/fonts/Noto Sans KR.ttf'", vf)
        self.assertIn("color=0xFFD400", vf)
        self.assertEqual(cmd[cmd.index("-frames:v") + 1], "1")

    def test_command_skips_optional_textfiles(self):
        cmd = build_thumbnail_png_command(
            ffmpeg="ffmpeg",
            background="bg.png",
            headline_file=None,
            subheadline_file=None,
            badge_file=None,
            font_file="/f.ttf",
            out_file="t.png",
            width=1080,
            height=1920,
            accent_color="#000000",
        )
        vf = cmd[cmd.index("-vf") + 1]
        self.assertNotIn("drawtext", vf)
        self.assertIn("drawbox", vf)


class FontHelperTests(unittest.TestCase):
    def test_find_korean_font_explicit_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            font = Path(tmp) / "myfont.ttf"
            font.write_bytes(b"fake")
            self.assertEqual(find_korean_font(str(font)), str(font))

    def test_find_korean_font_missing_returns_string(self):
        with mock.patch.object(thumb.shutil, "which", return_value=None):
            result = find_korean_font("/nonexistent/font.ttf")
            self.assertIsInstance(result, str)

    def test_resolve_subtitle_font_keeps_available(self):
        with mock.patch.object(thumb, "font_family_available", return_value=True):
            family, warning = resolve_subtitle_font("Noto Sans KR", "/font.ttf")
            self.assertEqual(family, "Noto Sans KR")
            self.assertIsNone(warning)

    def test_resolve_subtitle_font_falls_back(self):
        with mock.patch.object(thumb, "font_family_available", return_value=False), mock.patch.object(
            thumb, "font_family_name", return_value="Noto Sans CJK KR"
        ):
            family, warning = resolve_subtitle_font("Noto Sans KR", "/usr/share/fonts/NotoSansCJKkr-Regular.ttf")
            self.assertEqual(family, "Noto Sans CJK KR")
            self.assertIn("Noto Sans KR", warning)
            self.assertIn("Noto Sans CJK KR", warning)

    def test_resolve_subtitle_font_no_fallback(self):
        with mock.patch.object(thumb, "font_family_available", return_value=False), mock.patch.object(
            thumb, "font_family_name", return_value=""
        ):
            family, warning = resolve_subtitle_font("Noto Sans KR", "")
            self.assertEqual(family, "Noto Sans KR")
            self.assertIn("boxes", warning)

    def test_resolve_subtitle_font_empty_configured(self):
        self.assertEqual(resolve_subtitle_font("", ""), ("", None))


if __name__ == "__main__":
    unittest.main()
