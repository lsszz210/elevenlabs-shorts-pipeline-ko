# Optimisation tips (what actually moved the needle)

These notes come from running a daily Korean Shorts workflow and generalising
it into this pipeline. Numbers are starting points, not laws — measure on your
own channel.

## Voice & pacing

- **Generate at `speed = 1.0`, then `atempo`.** Asking the TTS model for a
  high speed (e.g. 1.15+) tends to break the timbre. Keep ElevenLabs `speed`
  at 1.0 (`voice.speed`) and use `voice.atempo: 1.08–1.15` (pitch-preserving
  ffmpeg `atempo`) for the final tempo. Subtitle timing is scaled
  automatically.
- **Keep sentences short.** Korean narration at ~6.3 syllables/second is
  natural; one sentence (15–30 syllables) per breath is easy to subtitle and
  edit.
- **Numbers:** write them the way they should be read (`3만 5천 원`, `48%`,
  `2~3일`). Listen once per batch to catch pronunciation slips.
- **End on a complete sentence.** This pipeline pads/trims audio to the
  narration length — do not add a trailing cut that chops the last word.

## Subtitles

- `max_chars: 14–16`, `max_lines: 2` at `font_size: 62` on 1080×1920.
- `outline: 3`, `shadow: 1`, white text with black outline stays readable on
  bright and dark backgrounds alike.
- `margin_v: 240–300` clears the Shorts title/buttons/progress bar.
- Cue timing comes from ElevenLabs character timestamps, so subtitles land on
  the spoken syllable, not on an estimated beat.
- Font: pick a commercial-free Korean font (Noto Sans KR / Noto Sans CJK KR,
  Pretendard, Nanum Gothic). If the configured family is not installed, the
  pipeline switches to the installed family and passes `fontsdir=` to libass so
  Korean glyphs never render as empty boxes.

## Audio mix

- **BGM fade-out over the last 2–3 s** (`bgm.fade_out_seconds: 2.5`). An
  abrupt stop at the end is the most noticeable amateur detail.
- BGM at `volume_db: -18` (relative to narration at 0 dB) with `amix
  normalize=0` keeps the narration level intact.
- Use instrumental music only; vocals fight the narration.
- A short fade-in (`fade_in_seconds: 0.8`) avoids a click at the start.
- `alimiter=limit=0.95` prevents clipping when narration and BGM peak together.
- `bgm.fade_curve` (e.g. `qsin` or `hsin`) changes the fade shape from ffmpeg's
  linear `tri` default.
- `bgm.duck: true` sidechain-compresses the BGM under speech so the voice stays
  clear without lowering the music for the whole video.
- `output.loudnorm.enabled: true` normalises the final mix to −14 LUFS
  (`target_lufs`, `true_peak_db`, `lra`), which matches common Shorts targets.
- For English or mixed scripts, keep `subtitles.wrap_mode: "auto"` or `"word"`
  and raise `max_chars` to ~20–24 so lines break at word boundaries.

## Video

- Background: scale-to-cover + light blur (`background_blur: 24`) + slight dim
  (`background_brightness: -0.06`). It hides low-resolution source images and
  keeps subtitles legible.
- One background per beat (hook / body / CTA) is enough — the
  `backgrounds/concat.txt` list switches images at scene boundaries.
- Export: `crf: 20`, `preset: medium`, H.264 `yuv420p`, 30 fps, AAC 192 kbps,
  `+faststart` — good quality/size balance for Shorts.
- For higher quality uploads keep `crf` at 18–20; avoid `crf < 16` (huge files,
  no visible gain after platform re-encoding).

## SEO & packaging

- Title: front-load the search keyword (product/topic + condition/price).
- Description first line: keyword + concrete value; then the AI-disclosure
  line, 8–15 hashtags, and a CTA.
- Hook: problem + reward within 2–3 seconds; show the payoff text on screen in
  the first scene (`on_screen`).
- Thumbnail: 1–2 short lines, high contrast, consistent accent colour across
  your series.

## Workflow

- Keep one script JSON per video under version control; re-render after a text
  change costs only one TTS call per changed scene (unchanged scenes can be
  reused if you keep their audio files).
- `--dry-run` shows duration, cue count and the exact ffmpeg command before you
  spend any TTS characters or render time.
- The mock mode is for pipeline development and CI only — never publish its
  audio (it is a tone, not a voice).
