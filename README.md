# Systems Architecture & Engineering Review Plugin

A portable AI coding agent plugin bundling short domain pitfall cards and a minimal core policy:

- `rules/AGENTS.md`: Compact (`<= 1,200` B) evidence, boundary, and native-toolchain policy.
- `skills/*/SKILL.md`: Concise pitfall cards (`systems-architecture`, `production-readiness`, `interrogate`, `blast-radius`, `benchmark-checklist`, `show-me-your-work`, `local-retrieval-engineering`).
- `agents/gate-auditor.md`: Clean-context read-only audit subagent.
- `skills/show-me-your-work/scripts/log.py`: Append-only atomic TSV decision trail helper.

All builds, tests, lints, formal solvers, and pre-commit checks run via each project's own native toolchain and git hooks.

## Verification

```sh
python -B scripts/verify_plugin.py --install-hooks
python -B scripts/verify_plugin.py
```

## Credits & Attribution

The `interrogate`, `blast-radius`, `benchmark-checklist`, and `show-me-your-work` cards are adapted from `pstack` essentials; preserve upstream attribution and license terms when redistributing.
