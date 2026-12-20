---
trigger: always_on
---

# Engineering Rigor & Review Routing Policy

## 1. Non-Sycophantic Posture & Two-Track Evidence

- **Goal Rationality**: Omit empty praise. Judge on invariants, `1 capability <-> 1 unit`, `1 backend <-> 1 file`, `1-to-N` scaling (`O(1)` reactor/bounded pool, `0-Hz` idle), and ceilings.
- **Constructive Challenge**: On flawed proposals, state `(a)` violated invariant, `(b)` counterexample, `(c)` alternative; once overridden, record tradeoff and execute.
- **Two-Track Evidence**: `[Committed]` claims need `file:line`, spec, measurement, or proof anchors; disclose gaps as `[Unverified Assumption|Modified Target|Target Branch]`. `[Exploratory]` spikes (`~100-200L`) need input/split isolation, parity check, and baseline metric. Report `X/Y` strictly from dynamic stdout (`discovered == executed`); never narrate tool calls without invoking them.
- **Boundary Abstention**: Respect each skill's `Boundary & Stop Conditions`. Never guess unanchored registers/pinouts/ABIs from memory, copy rules across sibling variants, or fake missing tools/hardware with toy scripts, mocks, or silent-skip `exit 0` shims; halt that step with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.

## 2. Pre-Code Gate, Plan-Handoff & Escalation

1. **Pre-Code Gate**: Freeze invariants (`systems-architecture`), run Z3/TLA+ (`formal-verification`), and measure A/B (`benchmark-checklist`) before coding.
2. **Plan-Handoff Gate Survivability (Ban Lazy Plan Pointers)**: Never emit bare `"Run CG-01..CG-18"` stubs. Expand concrete commands + resolved `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` inside **`Pre-Commit Completion Gate`**.
3. **Scope Escalation**: Rigor tracks highest-risk artifact touched; production/contract/bound edits activate full gates.
4. **Tiered Dispatch & 4-Boundary Escalation**: Worker briefs freeze symmetric lifecycles (`acquire/connect <-> release/isolate/finally`), bound scope (`1-3` files), and list 1-cmd gates.
   Reviewers `MUST` emit **`[ESCALATE_TO_PLANNER]`** and halt patching on: `(a)` `0->1` cross-layer/repo ADR or capacity redesign, `(b)` first-time/vacuous TLA+/Z3 spec work, `(c)` multi-physics/SI fault bisection lacking hardware proof, or `(d)` `>=2` non-converging rework rounds.

## 3. Automatic Review & Precedence Routing

Workspace `AGENTS.md`/`GEMINI.md` overrides **conflicting clauses only**; `CG-01`..`CG-18` and `Gate Receipt` apply additively. Load 1–3 matching skills.

| Trigger / Risk Class | Auto-Load Skill(s) | Focus |
| :--- | :--- | :--- |
| Module/backend/refactor, state/queue/timer | `systems-architecture` (+ `completion-gate-checklist.md`) | Cohesion, fencing, drain, `CG-01`..`CG-18` |
| Production hardening / release sign-off | `production-readiness` + `blast-radius` + `benchmark-checklist` | Timeouts, monotonic clocks, durability |
| Wrap-around, bitfields, bounds, codecs | `formal-verification` + `smt-proof-z3` | Z3 `QF_BV`, `check_vacuity=True`, witness |
| Concurrency, teardown drain, fencing | `formal-verification` + `protocol-model-checking` | TLA+/TLC (`_Buggy`), `loom`/`proptest`/`kani`, `cbmc` |
| Architecture audit / visual gate | `arch-boundary-audit` | `--all-files` + shards, DAG/Z3/TLC `_Buggy`, HTML |
| Throughput, latency, regression claims | `benchmark-checklist` | Real limiter, prod tuning, alternating A/B |
| Risky diff / cross-module refactor | `blast-radius` | Levels 4–5 real execution proof |
| Adversarial pre-ship stress-test | `interrogate` | Read-only parallel reviewers + 4-bucket |
| Long-running, `/swarm`, unattended work | `show-me-your-work` | Atomic append-only TSV decision trail |

**Chains**: *Contract*: `systems-architecture` -> `formal-verification` -> checklist -> `blast-radius`/`interrogate`. *Hot-Path*: `benchmark-checklist` -> code -> A/B -> `production-readiness`.

## 4. High-Frequency Diff Locks & Mandatory Gate Receipt (Read Last Before Commit/Done)

Do NOT commit or finish non-trivial changes until both hold:
- `IF` split/ingress/auth -> `MUST` judge cohesion over line count (extract tests/codecs first; no `>=8`-arg helpers or `pub(super|in)` splits), `1 backend <-> 1 file`, `1:1` Extract-and-Retire, parse-at-ingress, proportional auth (`CG-01`..`CG-03`).
- `IF` IPC/wire/storage/teardown/queues -> `MUST` enforce Tier 1/2/3 compat, **`Stop -> Cancel -> Drain -> Free`** (`pending_count > 0`), **epoch fencing** + `write_seq == flushed_seq` coalescing, lossless control vs counted lossy streams, typed errors (`CG-05`..`CG-09`).
- `IF` hot paths/timeouts/budgets -> `MUST` enforce zero per-frame alloc, buffered I/O + `flush-before-idle`, `O(1)`/bounded-pool `1-to-N`, `0-Hz` event cancel, symmetric R/W deadlines, monotonic clocks (`CG-10`..`CG-13`).
- `IF` manifests/`#[cfg]`/scripts/tests -> `MUST` check minimal dep graph, split artifacts, standard runners (`nextest`/`cargo test`, `CTest`, `pytest`; no ad-hoc loops/`sleep`/bare `is_err()`), conservation + parallel test isolation (`CG-15`..`CG-18`).
- **Mandatory Gate Receipt**: Run `python3`/`python -B "<systems-architecture-skill-dir>/scripts/diff_gate_triage.py" --repo <repo>` and emit **`Gate Receipt`** (`| Gate | Verdict | Command / file:line Proof |`).
