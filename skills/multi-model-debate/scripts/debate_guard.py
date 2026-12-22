#!/usr/bin/env python3
"""Zero-dependency preflight & thread-seal validator for multi-model-debate.

Subcommands:
  preflight     Verify UTF-8 console/env readiness, state directory hygiene, and CLI tools.
  check-thread  Validate a debate-hall JSON thread for hash continuity, mode discipline,
                and mandatory seal integrity fields (AUTH_STATUS, OPEN_HARD_VETOES).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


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
    status: str  # "ok" | "warn" | "error"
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


def run_preflight(
    state_dir_arg: str | None = None, strict: bool = False
) -> GuardReport:
    """Check runtime encoding, externalized state directory, and optional CLI binaries."""
    checks: list[CheckItem] = []
    meta: dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
    }

    # 1. Python UTF-8 readiness (critical on Windows non-UTF-8 locales)
    utf8_mode = bool(getattr(sys.flags, "utf8_mode", 0))
    py_utf8_env = os.environ.get("PYTHONUTF8", "")
    py_io_env = os.environ.get("PYTHONIOENCODING", "")
    if sys.platform.startswith("win"):
        if utf8_mode or py_utf8_env == "1":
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
            checks.append(
                CheckItem(
                    name="utf8_env",
                    status="warn",
                    detail=(
                        "Windows detected without PYTHONUTF8=1. Set PYTHONUTF8=1 and "
                        "PYTHONIOENCODING=utf-8 in MCP server env blocks to avoid GBK crashes."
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

            try:
                with tempfile.NamedTemporaryFile(
                    dir=state_path, prefix=".guard-", delete=True
                ) as tmp:
                    tmp.write(b"ok")
                checks.append(
                    CheckItem(
                        name="state_dir_writable",
                        status="ok",
                        detail=f"State directory is writable: {state_path}",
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


_AUTH_RE = re.compile(r"AUTH_STATUS\s*[:=：]\s*(.+)", re.IGNORECASE)
_VETO_RE = re.compile(r"OPEN_HARD_VETOES\s*[:=：]\s*(.+)", re.IGNORECASE)
_RESEARCH_RE = re.compile(
    r"(?:RESEARCH_VERIFICATION_STATUS|RESEARCH_TASKS?|调研验证(?:任务)?状态)\s*[:=：]\s*(.+)",
    re.IGNORECASE,
)

_CLEAR_VETO_TOKENS = {"none", "0", "no", "null", "n/a", "无", "零", "清零"}


def _is_veto_field_clear(raw_value: str) -> bool:
    """Return True if OPEN_HARD_VETOES indicates zero open hard vetoes."""
    cleaned = raw_value.strip().strip("`*_")
    # Take the leading token before any parenthetical note, comma, or semicolon
    lead = re.split(r"[\s(\[（,;，；|]+", cleaned, maxsplit=1)[0].strip().lower()
    return lead in _CLEAR_VETO_TOKENS


def _is_auth_authorized(raw_value: str) -> bool:
    """Return True only if AUTH_STATUS explicitly grants landing/execution authorization."""
    lower = raw_value.strip().lower()
    # Explicitly negative markers always take precedence
    negative_markers = (
        "unauth",
        "not auth",
        "review_only",
        "review-only",
        "audit_only",
        "audit-only",
        "awaiting",
        "未授权",
        "只评审",
        "未批准",
    )
    if any(marker in lower for marker in negative_markers):
        return False
    positive_markers = ("authorized", "exec_authorized", "已授权", "已批准")
    return any(marker in lower for marker in positive_markers)


def check_thread(thread_path: Path, require_exec_ready: bool = False) -> GuardReport:
    """Validate a debate-hall JSON thread against protocol invariants."""
    checks: list[CheckItem] = []
    meta: dict[str, Any] = {"thread_file": str(thread_path)}

    if not thread_path.is_file():
        return GuardReport(
            command="check-thread",
            ok=False,
            checks=[
                CheckItem(
                    "file_exists", "error", f"Thread file not found: {thread_path}"
                )
            ],
            metadata=meta,
        )

    try:
        data = json.loads(thread_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return GuardReport(
            command="check-thread",
            ok=False,
            checks=[
                CheckItem("json_parse", "error", f"Failed to parse thread JSON: {exc}")
            ],
            metadata=meta,
        )

    if not isinstance(data, dict):
        return GuardReport(
            command="check-thread",
            ok=False,
            checks=[
                CheckItem("json_shape", "error", "Thread JSON root must be an object.")
            ],
            metadata=meta,
        )

    thread_id = str(data.get("thread_id", "")).strip()
    topic = str(data.get("topic", "")).strip()
    mode = str(data.get("mode", "")).strip().lower()
    status = str(data.get("status", "")).strip().lower()
    turns = data.get("turns")
    synthesis = data.get("synthesis")

    meta.update(
        {
            "thread_id": thread_id,
            "mode": mode,
            "status": status,
            "turn_count": len(turns) if isinstance(turns, list) else 0,
        }
    )

    if not thread_id or not topic:
        checks.append(
            CheckItem(
                "metadata",
                "error",
                "Missing required non-empty 'thread_id' or 'topic'.",
            )
        )
    else:
        checks.append(
            CheckItem(
                "metadata", "ok", f"Thread '{thread_id}' (mode={mode}, status={status})"
            )
        )

    if not isinstance(turns, list):
        checks.append(CheckItem("turns_list", "error", "'turns' must be a list."))
        turns = []
    else:
        checks.append(CheckItem("turns_list", "ok", f"{len(turns)} turn(s) recorded."))

    # Hash chain verification (when hashes are present)
    prev_hash: str | None = None
    hash_errors: list[str] = []
    roles_seen: set[str] = set()
    for idx, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict):
            hash_errors.append(f"Turn {idx} is not a JSON object.")
            continue
        role = str(turn.get("role", "")).strip()
        if role:
            roles_seen.add(role)
        content = str(turn.get("content", "")).strip()
        if not content:
            hash_errors.append(f"Turn {idx} ({role or 'unknown'}) has empty content.")
        t_hash = turn.get("hash")
        t_prev = turn.get("previous_hash")
        if (
            idx > 1
            and prev_hash is not None
            and t_prev is not None
            and t_prev != prev_hash
        ):
            hash_errors.append(
                f"Turn {idx} previous_hash mismatch: expected {prev_hash[:12]}..., got {str(t_prev)[:12]}..."
            )
        if isinstance(t_hash, str) and t_hash:
            prev_hash = t_hash

    if hash_errors:
        checks.append(CheckItem("turn_integrity", "error", "; ".join(hash_errors)))
    else:
        checks.append(
            CheckItem(
                "turn_integrity", "ok", "All turns non-empty with intact hash chain."
            )
        )

    # Mode discipline check: fixed 3-party mode should involve Door when >= 3 turns exist
    if mode == "fixed" and len(turns) >= 3 and "Door" not in roles_seen:
        checks.append(
            CheckItem(
                "mode_discipline",
                "warn",
                "mode='fixed' used without any 'Door' turn across 3+ turns; use mode='mediated' for 2 parties.",
            )
        )
    elif mode in {"mediated", "fixed"}:
        checks.append(
            CheckItem(
                "mode_discipline",
                "ok",
                f"Mode '{mode}' consistent with observed roles: {sorted(roles_seen)}",
            )
        )
    else:
        checks.append(
            CheckItem("mode_discipline", "warn", f"Unrecognized debate mode: {mode!r}")
        )

    # Seal & authorization integrity
    is_sealed = status == "synthesis" or (
        isinstance(synthesis, str) and bool(synthesis.strip())
    )
    if not is_sealed:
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
    else:
        synth_text = str(synthesis or "")
        auth_match = _AUTH_RE.search(synth_text)
        veto_match = _VETO_RE.search(synth_text)
        research_match = _RESEARCH_RE.search(synth_text)

        if not auth_match:
            checks.append(
                CheckItem(
                    "seal_auth_status",
                    "error",
                    "Sealed synthesis is missing mandatory 'AUTH_STATUS: ...' field.",
                )
            )
            auth_ok_for_exec = False
        else:
            auth_val = auth_match.group(1).strip()
            auth_ok_for_exec = _is_auth_authorized(auth_val)
            meta["auth_status"] = auth_val
            checks.append(
                CheckItem(
                    "seal_auth_status",
                    "ok",
                    f"AUTH_STATUS present ({auth_val!r}; exec_authorized={auth_ok_for_exec}).",
                )
            )

        if not veto_match:
            checks.append(
                CheckItem(
                    "seal_open_hard_vetoes",
                    "error",
                    "Sealed synthesis is missing mandatory 'OPEN_HARD_VETOES: ...' field.",
                )
            )
            vetoes_clear = False
        else:
            veto_val = veto_match.group(1).strip()
            vetoes_clear = _is_veto_field_clear(veto_val)
            meta["open_hard_vetoes"] = veto_val
            checks.append(
                CheckItem(
                    "seal_open_hard_vetoes",
                    "ok",
                    f"OPEN_HARD_VETOES present ({veto_val!r}; clear={vetoes_clear}).",
                )
            )

        if research_match:
            meta["research_verification_status"] = research_match.group(1).strip()
            checks.append(
                CheckItem(
                    "seal_research_status",
                    "ok",
                    f"Research verification status recorded ({meta['research_verification_status']!r}).",
                )
            )
        else:
            checks.append(
                CheckItem(
                    "seal_research_status",
                    "warn",
                    "Optional/recommended 'RESEARCH_VERIFICATION_STATUS: ...' field not found in synthesis.",
                )
            )

        if require_exec_ready:
            if not auth_ok_for_exec:
                checks.append(
                    CheckItem(
                        "exec_gate_auth",
                        "error",
                        "Execution gate blocked: AUTH_STATUS does not grant landing authorization.",
                    )
                )
            if not vetoes_clear:
                checks.append(
                    CheckItem(
                        "exec_gate_vetoes",
                        "error",
                        "Execution gate blocked: OPEN_HARD_VETOES is non-empty. Resolve or escalate before landing.",
                    )
                )
            if auth_ok_for_exec and vetoes_clear:
                checks.append(
                    CheckItem(
                        "exec_gate",
                        "ok",
                        "Execution gate passed: explicitly authorized with zero open hard vetoes.",
                    )
                )

    ok = not any(c.status == "error" for c in checks)
    return GuardReport(command="check-thread", ok=ok, checks=checks, metadata=meta)


def _print_report(report: GuardReport, as_json: bool) -> None:
    if as_json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
        return
    status_word = "PASS" if report.ok else "FAIL"
    print(f"=== multi-model-debate {report.command}: {status_word} ===")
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
        "preflight", help="Check UTF-8 env, state dir isolation, and CLI tools."
    )
    p_pre.add_argument(
        "--state-dir",
        default=None,
        help="Explicit debate-hall state directory to inspect.",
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
        help="Fail unless sealed with explicit landing authorization and zero open hard vetoes.",
    )
    p_chk.add_argument(
        "--json", action="store_true", help="Output structured JSON report."
    )

    args = parser.parse_args(argv)
    if args.command == "preflight":
        report = run_preflight(state_dir_arg=args.state_dir, strict=args.strict)
        _print_report(report, as_json=args.json)
        return 0 if report.ok else 1

    if args.command == "check-thread":
        report = check_thread(
            args.thread_file, require_exec_ready=args.require_exec_ready
        )
        _print_report(report, as_json=args.json)
        return 0 if report.ok else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
