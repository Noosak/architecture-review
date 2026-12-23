---
name: blast-radius
description: "Find what a change could break outside the diff before it ships, and prove the key safety fact by running real code instead of prose. Use for 'blast radius of X', 'what could this break', reviewing any cross-module refactor, new feature touching shared state/queues/timers/IPC/teardown, or validating a risky diff."
---

# Blast Radius

Find what a change breaks somewhere else before it ships. Listing direct callers is not the job — grep does that in a second. The job is finding the breakage grep will not show you.

## Proof Ladder
Do not trust persuasive prose alone. Push each fact the change's safety depends on as far down this list as practical, and state explicitly which level you reached:
1. **You said so.** Worthless on its own.
2. **You pointed at the line.** A real `file:line`, or the dependency's own source.
3. **You showed the bad case cannot happen.** Walked the failure path step by step and proved it cannot reach the bug.
4. **You ran it.** A focused test or script that invokes real code and fails loudly if the assumption is wrong.
5. **You reproduced it in the running system.** End-to-end execution against the real binary, service, or hardware.

## Steps
1. **Read the change.** Inspect the diff, added/changed/deleted symbols, and behavioral shifts the diff does not spell out (`git log` / `git diff`).
2. **Find the one fact it is safe because of.** Identify the core invariant the change relies on (e.g., "this path only cleans up already-committed entries and never invalidates an active handle").
3. **Look where grep stops.**
   - Inspect library source/pinned versions, lifecycle/teardown ordering, partial-init `k/N` reverse rollback without clobbering siblings, and concurrency/locking.
   - Check decoupled IPC or rolling device-host capability negotiation, persisted header formats (`magic/version/length/integrity`), cross-boundary error-class consumers, feature flags, and multi-hop callers.
   - Check forwarding wrappers omitting defaulted methods, variant dispatch missing cases, same-executor blocking deadlocks, self-clobbering guard resets, stale-epoch handle/slot ABA, and premature teardown freeing before drain.
   - Check wall-clock timeout regressions, lossy overwrite on discrete control channels, silent `let _ =` discards, symmetric mocks, bare `is_err()` / `sleep(...)` sync tests, and minimal dependency graph exclusions.
4. **Be honest about each risk.** Estimate likelihood and impact; keep confirmed risks separate from checked-and-cleared items. Cite real `file:line` references — never invent a caller or API.
5. **Prove the key fact.** Run a targeted test, script, or real invocation and report the exact output.
6. **Fan out for large changes.** Split independent risk angles across parallel read-only subagents and merge findings.

## What to Hand Back
- **What it does**: behavioral changes including non-obvious shifts.
- **The key safety fact**: state it, proof-ladder level reached (1–5), and exact proof (or explicitly **unproven**).
- **Confirmed risks**: ordered `gate/spec -> substrate -> consumer` (severity within each stage), with `file:line` and mitigation.
- **Cleared**: what you checked and why it is safe.
- **Before merging**: cheapest targeted test or repro catching the real risk.

## Boundary & Stop Conditions
- **Out of boundary**: Static caller tracing stops at dynamic dispatch, external binaries, third-party services, or physical hardware unavailable locally.
- **Forbidden wrong defaults**: Never invent callers or API behavior from memory, downgrade unproven claims to `safe`, or treat proof-ladder level 1 as verification.
- **Fail-closed stop**: Mark unreachable external boundaries explicitly as **unproven** (`[BLOCKED_MISSING_PREREQ]` or `[OUT_OF_BOUNDARY]`) with the minimal check needed.
