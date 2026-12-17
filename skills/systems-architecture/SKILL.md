---
name: systems-architecture
description: "First-principles architecture design methodology for systems, protocol, embedded, and backend software (single-objective micro/macro module boundaries, zero-leakage single-decision-source contracts, semantic/control/predicate orthogonality, pre-code formal boundary proofs, pre-expansion empirical verification, bounded concurrency, and lightweight ADRs). Use when designing a new subsystem, planning a major refactor, defining module/protocol boundaries, or evaluating competing designs."
---

# Systems Architecture Design

Design from first principles for boundary purity, bounded resources, and provable failure modes **before** writing implementation code.

## 1. First-Principles Modularity (Micro & Macro Layers)

Apply the same boundary discipline recursively to both atomic functional units and composite architectural layers:
- **Single core design goal**: Every module or layer owns one clearly stated responsibility and is judged by long-term structural soundness and future portability — never distorted for short-term patch convenience.
- **Zero-leakage & single-decision-source boundary contracts**: Negotiate only domain-level capabilities and guarantees across boundaries — never leak internal partitioning, private resource-accounting layouts, or concrete library/OS state machines. Any readiness, feasibility, permission, or budget query exported across a boundary MUST derive from (or be strictly bounded by) the exact same effective decision rule that enforces admission or execution, and every advertised guarantee MUST hold unconditionally inside the implementing layer without hidden starvation or deadlock.
- **Semantic & ownership orthogonality**: Keep workloads with incompatible ordering, mutability, lifecycle, or latency semantics on separate abstractions suited to their real semantics. When multiple policies, state machines, or feedback mechanisms react to shared state, assign each failure or input class a single clear owner with explicit precedence and idempotent trigger handling so policies never oscillate or fight.
- **Predicate & signal orthogonality**: Strictly separate reversible advisory/warning signals (hints, scheduling nudges, telemetry thresholds) from irreversible or contract-altering action guards (rejection, cancellation, fallback, destructive overwrite); each consequence class owns its own exact decision predicate.
- **Commit ordering & margin integrity**: Publish state release, admission credit, or status transitions only *after* underlying side-effect completion, and account for runtime overhead when checking strict resource limits (re-verifying invariants after external allocations).
- **Fix limiters in their owning module**: When analysis or measurement exposes a throughput, latency, or contention bottleneck, solve it inside the module that owns the limiter — never warp an adjacent layer's protocol, representation, or abstraction boundary to mask another module's shortcoming.

## 2. Pre-Code Verification Gate (Abstract → Prove → Measure → Implement)

Before drafting implementation code for any non-trivial subsystem, protocol evolution, resource redesign, or cross-layer refactor:
1. **Abstract design & constraints first**: Write down workload budgets (throughput, latency/jitter, memory/CPU/storage, concurrency model), canonical data shapes, ownership lifecycles (owner, borrower, release trigger), trust/failure boundaries, and explicit invariants.
2. **Pre-split shared-contract freeze (parallel workstreams)**: Before dispatching parallel work across modules or contributors, freeze the shared lower-level contract inventory upfront (exact interface names, `1:1` single owner per underlying resource or state, and build-profile visibility) so concurrent tracks never invent overlapping wrappers or divergent fallbacks.
3. **Formal pre-validation of boundaries & flaws**: Before coding, formally check high-risk design boundaries and invariants to expose deadlocks, capacity mismatches, wrap-around errors, multi-regime alignment bugs, or dependency leaks upfront:
   - Structural layer DAG & sibling-isolation rules (`L0..LN`, `A ⊥ B`, transitive closure & intra-node cohesion)
   - SMT / bit-vector proofs (`Z3`) for bounds, alignment, wrap-around, and capacity guarantees quantified across all valid/negotiated runtime granularities
   - State-machine / concurrency model checking (`TLA+` or bounded model checkers) for handoff safety, liveness, and deadlock freedom
4. **Empirical evidence before design expansion**: Whenever competing design forks hinge on quantitative assumptions (batch/message sizing, syscall/IPC overhead, contention, runtime/OS behavior), run a minimal controlled experiment or alternating A/B benchmark (`benchmark-checklist`) *before* expanding the full design. Name the actual limiter from measured data, explicitly disclose whether empirical checks exercised boundary regimes (saturation, contention, failure edges) rather than only interior happy paths, and commit to the branch supported by both first principles and evidence.

## 3. Hard Layer Isolation & Interface Hygiene

- **Separate mechanism from policy / domain semantics**: Transport, framing, retry, scheduling, and resource/buffer management must not embed upper-layer application or domain-specific semantics.
- **Independent sibling adapters**: Peer protocol or frontend adapters depend only on narrow, well-defined core contracts — never cross-depend on sibling adapters.
- **Protocol- & workflow-native abstractions**: Model platform/hardware abstraction layers (PAL/HAL) around portable standard specifications or business workflows — never around a single vendor SDK, runtime, or driver's internal callbacks, coincidental unit sizes/alignments, or sentinel values; use cooperative cancellation and lifecycle shutdown rather than unsafe asynchronous thread termination.
- **Small, honest interfaces & anti-vertex-collapsing cohesion**: Prefer narrow traits/headers (`1 capability contract ↔ 1 cohesive implementation unit`) with explicit ownership and error types over catch-all umbrella/sink interfaces (`*common*`, `*misc*`, omnibus platform headers), multi-contract monoliths, horizontal multi-backend conditional-compilation monoliths (when a PAL/HAL supports multiple OS/runtime backends or distinct sync vs. async capabilities, keep the public contract in a thin facade and isolate each backend: `1 backend ↔ 1 dedicated implementation unit` rather than concatenating conditional blocks into one multi-thousand-line file), or hidden global singletons. Keep top-level composition/wiring roots strictly declarative (dependency assembly and lifecycle startup only — never absorb domain payload/protocol parsers or data-plane engines into composition roots to bypass sibling isolation; surface domain side effects via narrow domain-neutral outcome flags instead). Forbid intermediate pass-through re-exports that launder skip-layer dependencies and process-global mutable callback backdoors; encapsulate mutable state in explicit instance-scoped contexts with complete reset/re-init paths rather than cross-unit mutable globals.
- **Transitive interface, config, ABI & build-matrix hygiene**: Enforce isolation across the transitive closure of public headers and exports: public interfaces must never transitively pull forbidden sibling domain types, raw global build-configuration headers, or unguarded conditional struct fields/alignments that drift across translation units. Verify non-default feature combinations (including minimal/opt-out builds across all targets) and type-check inactive target conditional branches via cross-target checks or secondary toolchains, or explicitly mark uncompiled branches `[Unverified Target Branch]`.
- **Delegation forwarding & exhaustive dispatch**: Forbid silent-degrading defaults on critical forwarding, safety, or wakeup interfaces (require explicit wrapper forwarding), and prefer exhaustive no-wildcard dispatch across variants/capabilities so additions cannot silently bypass an enforcement step.
- **Boundary-edge observability**: Modules enforcing hard limits, admission rules, or fallback/recovery states expose low-overhead, side-effect-free observability of boundary events (utilization extremes, rejections by policy cause, fallback/recovery trigger counts) without perturbing critical execution paths.

## 4. Concurrency, Execution Topology, and Backpressure

- **Single-owner state & explicit handoffs**: Prefer single-owner state and explicit ownership handoffs (bounded channels, immutable snapshots, explicit handle transfer) over fine-grained shared mutable locks.
- **Isolate blocking work from latency-critical paths**: Keep blocking, slow, or bursty I/O off latency-critical execution paths; connect stages with event-driven wakeup primitives (condition variables, OS events, readiness multiplexers) rather than busy waiting or sleep-based polling, and declare every execution context's role, wakeup source, and bounded handoff explicitly.
- **Execution-context compatibility**: Enforce transitive compatibility across call chains (callers in non-blocking, atomic, lock-held, or thread-affine contexts must never invoke blocking, re-entrant, or foreign-context operations), and never model or assume true parallelism for independent workflows serialized on one thread, event loop, or lock.
- **Bound every queue and buffer**: Unbounded queues hide overload until OOM or unbounded tail latency. Every queue or buffer must declare a finite capacity and an explicit overflow policy (block, backpressure, drop oldest, or reject with error).
- **Single retry owner & feedback-loop stability**: At most one layer in a synchronous or causal call chain owns automatic retry (other layers fail-fast or consume a strictly decreasing `RetryBudget`), bounding worst-case amplification (the product of per-layer retries). Adaptive thresholds, load shedders, and mode switchers must enforce hysteresis/cooldown (`enter != exit`) so transient jitter cannot trigger mode flapping or cascading retry storms.
- **Explicit finite state machines**: Model lifecycles as explicit states with legal transitions, explicit deadlines, idempotent trigger consumption (so re-evaluating or cascading from the same event cannot duplicate side effects), and clean retry/teardown semantics.

## 5. Wire Formats and Clean Evolution

- **Explicit wire and storage contracts**: Pin endianness, alignment, versioning, length bounds, and framing/integrity boundaries explicitly.
- **Stale internal shim retirement vs. durable persistence contracts**: Retire shims and obsolete compatibility layers for **internal in-repo interfaces** aggressively in one coordinated wave (updating all callers and deleting superseded assertions/proofs so retired contracts cannot keep reporting green checks). By contrast, **persisted storage, NVM/flash state, and rolling-upgrade external wire formats** MUST carry explicit `magic + schema_version + length + integrity (CRC/hash)` headers, perform crash-consistent atomic commits (`temp-write -> fsync -> atomic rename` or dual-slot A/B commits so mid-write power loss or `SIGKILL` cannot expose torn writes), and verify `v(N-1) -> vN` migration or fail-closed version-mismatch rejection.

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

## 7. Per-Item Completion Defect-Hunt Gate (After Every Non-Trivial Unit)

1. **Reachability & Context**: `>= 1` verified production caller, transitive call-context compatibility, and no self-clobbering setup guards reset before consumption.
2. **Completeness**: All wrapper forwards and variant dispatch matrices covered, with legacy bypasses retired.
3. **Lifecycle & Serialization**: Blocking waits cannot stall their unblocker on the same serial executor; error, timeout, and detach paths cleanly reclaim resources without prematurely dropping active retry state.
4. **Non-Mocked Parity**: Cross-layer and protocol boundaries verified with shared wire/schema fixtures or non-mocked integration paths rather than symmetric per-side mocks.
5. **Anchor & Assertion Sync**: Anchored source constants, mutation tests, and stale test assertions synced with the updated contract.
6. **Cohesion, Capability Uniqueness, Build-Matrix & Transitive Hygiene**: Zero catch-all umbrella dumping, horizontal multi-backend conditional monoliths (`1 backend ↔ 1 dedicated unit` behind a thin contract), declarative-root domain bloat, or skip-layer re-export laundering; `1:1` single-source capability ownership across parallel edits (no duplicate resource wrappers or split bound formulas); explicit config boundaries with zero conditional ABI/alignment drift; non-default feature matrices and cross-target conditional branches compiled cleanly (or explicitly flagged `[Unverified Target Branch]`); and complete instance-state reset across repeated init/teardown cycles.
7. **Numerical, Durable & Retry-Amplification Hygiene**: Cross-backend numerical/fixed-point/SIMD/accelerator parity against a high-precision CPU reference plus `NaN`/`Inf`/subnormal poison checks; torn-write crash consistency (`temp -> fsync -> rename` or A/B commit + integrity headers) on persisted state; and bounded retry amplification (single retry owner or decreasing `RetryBudget`) plus hysteresis on adaptive switches.
