"""Tests for API-key redaction."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _helpers  # noqa: E402, F401

from shorts_pipeline.redact import REDACTED, redact  # noqa: E402


class RedactTests(unittest.TestCase):
    def test_explicit_secret_masked(self):
        secret = "xi-plain-secret-123"
        out = redact(f"failed with {secret}", [secret])
        self.assertNotIn(secret, out)
        self.assertIn(REDACTED, out)

    def test_header_and_token_forms(self):
        out = redact("xi-api-key: abcdef12345 and sk_" + "a" * 30)
        self.assertNotIn("abcdef12345", out)
        self.assertNotIn("a" * 30, out)

    def test_bearer_and_query(self):
        out = redact("Bearer abcdef12345 https://x/y?api_key=xyz123")
        self.assertNotIn("abcdef12345", out)
        self.assertNotIn("xyz123", out)

    def test_plain_text_untouched(self):
        self.assertEqual(redact("ElevenLabs API error (HTTP 429): quota"), "ElevenLabs API error (HTTP 429): quota")


if __name__ == "__main__":
    unittest.main()
