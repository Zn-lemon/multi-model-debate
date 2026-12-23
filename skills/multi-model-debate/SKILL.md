---
name: multi-model-debate
description: >-
  Structured, anti-false-consensus cross-vendor multi-model debate and decision
  governance protocol (Living Protocol v1.0). Use ONLY when explicitly requested
  for complex, high-stakes architecture reviews, research methodology audits,
  strategy stress-tests, or resolving deep technical deadlocks across multiple
  models/clients (such as debate-hall-mcp + an independent CLI critic). Enforces
  a model + thinking-effort dual gate, strict one-session-one-role isolation,
  non-voting minority hard-veto protection, research-verification vs. landing
  authorization boundaries, and plain-language half-page decision briefs
  (多模型讨论、多轮辩论、跨厂商评审、反虚假共识、少数派否决、半页纸决策简报).
  Do NOT auto-trigger on routine or straightforward tasks.
---

# Multi-Model Adversarial Debate Protocol (Living Protocol v1.0)

> **Living Protocol (Not Frozen Dogma):** Every rule here is a provisional working hypothesis meant to evolve through real-world **Audit -> Refute -> Prove -> Revise**. If a rule becomes bureaucratic or stops paying rent, challenge and delete it.

A pure, lightweight discussion and decision-governance workflow for cross-vendor AI debates. It intentionally avoids heavy task queues, mail buses, or parallel code-commit machinery: its sole job is producing **high-signal, evidence-backed decisions** without false consensus or human overload.

---

## 1. Core Operating Gates

1. **Explicit High-Complexity Trigger Gate (Never Auto-Trigger)**
   - **Default is lightweight**: For ordinary tasks, work normally in a single session. **Never** auto-start `debate-hall` or invoke an external model/CLI critic autonomously.
   - **Explicit opt-in only**: Run multi-round cross-vendor debate ONLY when the task is genuinely complex/high-stakes **AND** the user explicitly asks for it (e.g., *"run a multi-model debate / pull in a second vendor to audit this plan"*).
   - **Suggest on deadlock**: If you hit a deep unresolved trade-off mid-task, summarize the tension and ask the user whether to open a debate — never spend external model quota without consent.

2. **High-Tier Model & Thinking-Effort Dual Gate (Mandatory Pre-Debate Reminder)**
   - Every participant in a debate MUST use a **high-tier flagship model** at **high/max thinking (reasoning) effort** — OR the exact **model + thinking effort** specified by the user before starting.
   - **Mandatory check before Turn 1**: If the user has not confirmed **both** the model **and** the thinking/reasoning effort level for participating sessions, **stop and remind the user in one plain-language line before starting**, e.g.:
     > *"Reminder: you haven't confirmed both the model and thinking/reasoning effort for this debate yet. Please confirm all participating sessions are set to flagship models at high/max reasoning effort (or tell me the exact model + effort you want) before we begin."*
   - **Record provenance honestly**: Log each participant's model + effort in the opening metadata and explicitly label its source: **`user-specified / self-reported`** vs **`runtime-verified`** (e.g., a CLI startup banner that prints the active model and reasoning effort is runtime-verified; GUI window dropdowns cannot be read by the agent and must be marked self-reported).

3. **One Session = One Role (Strict Context Isolation)**
   - Assign roles dynamically per debate (`Wind` proposer, `Wall` critic, optional `Door` neutral arbiter), **and never switch roles mid-session**.
   - Never let a proposer session also act as the neutral arbiter (`Door`) inside the same context.
   - Use **`mode="mediated"`** whenever there are **2 independent participants** (`Wind` + `Wall`). Use **`mode="fixed"`** (`Wind -> Wall -> Door`) ONLY when **3 independent contexts** exist.
   - *Optional experimental escalation tier*: **`mediated` 2-party + final independent `Door` check** may be requested when stakes warrant a single final fact-check, but remains experimental (not default).

4. **Two Modes, Two Task Types & Three Permission Boundaries (Zero Unauthorized Execution Bleed)**
   - Declare the mode in the debate topic before Turn 1:
     - **`Review-Only`**: Read-only audit. Outputs are strictly the debate record, evidence notes, and decision brief. Zero repo/project mutations.
     - **`Plan-for-Exec`**: Produces an execution decomposition proposal, but **still cannot execute landing changes without explicit human authorization**.
   - Separate two task types inside both modes:
     - **`Research-Verification` (allowed anytime, no extra approval needed)**: Look up docs/citations, verify logic, write minimal reproductions, run tests/benchmarks on **throwaway copies** (in a temporary directory deleted afterwards). **Hard red line: never modify original files.**
     - **`Landing / Modification` (requires explicit human authorization)**: Never modify real deliverables or convert a sealed debate into landing work until the user explicitly authorizes execution (record the user's exact phrase in post-header `AUTH_QUOTE` and scope in `AUTH_SCOPE`).
   - Keep **three permission boundaries** distinct: (a) filesystem read-only sandboxing, (b) explicitly permitted MCP write calls (such as `add_turn`), and (c) what private context may be sent to an external model. Read-only sandboxing alone never authorizes external data disclosure.

5. **Quota Protection by Role Boundary (Never by Gagging Rounds or Silently Downgrading)**
   - Never hard-cap a cross-vendor critic to 1 turn; default to `max_rounds=4, max_turns=12` and stop early upon substantive convergence or 1 full round without new evidence.
   - Never silently downgrade a user-specified model or thinking effort based on guessed quota limits. If usage metrics are unavailable, record `UNKNOWN`, and always distinguish per-turn delta from cumulative session usage.
   - Conserve external CLI critic quota through **role boundaries** and **Delta-Only resumption**: send a three-part separated opening brief (see Section 2), cap shell inspection stdout to **`<= 80` lines AND `<= 6 KB`** (never dump giant single-line JSON), keep the critic in read-only sandbox mode, and instruct resumed turns to send/read only new delta evidence instead of repeating broad scans or web searches.

---

## 2. Anti-False-Consensus Opening & Turn Contract

### Opening Brief (Anti-Anchoring 3-Part Split)
To reduce framing bias without heavy blind-answer orchestration, the proposer's Turn 1 brief MUST separate:
1. **Original Constraints**: Verbatim user requirements, safety/privacy limits, and hard acceptance boundaries.
2. **Locatable Primary Pointers**: Exact `file:line` references, commands, or primary URLs so the critic can verify raw evidence directly.
3. **Proposer's Interpretation & Plan**: Clearly labeled hypotheses, diagnosis, and proposed changes.

In response, the independent critic (`Wall`) MUST inspect **at least one adjacent falsification path outside the proposer's cited lines** (to catch cherry-picked line ranges or missing neighboring rules).

### Turn Contract (Every Turn After Turn 1)
Every turn after the opening proposal MUST explicitly include these 4 blocks (see [debate-turn-template.md](./resources/debate-turn-template.md)):

1. **Specific Refutations**: Accurately restate the counterpart's key assumption and cite concrete, testable flaws or counterexamples (with `file:line`, source links, or repro output).
2. **Evidence & Verification**: Distinguish **observed/executed evidence** from **logical inference**. Zero hand-waving or polite filler.
3. **Diff of Thinking (本轮修正清单)**: Explicitly state *"Because of refutation X, I changed point Y in my proposal."* (If zero revisions AND zero new evidence occur across a full round, stop immediately — do not spin empty turns.)
4. **Minority Dissent (with Reversal Conditions)**: Do not force artificial compromise on unconvinced risks. State the concrete reversal trigger: *"If condition X appears in practice, switch to alternative Y."*

---

## 3. Non-Voting Resolution & Minority Protection

> **Abolish simple majority voting.** Never let 2 same-vendor sessions outvote 1 independent cross-vendor critic (`2:1`). Record only three kinds of notes: unresolved risks, downstream-affecting decisions, and reusable lessons.

Apply these 4 tiers in strict order (full walkthrough & examples in [governance-and-veto.md](./references/governance-and-veto.md)):

1. **Verifiable Evidence First**: Any dispute settleable by running a test, minimal reproduction, parser/compiler check, or primary source verification is decided by evidence (0 votes + proof beats 2 votes).
2. **Minority Hard-Veto Criteria** (a single minority voice suffices when ALL conditions hold):
   - **Named Baseline**: Points to a concrete confirmed requirement, source/data constraint, contract, or safety/authorization boundary (not vague aesthetic adjectives).
   - **Verifiable Counterexample**: Gives a concrete trigger path / `file:line` / primary source proving factual error, evidence overreach, contract breakage, data loss, or policy violation.
   - **Key Boundary Question**: *"Do both options satisfy all confirmed constraints?"* If **YES** -> not a hard veto; move to Tier 3.
   - **Scope & Anti-Filibuster**: Freezes **only the affected slice** while unaffected work proceeds. Refuted counterexamples cannot be repeated unchanged. One full round with no new evidence terminates the dispute.
   - **2-Party (`mediated`) Safeguard**: The proposer **cannot** unilaterally declare its own counterproof valid to dismiss the critic's hard veto. In 2-party mode, a hard veto is lifted ONLY when the proposer **accepts the constraint and actually withdraws/removes the conflicting action** (or the vetoing critic verifies the concrete fix). Verbal promises to *"fix it later"* while keeping the conflicting action do **not** lift the veto; if material disagreement over key evidence remains, freeze only the disputed slice and escalate to the human (or an authorized independent `Door`).
3. **DRI Decision (Reversible Local Preferences)**: Once hard defects are cleared, the responsible lead decides reversible implementation/style details using `simple & reversible > over-engineering` and `existing convention > new invention`. Attach a 2–3 line minority note ONLY if it impacts downstream work.
4. **Stalemate Escalation**: If multiple rounds yield no new verifiable evidence and only pure value trade-offs remain, stop spinning and escalate to the human.

### Traceable Post-Synthesis Evidence Ledger & Protected Unique Outliers
Keep **who found it**, **who verified it**, and **who holds decision authority** strictly separate:
- Every decision-changing finding in the final synthesis should point back to its originating turn with `{turn pointer | key assumption | strongest counterexample | verification status}` (without copying private raw files into public summaries).
- Multiple models paraphrasing the same underlying source count as **1 piece of evidence**, never as multiple votes.
- A single model with a reproducible counterexample can overturn a claim. Unverified unique minority insights go into an explicit **"Open-to-Verify" checklist** — neither silently dropped by the synthesizer nor promoted to settled fact.

---

## 4. Escalation Boundary & Concise User Outputs

- **Two-Way Doors (reversible, local, within confirmed scope/budget/contracts)**: Resolve via Section 3 and log only material risks/lessons; do not interrupt the user.
- **One-Way Doors (escalate immediately if ANY of 5 red lines is hit)**:
  1. Changes user goal, scope, core methodology, or acceptance criteria.
  2. High-cost or irreversible action (altering original data, public API/schema/format contracts, security/privacy exposure, paid/public publishing).
  3. Breaks budget, quota, or protocol boundaries (e.g., heavy new dependencies).
  4. Unresolved minority hard veto with no clean fix.
  5. Multi-round pure value stalemate with zero new evidence.
- **Keep Outputs Minimal (Only 2 Formats)**:
  - **Pure open exploration** (no irreversible fork yet): deliver a **value-prioritized list** preserving verified takeaways and unverified `"Open-to-Verify"` outliers.
  - **Real One-Way Door trade-off or sign-off**: deliver a **Plain-Language Half-Page Decision Brief** — **never** dump raw multi-turn transcripts or walls of jargon/acronyms onto the user. If a filename or technical term is unavoidable, immediately explain what it controls in plain words. Keep it under **half a page**, in the **user's language**, using the fixed 4-section template in [decision-brief-template.md](./resources/decision-brief-template.md):
    1. **Where we are stuck** (1–2 plain sentences)
    2. **Options on the table** (Option A vs. Option B: what we do + upside + downside/risk)
    3. **The minority's core worry** (what could go wrong and under what exact trigger)
    4. **Recommendation & 1-line reply guide** (e.g., *"Reply 'A', 'B', or 'A but change item 2'"*)

---

## 5. Step-by-Step Debate Execution Checklist

1. **Preflight (read-only by default; cwd-independent)**:
   Run [debate_guard.py](./scripts/debate_guard.py) using the path to your installed skill directory (`<SKILL_DIR>`):
   ```bash
   python "<SKILL_DIR>/scripts/debate_guard.py" preflight
   # Optional explicit write probe (omitted by default to guarantee zero disk writes):
   python "<SKILL_DIR>/scripts/debate_guard.py" preflight --check-writable
   ```
2. **Confirm Dual Gate**: Verify both **model tier** and **thinking effort** with the user (Principle 2). Record provenance (`user-specified / self-reported` vs `runtime-verified`).
3. **Open Shared Thread**:
   - Use externalized state (`debate-hall-mcp` — setup and cross-vendor CLI orchestration in [cross-vendor-orchestration.md](./references/cross-vendor-orchestration.md)):
     ```text
     init_debate(
       thread_id="YYYY-MM-DD-<slug>",
       topic="<Review-Only | Plan-for-Exec>: <concise scope>",
       mode="mediated",    # "fixed" ONLY if 3 independent contexts exist
       octave_mode=False,  # note: upstream v0.5.0 get_debate still injects a System OCTAVE preamble
       max_rounds=4,
       max_turns=12
     )
     ```
   - *Verified upstream note*: In `debate-hall-mcp v0.5.0`, `get_debate` still prepends a `System` OCTAVE guidance block even with `octave_mode=False` (inspect actual returned text), and `close_debate(..., seal=true)` does **not** cryptographically sign the on-disk JSON file (turn SHA-256 covers `turns[]` only, not `synthesis`).
   - Without `debate-hall-mcp`, maintain a single external markdown/JSON thread file in a dedicated non-source directory so crashed sessions can resume cleanly.
4. **Iterate `Audit -> Refute -> Prove -> Revise`**:
   - Proposer posts the 3-part separated opening brief (constraints / `file:line` pointers / interpretation) plus proactive self-identified weak points.
   - Independent critic (`Wall`) challenges using the 4-part turn contract AND verifies at least 1 adjacent path outside the cited lines (read-only sandbox; research-verification on throwaway copies allowed anytime).
   - Optional neutral `Door` fact-checks citations on BOTH sides, separates hard defects from reversible preferences, and frames focused next-round questions.
   - Stop immediately on substantive convergence (no opposing hard defects left) OR 1 full round with no new evidence.
5. **Seal With First-Line, Unique, Bounded 3-Field Header**:
   Every `close_debate(thread_id="...", synthesis="...", seal=true)` synthesis MUST start on **line 1** (zero leading prose, examples, or Markdown wrappers) with these exact 3 bare header lines, followed by optional post-header authorization detail fields:
   ```text
   AUTH_STATUS: REVIEW_ONLY | UNAUTHORIZED | SCOPED_EXEC | AUTHORIZED
   OPEN_HARD_VETOES: NONE | <list of unresolved veto IDs>
   RESEARCH_VERIFICATION_STATUS: NONE | <summary of throwaway checks run & cleaned up>
   AUTH_QUOTE: "<exact user authorization phrase>"            # required for AUTHORIZED and SCOPED_EXEC
   AUTH_SCOPE: <exact files/modules/stages covered>           # required for EXEC_READY and SCOPED_EXEC
   AUTH_ALLOWED_ACTIONS: <explicitly permitted actions>       # required for SCOPED_EXEC
   AUTH_EXCLUDED_ACTIONS: <explicitly forbidden actions>      # recommended for SCOPED_EXEC
   ```
   - **Strict rules**:
     - `AUTH_STATUS` MUST be a bare enum ONLY (`REVIEW_ONLY`, `UNAUTHORIZED`, `SCOPED_EXEC`, or `AUTHORIZED`) — **never** append `(quote: "...")`, comments, or notes on the `AUTH_STATUS` line (putting `"authorized"` inline on a scoped line can even trick older validators!).
     - Put `AUTH_QUOTE`, `AUTH_SCOPE`, `AUTH_ALLOWED_ACTIONS`, and `AUTH_EXCLUDED_ACTIONS` on separate lines immediately after line 3. Never repeat header keys as standalone lines later in the synthesis body.
     - **`SCOPED_EXEC` fails closed by design**: `debate_guard.py check-thread --require-exec-ready` **always** exits non-zero (`NEEDS_HUMAN_SCOPE_CHECK`) for `SCOPED_EXEC` so a human verifies the planned action stays strictly inside `AUTH_SCOPE` / `AUTH_ALLOWED_ACTIONS`.
     - A thread with open hard vetoes MAY be sealed for the record, but **MUST NEVER** be converted into landing work (escalate via the half-page brief instead).
6. **Validate & Deliver**:
   - Run layered mechanical validation (`RECORD_VALID / SEAL_VALID / EXEC_READY`):
     ```bash
     # Validate record & seal structure
     python "<SKILL_DIR>/scripts/debate_guard.py" check-thread /path/to/thread.json

     # Check strict execution-gate preconditions (never auto-dispatch on exit 0 alone)
     python "<SKILL_DIR>/scripts/debate_guard.py" check-thread /path/to/thread.json --require-exec-ready

     # Diagnostic-only read of pre-v1.1 Markdown-formatted threads (NEVER grants EXEC_READY)
     python "<SKILL_DIR>/scripts/debate_guard.py" check-thread /path/to/old-thread.json --allow-legacy
     ```
   - **Verification boundary**: `debate_guard.py` verifies JSON schema, turn SHA-256 hashes (marking redacted/timestamp-less turns `unverifiable`), and strict seal header structure. It **cannot** prove `synthesis` integrity (outside the turn hash chain), session independence behind role labels, or that the human genuinely authored `AUTH_QUOTE`. Always verify authorization and action scope out-of-band before landing.
   - Deliver the value-prioritized list (open exploration) or **plain-language half-page decision brief** (One-Way Door) to the user.

---

## 6. Reference Library & Templates

- **Deep Governance & Veto Examples**: [references/governance-and-veto.md](./references/governance-and-veto.md)
- **Cross-Vendor Orchestration & Troubleshooting** (UTF-8/GBK crash fix, stale MCP env vars, CLI version drift, read-only MCP approvals, quota-safe resumption): [references/cross-vendor-orchestration.md](./references/cross-vendor-orchestration.md)
- **Sanitized Real-World Case Study** (2-round, 6-turn 3-vendor protocol self-stress-test): [references/case-study-self-audit.md](./references/case-study-self-audit.md)
- **Living Protocol Evolution Log & Template**: [references/protocol-evolution-log.md](./references/protocol-evolution-log.md)
- **Templates & Configs**: [debate-turn-template.md](./resources/debate-turn-template.md) | [decision-brief-template.md](./resources/decision-brief-template.md) | [reviewer-agents-snippet.md](./resources/reviewer-agents-snippet.md) | [mcp-config.example.json](./resources/mcp-config.example.json)
