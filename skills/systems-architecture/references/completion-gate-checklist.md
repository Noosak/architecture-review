# Per-Item Completion Gate Checklist (Canonical SSOT)

Resolve `diff_gate_triage.py` from `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` (using `python3` or `python`), run `--repo <repo>`, verify every triggered gate below, and emit the **Gate Receipt** table. Skip only `[Exploratory]` spikes untouched by committed contracts, bounds, or lifecycle state.

## A. Structural Cohesion, Ingress & Boundary Hygiene

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-01` | New module, driver/OS backend, catch-all filename, >800L advisory file, or shallow split | Enforce `1 capability <-> 1 deep module` and `1 backend <-> 1 file` without line-count chopping (treat `>800L` as advisory: move large inline `#[cfg(test)]` suites or zero-leak stateless codecs first; keep cohesive single-owner state machines intact). Ban shallow splits (`too_many_arguments`/`>=8`-param helpers, `>=6` `pub(super)`/`pub(in ...)` leaked fields, `<50L` micro-fragments, or `>=8` sibling sub-files for one engine). |
| `CG-02` | Extracted constants/codecs/helpers, parallel tracks, or duplicate symbol warnings | Delete superseded copies (`1:1` Extract-and-Retire) and re-point callers; where strict layer rank forbids import, lock mirrored constants with compile-time equality asserts. |
| `CG-03` | Public headers, `#[cfg]`/`#ifdef`, IPC/wire/file ingress, OSAL/PAL, or auth gates | Keep public interfaces free of forbidden siblings, raw config macros, or ABI drift; parse untrusted inputs *once* at ingress (`offset+len` overflow, bounds, path traversal); keep cross-backend OSAL lock reentrancy & multi-waiter event parity (no single-token binary-semaphore bitmasks); keep auth proportional to the declared threat model. |
| `CG-04` | Trait/adapter wrappers, capability switches, or defense flags | Explicitly forward defaulted wrapper methods, match variants exhaustively, verify `>= 1` non-test production caller per defended hook with no self-clobbering pre-use reset, and evaluate response framing/auth against pre-mutation request state so mutating commands never drop their own ACK. |

## B. Lifecycle, Fencing, Backpressure & Error Contracts

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-05` | Internal interfaces, daemon/device IPC wire frames, or persisted storage/NVM | Apply 3-tier rule: (1) co-deployed internal -> delete shims; (2) decoupled IPC/rolling device wire -> version/capability negotiation + fail-closed mismatch; (3) durable storage -> `write-temp -> fsync -> atomic rename` or A/B slots + `magic/version/length/integrity` headers; buffer or align partial blocks until final commit rather than mid-stream padding. |
| `CG-06` | Multi-step attach/init (`k/N`), detach, teardown, mode switch, or tasks | Roll back `1..k-1` on `k/N` failure; restore shared attrs symmetrically on `release`/`isolate` & mode switch; drain sub-channels on mode switch; ban orphan threads & external aborts (`vTaskDelete(other)`/`k_thread_abort`/`TerminateThread`); enforce **`Stop -> Cancel -> Drain/Join -> Free`**; drain via `pending_count > 0` (no bool `busy`); ban sleep/mutex in IRQ/spinlocks; guard callbacks vs `stop()`/`rearm()`; never silently downgrade failed multi-step commits to partial side effects. |
| `CG-07` | Reusable slots, handles, timers, DMA descriptors, or async/reconnect callbacks | Bind monotonic `generation`/`epoch` fences to reusable IDs; drop stale-epoch callbacks. For coalescing writeback, use `write_seq == flushed_seq` compare-clear (ban blind `clear_dirty()`); preserve prior dirty state on rollback (`!was_dirty`). Track lazy restore `used`/`dirty` shadow flags at the lowest bus/register choke point (incl. raw passthrough), keyed per target/endpoint. |
| `CG-08` | Queues, rings, admission credits, or capacity bounds | Publish credits/releases only after commit; include metadata overhead; **ban `drop-oldest`/`drop-newest` on discrete reliable control channels** (backpressure or reject); lossy telemetry/stream rings MUST increment in-band discontinuity/drop counters; expose lock-free atomic boundary counters (rejects, drops, timeouts, panics) rather than stderr traces alone. |
| `CG-09` | Error types, `.unwrap()`/`panic!`, `let _ =` / empty `catch`, or FFI/IPC replies | Preserve structured retryability/fault classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across boundaries; ban silent error swallowing without an explicit drop/best-effort counter. Before classifying any ignored return value as diagnostic/best-effort, grep all downstream readers of affected state fields. |

## C. Concurrency, Timebases, Budgets & Numerical Safety

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-10` | Data-plane hot paths, allocators, ISR/atomic callers, locks, or executors | Separate control plane from pre-allocated data-plane rings (0 per-frame heap alloc/format/locks/`O(N)` scans); require two-sided buffered framing (`BufReader`/`BufWriter` or async buffers at socket owners + `BufRead`/slice bounds on multi-read parsers, burst `flush-before-idle`); scale `1-to-N` via `O(1)` reactor or bounded `M`-worker pool + cached OS handles; check call-context & executor deadlock freedom. |
| `CG-11` | Timeouts, deadlines, leases, watchdogs, backoff, or multi-node timestamps | Use **local monotonic clocks** for all timeouts/leases/elapsed intervals (never wall-clock time); never subtract raw timestamps across unsynchronized clock domains or couple link delay into internal timebases. |
| `CG-12` | Retry loops, reconnect backoff, load shedders, or adaptive mode switches | Assign automatic retries to at most one layer per causal chain (`RetryBudget`); enforce `enter != exit` hysteresis on adaptive switches. |
| `CG-13` | Blocking I/O calls, attempt timeouts, leases, or health/watchdog ceilings | Keep inner blocking waits strictly below enclosing lease/watchdog/health ceilings; bind symmetric configurable `write_timeout` alongside `read_timeout`; enforce `Service-vs-Wait` predicate symmetry (every early-return guard in `service()`/`poll()` suppresses `0`-delay readiness in `next_deadline()`/`wait()`); use `0-Hz` event-driven cancellation (no `<=250ms` timeout-polling loops); offload slow work to bounded cancellable async tasks. |
| `CG-14` | Floating/fixed-point math, SIMD/quantized kernels, or untrusted ingress parsers | Verify against high-precision CPU reference (`NaN`/`Inf`/subnormal isolation); bound per-byte parsing work and partial-frame holds against asymmetric DoS. |

## D. Build Matrix, Determinism & Falsifiable Verification

| Gate | When Diff Touches (Trigger) | Required Action & Proof |
| :--- | :--- | :--- |
| `CG-15` | Package manifests, feature flags, minimal profiles, or CLI/API entrypoints | Assert resolved minimal-profile dependency graph excludes optional heavy/lower crates (`cargo tree`/dep graph) and keep minimal entrypoints/help self-consistent. |
| `CG-16` | Split binaries, crates, release packagers, or packaging rules | Run negative separation check confirming split deliverables are distinct files (not hardlinked/aliased) and stripped of debug symbols/local artifacts. |
| `CG-17` | Conditional branches, cross-target code, or build/audit/CI scripts | Run modified features, branches, and scripts (skips: `[Unverified Modified Target]`/`[Unverified Target Branch]`). Use standard runners (`nextest`/`cargo test --locked`, `CTest`, `pytest`/`unittest`) via one-cmd gate scripts; ban ad-hoc compiler loops. Isolate build/tmp dirs across parallel modes (`Workspace: "share"|"branch"` worktrees or shared-tree contract-frozen disjoint files). Pass on-disk log paths to `gate-auditor` to verify `X/Y` (`discovered == executed`) and exit codes. |
| `CG-18` | Protocol/scheduler FSMs, tests, `.tla`/`.smt2`, or docs | Injectable time/IO (`Sans-I/O`); ban `sleep(...)` sync; bind `127.0.0.1:0` + `TempDir`/PID-scoped IPC/files; guard HIL/bench with host OS lock + `Baseline-Delta` teardown. For kernel-quantized attrs (e.g., jiffy/page-rounded timeout/buffer), verify via read-back (`set -> get expected -> assert restored == expected`). Assert exact errors, `NDEBUG`-safe checks, `active_leases == 0`, shared fixtures, `discovered == executed`, and synced docs. |

---

## Mandatory Gate Receipt Template

Paste and complete before `git commit` or reporting completion (`No Receipt = Gate Incomplete`):

```markdown
### Gate Receipt (`diff_gate_triage.py`)
| Gate | Verdict | Command / `file:line` Proof |
| :--- | :--- | :--- |
| CG-XX | PASS / UNVERIFIED | `<exact command output or symbol check>` |
```
