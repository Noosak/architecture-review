---
name: systems-architecture
description: "First-principles architecture design methodology for systems, protocol, embedded, and backend software (single-objective micro/macro module boundaries, 3D separation, zero-leakage contracts, pre-code formal boundary proofs, pre-expansion empirical verification, bounded concurrency, and lightweight ADRs). Use when designing a new subsystem, planning a major refactor, defining module/protocol boundaries, or evaluating competing designs."
---

# Systems Architecture Design

Design from first principles for boundary purity, bounded resources, and provable failure modes **before** writing implementation code.

## 1. First-Principles Modularity (Micro & Macro Layers)

Apply the same boundary discipline recursively to both atomic functional units and composite architectural layers:
- **Single core design goal**: Every module or layer owns one clearly stated responsibility and is judged by long-term structural soundness and future portability — never distorted for short-term patch convenience.
- **Zero-leakage contracts (guaranteed-capacity invariant)**: Protocol and abstraction layers negotiate only domain/protocol-level capabilities (e.g., concurrency depth, max message/frame bounds). Never leak internal allocator splits, memory-tier credits, or concrete library/OS state machines across a layer boundary. Any contract a layer advertises MUST hold unconditionally inside that layer without hidden starvation or deadlock.
- **Orthogonal data & control planes**: Match storage and synchronization primitives to the true semantics of each workload. Keep discrete random-access / selective-retry message planes (fixed-capacity object/slot pools, explicit ownership IDs) strictly separate from continuous FIFO byte/record stream planes (ring buffers). Equally, keep **closed-loop controllers orthogonal**: when multiple feedback loops observe the same queue or physical link (e.g., clock-drift tracking, adaptive rate control, backlog drain, timeout breaker, hard-cap trim), assign each disturbance class to **exactly one owning controller** and explicitly freeze or gate slower integrators during transient stalls/drains so loops never fight or wind up.
- **Fix limiters in their owning module**: When an analysis or measurement exposes a throughput, PPS, latency, or contention bottleneck, solve it inside the module that owns the limiter — never warp an adjacent layer's protocol, memory layout, or abstraction boundary to mask another module's shortcoming.

## 2. Pre-Code Verification Gate (Abstract → Prove → Measure → Implement)

Before drafting implementation code for any non-trivial subsystem, protocol evolution, memory redesign, or cross-layer refactor:
1. **Abstract design & constraints first**: Write down workload budgets (throughput, latency/jitter, memory/CPU/storage, concurrency model), canonical data shapes, ownership lifecycles (owner, borrower, release trigger), trust/failure boundaries, and explicit invariants.
2. **Formal pre-validation of boundaries & flaws**: Before coding, formally check high-risk design boundaries and invariants to expose deadlocks, capacity mismatches, wrap-around errors, or dependency leaks upfront:
   - Structural layer DAG & sibling-isolation rules (`L0..LN`, `A ⊥ B`)
   - SMT / bit-vector proofs (`Z3`) for bounds, alignment, wrap-around, and capacity guarantees
   - State-machine / concurrency model checking (`TLA+` or bounded model checkers) for handoff safety, liveness, and deadlock freedom
3. **Empirical evidence before design expansion**: Whenever competing design forks hinge on quantitative assumptions (packet/chunk sizing, syscall/IPC overhead, contention, hardware/OS behavior), run a minimal controlled experiment or alternating A/B benchmark (`benchmark-checklist`) *before* expanding the full design. Name the actual limiter from measured data, then commit to the branch supported by both first principles and evidence.

## 3. Hard Layer Isolation & Interface Hygiene

- **Separate mechanism from policy / domain semantics**: Transport, framing, retransmission, scheduling, and buffer/slot management must not embed upper-layer application or domain-specific protocol semantics.
- **Independent sibling adapters**: Peer protocol or frontend adapters depend only on narrow, well-defined core contracts — never cross-depend on sibling adapters.
- **Protocol- & workflow-native abstractions**: Model platform/hardware abstraction layers (PAL/HAL) around standard protocols or business workflows — never around a single vendor SDK, runtime, or driver's internal callbacks or sentinel values.
- **Small, honest interfaces**: Prefer narrow traits/headers with explicit ownership and error types over wide "god" contexts or hidden global singletons.

## 4. Concurrency, Execution Topology, and Backpressure

- **Eliminate sharing before adding locks — without collapsing into a blocking single thread**: Prefer single-owner state, thread pinning, and ownership handoff (slot IDs, ring buffers, bounded channels) over fine-grained shared mutable locks. Do **not** collapse heterogeneous I/O planes onto one single-threaded polling loop: isolate blocking/slow/bursty I/O (synchronous device writes, disk logging, RPC/IPC, auxiliary/virtualized traffic) onto dedicated single-owner worker threads separated from real-time capture/TX paths, and connect stages via **event-driven wakeup signals** (condvars, OS events, epoll/IOCP) rather than chained fixed-interval polling sleeps.
- **Real-time hot-path isolation**: Real-time threads must execute zero blocking disk I/O, zero synchronous external RPCs, and zero unbounded waits; declare every thread's role, priority, wakeup source, and bounded queue handoff explicitly.
- **Bound every queue**: Unbounded queues hide overload until OOM or multi-second latency spikes. Every queue/pool must declare its capacity and overflow policy (block, backpressure, drop oldest, or reject with error).
- **Explicit finite state machines & single-charge accounting**: Model connection, session, and hardware lifecycles as explicit states with legal transitions, absolute deadlines, idempotent cleanup/retry semantics, and single-charge penalty transitions (one fault/backoff trigger must not stack multiple penalties across cascading steps).

## 5. Wire Formats and Clean Evolution

- Keep wire formats explicit (endianness, alignment, versioning, length bounds, checksum/framing boundaries).
- Avoid carrying indefinite compatibility layers for internal interfaces: when an architecture evolves cleanly, update all callers in one coordinated wave and delete the obsolete path.

## 6. Lightweight ADR for Non-Trivial Forks

When an architectural choice has real tradeoffs, capture a concise Architecture Decision Record before implementing:
1. **Context & constraints** (the real problem, measurable limits, and pre-expansion empirical data if applicable)
2. **Options considered** (at least 2 concrete architectures, including the simplest viable baseline)
3. **Decision & rationale** (why the chosen option wins on first principles, long-term boundary purity, and binding constraints)
4. **Boundary & Invariant Contract** (feeds directly into `arch-boundary-audit` & `blast-radius`):
   - **Layer rank**: Where the subsystem sits (`L0..LN`) and allowed dependency direction.
   - **Sibling isolation (`A ⊥ B`)**: Which peer adapters/domains must never cross-import.
   - **Core invariants**: The 1–3 arithmetic, capacity, or concurrency invariants to prove upfront (Z3 / TLA+ / tests).
5. **Tradeoffs & risks** (what gets harder, and how we mitigate or detect it)
6. **Verification plan** (the concrete formal checks, tests, stress cases, and benchmarks that prove the design holds)
