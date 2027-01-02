# Phase 1/5 Triage Rubric

Apply whichever lenses fit the change. Trace concrete call paths (`file:line`) — never assert speculative bugs without a call chain. Leave test-runner harnesses to `simulation-testing` and release packaging to `production-readiness`.

## Correctness & Lifecycle
- **Edge cases & bounds**: empty inputs, null/nil, integer wrap/overflow, encoding, concurrent access.
- **Error taxonomy**: preserve `Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault` across FFI/IPC; flag silent `let _ =` / empty `catch` without an explicit drop counter.
- **Init rollback & teardown**: reverse `k/N` rollback without sibling clobber; symmetric attribute restore on `release`/`isolate` & mode switch; ban orphan threads/external aborts; verify level-triggered convergence and `Stop Admission -> Cancel -> Bounded Drain/Join -> Free`.
- **Fencing, clocks & backpressure**: monotonic `generation`/`epoch` fencing against ABA; local monotonic clocks only; credits published after commit; no lossy overwrite on discrete reliable control channels; ISR/held-lock/same-executor deadlock freedom.
- **Crash consistency**: durable state commits atomically (`write-temp -> fsync -> atomic rename` or A/B slots + integrity headers) and rejects torn writes.

## Root Causes vs. Symptom Patching
- Flag guards, shadow-state booleans, post-hoc reconciliation helpers, casts, or retry loops masking a broken peer or lower-layer contract.
- Flag stretched timeouts hiding blocking work, or prose warnings where types/compile-time asserts should enforce the invariant.
- Escalate broken base primitives or `>=2` sibling defects to `Act On — Evolve` or `Act On — Split / Step-Back` instead of prescribing local patches.

## Structural & Ownership Integrity
- **Single ownership & ingress**: `1` fact = `1` owner; validate untrusted wire/file/IPC inputs once at ingress (`offset+len`, bounds, traversal); match auth to declared threat tier.
- **Compatibility & cohesion**: delete internal dual-paths `1:1`; fail closed on decoupled IPC/wire mismatch; reject `*common*` sinks, multi-OS monoliths, shallow single-FSM fragmentation, re-export laundering, and silent wrapper/dispatch drops.

## Falsifiability of Evidence
- Verify claims against real local SDK/library/spec sources or compiled outputs rather than memory (`[BLOCKED_SPEC_UNANCHORED]` if missing).
- Reject mock-mirroring tests, bare `is_err()` checks, `sleep(...)` concurrency sync, skipped conditional branches (`[Unverified]`), and fake `exit 0` passes.
- Trace tainted inputs to sinks (injection, authz bypass, secret leaks, `TOCTOU`, asymmetric parse DoS) and cut dead/vestigial scaffolding.
