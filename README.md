# elevenlabs-shorts-pipeline-ko

A production-shaped **Korean YouTube Shorts pipeline**: one script JSON goes in,
one vertical MP4 comes out.

```text
script JSON → ElevenLabs TTS with character timestamps → SRT/ASS subtitles
            → BGM with 2–3 s fade-out → ffmpeg 1080×1920 render → thumbnail template
```

> **Unofficial community project.** Not affiliated with or endorsed by ElevenLabs.
> "ElevenLabs" is a trademark of ElevenLabs, Inc. You are responsible for the
> rights to the voice, images, music and fonts you use.

[한국어 안내는 README.ko.md](README.ko.md)

## Highlights

- **Real timestamps, not guesswork.** Uses ElevenLabs
  `/v1/text-to-speech/{voice_id}/with-timestamps` so Korean subtitles land on
  the spoken syllable. Falls back to proportional timing only when alignment is
  missing (with a manifest warning).
- **The details that make a Shorts look finished**: pitch-preserving `atempo`
  after `speed=1.0` synthesis, 2–3 s BGM `afade=t=out` (with selectable fade curve
  and optional sidechain ducking under the narration), EBU R128 loudness
  normalisation, narration played to the end, per-scene background cuts, ASS
  subtitles with readable outline/margins, and a 1080×1920 H.264/AAC `+faststart` export.
- **Korean and Latin-script subtitles**: `wrap_mode` = `auto` (Hangul → char wrap,
  English → word wrap), `char` or `word`. Word wrap never splits a word, and
  sentence splitting ignores decimals/version numbers like `3.5` or `v1.1`.
- **Mock mode, zero API key.** A deterministic synthetic tone + estimated
  alignment exercises the whole pipeline in CI and unit tests. Every mock run
  is labelled `simulated: true` with a `MOCK RUN` disclaimer.
- **Dry-run planner.** `--dry-run` validates the script, writes subtitles/SVG
  and the exact ffmpeg command without calling TTS or rendering.
- **Zero Python dependencies** (stdlib + `ffmpeg`), MIT license, secret/PII
  scan in CI (`permissions: contents: read`, no artifacts).
- **No private data in the repo**: no channel names, affiliate links, API keys
  or real contact details — only a generic sample script.

## Requirements

- Python **3.11+**
- `ffmpeg` with `libx264`, `aac`, `libass` (`subtitles` filter) — `drawtext`
  is optional (PNG thumbnail), `gradients` is optional (default backgrounds)
- A commercial-free Korean font (e.g. Noto Sans KR / Noto Sans CJK KR) for
  subtitle burn-in and PNG thumbnails

## Quick start (no API key)

```bash
git clone https://github.com/lsszz210/elevenlabs-shorts-pipeline-ko.git
cd elevenlabs-shorts-pipeline-ko
export PYTHONPATH=src          # or: pip install -e .

# 1) validate the sample script
python3 -m shorts_pipeline validate --script examples/script.sample.json

# 2) plan only — no TTS call, no ffmpeg render
python3 -m shorts_pipeline run --script examples/script.sample.json \
  --config examples/pipeline.sample.toml --out out/dryrun --mode mock --dry-run

# 3) full mock render (synthetic tone voice, real ffmpeg)
python3 -m shorts_pipeline run --script examples/script.sample.json \
  --config examples/pipeline.sample.toml --out out/demo --mode mock
```

```text
OK: slug=tumbler-clean-3steps scenes=5 language=ko
estimated narration: raw=24.5s atempo=1.08 final=22.6s
bgm=no fade_out=2.5s | subtitles max_chars=16 max_lines=2 | output=1080x1920@30fps | ffmpeg=ffmpeg
wrap_mode=auto | bgm curve=tri duck=False | loudnorm=off

mode: mock  simulated: True  duration: 22.64s  cues: 9
files: video, subtitles_srt, subtitles_ass, thumbnail_svg, thumbnail_png, description, manifest
NOTE: mock run — synthetic tone audio (not a real voice)
```

### English sample (word wrap + BGM ducking + loudness normalisation)

`examples/script.en.sample.json` is an English script that uses the v1.1.0
options: `wrap_mode: "word"`, `fade_curve: "qsin"`, `duck: true` (activates as
soon as you set `bgm.file`) and `loudnorm` enabled.

```bash
python3 -m shorts_pipeline validate --script examples/script.en.sample.json \
  --config examples/pipeline.sample.toml
python3 -m shorts_pipeline run --script examples/script.en.sample.json \
  --config examples/pipeline.sample.toml --out out/demo-en --mode mock
```

### Full sample (BGM + per-scene backgrounds + thumbnail PNG)

`examples/script.full.sample.json` adds a generated BGM and three background
images. The binary files are not committed; create them locally with ffmpeg:

```bash
python3 scripts/make_demo_assets.py     # writes examples/assets/demo_bgm.wav + bg_*.png
python3 -m shorts_pipeline run --script examples/script.full.sample.json \
  --config examples/pipeline.sample.toml --out out/demo-full --mode mock
```

## Live mode (ElevenLabs)

```bash
export ELEVENLABS_API_KEY=...
# set "voice_id" in your script's "voice" block (see docs/elevenlabs-setup.md)

python3 -m shorts_pipeline run --script my_episode.json --out out/ep01 --mode live
```

Keep `voice.speed` at `1.0` and use `voice.atempo` (e.g. `1.08`) for a faster
tempo — the pipeline scales subtitle and scene timing for you. See
[docs/elevenlabs-setup.md](docs/elevenlabs-setup.md) for model choices,
supported `output_format`s and troubleshooting.

## CLI

| Command | What it does |
| --- | --- |
| `shorts-pipeline validate --script S [--config C]` | Validate script + config, print estimated duration |
| `shorts-pipeline run --script S [--config C] --out DIR [--mode mock\|live] [--dry-run] [--quiet]` | Run the pipeline |
| `python3 -m shorts_pipeline ...` | Same without installing (`PYTHONPATH=src`) |

`--api-key-env NAME` reads the key from another environment variable (default
`ELEVENLABS_API_KEY`).

## Script JSON (v1)

```jsonc
{
  "version": 1,
  "title": "텀블러 냄새 없애는 3단계",
  "slug": "tumbler-clean-3steps",          // ^[a-z0-9][a-z0-9_-]{1,60}$
  "language": "ko",
  "voice": {
    "voice_id": "",                         // required in live mode
    "model_id": "eleven_multilingual_v2",
    "stability": 0.4, "similarity_boost": 0.8, "style": 0.0,
    "use_speaker_boost": true,
    "speed": 1.0,                           // ElevenLabs speed (0.7–1.2)
    "atempo": 1.08,                         // ffmpeg post-process (0.5–2.0)
    "output_format": "mp3_44100_128"
  },
  "narration_gap_seconds": 0.2,
  "scenes": [
    { "id": "hook", "on_screen": "텀블러 냄새, 3단계면 끝", "background": "", "text": "..." }
    // 1–12 scenes, unique ids, text ≤ 700 chars, background optional
  ],
  "bgm": { "file": "", "volume_db": -18.0, "fade_in_seconds": 0.8, "fade_out_seconds": 2.5,
           "fade_curve": "tri", "duck": false, "duck_ratio": 8.0, "duck_threshold_db": -26.0,
           "duck_attack_ms": 5.0, "duck_release_ms": 300.0 },
  "subtitles": { "max_chars": 16, "max_lines": 2, "font_name": "Noto Sans KR",
                 "font_size": 62, "margin_v": 260, "outline": 3, "shadow": 1,
                 "primary_color": "&H00FFFFFF", "outline_color": "&H00000000",
                 "wrap_mode": "auto" },                    // auto | char | word
  "output": { "width": 1080, "height": 1920, "fps": 30, "crf": 20, "preset": "medium",
              "audio_bitrate": "192k", "background_blur": 24, "background_brightness": -0.06,
              "loudnorm": { "enabled": false, "target_lufs": -14.0, "true_peak_db": -1.5, "lra": 11.0 } },
  "thumbnail": { "headline": "...", "subheadline": "...", "badge": "살림 꿀팁",
                 "accent_color": "#FFD400", "background": "", "font_file": "" },
  "disclosure": "음성은 AI로 합성했습니다.",
  "hashtags": ["#텀블러세척", "..."],
  "description_hook": "...",
  "cta": "..."
}
```

Invalid fields are rejected with a field path (e.g. `scenes[2].text: must not be empty`).
Relative paths (`background`, `bgm.file`, `thumbnail.background`, `thumbnail.font_file`)
resolve against the script file's directory. All v1.1.0 fields above are optional —
scripts written for v0.1.0 keep working unchanged.

### Subtitle wrap modes (`subtitles.wrap_mode`)

| Value | Behaviour |
| --- | --- |
| `auto` (default) | `char` when the scene text contains Hangul, `word` otherwise |
| `char` | Hard cut at `max_chars` (original behaviour — best for Korean) |
| `word` | Break at spaces only; a Latin word is never split (a single token longer than `max_chars`, e.g. a URL, is split as a last resort) |

### Audio profiles (`bgm.*`, `output.loudnorm`)

| Field | Default | Meaning |
| --- | --- | --- |
| `bgm.fade_curve` | `tri` | ffmpeg `afade` curve for fade-in/out: `tri`, `qsin`, `hsin`, `esin`, `log`, `par`, `exp`, `qua`, `cub`, `squ`, `cbr` |
| `bgm.duck` | `false` | Sidechain-compress the BGM under the narration (`sidechaincompress`) |
| `bgm.duck_ratio` / `duck_threshold_db` | `8.0` / `-26.0` | Ducking strength (1–20) and trigger level (−60–0 dB) |
| `bgm.duck_attack_ms` / `duck_release_ms` | `5.0` / `300.0` | Ducking envelope in milliseconds |
| `output.loudnorm.enabled` | `false` | Apply EBU R128 loudness normalisation to the final mix |
| `output.loudnorm.target_lufs` / `true_peak_db` / `lra` | `-14.0` / `-1.5` / `11.0` | Loudness target (−30 to −8 LUFS), true-peak ceiling (−9 to 0 dB), loudness range (1–50) |

## Output directory

```text
out/demo/
├── audio/scene_01.mp3 …  scene_01.wav …  narration_raw.wav  bgm.mp3
├── backgrounds/bg_01.png …  concat.txt
├── subtitles.srt  subtitles.ass
├── thumbnail.svg  thumbnail.png
├── description.txt   (hook + AI disclosure + hashtags + CTA)
├── manifest.json     (timeline, cues, files, commands, warnings)
└── video.mp4         (1080×1920, 30 fps, H.264 + AAC, +faststart)
```

`manifest.json` records `mode`, `simulated`, `dry_run`, `alignment`
(`elevenlabs` | `estimated`), the scene timeline, cue count, written files, the
ffmpeg command list (no secrets) and any warnings (e.g. font fallback).

## How it works

See [docs/architecture.md](docs/architecture.md) for the pipeline diagram,
module map and timeline model. In short:

1. Each scene is synthesized separately (ElevenLabs with timestamps, or mock).
2. Scene audio + gaps are concatenated into `narration_raw.wav`.
3. Subtitle cues are built from the character alignment, scaled by `1/atempo`.
4. Backgrounds are copied/generated and listed in an ffconcat file with
   per-scene durations.
5. One ffmpeg command renders video + burned-in ASS subtitles + narration
   `atempo` + BGM `afade` mix (optional ducking and `loudnorm`) → `video.mp4`.
6. Thumbnail SVG (+ optional PNG via `drawtext`), description and manifest are
   written.

## Before you publish

The full checklist is in [docs/checklist.md](docs/checklist.md). The essentials:

- Hook within 2–3 s; one idea per scene; closing CTA.
- `max_chars` 14–16, 2 lines, `margin_v` 240–300 (clear of the Shorts UI).
- BGM instrumental only, `volume_db` ≈ −18, **fade out 2–3 s**, narration to
  the end of the video.
- Keep the AI-disclosure line in `description.txt`; use rights-cleared images,
  music and fonts.
- Watch the final file once end-to-end before upload.

More: [docs/optimization-tips.md](docs/optimization-tips.md).

## Security & privacy

- API key from `ELEVENLABS_API_KEY` only; excluded from manifests, logs,
  subtitles, descriptions and ffmpeg commands; redacted from errors
  (`shorts_pipeline.redact`).
- ffmpeg is invoked with argument lists (no shell).
- ASS override braces are neutralised; drawtext text is passed via UTF-8
  `textfile=`.
- `scripts/scan_secrets.py` scans the repo for API-key shapes, private keys,
  emails, Korean phone/business/resident numbers; it runs in CI on every push.
- CI: `permissions: contents: read`, no artifact upload.

## Prior art & design notes

Public projects were reviewed for scope and structure (nothing was copied):

- [`rushindrasinha/youtube-shorts-pipeline`](https://github.com/rushindrasinha/youtube-shorts-pipeline) — end-to-end Shorts automation
- [`hassancs91/claude-faceless-shorts-creator`](https://github.com/hassancs91/claude-faceless-shorts-creator) — word-exact captions with ElevenLabs
- [`feyzilim/clipfactory`](https://github.com/feyzilim/clipfactory) — topic + template → ffmpeg vertical render
- [`sasharun/awesome-faceless`](https://github.com/sasharun/awesome-faceless) — landscape of faceless Shorts tools
- [ElevenLabs API docs](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps) — `with-timestamps` endpoint and alignment shape

What this repository adds: a Korean-first, Korean-subtitle-aware pipeline with
character-level timing, a 2–3 s BGM fade-out, mock/offline CI, dry-run planning
and no third-party Python dependencies.

## Development

```bash
python3 scripts/scan_secrets.py .
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m shorts_pipeline run --script examples/script.sample.json \
  --config examples/pipeline.sample.toml --out /tmp/shorts-smoke --mode mock --dry-run --quiet
PYTHONPATH=src python3 -m shorts_pipeline validate --script examples/script.en.sample.json
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[CHANGELOG.md](CHANGELOG.md).

## License

MIT © 2026 Sangseon Lee (Human API Lab). See [LICENSE](LICENSE).
