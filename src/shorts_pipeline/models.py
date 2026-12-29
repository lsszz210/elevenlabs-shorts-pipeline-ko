"""Script and settings models, with validation for the Shorts pipeline."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{1,60}$")
SCENE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{1,39}$")
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
PRESETS = (
    "ultrafast",
    "superfast",
    "veryfast",
    "faster",
    "fast",
    "medium",
    "slow",
    "slower",
    "veryslow",
)
# Subset of ffmpeg's afade curves that behave sensibly for music fades.
FADE_CURVES = ("tri", "qsin", "hsin", "esin", "log", "par", "exp", "qua", "cub", "squ", "cbr")
# auto = char wrap when the text contains Hangul, word wrap otherwise.
WRAP_MODES = ("auto", "char", "word")


class ScriptError(ValueError):
    """Raised when a script JSON or pipeline config is malformed."""


def _field_error(where: str, message: str) -> ScriptError:
    return ScriptError(f"{where}: {message}")


def _require_str(value: Any, where: str, *, allow_empty: bool = False, max_len: int = 1000) -> str:
    if not isinstance(value, str):
        raise _field_error(where, "must be a string")
    text = value.strip() if allow_empty else value
    if not allow_empty and not text.strip():
        raise _field_error(where, "must not be empty")
    if len(text) > max_len:
        raise _field_error(where, f"must be at most {max_len} characters")
    return text


def _number(
    value: Any,
    where: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _field_error(where, "must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise _field_error(where, "must be finite")
    if minimum is not None and number < minimum:
        raise _field_error(where, f"must be >= {minimum}")
    if maximum is not None and number > maximum:
        raise _field_error(where, f"must be <= {maximum}")
    return number


def _integer(value: Any, where: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _field_error(where, "must be an integer")
    if value < minimum or value > maximum:
        raise _field_error(where, f"must be between {minimum} and {maximum}")
    return value


def _boolean(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise _field_error(where, "must be a boolean")
    return value


def _as_dict(value: Any, where: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _field_error(where, "must be an object")
    return value


@dataclass(frozen=True)
class VoiceSettings:
    voice_id: str = ""
    model_id: str = "eleven_multilingual_v2"
    stability: float = 0.4
    similarity_boost: float = 0.8
    style: float = 0.0
    use_speaker_boost: bool = True
    speed: float = 1.0  # ElevenLabs speed (0.7-1.2). Keep 1.0 and use atempo instead.
    atempo: float = 1.0  # ffmpeg atempo post-process (1.0 = off; e.g. 1.08)
    output_format: str = "mp3_44100_128"


@dataclass(frozen=True)
class Scene:
    id: str
    text: str
    on_screen: str = ""
    background: str = ""


@dataclass(frozen=True)
class BgmSettings:
    file: str = ""
    volume_db: float = -18.0
    fade_in_seconds: float = 0.8
    fade_out_seconds: float = 2.5
    fade_curve: str = "tri"  # ffmpeg afade curve for both fades (tri = ffmpeg default)
    duck: bool = False  # sidechain-compress the BGM under the narration
    duck_ratio: float = 8.0
    duck_threshold_db: float = -26.0
    duck_attack_ms: float = 5.0
    duck_release_ms: float = 300.0


@dataclass(frozen=True)
class LoudnormSettings:
    """EBU R128 loudness normalisation applied to the final audio mix."""

    enabled: bool = False
    target_lufs: float = -14.0
    true_peak_db: float = -1.5
    lra: float = 11.0


@dataclass(frozen=True)
class SubtitleSettings:
    max_chars: int = 16
    max_lines: int = 2
    font_name: str = "Noto Sans KR"
    font_size: int = 62
    margin_v: int = 260
    outline: int = 3
    shadow: int = 1
    primary_color: str = "&H00FFFFFF"
    outline_color: str = "&H00000000"
    wrap_mode: str = "auto"  # auto | char (Korean) | word (Latin scripts)


@dataclass(frozen=True)
class OutputSettings:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    crf: int = 20
    preset: str = "medium"
    audio_bitrate: str = "192k"
    background_blur: int = 24
    background_brightness: float = -0.06
    loudnorm: LoudnormSettings = LoudnormSettings()


@dataclass(frozen=True)
class ThumbnailSettings:
    headline: str = ""
    subheadline: str = ""
    badge: str = ""
    accent_color: str = "#FFD400"
    background: str = ""
    font_file: str = ""


@dataclass(frozen=True)
class Script:
    title: str
    slug: str
    language: str
    scenes: tuple[Scene, ...]
    voice: VoiceSettings = VoiceSettings()
    bgm: BgmSettings = BgmSettings()
    subtitles: SubtitleSettings = SubtitleSettings()
    output: OutputSettings = OutputSettings()
    thumbnail: ThumbnailSettings = ThumbnailSettings()
    narration_gap_seconds: float = 0.2
    disclosure: str = "음성은 AI로 합성했습니다."
    hashtags: tuple[str, ...] = ()
    description_hook: str = ""
    cta: str = ""
    base_dir: Path | None = None


def _parse_voice(raw: Any) -> VoiceSettings:
    data = _as_dict(raw, "voice")
    defaults = VoiceSettings()
    return VoiceSettings(
        voice_id=_require_str(data.get("voice_id", defaults.voice_id), "voice.voice_id", allow_empty=True, max_len=120),
        model_id=_require_str(data.get("model_id", defaults.model_id), "voice.model_id", max_len=100),
        stability=_number(data.get("stability", defaults.stability), "voice.stability", minimum=0.0, maximum=1.0),
        similarity_boost=_number(
            data.get("similarity_boost", defaults.similarity_boost),
            "voice.similarity_boost",
            minimum=0.0,
            maximum=1.0,
        ),
        style=_number(data.get("style", defaults.style), "voice.style", minimum=0.0, maximum=1.0),
        use_speaker_boost=_boolean(
            data.get("use_speaker_boost", defaults.use_speaker_boost), "voice.use_speaker_boost"
        ),
        speed=_number(data.get("speed", defaults.speed), "voice.speed", minimum=0.7, maximum=1.2),
        atempo=_number(data.get("atempo", defaults.atempo), "voice.atempo", minimum=0.5, maximum=2.0),
        output_format=_require_str(data.get("output_format", defaults.output_format), "voice.output_format", max_len=40),
    )


def _parse_scenes(raw: Any) -> tuple[Scene, ...]:
    if not isinstance(raw, list) or not raw:
        raise _field_error("scenes", "must be a non-empty list")
    if len(raw) > 12:
        raise _field_error("scenes", "must have at most 12 scenes")
    scenes: list[Scene] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        where = f"scenes[{index}]"
        if not isinstance(item, dict):
            raise _field_error(where, "must be an object")
        sid = _require_str(item.get("id"), f"{where}.id", max_len=40)
        if not SCENE_ID_RE.match(sid):
            raise _field_error(f"{where}.id", f"invalid id {sid!r}")
        if sid in seen:
            raise _field_error(f"{where}.id", f"duplicate id {sid!r}")
        seen.add(sid)
        text = _require_str(item.get("text"), f"{where}.text", max_len=700)
        on_screen = _require_str(item.get("on_screen", ""), f"{where}.on_screen", allow_empty=True, max_len=140)
        background = _require_str(item.get("background", ""), f"{where}.background", allow_empty=True, max_len=300)
        scenes.append(Scene(id=sid, text=text, on_screen=on_screen, background=background))
    return tuple(scenes)


def _parse_bgm(raw: Any) -> BgmSettings:
    data = _as_dict(raw, "bgm")
    defaults = BgmSettings()
    fade_curve = _require_str(data.get("fade_curve", defaults.fade_curve), "bgm.fade_curve", max_len=10)
    if fade_curve not in FADE_CURVES:
        raise _field_error("bgm.fade_curve", f"must be one of: {', '.join(FADE_CURVES)}")
    return BgmSettings(
        file=_require_str(data.get("file", defaults.file), "bgm.file", allow_empty=True, max_len=300),
        volume_db=_number(data.get("volume_db", defaults.volume_db), "bgm.volume_db", minimum=-60.0, maximum=0.0),
        fade_in_seconds=_number(
            data.get("fade_in_seconds", defaults.fade_in_seconds),
            "bgm.fade_in_seconds",
            minimum=0.0,
            maximum=10.0,
        ),
        fade_out_seconds=_number(
            data.get("fade_out_seconds", defaults.fade_out_seconds),
            "bgm.fade_out_seconds",
            minimum=0.5,
            maximum=10.0,
        ),
        fade_curve=fade_curve,
        duck=_boolean(data.get("duck", defaults.duck), "bgm.duck"),
        duck_ratio=_number(data.get("duck_ratio", defaults.duck_ratio), "bgm.duck_ratio", minimum=1.0, maximum=20.0),
        duck_threshold_db=_number(
            data.get("duck_threshold_db", defaults.duck_threshold_db),
            "bgm.duck_threshold_db",
            minimum=-60.0,
            maximum=0.0,
        ),
        duck_attack_ms=_number(
            data.get("duck_attack_ms", defaults.duck_attack_ms),
            "bgm.duck_attack_ms",
            minimum=0.01,
            maximum=500.0,
        ),
        duck_release_ms=_number(
            data.get("duck_release_ms", defaults.duck_release_ms),
            "bgm.duck_release_ms",
            minimum=10.0,
            maximum=5000.0,
        ),
    )


def _parse_subtitles(raw: Any) -> SubtitleSettings:
    data = _as_dict(raw, "subtitles")
    defaults = SubtitleSettings()
    wrap_mode = _require_str(data.get("wrap_mode", defaults.wrap_mode), "subtitles.wrap_mode", max_len=10)
    if wrap_mode not in WRAP_MODES:
        raise _field_error("subtitles.wrap_mode", f"must be one of: {', '.join(WRAP_MODES)}")
    return SubtitleSettings(
        max_chars=_integer(data.get("max_chars", defaults.max_chars), "subtitles.max_chars", minimum=6, maximum=40),
        max_lines=_integer(data.get("max_lines", defaults.max_lines), "subtitles.max_lines", minimum=1, maximum=3),
        font_name=_require_str(data.get("font_name", defaults.font_name), "subtitles.font_name", max_len=80),
        font_size=_integer(data.get("font_size", defaults.font_size), "subtitles.font_size", minimum=20, maximum=160),
        margin_v=_integer(data.get("margin_v", defaults.margin_v), "subtitles.margin_v", minimum=0, maximum=1200),
        outline=_integer(data.get("outline", defaults.outline), "subtitles.outline", minimum=0, maximum=10),
        shadow=_integer(data.get("shadow", defaults.shadow), "subtitles.shadow", minimum=0, maximum=10),
        primary_color=_require_str(data.get("primary_color", defaults.primary_color), "subtitles.primary_color", max_len=20),
        outline_color=_require_str(data.get("outline_color", defaults.outline_color), "subtitles.outline_color", max_len=20),
        wrap_mode=wrap_mode,
    )


def _parse_loudnorm(raw: Any) -> LoudnormSettings:
    data = _as_dict(raw, "output.loudnorm")
    defaults = LoudnormSettings()
    return LoudnormSettings(
        enabled=_boolean(data.get("enabled", defaults.enabled), "output.loudnorm.enabled"),
        target_lufs=_number(
            data.get("target_lufs", defaults.target_lufs),
            "output.loudnorm.target_lufs",
            minimum=-30.0,
            maximum=-8.0,
        ),
        true_peak_db=_number(
            data.get("true_peak_db", defaults.true_peak_db),
            "output.loudnorm.true_peak_db",
            minimum=-9.0,
            maximum=0.0,
        ),
        lra=_number(data.get("lra", defaults.lra), "output.loudnorm.lra", minimum=1.0, maximum=50.0),
    )


def _parse_output(raw: Any) -> OutputSettings:
    data = _as_dict(raw, "output")
    defaults = OutputSettings()
    preset = _require_str(data.get("preset", defaults.preset), "output.preset", max_len=20)
    if preset not in PRESETS:
        raise _field_error("output.preset", f"must be one of: {', '.join(PRESETS)}")
    return OutputSettings(
        width=_integer(data.get("width", defaults.width), "output.width", minimum=360, maximum=2160),
        height=_integer(data.get("height", defaults.height), "output.height", minimum=360, maximum=3840),
        fps=_integer(data.get("fps", defaults.fps), "output.fps", minimum=15, maximum=60),
        crf=_integer(data.get("crf", defaults.crf), "output.crf", minimum=0, maximum=51),
        preset=preset,
        audio_bitrate=_require_str(data.get("audio_bitrate", defaults.audio_bitrate), "output.audio_bitrate", max_len=20),
        background_blur=_integer(
            data.get("background_blur", defaults.background_blur), "output.background_blur", minimum=0, maximum=100
        ),
        background_brightness=_number(
            data.get("background_brightness", defaults.background_brightness),
            "output.background_brightness",
            minimum=-1.0,
            maximum=1.0,
        ),
        loudnorm=_parse_loudnorm(data.get("loudnorm")),
    )


def _parse_thumbnail(raw: Any) -> ThumbnailSettings:
    data = _as_dict(raw, "thumbnail")
    defaults = ThumbnailSettings()
    accent = _require_str(data.get("accent_color", defaults.accent_color), "thumbnail.accent_color", max_len=7)
    if not HEX_COLOR_RE.match(accent):
        raise _field_error("thumbnail.accent_color", "must be a #RRGGBB color")
    return ThumbnailSettings(
        headline=_require_str(data.get("headline", defaults.headline), "thumbnail.headline", allow_empty=True, max_len=80),
        subheadline=_require_str(
            data.get("subheadline", defaults.subheadline), "thumbnail.subheadline", allow_empty=True, max_len=120
        ),
        badge=_require_str(data.get("badge", defaults.badge), "thumbnail.badge", allow_empty=True, max_len=30),
        accent_color=accent,
        background=_require_str(data.get("background", defaults.background), "thumbnail.background", allow_empty=True, max_len=300),
        font_file=_require_str(data.get("font_file", defaults.font_file), "thumbnail.font_file", allow_empty=True, max_len=500),
    )


def parse_script(raw: object, *, base_dir: Path | None = None) -> Script:
    """Validate a decoded script dict and return a :class:`Script`."""
    if not isinstance(raw, dict):
        raise ScriptError("script root must be a JSON object")
    version = raw.get("version", 1)
    if version != 1:
        raise _field_error("version", f"unsupported script version {version!r} (expected 1)")
    title = _require_str(raw.get("title"), "title", max_len=120)
    slug = _require_str(raw.get("slug"), "slug", max_len=61)
    if not SLUG_RE.match(slug):
        raise _field_error("slug", "must match ^[a-z0-9][a-z0-9_-]{1,60}$")
    language = _require_str(raw.get("language", "ko"), "language", max_len=10)
    scenes = _parse_scenes(raw.get("scenes"))
    hashtags_raw = raw.get("hashtags", [])
    if not isinstance(hashtags_raw, list) or not all(isinstance(tag, str) and tag.strip() for tag in hashtags_raw):
        raise _field_error("hashtags", "must be a list of non-empty strings")
    if len(hashtags_raw) > 30:
        raise _field_error("hashtags", "must have at most 30 tags")
    return Script(
        title=title,
        slug=slug,
        language=language,
        scenes=scenes,
        voice=_parse_voice(raw.get("voice")),
        bgm=_parse_bgm(raw.get("bgm")),
        subtitles=_parse_subtitles(raw.get("subtitles")),
        output=_parse_output(raw.get("output")),
        thumbnail=_parse_thumbnail(raw.get("thumbnail")),
        narration_gap_seconds=_number(
            raw.get("narration_gap_seconds", 0.2), "narration_gap_seconds", minimum=0.0, maximum=2.0
        ),
        disclosure=_require_str(raw.get("disclosure", "음성은 AI로 합성했습니다."), "disclosure", allow_empty=True, max_len=160),
        hashtags=tuple(tag.strip() for tag in hashtags_raw),
        description_hook=_require_str(
            raw.get("description_hook", ""), "description_hook", allow_empty=True, max_len=400
        ),
        cta=_require_str(raw.get("cta", ""), "cta", allow_empty=True, max_len=400),
        base_dir=base_dir,
    )


def load_script(path: str | Path) -> Script:
    """Read, validate and return a script JSON file."""
    script_path = Path(path)
    try:
        raw_text = script_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ScriptError(f"script not found: {script_path}") from exc
    except OSError as exc:
        raise ScriptError(f"cannot read script {script_path}: {exc}") from exc
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ScriptError(f"script is not valid JSON: {script_path}: {exc}") from exc
    return parse_script(raw, base_dir=script_path.resolve().parent)


def resolve_asset(value: str, base_dir: Path | None) -> Path | None:
    """Resolve a script-relative asset path (absolute paths are kept as-is)."""
    cleaned = value.strip()
    if not cleaned:
        return None
    candidate = Path(cleaned).expanduser()
    if candidate.is_absolute():
        return candidate
    if base_dir is None:
        return candidate.resolve()
    return (base_dir / candidate).resolve()
