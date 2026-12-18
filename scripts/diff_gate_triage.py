#!/usr/bin/env python3
"""Backward-compatible wrapper delegating to canonical skill `diff_gate_triage.py`."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_CANONICAL = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "systems-architecture"
    / "scripts"
    / "diff_gate_triage.py"
)
_SPEC = importlib.util.spec_from_file_location("canonical_diff_gate_triage", _CANONICAL)
if _SPEC is None or _SPEC.loader is None:
    raise RuntimeError(f"Canonical diff_gate_triage.py missing: {_CANONICAL}")
_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MOD
_SPEC.loader.exec_module(_MOD)

analyze_repo = _MOD.analyze_repo
format_human_report = _MOD.format_human_report
main = _MOD.main

if __name__ == "__main__":
    sys.exit(main())
