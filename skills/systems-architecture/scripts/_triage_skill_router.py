"""Deterministic zero-token domain-skill routing, lifecycle-pair hints, and triage stamps."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath
from typing import Any

from _code_masker import classify_and_mask_lines

STAMP_DIR_NAME = "agy_triage_stamps"
_GIT_OVERRIDE_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_PREFIX",
)
_PROSE_ONLY_EXTENSIONS = {".md", ".txt", ".rst"}
_MASKABLE_CODE_EXTENSIONS = {
    ".rs", ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx", ".py", ".go",
    ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".swift", ".zig", ".ps1", ".sh",
}
_NON_SENTENCE_ABBREVS = ("e.g.", "i.e.", "incl.", "vs.", "cf.")

_BENCH_CONTENT_RE = re.compile(
    r"(?<![a-z0-9])(?:THROUGHPUT|MB/s|KB/s|GB/s|MiB/s|KiB/s|PPS|latency|p99|p95|p50|benchmark|elapsed_ms)(?![a-z0-9])",
    re.IGNORECASE,
)
_BENCH_PATH_RE = re.compile(r"(?:bench|perf|throughput)", re.IGNORECASE)
_HIL_OR_SIM_PATH_RE = re.compile(
    r"(?:^|/)(?:live[-_]bench|hil|hw[-_]test|bench[-_]live|sim|cosim)/", re.IGNORECASE
)
_TEST_DIR_PATH_RE = re.compile(r"(?:^|/)tests?/", re.IGNORECASE)
_SIM_OR_HIL_SIGNAL_RE = re.compile(
    r"\b(?:fsm|state[-_]?machine|step_fsm|fault[-_]?inject\w*|fuzz\w*|miri|loom|proptest|"
    r"qemu|native_sim|twister|hil|sil|cosim|plant[-_]?model|closed[-_]?loop|"
    r"reset[-_]?cause|brown[-_]?out|jtag_step|swd|openocd|foc|bldc|pwm)\b",
    re.IGNORECASE,
)
DEFAULT_CHECKLIST_PATH = (
    Path(__file__).resolve().parent.parent / "references" / "completion-gate-checklist.md"
)
_CHECKLIST_ROW_RE = re.compile(r"^\|\s*`(CG-\d{2})`\s*\|\s*[^|]+\|\s*(.+?)\s*\|$")
_DEBUG_PROTO_RE = re.compile(
    r"(?<![a-z0-9])(?:swd|jtag|swdio|swclk|dpidr|dpacc|apacc|dapabort|adiv5|adiv6|rvdm|dtmcs|sbcs|progbuf|cmsis[-_]?dap|usbip|winusb|tinyusb|openocd|wMaxPacketSize|bulk.*zlp)(?![a-z0-9])",
    re.IGNORECASE,
)
_ARCH_QUERY_RE = re.compile(
    r"(?<![a-z0-9])(?:architecture|sans[-_]?io|ring|pool|slot|epoch|teardown|backpressure|ipc|reactor)(?![a-z0-9])",
    re.IGNORECASE,
)
_FORMAL_QUERY_RE = re.compile(
    r"(?<![a-z0-9])(?:prove|z3|smt|tla\+?|tlc|formal|invariant|vacuity)(?![a-z0-9])",
    re.IGNORECASE,
)
_ESP_QUERY_RE = re.compile(
    r"(?<![a-z0-9])(?:esp[-_]?idf|esp32[a-z0-9]*|iram|gdma|usb[-_]?otg)(?![a-z0-9])",
    re.IGNORECASE,
)
_SKIP_WALK_DIRS = {".git", "target", "node_modules", ".venv", "venvs", "__pycache__"}
_ESP_IDF_RE = re.compile(
    r"\b(?:idf\.py|esp_err_t|IRAM_ATTR|DRAM_ATTR|ESP_ERROR_CHECK|MALLOC_CAP_DMA|USB[-_]?Serial/JTAG|GPIO_STRAP_REG|303A:1001|setRTS|setDTR|sdkconfig)\b"
)
_FREERTOS_RE = re.compile(
    r"\b(?:xTaskCreate|FromISR|portENTER_CRITICAL|xQueueSend|xTaskNotify|vTaskDelay|pdMS_TO_TICKS|xTimerCreate)\b"
)
_ZEPHYR_RE = re.compile(
    r"\b(?:DEVICE_DT_INST_DEFINE|DT_DRV_COMPAT|k_work|k_mutex|west\.yml|native_sim)\b"
)
_LINUX_RE = re.compile(
    r"\b(?:GFP_KERNEL|GFP_ATOMIC|devm_|EPROBE_DEFER|IS_ERR|PTR_ERR|OpenWrt|Buildroot|Yocto|systemd)\b"
)
_SMT_Z3_RE = re.compile(
    r"\b(?:prove_property|prove_batch|QF_BV|bvadd|bvsub|bvult|bvule|check_vacuity)\b"
)
_HW_ARCH_PATH_RE = re.compile(r"(?:^|/)(?:spec/(?:board_spec|power_tree|pinmux|interfaces)\.ya?ml|datasheets/)", re.IGNORECASE)
_KICAD_PATH_RE = re.compile(r"\.(?:kicad_sch|kicad_pcb|kicad_dru|kicad_pro)$", re.IGNORECASE)
_SPICE_PATH_RE = re.compile(r"\.(?:cir|sp|s[1248]p)$", re.IGNORECASE)

_ACQUIRE_PREFIX_RE = re.compile(
    r"^(.*?)(?:_|^)(init|connect|open|acquire|attach|start|enable|lock|enter)$",
    re.IGNORECASE,
)
_RELEASE_COUNTERPARTS: dict[str, tuple[str, ...]] = {
    "init": ("deinit", "uninit", "fini", "cleanup"),
    "connect": ("disconnect", "isolate"),
    "open": ("close",),
    "acquire": ("release",),
    "attach": ("detach",),
    "start": ("stop",),
    "enable": ("disable",),
    "lock": ("unlock",),
    "enter": ("exit", "leave"),
}


def route_domain_skills(
    changed_files: list[str],
    added_by_file: dict[str, list[tuple[int, str]]],
    triggered_gates: dict[str, list[dict[str, str]]],
    query: str | None = None,
    masked_added_by_file: dict[str, list[tuple[int, str]]] | None = None,
) -> list[dict[str, str]]:
    """Deterministically map changed paths, added code, gates, and query text to SKILL.md names."""
    reasons: dict[str, list[str]] = {}

    def _want(skill: str, reason: str) -> None:
        bucket = reasons.setdefault(skill, [])
        if reason not in bucket:
            bucket.append(reason)

    if triggered_gates:
        _want("systems-architecture", f"gates triggered ({', '.join(sorted(triggered_gates))})")

    if query and query.strip():
        q = query.strip()
        ql = q.lower()
        ev = f"query: {q[:48]}"
        if _ARCH_QUERY_RE.search(q):
            _want("systems-architecture", ev)
        if _FORMAL_QUERY_RE.search(q):
            _want("formal-verification", ev)
        if _SMT_Z3_RE.search(q) or re.search(r"(?<![a-z0-9])(?:z3|smt)(?![a-z0-9])", ql):
            _want("smt-proof-z3", ev)
        if re.search(r"(?<![a-z0-9])(?:tla\+?|tlc)(?![a-z0-9])", ql):
            _want("protocol-model-checking", ev)
        if _BENCH_PATH_RE.search(q) or _BENCH_CONTENT_RE.search(q):
            _want("benchmark-checklist", ev)
        if _DEBUG_PROTO_RE.search(q):
            _want("embedded-usb-debug", ev)
        if _SIM_OR_HIL_SIGNAL_RE.search(q):
            _want("simulation-testing", ev)
        if _ESP_IDF_RE.search(q) or _ESP_QUERY_RE.search(q):
            _want("esp-idf-dev", ev)
        if _FREERTOS_RE.search(q) or re.search(r"(?<![a-z0-9])freertos(?![a-z0-9])", ql):
            _want("freertos-dev", ev)
        if _ZEPHYR_RE.search(q) or re.search(r"(?<![a-z0-9])(?:zephyr|devicetree|kconfig)(?![a-z0-9])", ql):
            _want("zephyr-dev", ev)
        if _LINUX_RE.search(q) or re.search(r"(?<![a-z0-9])(?:linux|kernel|posix)(?![a-z0-9])", ql):
            _want("linux-dev", ev)
        if re.search(r"(?<![a-z0-9])(?:pcb|pinmux|board_spec|power_tree|derating)(?![a-z0-9])", ql):
            _want("hardware-architecture", ev)
        if re.search(r"(?<![a-z0-9])(?:ngspice|spice|impedance)(?![a-z0-9])", ql):
            _want("pcb-cross-verification", ev)
        if re.search(r"(?<![a-z0-9])kicad(?![a-z0-9])", ql):
            _want("kicad-audit-gate", ev)

    for rel in sorted(changed_files):
        norm = rel.replace("\\", "/")
        p = Path(norm)
        suffix = p.suffix.lower()
        if suffix in _PROSE_ONLY_EXTENSIONS:
            added_text = ""
        elif masked_added_by_file is not None and rel in masked_added_by_file:
            added_text = "\n".join(text for _ln, text in masked_added_by_file[rel])
        elif suffix in _MASKABLE_CODE_EXTENSIONS:
            raw_chunk = [text for _ln, text in added_by_file.get(rel, [])]
            masked_chunk, _ = classify_and_mask_lines(norm, raw_chunk)
            added_text = "\n".join(masked_chunk)
        else:
            added_text = "\n".join(text for _ln, text in added_by_file.get(rel, []))

        if suffix in {".rs", ".c", ".cc", ".cpp", ".h", ".hpp"}:
            _want("rust-c-cpp-engineering", norm)
        if suffix in {".tla", ".cfg"} or "/formal/" in f"/{norm}":
            _want("formal-verification", norm)
            _want("protocol-model-checking", norm)
        if suffix == ".smt2" or _SMT_Z3_RE.search(added_text):
            _want("formal-verification", norm)
            _want("smt-proof-z3", norm)
        if _HIL_OR_SIM_PATH_RE.search(norm) or (
            _TEST_DIR_PATH_RE.search(norm) and _SIM_OR_HIL_SIGNAL_RE.search(added_text)
        ):
            _want("simulation-testing", norm)
        if _BENCH_PATH_RE.search(norm) or _BENCH_CONTENT_RE.search(added_text):
            _want("benchmark-checklist", norm)
        if _DEBUG_PROTO_RE.search(norm) or _DEBUG_PROTO_RE.search(added_text):
            _want("embedded-usb-debug", norm)
        if _ESP_IDF_RE.search(added_text) or p.name.startswith("sdkconfig"):
            _want("esp-idf-dev", norm)
        if _FREERTOS_RE.search(added_text):
            _want("freertos-dev", norm)
        if _ZEPHYR_RE.search(added_text) or suffix == ".overlay" or p.name == "prj.conf":
            _want("zephyr-dev", norm)
        if _LINUX_RE.search(added_text):
            _want("linux-dev", norm)
        if _HW_ARCH_PATH_RE.search(norm):
            _want("hardware-architecture", norm)
        if _SPICE_PATH_RE.search(norm):
            _want("pcb-cross-verification", norm)
        if _KICAD_PATH_RE.search(norm):
            _want("kicad-audit-gate", norm)

    return [{"skill": s, "evidence": ", ".join(ev[:3])} for s, ev in reasons.items()]


def find_paired_lifecycle_counterparts(
    callables_by_file: dict[str, list[tuple[str, int, int]]],
    added_nums_by_file: dict[str, set[int]],
) -> list[str]:
    """Identify modified acquire/connect/init functions alongside same-file counterparts."""
    hints: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    for rel, defs in sorted(callables_by_file.items()):
        added_nums = added_nums_by_file.get(rel, set())
        if not added_nums or not defs:
            continue
        ordered = sorted(defs, key=lambda item: item[1])
        by_name = {name: start for name, start, _sig_close in ordered}
        for idx, (name, start, _sig_close) in enumerate(ordered):
            body_end = (ordered[idx + 1][1] - 1) if (idx + 1 < len(ordered)) else max(added_nums)
            if not any(start <= ln <= body_end for ln in added_nums):
                continue
            m = _ACQUIRE_PREFIX_RE.match(name)
            if not m:
                continue
            stem_prefix = m.group(1)
            verb = m.group(2).lower()
            sep = name[len(stem_prefix) : len(name) - len(verb)]
            for counter_verb in _RELEASE_COUNTERPARTS.get(verb, ()):
                cand_name = f"{stem_prefix}{sep}{counter_verb}"
                if cand_name in by_name:
                    key = (rel, name, cand_name)
                    if key not in seen:
                        seen.add(key)
                        hints.append(
                            f"{rel}: {name}(L{start}) <-> {cand_name}(L{by_name[cand_name]})"
                        )
    return hints


def _clean_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in _GIT_OVERRIDE_VARS}


def _run_git_clean(cwd: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", cwd, *args],
        env=_clean_git_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _canonical_repo_info(repo: Path) -> tuple[str, str] | None:
    top = _run_git_clean(str(repo), "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not top.stdout.strip():
        return None
    toplevel = os.path.realpath(top.stdout.strip())
    head = _run_git_clean(toplevel, "rev-parse", "--verify", "HEAD")
    head_sha = head.stdout.strip() if head.returncode == 0 and head.stdout.strip() else "UNBORN"
    return toplevel, head_sha


def stamp_path_for_repo(toplevel: str, stamp_dir: Path | None = None) -> Path:
    base = stamp_dir if stamp_dir is not None else (Path(tempfile.gettempdir()) / STAMP_DIR_NAME)
    norm = os.path.normcase(os.path.realpath(toplevel))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return base / f"{digest}.json"


def compute_repo_diff_digest(toplevel: str) -> str:
    """Hash working-tree status, diff, and untracked file metadata; empty string if clean."""
    st = _run_git_clean(toplevel, "status", "--porcelain", "-uall")
    if st.returncode != 0 or not st.stdout.strip():
        return ""
    df = _run_git_clean(toplevel, "diff", "--no-ext-diff", "HEAD", "--")
    if df.returncode != 0:
        df = _run_git_clean(toplevel, "diff", "--no-ext-diff", "--cached", "--")
    hasher = hashlib.sha256()
    hasher.update(st.stdout.encode("utf-8", errors="replace"))
    hasher.update(b"\0")
    hasher.update((df.stdout or "").encode("utf-8", errors="replace"))
    hasher.update(b"\0")
    base = Path(toplevel)
    for line in sorted(st.stdout.splitlines()):
        if not line.startswith("?? "):
            continue
        rel = line[3:].strip().strip('"')
        fp = base / rel
        if fp.is_file():
            try:
                stat = fp.stat()
                hasher.update(f"{rel}:{stat.st_size}:{stat.st_mtime_ns}\n".encode("utf-8"))
            except OSError:
                continue
    return hasher.hexdigest()[:24]


def write_triage_stamp(
    repo: Path,
    routed_skills: list[dict[str, str]],
    stamp_dir: Path | None = None,
    diff_digest: str | None = None,
) -> Path | None:
    """Persist a fresh triage stamp bound to `(toplevel, head_sha, diff_digest)`."""
    info = _canonical_repo_info(repo)
    if info is None:
        return None
    toplevel, head_sha = info
    dest = stamp_path_for_repo(toplevel, stamp_dir=stamp_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    use_digest = diff_digest if diff_digest is not None else compute_repo_diff_digest(toplevel)
    payload = {
        "repo": toplevel,
        "head_sha": head_sha,
        "diff_digest": use_digest,
        "ts": time.time(),
        "routed_skills": [item["skill"] for item in routed_skills],
    }
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest


def _default_plugins_root() -> Path:
    env_root = os.environ.get("AGY_PLUGINS_ROOT", "").strip()
    if env_root:
        return Path(env_root)
    return Path(__file__).resolve().parents[4]


def _load_plugin_enabled_map(plugins_root: Path) -> dict[str, bool]:
    cfg_path = plugins_root.parent / "config.json"
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    plugins_cfg = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins_cfg, dict):
        return {}
    out: dict[str, bool] = {}
    for name, entry in plugins_cfg.items():
        if isinstance(entry, dict) and isinstance(entry.get("enabled"), bool):
            out[name] = entry["enabled"]
    return out


def _term_matches_text(term: str, text_lower: str) -> bool:
    tl = term.lower()
    if not tl:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(tl)}(?![a-z0-9])", text_lower))


def _path_matches_term(term: str, rel_lower: str) -> bool:
    tl = term.lower()
    if not tl:
        return False
    if tl.startswith("."):
        return rel_lower.endswith(tl) or (f"{tl}/" in rel_lower)
    if len(tl) >= 4:
        return tl in rel_lower
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(tl)}(?![a-z0-9])", rel_lower))


def _walk_matching_glob(base: Path, prefix: str, pattern: str, cap: int) -> list[str]:
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(
            d for d in dirnames if d not in _SKIP_WALK_DIRS and not d.lower().startswith("build")
        )
        for fname in sorted(filenames):
            full = Path(dirpath) / fname
            rel_sub = full.relative_to(base).as_posix()
            rel_match = f"{prefix}/{rel_sub}" if prefix else rel_sub
            if PurePosixPath(rel_match).match(pattern):
                hits.append(full.resolve().as_posix())
                if len(hits) >= cap:
                    return hits
    return hits


def _resolve_workspace_glob(repo: Path, pattern: str, cap: int = 6) -> list[str]:
    pat = pattern.replace("\\", "/").strip()
    if not pat or pat.startswith("/") or ".." in PurePosixPath(pat).parts or ":" in pat:
        return []
    hits = _walk_matching_glob(repo, "", pat, cap)
    if len(hits) < cap and "/" in pat:
        top_dir = pat.split("/", 1)[0]
        if top_dir and top_dir != "." and not any(ch in top_dir for ch in "*?["):
            sib_dir = repo.parent / top_dir
            if sib_dir.is_dir():
                for item in _walk_matching_glob(sib_dir, top_dir, pat, cap - len(hits)):
                    if item not in hits:
                        hits.append(item)
    return sorted(hits)[:cap]


def _load_provider_entries(repo: Path, plugins_root: Path, is_enabled: Any) -> list[dict[str, Any]]:
    manifest_paths: list[Path] = []
    if plugins_root.is_dir():
        for child in sorted(plugins_root.iterdir()):
            if child.is_dir() and is_enabled(child.name):
                cand = child / "kb_providers.json"
                if cand.is_file():
                    manifest_paths.append(cand)
    repo_mount = repo / ".kb_mounts.json"
    if repo_mount.is_file():
        manifest_paths.append(repo_mount)
    parent_mount = repo.parent / ".kb_mounts.json"
    if (repo.parent / "AGENTS.md").is_file() and parent_mount.is_file():
        manifest_paths.append(parent_mount)

    entries: list[dict[str, Any]] = []
    for mp in manifest_paths:
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        provs = data.get("providers") if isinstance(data, dict) else None
        if isinstance(provs, list):
            entries.extend(item for item in provs if isinstance(item, dict) and item.get("id"))
    return entries


def _is_plugin_enabled(plugins_root: Path, name: str, enabled_map: dict[str, bool]) -> bool:
    if not (plugins_root / name).is_dir():
        return False
    if name in enabled_map:
        return enabled_map[name]
    manifest = plugins_root / name / "plugin.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return True
        if isinstance(data, dict) and data.get("disabled") is True:
            return False
    return True


def load_checklist_actions(checklist_path: Path | None = None) -> dict[str, str]:
    """Parse canonical `CG-*` Required Action & Proof clauses from completion-gate-checklist.md."""
    path = checklist_path if checklist_path is not None else DEFAULT_CHECKLIST_PATH
    if not path.is_file():
        return {}
    actions: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _CHECKLIST_ROW_RE.match(line.strip())
        if m:
            actions[m.group(1)] = m.group(2).strip()
    return actions


def split_checklist_clauses(action_text: str) -> list[str]:
    """Split dense checklist prose into atomic clauses on top-level `; ` and sentence `. `."""
    clauses: list[str] = []
    buf: list[str] = []
    paren_depth = 0
    in_backtick = False
    n = len(action_text)
    i = 0
    while i < n:
        ch = action_text[i]
        if ch == "`":
            in_backtick = not in_backtick
            buf.append(ch)
            i += 1
            continue
        if not in_backtick:
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
            elif paren_depth == 0 and ch == ";" and i + 1 < n and action_text[i + 1] == " ":
                part = "".join(buf).strip()
                if part:
                    clauses.append(part)
                buf.clear()
                i += 2
                continue
            elif paren_depth == 0 and ch == "." and i + 1 < n and action_text[i + 1] == " ":
                cur_lower = ("".join(buf) + ".").lower()
                j = i + 2
                while j < n and action_text[j] == " ":
                    j += 1
                nxt = action_text[j] if j < n else ""
                if (
                    not cur_lower.endswith(_NON_SENTENCE_ABBREVS)
                    and nxt
                    and (nxt.isupper() or nxt in "`*")
                ):
                    part = "".join(buf).strip()
                    if part:
                        clauses.append(part)
                    buf.clear()
                    i = j
                    continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        clauses.append(tail)
    return clauses


def extract_triggered_checklist_actions(
    triggered_gates: dict[str, Any],
    checklist_path: Path | None = None,
) -> dict[str, str]:
    """Return canonical checklist clauses strictly for triggered gate IDs."""
    if not triggered_gates:
        return {}
    actions = load_checklist_actions(checklist_path=checklist_path)
    return {gid: actions[gid] for gid in triggered_gates if gid in actions}


def find_disabled_routed_plugins(
    routed_skills: list[dict[str, str]],
    plugins_root: Path | None = None,
) -> list[dict[str, str]]:
    """Flag routed skills whose owning plugin is currently disabled on disk or in config.json."""
    if not routed_skills:
        return []
    p_root = plugins_root.resolve() if plugins_root is not None else _default_plugins_root()
    if not p_root.is_dir():
        return []
    enabled_map = _load_plugin_enabled_map(p_root)
    skill_to_plugins: dict[str, list[str]] = {}
    for child in sorted(p_root.iterdir()):
        if not child.is_dir():
            continue
        for skill_md in sorted(child.glob("skills/*/SKILL.md")):
            skill_to_plugins.setdefault(skill_md.parent.name, []).append(child.name)
    disabled: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in routed_skills:
        skill = item["skill"]
        owners = skill_to_plugins.get(skill, [])
        if not owners or any(_is_plugin_enabled(p_root, o, enabled_map) for o in owners):
            continue
        owner = owners[0]
        key = (owner, skill)
        if key not in seen:
            seen.add(key)
            disabled.append({"skill": skill, "plugin": owner, "link": f"customization://{owner}"})
    return disabled


def resolve_knowledge_providers(
    repo: Path,
    changed_files: list[str],
    added_by_file: dict[str, list[tuple[int, str]]],
    query: str | None = None,
    plugins_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Zero-hop pre-resolver mapping diff/query signals to live MCPs and existing workspace files."""
    repo = repo.resolve()
    p_root = plugins_root.resolve() if plugins_root is not None else _default_plugins_root()
    enabled_map = _load_plugin_enabled_map(p_root)

    def _is_enabled(name: str) -> bool:
        return _is_plugin_enabled(p_root, name, enabled_map)

    entries = _load_provider_entries(repo, p_root, _is_enabled)
    if not entries:
        return []

    query_lower = (query or "").strip().lower()
    query_tokens = set(re.findall(r"[a-z0-9][a-z0-9_+-]*", query_lower)) if query_lower else set()
    changed_lower = [rel.replace("\\", "/").lower() for rel in changed_files]
    added_blob = "\n".join(
        text for rel in sorted(added_by_file) for _ln, text in added_by_file.get(rel, [])
    ).lower()

    results: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for entry in entries:
        pid = str(entry["id"])
        if pid in seen_ids:
            continue
        reasons: list[str] = []
        if query_lower:
            for tag in entry.get("query_tags", []):
                tl = str(tag).lower()
                if tl in query_tokens or ((" " in tl or "-" in tl) and tl in query_lower):
                    reasons.append(f"query:{tag}")
                    break
            if not reasons:
                for term in [*entry.get("match_paths", []), *entry.get("match_tokens", [])]:
                    if _term_matches_text(str(term), query_lower):
                        reasons.append(f"query:{term}")
                        break
        for rel_l in changed_lower:
            if any(_path_matches_term(str(mp), rel_l) for mp in entry.get("match_paths", [])):
                reasons.append(rel_l)
                break
        if added_blob and len(reasons) < 2:
            for tok in entry.get("match_tokens", []):
                if _term_matches_text(str(tok), added_blob):
                    reasons.append(f"token:{tok}")
                    break
        if not reasons:
            continue

        resolved_sources: list[dict[str, Any]] = []
        for src in entry.get("sources", []):
            if not isinstance(src, dict):
                continue
            plugin_name = src.get("plugin")
            if isinstance(plugin_name, str) and not _is_enabled(plugin_name):
                continue
            kind = src.get("kind")
            if kind == "local_script" and isinstance(plugin_name, str):
                paths = [
                    (p_root / plugin_name / s).resolve().as_posix()
                    for s in src.get("scripts", [])
                    if isinstance(s, str) and (p_root / plugin_name / s).is_file()
                ]
                if paths:
                    resolved_sources.append({"kind": kind, "plugin": plugin_name, "paths": paths})
            elif kind == "workspace_glob":
                found: list[str] = []
                for g in src.get("globs", []):
                    if isinstance(g, str):
                        for fp in _resolve_workspace_glob(repo, g):
                            if fp not in found:
                                found.append(fp)
                if found:
                    resolved_sources.append({"kind": kind, "paths": found[:10]})
            elif kind in {"mcp_repo", "mcp_tool", "local_compile_db"}:
                resolved_sources.append(dict(src))

        seen_ids.add(pid)
        results.append(
            {
                "id": pid,
                "title": str(entry.get("title", pid)),
                "matched_by": ", ".join(reasons[:3]),
                "resolved_sources": resolved_sources,
                "unanchored_stop": str(entry.get("unanchored_stop", "[BLOCKED_SPEC_UNANCHORED]")),
            }
        )
    return results


def format_routing_and_kb_lines(report: dict[str, Any]) -> list[str]:
    """Render routed skills, paired lifecycle hints, and zero-hop knowledge sources."""
    lines: list[str] = []
    routed = report.get("routed_skills") or []
    changed_count = len(report.get("changed_files") or [])
    if routed:
        lines.append("")
        if len(routed) >= 2 or changed_count >= 4:
            lines.append(
                "Required Domain Skills to Read "
                "(delegate >=2 skills or >=4 files to isolated gate-auditor subagent before committing):"
            )
        else:
            lines.append("Required Domain Skills to Read (read_file before judging/committing):")
        for item in routed:
            lines.append(f"  - `{item['skill']}` ({item['evidence']})")
    disabled_plugins = report.get("disabled_routed_plugins") or []
    if disabled_plugins:
        lines.append("")
        lines.append(
            "Disabled Domain Plugins Needed "
            "(ask user to enable live — do NOT guess unmounted rules):"
        )
        for item in disabled_plugins:
            lines.append(
                f"  - [{item['plugin']}]({item['link']}) required for `{item['skill']}`"
            )
    paired = report.get("paired_lifecycle_hints") or []
    if paired:
        lines.append("")
        lines.append("Paired Lifecycle Counterparts to Inspect Together:")
        for hint in paired:
            lines.append(f"  - {hint}")
    kb_sources = report.get("knowledge_sources") or []
    if kb_sources:
        lines.append("")
        lines.append("Mounted Authoritative Knowledge Sources (0-hop direct — query before guessing):")
        for kb in kb_sources:
            lines.append(f"  - [{kb['id']}] {kb['title']} (matched: {kb['matched_by']})")
            for src in kb.get("resolved_sources", []):
                kind = src.get("kind")
                if kind == "mcp_repo":
                    targets = ", ".join(src.get("targets", []))
                    lines.append(f"      * mcp_repo `{src.get('server', '')}` -> {targets}")
                elif kind == "mcp_tool":
                    lines.append(f"      * mcp_tool `{src.get('server', '')}` ({src.get('detail', '')})")
                elif kind == "local_compile_db":
                    servers = ", ".join(src.get("servers", []))
                    lines.append(f"      * local_compile_db `{servers}` ({src.get('detail', '')})")
                elif kind == "local_script":
                    joined = ", ".join(f"`{p}`" for p in src.get("paths", []))
                    lines.append(f"      * local_script {joined}")
                elif kind == "workspace_glob":
                    joined = ", ".join(f"`{p}`" for p in src.get("paths", []))
                    lines.append(f"      * workspace_file {joined}")
            lines.append(f"      * if uncovered: {kb['unanchored_stop']}")
    return lines


def format_human_report_body(
    report: dict[str, Any],
    gate_pass_criteria: dict[str, str],
    summarize_fn: Any,
) -> str:
    """Format full human-readable triage report including routing, KB sources, and Gate Receipt."""
    gates = report["triggered_gates"]
    lines = [
        f"diff_gate_triage: {len(report['changed_files'])} changed file(s), "
        f"{len(gates)} gate(s) triggered",
        *format_routing_and_kb_lines(report),
    ]
    if not gates:
        lines.append("No high-risk diff triggers detected; run standard targeted unit tests.")
        lines.append(
            "Fast-Path Receipt (0 gates triggered): omit empty Gate Receipt table — "
            "cite 1-line dynamic test stdout (X/Y OK) before commit."
        )
        if not report["changed_files"]:
            lines.append(
                "Note: 0 changed files detected; pass --base <rev> (e.g. HEAD~1) for "
                "already-committed changes or --all-files for a full-repo audit."
            )
        return "\n".join(lines)

    lines.extend(["", "Triggered Gates:"])
    for gid, hits in gates.items():
        for h in hits:
            lines.append(f"  - [{gid}] {h['reason']} ({h['evidence']})")
    lines.extend(["", "Pass Criteria (all triggered gates MUST satisfy before PASS):"])
    for gid in gates:
        if gid in gate_pass_criteria:
            lines.append(f"  - [{gid}] {gate_pass_criteria[gid]}")
    slices = report.get("triggered_checklist_actions") or {}
    if slices:
        lines.extend([
            "",
            "Canonical Checklist Slice (from completion-gate-checklist.md — full-file read unnecessary):",
        ])
        for gid, action_text in slices.items():
            clauses = split_checklist_clauses(action_text)
            if len(clauses) <= 1:
                lines.append(f"  - [{gid}] {action_text}")
            else:
                lines.append(f"  - [{gid}]")
                for idx, clause in enumerate(clauses, 1):
                    lines.append(f"      ({idx}) {clause}")
    lines.extend([
        "",
        "Mandatory Gate Receipt (fill Proof & Verdict before commit/done):",
        "| Gate | Verdict | Command / file:line Proof |",
        "| :--- | :--- | :--- |",
    ])
    for gid, hits in gates.items():
        lines.append(f"| {gid} | PENDING | {summarize_fn(gid, hits)} |")
    return "\n".join(lines)
