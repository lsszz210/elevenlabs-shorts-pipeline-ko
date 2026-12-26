"""Tests for the repository secret/PII scanner."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_scanner():
    path = ROOT / "scripts" / "scan_secrets.py"
    spec = importlib.util.spec_from_file_location("scan_secrets", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module  # dataclasses needs the module registered
    spec.loader.exec_module(module)
    return module


scanner = load_scanner()


class RepositoryCleanTests(unittest.TestCase):
    def test_repository_has_no_findings(self):
        findings, scanned = scanner.scan_path(ROOT)
        self.assertGreater(scanned, 10)
        messages = [f"{f.path}:{f.line}: [{f.rule}] {f.message}" for f in findings]
        self.assertEqual(findings, [], "\n".join(messages))


class DetectionTests(unittest.TestCase):
    def rules_for(self, text: str) -> set[str]:
        return {finding.rule for finding in scanner.scan_text(text, "sample.txt")}

    def test_openai_style_key_detected(self):
        fake = "sk-" + "abcdefghijklmnopqrstuvwxyz123456"
        self.assertIn("openai-style-key", self.rules_for(fake))

    def test_long_sk_token_detected(self):
        fake = "sk_" + "a" * 40
        self.assertIn("long-sk-token", self.rules_for(fake))

    def test_github_token_detected(self):
        fake = "ghp_" + "b" * 30
        self.assertIn("github-token", self.rules_for(fake))

    def test_private_key_detected(self):
        fake = "-----BEGIN " + "RSA PRIVATE KEY-----"
        self.assertIn("private-key", self.rules_for(fake))

    def test_email_detected(self):
        fake = "tester" + "@" + "example.com"
        self.assertIn("email", self.rules_for(f"contact {fake}"))

    def test_korean_phone_detected(self):
        fake = "010" + "-9876" + "-5432"
        self.assertIn("korean-phone", self.rules_for(f"call {fake}"))

    def test_business_number_detected(self):
        fake = "123" + "-45" + "-67890"
        self.assertIn("korean-business-number", self.rules_for(fake))

    def test_resident_number_detected(self):
        fake = "900101" + "-" + "1234567"
        self.assertIn("korean-rrn", self.rules_for(fake))

    def test_clean_placeholder_lines(self):
        self.assertEqual(self.rules_for("ELEVENLABS_API_KEY=\n# placeholder <your-key>"), set())

    def test_env_file_flagged_and_example_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env.example").write_text("ELEVENLABS_API_KEY=\n", encoding="utf-8")
            findings, _ = scanner.scan_path(root)
            self.assertEqual(findings, [])
            (root / ".env").write_text("ELEVENLABS_API_KEY=\n", encoding="utf-8")
            findings, _ = scanner.scan_path(root)
            self.assertEqual([f.rule for f in findings], ["env-file"])

    def test_scan_path_skips_binary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake = "sk-" + "abcdefghijklmnopqrstuvwxyz123456"
            (root / "image.png").write_bytes(fake.encode())
            findings, scanned = scanner.scan_path(root)
            self.assertEqual(findings, [])
            self.assertEqual(scanned, 0)


if __name__ == "__main__":
    unittest.main()
