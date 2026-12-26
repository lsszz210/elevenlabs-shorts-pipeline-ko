"""Character-level timing: parsing ElevenLabs alignment and estimating it offline."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[\uac00-\ud7a3]|[A-Za-z0-9]+")
_SENTENCE_PUNCT = set(".!?。！？")
_WEAK_PUNCT = set(",、;:")


class AlignmentError(ValueError):
    """Raised when an alignment payload is malformed."""


@dataclass(frozen=True)
class Alignment:
    """Per-character start/end times (seconds) aligned to the original text."""

    characters: tuple[str, ...]
    starts: tuple[float, ...]
    ends: tuple[float, ...]

    def __len__(self) -> int:
        return len(self.characters)


def alignment_from_dict(raw: object) -> Alignment | None:
    """Validate and convert an ElevenLabs ``alignment`` object."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise AlignmentError("alignment must be an object")
    chars = raw.get("characters")
    starts = raw.get("character_start_times_seconds")
    ends = raw.get("character_end_times_seconds")
    if not (isinstance(chars, list) and isinstance(starts, list) and isinstance(ends, list)):
        raise AlignmentError("alignment needs characters, character_start_times_seconds and character_end_times_seconds")
    if not (len(chars) == len(starts) == len(ends)):
        raise AlignmentError("alignment array lengths differ")
    if not chars:
        raise AlignmentError("alignment is empty")
    out_chars: list[str] = []
    out_starts: list[float] = []
    out_ends: list[float] = []
    previous_start = 0.0
    for char, start, end in zip(chars, starts, ends):
        if not isinstance(char, str):
            raise AlignmentError("alignment characters must be strings")
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            raise AlignmentError("alignment times must be numbers")
        start_f = float(start)
        end_f = float(end)
        if not (math.isfinite(start_f) and math.isfinite(end_f)):
            raise AlignmentError("alignment times must be finite")
        if start_f < 0 or end_f < start_f:
            raise AlignmentError("alignment times must satisfy 0 <= start <= end")
        if start_f + 1e-6 < previous_start:
            raise AlignmentError("alignment times must be non-decreasing")
        previous_start = start_f
        out_chars.append(char)
        out_starts.append(start_f)
        out_ends.append(end_f)
    return Alignment(tuple(out_chars), tuple(out_starts), tuple(out_ends))


def estimate_syllables(text: str) -> int:
    """Rough spoken-syllable count for Korean text with embedded Latin/digits."""
    count = 0
    for token in _TOKEN_RE.findall(text):
        if len(token) == 1 and "\uac00" <= token <= "\ud7a3":
            count += 1
        else:
            count += max(1, round(len(token) / 2.5))
    return max(1, count)


def estimate_duration(text: str, chars_per_second: float = 6.3) -> float:
    """Estimated spoken duration (seconds) at speed 1.0."""
    if chars_per_second <= 0:
        raise ValueError("chars_per_second must be positive")
    return round(max(0.8, estimate_syllables(text) / chars_per_second), 3)


def _char_weight(char: str) -> float:
    if char.isspace():
        return 0.30
    if char in _SENTENCE_PUNCT:
        return 0.70
    if char in _WEAK_PUNCT:
        return 0.45
    if "\uac00" <= char <= "\ud7a3":
        return 1.0
    if char.isalnum():
        return 0.55
    return 0.45


def estimate_alignment(text: str, duration_seconds: float) -> Alignment:
    """Distribute ``duration_seconds`` across ``text`` proportionally to character weights.

    Used for the offline mock voice and as a fallback when the API returns no
    alignment. Leading and trailing margins keep subtitles off the first/last
    audio frame.
    """
    if not isinstance(text, str) or not text:
        raise ValueError("text must not be empty")
    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be positive")
    weights = [_char_weight(ch) for ch in text]
    margin = min(0.08, duration_seconds * 0.05)
    usable = duration_seconds - 2 * margin
    total_weight = sum(weights) or 1.0
    starts: list[float] = []
    ends: list[float] = []
    cursor = margin
    for weight in weights:
        span = usable * (weight / total_weight)
        starts.append(round(cursor, 4))
        cursor += span
        ends.append(round(cursor, 4))
    # Guard against rounding making end < start.
    fixed_ends = [max(start, end) for start, end in zip(starts, ends)]
    return Alignment(tuple(text), tuple(starts), tuple(fixed_ends))
