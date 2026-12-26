"""Tests for the CLI."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402
from _helpers import HAS_FFMPEG, ROOT, run_cli, small_script_dict  # noqa: E402

SAMPLE = str(ROOT / "examples" / "script.sample.json")
CONFIG = str(ROOT / "examples" / "pipeline.sample.toml")


class CliTests(unittest.TestCase):
    def test_validate_sample(self):
        code, out, err = run_cli(["validate", "--script", SAMPLE, "--config", CONFIG])
        self.assertEqual(code, 0, err)
        self.assertIn("OK: slug=tumbler-clean-3steps scenes=5", out)
        self.assertIn("atempo=1.08", out)

    def test_validate_missing_file(self):
        code, _, err = run_cli(["validate", "--script", "/nonexistent/script.json"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_validate_invalid_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps({"title": "x", "slug": "x1", "scenes": []}), encoding="utf-8")
            code, _, err = run_cli(["validate", "--script", str(path)])
            self.assertEqual(code, 2)
            self.assertIn("scenes", err)

    def test_dry_run_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "dry"
            code, out, err = run_cli(
                ["run", "--script", SAMPLE, "--config", CONFIG, "--out", str(out_dir), "--mode", "mock", "--dry-run", "--quiet"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("mode: mock (dry-run)", out)
            self.assertIn("dry-run:", out)
            self.assertIn("NOTE: mock run", out)
            self.assertEqual(err, "")
            self.assertTrue((out_dir / "manifest.json").exists())
            self.assertFalse((out_dir / "video.mp4").exists())

    def test_dry_run_progress_when_not_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli(
                ["run", "--script", SAMPLE, "--config", CONFIG, "--out", tmp, "--mode", "mock", "--dry-run"]
            )
            self.assertEqual(code, 0)
            self.assertIn("subtitles: building cues", err)

    def test_live_without_key_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = run_cli(
                ["run", "--script", SAMPLE, "--config", CONFIG, "--out", tmp, "--mode", "live", "--quiet"]
            )
            self.assertEqual(code, 1)
            self.assertIn("ELEVENLABS_API_KEY", err)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg required for render")
    def test_mock_run_temp_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script_path = root / "script.json"
            script_path.write_text(json.dumps(small_script_dict(), ensure_ascii=False), encoding="utf-8")
            out_dir = root / "out"
            code, out, err = run_cli(
                ["run", "--script", str(script_path), "--out", str(out_dir), "--mode", "mock", "--quiet"]
            )
            self.assertEqual(code, 0, err)
            self.assertIn("mode: mock  simulated: True", out)
            self.assertTrue((out_dir / "video.mp4").exists())
            self.assertIn("video", out)


if __name__ == "__main__":
    unittest.main()
