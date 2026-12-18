# Review Rubric

Review through whichever lenses apply. Align structural, lifecycle, and build-matrix checks with [completion-gate-checklist.md](../../systems-architecture/references/completion-gate-checklist.md) (`CG-01`..`CG-16`).

## Correctness

Does the code actually do what the intent says it should?

- Edge cases: empty inputs, nil/undefined, boundary values, concurrent access, integer wrap/overflow, string encoding.
- Error handling & taxonomy preservation (`CG-08`): are structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) preserved across layer/FFI/IPC boundaries rather than swallowed or flattened into opaque strings that corrupt retry/fail-stop logic?
- Idempotency & crash consistency (`CG-05`): what happens on retry or mid-write crash? Persisted storage/NVM must commit atomically (`write-temp -> fsync -> atomic rename` or A/B journaled slots with `magic/version/length/integrity` headers) and reject corrupt/mismatched headers.
- Partial-init rollback & clean reset (`CG-06`): if step `k/N` of multi-step initialization/attach fails or cancels, do earlier handles/threads/routes/leases roll back in reverse order without clobbering active siblings, and does teardown/re-init reset instance state completely?
- Concurrency, call context & serialization (`CG-09`): is shared mutable state structurally serialized, and can a non-blocking/ISR/lock-held caller reach a blocking wait or stall its unblocker on the same serial executor?
- Commit ordering & overhead-inclusive margins (`CG-07`): are state releases and credits published only *after* underlying side-effect commits, with overhead/post-allocation checks included?
- Unwired & self-clobbering guards (`CG-04`): does every defended guard have `>= 1` real production caller, without setup/reset overwriting it before consumption?
- Retry amplification, adaptive hysteresis & budget ordering (`CG-10`, `CG-11`): avoid `N x M` retry storms (single `RetryBudget` owner per causal chain), require `enter != exit` hysteresis on mode switches, keep inner waits strictly below enclosing lease/watchdog/health ceilings, and offload long blocking steps cleanly.
- Numerical, quantized & accelerator parity (`CG-12`): verify against a high-precision CPU reference and isolate `NaN`/`Inf`/subnormal poison.

Trace concrete execution paths (`file:line`), never assert "could be nil" without the call chain.

## Root Causes vs. Symptoms

Is the code fixing the actual problem or papering over a symptom? Inspect surrounding callers, callees, and sibling modules first.

- Guard clauses, type casts, or `Retry` loops masking a broken contract in a peer/lower layer.
- Stretched timeouts or ad-hoc staging buffers hiding synchronous blocking or capacity limits in an adjacent layer.
- Comments or conventions saying "don't do X" where a type constraint, compile-time assert, or structural check should enforce it.

## Structural Integrity

Does the code belong cleanly in the architecture?

- Boundary validation once at ingress; strict separation of orchestration from mechanism (`CG-01`).
- 3-tier compatibility discipline (`CG-05`):
  - Internal co-deployed interfaces: migrate callers and delete legacy dual-paths immediately.
  - Extract-and-Retire (`CG-02`): delete superseded copies after single-track or parallel extractions, or lock unavoidable lower-leaf mirrors with compile-time equality assertions.
  - Decoupled local IPC / rolling device-host wire contracts: explicit version/capability negotiation, defined unknown-field handling, and fail-closed mismatch errors.
- Wrapper forwarding & exhaustive dispatch (`CG-04`): no silent defaulted method drops or wildcard matches hiding unhandled variants.
- Anti-collapsing & transitive isolation (`CG-01`, `CG-03`): reject catch-all umbrella interfaces, horizontal multi-backend conditional monoliths (`1 backend <-> 1 dedicated unit`), domain parsers pushed into composition roots, skip-layer re-export laundering, global mutable callback hooks, and transitive config-macro or unguarded conditional ABI/layout leaks.

Do not penalize simple code for lacking abstraction; premature abstraction is worse than localized clarity.

## Verification

Can you tell the code works from real evidence rather than assumptions?

- Falsifiable oracles & conservation (`CG-16`): negative tests must assert the *exact* error variant/code (never bare `is_err()` or non-zero exit that passes on an early typo), concurrent/streaming tests must assert end-of-test resource/data conservation (`active_leases == 0`, `bytes_sent == bytes_verified`), and cross-layer contracts must use shared wire/schema fixtures instead of symmetric mocks.
- Minimal-profile & negative separation checks (`CG-13`, `CG-14`): verify optional heavy/lower deps are absent from the resolved minimal dependency graph, minimal CLI/API help stays consistent, and split deliverables are distinct files rather than aliased/hardlinked copies.
- Diff-to-gate & branch reachability (`CG-15`): compile and run conditionally-guarded targets, non-default features, cross-target conditional branches, and modified build/packaging/audit scripts end-to-end (disclose unrunnable targets as `[Unverified Modified Target]` / `[Unverified Target Branch]`).
- Real evidence over proxies: verify live values/outputs, synced source constants/docs, and actual artifacts from delegated work rather than self-reports.

## Complexity Budget

- Remove dead code, vestigial flags, single-caller speculative abstractions, and finished migration scaffolding; every option and feature must earn its weight.

## Security

Trace every tainted input to its sink:

- Injection sinks (SQL, shell, eval, CSV/TSV formula prefixes including leading whitespace, HTML/SVG).
- Auth/authz bypasses, leaked credentials/secrets/local user paths, TOCTOU races.
- Algorithmic-complexity / asymmetric DoS on size-valid inputs (`CG-12`: unkeyed hash collisions, superlinear backtracking, decompression bombs, slowloris partial-frame slot pinning).
