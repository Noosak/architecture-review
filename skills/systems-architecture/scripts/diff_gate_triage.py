#!/usr/bin/env python3
"""Zero-dependency Git diff auto-triage tool for CG-01..CG-18 completion gates.

Scans working-tree, staged, untracked, or `--base <rev>` changes in a Git repo
and maps concrete diff signals (`file:line`) to triggered Completion Gate IDs
plus a ready-to-fill Gate Receipt table so fast execution models never miss
diff-bound verification obligations.

Usage:
    python diff_gate_triage.py --repo . [--base HEAD] [--json] [--fail-on-triggers]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

CODE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".py", ".go",
    ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".swift", ".zig",
}
MANIFEST_NAMES = {"Cargo.toml", "CMakeLists.txt", "pyproject.toml", "package.json"}
SCRIPT_NAME_RE = re.compile(r"(?:build|check|audit|verify|gate|sanitize|tlc|report|triage)", re.IGNORECASE)
CATCHALL_STEM_RE = re.compile(r"(?:^|[_-])(common|misc|utils?|helpers?)(?:$|[_-])", re.IGNORECASE)
MULTI_OS_PATTERNS = {
    "windows": re.compile(r'(?:target_os\s*=\s*"win[d]ows"|\b_WIN[3]2\b|\bos\.name\s*==\s*"[n]t"|\b[c]fg!\(\s*win[d]ows\b)'),
    "linux": re.compile(r'(?:target_os\s*=\s*"lin[u]x"|\b__lin[u]x__\b|\bsys\.platform\.startswith\(\s*"lin[u]x")'),
    "macos": re.compile(r'(?:target_os\s*=\s*"mac[o]s"|\b__APP[L]E__\b|\bsys\.platform\s*==\s*"dar[w]in")'),
}
CONDITIONAL_GUARD_RE = re.compile(
    r"(#\[(?:[c]fg|cfg_attr)\([^)]+\)|^\s*#\s*(?:if[d]ef|if[n]def)\s+\S+|^\s*#\s*if\s+[^\n]*\bdef[i]ned\s*\()"
)
PURE_TEST_CFG_RE = re.compile(r"^#\[[c]fg\(\s*test\s*\)\]$")
DEF_SYMBOL_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?"
    r"(?:fn|struct|enum|trait|const|static|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)
BOILERPLATE_SYMBOLS = {
    "default", "update", "render", "format", "helper", "config", "options",
    "status", "handle", "decode", "encode", "verify", "builder", "module",
    "client", "server", "from_str", "try_from", "display",
}
BARED_ERR_ASSERT_RE = re.compile(r"(\.[i]s_err\(\s*\)|assert[R]aises\s*\(\s*Exception\b)")
UNSAFE_PANIC_RE = re.compile(r"(\.un[w]rap\(\s*\)|\bpan[i]c!\s*\()")
SILENT_SWALLOW_RE = re.compile(
    r"(?:^\s*l[e]t\s+[_]\s*=\s*[^;]+;|^\s*[e]xcept(?:\s+Exception)?\s*:\s*pas[s]\b)"
)
WALL_CLOCK_RE = re.compile(
    r"(?:\bSystem[T]ime::now\b|\bCLOCK_REAL[T]IME\b|\btime\.[t]ime\(\s*\)|\bDate\.[n]ow\(\s*\)|\bgettimeof[d]ay\s*\()"
)
FIXED_SLEEP_RE = re.compile(
    r"\b(?:thread::s[l]eep|tokio::time::s[l]eep|time\.s[l]eep|u[s]leep|nanos[l]eep|vTask[D]elay)\s*\("
)
HUNK_HDR_RE = re.compile(r"^@@\s+-\d+(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s+@@")


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _has_head_commit(repo: Path) -> bool:
    return _run_git(repo, ["rev-parse", "--verify", "HEAD"]).returncode == 0


def _collect_tracked_files(repo: Path) -> list[str]:
    proc = _run_git(repo, ["ls-files", "-z"])
    if proc.returncode != 0:
        return []
    return [p.replace("\\", "/") for p in proc.stdout.split("\0") if p]


def _collect_untracked_files(repo: Path) -> list[str]:
    proc = _run_git(repo, ["ls-files", "-z", "--others", "--exclude-standard"])
    if proc.returncode != 0:
        return []
    return [p.replace("\\", "/") for p in proc.stdout.split("\0") if p]


def _collect_changed_paths_and_added_lines(
    repo: Path,
    base: str | None,
) -> tuple[set[str], dict[str, list[tuple[int, str]]]]:
    changed_files: set[str] = set()
    added_by_file: dict[str, list[tuple[int, str]]] = defaultdict(list)

    has_head = _has_head_commit(repo)
    effective_base = base or ("HEAD" if has_head else None)

    if effective_base:
        name_proc = _run_git(repo, ["diff", "--name-only", effective_base, "--"])
        if name_proc.returncode == 0:
            for line in name_proc.stdout.splitlines():
                rel = line.strip().replace("\\", "/")
                if rel:
                    changed_files.add(rel)

        diff_proc = _run_git(repo, ["diff", "--unified=0", effective_base, "--"])
        if diff_proc.returncode == 0:
            cur_file: str | None = None
            next_lineno = 1
            for raw in diff_proc.stdout.splitlines():
                if raw.startswith("+++ "):
                    target = raw[4:].strip()
                    if target == "/dev/null":
                        cur_file = None
                    elif target.startswith("b/"):
                        cur_file = target[2:].replace("\\", "/")
                    else:
                        cur_file = target.replace("\\", "/")
                    continue
                m_hunk = HUNK_HDR_RE.match(raw)
                if m_hunk:
                    next_lineno = int(m_hunk.group(1))
                    continue
                if raw.startswith("+") and not raw.startswith("+++") and cur_file is not None:
                    added_by_file[cur_file].append((next_lineno, raw[1:]))
                    next_lineno += 1
    else:
        for rel in _collect_tracked_files(repo):
            changed_files.add(rel)
            fp = repo / rel
            if fp.is_file() and (fp.suffix.lower() in CODE_EXTENSIONS or fp.name in MANIFEST_NAMES):
                for idx, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    added_by_file[rel].append((idx, line))

    for rel in _collect_untracked_files(repo):
        changed_files.add(rel)
        fp = repo / rel
        if fp.is_file() and fp.stat().st_size <= 1_048_576:
            try:
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                added_by_file[rel].append((idx, line))

    return changed_files, added_by_file


def _is_test_path(rel: str) -> bool:
    low_parts = [p.lower() for p in Path(rel).parts]
    stem = Path(rel).stem.lower()
    return (
        "tests" in low_parts
        or "test" in low_parts
        or "examples" in low_parts
        or stem.startswith("test_")
        or stem.endswith("_test")
        or stem.endswith("_tests")
    )


def analyze_repo(repo: Path, base: str | None = None) -> dict[str, Any]:
    """Inspect repo diff + untracked files and emit structured CG-* trigger findings."""
    repo = repo.resolve()
    changed_files, added_by_file = _collect_changed_paths_and_added_lines(repo, base)
    tracked_files = _collect_tracked_files(repo)

    gates: dict[str, list[dict[str, str]]] = defaultdict(list)

    def _add(gate_id: str, reason: str, evidence: str) -> None:
        item = {"reason": reason, "evidence": evidence}
        if item not in gates[gate_id]:
            gates[gate_id].append(item)

    candidate_symbols: list[tuple[str, str, int]] = []

    for rel in sorted(changed_files):
        p = repo / rel
        if not p.is_file():
            continue
        name = p.name
        stem = p.stem
        suffix = p.suffix.lower()
        is_code = suffix in CODE_EXTENSIONS
        is_test = _is_test_path(rel)

        if is_code:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            lines = text.splitlines()
            if not is_test and len(lines) > 800:
                _add("CG-01", "Code file exceeds 800 lines; verify single-objective cohesion", f"{rel} ({len(lines)} lines)")
            if CATCHALL_STEM_RE.search(stem):
                _add("CG-01", "Catch-all filename stem; verify narrow single contract", rel)
            if not is_test:
                os_hits = [os_name for os_name, pat in MULTI_OS_PATTERNS.items() if pat.search(text)]
                if len(os_hits) >= 2:
                    _add(
                        "CG-01",
                        f"Multiple OS backends ({', '.join(os_hits)}) in one file; verify 1 backend <-> 1 unit",
                        rel,
                    )

        if name in MANIFEST_NAMES or name.startswith("Kconfig"):
            _add("CG-15", "Build/package manifest edited; verify minimal dependency graph exclusion & minimal help", rel)
            _add("CG-16", "Build manifest edited; verify split deliverables are distinct (no hardlink/alias)", rel)

        is_ci_workflow = ".github/workflows/" in rel or ".gitea/workflows/" in rel
        is_build_script = (
            suffix in {".ps1", ".sh"}
            or name in {"Makefile", "Dockerfile", "Jenkinsfile"}
            or (suffix == ".py" and bool(SCRIPT_NAME_RE.search(stem)) and not is_test)
            or is_ci_workflow
        )
        if is_build_script:
            _add("CG-17", "Build/audit/CI script modified; execute end-to-end (never syntax-check only)", rel)

        if (
            "/formal/" in f"/{rel}"
            or suffix in {".tla", ".smt2"}
            or name in MANIFEST_NAMES
        ):
            if (repo / "ARCHITECTURE.md").is_file() or (repo / "README.md").is_file():
                _add("CG-18", "Formal spec or workspace layout edited; sync doc counts and source anchors", rel)

        for lineno, line_text in added_by_file.get(rel, []):
            stripped = line_text.strip()
            if is_code or is_build_script:
                m_cond = CONDITIONAL_GUARD_RE.search(line_text)
                if m_cond and not PURE_TEST_CFG_RE.match(stripped):
                    _add("CG-03", "Conditional compilation / feature guard added or modified; check ABI/interface isolation", f"{rel}:{lineno}")
                    _add("CG-17", f"Run conditionally-guarded build/feature branch (`{m_cond.group(1).strip()}`)", f"{rel}:{lineno}")

            if is_code and not is_test:
                m_def = DEF_SYMBOL_RE.match(line_text)
                if m_def:
                    sym = m_def.group(1)
                    if len(sym) >= 6 and not sym.startswith("test_") and sym.lower() not in BOILERPLATE_SYMBOLS:
                        candidate_symbols.append((sym, rel, lineno))

                if UNSAFE_PANIC_RE.search(line_text):
                    _add("CG-09", "New unwrap() or panic call in non-test code; verify error taxonomy & bounds", f"{rel}:{lineno}")

                if SILENT_SWALLOW_RE.search(line_text):
                    _add("CG-09", "Silent result/exception discard added; preserve error taxonomy or increment explicit drop counter", f"{rel}:{lineno}")

            if is_code:
                if WALL_CLOCK_RE.search(line_text):
                    _add("CG-11", "Wall-clock API added; confirm timeouts/leases/elapsed durations use a monotonic clock", f"{rel}:{lineno}")

                if BARED_ERR_ASSERT_RE.search(line_text):
                    _add("CG-18", "Bare is_err()/Exception assert added; assert exact error variant/code", f"{rel}:{lineno}")

                if FIXED_SLEEP_RE.search(line_text):
                    _add("CG-18", "Fixed sleep call added; avoid sleep-based concurrency sync in favor of deterministic events/virtual clocks", f"{rel}:{lineno}")

    if candidate_symbols:
        all_code_files = sorted(
            {
                rel
                for rel in [*tracked_files, *changed_files]
                if Path(rel).suffix.lower() in CODE_EXTENSIONS
                and not _is_test_path(rel)
                and (repo / rel).is_file()
            }
        )
        sym_regexes = {
            sym: re.compile(
                rf"\b(?:fn|struct|enum|trait|const|static|def|class)\s+{re.escape(sym)}\b"
            )
            for sym, _rel, _line in candidate_symbols
        }
        sym_locs: dict[str, list[str]] = defaultdict(list)
        for rel in all_code_files:
            try:
                content = (repo / rel).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for idx, text_line in enumerate(content.splitlines(), 1):
                for sym, pat in sym_regexes.items():
                    if pat.search(text_line):
                        sym_locs[sym].append(f"{rel}:{idx}")
                        break

        for sym, def_rel, def_line in candidate_symbols:
            others = [loc for loc in sym_locs[sym] if not loc.startswith(f"{def_rel}:")]
            if others:
                _add(
                    "CG-02",
                    f"Symbol `{sym}` also defined elsewhere (Extract-and-Retire or compile-time assert required)",
                    f"{def_rel}:{def_line} vs {others[0]}",
                )

    ordered_gates = {gid: gates[gid] for gid in sorted(gates)}
    return {
        "repo": repo.as_posix(),
        "changed_files": sorted(changed_files),
        "triggered_gates": ordered_gates,
    }


def format_human_report(report: dict[str, Any]) -> str:
    lines: list[str] = []
    gates = report["triggered_gates"]
    lines.append(
        f"diff_gate_triage: {len(report['changed_files'])} changed file(s), "
        f"{len(gates)} gate(s) triggered"
    )
    if not gates:
        lines.append("No high-risk diff triggers detected; run standard targeted unit tests.")
        return "\n".join(lines)

    lines.append("")
    lines.append("Triggered Gates:")
    for gid, hits in gates.items():
        for h in hits:
            lines.append(f"  - [{gid}] {h['reason']} ({h['evidence']})")

    lines.append("")
    lines.append("Mandatory Gate Receipt (fill Proof & Verdict before commit/done):")
    lines.append("| Gate | Verdict | Command / file:line Proof |")
    lines.append("| :--- | :--- | :--- |")
    for gid, hits in gates.items():
        sample_ev = ", ".join(h["evidence"] for h in hits[:2])
        lines.append(f"| {gid} | PENDING | {sample_ev} |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-triage Git diff against CG-01..CG-18 gates.")
    parser.add_argument("--repo", default=".", help="Path to Git repository root (default: .)")
    parser.add_argument("--base", default=None, help="Compare against base Git revision (default: HEAD + untracked)")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary instead of human table")
    parser.add_argument(
        "--fail-on-triggers",
        action="store_true",
        help="Return exit code 2 when any CG-* gate is triggered",
    )
    args = parser.parse_args()

    repo = Path(args.repo)
    if not repo.is_dir():
        print(f"ERROR: repo directory not found: {repo}", file=sys.stderr)
        return 1

    report = analyze_repo(repo, base=args.base)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_human_report(report))

    if args.fail_on_triggers and report["triggered_gates"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
