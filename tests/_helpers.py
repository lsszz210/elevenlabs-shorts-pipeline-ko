"""Shared helpers for the test suite (path setup, small scripts, CLI runner)."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from shorts_pipeline.models import Script, parse_script  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def small_script_dict(**overrides) -> dict:
    data = {
        "version": 1,
        "title": "테스트 쇼츠",
        "slug": "test-short",
        "language": "ko",
        "voice": {"voice_id": "voice-test", "atempo": 1.0},
        "narration_gap_seconds": 0.1,
        "scenes": [
            {"id": "s1", "text": "첫 번째 문장입니다."},
            {"id": "s2", "text": "두 번째 문장입니다."},
        ],
        "bgm": {"file": "", "fade_out_seconds": 1.0},
        "subtitles": {"max_chars": 12, "max_lines": 2, "font_size": 48, "margin_v": 120},
        "output": {"width": 360, "height": 640, "fps": 15, "preset": "ultrafast", "crf": 35},
        "thumbnail": {"headline": "테스트 쇼츠", "subheadline": "부제목", "badge": "테스트"},
    }
    data.update(overrides)
    return data


def small_script(**overrides) -> Script:
    return parse_script(small_script_dict(**overrides))


def run_cli(argv: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
    from shorts_pipeline.cli import main

    out, err = io.StringIO(), io.StringIO()
    base = {"ELEVENLABS_API_KEY": ""}
    if env:
        base.update(env)
    with mock.patch.dict(os.environ, base, clear=False):
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    return code, out.getvalue(), err.getvalue()


def make_test_background(path: Path) -> None:
    """Create a tiny solid PNG with ffmpeg (requires ffmpeg)."""
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x224466:s=72x128:d=1", "-frames:v", "1", str(path)],
        check=True,
    )
