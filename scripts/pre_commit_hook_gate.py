#!/usr/bin/env python3
"""PreToolUse hook denying `git commit` until diff_gate_triage.py stamps current HEAD."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

STAMP_DIR_NAME = "agy_triage_stamps"
STAMP_TTL_SECONDS = 1800
_GIT_COMMIT_RE = re.compile(r"\bgit(?:\.exe)?\b[^\r\n;&|]*\bcommit\b", re.IGNORECASE)
_GIT_C_FLAG_RE = re.compile(r"""-C\s+(?:"([^"]+)"|'([^']+)'|(\S+))""")
_TRIAGE_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "systems-architecture"
    / "scripts"
    / "diff_gate_triage.py"
)


def _stamp_path(toplevel: str, stamp_dir: Path) -> Path:
    norm = os.path.normcase(os.path.realpath(toplevel))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return stamp_dir / f"{digest}.json"


def _repo_state(path: Path) -> tuple[str, str] | None:
    top = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if top.returncode != 0 or not top.stdout.strip():
        return None
    toplevel = os.path.realpath(top.stdout.strip())
    head = subprocess.run(
        ["git", "-C", toplevel, "rev-parse", "--verify", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    head_sha = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else "UNBORN"
    return toplevel, head_sha


def _is_under_dir(path: str, base_dir: Path) -> bool:
    try:
        Path(os.path.realpath(path)).relative_to(Path(os.path.realpath(str(base_dir))))
        return True
    except ValueError:
        return False


def _resolve_target_repos(cmd: str, cwd: str) -> list[Path]:
    targets: list[Path] = []
    saw_var = False
    for m_seg in _GIT_COMMIT_RE.finditer(cmd):
        seg = m_seg.group(0)
        if re.search(r"--(?:help|version)\b", seg):
            continue
        c_matches = list(_GIT_C_FLAG_RE.finditer(seg))
        if not c_matches:
            if cwd:
                targets.append(Path(cwd))
            continue
        for mc in c_matches:
            raw_arg = mc.group(1) or mc.group(2) or mc.group(3) or ""
            if "$" in raw_arg or "%" in raw_arg:
                saw_var = True
                continue
            cand = Path(raw_arg)
            if not cand.is_absolute() and cwd:
                cand = Path(cwd) / cand
            targets.append(cand)
    if saw_var and cwd:
        base = Path(cwd)
        if (base / ".git").exists():
            targets.append(base)
        if base.is_dir():
            for child in sorted(base.iterdir()):
                if child.is_dir() and (child / ".git").exists():
                    dirty = subprocess.run(
                        ["git", "-C", str(child), "status", "--porcelain"],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        check=False,
                    )
                    if dirty.returncode == 0 and dirty.stdout.strip():
                        targets.append(child)
    return targets


def evaluate_hook_payload(
    payload: dict,
    *,
    stamp_dir: Path | None = None,
    exempt_temp_root: Path | None = None,
) -> dict[str, str]:
    """Return PreToolUse decision dict (`allow` or `deny`)."""
    tc = payload.get("toolCall") or {}
    if tc.get("name") != "run_command":
        return {"decision": "allow"}
    cmd = str((tc.get("args") or {}).get("CommandLine") or "")
    if not _GIT_COMMIT_RE.search(cmd):
        return {"decision": "allow"}

    cwd = str(payload.get("cwd") or "")
    use_stamp_dir = stamp_dir if stamp_dir is not None else (Path(tempfile.gettempdir()) / STAMP_DIR_NAME)
    use_exempt_root = exempt_temp_root if exempt_temp_root is not None else Path(tempfile.gettempdir())
    now = time.time()
    seen_tops: set[str] = set()

    for target in _resolve_target_repos(cmd, cwd):
        info = _repo_state(target)
        if info is None:
            continue
        toplevel, head_sha = info
        if toplevel in seen_tops:
            continue
        seen_tops.add(toplevel)
        if _is_under_dir(toplevel, use_exempt_root):
            continue

        sp = _stamp_path(toplevel, use_stamp_dir)
        valid = False
        if sp.is_file():
            try:
                data = json.loads(sp.read_text(encoding="utf-8"))
                valid = (
                    data.get("head_sha") == head_sha
                    and (now - float(data.get("ts", 0.0))) <= STAMP_TTL_SECONDS
                )
            except Exception:
                valid = False
        if not valid:
            return {
                "decision": "deny",
                "reason": (
                    f"Missing fresh diff_gate_triage stamp for {toplevel} (HEAD={head_sha[:7]}). "
                    f'Run: python -B "{_TRIAGE_SCRIPT}" --repo "{toplevel}" '
                    "and read its Required Domain Skills before git commit."
                ),
            }
    return {"decision": "allow"}


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        print(json.dumps({"decision": "allow"}))
        return 0
    print(json.dumps(evaluate_hook_payload(payload)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
