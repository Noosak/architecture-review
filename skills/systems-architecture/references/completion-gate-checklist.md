# Per-Item Completion Gate Checklist (Canonical SSOT)

Run `python "<architecture-review>/scripts/diff_gate_triage.py" --repo <repo>` before any non-trivial commit or completion claim, verify every triggered gate below, and emit the **Gate Receipt** table at the bottom. Skip only `[Exploratory]` research spikes that have not touched committed modules, contracts, bounds, or lifecycle code.

## A. Structural Cohesion & Boundary Hygiene

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-01` | New module, driver/OS backend, catch-all filename, >800L code file, or wiring root | Enforce `1 capability <-> 1 unit` and `1 backend <-> 1 dedicated file` under a thin facade; keep composition roots declarative without domain parsers/engines or skip-layer re-export laundering. |
| `CG-02` | Extracted constants/codecs/helpers, parallel tracks, or duplicate symbol warnings | Delete superseded copies (`1:1` Extract-and-Retire) and re-point callers; where strict layer rank forbids import, lock mirrored constants with compile-time equality asserts. |
| `CG-03` | Public headers/traits/types, `#[cfg(...)]` / `#ifdef`, or build-config structs | Confirm public interfaces never transitively pull forbidden sibling domains, raw global config macros, or unguarded conditional ABI/layout fields across translation units. |
| `CG-04` | Trait/adapter wrappers, capability enums/switches, or defense flags | Explicitly forward defaulted wrapper methods, match variants exhaustively, and verify `>= 1` non-test production caller per defended hook with no self-clobbering pre-use reset. |

## B. Lifecycle, Compatibility & Error Contracts

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-05` | Internal interfaces, daemon/device IPC wire frames, or persisted storage/NVM | Apply 3-tier rule: (1) co-deployed internal -> delete shims; (2) decoupled IPC/rolling device wire -> version/capability negotiation + fail-closed mismatch; (3) persisted storage -> `write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers. |
| `CG-06` | Multi-step attach/init (`k/N`), teardown, reconnect, or cancellation paths | On step `k/N` failure/timeout/cancel, unwind steps `1..k-1` in reverse order without clobbering active sibling instances; verify full state reset across repeated init/teardown cycles. |
| `CG-07` | Admission credits, pool sizing, capacity limits, or readiness publication | Publish release/credit/readiness only *after* side-effect commit; include metadata/alignment overhead in capacity math and re-verify headroom after external allocations. |
| `CG-08` | Error types, `.unwrap()`/`panic!`, FFI/IPC reply bridges, or fault propagation | Preserve structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across boundaries instead of flattening into opaque strings. |

## C. Concurrency, Budgets & Numerical Safety

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-09` | Locks, async callbacks, ISR/atomic contexts, or single-thread executors | Prove non-blocking/ISR/held-lock callers never reach blocking or foreign-thread calls, and blocking waits never run on the executor/lock needed by their unblocker. |
| `CG-10` | Retry loops, reconnect backoff, load shedders, or adaptive mode switches | Enforce one retry owner (or strictly decreasing `RetryBudget`) per causal chain; require `enter != exit` hysteresis on mode switches to prevent flapping. |
| `CG-11` | Blocking I/O calls, attempt timeouts, leases, health checks, or watchdogs | Keep inner blocking waits strictly shorter than enclosing lease/watchdog/health ceilings; offload slow operations to bounded async tasks with progress status and cancellation. |
| `CG-12` | Floating/fixed-point math, SIMD/quantized kernels, or untrusted ingress parsers | Verify against high-precision CPU reference (`NaN`/`Inf`/subnormal poison isolation); bound per-byte parsing work and partial-frame slot holds against asymmetric DoS. |

## D. Build Matrix, Diff-to-Gate & Falsifiable Verification

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-13` | Package manifests, feature flags, minimal profiles, or CLI/API entrypoints | Assert resolved minimal-profile dependency graph excludes optional heavy/lower crates (`cargo tree`/dep graph), and keep minimal entrypoints and help text self-consistent. |
| `CG-14` | Split binaries, crates, release packagers, or packaging rules | Run negative separation check confirming split deliverables are distinct artifacts (not hardlinked/aliased copies) and stripped of debug symbols/forbidden local files. |
| `CG-15` | Conditional compilation branches, cross-target code, or build/audit/CI scripts | Compile and execute every modified conditional feature, cross-target branch, and build/packaging/audit script end-to-end (disclose unrunnable targets as `[Unverified Modified Target]` / `[Unverified Target Branch]`). |
| `CG-16` | Unit/integration tests, `.tla`/`.smt2` models, `ARCHITECTURE.md`, or `README.md` | Assert exact error variants/codes on negative tests (never bare `is_err()`), assert end-of-test resource/byte conservation, test via shared real fixtures instead of symmetric mocks, and sync formal anchors and doc counts. |

---

## Mandatory Gate Receipt Template

Paste and complete before `git commit` or reporting completion (`No Receipt = Gate Incomplete`):

```markdown
### Gate Receipt (`diff_gate_triage.py`)
| Gate | Verdict | Command / `file:line` Proof |
| :--- | :--- | :--- |
| CG-XX | PASS / UNVERIFIED | `<exact command output or symbol check>` |
```
