---
name: systems-architecture
description: "First-principles architecture methodology for systems, protocol, embedded, and backend software (module splits, new backends, CLI/IPC/RPC subcommands, queues/rings, state machines, slot/handle fencing, teardown drain, monotonic timers/timeouts, 3-tier compatibility, Sans-I/O seams, formal boundary proofs, and ADRs)."
---

# Systems Architecture Design

Design from first principles for boundary purity, deterministic execution, and provable failure modes **before** writing code.

## 1. First-Principles Modularity, Ingress & Threats
- **Single core design goal**: Every module owns one stated responsibility judged by long-term structural soundness and portability — never distorted for short-term convenience.
- **Zero-leakage, single-decision-source contracts**: Negotiate domain capabilities only; never leak internal pool partitioning or concrete runtime state machines. Exported readiness/admission/budget checks derive from the same rule that enforces execution (`Advertised(s) => Admissible(s)`).
- **Semantic, predicate & clock orthogonality**: Keep discrete reliable control separate from lossy streams, reversible advisory warnings separate from irreversible transitions, and unsynchronized clock domains orthogonal.
- **Parse, don't validate at trust ingress**: Validate untrusted wire, file, or IPC inputs once at the boundary (`offset + len` overflow, bounds, path traversal, state preconditions) into constrained internal types rather than scattering defensive checks internally.
- **Threat-model proportionality**: Match security controls to the build tier's declared threat model — never weaken enforced privilege boundaries, and never inject phantom auth/crypto state machines into tiers that explicitly exempt local threat models.
- **Commit ordering & fix limiters at home**: Publish credits/releases only after side-effect commit (including metadata overhead), and fix throughput/blocking bottlenecks inside the owning module rather than warping adjacent timeouts.

## 2. Pre-Code Gate (`Abstract -> Prove -> Measure -> Implement`)
1. **Abstract design & budgets**: Specify throughput/latency/memory limits, canonical data shapes, ownership/epoch lifecycles, trust boundaries, invariants, and `1-to-N` scaling budget (`Reactor(M)` or bounded pool ceiling, OS handle reuse, `0-Hz` idle wakeup rate, per-frame alloc/syscall budget).
2. **Contract freeze & wave execution**: Freeze shared lower-layer interfaces (`1:1` owner per resource/state) before splitting parallel workstreams; work bottom-up (`gate/spec -> substrate -> consumer`) in isolated worktrees or non-overlapping file sets and build dirs.
3. **Formal boundary pre-verification**: Verify layer DAG (`Upper -> Lower`, `A ⊥ B`), Z3 bit-vector/bounds across all negotiated granularities, and TLA+ concurrency (including epoch fencing and teardown drain ordering).
4. **Empirical check before expansion**: Run a minimal controlled experiment (`benchmark-checklist`) on quantitative forks first, identifying the true limiter and boundary regimes tested.

## 3. Hard Layer Isolation, Seams & Interface Hygiene
- **Mechanism vs. domain semantics**: Keep transport/framing/buffer substrates free of upper-layer protocol semantics; peer adapters depend only on narrow core contracts.
- **Protocol-native abstractions**: Model PAL/HAL layers on standard protocols/workflows rather than vendor SDK internal callbacks or unsafe async thread termination; keep lock reentrancy and multi-waiter event broadcast parity across OS backends.
- **Deep modules (anti-monolith + anti-shallow-split)**:
  - Keep cohesive contracts (`1 capability <-> 1 deep module`, `1 backend <-> 1 dedicated file` behind a thin facade); reject catch-all `*common*`/`*misc*` files and single-file multi-OS monoliths.
  - Treat `> 800L` strictly as a review signal: extract inline tests or stateless codecs first; never chop a single-owner state machine into `>= 8`-parameter helpers, `>= 6` `pub(super)` leaked fields, or `< 50L` micro-fragments.
- **Sans-I/O seams & native test runners**:
  - Separate protocol/scheduler logic from wall-clock reads and physical I/O behind injectable seams so timeouts, wrap-around, and reordering replay deterministically without `sleep(...)` sync.
  - Drive tests via native runners (`cargo nextest`/`cargo test --locked`, `CMake + CTest`, `pytest`/`unittest`) with ephemeral ports (`127.0.0.1:0`), PID/TempDir isolation, and an exclusive OS lock + `Baseline-Delta` teardown for HIL/bench runs.
- **Transitive hygiene & error preservation**:
  - Isolate public headers from forbidden siblings and raw global config macros; verify minimal dependency graphs exclude optional heavy crates; check non-default features and cross-target branches (or disclose `[Unverified]`).
  - Forbid silent wrapper method drops, exhaustive-match bypasses, and silent error swallowing (`let _ =` / empty `catch`); preserve structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`).

## 4. Concurrency, Data Planes, Timebases & Lifecycle Safety
- **Control vs. data plane**:
  - Pre-allocate fixed pools/rings at init; keep high-rate/real-time paths free of per-packet heap allocations, formatting, shared control locks, and unbounded `O(N)` scans.
  - Coalesce framed I/O via buffered multi-part reads and burst writes (`flush-before-idle`). Scale `1-to-N` via `O(1)` reactor or bounded `M`-worker pool + cached OS handles.
- **Bounded backpressure**: Ban lossy overwrite (`drop-oldest`/`drop-newest`) on discrete reliable control channels; lossy stream rings MUST increment explicit discontinuity/drop counters. Keep ISR/lock-held callers non-blocking.
- **Monotonic clock orthogonality**: Use local monotonic clocks (`CLOCK_MONOTONIC` / `Instant`) for every timeout, lease, backoff, watchdog, and elapsed measurement — never wall-clock time or raw subtraction across unsynchronized clock domains.
- **Generation / Epoch fencing**: Pair every reusable slot, async handle, timer, or session ID with a monotonic `generation`/`epoch` counter; drop delayed/stale completions cleanly without ABA corruption.
- **Partial-init rollback & Drain-Before-Free teardown**:
  - Unwind failed step `k/N` init (`1..k-1`) in reverse without clobbering siblings. Ban detached orphan threads/tasks; shut down strictly as **`Stop Admission -> Signal/Cancel -> Bounded Drain/Join -> Free Underlying Pools/Handles`**.
  - Prefer level-triggered monotonic cancellation (`watch` / `CancellationToken`) over edge-triggered `Notify` for shutdown flags; when using `Notify`, scope `pin!(notify.notified())` tightly so a dropped wait never steals a FIFO wakeup.
- **Single retry owner & budgets**: Keep one `RetryBudget` per causal chain, `enter != exit` hysteresis on adaptive switches, inner blocking waits strictly below enclosing ceilings, symmetric R/W deadlines, `Service-vs-Wait` predicate symmetry, and `0-Hz` event-driven cancellation (no `<= 250ms` timeout-polling loops).

## 5. Wire Formats & Evolution (3-Tier Taxonomy)
1. **Co-deployed internal single-binary/repo contracts**: Migrate all callers and delete legacy shims in one wave (`1:1` Extract-and-Retire; compile-time equality asserts for unavoidable cross-layer mirrors).
2. **Decoupled cross-process IPC & rolling wire contracts**: Explicit version/capability negotiation, defined unknown-field/TLV behavior, and fail-closed version-mismatch rejection.
3. **Durable persisted storage / NVM**: Pin endianness and `magic + version + length + integrity (CRC/hash)` headers; commit atomically (`write-temp -> fsync -> atomic rename` or A/B slots) and test `v(N-1)` migration or rejection.

## 6. Lightweight ADR for Non-Trivial Forks
Record briefly before coding: (1) context & data, (2) `>= 2` options, (3) first-principles decision, (4) boundary & invariant contract (layer rank, `A ⊥ B`, core invariants), (5) tradeoffs/risks, and (6) concrete native-toolchain verification commands.

## Boundary & Stop Conditions
- **Out of boundary**: Architecture design does not invent vendor register maps, PCB/RF physics, or unmeasured capacity limits.
- **Forbidden wrong defaults**: Never leave silent compatibility shims on Tier-2 rolling wires, chop cohesive single-owner state machines to chase line caps, or ship unverified stubs.
- **Fail-closed stop**: Emit `[BLOCKED_SPEC_UNANCHORED]` when external protocol/hardware contracts are missing, `[OUT_OF_BOUNDARY]` for unmeasured physical behavior, or `[BLOCKED_MISSING_PREREQ]` when required native toolchains are absent.
