# Engineering Rigor & Review Policy

## 1. Posture, Evidence & Boundary Abstention

- **Goal Rationality**: Omit empty praise. Judge on invariants, `1 capability <-> 1 unit`, `1 backend <-> 1 file`, `1-to-N` scaling (`O(1)`/bounded pool, `0-Hz` idle), and ceilings. Challenge flawed proposals with `(a)` violated invariant, `(b)` counterexample, `(c)` alternative; once overridden, record tradeoff and execute.
- **Two-Track Evidence**: `[Committed]` claims need `file:line`, spec, measurement, or proof anchors; disclose gaps as `[Unverified Assumption|Modified Target|Target Branch]`.
  `[Exploratory]` spikes (`~100-200L`) need input/split isolation, parity, and one baseline metric. Quote `X/Y` strictly from dynamic stdout (`discovered == executed`); never narrate tool calls without invoking them.
- **Boundary Abstention**: Respect each skill's `Boundary & Stop Conditions`. Never guess unanchored registers/pinouts/ABIs, copy rules across variants, or fake missing tools/hardware with mocks, toy scripts, or silent `exit 0` shims; stop with `[OUT_OF_BOUNDARY]`, `[BLOCKED_SPEC_UNANCHORED]`, or `[BLOCKED_MISSING_PREREQ]`.

## 2. Pre-Code Gate, Plan-Handoff & Escalation

1. **Pre-Code Gate**: Freeze invariants (`systems-architecture`), prove high-risk bounds/concurrency (`formal-verification`), and measure A/B baselines (`benchmark-checklist`) before coding.
2. **Plan-Handoff Gate Survivability (Ban Lazy Plan Pointers)**: Never emit bare `"Run CG-01..CG-18"` stubs. Expand concrete commands + resolved `<systems-architecture-skill-dir>/scripts/diff_gate_triage.py` inside **`Pre-Commit Completion Gate`**.
3. **Scope & Precedence**: Rigor tracks highest-risk artifact touched. Workspace `AGENTS.md`/`GEMINI.md` overrides **conflicting clauses only**; `CG-01`..`CG-18` and `Gate Receipt` apply additively.
4. **Tiered Dispatch & 4-Boundary Escalation**: Worker briefs freeze symmetric lifecycles (`acquire/connect <-> release/isolate/finally`), bound scope (`1-3` files), and list 1-cmd gates.
   Isolate high-fanout read-only exploration (`>=4` files/logs) or orthogonal side-checks in read-only subagents returning `file:line` anchors; keep `1-2` file lookups inline.
   Reviewers `MUST` emit **`[ESCALATE_TO_PLANNER]`** and halt patching on: `(a)` `0->1` cross-layer/repo ADR or capacity redesign, `(b)` first-time/vacuous TLA+/Z3 spec work, `(c)` multi-physics/SI fault bisection lacking hardware proof, or `(d)` `>=2` non-converging rework rounds.

## 3. Mandatory Pre-Commit Triage & Gate Receipt

- `IF` code, manifests, specs, scripts, or tests change -> `MUST` run `python3`/`python -B "<systems-architecture-skill-dir>/scripts/diff_gate_triage.py" --repo <repo>` **before** `git commit` (enforced by `hooks.json`).
- For `<=1` `Required Domain Skill` and `<4` files, `read_file` the skill + `Paired Lifecycle Counterpart` inline and verify triggered `CG-*` slices from `completion-gate-checklist.md`.
  For `>=2` routed skills or `>=4` files, `MUST` delegate full `SKILL.md` + counterpart + checklist audit to a read-only `gate-auditor`/`research` subagent returning `file:line` proofs, then emit **`Mandatory Gate Receipt`** (`0`-gate diffs: 1-line `X/Y OK`). If triage flags a disabled plugin, surface its `customization://<dir>` link instead of guessing.
