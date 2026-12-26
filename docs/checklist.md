# Pre-publish checklist (Korean Shorts)

A practical checklist for a 30–60 s vertical video produced with this
pipeline. Each item maps to a setting or output file in this repository.

## 1. Script (`script.json`)

- [ ] **Hook in the first 2–3 seconds** — the first scene names the problem
      and the payoff (`hook` scene, ≤ 2 sentences).
- [ ] **One idea per scene** — 3–6 scenes, 1–2 sentences each; no scene longer
      than ~150 Korean characters.
- [ ] **Numbers are written for reading** — match what the voice should say
      (e.g. `3만 5천 원`, `48%`) and listen once to the result.
- [ ] **Closing CTA** — last scene asks for the concrete next action
      (save, follow, check the link).
- [ ] **Description** — `description_hook` has the search keywords in the
      first line; `hashtags` has 8–15 relevant tags; `cta` closes.
- [ ] **AI disclosure** — keep `disclosure` (`음성은 AI로 합성했습니다.`) in
      `description.txt`, and follow the platform's AI-content labelling rules.
- [ ] **Rights** — every product image, background image, BGM and font is
      yours or licensed for commercial use. No personal or confidential data in
      the script text.

## 2. Voice (`voice`)

- [ ] `voice_id` is your cloned/authorised voice; do not paste someone else's.
- [ ] `speed` stays at `1.0`; use `atempo` (e.g. `1.08`) for a faster tempo.
- [ ] `model_id` matches your language needs (`eleven_multilingual_v2` default).
- [ ] Listen to the full narration once: numbers, dates, English words,
      honorific endings and the sentence ending.

## 3. Subtitles (`subtitles`, `subtitles.srt` / `.ass`)

- [ ] `max_chars` 14–16 for Korean (2 lines maximum); `max_lines` 2.
- [ ] Font size ≥ 58 at 1080×1920; outline 3, shadow 1 for contrast on any
      background.
- [ ] `margin_v` 240–300 so the YouTube Shorts UI (title, buttons, progress
      bar) does not cover the text.
- [ ] Cues end before the scene's silence gap; no cue sits on screen with no
      speech.
- [ ] Open a rendered frame and read the subtitles at phone size.

## 4. Audio (`bgm`, `audio/`)

- [ ] Narration is audible over the BGM (`volume_db` around −18 dB; raise the
      BGM if it is too quiet, lower it if it masks speech).
- [ ] BGM has **no vocals** (lyrics compete with narration).
- [ ] BGM does not cut off abruptly: `fade_out_seconds` is 2–3 s and the last
      2–3 seconds of `video.mp4` fade to silence.
- [ ] Narration runs **to the end** of the video (no truncated final sentence).
- [ ] No clipping: check the loudness with `ffmpeg -i video.mp4 -af volumedetect -f null -`.

## 5. Video (`output`, `video.mp4`)

- [ ] 1080×1920, 30 fps, H.264 (`yuv420p`) + AAC 48 kHz stereo, `+faststart`.
- [ ] Background is static/high-quality (no shaky footage); text stays
      readable over it (blur + dim).
- [ ] Duration within the Shorts limit (≤ 60 s for the classic format; check
      the current platform limit before publishing).
- [ ] Watch the rendered file end-to-end once before uploading.

## 6. Thumbnail (`thumbnail.svg` / `thumbnail.png`)

- [ ] Headline ≤ 2 lines, readable at tiny size (≤ 10 Korean characters per line).
- [ ] Accent colour is your channel's colour; badge is short (2–5 characters).
- [ ] Thumbnail matches the video's actual content (no clickbait mismatch).

## 7. After upload

- [ ] Title: main keyword at the front; description first line repeats keyword
      + value.
- [ ] Pinned comment (if used) repeats the key benefit + link in the first
      1–2 lines.
- [ ] AI-content disclosure flag set where the platform requires it.
- [ ] Check the first 24 hours: views, average view percentage, and which cue
      or hook lost viewers; write one improvement into the next script.
