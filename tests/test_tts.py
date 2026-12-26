"""Tests for TTS backends (ElevenLabs client against a local stub + MockTts)."""

from __future__ import annotations

import base64
import io
import json
import sys
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.config import PipelineConfig  # noqa: E402
from shorts_pipeline.models import VoiceSettings  # noqa: E402
from shorts_pipeline.tts import (  # noqa: E402
    ElevenLabsClient,
    MockTts,
    TtsError,
    build_tts_payload,
    build_tts_url,
    extension_for_output_format,
    parse_tts_response,
)
from shorts_pipeline.wavutil import wav_duration_seconds  # noqa: E402

FAKE_KEY = "sk_" + "testkey" + "0" * 24


class TtsResponseTests(unittest.TestCase):
    def test_url(self):
        url = build_tts_url("https://api.elevenlabs.io/", "voice id/1", "mp3_44100_128")
        self.assertEqual(
            url,
            "https://api.elevenlabs.io/v1/text-to-speech/voice%20id%2F1/with-timestamps?output_format=mp3_44100_128",
        )
        with self.assertRaises(TtsError):
            build_tts_url("https://api.elevenlabs.io", " ", "mp3_44100_128")

    def test_payload(self):
        voice = VoiceSettings(voice_id="v", model_id="eleven_multilingual_v2", speed=1.0, atempo=1.08)
        payload = build_tts_payload("안녕하세요", voice, "ko")
        self.assertEqual(payload["text"], "안녕하세요")
        self.assertEqual(payload["model_id"], "eleven_multilingual_v2")
        self.assertEqual(payload["language_code"], "ko")
        self.assertEqual(
            payload["voice_settings"],
            {"stability": 0.4, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": True, "speed": 1.0},
        )
        self.assertNotIn("atempo", json.dumps(payload))
        with self.assertRaises(ValueError):
            build_tts_payload("  ", voice, "ko")

    def test_extension_mapping(self):
        self.assertEqual(extension_for_output_format("mp3_44100_128"), "mp3")
        self.assertEqual(extension_for_output_format("wav_44100"), "wav")
        self.assertEqual(extension_for_output_format("pcm_24000"), "pcm")
        self.assertEqual(extension_for_output_format("opus_48000_128"), "ogg")
        self.assertEqual(extension_for_output_format("weird"), "bin")

    def test_parse_tts_response(self):
        audio = b"mp3-bytes"
        raw = {
            "audio_base64": base64.b64encode(audio).decode(),
            "alignment": {
                "characters": ["안", "녕"],
                "character_start_times_seconds": [0.0, 0.1],
                "character_end_times_seconds": [0.1, 0.25],
            },
        }
        result = parse_tts_response(raw, output_format="mp3_44100_128")
        self.assertEqual(result.audio_bytes, audio)
        self.assertEqual(result.audio_ext, "mp3")
        self.assertIsNotNone(result.alignment)
        self.assertFalse(result.simulated)
        self.assertEqual(result.duration_seconds, None)

    def test_parse_falls_back_to_normalized_alignment(self):
        raw = {
            "audio_base64": base64.b64encode(b"x").decode(),
            "alignment": None,
            "normalized_alignment": {
                "characters": ["a"],
                "character_start_times_seconds": [0.0],
                "character_end_times_seconds": [0.1],
            },
        }
        result = parse_tts_response(raw, output_format="wav_44100")
        self.assertIsNotNone(result.alignment)
        self.assertEqual(result.audio_ext, "wav")

    def test_parse_errors(self):
        with self.assertRaises(TtsError):
            parse_tts_response("nope", output_format="mp3_44100_128")
        with self.assertRaises(TtsError):
            parse_tts_response({}, output_format="mp3_44100_128")
        with self.assertRaises(TtsError):
            parse_tts_response({"audio_base64": "!!!notbase64!!!"}, output_format="mp3_44100_128")
        with self.assertRaises(TtsError):
            parse_tts_response(
                {
                    "audio_base64": base64.b64encode(b"x").decode(),
                    "alignment": {"characters": ["a"], "character_start_times_seconds": [0.0]},
                },
                output_format="mp3_44100_128",
            )


class StubState:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.mode = "ok"
        self.audio = b"audio-bytes"


class StubHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        state: StubState = self.server.state  # type: ignore[attr-defined]
        state.requests.append(
            {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
        )
        if state.mode == "http-error":
            payload = json.dumps({"detail": {"message": f"invalid api key {FAKE_KEY}"}}).encode()
            self.send_response(401)
        elif state.mode == "bad-json":
            payload = b"not json"
            self.send_response(200)
        else:
            payload = json.dumps(
                {
                    "audio_base64": base64.b64encode(state.audio).decode(),
                    "alignment": {
                        "characters": ["안", "녕"],
                        "character_start_times_seconds": [0.0, 0.1],
                        "character_end_times_seconds": [0.1, 0.2],
                    },
                }
            ).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ElevenLabsClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = StubState()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.server.state = cls.state  # type: ignore[attr-defined]
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.state.requests.clear()
        self.state.mode = "ok"

    def client(self, key: str = FAKE_KEY) -> ElevenLabsClient:
        config = PipelineConfig(elevenlabs_api_base=f"http://127.0.0.1:{self.port}", tts_timeout_seconds=5.0)
        return ElevenLabsClient(config, key)

    def test_requires_api_key(self):
        with self.assertRaises(TtsError):
            ElevenLabsClient(PipelineConfig(), "")

    def test_successful_request(self):
        voice = VoiceSettings(voice_id="voice-1", output_format="mp3_44100_128")
        result = self.client().synthesize("안녕하세요", language="ko", voice=voice, seed="s1")
        self.assertEqual(result.audio_bytes, b"audio-bytes")
        self.assertEqual(result.audio_ext, "mp3")
        self.assertIsNotNone(result.alignment)
        request = self.state.requests[0]
        self.assertEqual(
            request["path"], "/v1/text-to-speech/voice-1/with-timestamps?output_format=mp3_44100_128"
        )
        self.assertEqual(request["headers"].get("xi-api-key"), FAKE_KEY)
        body = json.loads(request["body"].decode("utf-8"))
        self.assertEqual(body["text"], "안녕하세요")
        self.assertEqual(body["language_code"], "ko")

    def test_http_error_is_redacted(self):
        self.state.mode = "http-error"
        voice = VoiceSettings(voice_id="voice-1")
        with self.assertRaises(TtsError) as ctx:
            self.client().synthesize("안녕하세요", language="ko", voice=voice)
        message = str(ctx.exception)
        self.assertIn("HTTP 401", message)
        self.assertNotIn(FAKE_KEY, message)
        self.assertIn("[REDACTED]", message)

    def test_bad_json_response(self):
        self.state.mode = "bad-json"
        with self.assertRaises(TtsError):
            self.client().synthesize("안녕하세요", language="ko", voice=VoiceSettings(voice_id="voice-1"))

    def test_connection_error(self):
        client = ElevenLabsClient(PipelineConfig(elevenlabs_api_base="http://127.0.0.1:1", tts_timeout_seconds=1.0), FAKE_KEY)
        with self.assertRaises(TtsError) as ctx:
            client.synthesize("안녕하세요", language="ko", voice=VoiceSettings(voice_id="v"))
        self.assertNotIn(FAKE_KEY, str(ctx.exception))


class MockTtsTests(unittest.TestCase):
    def test_produces_valid_wav_and_alignment(self):
        tts = MockTts(sample_rate=16000)
        text = "첫 번째 문장입니다."
        result = tts.synthesize(text, seed="s1")
        self.assertTrue(result.simulated)
        self.assertEqual(result.audio_ext, "wav")
        self.assertEqual(result.audio_bytes[:4], b"RIFF")
        duration = wav_duration_seconds(result.audio_bytes)
        self.assertAlmostEqual(duration, result.duration_seconds, places=2)
        self.assertEqual(len(result.alignment), len(text))
        self.assertEqual("".join(result.alignment.characters), text)

    def test_deterministic_and_seed_sensitive(self):
        tts = MockTts(sample_rate=8000)
        a = tts.synthesize("같은 문장", seed="s1")
        b = tts.synthesize("같은 문장", seed="s1")
        c = tts.synthesize("같은 문장", seed="s2")
        self.assertEqual(a.audio_bytes, b.audio_bytes)
        self.assertEqual(a.alignment, b.alignment)
        self.assertNotEqual(a.audio_bytes, c.audio_bytes)

    def test_validates_input(self):
        with self.assertRaises(ValueError):
            MockTts(sample_rate=0)
        with self.assertRaises(ValueError):
            MockTts().synthesize("  ")

    def test_wav_is_parseable(self):
        result = MockTts(sample_rate=8000).synthesize("테스트", seed="t")
        with wave.open(io.BytesIO(result.audio_bytes), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getframerate(), 8000)


if __name__ == "__main__":
    unittest.main()
