"""Tests for script/config models and validation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import _helpers  # noqa: E402
from _helpers import ROOT, small_script_dict  # noqa: E402
from shorts_pipeline.config import PipelineConfig, load_config, parse_config  # noqa: E402
from shorts_pipeline.models import (  # noqa: E402
    BgmSettings,
    OutputSettings,
    ScriptError,
    SubtitleSettings,
    load_script,
    parse_script,
    resolve_asset,
)


class ScriptParsingTests(unittest.TestCase):
    def test_sample_scripts_are_valid(self):
        sample = load_script(ROOT / "examples" / "script.sample.json")
        full = load_script(ROOT / "examples" / "script.full.sample.json")
        self.assertEqual(len(sample.scenes), 5)
        self.assertEqual(sample.voice.atempo, 1.08)
        self.assertEqual(sample.voice.speed, 1.0)
        self.assertEqual(full.bgm.fade_out_seconds, 2.5)
        self.assertTrue(full.bgm.file)

    def test_defaults(self):
        script = parse_script({"title": "t", "slug": "my-slug", "scenes": [{"id": "a1", "text": "hi"}]})
        self.assertEqual(script.language, "ko")
        self.assertEqual(script.voice.speed, 1.0)
        self.assertEqual(script.bgm.fade_out_seconds, 2.5)
        self.assertEqual(script.subtitles.max_chars, 16)
        self.assertEqual(script.output.width, 1080)
        self.assertEqual(script.output.height, 1920)
        self.assertIn("AI", script.disclosure)

    def test_nested_settings_parsed(self):
        script = parse_script(small_script_dict())
        self.assertIsInstance(script.bgm, BgmSettings)
        self.assertIsInstance(script.subtitles, SubtitleSettings)
        self.assertIsInstance(script.output, OutputSettings)
        self.assertEqual(script.output.width, 360)
        self.assertEqual(script.thumbnail.badge, "테스트")

    def test_base_dir_and_asset_resolution(self):
        script = parse_script(small_script_dict(), base_dir=Path("/tmp/project"))
        self.assertEqual(script.base_dir, Path("/tmp/project"))
        self.assertEqual(resolve_asset("assets/bgm.wav", Path("/tmp/project")), Path("/tmp/project/assets/bgm.wav"))
        self.assertEqual(resolve_asset("/abs/path.png", Path("/tmp/project")), Path("/abs/path.png"))
        self.assertIsNone(resolve_asset("  ", Path("/tmp/project")))

    def test_load_script_missing_and_bad_json(self):
        with self.assertRaises(ScriptError):
            load_script("/nonexistent/script.json")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{oops", encoding="utf-8")
            with self.assertRaises(ScriptError):
                load_script(path)
            path.write_text(json.dumps({"title": "", "slug": "x1", "scenes": []}), encoding="utf-8")
            with self.assertRaises(ScriptError):
                load_script(path)


class ScriptValidationTests(unittest.TestCase):
    def assertInvalid(self, mutate, fragment: str):
        data = small_script_dict()
        mutate(data)
        with self.assertRaises(ScriptError) as ctx:
            parse_script(data)
        self.assertIn(fragment, str(ctx.exception))

    def test_root_must_be_object(self):
        with self.assertRaises(ScriptError):
            parse_script([])

    def test_version_must_be_1(self):
        self.assertInvalid(lambda d: d.update(version=2), "version")

    def test_title_and_slug(self):
        self.assertInvalid(lambda d: d.update(title="   "), "title")
        self.assertInvalid(lambda d: d.update(slug="Bad Slug"), "slug")

    def test_scenes_required_and_unique(self):
        self.assertInvalid(lambda d: d.update(scenes=[]), "scenes")
        self.assertInvalid(lambda d: d["scenes"].append(dict(d["scenes"][0])), "duplicate")

    def test_scene_text_and_id(self):
        self.assertInvalid(lambda d: d["scenes"][0].update(text=" "), "text")
        self.assertInvalid(lambda d: d["scenes"][0].update(id="BAD ID"), "invalid id")
        self.assertInvalid(lambda d: d["scenes"][0].update(text="가" * 701), "700")

    def test_too_many_scenes(self):
        self.assertInvalid(
            lambda d: d.update(scenes=[{"id": f"s{i}", "text": "문장"} for i in range(13)]),
            "12",
        )

    def test_voice_ranges(self):
        self.assertInvalid(lambda d: d["voice"].update(speed=1.5), "speed")
        self.assertInvalid(lambda d: d["voice"].update(atempo=3.0), "atempo")
        self.assertInvalid(lambda d: d["voice"].update(stability=1.5), "stability")
        self.assertInvalid(lambda d: d["voice"].update(use_speaker_boost="yes"), "boolean")

    def test_bgm_ranges(self):
        self.assertInvalid(lambda d: d["bgm"].update(fade_out_seconds=0.1), "fade_out_seconds")
        self.assertInvalid(lambda d: d["bgm"].update(volume_db=5), "volume_db")

    def test_subtitles_ranges(self):
        self.assertInvalid(lambda d: d["subtitles"].update(max_chars=2), "max_chars")
        self.assertInvalid(lambda d: d["subtitles"].update(max_lines=5), "max_lines")

    def test_output_ranges(self):
        self.assertInvalid(lambda d: d["output"].update(preset="nope"), "preset")
        self.assertInvalid(lambda d: d["output"].update(fps=120), "fps")
        self.assertInvalid(lambda d: d["output"].update(crf=99), "crf")

    def test_thumbnail_color_and_hashtags(self):
        self.assertInvalid(lambda d: d["thumbnail"].update(accent_color="yellow"), "accent_color")
        self.assertInvalid(lambda d: d.update(hashtags=["ok", ""]), "hashtags")


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        config = PipelineConfig()
        self.assertEqual(config.ffmpeg, "ffmpeg")
        self.assertEqual(config.elevenlabs_api_base, "https://api.elevenlabs.io")
        self.assertEqual(config.tts_timeout_seconds, 60.0)
        self.assertEqual(load_config(None), config)

    def test_load_sample_config(self):
        config = load_config(ROOT / "examples" / "pipeline.sample.toml")
        self.assertEqual(config.ffmpeg, "ffmpeg")
        self.assertEqual(config.elevenlabs_api_base, "https://api.elevenlabs.io")

    def test_parse_config_values(self):
        config = parse_config(
            {
                "paths": {"ffmpeg": "/opt/ffmpeg"},
                "elevenlabs": {"api_base": "https://example.test/", "timeout_seconds": 12},
                "fonts": {"default_font_file": "/tmp/font.ttf"},
            }
        )
        self.assertEqual(config.ffmpeg, "/opt/ffmpeg")
        self.assertEqual(config.elevenlabs_api_base, "https://example.test")
        self.assertEqual(config.tts_timeout_seconds, 12.0)
        self.assertEqual(config.default_font_file, "/tmp/font.ttf")

    def test_invalid_config(self):
        with self.assertRaises(ScriptError):
            parse_config({"elevenlabs": {"api_base": "ftp://x"}})
        with self.assertRaises(ScriptError):
            parse_config({"elevenlabs": {"timeout_seconds": 0}})
        with self.assertRaises(ScriptError):
            parse_config({"paths": "nope"})
        with self.assertRaises(ScriptError):
            load_config("/nonexistent/config.toml")


if __name__ == "__main__":
    unittest.main()
