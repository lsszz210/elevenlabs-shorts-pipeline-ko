# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-29

### Added

- **Subtitle wrap modes** (`subtitles.wrap_mode`): `auto` (default — `char` for
  Hangul text, `word` for Latin text), `char` (original hard cut at `max_chars`)
  and `word` (break at spaces only; a Latin word is never split). Sentence
  splitting now ignores decimals and version numbers (`3.5`, `v1.1`).
- **BGM fade curve** (`bgm.fade_curve`): `tri` (default), `qsin`, `hsin`, `esin`,
  `log`, `par`, `exp`, `qua`, `cub`, `squ`, `cbr` — passed to ffmpeg `afade`.
- **BGM ducking** (`bgm.duck`, `duck_ratio`, `duck_threshold_db`,
  `duck_attack_ms`, `duck_release_ms`): sidechain-compresses the BGM under the
  narration (`asplit` + `sidechaincompress`).
- **EBU R128 loudness normalisation** (`output.loudnorm.enabled`, `target_lufs`,
  `true_peak_db`, `lra`): appends `loudnorm=I=…:TP=…:LRA=…` to the final mix.
- **English sample** `examples/script.en.sample.json`: English scenes with
  `wrap_mode: word`, `fade_curve: qsin`, `duck: true` and `loudnorm` enabled.
- `manifest.json` records `subtitles.wrap_mode`, `bgm.fade_curve`, `bgm.duck`
  and the `output.loudnorm` block; `validate` prints them.
- Docs (`README.md`, `README.ko.md`, `docs/architecture.md`,
  `docs/optimization-tips.md`) and tests (122 → 151, all offline) for the new
  options, including a mock render with ducking + loudnorm.

### Changed

- Default behaviour is unchanged: scripts written for 0.1.0 keep producing the
  same subtitles, fades and mix unless the new fields are set.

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
