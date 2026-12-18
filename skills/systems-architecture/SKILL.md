---
name: systems-architecture
description: "First-principles architecture design methodology for systems, protocol, embedded, and backend software (single-objective micro/macro module boundaries, zero-leakage single-decision-source contracts, semantic/control/predicate orthogonality, pre-code formal boundary proofs, pre-expansion empirical verification, bounded concurrency, 3-tier evolution contracts, and lightweight ADRs). Use when designing a new subsystem, planning a major refactor, defining module/protocol boundaries, or evaluating competing designs."
---

# Systems Architecture Design

Design from first principles for boundary purity, bounded resources, and provable failure modes **before** writing implementation code. Execute [references/completion-gate-checklist.md](./references/completion-gate-checklist.md) (`CG-01`..`CG-16`) as a dedicated gate before marking non-trivial work done.

## 1. First-Principles Modularity (Micro & Macro Layers)

Apply the same discipline recursively to atomic functions and composite architectural layers:
- **Single core design goal**: Every module owns one stated responsibility judged by long-term structural soundness and portability — never distorted for short-term convenience.
- **Zero-leakage, single-decision-source contracts**: Negotiate domain capabilities only; never leak internal pool partitioning or concrete runtime state machines. Exported readiness/admission/budget checks MUST derive from the same rule that enforces execution, and every advertised capability must hold unconditionally without hidden starvation or deadlock.
- **Semantic & ownership orthogonality**: Keep workloads with conflicting ordering, mutability, lifecycle, or latency semantics on distinct native abstractions. When multiple policies react to shared state, give each input/failure class a single owner with idempotent trigger handling.
- **Predicate & signal orthogonality**: Keep reversible advisory warnings separate from irreversible state transitions (rejection, cancellation, fallback, overwrite); each consequence class owns its own predicate.
- **Commit ordering & overhead-inclusive margins**: Publish state release, admission credits, or readiness only *after* side-effect completion; include metadata/alignment overhead in capacity bounds and re-check headroom after external allocations.
- **Fix limiters inside their owning module**: Solve bottlenecks where they originate — never stretch adjacent timeouts, retry windows, or staging buffers to mask another module's blocking or capacity defect.

## 2. Pre-Code Verification Gate (`Abstract -> Prove -> Measure -> Implement`)

Before writing implementation code for a subsystem, protocol change, resource redesign, or cross-layer refactor:
1. **Abstract design & budgets**: Specify throughput/latency/memory limits, canonical data shapes, ownership lifecycles, trust boundaries, and invariants.
2. **Pre-split contract freeze**: Before dispatching parallel workstreams, freeze shared lower-level interfaces (`1:1` owner per resource/state, profile visibility) so tracks cannot invent duplicate wrappers.
3. **Formal boundary pre-verification**: Verify layer DAG / sibling isolation (`L0..LN`, `A ⊥ B`), Z3 bit-vector/capacity bounds quantified across all valid runtime granularities, and TLA+/model-checked lifecycle concurrency upfront.
4. **Empirical check before expansion**: When competing forks rest on quantitative assumptions, run a minimal controlled experiment (`benchmark-checklist`) first, identify the true limiter, and state whether boundary regimes (saturation, contention, errors) were tested.
5. **Scope-triggered escalation**: Rigor tracks the highest-risk artifact modified. If a spike, doc, diagnostic, or test crosses into production code, shared contracts, concurrency, or bounds, pause and run Sections 2 and 7 across all affected build profiles.

## 3. Hard Layer Isolation & Interface Hygiene

- **Mechanism vs. domain semantics**: Transport, framing, retry, scheduling, and buffer pools remain free of upper-layer protocol or application semantics.
- **Independent sibling adapters**: Peer adapters depend only on narrow core contracts, never on sibling adapters.
- **Protocol- & workflow-native abstractions**: Model PAL/HAL layers on standard specs and workflows — never vendor SDK internal callbacks, coincidental unit alignments, or unsafe asynchronous thread termination.
- **Small interfaces & anti-vertex-collapsing**:
  - Keep cohesive single contracts (`1 capability contract <-> 1 unit`); reject catch-all umbrella files (`*common*`, `*misc*`, omnibus headers) and hidden singletons.
  - Isolate multi-backend conditional code behind a thin facade (`1 backend <-> 1 dedicated unit`) instead of concatenating OS/driver variants into horizontal conditional monoliths.
  - Keep composition roots declarative (wiring and startup only — never absorb payload parsers or data-plane engines to dodge layer rules).
  - Forbid pass-through skip-layer re-exports and global mutable callback hooks; scope mutable state to instances with clean reset/re-init paths.
- **Transitive config, ABI & build-matrix hygiene**:
  - Public interfaces must not transitively expose forbidden siblings, global config macros, or unguarded conditional struct fields that drift across translation units.
  - Assert both manifest optionality and resolved minimal-profile dependency graphs (compiling a minimal profile alone does not prove optional heavy deps stay out), and keep minimal entrypoints/help self-consistent.
  - Compile and type-check modified non-default feature sets and cross-target conditional branches, or mark skipped branches `[Unverified Target Branch]`.
- **Wrapper forwarding, exhaustive dispatch & error preservation**: Forbid silent-dropping wrapper defaults, avoid wildcard matching that hides missing cases, and preserve structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across FFI/IPC/layer boundaries.
- **Boundary-edge observability**: Export low-overhead, side-effect-free counters for rejections by cause, utilization extremes, fallbacks, and timeouts.

## 4. Concurrency, Execution Topology, and Backpressure

- **Single-owner state & explicit handoffs**: Prefer explicit bounded channels, immutable snapshots, or handle transfers over scattered fine-grained locks.
- **Event-driven isolation & context safety**: Keep slow/blocking I/O off latency-critical paths; enforce transitive call-context compatibility (never reach blocking/foreign operations from ISR, atomic, or held-lock callers; never block on the serial executor/lock needed by the unblocker).
- **Bounded queues & explicit overflow**: Every queue/buffer declares a finite capacity and deterministic overflow behavior (`block`, `backpressure`, `drop-oldest`, or typed error).
- **Single retry owner & adaptive hysteresis**: Assign automatic retry to at most one layer per causal chain (or pass a decreasing `RetryBudget`); require `enter != exit` hysteresis on adaptive mode switches.
- **Monotonic cross-layer timing & async offload**: Keep inner blocking steps and attempt budgets strictly smaller than enclosing lease/watchdog/health ceilings; offload slow work to bounded async execution with progress status and cooperative cancellation.
- **Two-phase acquisition & reverse partial-init rollback**: On step `k/N` initialization, attach, or enrollment failure/cancellation, unwind steps `1..k-1` in reverse order without clobbering active sibling instances.
- **Explicit finite state machines**: Define legal transitions, absolute deadlines, idempotent trigger consumption, and clean teardown/reset semantics.

## 5. Wire Formats and Clean Evolution (3-Tier Taxonomy)

Classify every modified contract explicitly rather than applying one rule blindly:
1. **Co-deployed internal single-binary / single-repo interfaces**: Migrate all callers and delete legacy compatibility shims in the same change. For **Extract-and-Retire** splits into lower leaf crates, delete old copies and re-point callers; where layering forbids direct import, lock mirrored constants/limits with compile-time equality assertions at the bridging layer.
2. **Decoupled cross-process local IPC & cross-device rolling wire contracts**: When peers evolve asynchronously (e.g., daemon <-> CLI/plugin or host <-> flashed firmware), require explicit version/capability negotiation, defined handling for unknown fields/TLVs, and fail-closed version-mismatch errors rather than silent misinterpretation.
3. **Durable persisted storage / NVM state**: Pin endianness, framing, and `magic + version + length + integrity (CRC/hash)` headers; commit via `write-temp -> fsync -> atomic rename` or A/B journaled slots and test `v(N-1)` migration or fail-closed rejection.

## 6. Lightweight ADR for Non-Trivial Forks

Before implementing a non-trivial fork, capture a short ADR:
1. **Context & constraints** (problem, limits, pre-expansion empirical data)
2. **Options considered** (`>= 2` real designs, including simplest baseline)
3. **Decision & rationale** (first principles, boundary purity, binding limits)
4. **Boundary & Invariant Contract** (feeds `arch-boundary-audit` & `blast-radius`): Layer rank (`L0..LN`), Sibling isolation (`A ⊥ B`), Core invariants (`1–3` Z3/TLA+/test claims)
5. **Tradeoffs & risks** (what gets harder, mitigation/detection)
6. **Execution & verification plan** (formal checks, stress/conservation tests, benchmarks; expand a concrete **`Pre-Commit Completion Gate`** step listing `diff_gate_triage.py` plus exact feature/script commands rather than vague `"Run CG-01..CG-16"` pointers)

## 7. Pre-Commit Completion Gate (No Receipt = Incomplete)

Run `python "<architecture-review>/scripts/diff_gate_triage.py" --repo <repo>` against the change, verify every triggered gate in [references/completion-gate-checklist.md](./references/completion-gate-checklist.md) (`CG-01`..`CG-16`), and output the **Gate Receipt** table (`Gate | Verdict | Command / file:line Proof`) before committing or finishing:
- Cover cohesion/anti-collapsing (`CG-01`..`CG-04`), compatibility/rollback/error taxonomy (`CG-05`..`CG-08`), concurrency/budgets/numerical safety (`CG-09`..`CG-12`), and minimal dep graph, negative split-artifact separation, end-to-end diff-to-gate execution, falsifiable exact error-variant + resource-conservation tests, and doc/anchor sync (`CG-13`..`CG-16`).
- Disclose every unexecuted conditionally-guarded target or inactive branch explicitly as `[Unverified Modified Target]` / `[Unverified Target Branch]`.
