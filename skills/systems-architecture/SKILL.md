---
name: systems-architecture
description: "First-principles architecture methodology for systems, protocol, embedded, and backend software (module splits, new backends, CLI/IPC/RPC subcommands, queues/rings, state machines, slot/handle fencing, teardown drain, monotonic timers/timeouts, 3-tier compatibility, Sans-I/O seams, formal boundary proofs, and ADRs)."
---

# Systems Architecture Design

Design for boundary purity, determinism, and provable failure modes **before** coding.

## 1. Modularity, Ingress & Threats
- **Single decision source**: Each module owns one responsibility. Exported capability/admission checks derive from the enforcement rule (`Advertised(s) => Admissible(s)`) without leaking pool layout or internal FSMs.
- **Orthogonality**: Separate discrete reliable control from lossy streams, advisory warnings from irreversible transitions, and unsynchronized clock domains.
- **Parse at trust ingress**: Validate untrusted wire/file/IPC inputs once at boundaries (`offset + len` overflow, bounds, traversal, state preconditions) into typed internals.
- **Threat proportionality**: Match controls to the declared threat model; never weaken enforced privileges or add phantom auth into exempt local tiers.
- **Commit ordering & local fixes**: Publish credits/releases after commit (incl. metadata overhead); fix limiters in the owning module, not by stretching adjacent timeouts.

## 2. Pre-Code Gate (`Abstract -> Prove -> Measure -> Implement`)
1. **Budgets & `1-to-N`**: Specify throughput/latency/memory limits, lifecycles, trust boundaries, and scaling (`O(1)` reactor or bounded pool, cached OS handles, `0-Hz` idle wakeup).
2. **Contract freeze**: Freeze lower-layer contracts (`1:1` resource owner) before parallelizing; build bottom-up (`spec -> substrate -> consumer`) in isolated or disjoint file sets.
3. **Pre-checks**: Prove layer DAG (`Upper -> Lower`, `A ⊥ B`), Z3 bounds/wrap, and TLA+ teardown/rollback; run minimal experiments (`benchmark-checklist`) on quantitative forks.
4. **Adversarial ledger closure**: When evolution is triggered by an `interrogate` `Act On — Evolve` cluster (`E1..Ek`), close every ID before shipping by proving it is unrepresentable by type/boundary or covered by a fail-before/pass-after regression test.
5. **Optional pitfall glance (long sessions / major designs)**: Before freezing a major design, optionally run `python -B <plugins_root>/scripts/skill_recall.py --query "<design intent>"` to glance at Top-3 cross-domain pitfalls (fail-soft when offline; never blocks or requires a receipt).
6. **Anti-patch evolution**: When a fix hits `>=2` sibling defects, adds state/bool flags, or duplicates multi-site rollback, reduce state dimensions (replace the fragile primitive so invalid states are unrepresentable) instead of layering additive guards.

## 3. Layer Isolation, Seams & Error Hygiene
- **Mechanism vs. domain**: Keep transport/framing substrates free of upper protocol semantics; peer adapters depend only on narrow contracts. Keep cross-OS lock reentrancy and multi-waiter event parity in PAL/HAL layers.
- **Deep modules**: Aim for `1 capability <-> 1 deep module` and `1 backend <-> 1 file` behind a thin facade; reject `*common*`/`*misc*` sinks, multi-OS monoliths, and shallow fragmentation across pass-through files.
- **Multi-tenant public contracts**: Validate shared libraries, public traits, and exported wire APIs across all exported variants and external runtime topologies (e.g., sync/async, single-threaded executors, non-default transfer modes), not solely the primary caller's active path.
- **Sans-I/O & native runners**: Isolate FSM/timer logic behind injectable clock/I/O seams (no `sleep(...)` sync). Use native runners (`nextest`/`cargo test --locked`, `CTest`, `pytest`/`unittest`), `127.0.0.1:0`, PID/TempDir isolation, and OS file lock + snapshot-and-restore cleanup (`post == baseline`) for HIL.
- **Hygiene & errors**: Keep public headers free of peer-module includes and raw global config macros; verify minimal deps drop optional heavy crates. Ban silent wrapper drops, wildcard bypasses, and silent `let _ =`/empty `catch`; preserve error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`).

## 4. Concurrency, Timebases & Lifecycle Safety
- **Control vs. data plane**: Pre-allocate rings/pools at init; keep hot paths free of per-packet heap alloc, formatting, control locks, and `O(N)` scans. Buffer framed I/O (`flush-before-idle`).
- **Backpressure**: Ban `drop-oldest`/`drop-newest` on discrete reliable control channels; lossy stream rings MUST increment drop/discontinuity counters. Keep ISR/lock-held callers non-blocking.
- **Monotonic clocks**: Use local monotonic clocks (`CLOCK_MONOTONIC`/`Instant`) for timeouts, leases, watchdogs, and backoff — never wall clock or raw cross-domain subtraction.
- **Epoch fencing**: Pair reusable slots, handles, timers, and session IDs with monotonic `generation`/`epoch` counters to drop stale completions without ABA corruption.
- **Init rollback & Drain-Before-Free**: Reverse-unwind failed `k/N` init (`1..k-1`) without clobbering siblings. Ban orphan threads/external aborts; shut down strictly as **`Stop Admission -> Cancel -> Bounded Drain/Join -> Free`**.
  Prefer level-triggered cancellation (`watch`/`CancellationToken`); if using `Notify`, scope `pin!(notify.notified())` tightly.
- **Retries & budgets**: One `RetryBudget` per causal chain, `enter != exit` hysteresis, inner waits `<` outer ceilings, symmetric R/W deadlines, consistent worker-processing vs. caller-wait timeouts, and event-driven cancel (no polling loops).

## 5. Wire Formats, Storage & ADRs
1. **Internal co-deployed**: Migrate callers to one canonical implementation and delete every legacy copy/shim in the same wave (compile-time asserts for unavoidable mirrors).
2. **Decoupled IPC / rolling wire**: Version/capability negotiation, defined unknown-field/TLV behavior, fail-closed mismatch rejection.
3. **Durable storage / NVM**: Pin endianness and `magic + version + length + CRC/hash` headers; commit atomically (`write-temp -> fsync -> atomic rename` or A/B slots) and test `v(N-1)` migration/rejection.
4. **ADR (non-trivial forks)**: Context/data, `>= 2` options, decision, layer/invariant contract, risks, native verification commands.

## Boundary & Stop Conditions
- Do not invent vendor register maps, PCB/RF physics, or unmeasured limits.
- Stop fail-closed with `[BLOCKED_SPEC_UNANCHORED]`, `[OUT_OF_BOUNDARY]`, or `[BLOCKED_MISSING_PREREQ]`.
