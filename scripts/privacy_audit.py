#!/usr/bin/env python3
"""Automated privacy, secret, and repository-hygiene scanner.

Checks repository files for accidental personal filesystem paths, email addresses,
phone numbers, API keys, Bearer tokens, forbidden vendor files/trailers, and bare
standard-MIT package manifest fields.

Output hygiene (safe for public CI / logs by default):
- Never echoes matched secret values, tokens, emails, or line snippets in any mode.
- Default text/JSON/error outputs omit relative file paths, scan root paths, and
  extra-pattern contents/paths, emitting opaque file IDs (file:<12-hex>), line
  numbers, rule names, and match counts only.
- Pass --show-paths locally to display relative file paths during private triage
  (matched values remain redacted).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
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

# Segment-bounded placeholder exclusion: only exact placeholder segments (e.g.
# "alice", "bob", "username", "your-user", or "<...>") are skipped; real usernames
# starting with those prefixes (e.g. "alice_chen", "bob123") are still caught.
_PLACEHOLDER_USER_GUARD = (
    r"""(?!(?:<[^>]+>|(?:your[-_ ]?user|username|alice|bob)"""
    r"""(?=$|[/\\\s"'`)\]},;:]|%5[cC]|%2[fF])))"""
)
_USER_SEGMENT = r"""[^\s/\\"'`<>|*?()\[\]{},;:]+"""

# Generic structural privacy & hygiene checks (safe to commit publicly)
STRUCTURAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "windows_user_path",
        re.compile(
            rf"(?i)(?<![A-Za-z0-9_])[A-Z]:(?:\\{{1,2}}|/|%5[cC]|%2[fF])Users"
            rf"(?:\\{{1,2}}|/|%5[cC]|%2[fF]){_PLACEHOLDER_USER_GUARD}{_USER_SEGMENT}"
        ),
    ),
    (
        "unix_home_path",
        re.compile(
            rf"(?i)(?:file:///|(?<![A-Za-z0-9_.:/-])/)(?:Users|home)/{_PLACEHOLDER_USER_GUARD}{_USER_SEGMENT}"
        ),
    ),
    (
        "email_address",
        re.compile(
            r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|invalid)|users\.noreply\.github\.com)"
            r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
    ),
    (
        "cn_mobile_like",
        re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    ),
    (
        "secret_token",
        re.compile(
            r"(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"AIza[0-9A-Za-z\-_]{25,}|(?:AKIA|ASIA)[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
        ),
    ),
    (
        "bearer_token",
        re.compile(
            r"(?i)\bBearer[ \t]*:?[ \t]+(?!(?:<[^>]+>|"
            r"(?:(?:your|example|dummy|sample|test)[-_]?(?:api[-_]?)?(?:token|key|secret)"
            r"(?:[-_]?(?:here|placeholder|value|\d{1,6})){0,2}|"
            r"(?:placeholder|redacted)(?:[-_][A-Za-z0-9]{1,16})?)"
            r"(?=$|[\s\"'`,;)\]}])))[A-Za-z0-9._~+/=-]{16,}"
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
    "Cargo.toml": re.compile(r"""(?m)^\s*license\s*=\s*(?:["']MIT["'])\s*(?:#.*)?$"""),
    "package.json": re.compile(r'"license"\s*:\s*"MIT"'),
    "pyproject.toml": re.compile(
        r"""(?m)^\s*license\s*=\s*(?:["']MIT["']|\{\s*text\s*=\s*["']MIT["']\s*\})\s*(?:#.*)?$"""
    ),
}


class PrivacyAuditConfigError(Exception):
    """Sanitized configuration error safe for public log output."""


@dataclass(frozen=True)
class Finding:
    file_id: str
    path: str
    line: int
    rule: str
    match_count: int = 1

    def to_public_dict(self, include_path: bool = False) -> dict[str, object]:
        payload: dict[str, object] = {
            "file_id": self.file_id,
            "line": self.line,
            "rule": self.rule,
            "match_count": self.match_count,
        }
        if include_path:
            payload["path"] = self.path
        return payload


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _opaque_file_id(rel_posix: str) -> str:
    digest = hashlib.sha256(rel_posix.encode("utf-8")).hexdigest()[:12]
    return f"file:{digest}"


def _load_extra_patterns(extra_file: Path | None) -> list[tuple[str, re.Pattern[str]]]:
    if extra_file is None:
        return []
    try:
        is_file = extra_file.is_file()
    except (OSError, ValueError) as exc:
        raise PrivacyAuditConfigError(
            "--extra-patterns-file does not exist or is not a readable file."
        ) from exc
    if not is_file:
        raise PrivacyAuditConfigError(
            "--extra-patterns-file does not exist or is not a readable file."
        )
    try:
        raw_text = extra_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise PrivacyAuditConfigError(
            "--extra-patterns-file could not be read as UTF-8 text."
        ) from exc

    patterns: list[tuple[str, re.Pattern[str]]] = []
    for idx, raw_line in enumerate(raw_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            compiled = re.compile(line, re.IGNORECASE)
        except re.error as exc:
            # Never echo the pattern string or file path in error output
            raise PrivacyAuditConfigError(
                f"Invalid regex in --extra-patterns-file at line {idx}."
            ) from exc
        patterns.append((f"extra_pattern_{idx}", compiled))
    return patterns


def _scan_symlink_target(
    path: Path,
    file_id: str,
    rel_str: str,
    patterns: list[tuple[str, re.Pattern[str]]],
    findings: list[Finding],
) -> None:
    """Inspect a symlink target string without dereferencing outside the scanned root."""
    try:
        target_str = os.readlink(path)
    except OSError:
        findings.append(
            Finding(
                file_id=file_id,
                path=rel_str,
                line=0,
                rule="unreadable_file",
                match_count=1,
            )
        )
        return
    for rule_name, rx in patterns:
        hits = sum(1 for _ in rx.finditer(target_str))
        if hits:
            findings.append(
                Finding(
                    file_id=file_id,
                    path=rel_str,
                    line=0,
                    rule=rule_name,
                    match_count=hits,
                )
            )


def scan_repository(
    root: Path,
    extra_patterns_file: Path | None = None,
) -> list[Finding]:
    """Scan all text files under root and return any privacy/hygiene findings."""
    try:
        root_ok = root.exists() and root.is_dir()
    except (OSError, ValueError) as exc:
        raise PrivacyAuditConfigError(
            "--root does not exist or is not a directory."
        ) from exc
    if not root_ok:
        raise PrivacyAuditConfigError("--root does not exist or is not a directory.")

    findings: list[Finding] = []
    extra_patterns = _load_extra_patterns(extra_patterns_file)
    all_patterns = [*STRUCTURAL_PATTERNS, *extra_patterns]
    self_path = Path(__file__).resolve()
    root_resolved = root.resolve()
    walk_root_failed = False

    def _on_walk_error(exc: OSError) -> None:
        nonlocal walk_root_failed
        err_name = exc.filename
        if err_name is not None:
            try:
                err_resolved = Path(err_name).resolve()
                if err_resolved == root_resolved:
                    walk_root_failed = True
                    return
                rel_str = err_resolved.relative_to(root_resolved).as_posix()
            except (OSError, ValueError):
                try:
                    rel_str = Path(err_name).relative_to(root).as_posix()
                except ValueError:
                    walk_root_failed = True
                    return
        else:
            walk_root_failed = True
            return
        findings.append(
            Finding(
                file_id=_opaque_file_id(rel_str),
                path=rel_str,
                line=0,
                rule="unreadable_directory",
                match_count=1,
            )
        )

    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, onerror=_on_walk_error, followlinks=False
    ):
        dir_path = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            if dname in SKIP_DIRS:
                continue
            sub_path = dir_path / dname
            rel_str = sub_path.relative_to(root).as_posix()
            file_id = _opaque_file_id(rel_str)
            if dname.lower() in FORBIDDEN_PATH_NAMES:
                findings.append(
                    Finding(
                        file_id=file_id,
                        path=rel_str,
                        line=0,
                        rule="forbidden_path",
                        match_count=1,
                    )
                )
            if sub_path.is_symlink():
                _scan_symlink_target(sub_path, file_id, rel_str, all_patterns, findings)
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            path = dir_path / fname
            rel_str = path.relative_to(root).as_posix()
            file_id = _opaque_file_id(rel_str)

            if fname.lower() in FORBIDDEN_PATH_NAMES:
                findings.append(
                    Finding(
                        file_id=file_id,
                        path=rel_str,
                        line=0,
                        rule="forbidden_path",
                        match_count=1,
                    )
                )

            if path.is_symlink():
                _scan_symlink_target(path, file_id, rel_str, all_patterns, findings)
                continue

            # Skip scanning this scanner's own regex definitions for structural rules
            try:
                is_self = path.resolve() == self_path
            except OSError:
                is_self = False

            try:
                raw_bytes = path.read_bytes()
            except OSError:
                # Fail closed without leaking raw filesystem paths or OS error strings
                findings.append(
                    Finding(
                        file_id=file_id,
                        path=rel_str,
                        line=0,
                        rule="unreadable_file",
                        match_count=1,
                    )
                )
                continue
            if b"\x00" in raw_bytes[:4096]:
                continue  # binary file

            text = raw_bytes.decode("utf-8-sig", errors="replace")

            # Manifest bare MIT check
            bare_mit_rx = MANIFEST_BARE_MIT_PATTERNS.get(fname)
            if bare_mit_rx is not None:
                for line_no, line in enumerate(text.splitlines(), start=1):
                    hits = sum(1 for _ in bare_mit_rx.finditer(line))
                    if hits:
                        findings.append(
                            Finding(
                                file_id=file_id,
                                path=rel_str,
                                line=line_no,
                                rule="bare_mit_manifest",
                                match_count=hits,
                            )
                        )

            active_patterns = extra_patterns if is_self else all_patterns
            for line_no, line in enumerate(text.splitlines(), start=1):
                for rule_name, rx in active_patterns:
                    hits = sum(1 for _ in rx.finditer(line))
                    if hits:
                        findings.append(
                            Finding(
                                file_id=file_id,
                                path=rel_str,
                                line=line_no,
                                rule=rule_name,
                                match_count=hits,
                            )
                        )

    if walk_root_failed:
        raise PrivacyAuditConfigError("--root directory could not be traversed.")

    return findings


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        prog="privacy_audit.py",
        description=(
            "Scan repository for private paths, emails, secrets, Bearer tokens, and "
            "hygiene violations. Public-safe redacted output is enabled by default."
        ),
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
        help=(
            "Optional local file of additional regex patterns (one per line, # comments "
            "allowed). Keep outside the scanned repository."
        ),
    )
    parser.add_argument(
        "--show-paths",
        action="store_true",
        help=(
            "Include relative file paths in output for local triage only "
            "(omitted by default to avoid leaking private directory/file names; "
            "matched values are always redacted)."
        ),
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    try:
        findings = scan_repository(
            args.root, extra_patterns_file=args.extra_patterns_file
        )
    except PrivacyAuditConfigError as exc:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": str(exc),
                        "paths_included": bool(args.show_paths),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"PRIVACY AUDIT ERROR: {exc}", file=sys.stderr)
        return 2

    total_matches = sum(f.match_count for f in findings)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": len(findings) == 0,
                    "count": len(findings),
                    "total_matches": total_matches,
                    "paths_included": bool(args.show_paths),
                    "findings": [
                        f.to_public_dict(include_path=args.show_paths) for f in findings
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    elif findings:
        unique_files = len({f.file_id for f in findings})
        print(
            f"PRIVACY AUDIT FAILED: {len(findings)} finding(s) "
            f"({total_matches} total match(es)) across {unique_files} file(s)"
        )
        for f in findings:
            loc = (
                f"{f.path}:{f.line}"
                if args.show_paths
                else f"{f.file_id}:line {f.line}"
            )
            print(f"  - {loc} [{f.rule}] (matches={f.match_count})")
        if not args.show_paths:
            print(
                "Note: Relative paths and matched values are redacted by default. "
                "Re-run locally with --show-paths to view relative file paths."
            )
    else:
        print("PRIVACY AUDIT PASSED: 0 findings")

    return 0 if not findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
