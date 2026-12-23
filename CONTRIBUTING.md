# Contributing (`architecture-review`)

1. Keep `rules/AGENTS.md` under `1,200` bytes with strict LF (`\n`).
2. Keep `skills/*/SKILL.md` concise, timeless pitfall cards (no global hook engines or project-specific hardcoding).
3. Never commit local paths, credentials, LAN IPs, or OS/shell wrapper assumptions.
4. Enable the hook once with `python -B scripts/verify_plugin.py --install-hooks` and run `python -B scripts/verify_plugin.py` cleanly before committing.
