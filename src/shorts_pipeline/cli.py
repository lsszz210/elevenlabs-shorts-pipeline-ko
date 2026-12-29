"""Command line interface: ``shorts-pipeline run | validate``."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Sequence

from . import __version__
from .config import load_config
from .models import ScriptError, load_script
from .pipeline import run_pipeline
from .timing import estimate_duration
from .tts import TtsError
from .video import RenderError


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shorts-pipeline",
        description=(
            "Korean YouTube Shorts pipeline: script JSON -> ElevenLabs TTS with timestamps -> "
            "SRT/ASS subtitles -> BGM fade-out -> ffmpeg 9:16 render -> thumbnail. "
            "Mock mode needs no API key."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Run the pipeline (mock voice needs no API key)")
    run.add_argument("--script", required=True, help="Path to the script JSON")
    run.add_argument("--config", default=None, help="Path to the TOML config (optional)")
    run.add_argument("--out", default="out/short", help="Output directory")
    run.add_argument("--mode", choices=("mock", "live"), default="mock")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and plan: no TTS call and no ffmpeg render; writes subtitles, SVG and manifest",
    )
    run.add_argument("--api-key-env", default="ELEVENLABS_API_KEY", help="Environment variable holding the API key")
    run.add_argument("--quiet", action="store_true", help="Do not print stage progress to stderr")

    validate = sub.add_parser("validate", help="Validate a script (and optional config) without running")
    validate.add_argument("--script", required=True)
    validate.add_argument("--config", default=None)

    return parser


def _cmd_validate(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    script = load_script(args.script)
    raw = sum(estimate_duration(scene.text) for scene in script.scenes) + script.narration_gap_seconds * (
        len(script.scenes) - 1
    )
    final = raw / script.voice.atempo
    print(f"OK: slug={script.slug} scenes={len(script.scenes)} language={script.language}")
    print(f"estimated narration: raw={raw:.1f}s atempo={script.voice.atempo} final={final:.1f}s")
    print(
        f"bgm={'yes' if script.bgm.file else 'no'} fade_out={script.bgm.fade_out_seconds}s | "
        f"subtitles max_chars={script.subtitles.max_chars} max_lines={script.subtitles.max_lines} | "
        f"output={script.output.width}x{script.output.height}@{script.output.fps}fps | ffmpeg={config.ffmpeg}"
    )
    print(
        f"wrap_mode={script.subtitles.wrap_mode} | bgm curve={script.bgm.fade_curve} duck={script.bgm.duck} | "
        f"loudnorm={'on' if script.output.loudnorm.enabled else 'off'}"
    )
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    script = load_script(args.script)
    api_key = os.environ.get(args.api_key_env, "") if args.mode == "live" else ""
    progress = None
    if not args.quiet:
        def progress(message: str) -> None:
            print(message, file=sys.stderr)

    manifest = run_pipeline(
        script,
        config,
        args.out,
        mode=args.mode,
        dry_run=args.dry_run,
        api_key=api_key,
        progress=progress,
    )
    files = manifest["files"]
    written = [name for name, value in files.items() if value]
    print(
        f"mode: {manifest['mode']}{' (dry-run)' if manifest['dry_run'] else ''}  "
        f"simulated: {manifest['simulated']}  duration: {manifest['total_seconds']}s  cues: {manifest['cues']}"
    )
    print("files: " + ", ".join(written))
    for warning in manifest["warnings"]:
        print(f"warning: {warning}")
    if manifest["dry_run"]:
        print("dry-run: no TTS call and no ffmpeg render executed; planned command saved in manifest.json")
    if manifest["simulated"]:
        print("NOTE: mock run — synthetic tone audio (not a real voice)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            return _cmd_validate(args)
        if args.command == "run":
            return _cmd_run(args)
    except (ScriptError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (TtsError, RenderError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.error("unknown command")
    return 2
