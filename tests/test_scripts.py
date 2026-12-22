"""Unit tests for debate_guard.py and privacy_audit.py."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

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


class DebateGuardTests(unittest.TestCase):
    def test_preflight_isolated_state_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = debate_guard.run_preflight(state_dir_arg=tmp, strict=False)
            self.assertTrue(report.ok)
            names = {c.name: c.status for c in report.checks}
            self.assertEqual(names["state_dir_writable"], "ok")
            self.assertEqual(names["state_dir_git_isolation"], "ok")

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

    def test_check_thread_review_only_seal(self) -> None:
        thread = {
            "thread_id": "2026-12-22-sample-review",
            "topic": "Review-Only: sample architecture audit",
            "mode": "mediated",
            "status": "synthesis",
            "turns": [
                {
                    "role": "Wind",
                    "content": "Proposal",
                    "previous_hash": None,
                    "hash": "h1",
                },
                {
                    "role": "Wall",
                    "content": "Refutation",
                    "previous_hash": "h1",
                    "hash": "h2",
                },
            ],
            "synthesis": (
                "Converged cleanly.\n"
                "AUTH_STATUS: REVIEW_ONLY\n"
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: 1 throwaway check cleaned up\n"
            ),
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "thread.json"
            p.write_text(json.dumps(thread), encoding="utf-8")

            # Valid as a sealed Review-Only record
            rep_record = debate_guard.check_thread(p, require_exec_ready=False)
            self.assertTrue(rep_record.ok)

            # Must fail execution gate because AUTH_STATUS is REVIEW_ONLY
            rep_exec = debate_guard.check_thread(p, require_exec_ready=True)
            self.assertFalse(rep_exec.ok)

    def test_check_thread_exec_ready_and_open_veto_blocks(self) -> None:
        base = {
            "thread_id": "2026-12-22-plan-exec",
            "topic": "Plan-for-Exec: core refactor",
            "mode": "fixed",
            "status": "synthesis",
            "turns": [
                {
                    "role": "Wind",
                    "content": "Plan",
                    "previous_hash": None,
                    "hash": "a1",
                },
                {
                    "role": "Wall",
                    "content": "Critique",
                    "previous_hash": "a1",
                    "hash": "a2",
                },
                {
                    "role": "Door",
                    "content": "Ruling",
                    "previous_hash": "a2",
                    "hash": "a3",
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Authorized + zero vetoes -> execution-ready PASS
            p_ok = Path(tmp) / "ok.json"
            t_ok = dict(base)
            t_ok["synthesis"] = (
                "Summary.\n"
                'AUTH_STATUS: AUTHORIZED (quote: "start landing")\n'
                "OPEN_HARD_VETOES: NONE\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
            )
            p_ok.write_text(json.dumps(t_ok), encoding="utf-8")
            self.assertTrue(debate_guard.check_thread(p_ok, require_exec_ready=True).ok)

            # 2. Authorized + open veto -> execution-ready FAIL
            p_veto = Path(tmp) / "veto.json"
            t_veto = dict(base)
            t_veto["synthesis"] = (
                "Summary.\n"
                'AUTH_STATUS: AUTHORIZED (quote: "start landing")\n'
                "OPEN_HARD_VETOES: VETO-1 (schema migration loss)\n"
                "RESEARCH_VERIFICATION_STATUS: NONE\n"
            )
            p_veto.write_text(json.dumps(t_veto), encoding="utf-8")
            self.assertTrue(
                debate_guard.check_thread(p_veto, require_exec_ready=False).ok
            )
            self.assertFalse(
                debate_guard.check_thread(p_veto, require_exec_ready=True).ok
            )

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
                    "previous_hash": None,
                    "hash": "aaa",
                },
                {
                    "role": "Wall",
                    "content": "Turn 2",
                    "previous_hash": "WRONG",
                    "hash": "bbb",
                },
            ],
            "synthesis": "Missing seal headers.",
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.json"
            p.write_text(json.dumps(thread), encoding="utf-8")
            rep = debate_guard.check_thread(p)
            self.assertFalse(rep.ok)
            statuses = {c.name: c.status for c in rep.checks}
            self.assertEqual(statuses["turn_integrity"], "error")
            self.assertEqual(statuses["seal_auth_status"], "error")
            self.assertEqual(statuses["seal_open_hard_vetoes"], "error")


class PrivacyAuditTests(unittest.TestCase):
    def test_repository_itself_is_clean(self) -> None:
        findings = privacy_audit.scan_repository(REPO_ROOT)
        self.assertEqual(
            findings, [], msg=f"Unexpected repo privacy findings: {findings}"
        )

    def test_catches_synthetic_privacy_and_hygiene_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Use runtime-assembled synthetic strings so test source itself never trips audit
            user_path = "C:\\Us" + "ers\\realperson\\secret.txt"
            email_val = "person" + "@" + "private-domain.net"
            (root / "notes.md").write_text(
                f"Path: {user_path}\nEmail: {email_val}\n",
                encoding="utf-8",
            )
            (root / "CLAUDE.md").write_text("forbidden file\n", encoding="utf-8")
            (root / "pyproject.toml").write_text('license = "MIT"\n', encoding="utf-8")

            extra_file = root / "extra.txt"
            extra_file.write_text("secret_project_codename\n", encoding="utf-8")
            (root / "leak.md").write_text(
                "Mentions secret_project_codename here\n", encoding="utf-8"
            )

            findings = privacy_audit.scan_repository(
                root, extra_patterns_file=extra_file
            )
            rules = {f.rule for f in findings}
            self.assertIn("windows_user_path", rules)
            self.assertIn("email_address", rules)
            self.assertIn("forbidden_path", rules)
            self.assertIn("bare_mit_manifest", rules)
            self.assertIn("extra_pattern_1", rules)


if __name__ == "__main__":
    unittest.main()
