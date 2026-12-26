# Demo assets

`script.full.sample.json` references the files below. They are not committed
(binary demo files stay out of git); generate them locally with the bundled
helper:

```bash
python3 scripts/make_demo_assets.py
```

That creates with ffmpeg (no external downloads, no third-party rights):

- `demo_bgm.wav` — a soft three-note sine chord, 12 seconds, 44.1 kHz stereo
- `bg_hook.png`, `bg_mid.png`, `bg_cta.png` — 1080×1920 gradient backgrounds

For real uploads, replace them with your own rights-cleared images and music.
