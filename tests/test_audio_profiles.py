"""Tests for v1.1.0 audio features: fade curves, BGM ducking, loudness normalisation."""

from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402
from _helpers import HAS_FFMPEG, small_script_dict  # noqa: E402

from shorts_pipeline.audio import (  # noqa: E402
    build_audio_graph,
    build_bgm_filter,
    build_duck_filter,
)
from shorts_pipeline.models import (  # noqa: E402
    BgmSettings,
    LoudnormSettings,
    OutputSettings,
    ScriptError,
    parse_script,
)
from shorts_pipeline.pipeline import run_pipeline  # noqa: E402
from shorts_pipeline.config import PipelineConfig  # noqa: E402
from shorts_pipeline.video import build_compose_command  # noqa: E402


class FadeCurveTests(unittest.TestCase):
    def test_default_tri_omits_curve_parameter(self):
        chain = build_bgm_filter(BgmSettings(fade_out_seconds=2.5), total_seconds=10.0)
        self.assertNotIn("curve=", chain)
        self.assertIn("afade=t=out:st=7.500:d=2.500[bgm]", chain)

    def test_custom_curve_is_applied_to_both_fades(self):
        chain = build_bgm_filter(
            BgmSettings(fade_in_seconds=0.8, fade_out_seconds=2.5, fade_curve="qsin"), total_seconds=10.0
        )
        self.assertIn("afade=t=in:st=0:d=0.800:curve=qsin", chain)
        self.assertIn("afade=t=out:st=7.500:d=2.500:curve=qsin", chain)

    def test_invalid_curve_raises_in_builder(self):
        with self.assertRaises(ValueError):
            build_bgm_filter(BgmSettings(fade_curve="bounce"), total_seconds=10.0)


class DuckingTests(unittest.TestCase):
    def test_duck_filter_uses_sidechain_compression(self):
        bgm = BgmSettings(duck=True, duck_ratio=8.0, duck_threshold_db=-26.0, duck_attack_ms=5.0, duck_release_ms=300.0)
        chain = build_duck_filter(bgm)
        self.assertIn("[bgm][narside]sidechaincompress=", chain)
        self.assertIn("threshold=0.0501", chain)
        self.assertIn("ratio=8:", chain)
        self.assertIn("attack=5:", chain)
        self.assertIn("release=300[ducked]", chain)

    def test_duck_filter_rejects_out_of_range_values(self):
        with self.assertRaises(ValueError):
            build_duck_filter(BgmSettings(duck_ratio=0.5))
        with self.assertRaises(ValueError):
            build_duck_filter(BgmSettings(duck_threshold_db=5.0))
        with self.assertRaises(ValueError):
            build_duck_filter(BgmSettings(duck_attack_ms=0))

    def test_ducking_audio_graph_splits_narration(self):
        graph = build_audio_graph(
            atempo=1.0, total_seconds=10.0, bgm=BgmSettings(duck=True, fade_out_seconds=2.5)
        )
        self.assertEqual(len(graph), 5)
        self.assertIn("[nar]asplit=2[narmix][narside]", graph[1])
        self.assertTrue(graph[2].endswith("[bgm]"))
        self.assertIn("sidechaincompress=", graph[3])
        self.assertIn("[narmix][ducked]amix=inputs=2", graph[4])
        self.assertIn("alimiter=limit=0.95[aout]", graph[4])

    def test_duck_disabled_keeps_plain_mix(self):
        graph = build_audio_graph(
            atempo=1.0, total_seconds=10.0, bgm=BgmSettings(duck=False, fade_out_seconds=2.5)
        )
        self.assertEqual(len(graph), 3)
        self.assertFalse(any("sidechaincompress" in line for line in graph))


class LoudnormTests(unittest.TestCase):
    def test_loudnorm_suffix_added_to_final_mix(self):
        graph = build_audio_graph(
            atempo=1.0,
            total_seconds=10.0,
            bgm=BgmSettings(fade_out_seconds=2.5),
            loudnorm=LoudnormSettings(enabled=True, target_lufs=-14.0, true_peak_db=-1.5, lra=11.0),
        )
        self.assertIn("alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=11[aout]", graph[-1])

    def test_loudnorm_disabled_is_absent(self):
        graph = build_audio_graph(
            atempo=1.0, total_seconds=10.0, bgm=None, loudnorm=LoudnormSettings(enabled=False)
        )
        self.assertNotIn("loudnorm", "".join(graph))
        self.assertTrue(graph[-1].endswith("[aout]"))

    def test_compose_command_carries_loudnorm_and_duck(self):
        output = OutputSettings(loudnorm=LoudnormSettings(enabled=True, target_lufs=-14.0))
        bgm = BgmSettings(fade_out_seconds=2.5, fade_in_seconds=0.8, fade_curve="hsin", duck=True)
        cmd = build_compose_command(
            ffmpeg="ffmpeg",
            bg_concat="backgrounds/concat.txt",
            narration="audio/narration_raw.wav",
            bgm_file="audio/bgm.wav",
            subtitles_file="subtitles.ass",
            output=output,
            atempo=1.0,
            total_seconds=10.0,
            bgm=bgm,
        )
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("sidechaincompress=", graph)
        self.assertIn("afade=t=out:st=7.500:d=2.500:curve=hsin[bgm]", graph)
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11[aout]", graph)


class NewSettingsValidationTests(unittest.TestCase):
    def test_new_fields_are_parsed(self):
        data = small_script_dict()
        data["bgm"].update({"fade_curve": "qsin", "duck": True, "duck_ratio": 4.0, "duck_threshold_db": -20.0})
        data["subtitles"] = {"max_chars": 20, "max_lines": 2, "font_size": 48, "margin_v": 120, "wrap_mode": "word"}
        data["output"]["loudnorm"] = {"enabled": True, "target_lufs": -16.0, "true_peak_db": -2.0, "lra": 9.0}
        script = parse_script(data)
        self.assertEqual(script.bgm.fade_curve, "qsin")
        self.assertTrue(script.bgm.duck)
        self.assertEqual(script.bgm.duck_ratio, 4.0)
        self.assertEqual(script.subtitles.wrap_mode, "word")
        self.assertTrue(script.output.loudnorm.enabled)
        self.assertEqual(script.output.loudnorm.target_lufs, -16.0)

    def test_defaults_keep_v1_behaviour(self):
        script = parse_script(small_script_dict())
        self.assertEqual(script.bgm.fade_curve, "tri")
        self.assertFalse(script.bgm.duck)
        self.assertEqual(script.subtitles.wrap_mode, "auto")
        self.assertFalse(script.output.loudnorm.enabled)

    def test_invalid_new_fields_rejected(self):
        cases = [
            (lambda d: d["subtitles"].update(wrap_mode="syllable"), "wrap_mode"),
            (lambda d: d["bgm"].update(fade_curve="bounce"), "fade_curve"),
            (lambda d: d["bgm"].update(duck="yes"), "duck"),
            (lambda d: d["bgm"].update(duck_ratio=50), "duck_ratio"),
            (lambda d: d["bgm"].update(duck_threshold_db=3), "duck_threshold_db"),
            (lambda d: d["bgm"].update(duck_attack_ms=0), "duck_attack_ms"),
            (lambda d: d["bgm"].update(duck_release_ms=1), "duck_release_ms"),
            (lambda d: d["output"].update(loudnorm={"enabled": "yes"}), "loudnorm.enabled"),
            (lambda d: d["output"].update(loudnorm={"target_lufs": -3}), "target_lufs"),
            (lambda d: d["output"].update(loudnorm={"true_peak_db": 2}), "true_peak_db"),
            (lambda d: d["output"].update(loudnorm={"lra": 0}), "lra"),
        ]
        for mutate, fragment in cases:
            with self.subTest(fragment=fragment):
                data = small_script_dict()
                mutate(data)
                with self.assertRaises(ScriptError) as ctx:
                    parse_script(data)
                self.assertIn(fragment, str(ctx.exception))


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg is required for render tests")
class RenderWithProfilesTests(unittest.TestCase):
    def test_mock_render_with_duck_and_loudnorm(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bgm_path = root / "bgm.wav"
            rate = 8000
            frames = 2 * rate
            samples = [int(4000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)]
            with wave.open(str(bgm_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(rate)
                wav_file.writeframes(struct.pack("<" + "h" * frames, *samples))
            data = small_script_dict(
                bgm={
                    "file": str(bgm_path),
                    "volume_db": -18.0,
                    "fade_out_seconds": 1.0,
                    "fade_curve": "qsin",
                    "duck": True,
                },
            )
            data["output"]["loudnorm"] = {"enabled": True}
            data["subtitles"]["wrap_mode"] = "word"
            data["scenes"][0]["text"] = "First English sentence here."
            data["scenes"][1]["text"] = "Second English sentence here."
            script = parse_script(data)
            out = root / "out"
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock")
            self.assertTrue((out / "video.mp4").exists())
            self.assertEqual(manifest["files"]["video"], "video.mp4")
            self.assertTrue(manifest["settings"]["bgm"]["duck"])
            self.assertEqual(manifest["settings"]["bgm"]["fade_curve"], "qsin")
            self.assertTrue(manifest["settings"]["output"]["loudnorm"]["enabled"])
            compose = next(" ".join(cmd) for cmd in manifest["commands"] if "-filter_complex" in cmd)
            self.assertIn("sidechaincompress=", compose)
            self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11", compose)
            ass = (out / "subtitles.ass").read_text(encoding="utf-8")
            self.assertIn("Dialogue:", ass)


if __name__ == "__main__":
    unittest.main()
