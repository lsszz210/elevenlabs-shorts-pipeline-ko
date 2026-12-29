"""Subtitle cue building (from character alignment) and SRT/ASS rendering."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import OutputSettings, Scene, SubtitleSettings
from .timing import Alignment, estimate_alignment


@dataclass(frozen=True)
class SceneTiming:
    """One scene on the raw (pre-atempo) narration timeline."""

    scene: Scene
    offset_raw: float
    duration_raw: float
    alignment: Alignment


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    lines: tuple[str, ...]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def _has_hangul(text: str) -> bool:
    return any("\uac00" <= char <= "\ud7a3" or "\u3130" <= char <= "\u318f" for char in text)


def resolve_wrap_mode(text: str, wrap_mode: str = "auto") -> str:
    """Return ``char`` or ``word`` for ``text``.

    ``char`` wrapping (hard cut at ``max_chars``) suits Hangul, where breaking a
    syllable is normal. ``word`` wrapping keeps Latin words whole and is used
    automatically for text without Hangul (English scripts, URLs, codes).
    """
    if wrap_mode == "char":
        return "char"
    if wrap_mode == "word":
        return "word"
    if wrap_mode != "auto":
        raise ValueError(f"unknown wrap_mode: {wrap_mode!r} (expected auto, char or word)")
    return "char" if _has_hangul(text) else "word"


def _wrap_lines_char(text: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    """Wrap ``text[start:end]`` into line spans of at most ``max_chars`` characters."""
    lines: list[tuple[int, int]] = []
    index = start
    while index < end:
        while index < end and text[index].isspace():
            index += 1
        if index >= end:
            break
        if end - index <= max_chars:
            lines.append((index, end))
            break
        cut: int | None = None
        for probe in range(min(end, index + max_chars), index, -1):
            if text[probe - 1].isspace():
                cut = probe - 1
                break
        if cut is None:
            cut = min(end, index + max_chars)
            lines.append((index, cut))
            index = cut
            continue
        lines.append((index, cut))
        index = cut + 1
    return lines


def _tokens(text: str, start: int, end: int) -> list[tuple[int, int]]:
    tokens: list[tuple[int, int]] = []
    index = start
    while index < end:
        while index < end and text[index].isspace():
            index += 1
        if index >= end:
            break
        token_end = index
        while token_end < end and not text[token_end].isspace():
            token_end += 1
        tokens.append((index, token_end))
        index = token_end
    return tokens


def _wrap_lines_word(text: str, start: int, end: int, max_chars: int) -> list[tuple[int, int]]:
    """Wrap ``text[start:end]`` at word boundaries, never splitting a Latin word."""
    lines: list[tuple[int, int]] = []
    line_start: int | None = None
    line_end: int | None = None
    for token_start, token_end in _tokens(text, start, end):
        if token_end - token_start > max_chars:
            if line_start is not None and line_end is not None:
                lines.append((line_start, line_end))
                line_start = line_end = None
            # A single token longer than a line (e.g. a URL): hard split as a last resort.
            index = token_start
            while index < token_end:
                cut = min(token_end, index + max_chars)
                lines.append((index, cut))
                index = cut
            continue
        if line_start is None or line_end is None:
            line_start, line_end = token_start, token_end
        elif token_end - line_start <= max_chars:
            line_end = token_end
        else:
            lines.append((line_start, line_end))
            line_start, line_end = token_start, token_end
    if line_start is not None and line_end is not None:
        lines.append((line_start, line_end))
    return lines


def _wrap_lines(
    text: str, start: int, end: int, max_chars: int, mode: str = "char"
) -> list[tuple[int, int]]:
    if mode == "word":
        return _wrap_lines_word(text, start, end, max_chars)
    return _wrap_lines_char(text, start, end, max_chars)


def _fit_span(
    text: str, start: int, end: int, max_chars: int, max_lines: int, mode: str = "char"
) -> list[tuple[int, int]]:
    """Split a sentence span into pieces that each wrap to at most ``max_lines`` lines."""
    lines = _wrap_lines(text, start, end, max_chars, mode)
    if len(lines) <= max_lines:
        return [(start, end)]
    if end - start <= max_chars:
        return [(start, end)]  # cannot split further without losing characters
    middle = start + (end - start) // 2
    split: int | None = None
    for offset in range(0, end - start):
        for candidate in (middle - offset, middle + offset):
            if start < candidate < end and text[candidate].isspace():
                split = candidate
                break
        if split is not None:
            break
    if split is None:
        # A single very long token without spaces: cut at the maximum cue capacity.
        chunk = max_chars * max_lines
        cut = min(end, start + chunk)
        return [(start, cut)] + _fit_span(text, cut, end, max_chars, max_lines, mode)
    return _fit_span(text, start, split, max_chars, max_lines, mode) + _fit_span(
        text, split + 1, end, max_chars, max_lines, mode
    )


def split_cue_spans(
    text: str, *, max_chars: int, max_lines: int, wrap_mode: str = "char"
) -> list[tuple[int, int]]:
    """Return ``(start, end)`` character spans for each subtitle cue of ``text``.

    A cue ends after `.` `!` `?` (or their full-width forms) when the sentence
    terminator is followed by whitespace or the end of the text, so decimals such
    as `3.5` or version strings like `v1.1` are kept in one cue.
    """
    if not text or max_chars < 1 or max_lines < 1:
        return []
    mode = resolve_wrap_mode(text, wrap_mode)
    raw_spans: list[tuple[int, int]] = []
    start = 0
    for index, char in enumerate(text):
        if char in ".!?。！？":
            next_char = text[index + 1] if index + 1 < len(text) else ""
            if next_char == "" or next_char.isspace() or next_char in "\"'\u201d\u2019)]}":
                raw_spans.append((start, index + 1))
                start = index + 1
    if start < len(text):
        raw_spans.append((start, len(text)))
    spans: list[tuple[int, int]] = []
    for span_start, span_end in raw_spans:
        spans.extend(_fit_span(text, span_start, span_end, max_chars, max_lines, mode))
    cleaned: list[tuple[int, int]] = []
    for span_start, span_end in spans:
        while span_start < span_end and text[span_start].isspace():
            span_start += 1
        while span_end > span_start and text[span_end - 1].isspace():
            span_end -= 1
        if span_end > span_start:
            cleaned.append((span_start, span_end))
    return cleaned


def _span_timing(alignment: Alignment, start: int, end: int) -> tuple[float, float] | None:
    limit = min(len(alignment), end)
    first: int | None = None
    last: int | None = None
    for index in range(max(0, start), limit):
        if not alignment.characters[index].isspace():
            if first is None:
                first = index
            last = index
    if first is None or last is None:
        return None
    return alignment.starts[first], alignment.ends[last]


def build_cues(
    timings: list[SceneTiming] | tuple[SceneTiming, ...],
    settings: SubtitleSettings,
    atempo: float = 1.0,
    *,
    min_duration: float = 0.45,
    total_seconds: float | None = None,
) -> list[Cue]:
    """Build subtitle cues for every scene on the final (post-atempo) timeline."""
    if atempo <= 0:
        raise ValueError("atempo must be positive")
    if min_duration <= 0:
        raise ValueError("min_duration must be positive")
    raw_cues: list[tuple[float, float, tuple[str, ...]]] = []
    for timing in timings:
        text = timing.scene.text
        alignment = timing.alignment
        if len(alignment) != len(text):
            alignment = estimate_alignment(text, timing.duration_raw)
        scene_end_raw = timing.offset_raw + timing.duration_raw
        wrap_mode = resolve_wrap_mode(text, settings.wrap_mode)
        for span_start, span_end in split_cue_spans(
            text, max_chars=settings.max_chars, max_lines=settings.max_lines, wrap_mode=wrap_mode
        ):
            span = _span_timing(alignment, span_start, span_end)
            if span is None:
                continue
            cue_start = max(timing.offset_raw, min(timing.offset_raw + span[0], scene_end_raw))
            cue_end = max(cue_start, min(timing.offset_raw + span[1], scene_end_raw))
            lines = tuple(
                text[line_start:line_end]
                for line_start, line_end in _wrap_lines(text, span_start, span_end, settings.max_chars, wrap_mode)
            )
            if lines:
                raw_cues.append((cue_start, cue_end, lines))

    scaled = [Cue(start / atempo, end / atempo, lines) for start, end, lines in raw_cues]
    if total_seconds is not None:
        clamped: list[Cue] = []
        for cue in scaled:
            start = min(max(0.0, cue.start), total_seconds)
            end = min(max(start, cue.end), total_seconds)
            if end - start >= 0.05:
                clamped.append(Cue(start, end, cue.lines))
        scaled = clamped

    adjusted: list[Cue] = []
    for cue in scaled:
        start, end = cue.start, cue.end
        if end - start < min_duration:
            end = start + min_duration
            if total_seconds is not None:
                end = min(end, total_seconds)
        if end <= start:
            continue
        adjusted.append(Cue(start, end, cue.lines))

    final: list[Cue] = []
    for cue in adjusted:
        start, end = cue.start, cue.end
        if final and start < final[-1].end:
            previous = final[-1]
            if start - previous.start >= 0.25:
                final[-1] = Cue(previous.start, round(start, 3), previous.lines)
            else:
                start = previous.end
                if end <= start:
                    end = start + 0.25
                    if total_seconds is not None:
                        end = min(end, total_seconds)
                if end <= start:
                    continue
        final.append(Cue(round(start, 3), round(end, 3), cue.lines))
    return final


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as ``HH:MM:SS,mmm`` for SRT."""
    total_ms = int(round(max(0.0, seconds) * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_srt(cues: list[Cue] | tuple[Cue, ...]) -> str:
    """Render cues as SubRip (SRT)."""
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        blocks.append(
            f"{index}\n{format_srt_timestamp(cue.start)} --> {format_srt_timestamp(cue.end)}\n{cue.text}\n"
        )
    return "\n".join(blocks)


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds as ``H:MM:SS.cc`` for ASS."""
    total_cs = int(round(max(0.0, seconds) * 100))
    hours, remainder = divmod(total_cs, 360_000)
    minutes, remainder = divmod(remainder, 6000)
    secs, centis = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def escape_ass_text(text: str) -> str:
    """Neutralise characters that ASS would interpret as override tags."""
    return text.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " ")


def format_ass(cues: list[Cue] | tuple[Cue, ...], settings: SubtitleSettings, output: OutputSettings) -> str:
    """Render cues as an Advanced SubStation Alpha script with one named style."""
    font_name = re.sub(r"\s+", " ", settings.font_name.replace(",", " ")).strip()
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {output.width}\n"
        f"PlayResY: {output.height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "YCbCr Matrix: TV.709\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{settings.font_size},{settings.primary_color},&H000000FF,"
        f"{settings.outline_color},&H80000000,-1,0,0,0,100,100,0,0,1,{settings.outline},{settings.shadow},"
        f"2,60,60,{settings.margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for cue in cues:
        text = r"\N".join(escape_ass_text(line) for line in cue.lines)
        lines.append(
            f"Dialogue: 0,{format_ass_timestamp(cue.start)},{format_ass_timestamp(cue.end)},"
            f"Default,,0,0,0,,{text}\n"
        )
    return "".join(lines)
