# Anti-False-Consensus Debate Turn Template

Use this structure for every turn **after** the opening proposal (Wind R2+, Wall R1+, Door R1+). Keep claims anchored in verifiable citations and omit polite filler.

```markdown
[Model: <Model Name> (<Effort Level>) | Provenance: <user-specified/self-reported | runtime-verified>]
## Round <N> — <Role: Wind | Wall | Door>

### 1. Specific Refutations
- **Target Claim**: <Accurately restate the counterpart's key assumption>
- **Flaw / Counterexample**: <Concrete failure path, logical contradiction, or primary source citing `file:line`>
- **Veto Status**: `HARD_VETO` (Baseline: <confirmed constraint>; Counterexample: <path>; Both satisfy constraints? NO) | `NON_BLOCKING`

### 2. Evidence & Verification
- **Observed / Executed**: <Exact test command, parser result, or file:line quote actually checked>
- **Inference (Unverified)**: <Explicitly label anything deduced rather than run>

### 3. Diff of Thinking (What Changed This Round)
- Because of `<counterpart point X>`, I revised `<my earlier point Y>` to `<new design Z>`.
- *(If zero revisions AND zero new verifiable evidence across a full round -> trigger early stop and escalate/seal.)*

### 4. Minority Dissent & Reversal Conditions
- **Preserved Objection**: <Risk you remain unconvinced about — do not force artificial compromise>
- **Reversal Condition**: If `<observable condition X>` occurs in practice, switch to `<alternative Y>`.
```

---

## Mandatory Seal Header (for `close_debate(..., seal=true)`)

Always end the final `synthesis` string with these three machine-checkable lines (validated by `scripts/debate_guard.py check-thread`):

```text
AUTH_STATUS: REVIEW_ONLY | UNAUTHORIZED | AUTHORIZED (quote: "<exact user phrase>")
OPEN_HARD_VETOES: NONE | <VETO-1, VETO-2>
RESEARCH_VERIFICATION_STATUS: NONE | <brief summary confirming original files untouched and throwaway copies cleaned>
```
