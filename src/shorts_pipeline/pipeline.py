"""End-to-end Shorts pipeline orchestration."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import TOOL_NAME, __version__
from .audio import build_convert_audio_command
from .config import PipelineConfig
from .models import Script, ScriptError, resolve_asset
from .subtitles import Cue, SceneTiming, build_cues, format_ass, format_srt
from .thumbnail import (
    build_thumbnail_png_command,
    find_korean_font,
    render_thumbnail_svg,
    resolve_subtitle_font,
    wrap_text,
)
from .timing import estimate_alignment, estimate_duration
from .tts import ElevenLabsClient, MockTts, TtsError
from .video import (
    BackgroundSegment,
    RenderError,
    build_compose_command,
    build_default_background_command,
    run_command,
    write_concat_list,
)
from .wavutil import concat_wavs, wav_duration_seconds, wav_file_duration

Progress = Callable[[str], None]

AUDIO_SUBDIR = "audio"
BG_SUBDIR = "backgrounds"
ALLOWED_BG_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def build_description(script: Script) -> str:
    """Compose the description block (hook, AI-disclosure line, hashtags, CTA)."""
    parts: list[str] = []
    if script.description_hook.strip():
        parts.append(script.description_hook.strip())
    if script.disclosure.strip():
        parts.append(script.disclosure.strip())
    if script.hashtags:
        parts.append(" ".join(script.hashtags))
    if script.cta.strip():
        parts.append(script.cta.strip())
    return ("\n\n".join(parts) + "\n") if parts else "\n"


def _plan_timings(script: Script) -> tuple[list[SceneTiming], float]:
    timings: list[SceneTiming] = []
    offset = 0.0
    for scene in script.scenes:
        duration = estimate_duration(scene.text)
        timings.append(
            SceneTiming(scene, round(offset, 4), duration, estimate_alignment(scene.text, duration))
        )
        offset += duration + script.narration_gap_seconds
    total = round(
        sum(t.duration_raw for t in timings) + script.narration_gap_seconds * (len(timings) - 1), 4
    )
    return timings, total


def _say(progress: Progress | None, message: str) -> None:
    if progress is not None:
        progress(message)


def run_pipeline(
    script: Script,
    config: PipelineConfig,
    out_dir: str | Path,
    *,
    mode: str = "mock",
    dry_run: bool = False,
    api_key: str = "",
    progress: Progress | None = None,
) -> dict:
    """Run the pipeline and return the manifest dict (also written to ``manifest.json``).

    Stages: TTS -> narration concat -> subtitles (SRT/ASS) -> backgrounds ->
    ffmpeg compose with BGM fade-out -> thumbnail (SVG + optional PNG) ->
    description + manifest.
    """
    if mode not in ("mock", "live"):
        raise ValueError("mode must be 'mock' or 'live'")
    if mode == "live" and not dry_run:
        if not api_key:
            raise TtsError("ELEVENLABS_API_KEY is not set (required for --mode live)")
        if not script.voice.voice_id:
            raise ScriptError("voice.voice_id is required for --mode live")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        (out / AUDIO_SUBDIR).mkdir(parents=True, exist_ok=True)
        (out / BG_SUBDIR).mkdir(parents=True, exist_ok=True)

    warnings: list[str] = []
    commands: list[list[str]] = []
    timings: list[SceneTiming] = []

    # ---- 1) TTS ------------------------------------------------------------
    if dry_run:
        timings, raw_total = _plan_timings(script)
    else:
        tts = MockTts() if mode == "mock" else ElevenLabsClient(config, api_key)
        scene_wavs: list[Path] = []
        scene_timings: list[SceneTiming] = []
        offset = 0.0
        for index, scene in enumerate(script.scenes, start=1):
            _say(progress, f"tts: scene {index}/{len(script.scenes)} ({scene.id})")
            result = tts.synthesize(
                scene.text, language=script.language, voice=script.voice, seed=scene.id
            )
            if result.audio_bytes is None:
                raise TtsError(f"scene {scene.id}: TTS returned no audio")
            raw_name = f"{AUDIO_SUBDIR}/scene_{index:02d}.{result.audio_ext}"
            raw_path = out / raw_name
            raw_path.write_bytes(result.audio_bytes)
            if result.audio_ext == "wav":
                wav_path = raw_path
                duration = wav_duration_seconds(result.audio_bytes)
                if duration is None:
                    raise TtsError(f"scene {scene.id}: TTS WAV could not be parsed")
            else:
                wav_name = f"{AUDIO_SUBDIR}/scene_{index:02d}.wav"
                convert_cmd = build_convert_audio_command(config.ffmpeg, raw_name, wav_name)
                run_command(convert_cmd, cwd=out)
                commands.append(convert_cmd)
                wav_path = out / wav_name
                duration = wav_file_duration(wav_path)
            alignment = result.alignment
            if alignment is None or len(alignment) != len(scene.text):
                alignment = estimate_alignment(scene.text, duration)
                warnings.append(
                    f"scene {scene.id}: API alignment missing or length mismatch — used estimated timing"
                )
            scene_timings.append(SceneTiming(scene, round(offset, 4), duration, alignment))
            scene_wavs.append(wav_path)
            offset += duration + script.narration_gap_seconds
        narration_raw_name = f"{AUDIO_SUBDIR}/narration_raw.wav"
        raw_total, starts = concat_wavs(scene_wavs, script.narration_gap_seconds, out / narration_raw_name)
        timings = [
            SceneTiming(t.scene, starts[i], t.duration_raw, t.alignment)
            for i, t in enumerate(scene_timings)
        ]

    atempo = script.voice.atempo
    total_seconds = round(raw_total / atempo, 3)
    if total_seconds <= 0:
        raise ScriptError("computed video duration is zero — check narration_gap_seconds and scenes")

    # ---- 2) subtitles ------------------------------------------------------
    # libass looks fonts up by family name, so verify the configured name exists
    # and fall back to the installed Korean font family (e.g. Noto Sans CJK KR).
    font_file = find_korean_font(script.thumbnail.font_file or config.default_font_file)
    subtitle_font, font_warning = resolve_subtitle_font(script.subtitles.font_name, font_file)
    if font_warning:
        warnings.append(font_warning)
    subtitle_settings = (
        replace(script.subtitles, font_name=subtitle_font)
        if subtitle_font != script.subtitles.font_name
        else script.subtitles
    )
    _say(progress, "subtitles: building cues")
    cues: list[Cue] = build_cues(timings, subtitle_settings, atempo=atempo, total_seconds=total_seconds)
    (out / "subtitles.srt").write_text(format_srt(cues), encoding="utf-8")
    (out / "subtitles.ass").write_text(
        format_ass(cues, subtitle_settings, script.output), encoding="utf-8"
    )

    # ---- 3) backgrounds + BGM ---------------------------------------------
    bg_dir = out / BG_SUBDIR
    bg_segments: list[BackgroundSegment] = []
    default_bg: Path | None = None
    default_bg_ready = False
    gap_final = script.narration_gap_seconds / atempo
    for index, timing in enumerate(timings):
        segment_duration = timing.duration_raw / atempo + (
            gap_final if index < len(timings) - 1 else 0.0
        )
        source = resolve_asset(timing.scene.background, script.base_dir) or resolve_asset(
            script.thumbnail.background, script.base_dir
        )
        if source is not None:
            if not source.is_file():
                raise ScriptError(f"background image not found: {source}")
            suffix = source.suffix.lower() or ".png"
            if suffix not in ALLOWED_BG_SUFFIXES:
                raise ScriptError(f"unsupported background image type: {source.suffix}")
            dest = bg_dir / f"bg_{index + 1:02d}{suffix}"
            if not dry_run and source.resolve() != dest.resolve():
                shutil.copyfile(source, dest)
        else:
            if default_bg is None:
                default_bg = bg_dir / "bg_default.png"
                if not dry_run and not default_bg_ready:
                    default_rel = f"{BG_SUBDIR}/bg_default.png"
                    cmd = build_default_background_command(
                        config.ffmpeg,
                        default_rel,
                        script.output.width,
                        script.output.height,
                    )
                    try:
                        run_command(cmd, cwd=out)
                    except RenderError:
                        # Fallback: a plain dark solid background is always available.
                        cmd = [
                            config.ffmpeg,
                            "-y",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-f",
                            "lavfi",
                            "-i",
                            f"color=c=0x101820:s={script.output.width}x{script.output.height}:d=1",
                            "-frames:v",
                            "1",
                            default_rel,
                        ]
                        run_command(cmd, cwd=out)
                    commands.append(cmd)
                    default_bg_ready = True
            dest = default_bg
        bg_segments.append(BackgroundSegment(dest, round(segment_duration, 4)))
    write_concat_list(bg_segments, bg_dir / "concat.txt")

    bgm_path = resolve_asset(script.bgm.file, script.base_dir)
    if script.bgm.file and (bgm_path is None or not bgm_path.is_file()):
        raise ScriptError(f"bgm file not found: {script.bgm.file}")
    bgm_name: str | None = None
    if bgm_path is not None:
        bgm_name = f"{AUDIO_SUBDIR}/bgm{bgm_path.suffix.lower() or '.mp3'}"
        if not dry_run:
            shutil.copyfile(bgm_path, out / bgm_name)

    # ---- 4) compose video --------------------------------------------------
    subtitles_name = "subtitles.ass" if cues else None
    fonts_dir = str(Path(font_file).resolve().parent) if font_file else None
    compose_cmd = build_compose_command(
        ffmpeg=config.ffmpeg,
        bg_concat=f"{BG_SUBDIR}/concat.txt",
        narration=f"{AUDIO_SUBDIR}/narration_raw.wav",
        bgm_file=bgm_name,
        subtitles_file=subtitles_name,
        output=script.output,
        atempo=atempo,
        total_seconds=total_seconds,
        bgm=script.bgm if bgm_name else None,
        out_file="video.mp4",
        fonts_dir=fonts_dir,
    )
    video_written = False
    if not dry_run:
        _say(progress, "render: composing 9:16 video")
        run_command(compose_cmd, cwd=out)
        commands.append(compose_cmd)
        video_written = True

    # ---- 5) thumbnail ------------------------------------------------------
    (out / "thumbnail.svg").write_text(
        render_thumbnail_svg(
            script.thumbnail,
            title=script.title,
            width=script.output.width,
            height=script.output.height,
        ),
        encoding="utf-8",
    )
    thumbnail_png: str | None = None
    if not font_file:
        warnings.append(
            "thumbnail PNG skipped: no Korean font found (set thumbnail.font_file or SHORTS_FONT_FILE)"
        )
    elif not dry_run:
        _say(progress, "thumbnail: rendering PNG")
        headline = (script.thumbnail.headline or script.title).strip()
        subheadline = script.thumbnail.subheadline.strip()
        badge = script.thumbnail.badge.strip()
        headline_file: str | None = None
        subheadline_file: str | None = None
        badge_file: str | None = None
        if headline:
            (out / "thumbnail_headline.txt").write_text("\n".join(wrap_text(headline, 10)), encoding="utf-8")
            headline_file = "thumbnail_headline.txt"
        if subheadline:
            (out / "thumbnail_subheadline.txt").write_text(subheadline, encoding="utf-8")
            subheadline_file = "thumbnail_subheadline.txt"
        if badge:
            (out / "thumbnail_badge.txt").write_text(badge, encoding="utf-8")
            badge_file = "thumbnail_badge.txt"
        thumb_bg = default_bg if default_bg is not None else bg_segments[0].path
        try:
            thumb_bg_rel = Path(thumb_bg).resolve().relative_to(out.resolve()).as_posix()
        except ValueError:
            thumb_bg_rel = str(Path(thumb_bg).resolve())
        thumb_cmd = build_thumbnail_png_command(
            ffmpeg=config.ffmpeg,
            background=thumb_bg_rel,
            headline_file=headline_file,
            subheadline_file=subheadline_file,
            badge_file=badge_file,
            font_file=font_file,
            out_file="thumbnail.png",
            width=script.output.width,
            height=script.output.height,
            accent_color=script.thumbnail.accent_color,
        )
        try:
            run_command(thumb_cmd, cwd=out)
            commands.append(thumb_cmd)
            thumbnail_png = "thumbnail.png"
        except RenderError as exc:
            warnings.append(f"thumbnail PNG failed: {exc}")

    # ---- 6) description + manifest -----------------------------------------
    (out / "description.txt").write_text(build_description(script), encoding="utf-8")
    timeline = [
        {
            "index": index,
            "id": timing.scene.id,
            "start": round(timing.offset_raw / atempo, 3),
            "end": round((timing.offset_raw + timing.duration_raw) / atempo, 3),
            "on_screen": timing.scene.on_screen,
            "text": timing.scene.text,
        }
        for index, timing in enumerate(timings, start=1)
    ]
    manifest: dict = {
        "tool": TOOL_NAME,
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": mode,
        "simulated": mode == "mock",
        "dry_run": dry_run,
        "title": script.title,
        "slug": script.slug,
        "language": script.language,
        "total_seconds": total_seconds,
        "raw_seconds": raw_total,
        "alignment": "estimated" if (dry_run or mode == "mock") else "elevenlabs",
        "settings": {
            "voice_model": script.voice.model_id,
            "voice_id": script.voice.voice_id or ("mock-voice" if mode == "mock" else ""),
            "speed": script.voice.speed,
            "atempo": atempo,
            "narration_gap_seconds": script.narration_gap_seconds,
            "bgm": {
                "enabled": bool(bgm_name),
                "volume_db": script.bgm.volume_db,
                "fade_in_seconds": script.bgm.fade_in_seconds,
                "fade_out_seconds": script.bgm.fade_out_seconds,
                "fade_curve": script.bgm.fade_curve,
                "duck": script.bgm.duck,
            },
            "subtitles": {
                "max_chars": script.subtitles.max_chars,
                "max_lines": script.subtitles.max_lines,
                "font_name": subtitle_font,
                "configured_font_name": script.subtitles.font_name,
                "font_size": script.subtitles.font_size,
                "margin_v": script.subtitles.margin_v,
                "wrap_mode": script.subtitles.wrap_mode,
            },
            "output": {
                "width": script.output.width,
                "height": script.output.height,
                "fps": script.output.fps,
                "crf": script.output.crf,
                "preset": script.output.preset,
                "audio_bitrate": script.output.audio_bitrate,
                "loudnorm": {
                    "enabled": script.output.loudnorm.enabled,
                    "target_lufs": script.output.loudnorm.target_lufs,
                    "true_peak_db": script.output.loudnorm.true_peak_db,
                    "lra": script.output.loudnorm.lra,
                },
            },
        },
        "timeline": timeline,
        "cues": len(cues),
        "files": {
            "video": "video.mp4" if video_written else None,
            "subtitles_srt": "subtitles.srt",
            "subtitles_ass": "subtitles.ass",
            "thumbnail_svg": "thumbnail.svg",
            "thumbnail_png": thumbnail_png,
            "description": "description.txt",
            "manifest": "manifest.json",
        },
        "commands": commands,
        "warnings": warnings,
    }
    if dry_run:
        manifest["planned_command"] = compose_cmd
    if mode == "mock":
        manifest["disclaimer"] = (
            "MOCK RUN — synthetic tone audio (not a real voice) and estimated subtitle timing. "
            "Live mode calls ElevenLabs text-to-speech with timestamps."
        )
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
