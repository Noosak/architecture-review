---
name: blast-radius
description: "Find what a change could break outside the diff before it ships, and prove the key safety fact by running real code instead of prose. Use for 'blast radius of X', 'what could this break', reviewing any cross-module refactor, new feature touching shared state/queues/timers/IPC/teardown, or validating a risky diff."
---

# Blast radius

Find what a change breaks somewhere else before it ships. Listing direct callers is not the job — grep does that in a second. The job is finding the breakage grep will not show you.

## Do not trust your own writeup

A blast-radius writeup that sounds convincing is worthless on its own. Find the one or two facts the change's safety actually depends on, and prove them by running real code.

### Proof ladder

For each fact the change's safety depends on, push it as far down this list as is practical, and state explicitly which level you reached:

1. **You said so.** Worthless on its own.
2. **You pointed at the line.** A real `file:line`, or the dependency's own source.
3. **You showed the bad case cannot happen.** You walked the failure path step by step and proved it cannot reach the bug.
4. **You ran it.** A focused test or script that invokes the real code and fails loudly if your assumption is wrong.
5. **You reproduced it in the running system.** End-to-end execution against the real binary, service, or hardware.

## Steps

1. **Read the change.** Inspect the diff, the symbols it adds, changes, and deletes, and behavioral differences the diff does not spell out (check recent commits with `git log` / `git diff` if needed).
2. **Find the one fact it is safe because of.** Most risky-looking changes are safe because of one core invariant (for example, "this path only cleans up already-committed entries and never invalidates an active handle"). Spend your effort identifying and verifying that invariant rather than listing vague maybes.
3. **Look where grep stops.**
   - Inspect library source and pinned versions, lifecycle/teardown ordering, partial-init `k/N` reverse rollback without clobbering siblings, and concurrency/locking.
   - Check decoupled IPC or rolling device-host capability negotiation, persisted header formats (`magic/version/length/integrity`), cross-boundary error-class consumers, feature flags, and multi-hop callers.
   Check the full structural gate checklist ([completion-gate-checklist.md](../systems-architecture/references/completion-gate-checklist.md) `CG-01`..`CG-18`), especially:
   - forwarding wrappers omitting defaulted methods, variant dispatch missing cases, same-executor blocking deadlocks, self-clobbering guard resets, stale-epoch handle/slot ABA, and premature teardown freeing before drain;
   - wall-clock timeout regressions, lossy overwrite on discrete control channels, silent `let _ =` discards, symmetric mocks, bare `is_err()` / `sleep(...)` sync tests, and unexecuted modified build/audit scripts;
   - incomplete Extract-and-Retire `1:1` deduplication without compile-time asserts, non-optional heavy dependencies in minimal graphs, and split-artifact aliasing/linking regressions.
4. **Be honest about each risk.** Estimate likelihood and impact. Keep confirmed risks separate from checked-and-cleared items. Cite real `file:line` references; a search that finds nothing is still an answer — never invent a caller or API.
5. **Prove the key fact.** Run a targeted test, script, or real invocation and report the exact output.
6. **For large or cross-cutting changes**, fan out independent risk angles across parallel read-only subagents and merge their findings.

## What to hand back

- **What it does.** What changed, including non-obvious behavioral shifts.
- **The key safety fact.** State it, report which level on the proof ladder (1-5) you reached, and show the proof (or explicitly mark it **unproven**).
- **Confirmed risks.** Group and order by **`Stage 1 (Evaluation / Gate / Spec Benchmark) -> Stage 2 (Foundational Substrate / Core Runtime) -> Stage 3 (Business / Consumer Alignment)`** (and by severity *within* each stage, rather than flat severity-only lists): how each breaks, `file:line`, and how to verify or mitigate.
- **Cleared.** What you checked and why it is safe.
- **Before merging.** The cheapest targeted test or repro that catches the real risk; order multi-step remediation `Stage 1 -> Stage 2 -> Stage 3`.

## Boundary & Stop Conditions

- **Out of boundary**: Static caller tracing stops at dynamic dispatch, external binaries, third-party services, or physical hardware not executable in the local environment.
- **Forbidden wrong defaults**: Never invent callers or API behavior from memory, downgrade unproven claims to `safe`, or treat proof-ladder level 1 (`"you said so"`) as verification.
- **Fail-closed stop**: Mark unreachable external boundaries explicitly as **unproven** (`[BLOCKED_MISSING_PREREQ]` or `[OUT_OF_BOUNDARY]`) with the exact minimal check needed.
