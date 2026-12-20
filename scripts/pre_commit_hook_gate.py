#!/usr/bin/env python3
"""Multi-event hook gate (`PreToolUse`, `PostToolUse`, `Stop`) for diff triage."""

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
_TRIAGE_SCRIPTS_DIR = _TRIAGE_SCRIPT.parent


def _repo_state(path: Path) -> tuple[str, str] | None:
    _dgt, triage_router = _load_triage_modules()
    env = triage_router._clean_git_env()
    top = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        env=env,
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
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    head_sha = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else "UNBORN"
    return toplevel, head_sha


def _is_dirty(repo: Path) -> bool:
    _dgt, triage_router = _load_triage_modules()
    dirty = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        env=triage_router._clean_git_env(),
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


def _stamp_path(toplevel: str, stamp_dir: Path) -> Path:
    norm = os.path.normcase(os.path.realpath(toplevel))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return stamp_dir / f"{digest}.json"


def _load_triage_modules():
    sdir = str(_TRIAGE_SCRIPTS_DIR)
    if sdir not in sys.path:
        sys.path.insert(0, sdir)
    import _triage_skill_router  # noqa: E402
    import diff_gate_triage  # noqa: E402

    return diff_gate_triage, _triage_skill_router


def _session_state_path(conv_id: str, stamp_dir: Path) -> Path:
    digest = hashlib.sha256((conv_id or "default").encode("utf-8")).hexdigest()[:24]
    return stamp_dir / f"session_edits_{digest}.json"


def _load_json_dict(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_dict(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            delete=False,
        ) as fh:
            tmp_path = fh.name
            fh.write(json.dumps(data, indent=2) + "\n")
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def _is_exploratory_only(changed_files: list[str]) -> bool:
    if not changed_files:
        return False
    for raw in changed_files:
        norm = raw.replace("\\", "/")
        if not (norm.startswith(("sandbox/", "scratch/")) or "/sandbox/" in f"/{norm}"):
            return False
    return True


def _handle_post_tool_use(
    payload: dict,
    *,
    use_stamp_dir: Path,
    use_exempt_root: Path,
) -> dict:
    tc = payload.get("toolCall") or {}
    if tc.get("name") not in ("edit_file", "write_file") or payload.get("error"):
        return {}
    target_path = str((tc.get("args") or {}).get("Path") or "")
    if not target_path:
        return {}
    artifact_dir = str(payload.get("artifactDirectoryPath") or "")
    if artifact_dir and _is_under_dir(target_path, Path(artifact_dir)):
        return {}
    parent = Path(target_path).parent
    if not parent.exists():
        return {}
    info = _repo_state(parent)
    if info is None:
        return {}
    toplevel, _head_sha = info
    if _is_under_dir(toplevel, use_exempt_root):
        return {}
    conv_id = str(payload.get("conversationId") or "default")
    sess_path = _session_state_path(conv_id, use_stamp_dir)
    data = _load_json_dict(sess_path)
    repos = data.get("repos")
    if not isinstance(repos, dict):
        repos = {}
    prev = repos.get(toplevel) if isinstance(repos.get(toplevel), dict) else {}
    repos[toplevel] = {
        "edited_ts": time.time(),
        "nudged_digest": str(prev.get("nudged_digest") or ""),
    }
    data["repos"] = repos
    _save_json_dict(sess_path, data)
    return {}


def _handle_stop(
    payload: dict,
    *,
    use_stamp_dir: Path,
    use_exempt_root: Path,
) -> dict[str, str]:
    if (
        payload.get("terminationReason") != "NO_TOOL_CALL"
        or bool(payload.get("continuationActive"))
        or payload.get("fullyIdle") is False
    ):
        return {"decision": "allow"}
    conv_id = str(payload.get("conversationId") or "default")
    sess_path = _session_state_path(conv_id, use_stamp_dir)
    data = _load_json_dict(sess_path)
    repos = data.get("repos")
    if not isinstance(repos, dict) or not repos:
        return {"decision": "allow"}

    diff_gate_triage, triage_router = _load_triage_modules()
    now = time.time()
    updated_repos: dict[str, dict] = {}
    nudge_result: dict[str, str] | None = None

    for toplevel, raw_entry in list(repos.items()):
        entry = dict(raw_entry) if isinstance(raw_entry, dict) else {}
        edited_ts = float(entry.get("edited_ts", 0.0))
        repo_path = Path(toplevel)
        if (
            not (0.0 <= (now - edited_ts) <= STAMP_TTL_SECONDS)
            or not repo_path.is_dir()
            or _is_under_dir(toplevel, use_exempt_root)
            or not _is_dirty(repo_path)
        ):
            continue
        cur_digest = triage_router.compute_repo_diff_digest(toplevel)
        if not cur_digest:
            continue
        updated_repos[toplevel] = entry
        if nudge_result is not None or entry.get("nudged_digest") == cur_digest:
            continue
        stamp_data = _load_json_dict(_stamp_path(toplevel, use_stamp_dir))
        if (
            stamp_data
            and (0.0 <= (now - float(stamp_data.get("ts", 0.0))) <= STAMP_TTL_SECONDS)
            and stamp_data.get("diff_digest") == cur_digest
        ):
            entry["nudged_digest"] = cur_digest
            continue
        report = diff_gate_triage.analyze_repo(repo_path, write_stamp=False)
        gates = report.get("triggered_gates") or {}
        if _is_exploratory_only(report.get("changed_files") or []) or not gates:
            # Never auto-write a head_sha-wide PreToolUse stamp here; track digest only.
            entry["nudged_digest"] = cur_digest
            continue
        entry["nudged_digest"] = cur_digest
        gate_list = ", ".join(sorted(gates.keys()))
        ev_items: list[str] = []
        for gid in sorted(gates.keys()):
            for hit in gates[gid]:
                ev_items.append(f"{gid}:{hit['evidence']}")
                if len(ev_items) >= 3:
                    break
            if len(ev_items) >= 3:
                break
        ev_suffix = f" (e.g. {', '.join(ev_items)})" if ev_items else ""
        nudge_result = {
            "decision": "continue",
            "reason": (
                f"Uncommitted edits in {toplevel} triggered {len(gates)} completion gate(s) "
                f"({gate_list}){ev_suffix} without a fresh diff_gate_triage run. "
                f'Run: python -B "{_TRIAGE_SCRIPT}" --repo "{toplevel}" '
                "and resolve or verify the triggered items before finishing this turn."
            ),
        }

    data["repos"] = updated_repos
    _save_json_dict(sess_path, data)
    return nudge_result if nudge_result is not None else {"decision": "allow"}


def evaluate_hook_payload(
    payload: dict,
    *,
    stamp_dir: Path | None = None,
    exempt_temp_root: Path | None = None,
) -> dict[str, str]:
    """Return hook decision dict for `PreToolUse`, `PostToolUse`, or `Stop`."""
    event = str(payload.get("hookEventName") or "PreToolUse")
    use_stamp_dir = stamp_dir if stamp_dir is not None else (Path(tempfile.gettempdir()) / STAMP_DIR_NAME)
    use_exempt_root = exempt_temp_root if exempt_temp_root is not None else Path(tempfile.gettempdir())
    if event == "PostToolUse":
        return _handle_post_tool_use(payload, use_stamp_dir=use_stamp_dir, use_exempt_root=use_exempt_root)
    if event == "Stop":
        return _handle_stop(payload, use_stamp_dir=use_stamp_dir, use_exempt_root=use_exempt_root)

    tc = payload.get("toolCall") or {}
    if tc.get("name") != "run_command":
        return {"decision": "allow"}
    cmd = str((tc.get("args") or {}).get("CommandLine") or "")
    if not _GIT_COMMIT_RE.search(cmd):
        return {"decision": "allow"}

    cwd = str(payload.get("cwd") or "")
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
                    and (0.0 <= (now - float(data.get("ts", 0.0))) <= STAMP_TTL_SECONDS)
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
    payload: dict = {}
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        print(json.dumps(evaluate_hook_payload(payload)))
    except Exception:
        event = str(payload.get("hookEventName") or "PreToolUse") if isinstance(payload, dict) else "PreToolUse"
        print(json.dumps({} if event == "PostToolUse" else {"decision": "allow"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
