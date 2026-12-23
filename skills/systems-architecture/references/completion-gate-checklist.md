# Per-Item Completion Checklist (Topic Reference)

Inspect `git diff` and native tool outputs; anchor every triggered item to `file:line` and dynamic `X/Y` output. Skip only `[Exploratory]` spikes untouched by committed contracts, bounds, or lifecycle state.

## A. Cohesion, Ingress & Boundaries

| Topic | Trigger | Required Action & Proof |
| :--- | :--- | :--- |
| Deep Modules | New module, backend, sink, or split | `1 capability <-> 1 deep module`, `1 backend <-> 1 file`; reject `*common*`/`*misc*` sinks, multi-OS monoliths, and shallow pass-through splits of single-owner FSMs. |
| Extract & Retire | Extracted helpers/constants or duplicate tracks | Delete superseded copies (`1:1` Extract-and-Retire); lock unavoidable cross-layer constant mirrors with compile-time equality asserts. |
| Ingress & ABI | Headers, `#[cfg]`/`#ifdef`, wire/file/IPC, OSAL, auth | No forbidden siblings, raw config macros, or ABI drift; parse untrusted input once at ingress (`offset+len`, bounds, traversal); cross-OS lock reentrancy & multi-waiter event parity; auth matches threat model. |
| Wrapper & Dispatch | Trait wrappers, switches, defense flags | Explicitly forward defaulted methods; match exhaustively; `>= 1` prod caller per guard with no self-clobbering reset; frame ACK/auth from pre-mutation request state. |

## B. Lifecycle, Fencing, Backpressure & Errors

| Topic | Trigger | Required Action & Proof |
| :--- | :--- | :--- |
| 3-Tier Compat | Internal APIs, IPC/wire, durable storage | Internal: delete shims. IPC/wire: version/cap negotiation + fail-closed mismatch. Storage: `write-temp -> fsync -> rename` or A/B slots + `magic/version/length/integrity` headers. |
| Init & Teardown | `k/N` init, detach, mode switch, tasks | Reverse-rollback `1..k-1`; restore shared attrs symmetrically on `release`/`isolate` & mode switch; ban orphan threads & external aborts; **`Stop -> Cancel -> Drain/Join -> Free`** via `pending_count > 0`; no sleep/mutex in IRQ/spinlocks; guard callbacks vs `stop()`/`rearm()`; no silent partial commits. |
| Epoch Fencing | Reusable slots, handles, timers, DMA, callbacks | Monotonic `generation`/`epoch` fences drop stale callbacks. Coalescing writeback: `write_seq == flushed_seq` compare-clear (no blind `clear_dirty()`), preserve `!was_dirty` on rollback. Track lazy-restore `used`/`dirty` flags per endpoint at lowest choke point (incl. passthrough). |
| Backpressure | Queues, rings, credits, capacity | Publish credits after commit (incl. metadata); **ban `drop-oldest`/`drop-newest` on reliable control channels**; lossy stream rings increment drop/discontinuity counters; expose atomic boundary counters. |
| Error Taxonomy | Errors, `.unwrap()`/`panic!`, `let _ =`/empty `catch` | Preserve `Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`; no silent swallow without explicit drop counter (grep downstream readers first). |

## C. Concurrency, Clocks, Budgets & Numerics

| Topic | Trigger | Required Action & Proof |
| :--- | :--- | :--- |
| Hot-Path & 1-to-N | Data paths, alloc, ISR/locks, executors | Pre-allocated rings with zero per-frame heap alloc/format/control locks/`O(N)` scans; buffered framing (`flush-before-idle`); `O(1)` reactor or bounded `M`-worker pool + cached handles; deadlock-free contexts. |
| Monotonic Clocks | Timeouts, leases, watchdogs, backoff, timestamps | Local monotonic clocks only (never wall clock); no raw subtraction across unsynchronized clock domains. |
| Retry & Budgets | Retries, shedding, blocking I/O, watchdogs | One `RetryBudget` per chain; `enter != exit` hysteresis; inner `<` outer waits; symmetric configurable R/W deadlines; `Service-vs-Wait` symmetry; event-driven cancel (no polling loops). |
| Numerical & DoS | Float/fixed, SIMD/quantized, parsers | CPU reference parity (`NaN`/`Inf`/subnormal isolation); bound per-byte parse work & partial-frame holds against asymmetric DoS. |

## D. Build Matrix & Falsifiable Verification

| Topic | Trigger | Required Action & Proof |
| :--- | :--- | :--- |
| Minimal & Split | Manifests, features, split binaries | Minimal-profile dep graph excludes optional heavy crates; split deliverables are distinct stripped files. |
| Target Matrix | Conditional branches, cross-targets, CI scripts | Run modified features/targets/scripts (skip: `[Unverified Modified Target]`/`[Unverified Target Branch]`). Native runners, isolated build/tmp dirs; pass full `git diff` + post-edit log paths to `gate-auditor`. |
| Deterministic Tests | FSMs, tests, `.tla`/`.smt2`, docs | `Sans-I/O`, zero `sleep(...)` sync, `127.0.0.1:0` + `TempDir`/PID isolation, HIL OS lock + `Baseline-Delta`. Read-back kernel-quantized attrs (`set -> get -> restored`). Exact errors, `NDEBUG`-safe checks, `active_leases == 0`, shared fixtures, `discovered == executed`, synced docs. |

## Verification Summary Template
```markdown
### Verified Checks
| Check | Verdict | Command / `file:line` Proof |
| :--- | :--- | :--- |
| `<topic>` | PASS / UNVERIFIED | `<exact output or symbol check>` |
```
