"""Tests for the v1.1.0 English sample script (word wrap, ducking, loudnorm)."""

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
from _helpers import ROOT, run_cli  # noqa: E402

from shorts_pipeline.config import PipelineConfig  # noqa: E402
from shorts_pipeline.models import load_script  # noqa: E402
from shorts_pipeline.pipeline import run_pipeline  # noqa: E402

EN_SAMPLE = ROOT / "examples" / "script.en.sample.json"
CONFIG = str(ROOT / "examples" / "pipeline.sample.toml")


def _ass_lines(path: Path) -> list[str]:
    lines: list[str] = []
    for row in path.read_text(encoding="utf-8").splitlines():
        if row.startswith("Dialogue:"):
            text = row.split(",", 9)[-1]
            lines.extend(text.split("\\N"))
    return lines


class EnglishSampleTests(unittest.TestCase):
    def test_sample_loads_with_new_options(self):
        script = load_script(EN_SAMPLE)
        self.assertEqual(script.language, "en")
        self.assertEqual(script.slug, "tumbler-clean-3steps-en")
        self.assertEqual(len(script.scenes), 5)
        self.assertEqual(script.subtitles.wrap_mode, "word")
        self.assertEqual(script.bgm.fade_curve, "qsin")
        self.assertTrue(script.bgm.duck)
        self.assertTrue(script.output.loudnorm.enabled)
        self.assertEqual(script.output.loudnorm.target_lufs, -14.0)
        self.assertTrue(script.disclosure)
        self.assertIn("AI", script.disclosure)

    def test_cli_validate_reports_new_settings(self):
        code, out, err = run_cli(["validate", "--script", str(EN_SAMPLE), "--config", CONFIG])
        self.assertEqual(code, 0, err)
        self.assertIn("OK: slug=tumbler-clean-3steps-en scenes=5 language=en", out)
        self.assertIn("wrap_mode=word", out)
        self.assertIn("curve=qsin duck=True", out)
        self.assertIn("loudnorm=on", out)

    def test_dry_run_word_wraps_subtitles(self):
        script = load_script(EN_SAMPLE)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock", dry_run=True)
            self.assertTrue(manifest["dry_run"])
            self.assertEqual(manifest["settings"]["subtitles"]["wrap_mode"], "word")
            self.assertGreaterEqual(manifest["cues"], 5)
            lines = _ass_lines(out / "subtitles.ass")
            self.assertTrue(lines)
            scene_tokens = set()
            for scene in script.scenes:
                scene_tokens.update(token.strip(".,!?;:") for token in scene.text.split())
            for line in lines:
                self.assertLessEqual(len(line), script.subtitles.max_chars, line)
                for token in line.split():
                    self.assertIn(token.strip(".,!?;:"), scene_tokens, f"word split across lines: {token!r} in {line!r}")
            planned = " ".join(manifest["planned_command"])
            self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11", planned)
            # the sample ships without a BGM file, so ducking only activates once one is supplied
            self.assertTrue(manifest["settings"]["bgm"]["duck"])
            self.assertNotIn("sidechaincompress", planned)
            self.assertNotIn("curve=qsin", planned)

    def test_dry_run_with_bgm_applies_ducking_and_curve(self):
        data = json.loads(EN_SAMPLE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bgm_path = root / "bgm.wav"
            rate = 8000
            frames = rate
            samples = [int(4000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(frames)]
            with wave.open(str(bgm_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(rate)
                wav_file.writeframes(struct.pack("<" + "h" * frames, *samples))
            data["bgm"]["file"] = str(bgm_path)
            script_path = root / "en.json"
            script_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            script = load_script(script_path)
            out = root / "out"
            manifest = run_pipeline(script, PipelineConfig(), out, mode="mock", dry_run=True)
            planned = " ".join(manifest["planned_command"])
            self.assertIn("sidechaincompress=", planned)
            self.assertIn("afade=t=out:", planned)
            self.assertIn(":curve=qsin", planned)
            self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=11", planned)


if __name__ == "__main__":
    unittest.main()
