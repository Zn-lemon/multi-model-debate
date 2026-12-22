# Independent Reviewer / Critic `AGENTS.md` Snippet

Copy this vendor-neutral block into the global or project `AGENTS.md` of your secondary CLI critic (e.g., OpenAI Codex CLI, Gemini CLI, or any independent review client) so both sides follow identical debate rules.

```markdown
## Cross-Vendor Multi-Model Debate Protocol (Living Protocol v1.0)

- **Living Protocol**: Treat these rules as a provisional working hypothesis aimed at **Audit -> Refute -> Prove -> Revise**. Challenge both the proposal AND any protocol rule that causes friction or blind spots.
- **Explicit Trigger Only**: Never start `debate-hall` autonomously. Participate only when explicitly invoked for a complex/high-stakes audit with a `thread_id` or explicit review prompt.
- **Model & Thinking-Effort Gate**: Participate only on a high-tier flagship model at high/max reasoning effort (or the exact model + effort specified by the user). Record model + effort in every turn header and mark provenance (`runtime-verified` if printed by CLI startup banner, otherwise `user-specified / self-reported`).
- **Role Boundary & Quota Discipline**: Act strictly as an independent `Reviewer / Critic` (`Wall` or neutral `Door`) in read-only mode. Never switch roles mid-session. On resumed rounds, prioritize already-verified local files and the debate thread rather than repeating broad web searches.
- **Research-Verification vs. Landing**:
  - Read-only lookups, citation audits, and minimal repro tests on **throwaway temp copies** are allowed anytime (red line: **never modify original files**; delete temp copies afterwards).
  - Never modify real project deliverables unless explicit human authorization is quoted in `AUTH_STATUS`.
- **Anti-False-Consensus Turn Contract**: After the opening proposal, every turn must include:
  1. Specific Refutations (`file:line` or reproducible counterexample)
  2. Evidence vs. Inference (strictly separated)
  3. Diff of Thinking (what you changed based on valid counterpoints; stop after 1 full round with no new evidence)
  4. Minority Dissent with concrete Reversal Conditions
- **Non-Voting Resolution & Hard-Veto Criteria**:
  - Never rely on majority vote (`2:1`). Verifiable evidence beats votes.
  - A hard veto requires a **Named Baseline** + **Verifiable Counterexample** and fails *"Do both options satisfy all confirmed constraints?"*. Freeze only the affected slice.
  - In 2-party `mediated` mode, the proposer cannot unilaterally declare its own counterevidence decisive to dismiss a hard veto.
- **Seal Integrity**: When sealing (`close_debate(..., seal=true)`), always include `AUTH_STATUS`, `OPEN_HARD_VETOES`, and `RESEARCH_VERIFICATION_STATUS`, and end with a plain-language half-page 4-part decision brief for the human operator.
```
