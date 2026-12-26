#!/usr/bin/env python3
"""Generate local demo assets (BGM + gradient backgrounds) for the full sample script.

Everything is synthesized locally with ffmpeg lavfi — no downloads, no third-party
rights. Usage:

    python3 scripts/make_demo_assets.py [--out examples/assets] [--ffmpeg ffmpeg]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PALETTES = {
    "bg_hook.png": ("0x1F3A5F", "0x0A0F1A"),
    "bg_mid.png": ("0x155E63", "0x081416"),
    "bg_cta.png": ("0x5F2A1F", "0x160B08"),
}


def _run(argv: list[str]) -> None:
    completed = subprocess.run(argv, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        sys.stderr.write(completed.stderr[-800:] + "\n")
        raise SystemExit(f"command failed ({completed.returncode}): {argv[0]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create local demo BGM and background images with ffmpeg.")
    parser.add_argument("--out", default="examples/assets", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    args = parser.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    bgm_path = out / "demo_bgm.wav"
    bgm_filter = (
        "sine=frequency=220:sample_rate=44100:duration=12[a];"
        "sine=frequency=277.18:sample_rate=44100:duration=12[b];"
        "sine=frequency=329.63:sample_rate=44100:duration=12[c];"
        "[a][b][c]amix=inputs=3:normalize=0,volume=0.12,afade=t=in:st=0:d=1,afade=t=out:st=10:d=2"
    )
    _run(
        [
            args.ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-filter_complex",
            bgm_filter,
            "-ac",
            "2",
            "-ar",
            "44100",
            str(bgm_path),
        ]
    )
    for name, (c0, c1) in PALETTES.items():
        source = (
            f"gradients=s={args.width}x{args.height}:c0={c0}:c1={c1}:"
            f"x0=0:y0=0:x1={args.width}:y1={args.height}:duration=1:speed=0"
        )
        _run(
            [
                args.ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                source,
                "-frames:v",
                "1",
                str(out / name),
            ]
        )
    print(f"created: {bgm_path} and {len(PALETTES)} backgrounds in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
