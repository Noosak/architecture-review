---
name: systems-architecture
description: "Architecture design methodology for systems, protocol, embedded, and backend software (data shapes and invariants first, strict layer isolation, bounded concurrency and backpressure, explicit state machines, and lightweight ADRs). Use when designing a new subsystem, planning a major refactor, defining module/protocol boundaries, or evaluating competing designs."
---

# Systems Architecture Design

Design for clarity, bounded resources, and clean failure modes before writing code.

## 1. Frame constraints and invariants first

Before proposing modules or interfaces, write down:
- **Workload & budgets**: throughput target, latency/jitter ceiling, memory/CPU/storage limits, and concurrency model.
- **Core data shapes**: the canonical structs, ownership lifecycle (who owns, borrows, and frees each buffer/slot), and the invariants that must never be violated.
- **Trust & failure boundaries**: what inputs are untrusted, what can disconnect/stall/corrupt, and what happens on overload.

## 2. Enforce hard layer isolation

- **Separate mechanism from policy / protocol**: Transport, framing, retransmission, and slot/memory management must not embed upper-layer application or probe-protocol semantics.
- **Independent adapters**: External protocol or frontend adapters should depend only on narrow, well-defined core contracts — never cross-depend on sibling adapters.
- **Small, honest interfaces**: Prefer narrow traits/headers with explicit ownership and error types over wide "god" contexts or hidden global singletons.

## 3. Concurrency, state, and backpressure

- **Eliminate sharing before adding locks**: Prefer single-owner state, core/thread pinning, and ownership handoff (slot IDs, ring buffers, bounded channels) over fine-grained shared mutable locks.
- **Bound every queue**: Unbounded queues hide overload until OOM or multi-second latency spikes. Every queue/pool must declare its capacity and overflow policy (block, backpressure, drop oldest, or reject with error).
- **Explicit finite state machines**: Model connection, session, and hardware lifecycles as explicit states with legal transitions, absolute deadlines, and idempotent cleanup/retry semantics.

## 4. Wire formats and evolution

- Keep wire formats explicit (endianness, alignment, versioning, length bounds, checksum/framing boundaries).
- Avoid carrying indefinite compatibility layers for internal interfaces: when an architecture evolves cleanly, update all callers in one coordinated wave and delete the obsolete path.

## 5. Lightweight ADR for non-trivial forks

When an architectural choice has real tradeoffs, capture a concise Architecture Decision Record before implementing:
1. **Context & constraints** (the real problem and measurable limits)
2. **Options considered** (at least 2 concrete architectures, including the simplest viable baseline)
3. **Decision & rationale** (why this option wins on the binding constraints)
4. **Boundary & Invariant Contract** (feeds directly into `arch-boundary-audit` & `blast-radius`):
   - **Layer rank**: Where the subsystem sits (`L0..LN`) and allowed dependency direction.
   - **Sibling isolation (`A ⊥ B`)**: Which peer adapters/domains must never cross-import.
   - **Core invariants**: The 1–2 arithmetic or concurrency invariants to anchor and verify (Z3 / TLA+ / tests).
5. **Tradeoffs & risks** (what gets harder, and how we mitigate or detect it)
6. **Verification plan** (the concrete tests, stress cases, formal checks, or benchmarks that prove the design holds)
