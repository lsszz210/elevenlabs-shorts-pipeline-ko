# elevenlabs-shorts-pipeline-ko

한국어 **유튜브 쇼츠 제작 파이프라인**입니다. 대본 JSON 하나를 넣으면 세로형 MP4 하나가 나옵니다.

```text
대본 JSON → ElevenLabs TTS(문자별 타임스탬프) → SRT/ASS 자막
          → BGM 마지막 2~3초 페이드아웃 → ffmpeg 1080×1920 합성 → 썸네일 템플릿
```

> **비공식 커뮤니티 프로젝트입니다.** ElevenLabs와 제휴·보증 관계가 없습니다.
> "ElevenLabs"는 ElevenLabs, Inc.의 상표입니다. 보이스·이미지·음악·폰트의 사용 권리는
> 사용자에게 있습니다.

[English README](README.md)

## 핵심 특징

- **추측이 아닌 실제 타임스탬프** — ElevenLabs `/v1/text-to-speech/{voice_id}/with-timestamps`를
  사용해 한국어 자막이 실제 발음 위치에 맞춰집니다. 정렬 정보가 없을 때만 비례 추정으로
  대체하고 매니페스트에 경고를 남깁니다.
- **쇼츠를 "완성돼 보이게" 하는 디테일** — `speed=1.0` 합성 후 피치 유지 `atempo`,
  BGM 마지막 **2~3초 `afade=t=out`**(페이드 곡선 선택, 내레이션 아래 사이드체인 더킹 선택 가능),
  EBU R128 라우드니스 정규화, 내레이션은 끝까지, 장면별 배경 전환, 가독성 있는
  ASS 자막(외곽선·여백), 1080×1920 H.264/AAC `+faststart`.
- **한국어·영문 자막 모두 지원** — `wrap_mode`=`auto`(한글은 글자 단위, 영문은 단어 단위),
  `char`, `word`. 단어 단위는 영단어를 중간에서 자르지 않으며, `3.5`·`v1.1` 같은
  소수·버전은 문장 경계로 취급하지 않습니다.
- **모의 모드(API 키 불필요)** — 결정적인 합성 톤과 추정 정렬로 CI·단위 테스트에서
  파이프라인 전체를 검증합니다. 모의 실행은 `simulated: true`와 `MOCK RUN` 고지로
  실제 음성과 구분됩니다.
- **드라이런 계획 모드** — `--dry-run`은 TTS 호출·렌더 없이 스크립트 검증, 자막/SVG,
  실행될 ffmpeg 명령까지 기록합니다.
- **파이썬 의존성 0** (표준 라이브러리 + `ffmpeg`), MIT 라이선스, CI 비밀값·개인정보 스캔
  (`permissions: contents: read`, 아티팩트 업로드 없음).
- **저장소에 개인 정보 없음** — 채널명, 제휴 링크, API 키, 실제 연락처 없이 일반적인
  샘플 대본만 포함합니다.

## 요구 사항

- Python **3.11+**
- `ffmpeg` (`libx264`, `aac`, `libass` 자막 필터 — `drawtext`는 PNG 썸네일용, `gradients`는
  기본 배경용으로 선택 사항)
- 상업용으로 쓸 수 있는 한국어 폰트(예: Noto Sans KR / Noto Sans CJK KR)

## 빠른 시작 (API 키 없이)

```bash
git clone https://github.com/lsszz210/elevenlabs-shorts-pipeline-ko.git
cd elevenlabs-shorts-pipeline-ko
export PYTHONPATH=src          # 또는 pip install -e .

# 1) 샘플 대본 검증
python3 -m shorts_pipeline validate --script examples/script.sample.json

# 2) 계획만 확인 — TTS 호출·ffmpeg 렌더 없음
python3 -m shorts_pipeline run --script examples/script.sample.json \
  --config examples/pipeline.sample.toml --out out/dryrun --mode mock --dry-run

# 3) 모의 모드 전체 렌더 (합성 톤 음성 + 실제 ffmpeg)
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

### 영문 샘플 (단어 단위 줄바꿈 + BGM 더킹 + 라우드니스 정규화)

`examples/script.en.sample.json`은 v1.1.0 옵션을 적용한 영문 대본입니다:
`wrap_mode: "word"`, `fade_curve: "qsin"`, `duck: true`(`bgm.file`을 채우면 즉시 동작),
`loudnorm` 활성화.

```bash
python3 -m shorts_pipeline validate --script examples/script.en.sample.json \
  --config examples/pipeline.sample.toml
python3 -m shorts_pipeline run --script examples/script.en.sample.json \
  --config examples/pipeline.sample.toml --out out/demo-en --mode mock
```

### BGM·장면별 배경·썸네일까지 포함한 전체 샘플

`examples/script.full.sample.json`은 생성된 BGM과 배경 3장을 씁니다. 바이너리 파일은
저장소에 넣지 않았으므로 ffmpeg로 직접 만듭니다.

```bash
python3 scripts/make_demo_assets.py     # examples/assets/demo_bgm.wav + bg_*.png 생성
python3 -m shorts_pipeline run --script examples/script.full.sample.json \
  --config examples/pipeline.sample.toml --out out/demo-full --mode mock
```

## 실제 모드 (ElevenLabs)

```bash
export ELEVENLABS_API_KEY=...
# 대본의 "voice" 항목에 "voice_id"를 채워 넣습니다 (docs/elevenlabs-setup.md 참고)

python3 -m shorts_pipeline run --script my_episode.json --out out/ep01 --mode live
```

`voice.speed`는 `1.0`으로 두고 빠른 템포는 `voice.atempo`(예: `1.08`)로 처리하세요.
자막·장면 타임라인이 자동으로 `1/atempo` 배율로 보정됩니다. 모델 선택,
`output_format`, 문제 해결은 [docs/elevenlabs-setup.md](docs/elevenlabs-setup.md).

## CLI

| 명령 | 설명 |
| --- | --- |
| `shorts-pipeline validate --script S [--config C]` | 대본·설정 검증, 예상 길이 출력 |
| `shorts-pipeline run --script S [--config C] --out DIR [--mode mock\|live] [--dry-run] [--quiet]` | 파이프라인 실행 |
| `python3 -m shorts_pipeline ...` | 설치 없이 실행 (`PYTHONPATH=src`) |

`--api-key-env NAME`으로 다른 환경 변수에서 키를 읽을 수 있습니다(기본 `ELEVENLABS_API_KEY`).

## 대본 JSON (v1)

```jsonc
{
  "version": 1,
  "title": "텀블러 냄새 없애는 3단계",
  "slug": "tumbler-clean-3steps",          // ^[a-z0-9][a-z0-9_-]{1,60}$
  "language": "ko",
  "voice": {
    "voice_id": "",                         // live 모드에서 필수
    "model_id": "eleven_multilingual_v2",
    "stability": 0.4, "similarity_boost": 0.8, "style": 0.0,
    "use_speaker_boost": true,
    "speed": 1.0,                           // ElevenLabs speed (0.7–1.2)
    "atempo": 1.08,                         // ffmpeg 후처리 (0.5–2.0)
    "output_format": "mp3_44100_128"
  },
  "narration_gap_seconds": 0.2,
  "scenes": [
    { "id": "hook", "on_screen": "텀블러 냄새, 3단계면 끝", "background": "", "text": "..." }
    // 장면 1~12개, id 중복 금지, text 700자 이하, background 선택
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

잘못된 필드는 `scenes[2].text: must not be empty`처럼 필드 경로와 함께 거부됩니다.
`background`, `bgm.file`, `thumbnail.background`, `thumbnail.font_file`의 상대 경로는
대본 파일이 있는 폴더를 기준으로 해석합니다. 위의 v1.1.0 필드는 모두 선택 사항이라
v0.1.0 대본도 그대로 동작합니다.

### 자막 줄바꿈 모드 (`subtitles.wrap_mode`)

| 값 | 동작 |
| --- | --- |
| `auto` (기본) | 장면 텍스트에 한글이 있으면 `char`, 없으면 `word` |
| `char` | `max_chars`에서 글자 단위로 자름 (기존 동작 — 한국어에 적합) |
| `word` | 공백에서만 줄바꿈. 영단어는 절대 중간에서 자르지 않음 (`max_chars`보다 긴 URL 같은 토큰만 최후 수단으로 분할) |

### 오디오 프로파일 (`bgm.*`, `output.loudnorm`)

| 필드 | 기본값 | 의미 |
| --- | --- | --- |
| `bgm.fade_curve` | `tri` | 페이드 인/아웃 `afade` 곡선: `tri`, `qsin`, `hsin`, `esin`, `log`, `par`, `exp`, `qua`, `cub`, `squ`, `cbr` |
| `bgm.duck` | `false` | 내레이션을 키 신호로 BGM을 사이드체인 압축(더킹) |
| `bgm.duck_ratio` / `duck_threshold_db` | `8.0` / `-26.0` | 더킹 강도(1~20)와 동작 임계값(−60~0 dB) |
| `bgm.duck_attack_ms` / `duck_release_ms` | `5.0` / `300.0` | 더킹 엔벨로프(밀리초) |
| `output.loudnorm.enabled` | `false` | 최종 믹스에 EBU R128 라우드니스 정규화 적용 |
| `output.loudnorm.target_lufs` / `true_peak_db` / `lra` | `-14.0` / `-1.5` / `11.0` | 목표 라우드니스(−30~−8 LUFS), 트루피크 상한(−9~0 dB), 라우드니스 레인지(1~50) |

## 출력 폴더

```text
out/demo/
├── audio/scene_01.mp3 …  scene_01.wav …  narration_raw.wav  bgm.mp3
├── backgrounds/bg_01.png …  concat.txt
├── subtitles.srt  subtitles.ass
├── thumbnail.svg  thumbnail.png
├── description.txt   (후킹 문장 + AI 합성 고지 + 해시태그 + CTA)
├── manifest.json     (타임라인, 자막 수, 파일 목록, 명령, 경고)
└── video.mp4         (1080×1920, 30fps, H.264 + AAC, +faststart)
```

`manifest.json`에는 `mode`, `simulated`, `dry_run`, `alignment`(`elevenlabs` | `estimated`),
장면 타임라인, 자막 수, 생성 파일, ffmpeg 명령 목록(비밀값 없음), 경고(폰트 대체 등)가
기록됩니다.

## 동작 방식

파이프라인 도식·모듈 설명·타임라인 모델은 [docs/architecture.md](docs/architecture.md)에 있습니다.

1. 장면별로 TTS 합성(ElevenLabs 타임스탬프 또는 모의).
2. 장면 오디오와 간격을 이어 `narration_raw.wav` 생성.
3. 문자 정렬로 자막 큐 생성 → `1/atempo` 배율 보정.
4. 배경 복사·생성 후 장면 길이와 함께 ffconcat 목록 작성.
5. ffmpeg 명령 하나로 영상 + ASS 자막 굽기 + 내레이션 `atempo` + BGM `afade` 믹스(선택: 더킹, `loudnorm`) → `video.mp4`.
6. 썸네일 SVG(+ `drawtext` PNG), 설명문, 매니페스트 작성.

## 게시 전 체크리스트 (요약)

전체 항목은 [docs/checklist.md](docs/checklist.md), 팁은
[docs/optimization-tips.md](docs/optimization-tips.md)에 있습니다.

- 첫 2~3초 안에 후킹, 장면당 아이디어 하나, 마지막 장면에 CTA.
- 자막 `max_chars` 14~16, 2줄, `margin_v` 240~300 (쇼츠 UI에 가리지 않게).
- BGM은 가사 없는 음악, `volume_db` 약 −18, **마지막 2~3초 페이드아웃**, 내레이션은 끝까지.
- `description.txt`의 AI 합성 고지 유지, 이미지·음악·폰트의 사용 권리 확인.
- 업로드 전에 렌더된 파일을 처음부터 끝까지 한 번 재생.

## 보안·개인정보

- API 키는 `ELEVENLABS_API_KEY` 환경 변수에서만 읽고 매니페스트·로그·자막·설명문·ffmpeg
  명령에 남기지 않으며, 오류 메시지는 `shorts_pipeline.redact`로 마스킹합니다.
- ffmpeg는 셸 없이 인자 배열로 실행합니다.
- ASS 제어 문자(`{}`)는 무력화하고, drawtext 문구는 UTF-8 `textfile=`로 전달합니다.
- `scripts/scan_secrets.py`가 API 키 형태, 개인키, 이메일, 한국 전화·사업자·주민등록번호를
  푸시할 때마다 CI에서 검사합니다.
- CI는 `permissions: contents: read`만 사용하고 아티팩트를 업로드하지 않습니다.

## 설계 참고

공개된 관련 오픈소스를 구조·범위 참고용으로만 살펴봤습니다(코드 복사 없음).

- [`rushindrasinha/youtube-shorts-pipeline`](https://github.com/rushindrasinha/youtube-shorts-pipeline) — 쇼츠 자동화 파이프라인
- [`hassancs91/claude-faceless-shorts-creator`](https://github.com/hassancs91/claude-faceless-shorts-creator) — ElevenLabs 단어 단위 자막
- [`feyzilim/clipfactory`](https://github.com/feyzilim/clipfactory) — 주제+템플릿 → ffmpeg 세로 영상
- [`sasharun/awesome-faceless`](https://github.com/sasharun/awesome-faceless) — 페이슬리스 쇼츠 도구 정리
- [ElevenLabs API 문서](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps) — `with-timestamps` 엔드포인트와 정렬 형식

이 저장소가 더한 점: 한국어 우선·한국어 자막을 고려한 문자 단위 타이밍, BGM 2~3초
페이드아웃, API 키 없는 모의/드라이런 CI, 파이썬 서드파티 의존성 0.

## 개발

```bash
python3 scripts/scan_secrets.py .
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m shorts_pipeline run --script examples/script.sample.json \
  --config examples/pipeline.sample.toml --out /tmp/shorts-smoke --mode mock --dry-run --quiet
```

[CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md)

## 라이선스

MIT © 2026 Sangseon Lee (Human API Lab). [LICENSE](LICENSE)
