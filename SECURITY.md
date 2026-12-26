# Security Policy

## Reporting

- Please report security issues privately through this repository's
  **Security → Report a vulnerability** tab. Do not open a public issue with a
  secret value inside it.
- If a secret was exposed, rotate it at the provider first, then send a
  redacted note (rule + file:line only).

## What this repository promises

- Zero runtime dependencies: Python 3.11+ standard library plus `ffmpeg`
  (invoked as an external process). No Python packages, no telemetry.
- The ElevenLabs API key is read from `ELEVENLABS_API_KEY` (or
  `--api-key-env`), is never written to the manifest, subtitles, description,
  command list or logs, and is redacted from error messages via
  `shorts_pipeline.redact.redact`.
- ffmpeg commands are built as argument lists (`subprocess.run([...])`) — no
  shell, so a script title or path cannot inject shell commands.
- Text drawn into subtitles/thumbnails is escaped before rendering (ASS
  override braces neutralised, drawtext uses UTF-8 `textfile=`).
- `scripts/scan_secrets.py` scans the repository for API-key shapes, private
  keys, emails, Korean phone numbers, business registration numbers and resident
  registration numbers. It runs in CI on every push.
- CI uses `permissions: contents: read` and uploads no artifacts.

## Scope limits

- `scripts/scan_secrets.py` is a pattern-based safety net, not a guarantee.
- `--mode live` sends your script text to the ElevenLabs API. Do not put
  personal or confidential information in a script you would not otherwise
  send to that service.
- Only use background images, BGM and fonts that you have the right to use.
  The repository ships no third-party media; demo assets are generated locally
  with ffmpeg.
