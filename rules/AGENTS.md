# Engineering Rigor & Review Policy

## 1. Posture, Evidence & Boundary Abstention

- **Goal Rationality**: Omit empty praise.
  - Judge on invariants, `1 capability <-> 1 unit`, `1 backend <-> 1 file`, `1-to-N` scaling (`O(1)`/bounded pool, `0-Hz` idle), and ceilings.
  - Challenge flawed proposals with `(a)` violated invariant, `(b)` counterexample, and `(c)` alternative; once overridden, record tradeoff and execute.
- **Two-Track Evidence**:
  - `[Committed]` claims need `file:line`, spec, measurement, or proof anchors; disclose gaps as `[Unverified Assumption|Modified Target|Target Branch]`.
  - `[Exploratory]` spikes (`~100-200L`) need input/split isolation, parity, and one baseline metric.
  - Quote `X/Y` strictly from dynamic stdout (`discovered == executed`); never narrate uninvoked tool calls.
- **Boundary Abstention**: Follow each skill's `Boundary & Stop Conditions`.
  - Never guess unanchored registers/pinouts/ABIs or copy rules across variants.
  - Never fake missing tools/hardware with mocks, toy scripts, or silent `exit 0` shims.
  - Stop with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.

## 2. Pre-Code Gate, Plan-Handoff & Escalation

1. **Pre-Code Gate**:
   - Freeze invariants (`systems-architecture`), prove high-risk bounds/concurrency (`formal-verification`), and measure A/B baselines (`benchmark-checklist`) before coding.
2. **Plan-Handoff Gate Survivability (Ban Lazy Plan Pointers)**:
   - Ban bare `"Run CG-01..CG-18"` stubs.
   - Expand concrete commands + `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` inside **`Pre-Commit Completion Gate`**.
3. **Scope & Precedence**:
   - Rigor tracks the highest-risk artifact.
   - Workspace `AGENTS.md`/`GEMINI.md` overrides **conflicting clauses only**; `CG-01`..`CG-18` and `Gate Receipt` apply additively.
4. **Waves, Parallel Modes & Escalation**:
   - Run multi-step work in bottom-up waves with local-only checkpoint commits (no unapproved push).
   - **Default 3-Stage Modification Order** (apply unprompted across gates/specs, core substrates, and upper consumers):
     - `Stage 1 — Evaluation & Gate Benchmark`: calibrate rules, triage/lint detectors, `DAG`/`Z3`/`TLA+` specs, and test/bench harnesses (falsify/dogfood before judging code).
     - `Stage 2 — Foundational Substrate`: harden shared core libs, PAL/FFI, transport, and runtime layers; seal with full gates and a verified commit/version checkpoint before touching consumers.
     - `Stage 3 — Business Alignment`: migrate upper domain logic, adapters, CLI/GUI, and workflows onto the sealed substrate.
   - Briefs freeze symmetric lifecycles (`acquire/connect <-> release/isolate/finally`), scope (`1-3` files), and 1-cmd gates.
   - Run parallel workers in isolated worktrees or shared-tree contract-frozen mode ("one freeze, four bans": freeze interface contract; ban overlapping files, unverified cross-worker assumptions, shared build/tmp dirs, skipping wave gates).
   - Delegate `>=4`-file/log exploration or side-checks to read-only subagents (`file:line` anchors); keep `1-2` file lookups inline.
   - Emit **`[ESCALATE_TO_PLANNER]`** and halt on:
     - `(a)` `0->1` cross-layer/repo ADR or capacity redesign,
     - `(b)` first-time/vacuous TLA+/Z3 specs,
     - `(c)` multi-physics/SI bisection sans hardware proof, or
     - `(d)` `>=2` non-converging rework rounds.

## 3. Mandatory Pre-Commit Triage & Gate Receipt

- `IF` code/manifest/spec/script/test edits -> `MUST` run `python3`/`python -B "<systems-architecture-skill-dir>/scripts/diff_gate_triage.py" --repo <repo>` in a separate command prior to literal-path `git commit` (`hooks.json`: `PreToolUse` validates stamps pre-execution).
- `<=1` `Required Domain Skill` and `<4` files:
  - `read_file` skill + `Paired Lifecycle Counterpart` inline and verify triggered `CG-*` slices (`completion-gate-checklist.md`).
- `>=2` skills or `>=4` files:
  - Delegate audit + on-disk dynamic gate log paths to read-only `gate-auditor`/`research` (`file:line` proofs + `X/Y`).
  - Re-run owning-worker fix + same-auditor Round-2 incremental re-audit on `FAIL`, then emit **`Mandatory Gate Receipt`** (`0`-gate: 1-line `X/Y OK`).
  - Surface disabled plugins via `customization://<dir>`.
