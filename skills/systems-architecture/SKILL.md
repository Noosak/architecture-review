---
name: systems-architecture
description: "First-principles architecture methodology for systems, protocol, embedded, and backend software (module splits, new backends, CLI/IPC/RPC subcommands, queues/rings, state machines, slot/handle fencing, teardown drain, monotonic timers/timeouts, 3-tier compatibility, Sans-I/O seams, formal boundary proofs, and ADRs). Activate not only for greenfield subsystem design or major refactors, but whenever adding a feature, protocol handler, driver backend, concurrency lifecycle, or queue/timeout boundary."
---

# Systems Architecture Design

Design from first principles for boundary purity, deterministic execution, and provable failure modes **before** writing code. Execute [references/completion-gate-checklist.md](./references/completion-gate-checklist.md) (`CG-01`..`CG-18`) as a dedicated gate before marking non-trivial work done.

## 1. First-Principles Modularity, Ingress & Threats

- **Single core design goal**: Every module owns one stated responsibility judged by long-term structural soundness and portability — never distorted for short-term convenience.
- **Zero-leakage, single-decision-source contracts**: Negotiate domain capabilities only; never leak internal pool partitioning or concrete runtime state machines. Exported readiness/admission/budget checks MUST derive from the same rule that enforces execution, and every advertised capability must hold unconditionally.
- **Semantic, predicate & clock orthogonality**: Keep discrete reliable control separate from lossy streams, reversible advisory warnings separate from irreversible transitions, and unsynchronized clock domains orthogonal.
- **Parse, don't validate at trust ingress (`CG-03`)**: Validate untrusted wire, file, or IPC inputs once at the boundary (`offset + len` overflow, bounds, path traversal, state preconditions) into constrained internal types rather than scattering defensive checks internally.
- **Threat-model proportionality (`CG-03`)**: Security mechanisms must match the build tier's declared threat model — never weaken enforced privilege boundaries, and never inject phantom auth/crypto state machines into tiers that explicitly exempt network/local threat models.
- **Commit ordering & fix limiters at home (`CG-08`)**: Publish credits/releases only after side-effect commit (including metadata overhead), and fix throughput/blocking bottlenecks inside the owning module rather than warping adjacent timeouts.

## 2. Pre-Code Verification Gate (`Abstract -> Prove -> Measure -> Implement`)

Before coding a new subsystem, protocol change, resource redesign, or cross-layer refactor:
1. **Abstract design & budgets**:
   - Specify throughput/latency/memory limits, canonical data shapes, ownership/epoch lifecycles, trust boundaries, and invariants.
   - Include the `1-to-N` scaling budget (`Reactor(M)`/bounded-pool worker ceiling, OS handle reuse, `0-Hz` idle wakeup rate, and per-frame alloc/syscall budget).
   - Run `<skill_dir>/scripts/diff_gate_triage.py --repo <repo> --query "<topic>"` to resolve mounted upstream reference repos/MCPs and raw local specs (`kb_providers.json`) in one pass.
2. **Pre-split contract freeze & wave execution**:
   - Freeze shared lower-level interfaces (`1:1` owner per resource/state, profile visibility) before spawning parallel workstreams.
   - Execute multi-step changes in bottom-up waves with local-only checkpoint commits after each verified wave (never unapproved pushes).
   - Enforce the **3-Stage Cross-System Wave Order**: `Stage 1: Evaluation & Gate Benchmark -> Stage 2: Foundational Substrate [sealed commit/version checkpoint] -> Stage 3: Business & Consumer Alignment`. Never co-mutate substrate and consumers concurrently before the substrate contract freezes and passes its gate matrix.
   - Prefer isolated worktrees (`Workspace: "share"|"branch"`) for concurrent edits/builds.
   - Use shared-tree contract-frozen parallel mode only under "one freeze, four bans": freeze interface contract upfront; ban overlapping files, unverified cross-worker assumptions, shared build/tmp dirs, and skipping wave verification.
3. **Formal boundary pre-verification**: Verify layer DAG (`L0..LN`, `A ⊥ B`), Z3 bit-vector/bounds across all negotiated runtime granularities, and TLA+ concurrency (including epoch fencing and teardown drain ordering).
4. **Empirical check before expansion**: Run a minimal controlled experiment (`benchmark-checklist`) on quantitative forks first, identifying the true limiter and boundary regimes tested.
5. **Scope-triggered escalation**: Rigor tracks the highest-risk artifact modified. Crossing from a spike, doc, diagnostic, or test into production logic immediately activates Sections 2 and 7.

## 3. Hard Layer Isolation, Seams & Interface Hygiene

- **Mechanism vs. domain semantics & independent siblings**: Keep transport/framing/buffer substrates free of upper-layer protocol semantics; peer adapters depend only on narrow core contracts.
- **Protocol- & workflow-native abstractions**: Model PAL/HAL layers on standard protocols/workflows — never vendor SDK internal callbacks, coincidental unit alignments, or unsafe async thread termination; keep lock reentrancy and multi-waiter event broadcast parity across all OS backends (`CG-03`, `CG-06`).
- **Deep modules, anti-collapsing & anti-fragmentation (`CG-01`)**:
  - Keep cohesive contracts (`1 capability <-> 1 deep module`, judged by responsibility and private state ownership rather than line-count caps) and isolate backends (`1 backend <-> 1 dedicated file` behind a thin facade); reject catch-all `*common*`/`*misc*` files and single-file multi-OS monoliths.
  - Treat `> 800L` strictly as an **advisory cohesion-review signal**: extract large inline `#[cfg(test)]` suites or zero-leak stateless codecs/backends first; **never** chop a single-owner state machine into `>= 8`-parameter state-threading helpers, `>= 6` `pub(super)`/`pub(in ...)` leaked struct fields, or `< 50L` micro-fragments.
  - Keep composition roots declarative and forbid pass-through re-export laundering or global mutable callback hooks.
- **Sans-I/O deterministic testability seams (`CG-18`)**: Separate protocol/scheduler logic from wall-clock reads and physical I/O behind injectable seams so timeouts, wrap-around, and reordering replay deterministically without `sleep(...)` sync.
- **Standard build-integrated test runners & parallel conflict isolation (`CG-17`, `CG-18`)**:
  - Drive all suites through standard runners (`cargo nextest`/`cargo test --locked`, `CMake + CTest`, `pytest`/`unittest`) with release-safe assertions wrapped in one-command gate scripts (no ad-hoc shell compiler loops).
  - Keep default suites boardless and parallel-safe (`127.0.0.1:0` ephemeral ports, `TempDir`/PID-scoped IPC/files, isolated worker worktrees/build dirs).
  - Serialize HIL/bench scripts via an exclusive OS file lock plus `Baseline-Delta` teardown.
- **Transitive config, ABI & build-matrix hygiene (`CG-03`, `CG-15`, `CG-17`)**:
  - Isolate public headers/structs from forbidden siblings and raw global config macros.
  - Assert resolved minimal dependency graphs exclude optional heavy crates and keep minimal entrypoints consistent.
  - Compile/check non-default features and cross-target branches (or mark `[Unverified Target Branch]`).
- **Wrappers, dispatch & error preservation (`CG-04`, `CG-09`)**: Forbid silent wrapper method drops, exhaustive-match bypasses, and silent error swallowing (`let _ =` / empty `catch`); preserve structured error classes (`Transient/Busy`, `StaleEpoch`, `PermissionDenied`, `Unsupported`, `FatalFault`) across FFI/IPC boundaries.

## 4. Concurrency, Data Planes, Timebases & Lifecycle Safety

- **Control-plane vs. data-plane decoupling & hot-path determinism (`CG-10`)**:
  - Pre-allocate fixed pools/rings at init; keep high-rate/real-time paths free of per-packet heap allocations, string formatting, shared control locks, and unbounded `O(N)` scans.
  - Coalesce framed I/O via buffered multi-part reads and burst write batching (`flush-before-idle`).
  - Scale `1-to-N` entities with an `O(1)` reactor or bounded `M`-worker pool + cached OS handles instead of unbounded thread-per-entity spawning.
- **Single-owner handoffs, call context & bounded backpressure (`CG-08`, `CG-10`)**:
  - Prefer single-owner state and bounded handoffs; keep ISR/lock-held callers non-blocking and block-free on shared serial executors.
  - Ban lossy overwrite (`drop-oldest`/`drop-newest`) on discrete control channels; lossy stream rings MUST increment explicit discontinuity/drop counters.
- **Monotonic clock & clock-domain orthogonality (`CG-11`)**: Use local monotonic clocks (`CLOCK_MONOTONIC` / `Instant`) for every timeout, lease, backoff, watchdog, and elapsed measurement — never wall-clock time; never subtract raw timestamps across unsynchronized clock domains or couple transport propagation delay into internal timebases.
- **Generation / Epoch fencing (`CG-07`)**: Pair every reusable slot, async handle, timer, or reconnectable session ID with a monotonic `generation`/`epoch` counter; check epoch on return/completion so delayed or stale completions fail/drop cleanly without ABA corruption.
- **Partial-init reverse rollback & Drain-Before-Free teardown (`CG-06`)**: Unwind failed step `k/N` initialization (`1..k-1`) in reverse without clobbering siblings. Ban detached orphan threads/tasks; shut down strictly as **`Stop Admission -> Signal/Cancel -> Bounded Drain/Join -> Free Underlying Pools/Handles`**.
  Prefer level-triggered monotonic cancellation (`watch` / `CancellationToken`) over edge-triggered `Notify` for shutdown/cancel flags; when using `Notify`, scope `pin!(notify.notified())` to the minimal `{ ... }` block so a dropped or cancelled wait never lingers across awaits and steals a FIFO wakeup.
- **Single retry owner, adaptive hysteresis & monotonic budgets (`CG-12`, `CG-13`)**:
  - Keep one `RetryBudget` owner per causal chain and `enter != exit` hysteresis on mode switches.
  - Keep inner blocking waits strictly shorter than enclosing ceilings, with symmetric configurable `write_timeout` alongside `read_timeout`.
  - Enforce `Service-vs-Wait` predicate symmetry (early-return guards in `service()` suppress `0`-delay readiness in `wait()`/`next_deadline()`).
  - Use `0-Hz` event-driven cancellation (no `<=250ms` timeout-polling loops) and offload slow work to cancellable async tasks.

## 5. Wire Formats and Clean Evolution (3-Tier Taxonomy, `CG-05`)

1. **Co-deployed internal single-binary / single-repo contracts**: Migrate all callers and delete legacy compatibility shims in one wave; apply `1:1` **Extract-and-Retire** (`CG-02`: delete duplicates or lock cross-layer constants with compile-time equality asserts).
2. **Decoupled cross-process local IPC & cross-device rolling wire contracts**: Require explicit version/capability negotiation, defined unknown-field/TLV behavior, and fail-closed version-mismatch rejection.
3. **Durable persisted storage / NVM state**: Pin endianness and `magic + version + length + integrity (CRC/hash)` headers; commit atomically (`write-temp -> fsync -> atomic rename` or A/B journaled slots) and test `v(N-1)` migration or rejection.

## 6. Lightweight ADR for Non-Trivial Forks

Before implementing a non-trivial fork, write a brief ADR covering:
- (1) Context & quantitative data, and (2) `>= 2` concrete options;
- (3) First-principles decision, and (4) Boundary & Invariant Contract (Layer rank `L0..LN`, Sibling isolation `A ⊥ B`, Core invariants);
- (5) Tradeoffs/risks;
- (6) Explicit Verification Plan expanding concrete feature/script commands + `<skill_dir>/scripts/diff_gate_triage.py` inside a dedicated **Pre-Commit Completion Gate** step (never bare `"Run CG-01..CG-18"` stubs).

## 7. Pre-Commit Completion Gate (No Receipt = Incomplete)

- Locate `scripts/diff_gate_triage.py` next to this `SKILL.md` (`<skill_dir>/scripts/diff_gate_triage.py`) and run `python3` (or `python`) `-B "<skill_dir>/scripts/diff_gate_triage.py" --repo <repo>`.
- Verify every triggered gate in [references/completion-gate-checklist.md](./references/completion-gate-checklist.md) (`CG-01`..`CG-18`).
- Output the **Gate Receipt** table before committing or finishing (disclose skipped targets as `[Unverified Modified Target]` / `[Unverified Target Branch]`).

## Boundary & Stop Conditions

- **Out of boundary**: Architecture design and contract gates do not invent vendor register maps, PCB/RF physics, or unmeasured capacity limits.
- **Forbidden wrong defaults**: Never accept silent compatibility shims on Tier-2 rolling wires, chop cohesive single-owner state machines to chase line caps, or pass bare `"Run CG-01..CG-18"` stubs instead of concrete commands.
- **Fail-closed stop**: Stop coding and emit `[ESCALATE_TO_PLANNER]` when `0->1` cross-layer invariants conflict, or `[BLOCKED_SPEC_UNANCHORED]` when external protocol/hardware contracts are missing.
