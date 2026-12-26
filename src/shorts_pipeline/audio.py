"""ffmpeg audio filter builders: narration tempo, BGM loop/trim/fade-out and mix."""

from __future__ import annotations

from .models import BgmSettings

SAMPLE_RATE = 48000


def build_convert_audio_command(ffmpeg: str, src: str, dst: str) -> list[str]:
    """Decode any TTS audio (mp3/ogg/pcm) into 48 kHz mono 16-bit WAV for concatenation."""
    return [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        src,
        "-ar",
        str(SAMPLE_RATE),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        dst,
    ]


def _num(value: float) -> str:
    """Format a number compactly for a filtergraph (1.080 → 1.08, 2.0 → 2)."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def build_narration_filter(atempo: float = 1.0, *, input_index: int = 1, output_label: str = "nar") -> str:
    """Narration chain: resample → stereo float → optional pitch-preserving atempo."""
    if atempo <= 0:
        raise ValueError("atempo must be positive")
    chain = (
        f"[{input_index}:a]aresample={SAMPLE_RATE},"
        "aformat=sample_fmts=fltp:channel_layouts=stereo"
    )
    if abs(atempo - 1.0) > 1e-9:
        chain += f",atempo={_num(atempo)}"
    return chain + f"[{output_label}]"


def build_bgm_filter(
    bgm: BgmSettings,
    *,
    total_seconds: float,
    input_index: int = 2,
    output_label: str = "bgm",
) -> str:
    """BGM chain: resample → volume → trim to narration length → fade in → fade out at the end.

    ``afade=t=out`` starts at ``total_seconds - fade_out_seconds`` so the music
    ends naturally over the last 2-3 seconds instead of cutting off abruptly.
    """
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    if bgm.fade_out_seconds <= 0:
        raise ValueError("fade_out_seconds must be positive")
    fade_out = min(bgm.fade_out_seconds, total_seconds)
    fade_start = max(0.0, total_seconds - fade_out)
    chain = (
        f"[{input_index}:a]aresample={SAMPLE_RATE},"
        "aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"volume={bgm.volume_db:.2f}dB,"
        f"atrim=0:{total_seconds:.3f},asetpts=PTS-STARTPTS"
    )
    if bgm.fade_in_seconds > 0:
        fade_in = min(bgm.fade_in_seconds, total_seconds)
        chain += f",afade=t=in:st=0:d={fade_in:.3f}"
    chain += f",afade=t=out:st={fade_start:.3f}:d={fade_out:.3f}"
    return chain + f"[{output_label}]"


def build_audio_graph(
    *,
    atempo: float = 1.0,
    total_seconds: float,
    bgm: BgmSettings | None = None,
) -> list[str]:
    """Return the audio part of the filtergraph, ending at label ``[aout]``.

    When ``bgm`` is ``None`` only the narration is used. With BGM, the two
    streams are mixed without normalisation so the narration keeps its level,
    then padded/trimmed to ``total_seconds`` and limited.
    """
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    filters = [build_narration_filter(atempo)]
    tail = f"apad=whole_dur={total_seconds:.3f},atrim=0:{total_seconds:.3f},alimiter=limit=0.95[aout]"
    if bgm is None:
        filters.append(f"[nar]{tail}")
    else:
        filters.append(build_bgm_filter(bgm, total_seconds=total_seconds))
        filters.append(
            "[nar][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            + tail
        )
    return filters
