# Review Rubric

Review through whichever lenses are relevant. Not every lens applies to every change.

## Correctness

Does the code actually do what the intent says it should?

- Edge cases: empty inputs, nil/undefined, boundary values, concurrent access
- Error handling: are errors caught, propagated, or silently swallowed?
- Off-by-one, type coercion, integer overflow, string encoding
- State management: race conditions, stale closures, dangling references
- Do both the happy path and the sad path work?
- Idempotency: what happens if this operation runs twice, or if a previous run crashed halfway? If the answer is "it depends on what state was left behind," a reconciliation step is missing.
- Concurrency: if multiple actors can touch the same mutable state (files, branches, shared data), is access serialized structurally (locks, sequential phases, exclusive ownership), or by conventions that won't hold?
- Commit ordering & margin accounting: are state releases, admission credits, or status transitions published only *after* underlying side-effect completion, and do strict resource bounds include runtime overhead (re-verified after external allocations)?
- Call-context & serialization safety: can a non-blocking, atomic, lock-held, or thread-affine caller reach a blocking, re-entrant, or foreign-context operation, or can a blocking wait stall its unblocker on the same serial executor?
- Unwired & self-clobbering guards: does a defensive guard have zero production callers, or does setup/reset logic clear it before its consumer reads it?
- Numerical, quantized & accelerator parity: do floating-point, fixed-point, quantized, SIMD, or accelerator kernels match a high-precision CPU reference within explicit bounds, and isolate `NaN`/`Inf`/subnormal poison?
- Crash consistency & torn writes: can a mid-write kill or power loss leave persisted files or flash/NVM blocks half-written and accepted on reload?
- Retry amplification & feedback oscillation: do stacked retries across layers multiply into `N x M` retry storms, or do adaptive thresholds lack hysteresis and flap around jitter?
- Cross-layer budget ordering & blocking offload: does any synchronous blocking step, stretched timeout, or retry window violate an independent health, lease, watchdog, or stall ceiling in a coupled layer instead of offloading long-running work to bounded asynchronous execution with explicit progress status and cooperative cancellation?

When you find a potential bug, trace the execution path. Don't just flag "this could be nil". Show the call chain that makes it nil.

## Root Causes vs. Symptoms

Is the code fixing the actual problem or papering over a symptom?

Answering this often requires looking beyond the changed files. Read the surrounding code (callers, callees, type definitions, sibling modules) and understand the architecture the change lives in. Use the tools available to you (Read, Grep, Glob) to follow the call chain, read the types, and understand why the code exists before judging whether the change addresses the right layer.

- Guard clauses that mask a deeper invariant violation
- Retry logic that hides a broken contract
- Timeout inflation or ad-hoc staging buffers in one layer that mask synchronous blocking or capacity defects in another layer
- Type casts that silence a modeling error
- A workaround: why is it needed? What would a proper fix look like?
- A fix in module A that should really be a fix in module B's contract
- Instructions where structure would be better: if the fix is a comment saying "don't do X" or a convention someone has to remember, ask whether it could instead be a type constraint, a lint rule, or a runtime check that makes the wrong thing impossible

## Structural Integrity

Does the code fit well into the system it's part of?

- Boundary discipline: is validation at system boundaries, or scattered through business logic? Validate data once where it enters the system, then trust it internally.
- Abstraction level: is the code mixing high-level orchestration with low-level detail?
- Coupling: does this change introduce dependencies that will make future changes harder?
- Data model fit: do the data structures match the actual access patterns?
- Bolted-on vs. integrated: if the new requirement had been known from the start, would the code look like this, or does the change feel patched onto the existing design?
- Legacy dual-paths: does the change introduce a new API while keeping the old one alive? If there are no external consumers, migrate callers and delete the old path in the same wave. Don't leave compatibility layers that will become permanent. (Exception: persisted storage and rolling-upgrade external wire formats, which require explicit `magic/version/length/integrity` headers and tested version rejection or migration rather than unversioned layout mutation.)
- Wrapper forwarding & exhaustive dispatch: do delegating wrappers explicitly forward critical/defaulted interface methods instead of silently dropping through, and do variant/capability dispatches avoid wildcards that hide missing cases?
- DAG metric-gaming & vertex collapsing: did the change satisfy layer/edge rules by dumping unrelated domains into a catch-all umbrella interface/file, concatenating multiple OS/driver backends or orthogonal sync/async capabilities into a single horizontal conditional-compilation monolith instead of `1 backend ↔ 1 dedicated unit`, pushing domain protocol or data-plane logic up into a declarative composition root, or laundering skip-layer calls through intermediate pass-through re-exports or global mutable hooks?
- Parallel-silo duplication, transitive leaks & dialect assumptions: do multiple interfaces/modules independently wrap the same underlying resource or recompute the same bound formula with divergent guards/fallbacks? Do public interfaces transitively leak global config macros or conditional layout-altering fields, rely on unreset module globals, or bake in one runtime dialect's coincidental unit sizes/alignments or unsafe async thread cancellation?

Don't penalize simple code for lacking abstraction. Premature abstraction is worse than duplication.

## Verification

Can you tell that this code works from reading it?

- Are there tests? Do they test behavior or implementation details?
- Are there assertions/invariants that would catch regressions?
- If this is a bug fix: is there a test for the bug?
- If this touches an integration boundary: is the full path tested?
- Conditional-branch & feature-matrix reachability: were non-default feature combinations (minimal/opt-out builds across all targets) and non-host target conditional branches actually compiled/type-checked, or left uncompiled without explicit `[Unverified Target Branch]` disclosure?
- Scope-escalation completeness: if a task initially framed as lightweight, diagnostic, or test-only crossed into modifying production logic, shared contracts, concurrency, or bounds, did it run full boundary/budget checks and affected build profiles rather than stopping at a local happy-path test?
- Symmetric-mock illusions & stale assertions: do cross-layer tests use shared wire/schema fixtures or non-mocked paths rather than symmetric per-side mocks that hide divergence, and are anchored source constants and assertions synced?
- Check the real thing, not a proxy. If the code checks liveness via file mtime or cached state instead of reading the actual value, that's a verification gap.
- For delegated or async work: does the code verify actual output artifacts, or does it trust self-reports and summaries?

## Complexity Budget

Is the complexity justified by what the code accomplishes?

- Code that could be simpler without losing correctness or clarity
- Abstractions that serve only one call site
- Configuration or parameterization for cases that don't exist yet
- Dead code, unused imports, vestigial parameters
- Over-engineering: "just in case" code paths with no current callers
- Obsolete compatibility paths kept alive for transitional stability that's no longer needed. If the migration is done, delete the scaffolding
- Does the user experience justify the complexity? Every feature, control, and option should earn its place. Half-finished features are worse than missing ones.

Simpler is better unless simpler is wrong.

## Security

For each security finding, trace the input path through the code and show it.

- User input flowing to dangerous sinks (SQL, shell, eval, innerHTML) without sanitization
- Authentication/authorization gaps in new endpoints
- Secrets in code, logs, or error messages
- TOCTOU (time-of-check-time-of-use) in security-critical paths
- Algorithmic-complexity and asymmetric resource exhaustion on size-valid inputs: unkeyed hash-collision floods, superlinear parser backtracking, decompression amplification, or slowloris partial-frame slot pinning
