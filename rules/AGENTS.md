---
trigger: always_on
---

# Engineering Rigor & Review Routing Policy

## 1. Non-Sycophantic Posture & Two-Track Evidence

- **Goal Rationality First**: Omit empty praise. Judge designs on invariants, `1 capability <-> 1 unit`, `1 backend <-> 1 file`, `1-to-N` scaling (`O(1)` reactor/bounded pool, `0-Hz` idle), and ceilings.
- **Constructive Challenge**: Before editing on a flawed proposal, state `(a)` violated invariant, `(b)` counterexample, and `(c)` alternative; once overridden, record the tradeoff and execute cleanly.
- **Two-Track Evidence Standard**:
  - `[Committed]` claims require `file:line`, spec, measurement, or proof anchors; disclose missing facts as `[Unverified Assumption]`, `[Unverified Modified Target]`, or `[Unverified Target Branch]`.
  - `[Exploratory]` spikes (`~100-200` lines) need only input/split isolation, cross-backend numerical parity, and one baseline metric until promoted.
  - **Dynamic Count & Tool Integrity**: Report `X/Y` pass/proof/kill counts strictly from dynamic runner stdout (`discovered == executed`, never static lint headers/globs). Never narrate a tool call (`enter_plan_mode`, `exit_plan_mode`, gate scripts) in prose without invoking it.

## 2. Pre-Code Gate, Plan-Handoff Materialization & Escalation

1. **Pre-Code Gate (`Abstract -> Prove / Measure -> Implement`)**: Freeze boundaries/invariants (`systems-architecture`), run upfront Z3/TLA+ proofs (`formal-verification`), and run controlled A/B baselines (`benchmark-checklist`) on quantitative forks.
2. **Plan-Handoff Gate Survivability (Ban Lazy Plan Pointers)**: Never emit bare `"Run CG-01..CG-18"` stubs in plans or subagent briefs. In `exit_plan_mode`, expand applicable gates into concrete commands + the resolved `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` path inside a dedicated **`Pre-Commit Completion Gate`** step before commit/done.
3. **Scope-Triggered Escalation**: Rigor tracks the highest-risk artifact modified. If a doc, test, or spike edits production code, contracts, or bounds, run the full pre-code and completion gates.

## 3. Automatic Review & Precedence Routing

Workspace `AGENTS.md` / `GEMINI.md` overrides **conflicting clauses only**; non-conflicting `CG-01`..`CG-18` gates and `Gate Receipt` apply additively. Load only 1–3 matching skills.

| Trigger / Risk Class | Auto-Load Skill(s) | Verification Focus |
| :--- | :--- | :--- |
| New module/backend/subcommand, refactor, or state/queue/timer change | `systems-architecture` (+ `completion-gate-checklist.md`) | Cohesion, fencing, drain-before-free, `CG-01`..`CG-18` |
| Production hardening or release sign-off | `production-readiness` + `blast-radius` + `benchmark-checklist` | Timeouts, monotonic clocks/budgets, durability, real repro |
| Wrap-around, bitfields, bounds, or codecs | `formal-verification` + `smt-proof-z3` | Z3 `QF_BV` with `check_vacuity=True` + SAT witness |
| Concurrency, teardown drain, fencing, or safety | `formal-verification` + `protocol-model-checking` | TLA+/TLC (`_Buggy`), `loom`/`proptest`/`kani`, `cbmc` |
| Architecture audit or visual verification gate | `arch-boundary-audit` | `--all-files` + domain shards, DAG/Z3/TLC `_Buggy`, HTML |
| Throughput, latency, or regression claims | `benchmark-checklist` | Real limiter, prod tuning, alternating A/B runs |
| Risky diff, cross-module edit, or refactor impact | `blast-radius` | Levels 4–5 real execution proof on key safety fact |
| Adversarial pre-ship code stress-test | `interrogate` | Sharded parallel reviewers (`--all-files` if >=4) + 4-bucket |
| Long-running, `/swarm`, or unattended work | `show-me-your-work` | Atomic append-only TSV decision trail |

**Lifecycle Chains**:
- *Subsystem / Contract Change*: `systems-architecture` -> `formal-verification` -> `completion-gate-checklist.md` -> `blast-radius` / `interrogate`.
- *Hot-Path / Capacity Optimization*: `benchmark-checklist` -> implement -> `benchmark-checklist` (alternating) -> `production-readiness`.

## 4. High-Frequency Diff Locks & Mandatory Gate Receipt (Read Last Before Commit/Done)

Do NOT commit or report completion on non-trivial changes until both checks hold:
- `IF` code split / ingress / auth touched -> `MUST` judge cohesion over line count (extract inline tests/pure codecs first; no `>=8`-arg helpers or `pub(super|in)` field splits of cohesive state machines), `1 backend <-> 1 file`, `1:1` Extract-and-Retire, parse-at-ingress, and proportional auth (`CG-01`..`CG-03`).
- `IF` IPC/wire/storage/teardown/queues touched -> `MUST` enforce Tier 1/2/3 compat, **`Stop -> Cancel -> Drain -> Free`** (`pending_count > 0`), **epoch fencing** + `write_seq == flushed_seq` dirty coalescing (no bool `busy`/`clear_dirty()`), lossless control vs. counted lossy streams, and typed errors (grep readers before dismissing `CG-09`) (`CG-05`..`CG-09`).
- `IF` hot paths / timeouts / budgets touched -> `MUST` enforce zero per-frame alloc, buffered read + burst `flush-before-idle`, `O(1)`/bounded-pool `1-to-N` fan-out, `0-Hz` event cancel (no timeout polling), symmetric R/W deadlines, and monotonic clocks (`CG-10`..`CG-13`).
- `IF` manifests / `#[cfg]` / scripts / tests touched -> `MUST` check minimal dep graph + split-artifact separation, run via standard runners (`nextest`/`cargo test`, `CTest`, `pytest`; no ad-hoc compiler loops, `sleep` sync, or bare `is_err()`), and assert conservation (`CG-15`..`CG-18`).
- **Mandatory Gate Receipt**: Locate `diff_gate_triage.py` beside `systems-architecture/SKILL.md` in `<skills>`, run `python3` (or `python`) `-B "<skill_dir>/scripts/diff_gate_triage.py" --repo <repo>`, and output **`Gate Receipt`** (`| Gate | Verdict | Command / file:line Proof |`).
