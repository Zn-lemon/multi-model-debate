"""Unit, installer, privacy-redaction, and cross-version security regression tests."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


debate_guard = _load_module(
    "debate_guard",
    REPO_ROOT / "skills" / "multi-model-debate" / "scripts" / "debate_guard.py",
)
privacy_audit = _load_module(
    "privacy_audit",
    REPO_ROOT / "scripts" / "privacy_audit.py",
)


def _make_hashed_turns(
    specs: list[tuple[str, str]],
    include_model: bool = True,
) -> list[dict[str, Any]]:
    """Build turns with real upstream-compatible SHA-256 hash chaining."""
    turns: list[dict[str, Any]] = []
    prev_hash: str | None = None
    for idx, (role, content) in enumerate(specs, start=1):
        ts = f"2026-12-22T08:00:0{idx}.123456Z"
        h = debate_guard.calculate_turn_hash(role, content, ts, prev_hash)
        assert h is not None
        turn: dict[str, Any] = {
            "role": role,
            "content": content,
            "timestamp": ts,
            "previous_hash": prev_hash,
            "hash": h,
        }
        if include_model:
            turn["model"] = f"vendor-{idx}-flagship (high)"
        turns.append(turn)
        prev_hash = h
    return turns


def _write_thread(tmp_dir: str, name: str, data: dict[str, Any]) -> Path:
    path = Path(tmp_dir) / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _find_posix_sh() -> str | None:
    sh = shutil.which("sh")
    if sh:
        return sh
    git_bin = shutil.which("git")
    if git_bin:
        git_root = Path(git_bin).resolve().parent.parent
        for rel in ("bin/sh.exe", "usr/bin/sh.exe"):
            candidate = git_root / rel
            if candidate.is_file():
                return str(candidate)
    return None


def _to_posix_path(path: Path) -> str:
    text = path.resolve().as_posix()
    if sys.platform.startswith("win") and len(text) >= 2 and text[1] == ":":
        return f"/{text[0].lower()}{text[2:]}"
    return text


class DebateGuardTests(unittest.TestCase):
    def test_preflight_default_is_read_only_and_check_writable_is_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(
                debate_guard.tempfile,
                "NamedTemporaryFile",
                side_effect=AssertionError("preflight must not write by default"),
            ):
                report = debate_guard.run_preflight(state_dir_arg=tmp, strict=False)
            self.assertTrue(report.ok)
            self.assertTrue(report.metadata["read_only"])
            names = {c.name: c.status for c in report.checks}
            self.assertEqual(names["state_dir_writable"], "info")
            self.assertEqual(names["state_dir_git_isolation"], "ok")
            self.assertEqual(list(Path(tmp).iterdir()), [])

            # Explicit write probe opt-in
            report_w = debate_guard.run_preflight(
                state_dir_arg=tmp, strict=False, check_writable=True
            )
            self.assertTrue(report_w.ok)
            self.assertFalse(report_w.metadata["read_only"])
            names_w = {c.name: c.status for c in report_w.checks}
            self.assertEqual(names_w["state_dir_writable"], "ok")

    def test_preflight_warns_when_inside_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            state_dir = root / "state"
            state_dir.mkdir()
            report = debate_guard.run_preflight(
                state_dir_arg=str(state_dir), strict=True
            )
            self.assertFalse(report.ok)
            names = {c.name: c.status for c in report.checks}
            self.assertEqual(names["state_dir_git_isolation"], "warn")

    def test_preflight_missing_state_dir_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does-not-exist"
            report = debate_guard.run_preflight(state_dir_arg=str(missing))
            self.assertFalse(report.ok)

    def test_preflight_windows_checks_both_utf8_env_vars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(debate_guard.sys, "platform", "win32"),
                mock.patch.object(debate_guard.shutil, "which", return_value=None),
                mock.patch.dict(
                    os.environ,
                    {"PYTHONUTF8": "1", "PYTHONIOENCODING": ""},
                    clear=False,
                ),
            ):
                rep_missing_io = debate_guard.run_preflight(state_dir_arg=tmp)
            statuses = {c.name: c.status for c in rep_missing_io.checks}
            self.assertEqual(statuses["utf8_env"], "warn")

            with (
                mock.patch.object(debate_guard.sys, "platform", "win32"),
                mock.patch.object(debate_guard.shutil, "which", return_value=None),
                mock.patch.dict(
                    os.environ,
                    {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
                    clear=False,
                ),
            ):
                rep_ok = debate_guard.run_preflight(state_dir_arg=tmp)
            statuses_ok = {c.name: c.status for c in rep_ok.checks}
            self.assertEqual(statuses_ok["utf8_env"], "ok")

    def test_check_thread_review_only_seal_and_three_layers(self) -> None:
        thread = {
            "thread_id": "2026-12-22-sample-review",
            "topic": "Review-Only: sample architecture audit",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "Proposal"), ("Wall", "Refutation")]),
            "synthesis": (
                "AUTH_STATUS: REVIEW_ONLY\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: 1 throwaway check cleaned up\n"
                "\n"
                "Converged cleanly.\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_thread(tmp, "thread.json", thread)

            rep_record = debate_guard.check_thread(p, require_exec_ready=False)
            self.assertTrue(rep_record.ok)
            self.assertEqual(
                rep_record.metadata["layers"],
                {"record_valid": True, "seal_valid": True, "exec_ready": False},
            )

            rep_exec = debate_guard.check_thread(p, require_exec_ready=True)
            self.assertFalse(rep_exec.ok)
            self.assertFalse(rep_exec.metadata["layers"]["exec_ready"])

    def test_check_thread_exec_ready_valid_and_open_veto_blocks(self) -> None:
        base: dict[str, Any] = {
            "thread_id": "2026-12-22-plan-exec",
            "topic": "Plan-for-Exec: core refactor",
            "mode": "fixed",
            "status": "synthesis",
            "turns": _make_hashed_turns(
                [("Wind", "Plan"), ("Wall", "Critique"), ("Door", "Ruling")]
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Valid canonical AUTHORIZED + AUTH_QUOTE + AUTH_SCOPE + NONE vetoes -> PASS
            t_ok = dict(base)
            t_ok["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "start landing"\n'
                "AUTH_SCOPE: core refactor module only\n"
                "\n"
                "Summary.\n"
            )
            p_ok = _write_thread(tmp, "ok.json", t_ok)
            rep_ok = debate_guard.check_thread(p_ok, require_exec_ready=True)
            self.assertTrue(rep_ok.ok, msg=f"Unexpected failures: {rep_ok.checks}")
            self.assertEqual(
                rep_ok.metadata["layers"],
                {"record_valid": True, "seal_valid": True, "exec_ready": True},
            )
            self.assertEqual(
                rep_ok.metadata["verification_boundaries"],
                {
                    "turn_hash_chain_covers_synthesis": False,
                    "role_independence_verified": False,
                    "human_auth_provenance_verified": False,
                    "auto_dispatch_allowed": False,
                },
            )

            # 2. Authorized + open veto -> record PASS, exec FAIL
            t_veto = dict(base)
            t_veto["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: VETO-1 (schema migration loss)\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "start landing"\n'
                "AUTH_SCOPE: core refactor module only\n"
                "\n"
                "Summary.\n"
            )
            p_veto = _write_thread(tmp, "veto.json", t_veto)
            self.assertTrue(
                debate_guard.check_thread(p_veto, require_exec_ready=False).ok
            )
            self.assertFalse(
                debate_guard.check_thread(p_veto, require_exec_ready=True).ok
            )

    def test_check_thread_blocks_all_v1_false_allow_vectors(self) -> None:
        valid_synth = (
            "AUTH_STATUS: AUTHORIZED\n"
            "OPEN_HARD_VETOES: NONE\n"
            "RESEARCH_VERIFICATION_STATUS: NONE\n"
            'AUTH_QUOTE: "start landing"\n'
            "AUTH_SCOPE: module A\n"
            "\n"
            "Summary.\n"
        )

        def _valid_base() -> dict[str, Any]:
            return {
                "thread_id": "2026-12-22-v1-regression",
                "topic": "Plan-for-Exec: harden validator",
                "mode": "mediated",
                "status": "synthesis",
                "turns": _make_hashed_turns(
                    [("Wind", "Plan A"), ("Wall", "Critique B")]
                ),
                "synthesis": valid_synth,
            }

        with tempfile.TemporaryDirectory() as tmp:
            # Verify baseline passes first
            base_path = _write_thread(tmp, "base.json", _valid_base())
            self.assertTrue(
                debate_guard.check_thread(base_path, require_exec_ready=True).ok
            )

            # Cases that MUST fail --require-exec-ready (and some fail normal check too)
            cases: list[tuple[str, dict[str, Any], bool]] = []

            # 1. Review-Only topic
            t = _valid_base()
            t["topic"] = "Review-Only: audit only"
            cases.append(("review_only_topic", t, True))

            # 2. Unspecified topic (missing Plan-for-Exec prefix)
            t = _valid_base()
            t["topic"] = "General architecture discussion"
            cases.append(("unspecified_topic", t, True))

            # 3. Contradictory Plan-for-Exec (Review-Only) prefix
            t = _valid_base()
            t["topic"] = "Plan-for-Exec (Review-Only): sneaky"
            cases.append(("contradictory_topic_prefix", t, True))

            # 4. Non-terminal status="active" with non-empty synthesis
            t = _valid_base()
            t["status"] = "active"
            cases.append(("active_with_synthesis", t, False))

            # 5. Abnormal terminal statuses
            for ab_status in ("force_closed", "stalemate", "exhaustion"):
                t = _valid_base()
                t["status"] = ab_status
                cases.append((f"abnormal_status_{ab_status}", t, True))

            # 6. Empty turns list
            t = _valid_base()
            t["turns"] = []
            cases.append(("empty_turns", t, False))

            # 7. Single turn / single role
            t = _valid_base()
            t["turns"] = _make_hashed_turns([("Wind", "Solo")])
            cases.append(("single_turn", t, True))

            t = _valid_base()
            t["turns"] = _make_hashed_turns([("Wind", "T1"), ("Wind", "T2")])
            cases.append(("single_distinct_role", t, True))

            t = _valid_base()
            t["turns"] = _make_hashed_turns([("Wind", "T1"), ("wind", "T2")])
            cases.append(("case_only_same_role", t, True))

            # 8. Fixed mode without Door
            t = _valid_base()
            t["mode"] = "fixed"
            t["turns"] = _make_hashed_turns(
                [("Wind", "T1"), ("Wall", "T2"), ("Wind", "T3")]
            )
            cases.append(("fixed_without_door", t, True))

            # 9. Tampered turn content without updating hash
            t = _valid_base()
            t["turns"][0]["content"] = "Tampered content"
            cases.append(("tampered_turn_content", t, False))

            # 10. Redacted turn -> unverifiable (never exec-ready)
            t = _valid_base()
            t["turns"][1]["content"] = "[REDACTED: sensitive token removed]"
            cases.append(("redacted_turn_unverifiable", t, True))

            # 11. Missing timestamp -> unverifiable (never exec-ready)
            t = _valid_base()
            del t["turns"][0]["timestamp"]
            cases.append(("missing_timestamp_unverifiable", t, True))

            # 12. Turn 1 non-empty previous_hash
            t = _valid_base()
            t["turns"][0]["previous_hash"] = "unexpected-prev"
            cases.append(("turn1_nonempty_prev_hash", t, False))

            # 13. Turn 2 missing previous_hash
            t = _valid_base()
            t["turns"][1]["previous_hash"] = None
            cases.append(("turn2_missing_prev_hash", t, False))

            # 14. Empty turn hash
            t = _valid_base()
            t["turns"][1]["hash"] = ""
            cases.append(("empty_turn_hash", t, False))

            # 15-19. Invalid AUTH_STATUS values & inline quotes
            for label, bad_auth in (
                ("partial_authorized", "PARTIAL_AUTHORIZED"),
                ("not_yet_authorized", "NOT YET AUTHORIZED"),
                ("banana_auth", "banana"),
                ("inline_quote_authorized", 'AUTHORIZED (quote: "start landing")'),
                (
                    "inline_quote_scoped_exec",
                    'SCOPED_EXEC (quote: "authorized for docs only")',
                ),
            ):
                t = _valid_base()
                t["synthesis"] = valid_synth.replace(
                    "AUTH_STATUS: AUTHORIZED", f"AUTH_STATUS: {bad_auth}", 1
                )
                cases.append((label, t, False))

            # 20. Prepended example line before header
            t = _valid_base()
            t["synthesis"] = "Example AUTH_STATUS: AUTHORIZED\n" + valid_synth
            cases.append(("prepended_example_line", t, False))

            # 21. Appended conflicting OPEN_HARD_VETOES lines (plain & Markdown)
            t = _valid_base()
            t["synthesis"] = valid_synth + "\nOPEN_HARD_VETOES: V1\n"
            cases.append(("appended_plain_veto_line", t, False))

            t = _valid_base()
            t["synthesis"] = valid_synth + "\n- **OPEN_HARD_VETOES**: V1\n"
            cases.append(("appended_markdown_veto_line", t, False))

            # 22. Missing RESEARCH_VERIFICATION_STATUS
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                'AUTH_QUOTE: "start landing"\n'
                "AUTH_SCOPE: module A\n"
            )
            cases.append(("missing_research_status", t, False))

            # 23. Cross-line value after colon
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES:\n"
                "NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "start landing"\n'
                "AUTH_SCOPE: module A\n"
            )
            cases.append(("cross_line_veto_value", t, False))

            # 24. Smuggled open veto after NONE
            for label, bad_veto in (
                ("smuggled_paren_veto", "NONE (except V1 still open)"),
                ("smuggled_semicolon_veto", "NONE; V1 unresolved"),
            ):
                t = _valid_base()
                t["synthesis"] = valid_synth.replace(
                    "OPEN_HARD_VETOES: NONE", f"OPEN_HARD_VETOES: {bad_veto}", 1
                )
                cases.append((label, t, True))

            # 25. Missing or placeholder AUTH_QUOTE on AUTHORIZED
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                "AUTH_SCOPE: module A\n"
            )
            cases.append(("missing_auth_quote", t, False))

            t = _valid_base()
            t["synthesis"] = valid_synth.replace(
                'AUTH_QUOTE: "start landing"', 'AUTH_QUOTE: "NONE"', 1
            )
            cases.append(("placeholder_auth_quote", t, False))

            # 26. Missing AUTH_SCOPE on AUTHORIZED
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "start landing"\n'
            )
            cases.append(("missing_auth_scope", t, True))

            # 27. Null / non-string metadata fields (must not coerce None -> "None")
            t = _valid_base()
            t["thread_id"] = None
            cases.append(("null_thread_id", t, False))

            t = _valid_base()
            t["topic"] = None
            cases.append(("null_topic", t, False))

            # 28. Non-string synthesis on active thread
            t = _valid_base()
            t["status"] = "active"
            t["synthesis"] = ["smuggled", "list"]
            cases.append(("active_nonstring_synthesis", t, False))

            # 29. Numbered / Chinese / parenthesized / invisible-prefixed body directives
            for label, body_line in (
                ("body_numbered_veto", "1. OPEN_HARD_VETOES: V1"),
                ("body_cn_paren_veto", "二、OPEN_HARD_VETOES（未决硬否决）：V1"),
                ("body_paren_veto", "OPEN_HARD_VETOES (remaining): V1"),
                ("body_zwsp_veto", "\u200bOPEN_HARD_VETOES: V1"),
                ("body_u2028_veto", "Prose before separator\u2028OPEN_HARD_VETOES: V1"),
            ):
                t = _valid_base()
                t["synthesis"] = valid_synth + f"\n{body_line}\n"
                cases.append((label, t, False))

            # 30. Zero-width invisible chars in AUTH_QUOTE and AUTH_SCOPE
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "\u200b"\n'
                "AUTH_SCOPE: \u200b\n"
            )
            cases.append(("zwsp_quote_and_scope", t, False))

            # 31. Unfilled placeholder RESEARCH_VERIFICATION_STATUS
            for label, bad_res in (
                ("placeholder_research_angle", "<summary of throwaway checks>"),
                ("placeholder_research_tbd", "TBD"),
            ):
                t = _valid_base()
                t["synthesis"] = valid_synth.replace(
                    "RESEARCH_VERIFICATION_STATUS: NONE",
                    f"RESEARCH_VERIFICATION_STATUS: {bad_res}",
                    1,
                )
                cases.append((label, t, False))

            # 32. Contradictory Plan-for-Exec followed immediately by Review-Only tag
            for label, bad_topic in (
                (
                    "contradictory_plan_colon_review",
                    "Plan-for-Exec: Review-Only: audit",
                ),
                (
                    "contradictory_plan_bracket_review",
                    "[Plan-for-Exec] [Review-Only] audit",
                ),
            ):
                t = _valid_base()
                t["topic"] = bad_topic
                cases.append((label, t, True))

            # 33. mode="fixed" missing Wall or Wind
            t = _valid_base()
            t["mode"] = "fixed"
            t["turns"] = _make_hashed_turns(
                [("Wind", "T1"), ("Door", "T2"), ("Door", "T3")]
            )
            cases.append(("fixed_without_wall", t, True))

            t = _valid_base()
            t["mode"] = "fixed"
            t["turns"] = _make_hashed_turns(
                [("Wall", "T1"), ("Door", "T2"), ("Door", "T3")]
            )
            cases.append(("fixed_without_wind", t, True))

            # 34. Classic CR-only terminal spoofing header
            t = _valid_base()
            t["synthesis"] = (
                "AUTH_STATUS: AUTHORIZED\r"
                "OPEN_HARD_VETOES: NONE\r"
                "RESEARCH_VERIFICATION_STATUS: NONE\r"
                'AUTH_QUOTE: "start landing"\r'
                "AUTH_SCOPE: module A\r"
            )
            cases.append(("cr_only_spoofing_header", t, False))

            # 35. Redacted turn with malformed (non-SHA256) hash must FAIL, not be unverifiable
            t = _valid_base()
            t["turns"][1]["content"] = "[REDACTED: token]"
            t["turns"][1]["hash"] = "not-a-valid-sha256-digest"
            cases.append(("redacted_turn_malformed_hash", t, False))

            for name, payload, expected_normal_ok in cases:
                with self.subTest(case=name):
                    path = _write_thread(tmp, f"{name}.json", payload)
                    rep_exec = debate_guard.check_thread(path, require_exec_ready=True)
                    self.assertFalse(
                        rep_exec.ok,
                        msg=f"Case {name!r} MUST fail --require-exec-ready",
                    )
                    self.assertFalse(rep_exec.metadata["layers"]["exec_ready"])

                    rep_norm = debate_guard.check_thread(path, require_exec_ready=False)
                    self.assertEqual(
                        rep_norm.ok,
                        expected_normal_ok,
                        msg=f"Case {name!r} normal ok={rep_norm.ok}, checks={rep_norm.checks}",
                    )
                    if name in (
                        "redacted_turn_unverifiable",
                        "missing_timestamp_unverifiable",
                    ):
                        self.assertEqual(
                            rep_norm.metadata["turn_hash_verification"], "unverifiable"
                        )
                    if name == "redacted_turn_malformed_hash":
                        self.assertEqual(
                            rep_norm.metadata["turn_hash_verification"], "failed"
                        )

    def test_duplicate_json_keys_and_layer_invariance_and_py310_timestamps(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Duplicate JSON keys MUST be rejected
            dup_path = Path(tmp) / "dup.json"
            dup_path.write_text(
                '{"thread_id": "2026-12-22-dup", "topic": "Plan-for-Exec: x", '
                '"mode": "mediated", "status": "active", "status": "synthesis", '
                '"turns": [], "synthesis": "AUTH_STATUS: AUTHORIZED\\nOPEN_HARD_VETOES: NONE\\nRESEARCH_VERIFICATION_STATUS: NONE\\n"}',
                encoding="utf-8",
            )
            rep_dup = debate_guard.check_thread(dup_path, require_exec_ready=True)
            self.assertFalse(rep_dup.ok)
            self.assertFalse(rep_dup.metadata["layers"]["record_valid"])
            self.assertEqual(
                {c.name: c.status for c in rep_dup.checks}["json_parse"], "error"
            )

            # 2. Layer verdicts (RECORD_VALID / SEAL_VALID / EXEC_READY) are invariant
            #    across --require-exec-ready (e.g. AUTHORIZED missing AUTH_SCOPE)
            t_no_scope = {
                "thread_id": "2026-12-22-invariant",
                "topic": "[Plan-for-Exec] refactor auth",
                "mode": "mediated",
                "status": "synthesis",
                "turns": _make_hashed_turns([("Wind", "P"), ("Wall", "R")]),
                "synthesis": (
                    "AUTH_STATUS: AUTHORIZED\n"
                    "OPEN_HARD_VETOES: NONE\n"
                    "RESEARCH_VERIFICATION_STATUS: NONE\n"
                    'AUTH_QUOTE: "start landing"\n'
                ),
            }
            p_inv = _write_thread(tmp, "inv.json", t_no_scope)
            rep_norm = debate_guard.check_thread(p_inv, require_exec_ready=False)
            rep_exec = debate_guard.check_thread(p_inv, require_exec_ready=True)
            self.assertTrue(rep_norm.ok)
            self.assertFalse(rep_exec.ok)
            self.assertEqual(rep_norm.metadata["topic_mode"], "plan_for_exec")
            self.assertEqual(
                rep_norm.metadata["layers"],
                {"record_valid": True, "seal_valid": True, "exec_ready": False},
            )
            self.assertEqual(rep_norm.metadata["layers"], rep_exec.metadata["layers"])
            self.assertEqual(
                {c.name: c.status for c in rep_exec.checks}["exec_gate_auth_scope"],
                "error",
            )

        # 3. Python 3.10+ consistent ISO-8601 timestamp hashing & date-only rejection
        h1 = debate_guard.calculate_turn_hash(
            "Wind", "hi", "2026-12-22T08:00:01.5Z", None
        )
        h3 = debate_guard.calculate_turn_hash(
            "Wind", "hi", "2026-12-22T08:00:01.500Z", None
        )
        h6 = debate_guard.calculate_turn_hash(
            "Wind", "hi", "2026-12-22T08:00:01.500000Z", None
        )
        self.assertIsNotNone(h1)
        self.assertEqual(h1, h3)
        self.assertEqual(h3, h6)
        self.assertIsNotNone(
            debate_guard.calculate_turn_hash(
                "Wind", "hi", "2026-12-22T16:00:01.123456+08:00", None
            )
        )
        # Date-only string is NOT a timestamp -> unverifiable (None)
        self.assertIsNone(
            debate_guard.calculate_turn_hash("Wind", "hi", "2026-12-22", None)
        )

    def test_plan_for_exec_topic_mentioning_review_only_in_body_is_allowed(
        self,
    ) -> None:
        thread = {
            "thread_id": "2026-12-22-self-ref",
            "topic": "Plan-for-Exec: tighten Review-Only enforcement in validator",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "Plan"), ("Wall", "Review")]),
            "synthesis": (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE.\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "proceed with Stage 1"\n'
                "AUTH_SCOPE: validator script\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_thread(tmp, "self_ref.json", thread)
            rep = debate_guard.check_thread(p, require_exec_ready=True)
            self.assertTrue(rep.ok, msg=f"Unexpected failure: {rep.checks}")
            self.assertEqual(rep.metadata["topic_mode"], "plan_for_exec")

    def test_strict_veto_clear_tokens_with_trailing_period(self) -> None:
        for val in ("NONE", "NONE.", "0", "0项", "无", "无。", "零", "清零"):
            self.assertTrue(debate_guard._is_veto_field_clear_strict(val), msg=val)
        for val in ("NONE (except V1)", "NONE; V1", "VETO-1", "", "NONE.."):
            self.assertFalse(debate_guard._is_veto_field_clear_strict(val), msg=val)

    def test_scoped_exec_fails_closed_and_cross_version_v1_0_rejects(self) -> None:
        scoped_thread = {
            "thread_id": "2026-12-22-scoped-docs",
            "topic": "Plan-for-Exec: docs-only edits",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "Proposal"), ("Wall", "Review")]),
            "synthesis": (
                "AUTH_STATUS: SCOPED_EXEC\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "authorized for docs only"\n'
                "AUTH_SCOPE: README.md and README_CN.md only\n"
                "AUTH_ALLOWED_ACTIONS: edit README documentation wording\n"
                "AUTH_EXCLUDED_ACTIONS: do not touch scripts or push to GitHub\n"
                "\n"
                "# Synthesis\n"
                "Scoped authorization recorded.\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_thread(tmp, "scoped.json", scoped_thread)

            # New validator: valid record & seal, ALWAYS non-zero on --require-exec-ready
            rep_norm = debate_guard.check_thread(p, require_exec_ready=False)
            self.assertTrue(rep_norm.ok)
            self.assertEqual(
                rep_norm.metadata["layers"],
                {"record_valid": True, "seal_valid": True, "exec_ready": False},
            )
            self.assertEqual(
                rep_norm.metadata["exec_decision"], "NEEDS_HUMAN_SCOPE_CHECK"
            )

            rep_exec = debate_guard.check_thread(p, require_exec_ready=True)
            self.assertFalse(rep_exec.ok)
            self.assertFalse(rep_exec.metadata["layers"]["exec_ready"])
            auth_err = [c for c in rep_exec.checks if c.name == "exec_gate_auth"]
            self.assertEqual(len(auth_err), 1)
            self.assertIn("NEEDS_HUMAN_SCOPE_CHECK", auth_err[0].detail)

            # Cross-version regression #1: exact v1.0 matcher logic MUST reject
            v1_auth_re = re.compile(r"AUTH_STATUS\s*[:=：]\s*(.+)", re.IGNORECASE)
            v1_match = v1_auth_re.search(scoped_thread["synthesis"])
            self.assertIsNotNone(v1_match)
            assert v1_match is not None
            v1_val = v1_match.group(1).strip().lower()
            self.assertEqual(v1_val, "scoped_exec")
            self.assertNotIn("authorized", v1_val)

            # Cross-version regression #2: if git history has v1.0 (cf5bf39), run actual old script
            git_bin = shutil.which("git")
            if git_bin:
                proc = subprocess.run(
                    [
                        git_bin,
                        "-C",
                        str(REPO_ROOT),
                        "show",
                        "cf5bf39:skills/multi-model-debate/scripts/debate_guard.py",
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    old_mod_path = Path(tmp) / "debate_guard_v1_0.py"
                    old_mod_path.write_text(proc.stdout, encoding="utf-8")
                    old_guard = _load_module("debate_guard_v1_0_test", old_mod_path)
                    old_rep = old_guard.check_thread(p, require_exec_ready=True)
                    self.assertFalse(
                        old_rep.ok,
                        msg="Actual v1.0 debate_guard.py MUST reject canonical SCOPED_EXEC record!",
                    )

            # Missing AUTH_ALLOWED_ACTIONS on SCOPED_EXEC must fail seal_valid
            bad_scoped = dict(scoped_thread)
            bad_scoped["synthesis"] = (
                "AUTH_STATUS: SCOPED_EXEC\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "authorized for docs only"\n'
                "AUTH_SCOPE: README only\n"
            )
            p_bad = _write_thread(tmp, "scoped_incomplete.json", bad_scoped)
            rep_bad = debate_guard.check_thread(p_bad, require_exec_ready=False)
            self.assertFalse(rep_bad.ok)
            self.assertFalse(rep_bad.metadata["layers"]["seal_valid"])

            # Non-LF Unicode line separator (U+2028) smuggles AUTH_QUOTE onto line 1
            # for v1.0 regex `.` -> new validator MUST reject it outright!
            u2028_scoped = dict(scoped_thread)
            u2028_scoped["synthesis"] = (
                "AUTH_STATUS: SCOPED_EXEC\u2028"
                "OPEN_HARD_VETOES: NONE\u2028"
                "RESEARCH_VERIFICATION_STATUS: NONE\u2028"
                'AUTH_QUOTE: "authorized for docs only"\n'
                "AUTH_SCOPE: README.md\n"
                "AUTH_ALLOWED_ACTIONS: update docs\n"
            )
            p_u2028 = _write_thread(tmp, "scoped_u2028.json", u2028_scoped)
            rep_u2028 = debate_guard.check_thread(p_u2028, require_exec_ready=False)
            self.assertFalse(rep_u2028.ok)
            self.assertFalse(rep_u2028.metadata["layers"]["seal_valid"])

    def test_strict_header_and_details_reject_whitespace_only_values(self) -> None:
        base_turns = _make_hashed_turns([("Wind", "P1"), ("Wall", "R1")])
        cases = [
            (
                "blank_open_hard_vetoes",
                "Review-Only: blank veto field",
                "AUTH_STATUS: REVIEW_ONLY\nOPEN_HARD_VETOES:   \nRESEARCH_VERIFICATION_STATUS: NONE\n\nBody.\n",
            ),
            (
                "blank_auth_status",
                "Review-Only: blank auth status",
                "AUTH_STATUS:   \nOPEN_HARD_VETOES: NONE\nRESEARCH_VERIFICATION_STATUS: NONE\n\nBody.\n",
            ),
            (
                "blank_auth_scope_detail",
                "Plan-for-Exec: blank detail field",
                'AUTH_STATUS: AUTHORIZED\nOPEN_HARD_VETOES: NONE\nRESEARCH_VERIFICATION_STATUS: NONE\nAUTH_QUOTE: "go ahead"\nAUTH_SCOPE:   \n\nBody.\n',
            ),
            (
                "blank_auth_quote_detail",
                "Review-Only: blank quote detail",
                "AUTH_STATUS: REVIEW_ONLY\nOPEN_HARD_VETOES: NONE\nRESEARCH_VERIFICATION_STATUS: NONE\nAUTH_QUOTE:   \n\nBody.\n",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name, topic, synth in cases:
                with self.subTest(case=name):
                    p = _write_thread(
                        tmp,
                        f"{name}.json",
                        {
                            "thread_id": f"2026-12-23-{name}",
                            "topic": topic,
                            "mode": "mediated",
                            "status": "synthesis",
                            "turns": base_turns,
                            "synthesis": synth,
                        },
                    )
                    rep = debate_guard.check_thread(p, require_exec_ready=False)
                    self.assertFalse(rep.ok, msg=f"{name} must fail strict validation")
                    self.assertFalse(
                        rep.metadata["layers"]["seal_valid"],
                        msg=f"{name} must have seal_valid=False",
                    )
                    self.assertFalse(rep.metadata["layers"]["exec_ready"])

    def test_allow_legacy_is_diagnostic_only_and_never_exec_ready(self) -> None:
        legacy_thread = {
            "thread_id": "2026-12-21-legacy-format",
            "topic": "Review-Only: historical markdown seal",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "P1"), ("Wall", "R1")]),
            "synthesis": (
                "# Historical Summary\n"
                "- **AUTH_STATUS**: `REVIEW_ONLY`\n"
                "二、OPEN_HARD_VETOES（未决硬否决）：无。\n"
                "- **RESEARCH_VERIFICATION_STATUS**: NONE\n"
            ),
        }
        modern_auth_thread = {
            "thread_id": "2026-12-22-modern-auth",
            "topic": "Plan-for-Exec: valid modern record",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "P1"), ("Wall", "R1")]),
            "synthesis": (
                "AUTH_STATUS: AUTHORIZED\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "proceed"\n'
                "AUTH_SCOPE: docs\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p_leg = _write_thread(tmp, "legacy.json", legacy_thread)
            p_mod = _write_thread(tmp, "modern.json", modern_auth_thread)

            # Strict mode rejects legacy Markdown formatting
            self.assertFalse(debate_guard.check_thread(p_leg).ok)

            # Diagnostic legacy mode reads it cleanly but NEVER grants exec_ready
            rep_leg = debate_guard.check_thread(p_leg, allow_legacy=True)
            self.assertTrue(
                rep_leg.ok, msg=f"Unexpected legacy errors: {rep_leg.checks}"
            )
            self.assertTrue(rep_leg.metadata["legacy_mode"])
            self.assertFalse(rep_leg.metadata["layers"]["exec_ready"])

            # Combining --allow-legacy with --require-exec-ready ALWAYS fails (even on modern thread)
            rep_combo = debate_guard.check_thread(
                p_mod, require_exec_ready=True, allow_legacy=True
            )
            self.assertFalse(rep_combo.ok)
            self.assertFalse(rep_combo.metadata["layers"]["exec_ready"])
            names = {c.name: c.status for c in rep_combo.checks}
            self.assertEqual(names["legacy_exec_forbidden"], "error")

    def test_check_thread_broken_hash_and_missing_fields_fail(self) -> None:
        thread = {
            "thread_id": "2026-12-22-broken",
            "topic": "Review-Only: broken thread",
            "mode": "mediated",
            "status": "synthesis",
            "turns": [
                {
                    "role": "Wind",
                    "content": "Turn 1",
                    "timestamp": "2026-12-22T08:00:01Z",
                    "previous_hash": None,
                    "hash": "aaa",
                },
                {
                    "role": "Wall",
                    "content": "Turn 2",
                    "timestamp": "2026-12-22T08:00:02Z",
                    "previous_hash": "WRONG",
                    "hash": "bbb",
                },
            ],
            "synthesis": "Missing seal headers.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_thread(tmp, "broken.json", thread)
            rep = debate_guard.check_thread(p)
            self.assertFalse(rep.ok)
            statuses = {c.name: c.status for c in rep.checks}
            self.assertEqual(statuses["turn_integrity"], "error")
            self.assertEqual(statuses["seal_auth_status"], "error")
            self.assertEqual(statuses["seal_open_hard_vetoes"], "error")
            self.assertEqual(statuses["seal_research_status"], "error")

    def test_cli_entrypoints_and_layered_output_formatting(self) -> None:
        script = (
            REPO_ROOT / "skills" / "multi-model-debate" / "scripts" / "debate_guard.py"
        )
        scoped_thread = {
            "thread_id": "2026-12-22-cli-scoped",
            "topic": "Plan-for-Exec: CLI check",
            "mode": "mediated",
            "status": "synthesis",
            "turns": _make_hashed_turns([("Wind", "P"), ("Wall", "R")]),
            "synthesis": (
                "AUTH_STATUS: SCOPED_EXEC\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
                'AUTH_QUOTE: "authorized for docs only"\n'
                "AUTH_SCOPE: README.md\n"
                "AUTH_ALLOWED_ACTIONS: update docs\n"
                "AUTH_EXCLUDED_ACTIONS: do not push\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = _write_thread(tmp, "cli_scoped.json", scoped_thread)

            res_pre = subprocess.run(
                [sys.executable, str(script), "preflight", "--state-dir", tmp],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res_pre.returncode, 0, msg=res_pre.stderr + res_pre.stdout)
            self.assertIn("Skipped write probe", res_pre.stdout)

            res_norm = subprocess.run(
                [sys.executable, str(script), "check-thread", str(p)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(
                res_norm.returncode, 0, msg=res_norm.stderr + res_norm.stdout
            )
            self.assertIn(
                "Layers: RECORD_VALID=true | SEAL_VALID=true | EXEC_READY=false",
                res_norm.stdout,
            )

            res_exec = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "check-thread",
                    str(p),
                    "--require-exec-ready",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(res_exec.returncode, 1)
            payload = json.loads(res_exec.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(
                payload["metadata"]["layers"],
                {"record_valid": True, "seal_valid": True, "exec_ready": False},
            )
            self.assertEqual(
                payload["metadata"]["exec_decision"], "NEEDS_HUMAN_SCOPE_CHECK"
            )


class PrivacyAuditTests(unittest.TestCase):
    def test_repository_itself_is_clean(self) -> None:
        findings = privacy_audit.scan_repository(REPO_ROOT)
        self.assertEqual(
            findings, [], msg=f"Unexpected repo privacy findings: {findings}"
        )

    def test_catches_all_patterns_and_external_extra_patterns_without_self_hit(
        self,
    ) -> None:
        with (
            tempfile.TemporaryDirectory() as scan_tmp,
            tempfile.TemporaryDirectory() as rules_tmp,
        ):
            root = Path(scan_tmp)
            # Keep extra patterns file OUTSIDE the scanned repository
            extra_file = Path(rules_tmp) / "private_rules.txt"
            extra_file.write_text("secret_project_codename\n", encoding="utf-8")

            # Assemble synthetic test strings dynamically so test source never trips audit
            win_back = "C:\\Us" + "ers\\realperson\\secret.txt"
            win_json_escaped = "C:\\\\Us" + "ers\\\\jsonperson\\\\config.json"
            win_fwd_lower = "c:/us" + "ers/loweruser/report.md"
            win_cn = "C:\\Us" + "ers\\张三\\notes.md"
            unix_lower = "/us" + "ers/unixperson/data.csv"
            unix_cn = "/ho" + "me/李四/draft.md"
            alice_real = "C:\\Us" + "ers\\alice_chen\\file.txt"
            bob_real = "/Us" + "ers/bob123/file.txt"
            email_val = "person" + "@" + "private-domain.net"
            bearer_hex_1 = "Bear" + "er " + "0123456789abcdef0123456789abcdef"
            bearer_hex_2 = "Bear" + "er: " + "fedcba9876543210fedcba9876543210"
            bearer_evasion = "Bear" + "er " + "example_real_secret_token_9999"
            sk_key = "sk" + "-proj-" + ("A" * 24)
            gho_key = "gho" + "_" + ("B" * 24)
            aws_sts = "AS" + "IA1234567890ABCDEF"
            win_url_enc = "C:%5CUs" + "ers%5Curlperson%5Csecret.txt"

            # Safe placeholders that MUST NOT trigger false positives
            safe_lines = [
                "C:\\Us" + "ers\\alice\\example.txt",
                "C:\\\\Us" + "ers\\\\alice\\\\example.json",
                "C:%5CUs" + "ers%5Calice%5Cexample.txt",
                "/Us" + "ers/bob/example.txt",
                "C:\\Us" + "ers\\<your-user>\\example.txt",
                "/ho" + "me/your-user/example.txt",
                "https://example.com/us" + "ers/profile",
                "Bear" + "er <YOUR_API_TOKEN>",
                "Bear" + "er your_token_placeholder_123456",
            ]
            (root / "safe.md").write_text(
                "\n".join(safe_lines) + "\n", encoding="utf-8"
            )

            (root / "notes.md").write_text(
                "\n".join(
                    [
                        f"L1: {win_back}",
                        f"L2: {win_fwd_lower}",
                        f"L3: {win_cn}",
                        f"L4: {unix_lower}",
                        f"L5: {unix_cn}",
                        f"L6: {alice_real} and {bob_real}",
                        f"L7: {email_val}",
                        f"L8: {bearer_hex_1} | {bearer_hex_2}",
                        f"L9: {sk_key} {gho_key} {aws_sts}",
                        f"L10: {win_json_escaped}",
                        f"L11: {win_url_enc}",
                        f"L12: {bearer_evasion}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            (root / "CLAUDE.md").write_text("forbidden file\n", encoding="utf-8")
            (root / "pyproject.toml").write_text(
                "license = 'MIT' # comment\n", encoding="utf-8"
            )
            (root / "Cargo.toml").write_text(
                'license = "MIT" # comment\n', encoding="utf-8"
            )
            (root / "leak.md").write_text(
                "Header line\nMentions secret_project_codename here\n",
                encoding="utf-8",
            )

            findings = privacy_audit.scan_repository(
                root, extra_patterns_file=extra_file
            )
            # Zero findings on safe.md
            self.assertEqual([f for f in findings if f.path == "safe.md"], [])

            by_key = {(f.path, f.line, f.rule): f.match_count for f in findings}
            self.assertEqual(by_key[("notes.md", 1, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 2, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 3, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 4, "unix_home_path")], 1)
            self.assertEqual(by_key[("notes.md", 5, "unix_home_path")], 1)
            self.assertEqual(by_key[("notes.md", 6, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 6, "unix_home_path")], 1)
            self.assertEqual(by_key[("notes.md", 7, "email_address")], 1)
            self.assertEqual(by_key[("notes.md", 8, "bearer_token")], 2)
            self.assertEqual(by_key[("notes.md", 9, "secret_token")], 3)
            self.assertEqual(by_key[("notes.md", 10, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 11, "windows_user_path")], 1)
            self.assertEqual(by_key[("notes.md", 12, "bearer_token")], 1)
            self.assertEqual(by_key[("CLAUDE.md", 0, "forbidden_path")], 1)
            self.assertEqual(by_key[("pyproject.toml", 1, "bare_mit_manifest")], 1)
            self.assertEqual(by_key[("Cargo.toml", 1, "bare_mit_manifest")], 1)
            # Assert exact target file & line for external extra_patterns_file
            self.assertEqual(by_key[("leak.md", 2, "extra_pattern_1")], 1)

    def test_unreadable_file_and_symlink_fail_closed_without_path_leak(self) -> None:
        with tempfile.TemporaryDirectory() as outer:
            root = Path(outer) / "private_unreadable_repo"
            root.mkdir()
            locked = root / "secret_locked.txt"
            locked.write_text("clean\n", encoding="utf-8")

            orig_read_bytes = Path.read_bytes

            def _deny_locked(self_path: Path) -> bytes:
                if self_path.name == "secret_locked.txt":
                    raise PermissionError(13, "Permission denied", str(self_path))
                return orig_read_bytes(self_path)

            with mock.patch.object(Path, "read_bytes", _deny_locked):
                for extra_args in ([], ["--json"]):
                    bo, be = io.StringIO(), io.StringIO()
                    with (
                        contextlib.redirect_stdout(bo),
                        contextlib.redirect_stderr(be),
                    ):
                        rc = privacy_audit.main(["--root", str(root), *extra_args])
                    self.assertEqual(rc, 1)
                    combined = bo.getvalue() + be.getvalue()
                    self.assertIn("unreadable_file", combined)
                    self.assertNotIn("private_unreadable_repo", combined)
                    self.assertNotIn("secret_locked.txt", combined)
                    self.assertNotIn("Permission denied", combined)

            # Symlink target must be scanned without dereferencing outside root
            link_file = root / "external_link.txt"
            link_file.write_text("should never be read via symlink\n", encoding="utf-8")
            fake_target = "C:\\Us" + "ers\\symlinkperson\\external_secret.txt"
            orig_is_symlink = Path.is_symlink

            def _fake_is_symlink(self_path: Path) -> bool:
                if self_path.name == "external_link.txt":
                    return True
                return orig_is_symlink(self_path)

            def _forbid_read_symlink(self_path: Path) -> bytes:
                if self_path.name == "external_link.txt":
                    raise AssertionError("Must not dereference symlink file contents")
                return orig_read_bytes(self_path)

            with (
                mock.patch.object(Path, "is_symlink", _fake_is_symlink),
                mock.patch.object(Path, "read_bytes", _forbid_read_symlink),
                mock.patch.object(
                    privacy_audit.os, "readlink", return_value=fake_target
                ),
            ):
                bo, be = io.StringIO(), io.StringIO()
                with (
                    contextlib.redirect_stdout(bo),
                    contextlib.redirect_stderr(be),
                ):
                    rc_link = privacy_audit.main(["--root", str(root), "--json"])
                self.assertEqual(rc_link, 1)
                raw = bo.getvalue()
                data = json.loads(raw)
                rules = [item["rule"] for item in data["findings"]]
                self.assertIn("windows_user_path", rules)
                self.assertNotIn("symlinkperson", raw)
                self.assertNotIn("external_link.txt", raw)

    def test_v2_all_output_channels_redact_values_paths_roots_and_errors(self) -> None:
        with tempfile.TemporaryDirectory() as outer:
            outer_path = Path(outer)
            sensitive_root = outer_path / "private_project_omega"
            sensitive_dir = sensitive_root / "confidential_subdir"
            sensitive_dir.mkdir(parents=True)

            tok1 = "Bear" + "er " + "deadbeef0123456789abcdef01234567"
            tok2 = "sk" + "-" + ("Z" * 28)
            cn_path = "C:\\Us" + "ers\\王五\\secret.docx"
            target_file = sensitive_dir / "secret_design.md"
            target_file.write_text(
                f"Multi-leak line: {tok1} ; {tok2} ; {cn_path}\n",
                encoding="utf-8",
            )
            (sensitive_dir / "CLAUDE.md").write_text("forbidden\n", encoding="utf-8")

            leaks_forbidden_public = [
                "deadbeef0123456789abcdef01234567",
                "Z" * 28,
                "王五",
                "private_project_omega",
                "confidential_subdir",
                "secret_design.md",
                str(sensitive_root),
            ]

            # 1. Default text failure output
            buf_out, buf_err = io.StringIO(), io.StringIO()
            with (
                contextlib.redirect_stdout(buf_out),
                contextlib.redirect_stderr(buf_err),
            ):
                rc_txt = privacy_audit.main(["--root", str(sensitive_root)])
            self.assertEqual(rc_txt, 1)
            out_txt = buf_out.getvalue() + buf_err.getvalue()
            self.assertIn("file:", out_txt)
            self.assertIn("bearer_token", out_txt)
            self.assertIn("secret_token", out_txt)
            self.assertIn("windows_user_path", out_txt)
            for forbidden in leaks_forbidden_public:
                self.assertNotIn(forbidden, out_txt)

            # 2. Default JSON failure output
            buf_out, buf_err = io.StringIO(), io.StringIO()
            with (
                contextlib.redirect_stdout(buf_out),
                contextlib.redirect_stderr(buf_err),
            ):
                rc_json = privacy_audit.main(["--root", str(sensitive_root), "--json"])
            self.assertEqual(rc_json, 1)
            raw_json = buf_out.getvalue()
            parsed = json.loads(raw_json)
            self.assertFalse(parsed["ok"])
            self.assertFalse(parsed["paths_included"])
            self.assertEqual(parsed["count"], 4)
            self.assertTrue(all("path" not in item for item in parsed["findings"]))
            for forbidden in leaks_forbidden_public:
                self.assertNotIn(forbidden, raw_json + buf_err.getvalue())

            # 3. Default text & JSON success outputs omit scan root path
            clean_root = outer_path / "private_clean_workspace"
            clean_root.mkdir()
            (clean_root / "ok.txt").write_text("clean content\n", encoding="utf-8")
            for extra_args in ([], ["--json"]):
                buf_out, buf_err = io.StringIO(), io.StringIO()
                with (
                    contextlib.redirect_stdout(buf_out),
                    contextlib.redirect_stderr(buf_err),
                ):
                    rc_ok = privacy_audit.main(["--root", str(clean_root), *extra_args])
                self.assertEqual(rc_ok, 0)
                combined = buf_out.getvalue() + buf_err.getvalue()
                self.assertNotIn("private_clean_workspace", combined)
                self.assertNotIn(str(clean_root), combined)

            # 4. Error outputs (missing --root & bad regex in --extra-patterns-file) redact sensitive names
            missing_root = outer_path / "private_missing_repo"
            bad_rules = outer_path / "private_blocklist_name.txt"
            bad_rules.write_text("[unclosed_private_codename\n", encoding="utf-8")
            for argv, secrets in (
                (["--root", str(missing_root)], ["private_missing_repo"]),
                (["--root", str(missing_root), "--json"], ["private_missing_repo"]),
                (
                    [
                        "--root",
                        str(clean_root),
                        "--extra-patterns-file",
                        str(bad_rules),
                    ],
                    ["private_blocklist_name", "unclosed_private_codename"],
                ),
                (
                    [
                        "--root",
                        str(clean_root),
                        "--extra-patterns-file",
                        str(bad_rules),
                        "--json",
                    ],
                    ["private_blocklist_name", "unclosed_private_codename"],
                ),
            ):
                buf_out, buf_err = io.StringIO(), io.StringIO()
                with (
                    contextlib.redirect_stdout(buf_out),
                    contextlib.redirect_stderr(buf_err),
                ):
                    rc_err = privacy_audit.main(argv)
                self.assertEqual(rc_err, 2)
                combined = buf_out.getvalue() + buf_err.getvalue()
                for secret in secrets:
                    self.assertNotIn(secret, combined)

            # 5. Explicit --show-paths shows relative path locally, STILL redacts secret values & root
            buf_out, buf_err = io.StringIO(), io.StringIO()
            with (
                contextlib.redirect_stdout(buf_out),
                contextlib.redirect_stderr(buf_err),
            ):
                rc_show = privacy_audit.main(
                    ["--root", str(sensitive_root), "--show-paths", "--json"]
                )
            self.assertEqual(rc_show, 1)
            show_raw = buf_out.getvalue()
            show_data = json.loads(show_raw)
            self.assertTrue(show_data["paths_included"])
            show_paths = {item["path"] for item in show_data["findings"]}
            self.assertIn("confidential_subdir/secret_design.md", show_paths)
            self.assertIn("confidential_subdir/CLAUDE.md", show_paths)
            for secret in (
                "deadbeef0123456789abcdef01234567",
                "Z" * 28,
                "王五",
                "private_project_omega",
            ):
                self.assertNotIn(secret, show_raw)


class InstallerTests(unittest.TestCase):
    def test_install_ps1_dry_run_existing_protection_and_force_reinstall(self) -> None:
        ps_bin = shutil.which("powershell") or shutil.which("pwsh")
        if not ps_bin:
            self.skipTest("PowerShell not available on PATH")

        script = REPO_ROOT / "install.ps1"

        def _run_ps(*extra: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [
                    ps_bin,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script),
                    *extra,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "nested" / "multi-model-debate"

            # 1. Dry-run creates nothing
            res_dry = _run_ps("-Target", "custom", "-CustomPath", str(dest), "-DryRun")
            self.assertEqual(res_dry.returncode, 0, msg=res_dry.stderr + res_dry.stdout)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.parent.exists())

            # 2. Fresh install copies skill payload
            res_fresh = _run_ps("-Target", "custom", "-CustomPath", str(dest))
            self.assertEqual(
                res_fresh.returncode, 0, msg=res_fresh.stderr + res_fresh.stdout
            )
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "debate_guard.py").is_file())

            # 3. Existing destination protection without -Force
            sentinel = dest / "user_sentinel.txt"
            sentinel.write_text("keep-me\n", encoding="utf-8")
            res_prot = _run_ps("-Target", "custom", "-CustomPath", str(dest))
            self.assertEqual(res_prot.returncode, 1)
            self.assertTrue(sentinel.is_file())
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep-me\n")

            # 4. Idempotent reinstall with -Force replaces stale sentinel
            res_force = _run_ps("-Target", "custom", "-CustomPath", str(dest), "-Force")
            self.assertEqual(
                res_force.returncode, 0, msg=res_force.stderr + res_force.stdout
            )
            self.assertFalse(sentinel.exists())
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "debate_guard.py").is_file())

            # 5. Workspace target installs under .agents/skills/multi-model-debate
            ws = Path(tmp) / "workspace-demo"
            ws.mkdir()
            res_ws = _run_ps("-Target", "workspace", "-WorkspacePath", str(ws))
            self.assertEqual(res_ws.returncode, 0, msg=res_ws.stderr + res_ws.stdout)
            self.assertTrue(
                (
                    ws / ".agents" / "skills" / "multi-model-debate" / "SKILL.md"
                ).is_file()
            )

            # 6. Refuses same, parent/ancestor, child/subdirectory, AND relative Set-Location overlap
            src_dir = REPO_ROOT / "skills" / "multi-model-debate"
            for bad_dest in (
                str(src_dir),
                str(src_dir.parent),
                str(src_dir / "nested_child"),
            ):
                res_bad = _run_ps(
                    "-Target", "custom", "-CustomPath", bad_dest, "-Force", "-DryRun"
                )
                self.assertEqual(
                    res_bad.returncode,
                    2,
                    msg=f"install.ps1 MUST reject overlap {bad_dest}: {res_bad.stdout}{res_bad.stderr}",
                )
            self.assertTrue((src_dir / "SKILL.md").is_file())

            # Set-Location mismatch regression: relative .\multi-model-debate from skills\ MUST exit 2
            ps_rel_cmd = (
                f"Set-Location '{src_dir.parent}'; "
                f"& '{script}' -Target custom -CustomPath '.\\multi-model-debate' -Force -DryRun; "
                "exit $LASTEXITCODE"
            )
            res_rel = subprocess.run(
                [
                    ps_bin,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    ps_rel_cmd,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            self.assertEqual(
                res_rel.returncode,
                2,
                msg=f"install.ps1 Set-Location relative self MUST exit 2: {res_rel.stdout}{res_rel.stderr}",
            )

            # 7. Sibling with matching prefix & trailing slash works cleanly
            sibling = Path(tmp) / "multi-model-debate-copy"
            res_sib = _run_ps("-Target", "custom", "-CustomPath", str(sibling) + "\\")
            self.assertEqual(res_sib.returncode, 0, msg=res_sib.stderr + res_sib.stdout)
            self.assertTrue((sibling / "SKILL.md").is_file())
            self.assertNotIn("\\\\scripts", res_sib.stdout)

    def test_install_sh_dry_run_existing_protection_and_force_reinstall(self) -> None:
        sh_bin = _find_posix_sh()
        if not sh_bin:
            self.skipTest("POSIX sh not available")

        script_posix = _to_posix_path(REPO_ROOT / "install.sh")

        def _run_sh(*extra: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sh_bin, script_posix, *extra],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "nested" / "multi-model-debate"
            dest_posix = _to_posix_path(dest)

            # 1. Dry-run writes nothing
            res_dry = _run_sh("--target", "custom", "--dest", dest_posix, "--dry-run")
            self.assertEqual(res_dry.returncode, 0, msg=res_dry.stderr + res_dry.stdout)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.parent.exists())

            # 2. Fresh install copies skill payload
            res_fresh = _run_sh("--target", "custom", "--dest", dest_posix)
            self.assertEqual(
                res_fresh.returncode, 0, msg=res_fresh.stderr + res_fresh.stdout
            )
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "debate_guard.py").is_file())

            # 3. Existing directory protected when --force omitted
            sentinel = dest / "user_sentinel.txt"
            sentinel.write_text("keep-me\n", encoding="utf-8")
            res_prot = _run_sh("--target", "custom", "--dest", dest_posix)
            self.assertEqual(res_prot.returncode, 1)
            self.assertTrue(sentinel.is_file())

            # 4. Idempotent reinstall with --force removes stale sentinel
            res_force = _run_sh("--target", "custom", "--dest", dest_posix, "--force")
            self.assertEqual(
                res_force.returncode, 0, msg=res_force.stderr + res_force.stdout
            )
            self.assertFalse(sentinel.exists())
            self.assertTrue((dest / "SKILL.md").is_file())
            self.assertTrue((dest / "scripts" / "debate_guard.py").is_file())

            # 5. Missing option value exits 2 cleanly
            res_missing_arg = _run_sh("--target")
            self.assertEqual(res_missing_arg.returncode, 2)

            # 6. Refuses same, parent/ancestor, child/subdirectory, and '..' traversal overlap
            src_dir = REPO_ROOT / "skills" / "multi-model-debate"
            src_posix = _to_posix_path(src_dir)
            skills_posix = _to_posix_path(src_dir.parent)
            for bad_dest in (
                src_posix,
                skills_posix,
                f"{src_posix}/nested_child",
                f"{skills_posix}/nonexistent/../multi-model-debate",
            ):
                res_bad = _run_sh(
                    "--target", "custom", "--dest", bad_dest, "--force", "--dry-run"
                )
                self.assertEqual(
                    res_bad.returncode,
                    2,
                    msg=f"install.sh MUST reject overlap {bad_dest}: {res_bad.stdout}{res_bad.stderr}",
                )
            self.assertTrue((src_dir / "SKILL.md").is_file())

            # 7. Trailing slash on non-existent dest & sibling prefix work cleanly
            trailing_dest = Path(tmp) / "multi-model-debate-copy"
            trailing_posix = _to_posix_path(trailing_dest) + "/"
            res_trail = _run_sh("--target", "custom", "--dest", trailing_posix)
            self.assertEqual(
                res_trail.returncode, 0, msg=res_trail.stderr + res_trail.stdout
            )
            self.assertTrue((trailing_dest / "SKILL.md").is_file())
            self.assertNotIn("//scripts", res_trail.stdout)

    def test_installers_exclude_pycache_and_bytecode_and_leave_no_staging_dirs(
        self,
    ) -> None:
        ps_bin = shutil.which("powershell") or shutil.which("pwsh")
        sh_bin = _find_posix_sh()
        if not ps_bin and not sh_bin:
            self.skipTest("Neither PowerShell nor POSIX sh available")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mock_repo = tmp_path / "mock-repo"
            mock_skill = mock_repo / "skills" / "multi-model-debate"
            shutil.copytree(REPO_ROOT / "skills" / "multi-model-debate", mock_skill)
            shutil.copy2(REPO_ROOT / "install.ps1", mock_repo / "install.ps1")
            shutil.copy2(REPO_ROOT / "install.sh", mock_repo / "install.sh")

            # Inject untracked Python bytecode artifacts inside the skill source tree
            pycache_dir = mock_skill / "scripts" / "__pycache__"
            pycache_dir.mkdir(parents=True, exist_ok=True)
            (pycache_dir / "debate_guard.cpython-312.pyc").write_bytes(b"fake-pyc")
            (mock_skill / "scripts" / "stray.pyo").write_bytes(b"fake-pyo")

            def _assert_clean_install(dest: Path) -> None:
                self.assertTrue((dest / "SKILL.md").is_file())
                self.assertTrue((dest / "scripts" / "debate_guard.py").is_file())
                self.assertFalse((dest / "scripts" / "__pycache__").exists())
                bad_artifacts = [
                    p
                    for p in dest.rglob("*")
                    if p.name == "__pycache__" or p.suffix in {".pyc", ".pyo"}
                ]
                self.assertEqual(
                    bad_artifacts,
                    [],
                    msg=f"Installer leaked bytecode artifacts: {bad_artifacts}",
                )
                leftover_stage = [
                    p
                    for p in dest.parent.iterdir()
                    if p.name.startswith(".multi-model-debate-stage")
                ]
                self.assertEqual(
                    leftover_stage,
                    [],
                    msg=f"Installer left staging dir behind: {leftover_stage}",
                )

            if ps_bin:
                ps_dest = tmp_path / "out-ps" / "multi-model-debate"
                for extra in ([], ["-Force"]):
                    res = subprocess.run(
                        [
                            ps_bin,
                            "-NoProfile",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            str(mock_repo / "install.ps1"),
                            "-Target",
                            "custom",
                            "-CustomPath",
                            str(ps_dest),
                            *extra,
                        ],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        check=False,
                    )
                    self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
                    _assert_clean_install(ps_dest)

            if sh_bin:
                sh_dest = tmp_path / "out-sh" / "multi-model-debate"
                sh_script = _to_posix_path(mock_repo / "install.sh")
                sh_dest_posix = _to_posix_path(sh_dest)
                for extra in ([], ["--force"]):
                    res = subprocess.run(
                        [
                            sh_bin,
                            sh_script,
                            "--target",
                            "custom",
                            "--dest",
                            sh_dest_posix,
                            *extra,
                        ],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        check=False,
                    )
                    self.assertEqual(res.returncode, 0, msg=res.stderr + res.stdout)
                    _assert_clean_install(sh_dest)


if __name__ == "__main__":
    unittest.main()
