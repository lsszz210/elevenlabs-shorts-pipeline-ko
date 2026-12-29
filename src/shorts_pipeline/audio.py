"""ffmpeg audio filter builders: narration tempo, BGM loop/trim/fade-out, ducking, mix and loudness."""

from __future__ import annotations

from .models import FADE_CURVES, BgmSettings, LoudnormSettings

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
    if bgm.fade_curve not in FADE_CURVES:
        raise ValueError(f"unknown fade_curve: {bgm.fade_curve!r} (allowed: {', '.join(FADE_CURVES)})")
    curve_suffix = f":curve={bgm.fade_curve}" if bgm.fade_curve != "tri" else ""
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
        chain += f",afade=t=in:st=0:d={fade_in:.3f}{curve_suffix}"
    chain += f",afade=t=out:st={fade_start:.3f}:d={fade_out:.3f}{curve_suffix}"
    return chain + f"[{output_label}]"


def build_duck_filter(bgm: BgmSettings, *, input_label: str = "bgm", sidechain_label: str = "narside", output_label: str = "ducked") -> str:
    """Sidechain-compress the BGM with the narration as the key signal (ducking)."""
    if not 1.0 <= bgm.duck_ratio <= 20.0:
        raise ValueError("duck_ratio must be between 1 and 20")
    if not -60.0 <= bgm.duck_threshold_db <= 0.0:
        raise ValueError("duck_threshold_db must be between -60 and 0")
    if bgm.duck_attack_ms <= 0 or bgm.duck_release_ms <= 0:
        raise ValueError("duck attack/release must be positive")
    threshold = 10.0 ** (bgm.duck_threshold_db / 20.0)
    return (
        f"[{input_label}][{sidechain_label}]sidechaincompress="
        f"threshold={threshold:.4f}:ratio={_num(bgm.duck_ratio)}:"
        f"attack={_num(bgm.duck_attack_ms)}:release={_num(bgm.duck_release_ms)}[{output_label}]"
    )


def _loudnorm_suffix(loudnorm: LoudnormSettings | None) -> str:
    if loudnorm is None or not loudnorm.enabled:
        return ""
    return (
        f",loudnorm=I={_num(loudnorm.target_lufs)}:TP={_num(loudnorm.true_peak_db)}"
        f":LRA={_num(loudnorm.lra)}"
    )


def build_audio_graph(
    *,
    atempo: float = 1.0,
    total_seconds: float,
    bgm: BgmSettings | None = None,
    loudnorm: LoudnormSettings | None = None,
) -> list[str]:
    """Return the audio part of the filtergraph, ending at label ``[aout]``.

    When ``bgm`` is ``None`` only the narration is used. With BGM, the two
    streams are mixed without normalisation so the narration keeps its level,
    then padded/trimmed to ``total_seconds`` and limited. With ``bgm.duck`` the
    narration also drives a sidechain compressor so the music dips under speech.
    With ``loudnorm.enabled`` the final mix is normalised to EBU R128.
    """
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    tail = (
        f"apad=whole_dur={total_seconds:.3f},atrim=0:{total_seconds:.3f},"
        f"alimiter=limit=0.95{_loudnorm_suffix(loudnorm)}[aout]"
    )
    filters = [build_narration_filter(atempo)]
    if bgm is None:
        filters.append(f"[nar]{tail}")
    elif bgm.duck:
        filters.append("[nar]asplit=2[narmix][narside]")
        filters.append(build_bgm_filter(bgm, total_seconds=total_seconds))
        filters.append(build_duck_filter(bgm))
        filters.append(
            "[narmix][ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            + tail
        )
    else:
        filters.append(build_bgm_filter(bgm, total_seconds=total_seconds))
        filters.append(
            "[nar][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
            + tail
        )
    return filters
