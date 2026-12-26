"""Pipeline configuration loaded from a TOML file (all fields optional)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import ScriptError


@dataclass(frozen=True)
class PipelineConfig:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    elevenlabs_api_base: str = "https://api.elevenlabs.io"
    tts_timeout_seconds: float = 60.0
    default_font_file: str = ""


def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ScriptError(f"config [{name}] must be a table")
    return value


def _str(section: dict[str, Any], key: str, default: str, where: str) -> str:
    value = section.get(key, default)
    if not isinstance(value, str):
        raise ScriptError(f"{where}.{key}: must be a string")
    return value


def _positive_float(section: dict[str, Any], key: str, default: float, where: str) -> float:
    value = section.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ScriptError(f"{where}.{key}: must be a positive number")
    return float(value)


def parse_config(data: object) -> PipelineConfig:
    """Validate decoded TOML data and return :class:`PipelineConfig`."""
    if not isinstance(data, dict):
        raise ScriptError("config root must be a table")
    paths = _section(data, "paths")
    elevenlabs = _section(data, "elevenlabs")
    fonts = _section(data, "fonts")
    api_base = _str(elevenlabs, "api_base", "https://api.elevenlabs.io", "elevenlabs").rstrip("/")
    if not api_base.startswith(("https://", "http://")):
        raise ScriptError("elevenlabs.api_base: must be an http(s) URL")
    return PipelineConfig(
        ffmpeg=_str(paths, "ffmpeg", "ffmpeg", "paths"),
        ffprobe=_str(paths, "ffprobe", "ffprobe", "paths"),
        elevenlabs_api_base=api_base,
        tts_timeout_seconds=_positive_float(elevenlabs, "timeout_seconds", 60.0, "elevenlabs"),
        default_font_file=_str(fonts, "default_font_file", "", "fonts"),
    )


def load_config(path: str | Path | None = None) -> PipelineConfig:
    """Load a TOML config file; ``None`` returns the defaults."""
    if path is None:
        return PipelineConfig()
    config_path = Path(path)
    try:
        with config_path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ScriptError(f"config not found: {config_path}") from exc
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ScriptError(f"cannot read config {config_path}: {exc}") from exc
    return parse_config(data)
