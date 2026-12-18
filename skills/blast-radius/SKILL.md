---
name: blast-radius
description: "Find what a change could break somewhere else before it ships, beyond the diff, and prove the key safety fact by running real code instead of only writing prose. Use for 'blast radius of X', 'what could this break', or reviewing a risky diff."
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
3. **Look where grep stops.** Inspect library source and pinned versions, lifecycle/teardown ordering, concurrency/locking assumptions, wire formats, JSON/binary schemas, cross-repo or cross-service consumers, feature flags, and downstream callers multiple hops away.
   Check high-yield structural blind spots: forwarding wrappers omitting defaulted methods, variant dispatch tables missing new cases, same-executor blocking self-deadlocks, self-clobbering guard resets before consumption, unwired `0`-production-caller defenses, symmetric mocks hiding schema divergence, stale test assertions, conditionally-guarded targets/helpers touched by the diff that default test runs skip, modified build/packaging/audit scripts checked only for syntax rather than executed end-to-end, duplicated codecs/constants left behind after single-track layer extractions without compile-time equality assertions, optional heavy dependencies silently turning non-optional in minimal profiles, and split-artifact aliasing/linking regressions.
4. **Be honest about each risk.** Estimate likelihood and impact. Keep confirmed risks separate from checked-and-cleared items. Cite real `file:line` references; a search that finds nothing is still an answer — never invent a caller or API.
5. **Prove the key fact.** Run a targeted test, script, or real invocation and report the exact output.
6. **For large or cross-cutting changes**, fan out independent risk angles across parallel read-only subagents and merge their findings.

## What to hand back

- **What it does.** What changed, including non-obvious behavioral shifts.
- **The key safety fact.** State it, report which level on the proof ladder (1-5) you reached, and show the proof (or explicitly mark it **unproven**).
- **Confirmed risks.** How each breaks, `file:line`, likelihood/severity, and how to verify or mitigate.
- **Cleared.** What you checked and why it is safe.
- **Before merging.** The cheapest targeted test or repro that catches the real risk.
