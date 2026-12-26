# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-26

### Added

- Script JSON schema (v1) with strict validation (`shorts_pipeline.models`).
- ElevenLabs TTS client using `/v1/text-to-speech/{voice_id}/with-timestamps`
  (stdlib `urllib`, alignment parsing, redacted errors) and an offline
  `MockTts` (deterministic tone + proportional alignment).
- Narration concatenation (WAV) with per-scene gaps and optional
  pitch-preserving `atempo` post-processing (generate at `speed=1.0`).
- Subtitle cue builder with Korean-aware wrapping → SRT and ASS (named style,
  font-size/margin/outline settings) and burn-in via ffmpeg `subtitles`.
- BGM loop/trim with `afade=t=in` and **2–3 s `afade=t=out`** fade-out, mixed
  without normalisation (`amix normalize=0`) and limited (`alimiter`).
- 9:16 ffmpeg compose command (scale/crop/blur background, `fps`, `yuv420p`,
  libx264, AAC 48 kHz, `+faststart`), multi-scene background concat list,
  ffmpeg `gradients` default background.
- Thumbnail template: dependency-free SVG + optional PNG via ffmpeg `drawtext`
  (UTF-8 text files, Korean font auto-detection, subtitle font fallback and
  `fontsdir` so libass finds the font even without fontconfig config).
- Description block (`description.txt`) with AI-disclosure line and hashtags.
- Manifest (`manifest.json`) with timeline, cues, files, redacted command list,
  warnings, `dry_run` and `simulated` flags.
- CLI: `shorts-pipeline run | validate` (`--mode mock|live`, `--dry-run`).
- Docs: architecture, pre-publish checklist, optimisation tips, ElevenLabs setup.
- CI: unit tests on Python 3.11/3.12, secret/PII scan, mock dry-run smoke,
  `permissions: contents: read`, no artifact uploads.
