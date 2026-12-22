#!/usr/bin/env python3
"""Automated privacy, secret, and repository-hygiene scanner.

Checks repository files for accidental personal filesystem paths, email addresses,
phone numbers, API keys, forbidden vendor files/trailers, and bare standard-MIT
package manifest fields. Supports optional --extra-patterns-file for private local
blocklists (keep any private blocklist outside the repository).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
}
FORBIDDEN_PATH_NAMES = {"claude.md", ".claude"}

# Generic structural privacy & hygiene checks (safe to commit publicly)
STRUCTURAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "windows_user_path",
        re.compile(
            r"(?i)[A-Z]:\\Users\\(?!<[^>]+>|your[-_ ]?user|username|alice|bob)[A-Za-z0-9._-]+"
        ),
    ),
    (
        "unix_home_path",
        re.compile(
            r"/(?:Users|home)/(?!<[^>]+>|your[-_ ]?user|username|alice|bob)[A-Za-z0-9._-]+"
        ),
    ),
    (
        "email_address",
        re.compile(
            r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|invalid)|users\.noreply\.github\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
    ),
    (
        "cn_mobile_like",
        re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    ),
    (
        "secret_token",
        re.compile(
            r"(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"AIza[0-9A-Za-z\-_]{25,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
        ),
    ),
    (
        "forbidden_trailer",
        re.compile(r"(?i)co-authored-by\s*:\s*claude\b"),
    ),
    (
        "forbidden_claude_cli",
        re.compile(r"(?i)\bclaude\s+mcp\s+add\b"),
    ),
]

MANIFEST_BARE_MIT_PATTERNS: dict[str, re.Pattern[str]] = {
    "Cargo.toml": re.compile(r'(?m)^\s*license\s*=\s*"MIT"\s*$'),
    "package.json": re.compile(r'"license"\s*:\s*"MIT"'),
    "pyproject.toml": re.compile(r'(?m)^\s*license\s*=\s*"MIT"\s*$'),
}


@dataclass
class Finding:
    path: str
    line: int
    rule: str
    snippet: str


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _load_extra_patterns(extra_file: Path | None) -> list[tuple[str, re.Pattern[str]]]:
    if extra_file is None:
        return []
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for idx, raw_line in enumerate(
        extra_file.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append((f"extra_pattern_{idx}", re.compile(line, re.IGNORECASE)))
    return patterns


def scan_repository(
    root: Path,
    extra_patterns_file: Path | None = None,
) -> list[Finding]:
    """Scan all text files under root and return any privacy/hygiene findings."""
    findings: list[Finding] = []
    extra_patterns = _load_extra_patterns(extra_patterns_file)
    all_patterns = [*STRUCTURAL_PATTERNS, *extra_patterns]
    self_path = Path(__file__).resolve()

    for path in sorted(root.rglob("*")):
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue

        rel_str = path.relative_to(root).as_posix()
        if path.name.lower() in FORBIDDEN_PATH_NAMES:
            findings.append(
                Finding(path=rel_str, line=0, rule="forbidden_path", snippet=path.name)
            )

        if not path.is_file():
            continue

        # Skip scanning this scanner's own regex definitions for structural rules
        is_self = path.resolve() == self_path

        try:
            raw_bytes = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw_bytes[:4096]:
            continue  # binary file

        text = raw_bytes.decode("utf-8-sig", errors="replace")

        # Manifest bare MIT check
        bare_mit_rx = MANIFEST_BARE_MIT_PATTERNS.get(path.name)
        if bare_mit_rx is not None:
            for line_no, line in enumerate(text.splitlines(), start=1):
                if bare_mit_rx.search(line):
                    findings.append(
                        Finding(
                            path=rel_str,
                            line=line_no,
                            rule="bare_mit_manifest",
                            snippet=line.strip()[:120],
                        )
                    )

        active_patterns = extra_patterns if is_self else all_patterns
        for line_no, line in enumerate(text.splitlines(), start=1):
            for rule_name, rx in active_patterns:
                if rx.search(line):
                    findings.append(
                        Finding(
                            path=rel_str,
                            line=line_no,
                            rule=rule_name,
                            snippet=line.strip()[:120],
                        )
                    )

    return findings


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        prog="privacy_audit.py",
        description="Scan repository for private paths, emails, secrets, and hygiene violations.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory to scan (default: repo root).",
    )
    parser.add_argument(
        "--extra-patterns-file",
        type=Path,
        default=None,
        help="Optional local file of additional regex patterns (one per line, # comments allowed).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    findings = scan_repository(args.root, extra_patterns_file=args.extra_patterns_file)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": len(findings) == 0,
                    "count": len(findings),
                    "findings": [asdict(f) for f in findings],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    elif findings:
        print(f"PRIVACY AUDIT FAILED: {len(findings)} finding(s)")
        for f in findings:
            print(f"  - {f.path}:{f.line} [{f.rule}] {f.snippet}")
    else:
        print(f"PRIVACY AUDIT PASSED: 0 findings under {args.root}")

    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
