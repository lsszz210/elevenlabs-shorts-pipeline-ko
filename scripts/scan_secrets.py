#!/usr/bin/env python3
"""Scan repository text files for leaked secrets and Korean PII.

Usage:
    python3 scripts/scan_secrets.py [root] [--quiet]

Exit status is 0 when clean and 1 when any finding exists. Matched values are
never printed in full (at most 2 leading and 2 trailing characters).
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    "reports",
    "out",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
}
BINARY_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".wav",
    ".mp3",
    ".mp4",
    ".mov",
    ".zip",
    ".gz",
    ".pdf",
    ".pyc",
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
}
MAX_FILE_BYTES = 512 * 1024

# Clearly synthetic phone placeholders used in the bundled benchmark sentences.
PLACEHOLDER_PHONE_DIGITS = {"01012345678", "0212345678", "01000000000", "0200000000"}


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern[str]
    description: str


RULES = (
    Rule(
        "cartesia-key",
        re.compile(r"\bsk_car_[A-Za-z0-9_\-]{12,}\b"),
        "Cartesia-style secret API key",
    ),
    Rule(
        "openai-style-key",
        re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
        "sk- style secret API key",
    ),
    Rule(
        "long-sk-token",
        re.compile(r"\bsk_[A-Za-z0-9]{32,}\b"),
        "long sk_ token",
    ),
    Rule(
        "aws-access-key",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "AWS access key id",
    ),
    Rule(
        "github-token",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
        "GitHub token",
    ),
    Rule(
        "private-key",
        re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"),
        "private key block",
    ),
    Rule(
        "korean-phone",
        re.compile(r"(?<![0-9-])(?:\+?82[- ]?)?0(?:1[016789]|2|[3-6][1-5]|70)[-. ]?\d{3,4}[-. ]?\d{4}(?![0-9-])"),
        "Korean phone number",
    ),
    Rule(
        "korean-business-number",
        re.compile(r"(?<![0-9-])\d{3}-\d{2}-\d{5}(?![0-9-])"),
        "Korean business registration number",
    ),
    Rule(
        "korean-rrn",
        re.compile(r"(?<![0-9])\d{6}-[1-4]\d{6}(?![0-9])"),
        "Korean resident registration number",
    ),
    Rule(
        "email",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "email address",
    ),
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str


def _mask(value: str) -> str:
    if len(value) <= 4:
        return "****"
    return f"{value[:2]}***{value[-2:]}"


def _is_placeholder_number(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    if digits in PLACEHOLDER_PHONE_DIGITS:
        return True
    if len(set(digits)) <= 1:
        return True
    return digits in {"12345678", "00000000", "1234567", "0000000"}


def scan_text(text: str, display_path: str) -> list[Finding]:
    """Return findings for one text blob."""
    findings: list[Finding] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for rule in RULES:
            for match in rule.pattern.finditer(line):
                value = match.group(0)
                if rule.name in ("korean-phone", "korean-business-number") and _is_placeholder_number(value):
                    continue
                findings.append(
                    Finding(
                        path=display_path,
                        line=line_no,
                        rule=rule.name,
                        message=f"{rule.description} ({_mask(value)})",
                    )
                )
    return findings


def scan_path(root: str | Path) -> tuple[list[Finding], int]:
    """Scan ``root`` recursively; return ``(findings, files_scanned)``."""
    base = Path(root).resolve()
    findings: list[Finding] = []
    scanned = 0
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(base)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        name = path.name
        if name == ".env" or (name.endswith(".env") and name != ".env.example"):
            findings.append(
                Finding(
                    path=str(relative),
                    line=0,
                    rule="env-file",
                    message=".env file must not be committed (use .env.example with empty values)",
                )
            )
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        findings.extend(scan_text(text, str(relative)))
    return findings, scanned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan files for leaked secrets and Korean PII.")
    parser.add_argument("root", nargs="?", default=".", help="Directory to scan (default: current directory)")
    parser.add_argument("--quiet", action="store_true", help="Suppress the clean summary line")
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.exists():
        print(f"error: path does not exist: {root}", file=sys.stderr)
        return 2
    findings, scanned = scan_path(root)
    if findings:
        for finding in findings:
            print(f"{finding.path}:{finding.line}: [{finding.rule}] {finding.message}")
        print(f"FAILED: {len(findings)} finding(s) in {scanned} file(s)", file=sys.stderr)
        return 1
    if not args.quiet:
        print(f"clean: {scanned} file(s) scanned, 0 secrets or PII patterns found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
