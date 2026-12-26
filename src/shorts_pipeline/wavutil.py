"""Small WAV helpers (duration parsing, PCM → WAV, wrapping, concatenation)."""

from __future__ import annotations

import io
import wave
from pathlib import Path
from typing import Iterable


def wav_duration_seconds(data: bytes) -> float | None:
    """Return the duration of WAV bytes in seconds, or ``None`` if unparseable."""
    if not data:
        return None
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
    except (wave.Error, EOFError, ValueError):
        return None
    if rate <= 0 or frames <= 0:
        return None
    return round(frames / rate, 4)


def wav_file_duration(path: str | Path) -> float:
    """Return the duration of a WAV file; raises ``ValueError`` when unreadable."""
    with wave.open(str(path), "rb") as wav:
        rate = wav.getframerate()
        frames = wav.getnframes()
    if rate <= 0:
        raise ValueError(f"invalid sample rate in {path}")
    return round(frames / rate, 4)


def wav_params(data: bytes) -> tuple[int, int, int]:
    """Return ``(channels, sample_width, frame_rate)`` of WAV bytes."""
    with wave.open(io.BytesIO(data), "rb") as wav:
        return wav.getnchannels(), wav.getsampwidth(), wav.getframerate()


def pcm16le_to_wav(pcm: bytes, sample_rate: int, channels: int = 1) -> bytes:
    """Wrap raw little-endian 16-bit PCM in a RIFF/WAVE container."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if channels <= 0:
        raise ValueError("channels must be positive")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buffer.getvalue()


def concat_wavs(
    parts: Iterable[str | Path],
    gap_seconds: float,
    out_path: str | Path,
) -> tuple[float, list[float]]:
    """Join WAV files with a silent gap between them.

    All parts must share the same channel count, sample width and frame rate.
    Returns ``(total_seconds, start_offsets_seconds)`` for the output timeline.
    """
    paths = [Path(p) for p in parts]
    if not paths:
        raise ValueError("concat_wavs needs at least one input file")
    if gap_seconds < 0:
        raise ValueError("gap_seconds must be >= 0")

    first = wave.open(str(paths[0]), "rb")
    try:
        channels = first.getnchannels()
        sample_width = first.getsampwidth()
        rate = first.getframerate()
        frames0 = first.readframes(first.getnframes())
    finally:
        first.close()
    if rate <= 0 or channels <= 0 or sample_width <= 0:
        raise ValueError("invalid WAV parameters in first input")

    gap_frames = int(round(gap_seconds * rate))
    gap_bytes = b"\x00" * (gap_frames * channels * sample_width)
    bytes_per_frame = channels * sample_width

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    starts: list[float] = []
    cursor_frames = 0
    with wave.open(str(out), "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(sample_width)
        writer.setframerate(rate)
        for index, path in enumerate(paths):
            with wave.open(str(path), "rb") as reader:
                if (
                    reader.getnchannels() != channels
                    or reader.getsampwidth() != sample_width
                    or reader.getframerate() != rate
                ):
                    raise ValueError(f"WAV parameters differ in {path}")
                frames = reader.readframes(reader.getnframes())
            starts.append(cursor_frames / rate)
            writer.writeframes(frames)
            cursor_frames += len(frames) // bytes_per_frame
            if index < len(paths) - 1 and gap_frames > 0:
                writer.writeframes(gap_bytes)
                cursor_frames += gap_frames
    return round(cursor_frames / rate, 4), starts
