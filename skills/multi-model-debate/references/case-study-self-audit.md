# Sanitized Case Study: 2-Round, 6-Turn Protocol Self-Stress-Test

> **Sanitization Note:** All personal usernames, local filesystem paths, private project titles, internal/unreleased model codenames, and unrelated parallel-coding specifics have been removed or anonymized into vendor-neutral labels. Every logical turn, defect discovery, empirical reversal, and governance outcome below is faithful to the original real-world debate.

---

## Context & Setup

- **Target Under Audit**: An early v0.2 multi-agent collaboration & debate protocol draft (~200 lines) plus its companion automation scripts.
- **Debate Mode**: `Review-Only` (read-only audit; zero authorization to modify production files).
- **Topology**: 3 independent vendor contexts (`mode="fixed"`, `max_rounds=4, max_turns=12`) sharing one externalized `debate-hall-mcp` state file:
  - **`Wind` (Proposer / Architect)**: Vendor A Flagship (`XHigh` reasoning — *user-specified / self-reported*)
  - **`Wall` (Independent Critic)**: Vendor B CLI Critic (`XHigh` reasoning, `-s read-only` — *runtime-verified via CLI banner*)
  - **`Door` (Neutral Fact-Checking Arbiter)**: Vendor C Flagship (`High` reasoning — *independent arbiter context*)
- **Goal**: Stress-test the v0.2 protocol as a hostile target — find hidden contradictions, cut bureaucracy, identify hard operational defects, and deliver a plain-language half-page brief to the human operator.

---

## Round 1 — Proposal, Hostile Refutation & Line-by-Line Fact Check

### Turn 1 (`Wind` — Proposer)
- Argued that all core user principles formed a coherent 4-tier layered protocol, and **proactively exposed 3 seams** for `Wall` to attack:
  1. Concurrency races in shared workspaces (proposed a temporary patch: default isolated Git worktrees).
  2. Risk of veto filibustering on subjective disputes (proposed a closed 4-item hard-defect checklist + early stop).
  3. Paper-only gates lacking mechanical verification (proposed explicit model provenance headers + structured handoff packets + thin health checks).

### Turn 2 (`Wall` — Independent Read-Only Critic)
- **Refuted "full adoption"** -> ruled **"adopt only after pruning + patching hard defects"**, citing exact `file:line` evidence:
  - **Proposed cutting 3 bureaucratic rules immediately**:
    1. Stop requiring full dissent logs for minor details already settled by tests.
    2. Stop forcing heavy execution infrastructure (mail bus / task tracker) during `Review-Only` debates.
    3. Stop hardcoding fixed multi-worker counts when 1 worker suffices.
  - **Uncovered 4 structural bugs `Wind` missed**:
    - **H1 (State Desync)**: The draft closed tasks *before* committing changes and chained shell commands with `;` without checking exit codes.
    - **H2 (Silent Authorization Leak)**: The draft allowed sealing a debate with open minority objections and immediately converting it into claimable execution tasks — directly contradicting the read-only review rule.
    - **H3 (Storage Fallback Violation)**: A helper script silently fell back to the user's home/OS drive if configuration was missing, violating workspace storage discipline.
    - **H4 (Shallow Health Check)**: Health checks treated bare HTTP `200` as healthy without checking JSON-RPC `error` or `result.isError`.
  - **Tore down `Wind`'s own patches**:
    - Proved default worktrees conflicted with existing shared hook bindings (**H5**).
    - Proved `Wind`'s **closed 4-item hard-defect checklist** missed critical domain defects — specifically **scientific evidence overreach** (e.g., rewriting observational correlation as direct causation: neither crashes nor hits a narrow software checklist, yet corrupts truth!).

### Turn 3 (`Door` — Neutral Arbiter)
- Opened every single cited line itself and **fact-checked BOTH sides** (separating observed verification from logical inference):
  - **Corrected `Wall` on two overstatements**: (1) Confirmed the original text did *not* actually require minority reports for test-settled issues (only for DRI preference decisions); (2) Confirmed one script did run health diagnostics on other branches rather than silently swallowing all errors.
  - **Corrected `Wind` on four overstatements**: (1) Overclaiming a smoke test as proof of stable multi-round orchestration; (2) Overclaiming storage protection coverage; (3) Citing an unverified project assumption as fact; (4) Having an internal contradiction between its heading ("2 rounds") and body ("1 full round").
  - **Escalated H1 further (marked explicitly as inference)**: Pointed out that `git commit -m` without pathspecs in a shared working tree could sweep another session's staged files into the wrong commit.
  - **Ruled H3 & H4 already settled** (no further debate turns wasted!) and posed **3 razor-sharp Round 2 questions** on H1/H2 mechanics, veto boundary test cases (correlation-vs-causation vs. prose style), and single-operator wake-up friction.

---

## Mid-Debate Incident: Live Crash Recovery via Externalized State

Between Round 1 and Round 2, `Wind`'s original chat window suffered **4 consecutive OAuth EOF disconnects** after a backend restart and became unrecoverable.
- **Recovery**: A brand-new clean session on Vendor A was opened, given only the `thread_id`, read Turns 1–3 from `debate-hall`, and wrote Turn 4 seamlessly — proving that **externalized state protects long debates from window crashes**.

---

## Round 2 — Empirical Reproductions, Diff of Thinking & Substantive Convergence

### Turn 4 (`Wind` — Empirical Check + Explicit Diff of Thinking)
- Instead of arguing abstractly, ran **isolated local throwaway experiments** (cleaned up immediately; zero production files touched):
  - **Confirmed `Door`'s cross-commit inference empirically**: proved plain `git add` + `git commit` swept a bystander's staged file into the commit, and tested `git commit --only` + `git add -N` for untracked files.
  - **Explicit Diff of Thinking (5 concrete concessions)**:
    1. Withdrew default worktrees (closed **H5**).
    2. Withdrew the closed 4-item defect checklist; unified early-stop to **1 full round without new evidence**.
    3. Reversed close-out order (verify -> commit -> close).
    4. Eliminated duplicate handoff copies (single source of truth).
    5. Accepted all 4 of `Door`'s fact-check corrections and `Wall`'s `Review-Only` cuts.
  - **Substantive pushback where evidence supported it**: Challenged `Wall`'s overly rigid single-committer fallback and proposed an upgraded 3-part veto rubric (testing both the correlation-vs-causation and active/passive voice examples).

### Turn 5 (`Wall` — Upstream Source Verification + Catching Subtle Bugs)
- Verified `Wind`'s empirical claims against upstream Git source code and ran the local shell parser in read-only mode:
  - Accepted `Wind`'s evidence where confirmed, **and caught 4 subtle remaining bugs**:
    1. Reading `HEAD` after commit could bind the wrong commit SHA if two commits interleaved cleanly.
    2. **Caught a live syntax bug in `Wind`'s "tested" command snippet**: PowerShell treats `"$sha:"` as a drive-scoped variable (`InvalidVariableReferenceWithDrive`); it MUST be `"${sha}:"`!
    3. Checking exit codes alone is unsafe when Git updates `HEAD` before writing the index or when `post-commit` fails (must verify `HEAD` movement before rolling back).
    4. A CLI flag for suppressing auto-export applied per-invocation, not persistently.
  - **Refined the Veto Criteria**: Rejected `Wind`'s third criterion (*"could two domain experts reasonably disagree?"*) as an unverifiable thought experiment, proposing the sharper checkable question:
    > **"Do both options satisfy all confirmed constraints?"**
  - **Tightened 2-party (`mediated`) fairness**: Added the rule that in 2-party debates, a proposer **cannot unilaterally declare its own counterevidence decisive** to dismiss a critic's hard veto.

### Turn 6 (`Door` — Final Arbitration & Convergence Ruling)
- **Declared substantive convergence after Round 2 (6 turns total)** — explicitly refused to waste Round 3 because zero opposing hard-defect directions remained; finer implementation details belonged to acceptance tests, not more talking.
- Independently re-verified `Wall`'s PowerShell parser catch and CLI flag behavior.
- **Applied Tier 3 (`simple & reversible > over-engineered`)** to settle the two remaining reversible defaults:
  1. Adopted `Wall`'s simpler veto check (*"Do both options satisfy all confirmed constraints?"*).
  2. Defaulted unauthorized planning to outputting a decomposition proposal only (never pre-writing tasks).
- **Preserved 5 explicit Minority Reports with Reversal Conditions** (3 from `Wind`, 2 from `Wall`) rather than erasing disagreements.
- **Sealed as a read-only audit with explicit non-authorization**: Recorded `AUTH_STATUS` as unauthorized for execution (explicitly noting that sealing does not authorize modifying formal files), moved H1–H4 to a pre-adoption fix list (with H5 closed), and delivered a **half-page, plain-language 3-option Decision Brief**. *(This audit directly motivated standardizing the strict first-line 3-field seal header — `AUTH_STATUS`, `OPEN_HARD_VETOES`, and `RESEARCH_VERIFICATION_STATUS` — in subsequent protocol versions.)*

---

## Human Operator Follow-Up Amendment

After reading the 30-second brief, the human operator approved the fixes **and added one crucial practical distinction** now built into v1.0 of this skill:
- **Research-verification tasks** (reading docs, fact-checking claims, writing minimal throwaway reproductions — **red line: never modify originals**) run immediately **without** waiting for landing approval.
- **Landing / modification tasks** strictly require explicit human authorization recorded via a bare-enum `AUTH_STATUS` header plus post-header `AUTH_QUOTE` and `AUTH_SCOPE`.

---

## Key Takeaways Demonstrated by This Case Study

1. **Cross-vendor critique pays for itself**: An independent read-only critic caught an authorization leak (`H2`), a shell-parser syntax bug in an allegedly tested example, and a scientific-evidence blind spot (`correlation != causation`) that the original proposer missed.
2. **Independent fact-checking keeps everyone honest**: Having `Door` open cited lines caught exaggerations on **both** `Wind` and `Wall`, preventing rhetoric from masquerading as proof.
3. **Diff of Thinking kills stubbornness**: Requiring explicit revision lists made both models publicly concede disproven points instead of defending sunk costs.
4. **Stopping early saves time & quota**: Closing at Round 2 (6 turns) instead of blindly exhausting `max_rounds=4` (12 turns) captured 95% of the value at half the human and token cost.
5. **Minority Reports protect future iterations**: Recording explicit reversal conditions turned today's unresolved trade-offs into concrete, testable watchpoints for tomorrow.
