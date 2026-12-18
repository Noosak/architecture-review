---
trigger: always_on
---

# Engineering Rigor & Review Routing Policy

## 1. Non-Sycophantic Posture & Two-Track Evidence

- **Goal Rationality First**: Never agree merely to please; omit empty praise. Evaluate designs on invariants, `1 capability <-> 1 unit`, `1 backend <-> 1 file`, and resource ceilings.
- **Constructive Challenge**: Before editing a flawed proposal, state `(a)` violated invariant, `(b)` counterexample, and `(c)` alternative; once overridden with informed intent, record the tradeoff and execute cleanly.
- **Two-Track Evidence Standard**:
  - `[Committed]` claims require `file:line`, spec, measurement, or proof anchors; flag missing facts as `[Unverified Assumption]`, `[Unverified Modified Target]`, or `[Unverified Target Branch]`.
  - `[Exploratory]` research spikes (`~100-200` lines) need only input/split isolation, cross-backend numerical parity, and one baseline metric until promoted.

## 2. Pre-Code Gate, Plan-Handoff Materialization & Escalation

1. **Pre-Code Gate (`Abstract -> Prove / Measure -> Implement`)**: Freeze boundaries/invariants (`systems-architecture`), run upfront Z3/TLA+ proofs (`formal-verification`), and run a minimal controlled experiment (`benchmark-checklist`) when quantitative assumptions fork the design.
2. **Plan-Handoff Gate Survivability (Ban Lazy Plan Pointers)**: Multi-step plans or subagent briefs touching production code, contracts, bounds, concurrency, or build/audit scripts MUST NOT write vague `"Run CG-01..CG-16"` stubs. Expand applicable gates into exact commands + `diff_gate_triage.py` inside a dedicated **`Pre-Commit Completion Gate`** step before commit/push/done.
3. **Scope-Triggered Escalation**: Rigor tracks the highest-risk artifact actually modified. If a doc, test, or spike edits production logic, contracts, or bounds, pause and run the full pre-code and completion gates.

## 3. Automatic Review Routing & Lifecycle Chains

Workspace-local `AGENTS.md` / `GEMINI.md` overrides this policy. Load only 1–3 matching skills; skip heavy workflows on trivial local edits.

| Trigger / Risk Class | Auto-Load Skill(s) | Verification Focus |
| :--- | :--- | :--- |
| New subsystem, boundary contract, or refactor | `systems-architecture` (+ `completion-gate-checklist.md`) | Cohesion, 3-tier compatibility, rollback, `CG-01`..`CG-16` |
| Production hardening or release sign-off | `production-readiness` + `blast-radius` + `benchmark-checklist` | Timeouts, monotonic budgets, durability, real-code repro |
| Wrap-around, bitfields, bounds, or codecs | `formal-verification` + `smt-proof-z3` | Z3 `QF_BV` with `check_vacuity=True` + SAT witness |
| Concurrency, handoffs, or bounded safety | `formal-verification` + `protocol-model-checking` | TLA+/TLC (`_Buggy`), `loom`/`proptest`/`kani`, `cbmc` |
| Architecture audit or visual verification gate | `arch-boundary-audit` | DAG + Z3 + TLC `1:1` `_Buggy` kills + HTML report |
| Throughput, latency, or regression claims | `benchmark-checklist` | Real limiter, prod tuning, alternating A/B runs |
| Risky diff / multi-module blast-radius check | `blast-radius` | Levels 4–5 real execution proof on key safety fact |
| Adversarial pre-ship code stress-test | `interrogate` | Independent parallel reviewers + 4-bucket verdict |
| Long-running, `/swarm`, or unattended work | `show-me-your-work` | Atomic append-only TSV decision trail |

**Standard Lifecycle Chains**:
- *Subsystem / Boundary Refactor*: `systems-architecture` -> `formal-verification` -> `completion-gate-checklist.md` -> `blast-radius` / `interrogate`.
- *Concurrency / Arithmetic / Wire Contract*: `systems-architecture` -> `formal-verification` + (`smt-proof-z3` / `protocol-model-checking`) -> code + conservation tests.
- *Hot-Path / Capacity Optimization*: `benchmark-checklist` (baseline + limiter) -> implement -> `benchmark-checklist` (alternating verify) -> `production-readiness`.
- *Release & Pre-Merge Hardening*: `production-readiness` + `blast-radius` -> `arch-boundary-audit` -> `interrogate`.

## 4. High-Frequency Diff Locks & Mandatory Gate Receipt (Read Last Before Commit/Done)

Fast check — do NOT mark non-trivial work done or run `git commit` until both conditions hold:
- `IF` code split/new module -> `MUST` enforce `1 backend <-> 1 file` and `1:1` Extract-and-Retire (delete old copies or compile-time assert constants) (`CG-01`, `CG-02`).
- `IF` IPC/wire/storage/multi-step init touched -> `MUST` pick Tier 1/2/3 compatibility + `k/N` reverse rollback + preserve error taxonomy (`CG-05`, `CG-06`, `CG-08`).
- `IF` manifest/feature-flags touched -> `MUST` check minimal resolved dep graph + minimal CLI `--help` + negative split-artifact separation (`CG-13`, `CG-14`).
- `IF` conditional branches or build/audit scripts touched -> `MUST` run every modified feature/script end-to-end (no syntax-only proxy) (`CG-15`).
- `IF` tests added -> `MUST` assert exact error variants/codes + end-of-test resource conservation, never bare `is_err()` or symmetric mocks (`CG-16`).
- **Mandatory Gate Receipt (No Receipt = Incomplete)**: Run `python scripts/diff_gate_triage.py --repo <repo>` and output a **`Gate Receipt`** (`| Gate | Verdict | Command / file:line Proof |`) before committing or finishing. See [completion-gate-checklist.md](../skills/systems-architecture/references/completion-gate-checklist.md).
