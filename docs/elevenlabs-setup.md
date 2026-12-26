# ElevenLabs setup (live mode)

## 1. API key

Create a key in your ElevenLabs dashboard and export it in the shell where you
run the pipeline:

```bash
export ELEVENLABS_API_KEY=...
```

The pipeline reads it from the environment only (`--api-key-env` can point at
another variable). It is never written to `manifest.json`, subtitles, logs or
the ffmpeg command list; API error messages are redacted before they are shown.

## 2. Voice id

Find the voice id of your own voice (or a voice you are licensed to use) in the
ElevenLabs dashboard and put it in the script:

```json
"voice": {
  "voice_id": "YOUR_VOICE_ID",
  "model_id": "eleven_multilingual_v2",
  "speed": 1.0,
  "atempo": 1.08
}
```

`voice_id` may stay empty for `--mode mock`.

## 3. Model and settings

- `model_id`: `eleven_multilingual_v2` is a good default for Korean.
  `eleven_flash_v2_5` is faster/lower-latency if your plan includes it; pick
  the one that sounds best on your voice and verify against your plan.
- `voice_settings` sent per request: `stability`, `similarity_boost`, `style`,
  `use_speaker_boost`, `speed` (valid range 0.7–1.2).
- **Keep `speed` at 1.0.** Use `voice.atempo` (ffmpeg, pitch-preserving) for a
  faster tempo; the pipeline scales subtitle and scene timing automatically.
- `output_format` default `mp3_44100_128` works on lower tiers. The pipeline
  converts each scene to 48 kHz mono WAV with ffmpeg before concatenation.
  (Higher bitrate MP3 and 44.1 kHz PCM/WAV require higher plan tiers.)

## 4. What is called

```http
POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128
xi-api-key: <ELEVENLABS_API_KEY>
Content-Type: application/json

{
  "text": "...",
  "model_id": "eleven_multilingual_v2",
  "language_code": "ko",
  "voice_settings": {
    "stability": 0.4,
    "similarity_boost": 0.8,
    "style": 0.0,
    "use_speaker_boost": true,
    "speed": 1.0
  }
}
```

Response (JSON):

```json
{
  "audio_base64": "...",
  "alignment": {
    "characters": ["안", "녕", ...],
    "character_start_times_seconds": [0.0, 0.08, ...],
    "character_end_times_seconds": [0.08, 0.16, ...]
  },
  "normalized_alignment": { "...": "..." }
}
```

The pipeline prefers `alignment` (matches the original Korean text) and falls
back to `normalized_alignment` or a proportional estimate when alignment is
absent or does not match the text length (a warning is recorded in the
manifest).

## 5. Characters and cost

Each scene is one request: the characters of the scene text are charged to your
ElevenLabs quota. `--dry-run` makes **no** TTS calls; use it to finalise the
script, subtitles layout and duration before spending characters.

## 6. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `ELEVENLABS_API_KEY is not set` | env var missing in this shell | `export ELEVENLABS_API_KEY=...` |
| `ElevenLabs API error (HTTP 401)` | wrong/expired key | create a new key |
| `HTTP 422` | invalid voice id or parameter (e.g. speed out of 0.7–1.2) | check `voice_id`, `voice.speed` |
| `HTTP 429` | quota/rate limit | wait or reduce scenes/retries |
| Subtitles render as boxes | no Korean font available to libass | install `fonts-noto-cjk`, or set `thumbnail.font_file` / `SHORTS_FONT_FILE` to a Korean font file |

## 7. Privacy

Your script text is sent to ElevenLabs in live mode. Do not put personal or
confidential information in a script. See `SECURITY.md`.
