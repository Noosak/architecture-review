#!/usr/bin/env python3
"""End-to-end golden canary regression suite for diff_gate_triage.py.

Pairs de-hinted positive defect + routing recall fixtures with well-engineered
near-miss benign controls to prevent recall or false-positive drift across edits.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TRIAGE_PY = REPO_ROOT / "skills" / "systems-architecture" / "scripts" / "diff_gate_triage.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _init_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.name", "Canary Test")
    _git(repo, "config", "user.email", "canary@example.invalid")


def _run_triage(repo: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", str(TRIAGE_PY), "--repo", str(repo), "--json"],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return json.loads(proc.stdout)


def _pad_lines(prefix: str, count: int) -> list[str]:
    return [f"{prefix} step_{i}" for i in range(count)]


class GoldenCanaryTest(unittest.TestCase):
    def test_golden_positive_defect_and_routing_recall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "scripts").mkdir()
            (repo / "tests").mkdir()

            base_jtag = [
                "#include <stdlib.h>",
                "int encode_wire_hdr(int x) { return x; }",
                "int jtag_bus_connect(int id) {",
                "    return id;",
                "}",
                "int jtag_bus_isolate(int id) {",
                "    return id;",
                "}",
                "int extra_jtag_pad(int v) { return v + 1; }",
                *_pad_lines("// pad", 45),
            ]
            (repo / "src" / "jtag_bus.c").write_text("\n".join(base_jtag) + "\n", encoding="utf-8", newline="\n")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            mod_jtag = [
                "#include <stdbool.h>",
                "#include <stdlib.h>",
                "#include <pthread.h>",
                "const int THROUGHPUT_KBPS = 1000;",
                "int encode_wire_hdr(int x) { return x; }",
                "int jtag_bus_connect(int id) {",
                "    pthread_t th = 0;",
                "    void *buf = malloc(256);",
                "    bool cleanup_dirty = true;",
                "    pthread_cancel(th);",
                "    return (buf != NULL) ? (id + (int)cleanup_dirty) : 0;",
                "}",
                "int jtag_bus_isolate(int id) {",
                "    return id;",
                "}",
                "int extra_jtag_pad(int v) { return v + 1; }",
                *_pad_lines("// pad", 45),
            ]
            (repo / "src" / "jtag_bus.c").write_text("\n".join(mod_jtag) + "\n", encoding="utf-8", newline="\n")
            (repo / "src" / "peer_dup.c").write_text(
                "\n".join(["int encode_wire_hdr(int x) { return x + 2; }", *_pad_lines("// dup", 55)]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "extra_peer.c").write_text(
                "\n".join(["int peer_ok(int x) { return x; }", *_pad_lines("// ok", 55)]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "tiny_frag.c").write_text(
                "\n".join([f"int tiny_{i}(void) {{ return {i}; }}" for i in range(12)]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "fsm.rs").write_text(
                "\n".join([
                    "use std::io::Write;",
                    "use std::net::TcpStream;",
                    "use std::time::{Duration, SystemTime};",
                    "pub fn step_fsm(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8, h: u8) -> u8 {",
                    "    a + b + c + d + e + f + g + h",
                    "}",
                    "pub fn drive(stream: &mut TcpStream, buf: &[u8]) {",
                    "    let _now = SystemTime::now();",
                    "    stream.set_read_timeout(Some(Duration::from_millis(50))).unwrap();",
                    "    let _ = stream.write_all(buf);",
                    "    let _t = std::thread::spawn(|| {});",
                    "}",
                    *_pad_lines("// rs", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "scripts" / "verify_gate.py").write_text(
                "\n".join([
                    "import shutil, sys",
                    "if shutil.which('cbmc') is None:",
                    "    sys.exit(0)",
                    "try:",
                    "    x = 1",
                    "except Exception:",
                    "    pass",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "tests" / "test_net.rs").write_text(
                "\n".join([
                    "#[test]",
                    "#[ignore]",
                    "fn bad_net_case() {",
                    '    let _s = UdpSocket::bind("127.0.0.1:18441");',
                    "    std::thread::sleep(std::time::Duration::from_millis(10));",
                    "    assert!(res.is_err());",
                    "}",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "tests" / "test_bus.c").write_text(
                "\n".join([
                    "#include <assert.h>",
                    "int jtag_step(void);",
                    "int main(void) {",
                    "    assert(jtag_step() == 0);",
                    "    return 0;",
                    "}",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )

            report = _run_triage(repo)
            gates = set(report["triggered_gates"].keys())
            expected_gates = {
                "CG-01", "CG-02", "CG-06", "CG-07", "CG-09",
                "CG-10", "CG-11", "CG-13", "CG-17", "CG-18",
            }
            self.assertTrue(expected_gates.issubset(gates), f"missing={expected_gates - gates} got={gates}")

            paired = report["paired_lifecycle_hints"]
            self.assertTrue(
                any("jtag_bus_connect" in h and "jtag_bus_isolate" in h for h in paired),
                f"missing paired lifecycle hint: {paired}",
            )
            skills = {item["skill"] for item in report["routed_skills"]}
            expected_skills = {
                "systems-architecture",
                "rust-c-cpp-engineering",
                "embedded-usb-debug",
                "benchmark-checklist",
                "simulation-testing",
            }
            self.assertTrue(expected_skills.issubset(skills), f"missing={expected_skills - skills} got={skills}")

    def test_golden_benign_controls_zero_false_positives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "scripts").mkdir()
            (repo / "tests").mkdir()
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "framed_conn.rs").write_text(
                "\n".join([
                    "use std::io::{BufReader, BufWriter, Write};",
                    "use std::net::TcpStream;",
                    "use std::time::Instant;",
                    "pub struct ConnCfg { pub read_to: Option<std::time::Duration>, pub write_to: Option<std::time::Duration> }",
                    "pub fn open_conn(stream: TcpStream, cfg: ConnCfg) -> std::io::Result<usize> {",
                    "    let _start = Instant::now();",
                    "    stream.set_read_timeout(cfg.read_to)?;",
                    "    stream.set_write_timeout(cfg.write_to)?;",
                    "    let _rd = BufReader::new(stream.try_clone()?);",
                    "    let mut wr = BufWriter::new(stream);",
                    "    wr.write_all(b\"ok\")?;",
                    "    wr.flush()?;",
                    "    Ok(2)",
                    "}",
                    *_pad_lines("// clean_rs", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "runner.py").write_text(
                "\n".join([
                    "import subprocess",
                    "def run_gate(root, /, a, *, b, c, d, e, f):",
                    "    proc = subprocess.Popen([str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)",
                    "    return proc.communicate(timeout=5)",
                    *_pad_lines("# clean_py", 52),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "hal_types.h").write_text(
                "\n".join([
                    "#ifndef HAL_TYPES_H",
                    "#define HAL_TYPES_H",
                    "typedef struct { int id; } hal_ctx_t;",
                    "int hal_ping(void);",
                    "#endif",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "hal_port.c").write_text(
                "\n".join([
                    '#include "hal_types.h"',
                    "void hal_task(void *unused_ctx) {",
                    "    (void)unused_ctx;",
                    "    vTaskDelete(NULL);",
                    "}",
                    "int hal_ping(void) { return 0; }",
                    *_pad_lines("// clean_c", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "scripts" / "opt_tool.py").write_text(
                "\n".join([
                    "import shutil, sys",
                    "if shutil.which('optional_bin') is None:",
                    "    print('PARTIAL / UNVERIFIED')",
                    "    sys.exit(0)",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "tests" / "test_loopback.rs").write_text(
                "\n".join([
                    "#[test]",
                    "fn loopback_ok() {",
                    '    let _s = UdpSocket::bind("127.0.0.1:0");',
                    "    let _d = TempDir::new();",
                    "    assert_eq!(err, ProtoErr::Closed);",
                    "}",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "tests" / "test_hal.c").write_text(
                "\n".join([
                    "#include <assert.h>",
                    "int hal_ping(void);",
                    "int main(void) {",
                    "    int rc = hal_ping();",
                    "    assert(rc == 0);",
                    "    assert(sizeof(int) >= 4);",
                    "    return 0;",
                    "}",
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )

            report = _run_triage(repo)
            self.assertEqual(
                report["triggered_gates"],
                {},
                f"unexpected false positives: {json.dumps(report['triggered_gates'], indent=2)}",
            )
            benign_skills = {item["skill"] for item in report["routed_skills"]}
            self.assertNotIn(
                "simulation-testing",
                benign_skills,
                f"benign unit tests must not route simulation-testing: {benign_skills}",
            )


if __name__ == "__main__":
    unittest.main()
