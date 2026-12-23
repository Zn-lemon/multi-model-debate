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

## Mandatory First-Line Seal Header (for `close_debate(..., seal=true)`)

Always **begin** the final `synthesis` string on **line 1** (zero leading prose, examples, or Markdown formatting) with these three machine-checkable lines (validated by `<SKILL_DIR>/scripts/debate_guard.py check-thread`), followed immediately by post-header authorization detail fields when applicable:

```text
AUTH_STATUS: REVIEW_ONLY | UNAUTHORIZED | SCOPED_EXEC | AUTHORIZED
OPEN_HARD_VETOES: NONE | <VETO-1, VETO-2>
RESEARCH_VERIFICATION_STATUS: NONE | <brief summary confirming original files untouched and throwaway copies cleaned>
AUTH_QUOTE: "<exact user authorization phrase>"            # required when AUTH_STATUS is AUTHORIZED or SCOPED_EXEC
AUTH_SCOPE: <exact target files/modules/stage>             # required for EXEC_READY and SCOPED_EXEC
AUTH_ALLOWED_ACTIONS: <explicitly permitted actions>       # required for SCOPED_EXEC
AUTH_EXCLUDED_ACTIONS: <explicitly forbidden actions>      # recommended for SCOPED_EXEC
```

> **Strict Format Rules:**
> - Keep `AUTH_STATUS` as a **bare enum only** — never put `(quote: "...")` or comments on the `AUTH_STATUS` line.
> - Do not repeat `AUTH_STATUS:`, `OPEN_HARD_VETOES:`, or `RESEARCH_VERIFICATION_STATUS:` as standalone lines later in the synthesis body.
> - `SCOPED_EXEC` always fails closed (`NEEDS_HUMAN_SCOPE_CHECK`) under `--require-exec-ready` so a human verifies the planned action fits `AUTH_SCOPE` / `AUTH_ALLOWED_ACTIONS`.
