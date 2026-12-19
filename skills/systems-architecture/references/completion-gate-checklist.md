# Per-Item Completion Gate Checklist (Canonical SSOT)

Resolve `diff_gate_triage.py` from `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` (using `python3` or `python`), run `--repo <repo>`, verify every triggered gate below, and emit the **Gate Receipt** table. Skip only `[Exploratory]` spikes untouched by committed contracts, bounds, or lifecycle state.

## A. Structural Cohesion, Ingress & Boundary Hygiene

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-01` | New module, driver/OS backend, catch-all filename, >800L file, or shallow split | Enforce `1 capability <-> 1 deep module`, `1 backend <-> 1 file`, and `prod <= 800L` (move large inline `#[cfg(test)]` suites to test files first; never chop cohesive `<=800L` state machines). Ban shallow splits (`too_many_arguments`/`>=8`-param helpers, `>=6` `pub(super)` leaked fields, `<50L` micro-fragments, or `>=8` sibling sub-files for one engine). |
| `CG-02` | Extracted constants/codecs/helpers, parallel tracks, or duplicate symbol warnings | Delete superseded copies (`1:1` Extract-and-Retire) and re-point callers; where strict layer rank forbids import, lock mirrored constants with compile-time equality asserts. |
| `CG-03` | Public headers/types, `#[cfg]`/`#ifdef`, external IPC/wire/file ingress, or auth/tier gates | Keep public interfaces free of forbidden siblings, raw config macros, or ABI layout drift; parse/validate untrusted inputs *once* at ingress (`offset+len` overflow, bounds, path traversal) into constrained types; enforce threat-model proportionality (never weaken privilege boundaries or add phantom auth to non-threat-modeled tiers). |
| `CG-04` | Trait/adapter wrappers, capability switches, or defense flags | Explicitly forward defaulted wrapper methods, match variants exhaustively, and verify `>= 1` non-test production caller per defended hook with no self-clobbering pre-use reset. |

## B. Lifecycle, Fencing, Backpressure & Error Contracts

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-05` | Internal interfaces, daemon/device IPC wire frames, or persisted storage/NVM | Apply 3-tier rule: (1) co-deployed internal -> delete shims; (2) decoupled IPC/rolling device wire -> version/capability negotiation + fail-closed mismatch; (3) durable storage -> `write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers. |
| `CG-06` | Multi-step attach/init (`k/N`), detach, teardown, reconnect, or background tasks | On step `k/N` init failure/cancel, roll back steps `1..k-1` in reverse without clobbering active siblings; ban detached orphan threads; enforce **`Stop Admission -> Signal/Cancel -> Bounded Drain/Join -> Free Pools/Handles`** teardown order. |
| `CG-07` | Reusable slots, handles, timers, DMA descriptors, or async/reconnect callbacks | Bind monotonic `generation` / `epoch` fences to reusable IDs/handles; validate generation on return/completion and silently drop late stale-epoch callbacks to prevent ABA corruption. |
| `CG-08` | Queues, rings, admission credits, or capacity bounds | Publish credits/releases only after commit; include metadata overhead; **ban `drop-oldest`/`drop-newest` on discrete reliable control channels** (backpressure or reject); lossy telemetry/stream rings MUST increment in-band discontinuity/drop counters; expose lock-free atomic boundary counters (rejects, drops, timeouts, panics) rather than stderr traces alone. |
| `CG-09` | Error types, `.unwrap()`/`panic!`, `let _ =` / empty `catch`, or FFI/IPC replies | Preserve structured retryability/fault classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across boundaries; ban silent error swallowing without an explicit drop/best-effort counter. |

## C. Concurrency, Timebases, Budgets & Numerical Safety

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-10` | Data-plane hot paths, allocators, ISR/atomic callers, locks, or executors | Separate control plane from pre-allocated data-plane rings (0 per-frame heap alloc/format/locks/`O(N)` scans); require two-sided buffered framing (`BufReader`/`BufWriter` or async buffers at socket owners + `BufRead`/slice bounds on multi-read parsers, burst `flush-before-idle`); scale `1-to-N` via `O(1)` reactor or bounded `M`-worker pool + cached OS handles; check call-context & executor deadlock freedom. |
| `CG-11` | Timeouts, deadlines, leases, watchdogs, backoff, or multi-node timestamps | Use **local monotonic clocks** for all timeouts/leases/elapsed intervals (never wall-clock time); never subtract raw timestamps across unsynchronized clock domains or couple link delay into internal timebases. |
| `CG-12` | Retry loops, reconnect backoff, load shedders, or adaptive mode switches | Assign automatic retries to at most one layer per causal chain (`RetryBudget`); enforce `enter != exit` hysteresis on adaptive switches. |
| `CG-13` | Blocking I/O calls, attempt timeouts, leases, or health/watchdog ceilings | Keep inner blocking waits strictly below enclosing lease/watchdog/health ceilings; bind symmetric configurable `write_timeout` alongside `read_timeout`; use `0-Hz` event-driven readiness/cancellation instead of `<=250ms` periodic timeout-polling loops; offload slow work to bounded async tasks with progress status and cancellation. |
| `CG-14` | Floating/fixed-point math, SIMD/quantized kernels, or untrusted ingress parsers | Verify against high-precision CPU reference (`NaN`/`Inf`/subnormal isolation); bound per-byte parsing work and partial-frame holds against asymmetric DoS. |

## D. Build Matrix, Determinism & Falsifiable Verification

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-15` | Package manifests, feature flags, minimal profiles, or CLI/API entrypoints | Assert resolved minimal-profile dependency graph excludes optional heavy/lower crates (`cargo tree`/dep graph) and keep minimal entrypoints/help self-consistent. |
| `CG-16` | Split binaries, crates, release packagers, or packaging rules | Run negative separation check confirming split deliverables are distinct files (not hardlinked/aliased) and stripped of debug symbols/local artifacts. |
| `CG-17` | Conditional branches, cross-target code, or build/audit/CI scripts | Compile and execute every modified conditional feature, cross-target branch, and build/audit script end-to-end (disclose skipped targets as `[Unverified Modified Target]` / `[Unverified Target Branch]`). |
| `CG-18` | Protocol/scheduler state machines, unit/integration tests, `.tla`/`.smt2`, or docs | Keep time/IO injectable (`Sans-I/O` seams) and ban fixed `sleep(...)` concurrency sync; assert exact error variants (never bare `is_err()`), end-of-test conservation (`active_leases == 0`), shared non-mocked fixtures, and synced doc/formal anchors. |

---

## Mandatory Gate Receipt Template

Paste and complete before `git commit` or reporting completion (`No Receipt = Gate Incomplete`):

```markdown
### Gate Receipt (`diff_gate_triage.py`)
| Gate | Verdict | Command / `file:line` Proof |
| :--- | :--- | :--- |
| CG-XX | PASS / UNVERIFIED | `<exact command output or symbol check>` |
```
