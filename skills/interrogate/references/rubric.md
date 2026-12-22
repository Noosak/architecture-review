# Review Rubric

Review through whichever lenses apply. Align structural, lifecycle, and build-matrix checks with [completion-gate-checklist.md](../../systems-architecture/references/completion-gate-checklist.md) (`CG-01`..`CG-18`).

## Correctness

Does the code actually do what the intent says it should?

- Edge cases: empty inputs, nil/undefined, boundary values, concurrent access, integer wrap/overflow, string encoding.
- Error handling, taxonomy & no silent discard (`CG-09`): preserve structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across FFI/IPC boundaries; flag silent `let _ =` / empty `catch` swallows lacking an explicit drop counter.
- Idempotency & crash consistency (`CG-05`): atomic commits (`write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers) rejecting torn writes.
- Partial-init rollback & Drain-Before-Free teardown (`CG-06`): reverse `k/N` init rollback without clobbering siblings; restore all mutated shared resource/pad/channel attributes symmetrically on `release`/`isolate` and mode switch; ban detached orphan threads; verify `Stop Admission -> Cancel -> Bounded Drain/Join -> Free Pools` shutdown order.
- Generation / Epoch fencing (`CG-07`): verify reusable slots, timers, and async handles bind monotonic `generation`/`epoch` fences so late callbacks fail/drop cleanly without ABA corruption.
- Control/data-plane separation, hot-path zero-alloc, `1-to-N` scaling & call context (`CG-10`):
  - Keep high-rate data paths free of per-packet heap alloc, formatting, and control locks.
  - Coalesce framed I/O (buffered read + burst `flush-before-idle`), scale `1-to-N` via `O(1)` reactor or bounded `M`-worker pool, and check ISR/held-lock/same-executor deadlock freedom.
- Monotonic clocks & clock-domain orthogonality (`CG-11`): flag wall-clock usage in timeouts/leases/backoffs and raw timestamp subtraction across unsynchronized clock domains.
- Backpressure honesty & commit ordering (`CG-08`): publish credits only after commit; ban `drop-oldest`/`drop-newest` on discrete control channels; require drop counters on lossy stream rings.
- Unwired guards, retry `RetryBudget`, hysteresis, timeouts & numerical parity (`CG-04`, `CG-12`, `CG-13`, `CG-14`): verify `>= 1` production caller, inner `<` outer timing, symmetric configurable `write_timeout`, `0-Hz` event cancel (no `<=250ms` timeout polling), `enter != exit` hysteresis, and CPU reference parity + `NaN`/`Inf` isolation.

Trace concrete execution paths (`file:line`), never assert "could be nil" without the call chain.

## Root Causes vs. Symptoms

Inspect callers, callees, and sibling modules before judging:
- Guard clauses, casts, or retry loops masking a broken contract in a peer/lower layer.
- Stretched timeouts or ad-hoc buffers hiding synchronous blocking or capacity defects elsewhere.
- Comments saying "don't do X" where a type constraint, compile-time assert, or check should enforce it.

## Structural Integrity

- Parse-at-ingress (`CG-03`): validate external wire/file/IPC inputs once at trust boundaries (`offset+len` overflow, bounds, traversal) into typed domains; verify threat-model proportionality (neither weak privileges nor phantom auth in exempt tiers).
- 3-tier compatibility & `1:1` Extract-and-Retire (`CG-02`, `CG-05`): delete internal dual-paths immediately; lock unavoidable cross-layer constant copies with compile-time asserts; negotiate versions fail-closed on decoupled IPC/wire peers.
- Anti-collapsing & transitive isolation (`CG-01`, `CG-03`): reject catch-all `*common*` sinks, single-file multi-OS monoliths (`1 backend <-> 1 file`), domain parsers in wiring roots, skip-layer re-export laundering, global mutable hooks, and transitive config-macro or ABI layout leaks.
- Wrapper forwarding & exhaustive dispatch (`CG-04`): no silent wrapper method drops or wildcard matches hiding missing variants.

## Verification (`CG-15`..`CG-18`)

- Sans-I/O seams & anti-sleep sync (`CG-18`): protocol/timing logic stays testable via deterministic clocks/vectors; flag fixed `sleep(...)` concurrency waits.
- Falsifiable oracles & conservation (`CG-18`): assert exact error variants/codes (never bare `is_err()`), end-of-test conservation (`active_leases == 0`, `bytes_sent == bytes_verified`), and shared real fixtures rather than symmetric mocks.
- Minimal-profile & split separation (`CG-15`, `CG-16`): resolved minimal dependency graph excludes optional heavy deps, minimal help matches behavior, and split binaries are distinct artifacts.
- Diff-to-gate & branch reachability (`CG-17`): run touched conditional features, cross-target branches, and modified build/audit scripts end-to-end (`[Unverified Modified Target]` / `[Unverified Target Branch]` if skipped); sync docs and formal anchors.
- Execution-hallucination & fake-pass shortcuts (`CG-17`, `CG-18`): flag unanchored cross-variant magic register/pin/ABI guesses (`[BLOCKED_SPEC_UNANCHORED]`), mock-only or toy-script substitutes for missing real solvers/hardware, and silent test skips or missing-tool `exit 0` fake passes.

## Complexity Budget

- Remove dead code, vestigial flags, single-caller speculative abstractions, and finished migration scaffolding.

## Security

Trace every tainted input to its sink: injection (`SQL`, shell, `TSV` formula prefixes including whitespace, `HTML`), privilege/authz bypasses, leaked credentials/local paths, `TOCTOU`, and asymmetric complexity DoS (`CG-14`).
