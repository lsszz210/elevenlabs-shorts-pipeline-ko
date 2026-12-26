"""Tests for the pipeline orchestrator (dry-run, mock render, BGM/background, errors)."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402
from _helpers import HAS_FFMPEG, make_test_background, small_script, small_script_dict  # noqa: E402

from shorts_pipeline import pipeline as pipeline_mod  # noqa: E402
from shorts_pipeline.config import PipelineConfig  # noqa: E402
from shorts_pipeline.models import ScriptError, parse_script  # noqa: E402
from shorts_pipeline.pipeline import build_description, run_pipeline  # noqa: E402
from shorts_pipeline.tts import MockTts, TtsError, TtsResult  # noqa: E402


def write_bgm_wav(path: Path, seconds: float = 2.0, rate: int = 8000) -> None:
    frames = int(seconds * rate)
    samples = [int(5000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)]
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(struct.pack("<" + "h" * frames, *samples))


def ffprobe_video(path: Path) -> dict:
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(completed.stdout)


class DryRunTests(unittest.TestCase):
    def test_dry_run_writes_plan_without_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            script = small_script(voice={"voice_id": "", "atempo": 1.08})
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock", dry_run=True)
            self.assertTrue(manifest["dry_run"])
            self.assertTrue(manifest["simulated"])
            self.assertEqual(manifest["mode"], "mock")
            self.assertEqual(manifest["alignment"], "estimated")
            self.assertEqual(len(manifest["timeline"]), 2)
            self.assertIsNone(manifest["files"]["video"])
            self.assertIsNone(manifest["files"]["thumbnail_png"])
            self.assertTrue((out / "subtitles.srt").exists())
            self.assertTrue((out / "subtitles.ass").exists())
            self.assertTrue((out / "thumbnail.svg").exists())
            self.assertTrue((out / "description.txt").exists())
            self.assertTrue((out / "backgrounds" / "concat.txt").exists())
            self.assertTrue((out / "manifest.json").exists())
            self.assertFalse((out / "video.mp4").exists())
            self.assertEqual(manifest["commands"], [])
            self.assertIsInstance(manifest["planned_command"], list)
            self.assertIn("-filter_complex", manifest["planned_command"])
            self.assertIn("MOCK RUN", manifest["disclaimer"])
            on_disk = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(on_disk["total_seconds"], manifest["total_seconds"])

    def test_live_dry_run_needs_no_key_or_voice(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = small_script(voice={"voice_id": "", "atempo": 1.0})
            manifest = run_pipeline(script, PipelineConfig(), tmp, mode="live", dry_run=True)
            self.assertEqual(manifest["mode"], "live")
            self.assertFalse(manifest["simulated"])
            self.assertTrue(manifest["dry_run"])
            self.assertEqual(manifest["alignment"], "estimated")
            self.assertNotIn("disclaimer", manifest)


class PipelineErrorTests(unittest.TestCase):
    def test_live_without_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(TtsError):
                run_pipeline(small_script(), PipelineConfig(), tmp, mode="live", dry_run=False, api_key="")

    def test_live_without_voice_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = small_script(voice={"voice_id": "", "atempo": 1.0})
            with self.assertRaises(ScriptError):
                run_pipeline(script, PipelineConfig(), tmp, mode="live", dry_run=False, api_key="key")

    def test_invalid_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                run_pipeline(small_script(), PipelineConfig(), tmp, mode="other")

    def test_missing_bgm_and_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = small_script(bgm={"file": "nope.wav", "fade_out_seconds": 1.0})
            with self.assertRaises(ScriptError):
                run_pipeline(script, PipelineConfig(), tmp, mode="mock", dry_run=True)
        with tempfile.TemporaryDirectory() as tmp:
            data = small_script_dict()
            data["scenes"][0]["background"] = "nope.png"
            script = parse_script(data)
            with self.assertRaises(ScriptError):
                run_pipeline(script, PipelineConfig(), tmp, mode="mock", dry_run=True)

    def test_unsupported_background_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            bogus = Path(tmp) / "bg.txt"
            bogus.write_text("x", encoding="utf-8")
            data = small_script_dict()
            data["scenes"][0]["background"] = str(bogus)
            with self.assertRaises(ScriptError):
                run_pipeline(parse_script(data), PipelineConfig(), Path(tmp) / "o", mode="mock", dry_run=True)


class DescriptionTests(unittest.TestCase):
    def test_description_parts(self):
        data = small_script_dict(
            description_hook="후킹 문장",
            disclosure="음성은 AI로 합성했습니다.",
            hashtags=["#하나", "#둘"],
            cta="프로필 확인",
        )
        text = build_description(parse_script(data))
        self.assertEqual(text, "후킹 문장\n\n음성은 AI로 합성했습니다.\n\n#하나 #둘\n\n프로필 확인\n")

    def test_empty_description(self):
        data = small_script_dict(description_hook="", disclosure="", hashtags=[], cta="")
        self.assertEqual(build_description(parse_script(data)), "\n")


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg is required for render tests")
class MockRenderTests(unittest.TestCase):
    def test_full_mock_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            script = small_script(voice={"voice_id": "", "atempo": 1.0})
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock")
            self.assertFalse(manifest["dry_run"])
            self.assertTrue(manifest["simulated"])
            self.assertEqual(manifest["files"]["video"], "video.mp4")
            video = out / "video.mp4"
            self.assertTrue(video.exists())
            self.assertGreater(video.stat().st_size, 2000)
            info = ffprobe_video(video)
            video_stream = next(s for s in info["streams"] if s["codec_type"] == "video")
            audio_stream = next(s for s in info["streams"] if s["codec_type"] == "audio")
            self.assertEqual(int(video_stream["width"]), 360)
            self.assertEqual(int(video_stream["height"]), 640)
            self.assertEqual(video_stream["codec_name"], "h264")
            self.assertEqual(audio_stream["codec_name"], "aac")
            duration = float(info["format"]["duration"])
            self.assertAlmostEqual(duration, manifest["total_seconds"], delta=0.3)
            # subtitles, description, manifest are present
            ass = (out / "subtitles.ass").read_text(encoding="utf-8")
            self.assertIn("Dialogue:", ass)
            self.assertIn("음성은 AI로 합성했습니다.", (out / "description.txt").read_text(encoding="utf-8"))
            self.assertTrue((out / "thumbnail.svg").exists())
            # commands: default background generation + compose (plus optional thumbnail)
            joined = [" ".join(cmd) for cmd in manifest["commands"]]
            self.assertTrue(any("-filter_complex" in line for line in joined))
            self.assertTrue(any("gradients=" in line for line in joined))

    def test_mock_render_with_bgm_and_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bg = root / "bg.png"
            bgm = root / "bgm.wav"
            make_test_background(bg)
            write_bgm_wav(bgm, seconds=2.0)
            data = small_script_dict(
                voice={"voice_id": "", "atempo": 1.08},
                bgm={"file": str(bgm), "volume_db": -18.0, "fade_in_seconds": 0.5, "fade_out_seconds": 1.0},
            )
            data["scenes"][0]["background"] = str(bg)
            script = parse_script(data)
            out = root / "out"
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock")
            self.assertTrue(manifest["settings"]["bgm"]["enabled"])
            compose = next(" ".join(cmd) for cmd in manifest["commands"] if "-filter_complex" in cmd)
            self.assertIn("-stream_loop -1 -i audio/bgm.wav", compose)
            self.assertIn("afade=t=out:st=", compose)
            self.assertIn("amix=inputs=2", compose)
            self.assertIn("atempo=1.08", compose)
            self.assertTrue((out / "video.mp4").exists())
            self.assertTrue((out / "audio" / "bgm.wav").exists())
            self.assertTrue((out / "backgrounds" / "bg_01.png").exists())
            self.assertEqual(manifest["files"]["video"], "video.mp4")

    def test_alignment_mismatch_warns_and_falls_back(self):
        real_mock = MockTts(sample_rate=8000)

        class NoAlignmentMock:
            simulated = True

            def synthesize(self, text, *, language="ko", voice=None, seed=""):
                result = real_mock.synthesize(text, language=language, seed=seed)
                return TtsResult(
                    audio_bytes=result.audio_bytes,
                    audio_ext="wav",
                    duration_seconds=result.duration_seconds,
                    alignment=None,
                    simulated=True,
                )

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            with mock.patch.object(pipeline_mod, "MockTts", return_value=NoAlignmentMock()):
                manifest = run_pipeline(small_script(), PipelineConfig(), out, mode="mock")
            self.assertTrue(any("alignment" in warning for warning in manifest["warnings"]))
            self.assertEqual(manifest["alignment"], "estimated")
            self.assertTrue((out / "video.mp4").exists())


if __name__ == "__main__":
    unittest.main()
