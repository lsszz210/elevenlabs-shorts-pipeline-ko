"""Thumbnail template: dependency-free SVG plus an optional ffmpeg PNG render."""

from __future__ import annotations

import html
import os
import shutil
import subprocess
from pathlib import Path

from .models import ThumbnailSettings
from .video import escape_filter_value

_SVG_FONT = "'Noto Sans KR', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif"
_KR_FONT_HINTS = ("cjk", "nanum", "gothic", "malgun", "korean", "noto sans kr")


def wrap_text(text: str, max_chars: int) -> list[str]:
    """Wrap text into lines of at most ``max_chars`` characters (word-aware)."""
    if max_chars < 1:
        raise ValueError("max_chars must be >= 1")
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        while len(word) > max_chars:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:max_chars])
            word = word[max_chars:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= max_chars:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def render_thumbnail_svg(
    settings: ThumbnailSettings,
    *,
    title: str,
    width: int = 1080,
    height: int = 1920,
) -> str:
    """Return a 9:16 SVG thumbnail template (headline, badge, subheadline)."""
    headline = (settings.headline or title).strip()
    lines = wrap_text(headline, 10)[:3]
    headline_size = 112 if len(lines) == 1 else (94 if len(lines) == 2 else 78)
    line_height = int(headline_size * 1.18)
    block_height = line_height * len(lines)
    block_top = int(height * 0.56) - block_height // 2 + height // 8
    accent = settings.accent_color

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(headline, quote=True)}">',
        "  <defs>",
        '    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">',
        '      <stop offset="0%" stop-color="#1b2a41"/>',
        '      <stop offset="100%" stop-color="#0a0f18"/>',
        "    </linearGradient>",
        "  </defs>",
        f'  <rect width="{width}" height="{height}" fill="url(#bg)"/>',
        f'  <rect x="0" y="{int(height * 0.52)}" width="{width}" height="{int(height * 0.48)}" '
        'fill="#000000" opacity="0.58"/>',
        f'  <rect x="{int(width * 0.07)}" y="{int(height * 0.47)}" width="{int(width * 0.12)}" '
        f'height="10" fill="{accent}"/>',
    ]
    if settings.badge:
        badge = html.escape(settings.badge)
        badge_width = min(width - 140, 52 + 30 * len(settings.badge))
        parts.append(
            f'  <rect x="{int(width * 0.07)}" y="{int(height * 0.485)}" width="{badge_width}" height="78" '
            f'rx="39" fill="{accent}"/>'
        )
        parts.append(
            f'  <text x="{int(width * 0.07) + 28}" y="{int(height * 0.485) + 52}" font-size="40" '
            f'font-weight="800" font-family="{_SVG_FONT}" fill="#0a0f18">{badge}</text>'
        )
    for index, line in enumerate(lines):
        y = block_top + index * line_height
        parts.append(
            f'  <text x="{width // 2}" y="{y}" text-anchor="middle" font-size="{headline_size}" '
            f'font-weight="900" font-family="{_SVG_FONT}" fill="#ffffff" stroke="#000000" '
            f'stroke-width="10" paint-order="stroke">{html.escape(line)}</text>'
        )
    if settings.subheadline:
        parts.append(
            f'  <text x="{width // 2}" y="{int(height * 0.89)}" text-anchor="middle" font-size="52" '
            f'font-weight="700" font-family="{_SVG_FONT}" fill="{accent}">'
            f"{html.escape(settings.subheadline)}</text>"
        )
    parts.append("</svg>\n")
    return "\n".join(parts)


def build_thumbnail_png_command(
    *,
    ffmpeg: str,
    background: str,
    headline_file: str | None,
    subheadline_file: str | None,
    badge_file: str | None,
    font_file: str,
    out_file: str,
    width: int,
    height: int,
    accent_color: str,
) -> list[str]:
    """Build an ffmpeg drawtext command that rasterises the thumbnail to PNG.

    Text is passed via ``textfile=`` (written as UTF-8) so no drawtext escaping
    of Korean punctuation is needed. Relative paths are resolved against the
    output directory because the command is executed with ``cwd=out_dir``.
    """
    font = escape_filter_value(font_file)
    accent = "0x" + accent_color.lstrip("#")
    box_top = int(height * 0.58)
    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
        f"drawbox=x=0:y={box_top}:w={width}:h={height - box_top}:color=black@0.55:t=fill",
    ]
    if badge_file:
        filters.append(
            f"drawbox=x={int(width * 0.07)}:y={int(height * 0.47)}:w={int(width * 0.34)}:h=84:"
            f"color={accent}:t=fill"
        )
        filters.append(
            f"drawtext=fontfile='{font}':textfile={badge_file}:fontcolor=black:fontsize=44:"
            f"x={int(width * 0.07) + 28}:y={int(height * 0.47) + 18}"
        )
    if headline_file:
        filters.append(
            f"drawtext=fontfile='{font}':textfile={headline_file}:fontcolor=white:fontsize=96:"
            f"borderw=6:bordercolor=black:x=(w-text_w)/2:y={int(height * 0.62)}:line_spacing=16"
        )
    if subheadline_file:
        filters.append(
            f"drawtext=fontfile='{font}':textfile={subheadline_file}:fontcolor={accent}:fontsize=52:"
            f"borderw=4:bordercolor=black:x=(w-text_w)/2:y={int(height * 0.87)}"
        )
    return [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        background,
        "-vf",
        ",".join(filters),
        "-frames:v",
        "1",
        out_file,
    ]


def find_korean_font(explicit: str = "") -> str:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_font = os.environ.get("SHORTS_FONT_FILE", "")
    if env_font:
        candidates.append(env_font)
    candidates.extend(
        [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
            "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
            "/Library/Fonts/AppleSDGothicNeo.ttc",
            "/System/Library/Fonts/AppleSDGothicNeo.ttc",
            "C:/Windows/Fonts/malgun.ttf",
        ]
    )
    for candidate in candidates:
        if candidate and Path(candidate).expanduser().is_file():
            return str(Path(candidate).expanduser())
    if shutil.which("fc-match"):
        try:
            completed = subprocess.run(
                ["fc-match", "-f", "%{file}", "Noto Sans CJK KR"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            path = completed.stdout.strip()
            if path and Path(path).is_file() and any(hint in path.lower() for hint in _KR_FONT_HINTS):
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def font_family_name(font_file: str) -> str:
    """Return the primary family name of a font file via fc-query ('' when unavailable)."""
    if not font_file or not shutil.which("fc-query"):
        return ""
    try:
        completed = subprocess.run(
            ["fc-query", "-f", "%{family}", font_file],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    output = completed.stdout.strip()
    if not output:
        return ""
    return output.split(",")[0].strip()


def font_family_available(name: str) -> bool:
    """True when fontconfig resolves ``name`` to a font whose own family matches it."""
    if not name or not shutil.which("fc-match"):
        return True  # cannot inspect fontconfig here; trust the configured name
    try:
        completed = subprocess.run(
            ["fc-match", "-f", "%{family}", name],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return True
    families = [part.strip().lower() for part in completed.stdout.split(",") if part.strip()]
    return name.strip().lower() in families


def resolve_subtitle_font(configured: str, font_file: str) -> tuple[str, str | None]:
    """Pick a subtitle font family that libass can actually load on this machine.

    Returns ``(family, warning_or_None)``. When ``configured`` is not installed,
    falls back to the family name of the Korean font file found for thumbnails.
    """
    if not configured:
        return configured, None
    if font_family_available(configured):
        return configured, None
    family = font_family_name(font_file) if font_file else ""
    if family:
        return family, f"subtitle font '{configured}' not installed; using '{family}' from {Path(font_file).name}"
    return configured, (
        f"subtitle font '{configured}' not installed and no fallback Korean font was found; "
        "subtitles may render as empty boxes"
    )
