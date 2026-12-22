# Cross-Vendor Orchestration & Real-World Troubleshooting

This guide documents how to run real cross-vendor multi-model debates using externalized state (`debate-hall-mcp`), without copying and pasting giant transcripts between windows, plus battle-tested fixes for real operational failure modes.

---

## 1. Topology Selection (Match Tools to Actual Complexity)

| Scenario | Recommended Topology | `debate-hall` Mode | Human Handoff Cost |
| :--- | :--- | :--- | :--- |
| **Routine task / quick check** | Single session (NO debate) | None | 0 |
| **Standard complex audit (Default)** | **2 independent contexts**: Orchestrator/Proposer (`Wind`, Vendor A) + Read-Only CLI Critic (`Wall`, Vendor B) | `mediated` (**mandatory** for 2 parties) | Near-zero (Orchestrator invokes CLI critic directly via shell) |
| **Highest-stakes 3-vendor audit (Experimental)** | **3 independent contexts**: Window 1 (`Door` arbiter + drives CLI `Wall`, Vendors C + B) + Window 2 (`Wind` proposer, Vendor A) sharing one `debate-hall-mcp` state directory | `fixed` (`Wind -> Wall -> Door`) | ~2 short pings per round ("continue") — zero copy-pasting |

> **Rule of thumb:** Default to **2-party `mediated`** unless the stakes genuinely justify a 3rd independent arbiter (`Door`). Never run `fixed` 3-party mode with only 2 real contexts (a proposer must never moonlight as its own `Door`).

---

## 2. Setting Up Externalized State (`debate-hall-mcp`)

Externalized state means all turns live in a single local JSON thread file (with cryptographic hash chaining per turn), rather than trapped inside a single chat window's volatile memory.

1. Install [`debate-hall-mcp`](https://github.com/elevanaltd/debate-hall-mcp) (e.g., via `uv tool install debate-hall-mcp` or `pipx install debate-hall-mcp`).
2. Pick a dedicated state directory **outside** your source repositories (so private drafts are never accidentally committed to Git).
3. Configure **every** participating MCP client to point at the exact same `DEBATE_HALL_STATE_DIR` and enforce UTF-8 (see [`../resources/mcp-config.example.json`](../resources/mcp-config.example.json)).
4. **Restart / reload MCP clients after editing config files** and run `python scripts/debate_guard.py preflight` plus a smoke `get_debate` check to verify both clients see the same directory.

### Why Externalized State Matters (Real Crash Recovery)
In real long-running debates, an IDE window or OAuth session can drop mid-debate (e.g., repeated EOF auth errors). When debate state lives externally in `debate-hall`:
- Open a brand-new clean session with the same role.
- Give it ONLY the `thread_id` and its role — it calls `get_debate(thread_id)` and continues seamlessly with zero lost turns.

---

## 3. Invoking an Independent Read-Only CLI Critic

When your primary IDE/agent runs on Vendor A (e.g., Antigravity / Gemini CLI) and you want an independent Vendor B critic (e.g., OpenAI Codex CLI), driving the critic from the shell in **read-only sandbox mode** keeps both contexts isolated while avoiding manual copy-paste:

### Best Practices for CLI Critic Invocations
1. **Verify binary version & active model/effort first**:
   - Inspect the CLI startup banner (e.g., CLI version, model name, reasoning effort) and log it as **`runtime-verified`** in the debate turn header.
   - Pin model and reasoning effort explicitly via CLI flags (do not silently rely on stale config defaults).
2. **Enforce read-only sandboxing**:
   - Always pass read-only sandbox flags (e.g., `-s read-only`) during `Review-Only` or proposal critique turns so the critic physically cannot mutate project files.
   - If the critic must run a research-verification experiment, run it only on a throwaway copy in a temp folder and delete the temp folder afterwards.
3. **Pass distilled context, not raw dumps**:
   - Give the critic the exact `thread_id`, a crisp scope summary, and exact `file:line` pointers to inspect directly.
4. **Preserve session continuity without blowing quota**:
   - Resume the same critic session across rounds (`exec resume <session_id>`) so it remembers its prior analysis, **AND** explicitly instruct resumption prompts:
     > *"Prioritize already-verified local files and the shared debate thread; do not run redundant broad web searches unless a specific new claim requires external verification."*
   - High/max reasoning tiers combined with long multi-round web searches can consume 150k–200k+ tokens quickly. Consider using `high`/`xhigh` for iterative rounds and reserving maximum reasoning effort for critical final verification turns.

---

## 4. Battle-Tested Operational Pitfalls & Fixes

Every entry below comes directly from real cross-vendor Windows and multi-client failure incidents:

| Symptom | Root Cause | Verified Fix |
| :--- | :--- | :--- |
| **Crash on Windows startup**: `UnicodeDecodeError: 'gbk' codec can't decode byte ...` in `debate_hall_mcp` | On non-UTF-8 Windows locales (CP936/GBK), Python defaults to system encoding when reading UTF-8 primer files if `PYTHONUTF8` is unset (especially under stripped `core` subprocess environments). | Always set `"PYTHONUTF8": "1"` and `"PYTHONIOENCODING": "utf-8"` in EVERY client's MCP server `env` block. |
| **State directory split-brain**: Client A says *"No state file found for thread ..."* while Client B wrote the file successfully. | Long-lived stdio MCP child processes do not hot-reload `mcp_config.json` after you change `DEBATE_HALL_STATE_DIR`. | Restart/reload the MCP server (or client app) after changing `DEBATE_HALL_STATE_DIR`, then verify with a shared `get_debate` smoke call. |
| **CLI model-catalog / cache error**: `failed to load models cache` or `model_not_in_accessible_catalog`. | A stale global `npm` CLI binary on `PATH` lags behind a newer desktop-bundled CLI binary that upgraded the shared local config/cache format. | Upgrade the global CLI or invoke the verified up-to-date binary explicitly; check CLI version before Round 1. Avoid ephemeral `npx` runs on Windows if optional platform binaries (`win32-x64`) fail to resolve. |
| **Non-interactive CLI blocks MCP tool call**: `MCP tool call requires approval, but approval policy is never`. | Some non-interactive CLI exec modes reject MCP tool calls when `approval_policy="never"` is set without an auto-reviewer. | Pair `-s read-only` (filesystem protection) with the CLI's documented non-interactive approval reviewer setting (e.g., `approval_policy="on-request"` + `approvals_reviewer="auto_review"` where supported), OR have the critic return structured critique text that the orchestrator records verbatim with provenance. |
| **Mid-debate quota exhaustion** | Running max reasoning effort + repeated full-document reads + broad web search across consecutive rounds exhausts periodic account quota. | **Never** fabricate a turn or silently swap to a weaker model! Leave the `debate-hall` thread `active` (preserving `expected_next_role` and critic session ID), inform the user plainly, and resume after reset (or ask the user to authorize a specific alternate model + effort). |
| **Single-window subagent cannot pick another vendor's flagship model** | IDE subagent model pickers are often scoped to the parent window's vendor family, and generic aliases (like `pro`) cannot verify underlying vendor or thinking effort. | Never silently downgrade or mislabel a model. Use **2 IDE windows** (one per vendor) sharing `debate-hall-mcp`, or drive a cross-vendor CLI critic from the shell. |
