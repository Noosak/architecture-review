---
name: interrogate
description: "Run an adversarial multi-reviewer code review or deep defect audit to stress-test changes/codebases and surface blind spots. Use for 'interrogate', 'adversarial review', 'deep defect analysis/audit', 'codebase audit', 'challenge this', 'stress test this code', 'find blind spots', or 'tear this apart'."
---

# Interrogate

On explicit review/audit requests, spawn independent adversarial reviewers, emit the structured verdict below, and do NOT auto-apply changes unless asked.
On Phase 1 implementation intake, single-item tasks over a sound base proceed directly to Phase 2/3 without reviewer fan-out; halt for user alignment only when `Split / Step-Back` triggers.

## Step 1. Scope
Identify what to review: specific files/diff, or `git diff` / `git diff main...HEAD` for the changeset, plus surrounding callers/invariants/contracts needed to verify behavior.
For independent submodules or long-lived branches, verify remote drift read-only (`git ls-remote --heads origin <branch>` vs `HEAD`, or mark `[Unverified]` if offline); never run `git fetch`/`pull`/`checkout` during review.
Optional (large diffs / long sessions): run `python -B <plugins_root>/scripts/skill_recall.py --git-diff <repo>` to refresh Top-3 relevant cross-domain pitfalls into recency context before judging (fail-soft when offline; never blocks).

## Step 2. Intent
Before spawning reviewers, state the intent in one clear paragraph from the user's message, commit messages, and code. Clarify with the user first if intent is ambiguous.

## Step 3. Spawn Reviewers
For large multi-subsystem or multi-repo audits (`>= 4` subsystems), do not shard purely by horizontal directory or single active caller:
- Pair `3-4` narrow module/layer shards (`<= 5` modules per shard) with `1-2` orthogonal vertical-seam and external-consumer reviewers plus `1` formal/build-gate reviewer.
- Vertical/consumer reviewers audit public library/trait/wire contracts across all exported variants (including branches unused by the local caller and real external peer/driver/silicon rules) and trace cross-thread/core/carrier lifecycles end-to-end.
- For Rust/C/C++ codebases, define a read-only MCP reviewer (`define_subagent` with `EnableMCPTools=true, EnableWriteTools=false`) so reviewers navigate via `serena`/`fw_context` and targeted line-range reads instead of whole-file reading large sources.

For routine single-bug intake, triage on main without spawning reviewers; reserve multi-reviewer fan-out for explicit reviews/audits or `>= 2` sibling/tangled subsystems.
For focused diffs, launch 2 independent read-only reviewers in parallel (strictly read-only: `0` `git add`/`commit`/`stash`/`checkout`, `0` in-tree build outputs or temp files):
- **Reviewer A (Deep correctness & architecture)**: `Model: "inherit"` — focus on invariants, concurrency/teardown/epoch safety, boundary contracts, and hot-path determinism.
- **Reviewer B (Adversarial edge cases & regressions)**: `Model: "inherit"` by default — focus on regression paths, error-taxonomy preservation, input/security bounds, test falsifiability, and maintainability traps.

Read `references/reviewer-prompt.md`, `references/rubric.md`, and `references/code-quality-review.md`, and pass each reviewer: the stated intent, diff or file contents, relevant native check output (`git diff`, compiler/test/solver logs), the `1-3` routed domain `SKILL.md` paths matching touched files, and both rubrics.

**Optional Domain Lens (Cross-Boundary / Hot-Path Changes Only)**: Append a short check on (1) cross-repo wire/ABI compatibility, (2) bounded queues/allocations/memory budgets, and (3) anchored Z3/TLA+ invariants or `blast-radius` proof-ladder gaps.

## Step 4. Synthesize
Merge duplicate findings and note which reviewer(s) raised each one. Independent agreement across reviewers is the highest signal; note disagreements explicitly.

## Step 5. Lead Judgment
Read `references/lead-judgment.md` and place every finding into the buckets below with source reviewer(s) and a one-line rationale:
- **Act On — Split / Step-Back (Foundation Cracked)** (omit if empty): When findings expose an unsound substrate or multi-module shadow state, halt upper patching, expand sibling root search, split bottom-up issues (`substrate -> hub -> consumer`), and route to Phase 2 empirical anchoring (`tdd`) with user alignment.
- **Act On — Evolve** (omit if empty; hand off 1 ownership unit at a time to Phase 3 `systems-architecture` after Phase 2 fail-before confirmation): Structural clusters with stable IDs (`E1`, `E2`, ...), `file:line`, failure path, and violated invariant/weak primitive. Do NOT prescribe line-by-line local patches during discovery.
- **Act On — Seal**: Local fixes where the owning primitive is sound and zero cross-layer state or bypass flags are added; order by `gate/spec -> substrate -> consumer` (severity within each stage) and route to Phase 2/4 (`tdd` fail-before -> fix).
- **Consider**: Legitimate tradeoffs worth the user's attention, not obvious blockers.
- **Noted**: Technically valid but low-impact right now.
- **Dismissed**: Wrong, hypothetical, nitpicky, or missing context — explain why concisely.

When an audit produces cross-layer `Act On — Evolve` directions or a multi-slice roadmap (`>= 3` slices), falsify the dependency order before freezing it:
- Verify that every slice targets one cohesive ownership unit (`substrate -> hub -> consumer`), does not break layer DAG, cross-core/ISR, or teardown invariants, and keeps submodule pointers, formal anchors, and co-sim binaries green.

## Output Format
- **Intent** (one paragraph)
- **Reviewers** (roles + finding counts)
- **Act On — Split / Step-Back** (omit if empty; cracked substrate / sibling roots + ordered issue split)
- **Act On — Evolve** (omit if empty; `E1..Ek`: `file:line`, failure path, violated invariant/primitive, reviewer(s))
- **Act On — Seal** (grouped `gate/spec -> substrate -> consumer`; location, problem, reviewer(s), why it matters)
- **Consider** (location, problem, tradeoff)
- **Noted** (brief list)
- **Dismissed** (brief rationale)
- **Agreement Map** (where reviewers agreed or diverged)

## Boundary & Stop Conditions
- **Out of boundary**: Read-only adversarial review cannot mutate target repos, run destructive hardware tests, or replace formal proofs and live measurements.
- **Forbidden wrong defaults**: Never approve a diff by guessing multi-variant hardware/protocol specs from memory or prescribing local patches for broken cross-layer contracts.
- **Fail-closed stop**: Emit `[BLOCKED_SPEC_UNANCHORED]` when specs/datasheets/captures are missing, `[BLOCKED_MISSING_PREREQ]` when required tools/artifacts are unavailable, or `[OUT_OF_BOUNDARY]` for unverified hardware behavior.
