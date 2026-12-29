# Architecture

```text
                 script.json  (scenes, voice, bgm, subtitles, output, thumbnail)
                      │
                      ▼
        ┌───────────────────────────┐
        │ 1. TTS                    │  ElevenLabs /with-timestamps  (live)
        │    tts.py                 │  or MockTts deterministic tone (mock)
        └─────────────┬─────────────┘
                      │ per-scene audio + character alignment
                      ▼
        ┌───────────────────────────┐
        │ 2. narration concat       │  wavutil.concat_wavs
        │    (+ gaps, raw timeline) │  audio/narration_raw.wav
        └─────────────┬─────────────┘
                      │ raw offsets, raw durations
                      ▼
        ┌───────────────────────────┐
        │ 3. subtitles              │  subtitles.build_cues → subtitles.srt / .ass
        │    max_chars × max_lines  │  wrap_mode auto | char | word; times scaled by 1 / atempo
        └─────────────┬─────────────┘
                      │
                      ▼
        ┌───────────────────────────┐
        │ 4. backgrounds + BGM      │  backgrounds/bg_*.png  (or default gradient)
        │    video.py / audio.py    │  backgrounds/concat.txt (per-scene durations)
        └─────────────┬─────────────┘
                      │
                      ▼
        ┌───────────────────────────┐
        │ 5. compose (ffmpeg)       │  scale/crop/blur → fps → yuv420p → subtitles
        │    video.py               │  narration atempo + BGM fade-out (+duck) + amix (+loudnorm)
        └─────────────┬─────────────┘
                      │ video.mp4  (1080×1920, 30 fps, H.264 + AAC, faststart)
                      ▼
        ┌───────────────────────────┐
        │ 6. thumbnail + description│  thumbnail.svg (+ thumbnail.png), description.txt
        │    + manifest.json        │  timeline, cues, files, commands, warnings
        └───────────────────────────┘
```

## Modules

| Module | Responsibility |
| --- | --- |
| `models.py` | Script schema (v1), dataclasses, field-level validation, asset path resolution |
| `config.py` | TOML config (`ffmpeg`, `ffprobe`, ElevenLabs API base, timeout, default font) |
| `tts.py` | ElevenLabs `/with-timestamps` client, payload/response parsing, `MockTts` |
| `timing.py` | Alignment validation, Korean syllable/duration estimation, proportional alignment |
| `subtitles.py` | Wrap mode (`auto`/`char`/`word`), cue timing, SRT and ASS writers |
| `audio.py` | ffmpeg filter builders: narration `atempo`, BGM `afade` (+curve), sidechain ducking, mix, `loudnorm` |
| `video.py` | concat list writer, filtergraph + compose command builder, ffmpeg runner, error tail |
| `thumbnail.py` | SVG template, ffmpeg `drawtext` PNG command, Korean font detection & fallback |
| `pipeline.py` | Orchestration, warnings, manifest |
| `cli.py` | `shorts-pipeline run | validate` |

## Output directory

```text
out/short/
├── audio/
│   ├── scene_01.mp3 / .wav      (per-scene TTS output)
│   ├── scene_01.wav             (48 kHz mono, live mode only)
│   ├── narration_raw.wav        (all scenes + gaps, before atempo)
│   └── bgm.<ext>                (copy of your BGM, if configured)
├── backgrounds/
│   ├── bg_01.png …              (copied scene backgrounds or generated default)
│   └── concat.txt               (ffconcat list with per-scene durations)
├── subtitles.srt
├── subtitles.ass
├── thumbnail.svg
├── thumbnail.png                (when a Korean font is available)
├── description.txt              (hook, AI-disclosure line, hashtags, CTA)
├── manifest.json
└── video.mp4                    (unless --dry-run)
```

## Timeline model

1. Each scene is synthesized at ElevenLabs `speed = 1.0`.
2. Scene audio is concatenated with `narration_gap_seconds` of silence. This is
   the **raw timeline**; alignment times are relative to each scene's start and
   are shifted by its raw offset.
3. `atempo` (default `1.0`, sample `1.08`) is applied to the whole narration by
   ffmpeg. Every time value in the final video is `raw / atempo`, including
   subtitle cues and background segment durations.
4. `total_seconds = raw_total / atempo`. The compose command cuts video and
   audio to this length (`-t`), pads narration if needed (`apad`), and fades
   BGM out at `total_seconds - bgm.fade_out_seconds` (optional `bgm.fade_curve`).
5. With `bgm.duck: true`, the narration also feeds a `sidechaincompress` key so
   the BGM dips under speech; with `output.loudnorm.enabled: true`, the final
   mix passes through `loudnorm=I=…:TP=…:LRA=…` before AAC encoding.
6. Subtitle line wrapping follows `subtitles.wrap_mode`: `auto` picks `char`
   for Hangul text and `word` for Latin text, so English words are never split
   across lines.

## Mock vs live vs dry-run

| | TTS | Subtitle timing | ffmpeg | `manifest.simulated` |
| --- | --- | --- | --- | --- |
| `--mode mock` | `MockTts` (tone) | proportional estimate | runs | `true` |
| `--mode live` | ElevenLabs | API alignment | runs | `false` |
| `--dry-run` | none | proportional estimate | none (plan only) | mode-dependent, `dry_run: true` |

The mock voice is a gated sine tone — never a voice — and every mock manifest
carries a `MOCK RUN` disclaimer.
