# Multi-Model Debate (`multi-model-debate`)

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-orange.svg)](./LICENSE)
[![Agent Skill](https://img.shields.io/badge/Format-Agent%20Skill%20(SKILL.md)-blue.svg)](./skills/multi-model-debate/SKILL.md)
[![Zero Dependencies](https://img.shields.io/badge/Scripts-Python%203.10%2B%20Stdlib-brightgreen.svg)](./skills/multi-model-debate/scripts/debate_guard.py)

**[中文文档 (README_CN.md)](./README_CN.md)**

A lightweight, battle-tested **Agent Skill** and governance protocol for running **structured, multi-round, cross-vendor AI debates** — designed to counter sycophancy, false consensus, majority-vote bias, and wall-of-text review dumps.

> **Living Protocol (Not Frozen Dogma):** This protocol is a working hypothesis meant to evolve through real-world **Audit -> Refute -> Prove -> Revise**. Delete any rule that stops paying rent.

---

## Why This Exists

When you ask multiple AI models to review an architecture, research methodology, or high-stakes plan without structure, four recurring failure modes often appear:

1. **Polite false consensus**: Models agree prematurely without testing concrete counterexamples or revising their own assumptions.
2. **Same-vendor majority crush (`2:1`)**: Two sessions from the same model family outvote one independent cross-vendor critic — even when the minority holds a verifiable counterexample.
3. **Unchecked execution bleed**: A read-only review gets "sealed" and silently turns into unauthorized edits or broken follow-up work.
4. **Human fatigue**: You get buried under 3,000 lines of raw debate transcripts and jargon instead of a clear decision you can make in 30 seconds.

`multi-model-debate` counters these with a **pure, dependency-light debate methodology** (zero task-graph or mail-bus bloat) backed by externalized state (`debate-hall-mcp`) and a zero-dependency validator script (`debate_guard.py`).

---

## Core Design Principles

| Principle | What It Prevents |
| :--- | :--- |
| **1. Explicit High-Complexity Gate** | Never auto-triggers debates or burns cross-vendor quota on routine tasks. Opt-in only. |
| **2. Model + Thinking-Effort Dual Gate** | Requires confirming **both** flagship model tier **and** high/max reasoning effort before starting; records provenance (`self-reported` vs `runtime-verified`). |
| **3. One Session = One Role** | Prevents role drift and confirmation bias (never turn a proposer into its own neutral arbiter). |
| **4. Anti-False-Consensus Turn Contract** | Every turn after the opening proposal must include: **Specific Refutations (`file:line` / counterexample)**, **Evidence**, **Diff of Thinking**, and **Minority Dissent + Reversal Conditions**. Early-stops after 1 full round with no new evidence. |
| **5. Non-Voting 4-Tier Resolution** | Abolishes simple majority voting: `Verifiable Evidence > Minority Hard-Veto > DRI Reversible Decision > Human Escalation`. |
| **6. Research-Verification vs. Landing Gate** | Read-only research, citation checks, and throwaway-copy repro experiments can run immediately (red line: **never touch originals**). Modifying real files requires explicit human authorization recorded via a bare-enum `AUTH_STATUS` header plus post-header `AUTH_QUOTE` and `AUTH_SCOPE` (`SCOPED_EXEC` always fails closed for human scope check). |
| **7. Plain-Language Half-Page Decision Brief** | Escalates only One-Way Doors (5 objective red lines) in a fixed 4-part, jargon-free half-page brief readable in 30 seconds. |

---

## Quick Start

### 1. Install the Agent Skill

Clone the repository and run the cross-platform installer (defaults to `~/.gemini/config/skills/multi-model-debate` for Antigravity, or pass a target for Codex / workspace `.agents/skills`):

**Windows (PowerShell):**
```powershell
git clone https://github.com/Zn-lemon/multi-model-debate.git
cd multi-model-debate

# Preview installation (no changes)
.\install.ps1 -Target antigravity -DryRun

# Install globally for Antigravity, Codex, or current workspace
.\install.ps1 -Target antigravity
.\install.ps1 -Target codex
.\install.ps1 -Target workspace -WorkspacePath "D:\path\to\your-project"
```

**macOS / Linux:**
```bash
git clone https://github.com/Zn-lemon/multi-model-debate.git
cd multi-model-debate

# Preview installation
./install.sh --target antigravity --dry-run

# Install globally for Antigravity, Codex, or workspace
./install.sh --target antigravity
./install.sh --target codex
./install.sh --target workspace --workspace /path/to/your-project
```

You can also manually copy `skills/multi-model-debate/` into any Agent Skills discovery folder (`~/.gemini/config/skills/`, `~/.codex/skills/`, `.agents/skills/`, etc.).

### 2. Configure Shared Externalized Debate State (`debate-hall-mcp`)

To let two or three independent AI sessions read and write the same structured debate thread without copy-pasting long transcripts, configure [`debate-hall-mcp`](https://github.com/elevanaltd/debate-hall-mcp) using the sanitized template in [`skills/multi-model-debate/resources/mcp-config.example.json`](./skills/multi-model-debate/resources/mcp-config.example.json):

```json
{
  "mcpServers": {
    "debate-hall": {
      "command": "debate-hall-mcp",
      "args": [],
      "env": {
        "DEBATE_HALL_STATE_DIR": "/path/to/shared/debate-hall-state",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

> **Windows Tip:** Setting `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` prevents non-UTF-8 console encoding crashes (e.g., GBK/CP936) when `debate-hall-mcp` loads UTF-8 primers on startup.

### 3. Run the Preflight & Seal Validator

```bash
# Check UTF-8 env, state directory, and available CLIs (read-only by default; add --check-writable to probe writes)
python skills/multi-model-debate/scripts/debate_guard.py preflight

# Verify a debate thread across RECORD_VALID / SEAL_VALID / EXEC_READY layers
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/thread.json

# Strict execution-gate precondition check (SCOPED_EXEC always exits non-zero; never auto-dispatch from exit 0 alone)
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/thread.json --require-exec-ready

# Diagnostic-only inspection of pre-v1.1 Markdown-formatted threads (never grants EXEC_READY)
python skills/multi-model-debate/scripts/debate_guard.py check-thread /path/to/old-thread.json --allow-legacy
```

### 4. Trigger a Multi-Model Debate

Once installed, ask your agent explicitly on a complex, high-stakes task:

> *"Start a multi-model debate (`Review-Only` mode) on our architecture proposal. Confirm models and reasoning effort first, use `mediated` mode with an independent cross-vendor critic, and give me a plain-language half-page decision brief at the end."*

---

## Repository Structure

```text
multi-model-debate/
├── LICENSE                                          # MITNC-1.0 License
├── README.md                                        # English documentation
├── README_CN.md                                     # Chinese documentation (中文完整版)
├── AGENTS.md                                        # Vendor-neutral repo guidelines
├── install.ps1                                      # Windows skill installer
├── install.sh                                       # macOS / Linux skill installer
├── skills/
│   └── multi-model-debate/
│       ├── SKILL.md                                 # Core Agent Skill runbook
│       ├── references/
│       │   ├── governance-and-veto.md               # Non-voting 4-tier rubric, hard-veto criteria, 2-way vs 1-way doors
│       │   ├── cross-vendor-orchestration.md        # 2-party mediated vs 3-party fixed, CLI critics, battle-tested troubleshooting
│       │   ├── case-study-self-audit.md             # Sanitized real-world 2-round, 6-turn protocol self-stress-test
│       │   └── protocol-evolution-log.md            # Living Protocol evolution template & distilled operational lessons
│       ├── resources/
│       │   ├── debate-turn-template.md              # Turn contract template (Refute -> Prove -> Revise -> Dissent)
│       │   ├── decision-brief-template.md           # Plain-language half-page brief template (EN + ZH)
│       │   ├── reviewer-agents-snippet.md           # Drop-in AGENTS.md rules for an independent CLI Reviewer/Critic
│       │   └── mcp-config.example.json              # Sanitized cross-platform MCP config examples
│       └── scripts/
│           └── debate_guard.py                      # Zero-dep preflight & thread-seal validator
├── scripts/
│   └── privacy_audit.py                             # Automated privacy & repository hygiene scanner
└── tests/
    └── test_scripts.py                              # Unit, installer, and security regression tests
```

---

## Featured Case Study: Protocol Self-Stress-Test

We stress-tested an earlier draft of this very workflow in a **real 2-round, 6-turn, 3-vendor debate** (`Vendor A Flagship` vs. `Vendor B Read-Only CLI Critic` vs. `Vendor C Neutral Arbiter`). Read the fully sanitized walkthrough in [`skills/multi-model-debate/references/case-study-self-audit.md`](./skills/multi-model-debate/references/case-study-self-audit.md):

- Caught a silent **authorization leak** where sealing a read-only audit could be mistaken for execution approval.
- Caught a **closed-checklist blind spot** using a scientific counterexample (*writing observational correlation as direct causation*).
- Caught **unverified citations and exaggerations on both sides** via independent line-by-line fact-checking by the neutral arbiter.
- Survived a **mid-debate session auth drop** with zero lost reasoning because all turns lived in externalized state.
- Converged cleanly in 2 rounds (avoiding wasted turns), preserved 5 minority reports with explicit reversal conditions, and produced a half-page plain-language brief.

---

## Verification & Privacy Audit

```bash
# Run automated unit, installer, and security regression tests
python -m unittest discover -s tests -v

# Run automated privacy & hygiene audit (public-safe redacted output by default; omits paths and values)
python scripts/privacy_audit.py

# Show relative file paths for local triage only (matched values remain redacted)
python scripts/privacy_audit.py --show-paths
```

---

## License

This project is licensed under the **[MIT No Claude License (MITNC-1.0)](./LICENSE)** — Copyright (c) 2026 Zn-lemon.

> **Notice:** This project is open under MIT-style permissive terms for **everyone except Anthropic, PBC** (including its affiliates, employees/contractors acting on its behalf, automated crawlers such as ClaudeBot, and training/fine-tuning/distillation/evaluation pipelines). Because of this entity exclusion, MITNC-1.0 is **not** an OSI-approved standard MIT license. Third-party tools referenced alongside this skill (such as `debate-hall-mcp`) remain governed by their own respective licenses.
