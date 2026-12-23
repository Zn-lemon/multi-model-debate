# Decision Governance, Hard-Veto Criteria & Escalation Rubric

This reference expands Sections 3–4 of `SKILL.md` with concrete boundary walkthroughs tested in real cross-vendor debates.

---

## 1. Why Simple Majority Voting Fails in Multi-Model Teams

Suppose a developer opens two sessions on Vendor A's flagship model and invokes one independent critic on Vendor B's model. A simple majority vote (`2:1`) is structurally biased:

- Same-vendor models share pretraining blind spots, phrasing preferences, and reasoning shortcuts.
- A majority vote rewards correlated confidence rather than verifiable truth.
- Worse, forcing artificial consensus destroys valuable early warnings that would have saved days of rework.

Therefore, **votes carry zero weight**. Decisions follow the **Non-Voting 4-Tier Resolution Ladder**.

---

## 2. The Non-Voting 4-Tier Resolution Ladder

### Tier 1 — Verifiable Evidence First
Whenever a claim can be settled by executing a test, writing a minimal reproduction script on a throwaway copy, running a parser/typechecker, or reading a primary source/documentation line:
- **Evidence decides immediately** (0 votes + reproducible proof overrides 2 votes).
- Do **not** write a minority report for disagreements already settled by verifiable testing.

### Tier 2 — Minority Hard-Veto Criteria
A single dissenting voice (even 1 against 2) holds a **blocking hard veto** ONLY when ALL of the following hold:

1. **Named Baseline**: Cites a concrete, confirmed constraint — e.g., primary data/citations/methodology, explicit user requirement, public API/schema contract, runtime invariant, security/privacy boundary, or authorization rule. *(Vague aesthetic words such as "more elegant" or "cleaner style" do NOT qualify.)*
2. **Verifiable Counterexample**: Supplies an exact `file:line`, source quotation, or reproducible failure path showing expected vs. actual harm (factual distortion, evidence overreach, contract violation, crash, silent data loss, or unauthorized mutation).
3. **The Constraint Satisfaction Test**: Ask directly:
   > **"Do both options satisfy all confirmed constraints?"**
   - If **YES** -> not a hard veto; downgrade to Tier 3 (reversible preference).
   - If **NO** -> valid hard veto.

**Operational guardrails against veto abuse (anti-filibuster):**
- **Localized freeze**: A hard veto freezes **only the affected slice**; unaffected analysis or design continues.
- **No zombie counterexamples**: Once a counterexample is factually refuted, it cannot be re-raised unchanged.
- **1-round clock**: One full round with zero new verifiable evidence ends the dispute.
- **2-party (`mediated`) non-self-adjudication**: When only two parties exist (no independent `Door`), the proposer may fix the flaw or submit counterevidence, **but may NOT unilaterally declare its own counterevidence decisive** to override a documented hard veto. A hard veto is lifted in 2-party mode ONLY when the proposer **accepts the constraint and actually withdraws/removes the conflicting action** (or the vetoing critic verifies the concrete fix). Verbal promises to *"fix it later"* while keeping the conflicting action do **not** lift the veto. If both parties still dispute the same concrete evidence, freeze only that slice and escalate to the human (or request an independent third-context `Door`).

#### Concrete Walkthrough: Hard Veto vs. Reversible Preference

| Case | Named Baseline | Verifiable Counterexample | Do Both Satisfy Confirmed Constraints? | Ruling |
| :--- | :--- | :--- | :--- | :--- |
| **A. Scientific evidence overreach**: Draft states *"X causes Y"* while the underlying dataset/paper only reports observational correlation with no causal identification. | Research integrity constraint: preserve original experimental conditions and evidence strength. | Exact section/line + source table showing correlational analysis only. | **NO** — asserting causation violates evidence strength. | **Valid Hard Veto.** Freeze that claim and downstream conclusions until downgraded to correlation or backed by causal evidence. DRI cannot dismiss as "writing style." |
| **B. Pure prose preference**: Active vs. passive voice, or ordering background before motivation, while preserving all facts and formatting guidelines. | None breached. | Both versions are factually accurate and pass template rules. | **YES** — both satisfy every confirmed constraint. | **Not a Hard Veto.** Downgrade to Tier 3; DRI decides immediately without disturbing the user. |

> **Why we rejected closed defect checklists:** Early drafts tried listing 4 fixed categories of hard defects (data loss, crash, security, explicit goal violation). Real self-auditing proved that a closed 4-item list misses domain-critical failures like *scientific evidence distortion* (Case A above). The open baseline + counterexample + constraint-satisfaction test handles both software engineering and research/writing cleanly.
>
> **Living-protocol watchpoint (preserved minority note):** If a critic ever abuses vague style phrases inside a project brief (e.g., *"keep prose concise"*) to trigger fake vetoes, add an explicit exclusion clause disallowing unmeasurable aesthetic adjectives as baselines.

### Tier 3 — DRI Decision (Reversible Local Preferences)
Once all hard vetoes are cleared, the Directly Responsible Individual (DRI — the lead session or neutral `Door`) settles local, reversible choices using two tie-breakers:
1. **Simple & reversible > over-engineered**
2. **Existing project convention > new invention**

Attach a concise 2–3 line **Minority Report + Reversal Condition** ONLY if the decision affects downstream work or future maintenance.

### Tier 4 — Stalemate Escalation
If a full round passes with no new verifiable evidence and the remaining disagreement is a pure value trade-off (e.g., speed vs. maximum rigor, minimal MVP vs. future extensibility), stop debating immediately and issue a **Plain-Language Half-Page Decision Brief**.

### Traceable Evidence Ledger & Protected Unique Outliers
- Keep **who discovered a finding**, **who verified it**, and **who holds decision authority** distinct.
- In final syntheses, link each decision-changing finding back to its originating turn with `{turn pointer | key assumption | strongest counterexample | verification status}` (never copy private source dumps into public summaries).
- Multiple models repeating or paraphrasing the same primary source count as **1 piece of evidence**, not multiple confirming votes.
- A single verifiable counterexample can overturn a claim; a unique but unverified minority insight belongs in an explicit **"Open-to-Verify" checklist** — neither silently dropped by the synthesizer nor promoted to settled fact.
- Keep user outputs to **two minimal formats**: a **value-prioritized list** for pure open exploration, and a **fixed 4-part plain-language half-page decision brief** when a real One-Way Door trade-off requires human sign-off.

---

## 3. Two-Way Doors vs. One-Way Doors (5 Objective Red Lines)

- **Two-Way Door (Self-resolve + minimal log, zero user interruption):**
  Reversible local details (naming, internal structure, test style, low-risk formatting) that do not alter user goals, public contracts, original data, or budgets.

- **One-Way Door (Pause & escalate immediately if ANY 1 of 5 red lines triggers):**
  1. **Goal / Scope / Criteria Shift**: Alters the user's objective, core thesis/methodology, or acceptance criteria.
  2. **High-Cost / Irreversible / External Action**: Deletes or mutates original data, alters public schemas/APIs/formats, touches security/privacy/credentials, publishes publicly, or incurs meaningful cost.
  3. **Budget / Policy Breach**: Adds heavy dependencies, violates tool/protocol boundaries, or dramatically increases external model quota usage.
  4. **Unresolved Hard Veto**: A valid hard counterexample cannot be cleanly patched without breaking another requirement.
  5. **Multi-Round Pure Value Stalemate**: No new evidence after a full round; choice is strictly a human value judgment.

**Anti-Noise Batching:** Interrupt the user immediately **only** for One-Way Doors blocking the main path. Batch non-blocking confirmations at phase milestones.

---

## 4. Logging Hygiene (What to Record vs. Skip)

To prevent bureaucratic bloat, record **only three things**:
1. **Unresolved risks** (including minority reports with concrete reversal triggers).
2. **Downstream-affecting decisions** (decisions that constrain later work or other sessions).
3. **Reusable lessons** (real tool bugs, false assumptions refuted by tests, or protocol improvements).

Skip formal dissent logs for minor disagreements already settled by tests or primary documentation.
