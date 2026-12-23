#!/usr/bin/env python3
"""Zero-dependency preflight & thread-seal validator for multi-model-debate.

Subcommands:
  preflight     Read-only by default: verify UTF-8 console/env readiness, state
                directory isolation, and CLI availability. Pass --check-writable
                to opt into a temporary write probe.
  check-thread  Validate a debate-hall JSON thread across three explicit layers:
                  1. RECORD_VALID  (JSON shape, turn integrity, SHA-256 turn ledger)
                  2. SEAL_VALID    (terminal status, first-line unique 3-field header,
                                    post-header auth detail fields, no duplicate headers)
                  3. EXEC_READY    (strict execution-gate preconditions; SCOPED_EXEC
                                    always fails closed with NEEDS_HUMAN_SCOPE_CHECK)

Important verification boundaries:
- Turn SHA-256 verifies turns[] ledger entries only; synthesis text is NOT inside
  the turn hash chain.
- Distinct role labels (e.g. Wind/Wall) do not cryptographically prove independent
  model sessions.
- This validator checks structure/contracts only; it cannot verify that a human
  actually authored AUTH_QUOTE or that a planned action stays within AUTH_SCOPE.
  Never auto-dispatch execution solely from exit code 0.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOWED_AUTH_STATUSES = ("REVIEW_ONLY", "UNAUTHORIZED", "SCOPED_EXEC", "AUTHORIZED")
CANONICAL_HEADER_KEYS = (
    "AUTH_STATUS",
    "OPEN_HARD_VETOES",
    "RESEARCH_VERIFICATION_STATUS",
)
AUTH_DETAIL_KEYS = (
    "AUTH_QUOTE",
    "AUTH_SCOPE",
    "AUTH_ALLOWED_ACTIONS",
    "AUTH_EXCLUDED_ACTIONS",
)

ACTIVE_STATUSES = {"active", "paused"}
ABNORMAL_TERMINAL_STATUSES = {"force_closed", "stalemate", "exhaustion"}
SEALED_STATUS = "synthesis"
TOMBSTONE_PREFIX = "[REDACTED:"

_STRICT_HEADER_LINE_RE = re.compile(
    r"^(AUTH_STATUS|OPEN_HARD_VETOES|RESEARCH_VERIFICATION_STATUS):[ \t]+(\S.*?)[ \t]*$"
)
_STRICT_DETAIL_LINE_RE = re.compile(
    r"^(AUTH_QUOTE|AUTH_SCOPE|AUTH_ALLOWED_ACTIONS|AUTH_EXCLUDED_ACTIONS):[ \t]+(\S.*?)[ \t]*$"
)
_BODY_DIRECTIVE_RE = re.compile(
    r"^\s*(?:(?:[-*+>]|#+|[一二三四五六七八九十]+[、.．]|\d+[.)、])\s*)*"
    r"(?:[*_`]+\s*)*"
    r"(AUTH_STATUS|OPEN_HARD_VETOES|RESEARCH_VERIFICATION_STATUS|"
    r"AUTH_QUOTE|AUTH_SCOPE|AUTH_ALLOWED_ACTIONS|AUTH_EXCLUDED_ACTIONS)"
    r"(?:\s*[*_`]+)?(?:\s*[（(\[][^）)\]\n]*[）)\]])?"
    r"\s*[:=：]",
    re.IGNORECASE,
)

# Forbidden non-LF line separators / terminal-spoofing controls inside strict seal headers
_FORBIDDEN_LINEBREAK_CHARS = frozenset("\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_ISO_TIMESTAMP_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T t](\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|z|[+-]\d{2}:\d{2})?$"
)

# Legacy diagnostic-only patterns (single-line only; NEVER grant EXEC_READY)
_LEGACY_AUTH_LINE_RE = re.compile(
    r"^\s*(?:(?:[-*+>]|#+|[一二三四五六七八九十]+[、.．]|\d+[.)、])\s*)*"
    r"(?:[*_`]+\s*)*AUTH_STATUS(?:\s*[*_`]+)?(?:\s*[（(][^）)\r\n]*[）)])?"
    r"\s*[:=：][ \t]*([^\r\n]+)$",
    re.IGNORECASE,
)
_LEGACY_VETO_LINE_RE = re.compile(
    r"^\s*(?:(?:[-*+>]|#+|[一二三四五六七八九十]+[、.．]|\d+[.)、])\s*)*"
    r"(?:[*_`]+\s*)*OPEN_HARD_VETOES(?:\s*[*_`]+)?(?:\s*[（(][^）)\r\n]*[）)])?"
    r"\s*[:=：][ \t]*([^\r\n]+)$",
    re.IGNORECASE,
)
_LEGACY_RESEARCH_LINE_RE = re.compile(
    r"^\s*(?:(?:[-*+>]|#+|[一二三四五六七八九十]+[、.．]|\d+[.)、])\s*)*"
    r"(?:[*_`]+\s*)*(?:RESEARCH_VERIFICATION_STATUS|RESEARCH_TASKS?|调研验证(?:任务)?状态)"
    r"(?:\s*[*_`]+)?(?:\s*[（(][^）)\r\n]*[）)])?"
    r"\s*[:=：][ \t]*([^\r\n]+)$",
    re.IGNORECASE,
)

_STRICT_CLEAR_VETO_VALUES = {"none", "0", "0项", "无", "零", "清零"}
_RESEARCH_PLACEHOLDER_VALUES = {
    "",
    "tbd",
    "todo",
    "...",
    "待补",
    "待定",
    "待确认",
}
_PLACEHOLDER_DETAIL_VALUES = {
    "",
    "none",
    "n/a",
    "na",
    "null",
    "tbd",
    "todo",
    "...",
    "无",
    "待补",
    "待定",
    "待确认",
}

_TOPIC_REVIEW_ONLY_RE = re.compile(
    r"(?i)(?:^|\b)(?:review[-_ ]?only|audit[-_ ]?only)(?:\b|$)|只评审|仅评审"
)
_TOPIC_REVIEW_PREFIX_RE = re.compile(
    r"(?i)^\s*(?:[\[\(【（]\s*(?:review[-_ ]?only|audit[-_ ]?only|只评审|仅评审)\s*[\]\)】）](?:\s*[:：\-]|\s|$)"
    r"|(?:review[-_ ]?only|audit[-_ ]?only|只评审|仅评审)(?:\s*[:：\-]|$))"
)
_TOPIC_PLAN_PREFIX_RE = re.compile(
    r"(?i)^\s*(?:[\[\(【（]\s*(?:plan[-_ ]?for[-_ ]?exec|执行规划)\s*[\]\)】）](?:\s*[:：\-]|\s|$)"
    r"|(?:plan[-_ ]?for[-_ ]?exec|执行规划)(?:\s*[:：\-]|$))"
)


def _configure_stdio_utf8() -> None:
    """Reconfigure stdout/stderr to UTF-8 on non-UTF-8 consoles (e.g. Windows CP936/GBK)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


@dataclass
class CheckItem:
    name: str
    status: str  # "ok" | "info" | "warn" | "error"
    detail: str


@dataclass
class GuardReport:
    command: str
    ok: bool
    checks: list[CheckItem] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def _is_inside_git_repo(path: Path) -> bool:
    """Return True if path or any ancestor contains a .git directory or file."""
    current = path.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return True
    return False


def _strip_invisible(text: str) -> str:
    """Remove Unicode format/control chars (e.g. zero-width spaces, BOM, BiDi controls)."""
    return "".join(
        ch
        for ch in text
        if unicodedata.category(ch) not in {"Cf", "Cc"} or ch in "\t\n"
    )


def _has_forbidden_control_chars(text: str) -> bool:
    """Return True if text contains C0/C1 controls (other than tab) or Unicode format chars."""
    return any(
        (unicodedata.category(ch) in {"Cf", "Cc"} and ch != "\t")
        or ch in _FORBIDDEN_LINEBREAK_CHARS
        for ch in text
    )


def _load_json_strict(raw_text: str) -> Any:
    """Parse JSON while rejecting duplicate object keys at any nesting level."""

    def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key detected: {key!r}")
            obj[key] = value
        return obj

    return json.loads(raw_text, object_pairs_hook=_reject_duplicates)


def calculate_turn_hash(
    role: str,
    content: str,
    timestamp_raw: Any,
    previous_hash: str | None,
) -> str | None:
    """Compute upstream debate-hall-mcp SHA-256 turn hash, or None if timestamp is unverifiable."""
    if not isinstance(timestamp_raw, str) or not timestamp_raw.strip():
        return None
    ts_norm = timestamp_raw.strip()
    match = _ISO_TIMESTAMP_RE.match(ts_norm)
    if not match:
        return None
    date_part, time_part, frac_part, tz_part = match.groups()
    if frac_part is not None:
        if len(frac_part) > 6:
            return None
        frac_norm = "." + frac_part.ljust(6, "0")
    else:
        frac_norm = ""
    if tz_part is None or tz_part in ("Z", "z"):
        tz_norm = "+00:00"
    else:
        tz_norm = tz_part
    iso_str = f"{date_part}T{time_part}{frac_norm}{tz_norm}"
    try:
        dt = datetime.fromisoformat(iso_str)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  # noqa: UP017 (Python 3.10+ compatibility)
    payload = f"{role}|{content}|{dt.isoformat()}|{previous_hash or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _classify_topic_mode(topic: str) -> str:
    """Classify debate topic as 'plan_for_exec', 'review_only', or 'unspecified'."""
    if _TOPIC_REVIEW_PREFIX_RE.search(topic):
        return "review_only"
    plan_match = _TOPIC_PLAN_PREFIX_RE.search(topic)
    if plan_match:
        # Guard against contradictory prefixes like "Plan-for-Exec (Review-Only): ..."
        # OR "Plan-for-Exec: Review-Only: ..." / "[Plan-for-Exec] [Review-Only] ..."
        prefix = re.split(r"[:：]", topic, maxsplit=1)[0]
        if _TOPIC_REVIEW_ONLY_RE.search(prefix):
            return "review_only"
        remainder = topic[plan_match.end() :].lstrip(" \t:-—–")
        if _TOPIC_REVIEW_PREFIX_RE.search(remainder):
            return "review_only"
        return "plan_for_exec"
    if _TOPIC_REVIEW_ONLY_RE.search(topic):
        return "review_only"
    return "unspecified"


def _is_veto_field_clear_strict(raw_value: str) -> bool:
    """Return True ONLY if the entire value is an exact clear token (optional single period)."""
    if _has_forbidden_control_chars(raw_value):
        return False
    cleaned = raw_value.strip()
    if cleaned.endswith((".", "。")):
        cleaned = cleaned[:-1].strip()
    return cleaned.lower() in _STRICT_CLEAR_VETO_VALUES


def _is_meaningful_detail(raw_value: str) -> bool:
    """Return True if an auth detail field (quote/scope/actions) is non-empty and non-placeholder."""
    if _has_forbidden_control_chars(raw_value):
        return False
    cleaned = _strip_invisible(raw_value).strip().strip("\"'`“”‘’").strip()
    if not cleaned:
        return False
    if cleaned.lower() in _PLACEHOLDER_DETAIL_VALUES:
        return False
    if (cleaned.startswith("<") and cleaned.endswith(">")) or (
        cleaned.startswith("[")
        and cleaned.endswith("]")
        and cleaned[1:-1].strip().lower() in _PLACEHOLDER_DETAIL_VALUES
    ):
        return False
    return any(ch.isalnum() for ch in cleaned)


def _is_meaningful_research_status(raw_value: str) -> bool:
    """Return True if RESEARCH_VERIFICATION_STATUS is non-empty and not an unfilled placeholder."""
    if _has_forbidden_control_chars(raw_value):
        return False
    cleaned = _strip_invisible(raw_value).strip().strip("\"'`“”‘’").strip()
    if not cleaned:
        return False
    if cleaned.lower() in _RESEARCH_PLACEHOLDER_VALUES:
        return False
    if cleaned.startswith("<") and cleaned.endswith(">"):
        return False
    return any(ch.isalnum() for ch in cleaned)


def run_preflight(
    state_dir_arg: str | None = None,
    strict: bool = False,
    check_writable: bool = False,
) -> GuardReport:
    """Check runtime encoding, externalized state directory, and optional CLI binaries.

    Read-only by default (zero filesystem writes). Pass check_writable=True to run
    an explicit temporary-file write probe inside the state directory.
    """
    checks: list[CheckItem] = []
    meta: dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "read_only": not check_writable,
    }

    # 1. Python UTF-8 readiness (critical on Windows non-UTF-8 locales)
    utf8_mode = bool(getattr(sys.flags, "utf8_mode", 0))
    py_utf8_env = os.environ.get("PYTHONUTF8", "")
    py_io_env = os.environ.get("PYTHONIOENCODING", "")
    if sys.platform.startswith("win"):
        utf8_ok = utf8_mode or py_utf8_env == "1"
        io_ok = py_io_env.strip().lower() in {"utf-8", "utf8"}
        if utf8_ok and io_ok:
            checks.append(
                CheckItem(
                    name="utf8_env",
                    status="ok",
                    detail=(
                        f"UTF-8 active (utf8_mode={utf8_mode}, "
                        f"PYTHONUTF8={py_utf8_env!r}, PYTHONIOENCODING={py_io_env!r})"
                    ),
                )
            )
        else:
            missing: list[str] = []
            if not utf8_ok:
                missing.append("PYTHONUTF8=1")
            if not io_ok:
                missing.append("PYTHONIOENCODING=utf-8")
            checks.append(
                CheckItem(
                    name="utf8_env",
                    status="warn",
                    detail=(
                        f"Windows UTF-8 env incomplete (missing {', '.join(missing)}; "
                        f"observed utf8_mode={utf8_mode}, PYTHONUTF8={py_utf8_env!r}, "
                        f"PYTHONIOENCODING={py_io_env!r}). Set both in MCP server env blocks "
                        "to avoid GBK/CP936 crashes."
                    ),
                )
            )
    else:
        checks.append(
            CheckItem(
                name="utf8_env",
                status="ok",
                detail=f"Non-Windows platform ({sys.platform}); UTF-8 default encoding active.",
            )
        )

    # 2. Shared state directory checks
    raw_state_dir = state_dir_arg or os.environ.get("DEBATE_HALL_STATE_DIR", "").strip()
    if not raw_state_dir:
        checks.append(
            CheckItem(
                name="state_dir",
                status="warn",
                detail=(
                    "DEBATE_HALL_STATE_DIR is not set (and --state-dir was omitted). "
                    "Set a dedicated shared directory outside your Git repositories."
                ),
            )
        )
    else:
        state_path = Path(raw_state_dir).expanduser()
        meta["state_dir"] = str(state_path)
        if not state_path.exists():
            checks.append(
                CheckItem(
                    name="state_dir",
                    status="error",
                    detail=f"State directory does not exist: {state_path}",
                )
            )
        elif not state_path.is_dir():
            checks.append(
                CheckItem(
                    name="state_dir",
                    status="error",
                    detail=f"State path is not a directory: {state_path}",
                )
            )
        else:
            if _is_inside_git_repo(state_path):
                checks.append(
                    CheckItem(
                        name="state_dir_git_isolation",
                        status="warn",
                        detail=(
                            f"State directory {state_path} is inside a Git repository. "
                            "Move it outside source repos to prevent committing private debate drafts."
                        ),
                    )
                )
            else:
                checks.append(
                    CheckItem(
                        name="state_dir_git_isolation",
                        status="ok",
                        detail=f"State directory is isolated outside Git repos: {state_path}",
                    )
                )

            if check_writable:
                try:
                    with tempfile.NamedTemporaryFile(
                        dir=state_path, prefix=".guard-", delete=True
                    ) as tmp:
                        tmp.write(b"ok")
                    checks.append(
                        CheckItem(
                            name="state_dir_writable",
                            status="ok",
                            detail=f"State directory write probe succeeded: {state_path}",
                        )
                    )
                except OSError as exc:
                    checks.append(
                        CheckItem(
                            name="state_dir_writable",
                            status="error",
                            detail=f"State directory is not writable ({state_path}): {exc}",
                        )
                    )
            else:
                checks.append(
                    CheckItem(
                        name="state_dir_writable",
                        status="info",
                        detail=(
                            "Skipped write probe (preflight is read-only by default; "
                            "pass --check-writable to test write access)."
                        ),
                    )
                )

    # 3. debate-hall-mcp binary discovery
    dh_bin = shutil.which("debate-hall-mcp")
    if dh_bin:
        checks.append(
            CheckItem(name="debate_hall_mcp", status="ok", detail=f"Found: {dh_bin}")
        )
    else:
        checks.append(
            CheckItem(
                name="debate_hall_mcp",
                status="warn",
                detail=(
                    "debate-hall-mcp not found on PATH. Install it (e.g. 'uv tool install "
                    "debate-hall-mcp') or point your MCP config to its full executable path."
                ),
            )
        )

    has_error = any(c.status == "error" for c in checks)
    has_warn = any(c.status == "warn" for c in checks)
    ok = (not has_error) and (not (strict and has_warn))
    return GuardReport(command="preflight", ok=ok, checks=checks, metadata=meta)


def _parse_strict_seal_header(
    synth_text: str,
) -> tuple[dict[str, str], dict[str, str], list[str], list[str]]:
    """Parse strict top-of-synthesis 3-field header and optional contiguous auth detail lines.

    Splits strictly on LF (after normalizing CRLF -> LF) so non-LF separators such as
    CR-only, VT/FF, NEL, or U+2028/U+2029 cannot spoof headers or diverge across regex engines.

    Returns (canonical_fields, detail_fields, header_errors, duplicate_directives).
    """
    normalized = synth_text.lstrip("\ufeff").replace("\r\n", "\n")
    lines = normalized.split("\n")
    canonical: dict[str, str] = {}
    details: dict[str, str] = {}
    errors: list[str] = []
    duplicates: list[str] = []

    if len(lines) < 3:
        errors.append(
            "Synthesis must begin on lines 1-3 with the 3-field seal header "
            "(AUTH_STATUS, OPEN_HARD_VETOES, RESEARCH_VERIFICATION_STATUS) separated by LF/CRLF."
        )
        return canonical, details, errors, duplicates

    for line_no in range(1, 4):
        raw_line = lines[line_no - 1]
        if _has_forbidden_control_chars(raw_line):
            errors.append(
                f"Line {line_no} contains forbidden control, invisible format, or non-LF "
                "line-separator characters."
            )
            continue
        match = _STRICT_HEADER_LINE_RE.match(raw_line)
        if not match:
            errors.append(
                f"Line {line_no} is not a valid canonical seal header line "
                "(expected bare 'AUTH_STATUS: ...', 'OPEN_HARD_VETOES: ...', or "
                "'RESEARCH_VERIFICATION_STATUS: ...' starting at line 1 with no Markdown decoration)."
            )
            continue
        key, val = match.group(1), match.group(2).strip()
        if key in canonical:
            duplicates.append(f"line {line_no}: duplicate {key}")
        else:
            canonical[key] = val

    missing = [k for k in CANONICAL_HEADER_KEYS if k not in canonical]
    if missing:
        errors.append(
            f"Lines 1-3 missing required seal header field(s): {', '.join(missing)}."
        )

    # Parse optional contiguous post-header detail lines starting at line 4
    body_start_idx = 3
    while body_start_idx < len(lines):
        raw_line = lines[body_start_idx]
        if not raw_line.strip():
            body_start_idx += 1
            break
        d_match = _STRICT_DETAIL_LINE_RE.match(raw_line)
        if not d_match:
            break
        if _has_forbidden_control_chars(raw_line):
            errors.append(
                f"Line {body_start_idx + 1} contains forbidden control, invisible format, "
                "or non-LF line-separator characters."
            )
            body_start_idx += 1
            continue
        d_key, d_val = d_match.group(1), d_match.group(2).strip()
        if d_key in details:
            duplicates.append(f"line {body_start_idx + 1}: duplicate {d_key}")
        else:
            details[d_key] = d_val
        body_start_idx += 1

    # Scan remaining body lines (including any embedded non-LF linebreaks & stripped invisibles)
    # for duplicate/conflicting directive lines.
    for idx in range(body_start_idx, len(lines)):
        for segment in re.split(
            r"[\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]", lines[idx]
        ):
            cleaned_seg = _strip_invisible(segment)
            b_match = _BODY_DIRECTIVE_RE.match(cleaned_seg)
            if b_match:
                duplicates.append(
                    f"line {idx + 1}: stray/duplicate {b_match.group(1).upper()}"
                )
                break

    return canonical, details, errors, duplicates


def _parse_legacy_seal_fields(synth_text: str) -> dict[str, list[str]]:
    """Diagnostic-only single-line extractor for pre-v1.1 Markdown-formatted syntheses."""
    found: dict[str, list[str]] = {
        "AUTH_STATUS": [],
        "OPEN_HARD_VETOES": [],
        "RESEARCH_VERIFICATION_STATUS": [],
    }
    normalized = synth_text.lstrip("\ufeff").replace("\r\n", "\n")
    for line in normalized.split("\n"):
        for key, rx in (
            ("AUTH_STATUS", _LEGACY_AUTH_LINE_RE),
            ("OPEN_HARD_VETOES", _LEGACY_VETO_LINE_RE),
            ("RESEARCH_VERIFICATION_STATUS", _LEGACY_RESEARCH_LINE_RE),
        ):
            m = rx.match(line)
            if m:
                val = m.group(1).strip().strip("`*_")
                if val:
                    found[key].append(val)
    return found


def check_thread(
    thread_path: Path,
    require_exec_ready: bool = False,
    allow_legacy: bool = False,
) -> GuardReport:
    """Validate a debate-hall JSON thread against layered protocol invariants."""
    checks: list[CheckItem] = []
    meta: dict[str, Any] = {
        "thread_file": str(thread_path),
        "legacy_mode": bool(allow_legacy),
        "verification_boundaries": {
            "turn_hash_chain_covers_synthesis": False,
            "role_independence_verified": False,
            "human_auth_provenance_verified": False,
            "auto_dispatch_allowed": False,
        },
    }

    if allow_legacy and require_exec_ready:
        checks.append(
            CheckItem(
                "legacy_exec_forbidden",
                "error",
                "--allow-legacy is strictly diagnostic and can NEVER be combined with "
                "--require-exec-ready.",
            )
        )

    if not thread_path.is_file():
        checks.append(
            CheckItem("file_exists", "error", f"Thread file not found: {thread_path}")
        )
        meta["layers"] = {
            "record_valid": False,
            "seal_valid": None,
            "exec_ready": False,
        }
        return GuardReport(
            command="check-thread", ok=False, checks=checks, metadata=meta
        )

    try:
        data = _load_json_strict(thread_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        checks.append(
            CheckItem("json_parse", "error", f"Failed to parse thread JSON: {exc}")
        )
        meta["layers"] = {
            "record_valid": False,
            "seal_valid": None,
            "exec_ready": False,
        }
        return GuardReport(
            command="check-thread", ok=False, checks=checks, metadata=meta
        )

    if not isinstance(data, dict):
        checks.append(
            CheckItem("json_shape", "error", "Thread JSON root must be an object.")
        )
        meta["layers"] = {
            "record_valid": False,
            "seal_valid": None,
            "exec_ready": False,
        }
        return GuardReport(
            command="check-thread", ok=False, checks=checks, metadata=meta
        )

    raw_thread_id = data.get("thread_id")
    raw_topic = data.get("topic")
    raw_mode = data.get("mode")
    raw_status = data.get("status")

    thread_id = raw_thread_id.strip() if isinstance(raw_thread_id, str) else ""
    topic = raw_topic.strip() if isinstance(raw_topic, str) else ""
    mode = raw_mode.strip().lower() if isinstance(raw_mode, str) else ""
    status = raw_status.strip().lower() if isinstance(raw_status, str) else ""
    turns_raw = data.get("turns")
    synthesis = data.get("synthesis")
    topic_mode = _classify_topic_mode(topic) if topic else "unspecified"

    meta.update(
        {
            "thread_id": thread_id,
            "mode": mode,
            "status": status,
            "topic_mode": topic_mode,
            "turn_count": len(turns_raw) if isinstance(turns_raw, list) else 0,
        }
    )

    metadata_errors: list[str] = []
    if not isinstance(raw_thread_id, str) or not thread_id:
        metadata_errors.append("'thread_id' must be a non-empty string")
    if not isinstance(raw_topic, str) or not topic:
        metadata_errors.append("'topic' must be a non-empty string")
    if not isinstance(raw_mode, str) or not mode:
        metadata_errors.append("'mode' must be a non-empty string")
    if not isinstance(raw_status, str) or not status:
        metadata_errors.append("'status' must be a non-empty string")

    if metadata_errors:
        checks.append(
            CheckItem(
                "metadata",
                "error",
                "Invalid thread metadata: " + "; ".join(metadata_errors) + ".",
            )
        )
    else:
        checks.append(
            CheckItem(
                "metadata",
                "ok",
                f"Thread '{thread_id}' (mode={mode}, status={status}, topic_mode={topic_mode})",
            )
        )

    if not isinstance(turns_raw, list):
        checks.append(CheckItem("turns_list", "error", "'turns' must be a list."))
        turns: list[Any] = []
    else:
        turns = turns_raw
        checks.append(CheckItem("turns_list", "ok", f"{len(turns)} turn(s) recorded."))

    # Layer 1: Turn integrity & SHA-256 content hash verification
    prev_hash: str | None = None
    hash_errors: list[str] = []
    unverifiable_reasons: list[str] = []
    verified_turns = 0
    roles_seen: set[str] = set()
    missing_model_turns: list[int] = []

    for idx, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict):
            hash_errors.append(f"Turn {idx} is not a JSON object.")
            prev_hash = None
            continue

        raw_role = turn.get("role")
        raw_content = turn.get("content")
        role_str = raw_role if isinstance(raw_role, str) else ""
        content_str = raw_content if isinstance(raw_content, str) else ""

        if not role_str.strip():
            hash_errors.append(f"Turn {idx} is missing a non-empty 'role'.")
        else:
            roles_seen.add(role_str.strip())

        if not content_str.strip():
            hash_errors.append(
                f"Turn {idx} ({role_str.strip() or 'unknown'}) has empty content."
            )

        raw_model = turn.get("model")
        if not isinstance(raw_model, str) or not raw_model.strip():
            missing_model_turns.append(idx)

        t_hash = turn.get("hash")
        t_prev = turn.get("previous_hash")

        if not isinstance(t_hash, str) or not t_hash.strip():
            hash_errors.append(f"Turn {idx} is missing a non-empty 'hash'.")
            t_hash_clean: str | None = None
        elif t_hash != t_hash.strip() or not _SHA256_HEX_RE.match(t_hash):
            hash_errors.append(
                f"Turn {idx} has malformed 'hash' (expected 64-character hex SHA-256 digest)."
            )
            t_hash_clean = None
        else:
            t_hash_clean = t_hash.lower()

        t_prev_clean: str | None = None
        if idx == 1:
            if t_prev is not None and t_prev != "":
                hash_errors.append(
                    f"Turn 1 must have null/empty previous_hash, got {str(t_prev)[:12]}..."
                )
        else:
            if not isinstance(t_prev, str) or not t_prev.strip():
                hash_errors.append(
                    f"Turn {idx} is missing required previous_hash link."
                )
            elif t_prev != t_prev.strip() or not _SHA256_HEX_RE.match(t_prev):
                hash_errors.append(
                    f"Turn {idx} has malformed 'previous_hash' (expected 64-character hex SHA-256 digest)."
                )
            else:
                t_prev_clean = t_prev.lower()
                if prev_hash is not None and t_prev_clean != prev_hash:
                    hash_errors.append(
                        f"Turn {idx} previous_hash mismatch: expected {prev_hash[:12]}..., "
                        f"got {t_prev_clean[:12]}..."
                    )

        if t_hash_clean is not None and role_str.strip() and content_str.strip():
            if content_str.startswith(TOMBSTONE_PREFIX):
                unverifiable_reasons.append(
                    f"Turn {idx} is redacted ({TOMBSTONE_PREFIX}...); content hash unverifiable"
                )
            else:
                prev_for_hash = t_prev if isinstance(t_prev, str) and t_prev else None
                computed = calculate_turn_hash(
                    role_str, content_str, turn.get("timestamp"), prev_for_hash
                )
                if computed is None:
                    unverifiable_reasons.append(
                        f"Turn {idx} lacks a valid ISO-8601 timestamp; content hash unverifiable"
                    )
                elif t_hash_clean != computed:
                    hash_errors.append(
                        f"Turn {idx} SHA-256 content hash mismatch (tampered or corrupted): "
                        f"stored={t_hash_clean[:12]}..., computed={computed[:12]}..."
                    )
                else:
                    verified_turns += 1

        prev_hash = t_hash_clean

    meta["roles_seen"] = sorted(roles_seen)
    meta["verified_turns"] = verified_turns

    if hash_errors:
        turn_hash_status = "failed"
        checks.append(CheckItem("turn_integrity", "error", "; ".join(hash_errors)))
    elif len(turns) == 0:
        turn_hash_status = "empty"
        empty_sev = "error" if status == SEALED_STATUS else "warn"
        checks.append(
            CheckItem(
                "turn_integrity",
                empty_sev,
                "Thread contains 0 turns; cannot verify dialectic history.",
            )
        )
    elif unverifiable_reasons:
        turn_hash_status = "unverifiable"
        checks.append(
            CheckItem(
                "turn_integrity",
                "warn",
                f"Turn SHA-256 partially unverifiable ({verified_turns}/{len(turns)} verified): "
                + "; ".join(unverifiable_reasons),
            )
        )
    else:
        turn_hash_status = "verified"
        checks.append(
            CheckItem(
                "turn_integrity",
                "ok",
                f"All {verified_turns}/{len(turns)} turn(s) passed SHA-256 content & chain "
                "verification (covers turns[] only; synthesis is outside the turn hash chain).",
            )
        )
    meta["turn_hash_verification"] = turn_hash_status

    if turns:
        if missing_model_turns:
            checks.append(
                CheckItem(
                    "turn_model_metadata",
                    "warn",
                    f"Turn(s) {missing_model_turns} have empty/missing 'model' audit metadata.",
                )
            )
        else:
            checks.append(
                CheckItem(
                    "turn_model_metadata",
                    "ok",
                    "All turns record non-empty 'model' metadata.",
                )
            )

    # Participation & mode discipline (case-insensitive distinct role labels)
    roles_seen_lower = {r.lower() for r in roles_seen}
    mode_ok_for_exec = True
    if mode == "fixed":
        required_fixed_roles = {"wind", "wall", "door"}
        missing_fixed_roles = sorted(required_fixed_roles - roles_seen_lower)
        if len(turns) < 3 or missing_fixed_roles:
            mode_ok_for_exec = False
            checks.append(
                CheckItem(
                    "mode_discipline",
                    "warn",
                    "mode='fixed' expects at least 3 turns including Wind, Wall, and Door roles; "
                    f"observed {len(turns)} turn(s), roles={sorted(roles_seen)}, "
                    f"missing={missing_fixed_roles}.",
                )
            )
        else:
            checks.append(
                CheckItem(
                    "mode_discipline",
                    "ok",
                    f"Mode 'fixed' consistent with observed role labels: {sorted(roles_seen)}.",
                )
            )
    elif mode == "mediated":
        checks.append(
            CheckItem(
                "mode_discipline",
                "ok",
                f"Mode 'mediated' consistent with observed role labels: {sorted(roles_seen)}.",
            )
        )
    else:
        mode_ok_for_exec = False
        checks.append(
            CheckItem("mode_discipline", "warn", f"Unrecognized debate mode: {mode!r}")
        )

    participation_ok = len(turns) >= 2 and len(roles_seen_lower) >= 2
    if status == SEALED_STATUS and not participation_ok and len(turns) > 0:
        checks.append(
            CheckItem(
                "participation",
                "warn",
                f"Sealed thread has {len(turns)} turn(s) and {len(roles_seen_lower)} distinct role label(s) "
                "(>=2 turns and >=2 distinct role labels required for execution gate).",
            )
        )

    # Layer 2: Status & Seal Header Integrity
    synth_type_invalid = synthesis is not None and not isinstance(synthesis, str)
    has_synth_text = isinstance(synthesis, str) and bool(synthesis.strip())
    seal_valid: bool | None = None
    auth_status_val: str | None = None
    vetoes_clear = False
    research_present = False
    auth_quote_valid = False
    auth_scope_valid = False
    strict_header_clean = False

    if synth_type_invalid:
        seal_valid = False
        checks.append(
            CheckItem(
                "seal_status",
                "error",
                f"Invalid 'synthesis' field type ({type(synthesis).__name__}); must be a string or null.",
            )
        )
    elif status in ACTIVE_STATUSES:
        if has_synth_text:
            seal_valid = False
            checks.append(
                CheckItem(
                    "seal_status",
                    "error",
                    f"Inconsistent thread state: status={status!r} is non-terminal, "
                    "yet 'synthesis' text is non-empty.",
                )
            )
        else:
            seal_valid = None
            if require_exec_ready:
                checks.append(
                    CheckItem(
                        "seal_status",
                        "error",
                        f"Thread is not sealed (status={status!r}); cannot be execution-ready.",
                    )
                )
            else:
                checks.append(
                    CheckItem(
                        "seal_status",
                        "ok",
                        f"Thread is currently unsealed (status={status!r}); seal checks skipped.",
                    )
                )
    elif status in ABNORMAL_TERMINAL_STATUSES:
        seal_valid = False
        checks.append(
            CheckItem(
                "terminal_status",
                "error" if require_exec_ready else "warn",
                f"Thread closed abnormally with status={status!r} (not 'synthesis'); "
                "cannot be execution-ready.",
            )
        )
    elif status == SEALED_STATUS:
        if not has_synth_text:
            seal_valid = False
            checks.append(
                CheckItem(
                    "seal_status",
                    "error",
                    "Thread has status='synthesis' but 'synthesis' text is empty.",
                )
            )
        elif allow_legacy:
            legacy_fields = _parse_legacy_seal_fields(str(synthesis))
            meta["legacy_extracted"] = legacy_fields
            checks.append(
                CheckItem(
                    "legacy_diagnostic",
                    "warn",
                    "Running in --allow-legacy diagnostic mode; legacy format NEVER grants EXEC_READY.",
                )
            )
            legacy_ok = True
            if not legacy_fields["AUTH_STATUS"]:
                legacy_ok = False
                checks.append(
                    CheckItem(
                        "seal_auth_status",
                        "error",
                        "Legacy diagnostic: missing AUTH_STATUS field.",
                    )
                )
            else:
                meta["auth_status"] = legacy_fields["AUTH_STATUS"][0]
                if len(legacy_fields["AUTH_STATUS"]) > 1:
                    legacy_ok = False
                    checks.append(
                        CheckItem(
                            "seal_duplicate_fields",
                            "error",
                            f"Legacy diagnostic: multiple AUTH_STATUS lines found ({len(legacy_fields['AUTH_STATUS'])}).",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_auth_status",
                            "ok",
                            f"Legacy AUTH_STATUS detected ({legacy_fields['AUTH_STATUS'][0]!r}; exec_ready=False).",
                        )
                    )

            if not legacy_fields["OPEN_HARD_VETOES"]:
                legacy_ok = False
                checks.append(
                    CheckItem(
                        "seal_open_hard_vetoes",
                        "error",
                        "Legacy diagnostic: missing OPEN_HARD_VETOES field.",
                    )
                )
            else:
                meta["open_hard_vetoes"] = legacy_fields["OPEN_HARD_VETOES"][0]
                if len(legacy_fields["OPEN_HARD_VETOES"]) > 1:
                    legacy_ok = False
                    checks.append(
                        CheckItem(
                            "seal_duplicate_fields",
                            "error",
                            f"Legacy diagnostic: multiple OPEN_HARD_VETOES lines found ({len(legacy_fields['OPEN_HARD_VETOES'])}).",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_open_hard_vetoes",
                            "ok",
                            f"Legacy OPEN_HARD_VETOES detected ({legacy_fields['OPEN_HARD_VETOES'][0]!r}).",
                        )
                    )

            if legacy_fields["RESEARCH_VERIFICATION_STATUS"]:
                meta["research_verification_status"] = legacy_fields[
                    "RESEARCH_VERIFICATION_STATUS"
                ][0]
                checks.append(
                    CheckItem(
                        "seal_research_status",
                        "ok",
                        f"Legacy RESEARCH_VERIFICATION_STATUS detected ({meta['research_verification_status']!r}).",
                    )
                )
            else:
                checks.append(
                    CheckItem(
                        "seal_research_status",
                        "warn",
                        "Legacy diagnostic: RESEARCH_VERIFICATION_STATUS missing.",
                    )
                )
            seal_valid = legacy_ok
        else:
            canonical, details, header_errors, duplicates = _parse_strict_seal_header(
                str(synthesis)
            )
            meta["auth_details"] = details

            if header_errors:
                checks.append(
                    CheckItem("seal_header", "error", " ".join(header_errors))
                )
            if duplicates:
                checks.append(
                    CheckItem(
                        "seal_duplicate_fields",
                        "error",
                        "Duplicate or stray seal directive(s) detected: "
                        + "; ".join(duplicates),
                    )
                )

            # AUTH_STATUS validation (strict bare enum only)
            raw_auth = canonical.get("AUTH_STATUS")
            if raw_auth is None:
                checks.append(
                    CheckItem(
                        "seal_auth_status",
                        "error",
                        "Missing mandatory first-line header field 'AUTH_STATUS'.",
                    )
                )
            elif raw_auth not in ALLOWED_AUTH_STATUSES:
                meta["auth_status"] = raw_auth
                checks.append(
                    CheckItem(
                        "seal_auth_status",
                        "error",
                        f"Invalid AUTH_STATUS value {raw_auth!r}. Must be an exact bare enum in "
                        f"{list(ALLOWED_AUTH_STATUSES)} with no inline quote, comment, or decoration.",
                    )
                )
            else:
                auth_status_val = raw_auth
                meta["auth_status"] = auth_status_val
                checks.append(
                    CheckItem(
                        "seal_auth_status",
                        "ok",
                        f"AUTH_STATUS={auth_status_val!r} (valid bare enum).",
                    )
                )

            # OPEN_HARD_VETOES validation
            raw_veto = canonical.get("OPEN_HARD_VETOES")
            if not raw_veto:
                checks.append(
                    CheckItem(
                        "seal_open_hard_vetoes",
                        "error",
                        "Missing or empty mandatory first-line header field 'OPEN_HARD_VETOES'.",
                    )
                )
            else:
                meta["open_hard_vetoes"] = raw_veto
                vetoes_clear = _is_veto_field_clear_strict(raw_veto)
                checks.append(
                    CheckItem(
                        "seal_open_hard_vetoes",
                        "ok",
                        f"OPEN_HARD_VETOES={raw_veto!r} (strict_clear={vetoes_clear}).",
                    )
                )

            # RESEARCH_VERIFICATION_STATUS validation (mandatory in strict header)
            raw_research = canonical.get("RESEARCH_VERIFICATION_STATUS")
            if raw_research is None or not _is_meaningful_research_status(raw_research):
                checks.append(
                    CheckItem(
                        "seal_research_status",
                        "error",
                        "Missing or placeholder-only mandatory header field 'RESEARCH_VERIFICATION_STATUS'.",
                    )
                )
            else:
                research_present = True
                meta["research_verification_status"] = raw_research
                checks.append(
                    CheckItem(
                        "seal_research_status",
                        "ok",
                        f"RESEARCH_VERIFICATION_STATUS recorded ({raw_research!r}).",
                    )
                )

            # Post-header authorization detail validation
            raw_quote = details.get("AUTH_QUOTE", "")
            raw_scope = details.get("AUTH_SCOPE", "")
            raw_allowed = details.get("AUTH_ALLOWED_ACTIONS", "")
            raw_excluded = details.get("AUTH_EXCLUDED_ACTIONS", "")

            auth_quote_valid = _is_meaningful_detail(raw_quote)
            auth_scope_valid = _is_meaningful_detail(raw_scope)
            auth_allowed_valid = _is_meaningful_detail(raw_allowed)
            auth_excluded_valid = _is_meaningful_detail(raw_excluded)

            if auth_status_val == "AUTHORIZED":
                if not auth_quote_valid:
                    checks.append(
                        CheckItem(
                            "seal_auth_quote",
                            "error",
                            "AUTH_STATUS is 'AUTHORIZED' but post-header 'AUTH_QUOTE: ...' "
                            "is missing or placeholder-only.",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_auth_quote",
                            "ok",
                            "Post-header AUTH_QUOTE present (human authorship requires out-of-band verification).",
                        )
                    )
                if not auth_scope_valid:
                    checks.append(
                        CheckItem(
                            "seal_auth_scope",
                            "warn",
                            "AUTH_STATUS is 'AUTHORIZED' without a non-empty post-header "
                            "'AUTH_SCOPE: ...' field (required for EXEC_READY).",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_auth_scope",
                            "ok",
                            "Post-header AUTH_SCOPE present.",
                        )
                    )
            elif auth_status_val == "SCOPED_EXEC":
                meta["exec_decision"] = "NEEDS_HUMAN_SCOPE_CHECK"
                if not auth_quote_valid:
                    checks.append(
                        CheckItem(
                            "seal_auth_quote",
                            "error",
                            "AUTH_STATUS is 'SCOPED_EXEC' but post-header 'AUTH_QUOTE: ...' "
                            "is missing or placeholder-only.",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_auth_quote",
                            "ok",
                            "Post-header AUTH_QUOTE present for SCOPED_EXEC.",
                        )
                    )
                if not (auth_scope_valid and auth_allowed_valid):
                    checks.append(
                        CheckItem(
                            "seal_auth_scope",
                            "error",
                            "AUTH_STATUS is 'SCOPED_EXEC' but requires non-empty post-header "
                            "'AUTH_SCOPE' and 'AUTH_ALLOWED_ACTIONS' fields.",
                        )
                    )
                else:
                    checks.append(
                        CheckItem(
                            "seal_auth_scope",
                            "ok",
                            "Post-header AUTH_SCOPE and AUTH_ALLOWED_ACTIONS present.",
                        )
                    )
                if not auth_excluded_valid:
                    checks.append(
                        CheckItem(
                            "seal_auth_excluded",
                            "warn",
                            "Recommended post-header 'AUTH_EXCLUDED_ACTIONS' field is missing for SCOPED_EXEC.",
                        )
                    )
            elif auth_status_val in {"REVIEW_ONLY", "UNAUTHORIZED"}:
                meta["exec_decision"] = "DENIED_BY_AUTH_STATUS"
                if auth_allowed_valid:
                    checks.append(
                        CheckItem(
                            "seal_auth_details",
                            "warn",
                            f"AUTH_ALLOWED_ACTIONS provided on non-executable AUTH_STATUS={auth_status_val!r}.",
                        )
                    )

            strict_header_clean = (not header_errors) and (not duplicates)
            seal_error_names = {
                "seal_status",
                "seal_header",
                "seal_duplicate_fields",
                "seal_auth_status",
                "seal_auth_quote",
                "seal_auth_scope",
                "seal_open_hard_vetoes",
                "seal_research_status",
                "terminal_status",
            }
            seal_valid = not any(
                c.status == "error" and c.name in seal_error_names for c in checks
            )
    else:
        seal_valid = False
        checks.append(
            CheckItem(
                "seal_status", "error", f"Unrecognized thread status: {status!r}."
            )
        )

    # Layer 1 summary
    record_error_names = {
        "file_exists",
        "json_parse",
        "json_shape",
        "metadata",
        "turns_list",
        "turn_integrity",
    }
    record_valid = not any(
        c.status == "error" and c.name in record_error_names for c in checks
    )

    # Layer 3: Strict Execution Readiness
    exec_ready = (
        (not allow_legacy)
        and record_valid
        and (seal_valid is True)
        and (status == SEALED_STATUS)
        and (turn_hash_status == "verified")
        and participation_ok
        and mode_ok_for_exec
        and (topic_mode == "plan_for_exec")
        and strict_header_clean
        and (auth_status_val == "AUTHORIZED")
        and auth_quote_valid
        and auth_scope_valid
        and vetoes_clear
        and research_present
    )

    if require_exec_ready:
        if topic_mode != "plan_for_exec":
            checks.append(
                CheckItem(
                    "exec_gate_topic",
                    "error",
                    f"Execution gate blocked: topic_mode={topic_mode!r} "
                    "(requires explicit 'Plan-for-Exec:' topic; Review-Only / unspecified topics cannot execute).",
                )
            )
        if turn_hash_status != "verified":
            checks.append(
                CheckItem(
                    "exec_gate_turn_hashes",
                    "error",
                    f"Execution gate blocked: turn SHA-256 verification status is {turn_hash_status!r} "
                    "(all turns must be SHA-256 verified with no redacted/unverifiable entries).",
                )
            )
        if not participation_ok:
            checks.append(
                CheckItem(
                    "exec_gate_participation",
                    "error",
                    f"Execution gate blocked: requires >=2 turns and >=2 distinct role labels "
                    f"(observed {len(turns)} turn(s), roles={sorted(roles_seen)}).",
                )
            )
        if not mode_ok_for_exec:
            checks.append(
                CheckItem(
                    "exec_gate_mode",
                    "error",
                    f"Execution gate blocked: mode={mode!r} requirements not satisfied "
                    f"(roles={sorted(roles_seen)}, turns={len(turns)}).",
                )
            )
        if status == SEALED_STATUS and not allow_legacy:
            if auth_status_val == "SCOPED_EXEC":
                checks.append(
                    CheckItem(
                        "exec_gate_auth",
                        "error",
                        "NEEDS_HUMAN_SCOPE_CHECK: AUTH_STATUS is 'SCOPED_EXEC'. Scoped "
                        "authorization always returns non-zero under --require-exec-ready; "
                        "a human must verify the planned action stays within AUTH_SCOPE / "
                        "AUTH_ALLOWED_ACTIONS and avoids AUTH_EXCLUDED_ACTIONS.",
                    )
                )
            elif auth_status_val != "AUTHORIZED":
                checks.append(
                    CheckItem(
                        "exec_gate_auth",
                        "error",
                        f"Execution gate blocked: AUTH_STATUS={auth_status_val!r} does not grant "
                        "full execution authorization.",
                    )
                )
            elif not auth_scope_valid:
                checks.append(
                    CheckItem(
                        "exec_gate_auth_scope",
                        "error",
                        "Execution gate blocked: AUTH_STATUS is 'AUTHORIZED' but post-header "
                        "'AUTH_SCOPE: ...' is missing or placeholder-only.",
                    )
                )
            if not vetoes_clear:
                checks.append(
                    CheckItem(
                        "exec_gate_vetoes",
                        "error",
                        "Execution gate blocked: OPEN_HARD_VETOES is not strictly clear. "
                        "Resolve or escalate before landing.",
                    )
                )

        if exec_ready:
            meta["exec_decision"] = "FORMAT_GATE_PASSED_VERIFY_OUT_OF_BAND"
            checks.append(
                CheckItem(
                    "exec_gate",
                    "ok",
                    "Execution format gate passed (Plan-for-Exec, AUTHORIZED + AUTH_QUOTE + "
                    "AUTH_SCOPE, OPEN_HARD_VETOES clear, SHA-256 turns verified). "
                    "Do NOT auto-dispatch without verifying human auth provenance and scope out-of-band.",
                )
            )

    checks.append(
        CheckItem(
            "verification_scope",
            "info",
            "Boundaries: Turn SHA-256 verifies turns[] only (not synthesis); distinct role labels "
            "do not prove independent model sessions; AUTH_QUOTE authorship is not proven by script.",
        )
    )

    meta["layers"] = {
        "record_valid": record_valid,
        "seal_valid": seal_valid,
        "exec_ready": exec_ready,
    }

    has_error = any(c.status == "error" for c in checks)
    ok = (not has_error) and ((not require_exec_ready) or exec_ready)
    return GuardReport(command="check-thread", ok=ok, checks=checks, metadata=meta)


def _print_report(report: GuardReport, as_json: bool) -> None:
    if as_json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
        return
    status_word = "PASS" if report.ok else "FAIL"
    print(f"=== multi-model-debate {report.command}: {status_word} ===")
    layers = report.metadata.get("layers")
    if isinstance(layers, dict):
        rv = str(layers.get("record_valid")).lower()
        sv_raw = layers.get("seal_valid")
        sv = "n/a" if sv_raw is None else str(sv_raw).lower()
        er = str(layers.get("exec_ready")).lower()
        print(f"Layers: RECORD_VALID={rv} | SEAL_VALID={sv} | EXEC_READY={er}")
    for item in report.checks:
        tag = item.status.upper().ljust(5)
        print(f"[{tag}] {item.name}: {item.detail}")


def main(argv: list[str] | None = None) -> int:
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        prog="debate_guard.py",
        description="Preflight and seal-integrity validator for multi-model-debate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser(
        "preflight",
        help="Check UTF-8 env, state dir isolation, and CLI tools (read-only by default).",
    )
    p_pre.add_argument(
        "--state-dir",
        default=None,
        help="Explicit debate-hall state directory to inspect.",
    )
    p_pre.add_argument(
        "--check-writable",
        action="store_true",
        help="Opt into a temporary-file write probe inside the state directory.",
    )
    p_pre.add_argument(
        "--strict", action="store_true", help="Treat warnings as failures (exit 1)."
    )
    p_pre.add_argument(
        "--json", action="store_true", help="Output structured JSON report."
    )

    p_chk = sub.add_parser(
        "check-thread", help="Validate a debate-hall JSON thread file."
    )
    p_chk.add_argument(
        "thread_file", type=Path, help="Path to a debate-hall thread .json file."
    )
    p_chk.add_argument(
        "--require-exec-ready",
        action="store_true",
        help=(
            "Fail unless all strict execution-gate checks pass (Plan-for-Exec, sealed "
            "synthesis, SHA-256 verified turns, AUTHORIZED + AUTH_QUOTE + AUTH_SCOPE, "
            "zero open hard vetoes). SCOPED_EXEC always exits non-zero."
        ),
    )
    p_chk.add_argument(
        "--allow-legacy",
        action="store_true",
        help=(
            "Diagnostic-only parser for pre-v1.1 Markdown-formatted threads. "
            "Can NEVER be combined with --require-exec-ready."
        ),
    )
    p_chk.add_argument(
        "--json", action="store_true", help="Output structured JSON report."
    )

    args = parser.parse_args(argv)
    if args.command == "preflight":
        report = run_preflight(
            state_dir_arg=args.state_dir,
            strict=args.strict,
            check_writable=args.check_writable,
        )
        _print_report(report, as_json=args.json)
        return 0 if report.ok else 1

    if args.command == "check-thread":
        report = check_thread(
            args.thread_file,
            require_exec_ready=args.require_exec_ready,
            allow_legacy=args.allow_legacy,
        )
        _print_report(report, as_json=args.json)
        return 0 if report.ok else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
