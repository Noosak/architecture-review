"""Deterministic zero-token domain-skill routing, lifecycle-pair hints, and triage stamps."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

STAMP_DIR_NAME = "agy_triage_stamps"

_BENCH_CONTENT_RE = re.compile(
    r"\b(?:THROUGHPUT|MB/s|KB/s|GB/s|MiB/s|KiB/s|PPS|latency|p99|p95|p50|benchmark|elapsed_ms)\b",
    re.IGNORECASE,
)
_BENCH_PATH_RE = re.compile(r"(?:bench|perf|throughput)", re.IGNORECASE)
_HIL_OR_TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|live[-_]bench|hil|hw[-_]test|bench[-_]live|sim|cosim)/", re.IGNORECASE
)
_DEBUG_PROTO_RE = re.compile(
    r"(?<![a-z0-9])(?:swd|jtag|swdio|swclk|dpidr|dpacc|apacc|dapabort|cmsis[-_]?dap|usbip|winusb|tinyusb|openocd|wMaxPacketSize|bulk.*zlp)(?![a-z0-9])",
    re.IGNORECASE,
)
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
) -> list[dict[str, str]]:
    """Deterministically map changed paths, added code, and gates to required SKILL.md names."""
    reasons: dict[str, list[str]] = {}

    def _want(skill: str, reason: str) -> None:
        bucket = reasons.setdefault(skill, [])
        if reason not in bucket:
            bucket.append(reason)

    if triggered_gates:
        _want("systems-architecture", f"gates triggered ({', '.join(sorted(triggered_gates))})")

    for rel in sorted(changed_files):
        norm = rel.replace("\\", "/")
        p = Path(norm)
        suffix = p.suffix.lower()
        added_text = "\n".join(text for _ln, text in added_by_file.get(rel, []))

        if suffix in {".rs", ".c", ".cc", ".cpp", ".h", ".hpp"}:
            _want("rust-c-cpp-engineering", norm)
        if suffix in {".tla", ".cfg"} or "/formal/" in f"/{norm}":
            _want("formal-verification", norm)
            _want("protocol-model-checking", norm)
        if suffix == ".smt2" or _SMT_Z3_RE.search(added_text):
            _want("formal-verification", norm)
            _want("smt-proof-z3", norm)
        if _HIL_OR_TEST_PATH_RE.search(norm):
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


def _canonical_repo_info(repo: Path) -> tuple[str, str] | None:
    top = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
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


def stamp_path_for_repo(toplevel: str, stamp_dir: Path | None = None) -> Path:
    base = stamp_dir if stamp_dir is not None else (Path(tempfile.gettempdir()) / STAMP_DIR_NAME)
    norm = os.path.normcase(os.path.realpath(toplevel))
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]
    return base / f"{digest}.json"


def write_triage_stamp(
    repo: Path,
    routed_skills: list[dict[str, str]],
    stamp_dir: Path | None = None,
) -> Path | None:
    """Persist a fresh triage stamp bound to `(toplevel, head_sha)` for PreToolUse hook."""
    info = _canonical_repo_info(repo)
    if info is None:
        return None
    toplevel, head_sha = info
    dest = stamp_path_for_repo(toplevel, stamp_dir=stamp_dir)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "repo": toplevel,
        "head_sha": head_sha,
        "ts": time.time(),
        "routed_skills": [item["skill"] for item in routed_skills],
    }
    dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return dest
