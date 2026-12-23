# Living Protocol Evolution Log & Distilled Lessons

> **Philosophy:** Treat every version of `multi-model-debate` as provisional (`Record -> Challenge -> Revise -> Verify`). Track both **runtime/tool anomalies** and **protocol critiques** (rules that add friction, bureaucracy, or blind spots).

---

## 1. The 4-Step Evolution Loop

1. **Record (`OPEN`)**: Capture either a concrete tool anomaly (symptom, exact command/`file:line`, root cause, workaround) OR a protocol critique (which rule caused friction or false consensus, with evidence).
2. **Challenge & Revise (`IN_PROGRESS`)**: Test whether a simpler or safer rule works better; delete rules that no longer pay rent.
3. **Verify (`VERIFIED`)**: Record real-world verification evidence after the change lands.
4. **Never Freeze**: Preserve minority watchpoints with explicit reversal triggers so assumptions can be overturned cleanly when new evidence appears.

---

## 2. Entry Template (Copy into Your Project's Evolution Ledger)

```markdown
### [EVO-XXX / ANO-XXX] <Short Title>
- **Date**: YYYY-MM-DD
- **Category**: `Tooling` | `Debate Governance` | `Quota Control` | `Protocol Evolution`
- **Debate Thread**: `<thread_id or N/A>`
- **Status**: `OPEN` | `IN_PROGRESS` | `VERIFIED`
- **Observation & Evidence**: <exact error message, file:line, or friction pattern>
- **Root Cause**: <underlying mechanism, not just surface symptom>
- **Temporary Workaround**: <how the session recovered safely>
- **Permanent Protocol / Tool Fix**: <rule added, simplified, or deleted>
- **Reversal Condition (Optional)**: <under what future evidence this change should be reverted>
- **Verification Evidence**: <command output or next-debate outcome>
```

---

## 3. Distilled Evolution History Behind v1.0 (Sanitized)

| ID | Category | Lesson Learned | Resulting Rule in v1.0 |
| :--- | :--- | :--- | :--- |
| `L-01` | `Tooling` | On non-UTF-8 Windows consoles (CP936/GBK), Python MCP servers reading UTF-8 primers crash unless `PYTHONUTF8=1` is set. | Mandatory `PYTHONUTF8=1` & `PYTHONIOENCODING=utf-8` in MCP configs + checked by `debate_guard.py preflight`. |
| `L-02` | `Debate Governance` | Capping a cross-vendor critic to 1 turn or allowing a proposer to switch into an arbiter mid-session causes confirmation bias and shallow reviews. | Strict **One Session = One Role** + multi-round default (`max_rounds=4, max_turns=12`); protect quota by role boundary, never by gagging turns. |
| `L-03` | `Protocol Evolution` | Framing rules as "ironclad laws" and allowing `2:1` majority votes lets same-vendor sessions crush valid minority objections. | **Living Protocol** stance + abolish majority voting -> Non-Voting 4-Tier Resolution + Minority Hard-Veto protection. |
| `L-04` | `Debate Governance` | Running debates without confirming both model tier and thinking/reasoning effort wastes rounds on under-powered reasoning. | **Model + Thinking-Effort Dual Gate** with mandatory pre-debate reminder + honest provenance (`self-reported` vs `runtime-verified`). |
| `L-05` | `Tooling` | Single-window subagent launchers may not allow picking another vendor's flagship model; modifying `mcp_config.json` does not hot-reload running stdio MCP servers. | Explicit dual-window or read-only CLI critic orchestration + restart MCP clients and verify shared state directory before Turn 1. |
| `L-06` | `Protocol Evolution` | Self-audit debate exposed silent execution bleed after sealing, over-heavy setup during read-only reviews, and closed-checklist blind spots (*correlation vs. causation*). | Split **`Review-Only` vs `Plan-for-Exec`**, split **`Research-Verification` (throwaway copies, no approval) vs `Landing` (explicit `AUTH_STATUS`)**, enforce `mediated` for 2 parties, adopt *"Do both options satisfy all confirmed constraints?"*, and validate seals via `debate_guard.py check-thread`. |
| `L-07` | `Quota Control` | Max reasoning effort combined with repeated full-doc scans and broad web searches across multiple rounds can hit periodic CLI quota limits. | Never fabricate turns or silently downgrade user-specified models/effort; keep externalized thread `active` to resume cleanly with Delta-Only prompts and `<= 80` lines / `<= 6 KB` stdout caps. |
| `L-08` | `Tooling` | Adversarial self-audit uncovered false-allow holes in substring-based `AUTH_STATUS` / `OPEN_HARD_VETOES` checks (e.g., `PARTIAL_AUTHORIZED`, `NOT YET AUTHORIZED`, inline quotes, duplicate veto lines, active/empty/tampered threads) and plaintext/path echo in `privacy_audit.py`. | Hardened `debate_guard.py` with first-line bare-enum 3-field headers, post-header `AUTH_QUOTE`/`AUTH_SCOPE`, fail-closed `SCOPED_EXEC`, SHA-256 turn verification, 3-layer reports, read-only `preflight`, and diagnostic-only `--allow-legacy`; hardened `privacy_audit.py` with default redacted/path-free public output and expanded user-path/Bearer detection. |
