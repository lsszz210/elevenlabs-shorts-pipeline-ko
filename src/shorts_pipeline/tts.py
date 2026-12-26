"""Text-to-speech backends: ElevenLabs (with timestamps) and an offline mock voice."""

from __future__ import annotations

import array
import base64
import hashlib
import io
import json
import math
import sys
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from .config import PipelineConfig
from .models import VoiceSettings
from .redact import redact
from .timing import Alignment, AlignmentError, alignment_from_dict, estimate_alignment, estimate_duration


class TtsError(RuntimeError):
    """Raised when speech synthesis fails."""


@dataclass(frozen=True)
class TtsResult:
    audio_bytes: bytes | None
    audio_ext: str  # "mp3", "wav", "pcm", ...
    duration_seconds: float | None
    alignment: Alignment | None
    simulated: bool
    planned: bool = False


def extension_for_output_format(output_format: str) -> str:
    """Map an ElevenLabs output_format string to a file extension."""
    prefix = output_format.split("_", 1)[0].lower()
    return {"mp3": "mp3", "wav": "wav", "pcm": "pcm", "opus": "ogg", "ulaw": "ulaw", "alaw": "alaw"}.get(prefix, "bin")


def build_tts_url(api_base: str, voice_id: str, output_format: str) -> str:
    """Build the ``/with-timestamps`` endpoint URL."""
    if not voice_id.strip():
        raise TtsError("voice_id is required for ElevenLabs TTS")
    return (
        f"{api_base.rstrip('/')}/v1/text-to-speech/{quote(voice_id.strip(), safe='')}"
        f"/with-timestamps?output_format={quote(output_format, safe='')}"
    )


def build_tts_payload(text: str, voice: VoiceSettings, language: str) -> dict[str, Any]:
    """Build the JSON body for ElevenLabs text-to-speech with timestamps."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must not be empty")
    voice_settings: dict[str, Any] = {
        "stability": voice.stability,
        "similarity_boost": voice.similarity_boost,
        "style": voice.style,
        "use_speaker_boost": voice.use_speaker_boost,
        "speed": voice.speed,
    }
    payload: dict[str, Any] = {
        "text": text,
        "model_id": voice.model_id,
        "voice_settings": voice_settings,
    }
    if language:
        payload["language_code"] = language
    return payload


def parse_tts_response(raw: object, *, output_format: str) -> TtsResult:
    """Decode an ElevenLabs ``/with-timestamps`` JSON response."""
    if not isinstance(raw, dict):
        raise TtsError("ElevenLabs response is not a JSON object")
    audio_b64 = raw.get("audio_base64")
    if not isinstance(audio_b64, str) or not audio_b64:
        raise TtsError("ElevenLabs response has no audio_base64")
    try:
        audio_bytes = base64.b64decode(audio_b64, validate=True)
    except ValueError as exc:
        raise TtsError("ElevenLabs response audio_base64 is invalid") from exc
    try:
        alignment = alignment_from_dict(raw.get("alignment"))
        if alignment is None:
            alignment = alignment_from_dict(raw.get("normalized_alignment"))
    except AlignmentError as exc:
        raise TtsError(f"ElevenLabs alignment is invalid: {exc}") from exc
    return TtsResult(
        audio_bytes=audio_bytes,
        audio_ext=extension_for_output_format(output_format),
        duration_seconds=None,  # filled in by the pipeline after decoding to WAV
        alignment=alignment,
        simulated=False,
    )


class ElevenLabsClient:
    """Minimal ElevenLabs client using only the standard library."""

    def __init__(self, config: PipelineConfig, api_key: str):
        if not api_key:
            raise TtsError("ELEVENLABS_API_KEY is not set (needed for --mode live)")
        self._config = config
        self._api_key = api_key

    def synthesize(self, text: str, *, language: str, voice: VoiceSettings, seed: str = "") -> TtsResult:
        url = build_tts_url(self._config.elevenlabs_api_base, voice.voice_id, voice.output_format)
        payload = build_tts_payload(text, voice, language)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "xi-api-key": self._api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self._config.tts_timeout_seconds) as response:
                raw_bytes = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(2048).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001 - best-effort error detail
                detail = ""
            message = redact(detail or str(exc), [self._api_key])[:300]
            raise TtsError(f"ElevenLabs API error (HTTP {exc.code}): {message}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TtsError(redact(f"ElevenLabs request failed: {exc}", [self._api_key])) from None
        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TtsError("ElevenLabs response is not valid JSON") from None
        return parse_tts_response(raw, output_format=voice.output_format)


class MockTts:
    """Offline stand-in for the ElevenLabs client: deterministic tone + proportional alignment.

    The audio is a synthetic tone, never a voice. Output is clearly flagged
    ``simulated=True`` in the run manifest.
    """

    simulated = True

    def __init__(self, *, sample_rate: int = 48000, chars_per_second: float = 6.3):
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if chars_per_second <= 0:
            raise ValueError("chars_per_second must be positive")
        self.sample_rate = int(sample_rate)
        self.chars_per_second = float(chars_per_second)

    def synthesize(self, text: str, *, language: str = "ko", voice: VoiceSettings | None = None, seed: str = "") -> TtsResult:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must not be empty")
        duration = estimate_duration(text, self.chars_per_second)
        audio = self._render_wav(text, duration, seed)
        alignment = estimate_alignment(text, duration)
        return TtsResult(
            audio_bytes=audio,
            audio_ext="wav",
            duration_seconds=duration,
            alignment=alignment,
            simulated=True,
        )

    def _render_wav(self, text: str, duration: float, seed: str) -> bytes:
        digest = hashlib.sha256((seed + "\x00" + text).encode("utf-8")).digest()
        base_freq = 165.0 + (digest[0] % 60)  # 165-224 Hz, speech-like fundamental
        syllable = 1.0 / self.chars_per_second
        frames = int(duration * self.sample_rate)
        samples = array.array("h")
        append = samples.append
        two_pi = 2.0 * math.pi
        for index in range(frames):
            t = index / self.sample_rate
            phase = (t % syllable) / syllable
            gate = 1.0 if 0.12 <= phase <= 0.82 else 0.08
            vibrato = 1.0 + 0.004 * math.sin(two_pi * 5.0 * t)
            value = math.sin(two_pi * base_freq * vibrato * t) * gate
            append(int(32767 * 0.18 * value))
        if sys.byteorder == "big":
            samples.byteswap()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(self.sample_rate)
            wav.writeframes(samples.tobytes())
        return buffer.getvalue()
