---
name: systems-architecture
description: "Phase 3 single-slice architecture design methodology for systems, protocol, embedded, and backend software (module boundaries, single state ownership, queues/rings, state machines, slot/handle fencing, teardown drain, monotonic timers/timeouts, 3-tier compatibility, Sans-I/O seams, formal boundary proofs, and ADRs)."
---

# Systems Architecture Design (Phase 3)

Design boundary purity, single state ownership, and provable failure modes for **one cohesive ownership slice** before coding. Leave test-runner harnesses to `simulation-testing`/language skills and release packaging to `production-readiness`.

## 1. Modularity, Ingress & Threats
- **Single decision source**: Each module owns one responsibility (`1` physical or protocol fact = `1` authoritative owner). Derive admission checks from the enforcement rule (`Advertised(s) => Admissible(s)`) without leaking pool layout or internal FSMs.
- **Orthogonality**: Separate discrete reliable control from lossy streams, advisory warnings from irreversible transitions, and unsynchronized clock domains.
- **Parse at trust ingress**: Validate untrusted wire/file/IPC inputs once at boundaries (`offset + len` overflow, bounds, traversal, state preconditions) into typed internals.
- **Threat proportionality**: Match controls to the declared threat model; never weaken enforced privileges or add phantom auth into exempt local tiers.
- **Commit ordering & local fixes**: Publish credits/releases after commit (incl. metadata overhead); fix limiters in the owning module, not by stretching adjacent timeouts.

## 2. Phase 3 Gate (`Slice -> Ground -> Prove -> Freeze`)
1. **Entry & single-ownership scope**: Enter only after lower-layer substrate blockers are closed (or split first on circuit-breaker).
   Scope each slice to **1 cohesive ownership unit** using the 4-line `.task_anchor.md` template in [completion-gate-checklist.md](./references/completion-gate-checklist.md) with budgets and `1-to-N` scaling.
2. **Ground external boundaries**: Verify external SDK, RTOS, library, or protocol semantics against actual local source, compiled artifacts, or authoritative specs — never model memory.
3. **Pre-checks**: Freeze lower-layer contracts (`1:1` owner) bottom-up (`spec -> substrate -> consumer`).
   Run layer DAG (`Upper -> Lower`, `A ⊥ B`), Z3 bounds/wrap, TLA+ teardown/rollback (`formal-verification`), or minimal experiments (`benchmark-checklist`) when arithmetic, concurrent lifecycle, or quantitative forks are touched.
4. **Anti-patch evolution**: When a fix hits `>=2` sibling defects, requires shadow state/bool flags, or duplicates multi-site rollback, collapse state dimensions to one authoritative owner instead of layering additive guards or post-hoc reconciliation helpers.
5. **Adversarial ledger closure**: Close every `interrogate` `Act On — Evolve` ID (`E1..Ek`) by making invalid states unrepresentable by type/boundary or pairing it with a real-seam fail-before check.

## 3. Layer Isolation, Seams & Error Hygiene
- **Mechanism vs. domain**: Keep transport/framing substrates free of upper protocol semantics; peer adapters depend only on narrow contracts. Keep cross-OS lock reentrancy and multi-waiter event parity in PAL/HAL layers.
- **Deep modules**: Aim for `1 capability <-> 1 deep module` and `1 backend <-> 1 file` behind a thin facade; reject `*common*`/`*misc*` sinks, multi-OS monoliths, and shallow fragmentation of a single-owner FSM across pass-through files.
- **Multi-tenant public contracts**: Validate shared libraries, public traits, and exported wire APIs across all exported variants and external runtime topologies (sync/async, single-threaded executors, non-default modes), not solely the primary caller.
- **Sans-I/O seams**: Isolate FSM/timer logic behind injectable clock/I/O seams so logic is verifiable without wall-clock `sleep(...)`.
- **Hygiene & errors**: Keep public headers free of peer-module includes and raw global config macros. Ban silent wrapper drops, wildcard bypasses, and silent `let _ =`/empty `catch`; preserve error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`).

## 4. Concurrency, Timebases & Lifecycle Safety
- **Control vs. data plane**: Pre-allocate rings/pools at init; keep hot paths free of per-packet heap alloc, formatting, control locks, and `O(N)` scans. Buffer framed I/O (`flush-before-idle`).
- **Backpressure**: Ban `drop-oldest`/`drop-newest` on discrete reliable control channels; lossy stream rings MUST increment drop/discontinuity counters. Keep ISR/lock-held callers non-blocking.
- **Monotonic clocks**: Use local monotonic clocks (`CLOCK_MONOTONIC`/`Instant`) for timeouts, leases, watchdogs, and backoff — never wall clock or raw cross-domain subtraction.
- **Epoch fencing**: Pair reusable slots, handles, timers, and session IDs with monotonic `generation`/`epoch` counters to drop stale completions without ABA corruption.
- **Init rollback & Drain-Before-Free**: Reverse-unwind failed `k/N` init (`1..k-1`) without clobbering siblings. Ban orphan threads/external aborts; shut down strictly as **`Stop Admission -> Cancel -> Bounded Drain/Join -> Free`**.
  Prefer level-triggered cancellation/convergence (`watch`/`CancellationToken`, `desired != actual`) over one-shot edge triggers.
- **Retries & budgets**: One `RetryBudget` per causal chain, `enter != exit` hysteresis, inner waits `<` outer ceilings, symmetric R/W deadlines, consistent worker-processing vs. caller-wait timeouts, and event-driven cancel (no polling loops).

## 5. Wire Formats, Storage & ADRs
1. **Internal co-deployed**: Migrate callers to one canonical implementation and delete every legacy copy/shim in the same slice (compile-time asserts for unavoidable mirrors).
2. **Decoupled IPC / rolling wire**: Version/capability negotiation, defined unknown-field/TLV behavior, fail-closed mismatch rejection.
3. **Durable storage / NVM**: Pin endianness and `magic + version + length + CRC/hash` headers; commit atomically (`write-temp -> fsync -> atomic rename` or A/B slots) and test `v(N-1)` migration/rejection.
4. **ADR (non-trivial forks)**: Context/data, `>= 2` options, decision, layer/invariant contract, risks, native verification commands.

## Boundary & Stop Conditions
- Do not invent vendor register maps, SDK internals, or unmeasured limits.
- Stop fail-closed with `[BLOCKED_SPEC_UNANCHORED]`, `[OUT_OF_BOUNDARY]`, or `[BLOCKED_MISSING_PREREQ]`.
