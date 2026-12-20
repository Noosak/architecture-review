# Contributing & Update Discipline (`architecture-review`)

Maintain high signal-to-noise ratio and zero drift across skills, rules, and helper scripts:

1. **Script-First Over Prose Accretion**:
   - Whenever a defect class can be detected mechanically from Git diffs or files, add the detector to `skills/systems-architecture/scripts/diff_gate_triage.py` and a regression test in `tests/test_architecture_review.py` instead of appending long clauses to prose.
2. **`1:1` SSOT & Anti-Bloat Ceilings**:
   - Register per-item completion gates once in `skills/systems-architecture/references/completion-gate-checklist.md` (`CG-01`..`CG-18`), and map high-frequency triggers in `rules/AGENTS.md` without duplicating paragraphs.
   - Keep `rules/AGENTS.md` under `5,800` bytes and `< 400` chars per line, all `.md` lines `< 600` chars, all `.py` scripts `< 800` lines, and strict LF (`\n`) line endings on all text files and shell scripts.
3. **Zero Domain or Platform Coupling**:
   - Never introduce workspace-specific project identifiers, local machine paths, credentials, LAN IPs, or OS/shell wrapper assumptions in skills or rules.
4. **Mandatory Verification Gate & Pre-Commit Hook**:
   - Enable the tracked hook once after cloning:
     `python -B scripts/verify_plugin.py --install-hooks`
   - Run `python -B scripts/verify_plugin.py` cleanly (`VERIFY PASSED`, `0` skipped tests, `0` sanitization findings) before committing or pushing.
5. **Routing-First & Spec-Anchored Authoring**:
   - Route domain, language, benchmark, and test-harness rules to their dedicated domain skills instead of expanding core architecture gates; never generalize a single transport/OS variant across a multi-variant specification without citing the spec section per variant.
