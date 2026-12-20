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
_GIT_OVERRIDE_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_PREFIX",
)
_GIT_COMMIT_RE = re.compile(r"\bgit(?:\.exe)?\b[^\r\n;&|]*\bcommit\b", re.IGNORECASE)
_GIT_C_FLAG_RE = re.compile(r"""-C\s+(?:"([^"]+)"|'([^']+)'|(\S+))""")
_SHELL_C_RE = re.compile(
    r"""^\s*(?:(?:sh|bash|zsh)(?:\.exe)?\s+(?:-\w*c\w*\s+))(?:"([^"]*)"|'([^']*)')\s*$""",
    re.IGNORECASE,
)
_CD_CLAUSE_RE = re.compile(
    r"""^\s*(cd|chdir|pushd|popd|set-location|push-location|pop-location|sl)(?:\s+(.*))?$""",
    re.IGNORECASE,
)
_CD_FLAG_RE = re.compile(r"""^(?:/d|-path|-literalpath)\s+""", re.IGNORECASE)
_TRIAGE_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "systems-architecture"
    / "scripts"
    / "diff_gate_triage.py"
)


def _clean_git_env() -> dict[str, str]:
    """Strip inherited GIT_* hook overrides so subprocesses target their own repo."""
    return {k: v for k, v in os.environ.items() if k not in _GIT_OVERRIDE_VARS}


def _stamp_path(toplevel: str, stamp_dir: Path) -> Path:
    norm = os.path.normcase(os.path.realpath(toplevel))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return stamp_dir / f"{digest}.json"


def _repo_state(path: Path) -> tuple[str, str] | None:
    top = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        env=_clean_git_env(),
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
        env=_clean_git_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    head_sha = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else "UNBORN"
    return toplevel, head_sha


def _is_dirty(repo: Path) -> bool:
    dirty = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        env=_clean_git_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    return dirty.returncode == 0 and bool(dirty.stdout.strip())


def _is_under_dir(path: str, base_dir: Path) -> bool:
    try:
        Path(os.path.realpath(path)).relative_to(Path(os.path.realpath(str(base_dir))))
        return True
    except ValueError:
        return False


def _split_command_clauses(cmd: str) -> list[str]:
    """Split a shell command on `&&`, `||`, `;`, and newlines outside quotes."""
    clauses: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                i += 1
                buf.append(cmd[i])
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch in (";", "\r", "\n"):
            clauses.append("".join(buf))
            buf.clear()
            i += 1
            continue
        if ch in ("&", "|") and i + 1 < n and cmd[i + 1] == ch:
            clauses.append("".join(buf))
            buf.clear()
            i += 2
            continue
        buf.append(ch)
        i += 1
    if buf:
        clauses.append("".join(buf))
    return clauses


def _strip_clause_wrappers(clause: str) -> str:
    s = clause.strip()
    while s.startswith("("):
        s = s[1:].strip()
    while s.endswith(")") and s.count("(") < s.count(")"):
        s = s[:-1].strip()
    return s


def _unquote_arg(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    return s


def _parse_first_token(text: str) -> str:
    s = text.strip()
    if not s:
        return ""
    if s[0] in ('"', "'"):
        q = s[0]
        end = s.find(q, 1)
        return s[1:end] if end != -1 else s[1:]
    return s.split(None, 1)[0]


def _resolve_target_repos(cmd: str, cwd: str) -> list[Path]:
    targets: list[Path] = []
    saw_var = False
    cur_dir: Path | None = Path(cwd) if cwd else None
    dir_stack: list[Path | None] = []

    def _walk(text: str) -> None:
        nonlocal saw_var, cur_dir
        for raw_clause in _split_command_clauses(text):
            clause = _strip_clause_wrappers(raw_clause)
            if not clause:
                continue
            m_sh = _SHELL_C_RE.match(clause)
            if m_sh:
                inner = m_sh.group(1) if m_sh.group(1) is not None else (m_sh.group(2) or "")
                _walk(inner)
                continue
            m_cd = _CD_CLAUSE_RE.match(clause)
            if m_cd:
                verb = m_cd.group(1).lower()
                rest = (m_cd.group(2) or "").strip()
                if verb in ("popd", "pop-location"):
                    if dir_stack:
                        cur_dir = dir_stack.pop()
                    else:
                        cur_dir = None
                        saw_var = True
                    continue
                if verb in ("pushd", "push-location"):
                    dir_stack.append(cur_dir)
                rest = _CD_FLAG_RE.sub("", rest).strip()
                raw_arg = _unquote_arg(_parse_first_token(rest))
                if not raw_arg or raw_arg == "-":
                    cur_dir = None
                    saw_var = True
                    continue
                if (
                    "$" in raw_arg
                    or "%" in raw_arg
                    or raw_arg.startswith("~")
                    or (os.name == "nt" and raw_arg.startswith("/") and not Path(raw_arg).exists())
                ):
                    cur_dir = None
                    saw_var = True
                    continue
                cand = Path(raw_arg)
                cur_dir = cand if cand.is_absolute() else ((cur_dir / cand) if cur_dir is not None else cand)
                continue

            for m_seg in _GIT_COMMIT_RE.finditer(clause):
                seg = m_seg.group(0)
                if re.search(r"--(?:help|version)\b", seg):
                    continue
                c_matches = list(_GIT_C_FLAG_RE.finditer(seg))
                if not c_matches:
                    if cur_dir is not None:
                        targets.append(cur_dir)
                    else:
                        saw_var = True
                    continue
                for mc in c_matches:
                    raw_arg = mc.group(1) or mc.group(2) or mc.group(3) or ""
                    if "$" in raw_arg or "%" in raw_arg or raw_arg.startswith("~"):
                        saw_var = True
                        continue
                    cand = Path(raw_arg)
                    if not cand.is_absolute():
                        anchor = cur_dir if cur_dir is not None else (Path(cwd) if cwd else None)
                        if anchor is not None:
                            cand = anchor / cand
                    targets.append(cand)

    _walk(cmd)
    if saw_var and cwd:
        base = Path(cwd)
        if (base / ".git").exists() and _is_dirty(base):
            targets.append(base)
        if base.is_dir():
            for child in sorted(base.iterdir()):
                if child.is_dir() and (child / ".git").exists() and _is_dirty(child):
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
