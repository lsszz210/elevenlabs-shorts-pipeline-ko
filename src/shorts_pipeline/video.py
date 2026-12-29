"""ffmpeg video composition: vertical background, subtitles burn-in, audio mix, encode."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .audio import SAMPLE_RATE, build_audio_graph
from .models import BgmSettings, OutputSettings


class RenderError(RuntimeError):
    """Raised when an ffmpeg step fails."""


@dataclass(frozen=True)
class BackgroundSegment:
    path: Path
    duration_seconds: float


def escape_filter_value(value: str) -> str:
    """Escape a path/value used inside an ffmpeg filtergraph option."""
    return (
        value.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def escape_concat_path(value: str) -> str:
    """Escape a path for a concat-demuxer ``file`` directive."""
    return value.replace("'", "'\\''")


def write_concat_list(
    segments: Sequence[BackgroundSegment],
    list_path: str | Path,
    *,
    relative_to: str | Path | None = None,
) -> str:
    """Write an ffconcat script listing background images and their display durations."""
    if not segments:
        raise ValueError("at least one background segment is required")
    for segment in segments:
        if segment.duration_seconds <= 0:
            raise ValueError("background duration must be positive")
    target = Path(list_path)
    base = Path(relative_to) if relative_to is not None else target.parent
    lines = ["ffconcat version 1.0"]
    names: list[str] = []
    for segment in segments:
        try:
            relative = os.path.relpath(segment.path, start=base)
        except ValueError:
            relative = str(segment.path)
        relative = relative.replace(os.sep, "/")
        names.append(relative)
        lines.append(f"file '{escape_concat_path(relative)}'")
        lines.append(f"duration {segment.duration_seconds:.3f}")
    # The concat demuxer ignores the duration after the last entry unless it is listed again.
    lines.append(f"file '{escape_concat_path(names[-1])}'")
    text = "\n".join(lines) + "\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text


def build_video_filter(
    output: OutputSettings,
    *,
    subtitles_file: str | None = None,
    fonts_dir: str | None = None,
) -> str:
    """Background scale/crop/blur → fps → yuv420p → optional burned-in ASS subtitles.

    ``fonts_dir`` is handed to libass (``fontsdir=``) so the Korean font file is
    loaded even when fontconfig is missing or lacks the configured family name.
    """
    width, height = output.width, output.height
    chain = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    )
    if output.background_blur > 0:
        chain += f",boxblur={output.background_blur}:2"
    chain += (
        f",eq=brightness={output.background_brightness:.2f}"
        f",fps={output.fps},format=yuv420p,setsar=1"
    )
    if subtitles_file:
        chain += f",subtitles={escape_filter_value(subtitles_file)}"
        if fonts_dir:
            chain += f":fontsdir={escape_filter_value(fonts_dir)}"
    return chain + "[v]"


def build_compose_command(
    *,
    ffmpeg: str,
    bg_concat: str,
    narration: str,
    bgm_file: str | None,
    subtitles_file: str | None,
    output: OutputSettings,
    atempo: float,
    total_seconds: float,
    bgm: BgmSettings | None,
    out_file: str = "video.mp4",
    fonts_dir: str | None = None,
) -> list[str]:
    """Build the final ffmpeg command that renders the 9:16 MP4.

    Paths are expected to be relative to the working directory (the output dir)
    so the command is short, reproducible and safe to show in a manifest.
    Input 0 = background concat list, input 1 = narration WAV, input 2 = BGM.
    """
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    filters = [build_video_filter(output, subtitles_file=subtitles_file, fonts_dir=fonts_dir)]
    filters.extend(
        build_audio_graph(
            atempo=atempo,
            total_seconds=total_seconds,
            bgm=bgm if bgm_file else None,
            loudnorm=output.loudnorm if output.loudnorm.enabled else None,
        )
    )
    args = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        bg_concat,
        "-i",
        narration,
    ]
    if bgm_file:
        args += ["-stream_loop", "-1", "-i", bgm_file]
    args += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[v]",
        "-map",
        "[aout]",
        "-t",
        f"{total_seconds:.3f}",
        "-r",
        str(output.fps),
        "-c:v",
        "libx264",
        "-preset",
        output.preset,
        "-crf",
        str(output.crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        output.audio_bitrate,
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        out_file,
    ]
    return args


_BACKGROUND_PALETTES = (
    ("0x1F3A5F", "0x0A0F1A"),
    ("0x3B1F5F", "0x0F0A1A"),
    ("0x155E63", "0x081416"),
    ("0x5F2A1F", "0x160B08"),
)


def build_default_background_command(
    ffmpeg: str,
    out_file: str,
    width: int,
    height: int,
    *,
    style_index: int = 0,
) -> list[str]:
    """Generate a gradient background PNG with ffmpeg's lavfi ``gradients`` source."""
    c0, c1 = _BACKGROUND_PALETTES[style_index % len(_BACKGROUND_PALETTES)]
    source = (
        f"gradients=s={width}x{height}:c0={c0}:c1={c1}:x0=0:y0=0:x1={width}:y1={height}"
        ":duration=1:speed=0"
    )
    return [
        ffmpeg,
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
        out_file,
    ]


def normalize_command(argv: Sequence[str], base: str | Path) -> list[str]:
    """Rewrite paths inside ``base`` to be relative, for readable manifests."""
    base_str = str(Path(base).resolve())
    normalized: list[str] = []
    for arg in argv:
        if isinstance(arg, str) and arg.startswith(base_str + os.sep):
            normalized.append(Path(arg).resolve().relative_to(Path(base_str)).as_posix())
        else:
            normalized.append(arg)
    return normalized


def run_command(argv: Sequence[str], *, cwd: str | Path | None = None, timeout: float = 900.0) -> None:
    """Run an external command; raise :class:`RenderError` with the stderr tail on failure."""
    try:
        completed = subprocess.run(
            list(argv),
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RenderError(f"command not found: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RenderError(f"command timed out after {timeout:.0f}s: {argv[0]}") from exc
    except OSError as exc:
        raise RenderError(f"could not run {argv[0]}: {exc}") from exc
    if completed.returncode != 0:
        tail = [line for line in (completed.stderr or "").strip().splitlines() if line][-8:]
        raise RenderError(
            f"command failed (exit {completed.returncode}): {argv[0]}: " + " | ".join(tail)
        )
