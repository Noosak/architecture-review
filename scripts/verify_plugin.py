#!/usr/bin/env python3
"""Fail-closed plugin verification wrapper for `architecture-review`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
_SHARED_DIR = REPO_ROOT.parent / "scripts"


def main() -> int:
    if (_SHARED_DIR / "_plugin_verifier.py").is_file():
        sys.path.insert(0, str(_SHARED_DIR))
        import _plugin_verifier  # noqa: E402

        return _plugin_verifier.run_verification(
            REPO_ROOT,
            allow_rules_agents_md=True,
            rules_max_bytes=1200,
        )

    if "--install-hooks" in sys.argv[1:]:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), "config", "core.hooksPath", ".githooks"], check=False
        ).returncode
    tp = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(REPO_ROOT / "tests"), "-v"],
        cwd=str(REPO_ROOT), check=False,
    )
    if tp.returncode != 0:
        return tp.returncode
    print("VERIFY PARTIAL / UNVERIFIED (architecture-review standalone mode)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
