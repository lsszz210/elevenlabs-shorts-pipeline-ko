# Contributing

Thanks for considering a contribution!

## Before you open a pull request

1. Keep runtime dependencies at **zero** (Python 3.11+ stdlib + `ffmpeg`).
2. Run the local checks:
   ```bash
   python3 scripts/scan_secrets.py .
   PYTHONPATH=src python3 -m unittest discover -s tests -v
   PYTHONPATH=src python3 -m shorts_pipeline run --script examples/script.sample.json \
     --config examples/pipeline.sample.toml --out /tmp/shorts-smoke --mode mock --dry-run --quiet
   ```
3. Do not commit: API keys, `.env` files, personal emails/phone numbers,
   channel-internal files, unpublished audio/video, or generated outputs
   (`out/` is git-ignored).
4. Demo assets stay out of git — `scripts/make_demo_assets.py` regenerates them.

## Adding a feature

- Keep each stage in its own module (`tts`, `subtitles`, `audio`, `video`,
  `thumbnail`, `pipeline`).
- Add or update tests under `tests/` (the suite must pass offline without an
  API key; use the local HTTP stub pattern from `tests/test_tts.py`).
- Update `CHANGELOG.md` and, when a setting changes, the sample scripts in
  `examples/`.
- Never weaken the honest labelling: mock runs must keep `simulated: true`,
  the `MOCK RUN` disclaimer, and dry runs must stay `dry_run: true`.

## Commit messages

Short, imperative subject lines, e.g. `feat: add ASS font fallback`,
`fix: clamp subtitle cue end to video length`, `docs: add BGM fade-out tip`.
