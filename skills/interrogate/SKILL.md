---
name: interrogate
description: "Run an adversarial multi-reviewer code review to stress-test changes and surface blind spots. Use for 'interrogate', 'adversarial review', 'challenge this', 'stress test this code', 'find blind spots', or 'tear this apart'."
---

# Interrogate

Spawn independent adversarial reviewers to challenge code changes, then synthesize a pragmatic senior-engineer verdict. Do NOT auto-apply changes unless the user asks after seeing the verdict.

## Step 1. Scope

Identify what to review from context:

- If the user points at specific files or a diff, use that.
- If on a feature branch or dirty working tree, gather `git diff` (and/or `git diff main...HEAD`) for the full changeset.
- Include any surrounding context files the reviewers need to trace callers, invariants, or contracts.

## Step 2. Intent

Before spawning reviewers, state the intent in one clear paragraph from the user's message, commit messages, and code. If you are unsure about the intent, clarify with the user first.

## Step 3. Spawn Reviewers

Run `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py --repo <repo>` upfront on **every** review (`--base <rev>` for committed branch diffs; `--all-files` when auditing `>= 4` subsystems).
For full-repo or multi-subsystem audits (`>= 4` subsystems), shard read-only review across `3–4` disjoint domain/layer reviewers (`<= 5` modules per shard) plus `1` formal/build-gate reviewer instead of single-context skimming.

Launch 2 independent read-only reviewers in parallel for focused diffs (e.g., via read-only research subagents or parallel verifier workers):
- **Parallel Conflict Isolation**: Reviewers operate strictly read-only on the target repository (`0` `git add`/`commit`/`stash`/`checkout`, `0` in-tree build outputs or temp files; redirect any scratch output to OS `TEMP`).

- **Reviewer A (Deep correctness & architecture)**: `Model: "inherit"` (focus on invariants, concurrency/teardown/epoch safety, boundary contracts, and hot-path determinism).
- **Reviewer B (Adversarial edge cases & regression modes)**: `Model: "inherit"` by default (focus on regression paths, error-taxonomy preservation, input/security bounds, test falsifiability, and maintainability traps; pass another model only if the user explicitly requests cross-model review or inside `/swarm`).

Read `references/reviewer-prompt.md`, `references/rubric.md`, and `references/code-quality-review.md`, and fill in the template for every reviewer with:
- the stated intent, diff or file contents, and `diff_gate_triage.py` output (`{TRIAGE_OUTPUT}`);
- the `1–3` routed domain `SKILL.md` paths matching the touched files (`{ROUTED_SKILL_PATHS}` from `AGENTS.md` / domain routing tables);
- both rubrics.

**Optional Domain Lens (High-Risk Systems Changes Only)**: When the diff crosses repository/protocol wire boundaries or touches hot-path memory/latency budgets, append one short domain checklist to Reviewer A's prompt covering:
- (1) cross-repo wire/ABI compatibility;
- (2) bounded queues/allocations/memory budgets;
- (3) links to any anchored Z3/TLA+ invariants (`arch-boundary-audit`) or `blast-radius` proof ladder gaps.
Skip this lens for routine local edits.

## Step 4. Synthesize

When all reviewers return, merge findings that describe the same underlying issue and note which reviewer(s) raised each one. Independent agreement across reviewers is the highest signal. Note explicit disagreements as context for the verdict.

## Step 5. Lead Judgment

Act as the lead reviewer — a pragmatic senior engineer, not a passive aggregator. Read `references/lead-judgment.md` and place every finding into one of four buckets with the source reviewer(s) and a one-line rationale:

- **Act On**: Real issues affecting correctness, security, performance, or maintainability given the actual goals; would block shipping.
  - Group and order `Act On` findings and multi-step remediations by **`Stage 1 (Evaluation / Gate / Spec Benchmark) -> Stage 2 (Foundational Substrate / Core Runtime) -> Stage 3 (Business / Consumer Alignment)`** (and by severity *within* each stage), rather than flat severity-only lists.
  - Tag **`[ESCALATE_TO_PLANNER]`** and stop patch loops when a finding requires: `(a)` `0->1` cross-layer/repo ADR or capacity redesign, `(b)` first-time TLA+/Z3 spec authoring or vacuity repair, `(c)` multi-physics/power/SI fault bisection without hardware proof, or `(d)` `>=2` non-converging rework rounds.
- **Consider**: Legitimate tradeoffs worth the user's attention, but not obvious blockers.
- **Noted**: Technically valid but low-impact or context-dependent right now.
- **Dismissed**: Wrong, hypothetical, nitpicky, or missing codebase context — explain why so the user can override if desired.

## Output Format

### Intent
> [Stated intent paragraph from Step 2]

### Reviewers
- Reviewer A ([model/role]): [N findings]
- Reviewer B ([model/role]): [N findings]

### Act On
[Group and order by `Stage 1 (Evaluation / Gate / Spec Benchmark) -> Stage 2 (Foundational Substrate / Core Runtime) -> Stage 3 (Business / Consumer Alignment)`, then severity within each stage. Each: location, problem, which reviewer(s) raised it, why it matters.]

### Consider
[Each: location, problem, tradeoff.]

### Noted
[Brief list.]

### Dismissed
[Each with a brief rationale.]

### Agreement Map
[Where reviewers agreed or diverged, and what that pattern reveals.]

## Boundary & Stop Conditions

- **Out of boundary**: Read-only adversarial review cannot mutate target repos, run destructive hardware tests, or replace formal solver proofs and live measurements.
- **Forbidden wrong defaults**: Never approve a diff by guessing multi-variant hardware/protocol specs from memory, skipping `diff_gate_triage.py`, or prescribing local patches for broken cross-layer contracts.
- **Fail-closed stop**: Emit `[ESCALATE_TO_PLANNER]` on the 4 escalation boundaries, and `[BLOCKED_SPEC_UNANCHORED]` when correctness hinges on missing specs, datasheets, or captures.
