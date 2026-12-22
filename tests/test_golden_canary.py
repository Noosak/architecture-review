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

    def test_extern_ffi_prototypes_skip_cg01_cg02_paired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "commit", "--allow-empty", "-m", "base")

            extern_block = [
                'extern "system" {',
                "    fn SysCreateObj(",
                "        a: u32, b: u32, c: u32, d: u32,",
                "        e: u32, f: u32, g: u32, h: u32,",
                "    ) -> i32;",
                "}",
                'extern "C" {',
                "    pub fn c_ffi_call(a: i32, b: i32, c: i32, d: i32, e: i32, f: i32, g: i32, h: i32) -> i32;",
                "}",
                *_pad_lines("// ffi", 45),
            ]
            (repo / "src" / "sys_a.rs").write_text("\n".join(extern_block) + "\n", encoding="utf-8", newline="\n")
            (repo / "src" / "sys_b.rs").write_text("\n".join(extern_block) + "\n", encoding="utf-8", newline="\n")

            benign = _run_triage(repo)
            self.assertEqual(benign["triggered_gates"], {}, f"extern prototypes false positive: {benign['triggered_gates']}")

            (repo / "src" / "real_fn.rs").write_text(
                "\n".join([
                    "pub fn real_many_args(a: u32, b: u32, c: u32, d: u32, e: u32, f: u32, g: u32, h: u32) -> u32 {",
                    "    a + b + c + d + e + f + g + h",
                    "}",
                    *_pad_lines("// real", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pos = _run_triage(repo)
            self.assertIn("CG-01", pos["triggered_gates"], f"expected CG-01 for real 8-arg fn: {pos['triggered_gates']}")
            self.assertNotIn("CG-02", pos["triggered_gates"], f"unexpected CG-02: {pos['triggered_gates']}")

    def test_cg02_trait_impl_and_lifecycle_verbs_paired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "iface.rs").write_text(
                "\n".join([
                    "pub trait Worker {",
                    "    fn dispatch_work(&self, item: u32) -> u32;",
                    "}",
                    "pub struct Alpha { val: u32 }",
                    "impl Alpha {",
                    "    pub fn with_timeout(self, ms: u32) -> Self { let _ = ms; self }",
                    "    pub fn validate(&self) -> bool { self.val > 0 }",
                    "    pub fn shutdown(&self) {}",
                    "    pub fn shutdown_inner(&self) {}",
                    "    pub fn cancel(&self) {}",
                    "    pub fn is_canceled(&self) -> bool { false }",
                    "    pub fn close(&self) {}",
                    "}",
                    "impl Worker for Alpha {",
                    "    fn dispatch_work(&self, item: u32) -> u32 { self.val + item }",
                    "}",
                    *_pad_lines("// alpha", 40),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "beta.rs").write_text(
                "\n".join([
                    "use crate::iface::Worker;",
                    "pub struct Beta { val: u32 }",
                    "impl Beta {",
                    "    pub fn with_timeout(self, ms: u32) -> Self { let _ = ms; self }",
                    "    pub fn validate(&self) -> bool { self.val > 0 }",
                    "    pub fn shutdown(&self) {}",
                    "    pub fn shutdown_inner(&self) {}",
                    "    pub fn cancel(&self) {}",
                    "    pub fn is_canceled(&self) -> bool { false }",
                    "    pub fn close(&self) {}",
                    "}",
                    "impl Worker for Beta {",
                    "    fn dispatch_work(&self, item: u32) -> u32 { self.val + item }",
                    "}",
                    *_pad_lines("// beta", 40),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            benign = _run_triage(repo)
            self.assertNotIn("CG-02", benign["triggered_gates"], f"trait/lifecycle CG-02 false positive: {benign['triggered_gates']}")

            # Positive control: duplicate top-level fn and const across two files MUST trigger CG-02.
            (repo / "src" / "dup_a.rs").write_text(
                "\n".join([
                    "pub const FRAME_MAGIC: u32 = 0x1234;",
                    "pub fn parse_packet(buf: &[u8]) -> usize { buf.len() }",
                    *_pad_lines("// da", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "dup_b.rs").write_text(
                "\n".join([
                    "pub const FRAME_MAGIC: u32 = 0x1234;",
                    "pub fn parse_packet(buf: &[u8]) -> usize { buf.len() }",
                    *_pad_lines("// db", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pos = _run_triage(repo)
            cg02_evs = " | ".join(item["reason"] for item in pos["triggered_gates"].get("CG-02", []))
            self.assertIn("FRAME_MAGIC", cg02_evs, f"missing duplicate const CG-02: {cg02_evs}")
            self.assertIn("parse_packet", cg02_evs, f"missing duplicate fn CG-02: {cg02_evs}")

    def test_pub_super_per_struct_count_paired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "split_structs.rs").write_text(
                "\n".join([
                    "pub struct First {",
                    "    pub(super) a: u32,",
                    "    pub(super) b: u32,",
                    "    pub(super) c: u32,",
                    "    pub(super) d: u32,",
                    "}",
                    "pub struct Second {",
                    "    pub(super) e: u32,",
                    "    pub(super) f: u32,",
                    "    pub(super) g: u32,",
                    "    pub(super) h: u32,",
                    "}",
                    *_pad_lines("// ss", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            benign = _run_triage(repo)
            self.assertEqual(benign["triggered_gates"], {}, f"per-struct pub(super) false positive: {benign['triggered_gates']}")

            (repo / "src" / "heavy_struct.rs").write_text(
                "\n".join([
                    "pub struct Bloated {",
                    "    pub(super) f1: u32,",
                    "    pub(super) f2: u32,",
                    "    pub(super) f3: u32,",
                    "    pub(super) f4: u32,",
                    "    pub(super) f5: u32,",
                    "    pub(super) f6: u32,",
                    "}",
                    *_pad_lines("// hs", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pos = _run_triage(repo)
            cg01_evs = " | ".join(item["reason"] for item in pos["triggered_gates"].get("CG-01", []))
            self.assertIn("pub(super)/pub(in ...) field exposure (6 fields)", cg01_evs, f"missing CG-01 heavy struct: {cg01_evs}")

    def test_cg02_thin_field_delegation_paired(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _init_repo(repo)
            (repo / "src").mkdir()
            _git(repo, "commit", "--allow-empty", "-m", "base")

            (repo / "src" / "inner.rs").write_text(
                "\n".join([
                    "pub struct Inner { bus: u32, dev: u32 }",
                    "impl Inner {",
                    "    pub fn checked_slot_id(&self) -> u32 {",
                    "        (self.bus << 16) | self.dev",
                    "    }",
                    "}",
                    *_pad_lines("// inner", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "outer.rs").write_text(
                "\n".join([
                    "use crate::inner::Inner;",
                    "pub struct Outer { inner: Inner }",
                    "impl Outer {",
                    "    pub fn checked_slot_id(&self) -> u32 {",
                    "        self.inner.checked_slot_id()",
                    "    }",
                    "    pub fn fwd_plain_slot(&self, a: u32, b: &u32) -> u32 {",
                    "        self.inner.fwd_plain_slot(a, b, self.inner.bus)",
                    "    }",
                    "}",
                    *_pad_lines("// outer", 45),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "fwd_peer.rs").write_text(
                "\n".join([
                    "pub fn fwd_plain_slot(a: u32, b: &u32, c: u32) -> u32 { a + *b + c }",
                    *_pad_lines("// fwd_peer", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "py_wrap.py").write_text(
                "\n".join([
                    "class PyWrap:",
                    "    def fwd_py_slot(self, bus, dev):",
                    "        return self.inner.fwd_py_slot(bus, dev)",
                    *_pad_lines("# py_wrap", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "py_peer.py").write_text(
                "\n".join([
                    "def fwd_py_slot(bus, dev):",
                    "    return (bus << 16) | dev",
                    *_pad_lines("# py_peer", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            benign = _run_triage(repo)
            self.assertNotIn(
                "CG-02",
                benign["triggered_gates"],
                f"thin field delegation CG-02 false positive: {benign['triggered_gates']}",
            )

            (repo / "src" / "slot_a.rs").write_text(
                "\n".join([
                    "pub fn compute_slot_id(bus: u32, dev: u32) -> u32 { (bus << 16) | dev }",
                    "pub fn calc_add_slot(&self, x: u32) -> u32 { self.inner.calc_add_slot(x + 1) }",
                    "pub fn calc_unwrap_slot(&self, x: Option<u32>) -> u32 { self.inner.calc_unwrap_slot(x.unwrap_or(0)) }",
                    *_pad_lines("// slot_a", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "slot_b.rs").write_text(
                "\n".join([
                    "pub fn compute_slot_id(bus: u32, dev: u32) -> u32 { (bus << 16) | dev }",
                    "pub fn calc_add_slot(x: u32) -> u32 { x + 2 }",
                    "pub fn calc_unwrap_slot(x: u32) -> u32 { x }",
                    *_pad_lines("// slot_b", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "arg_tern_a.cpp").write_text(
                "\n".join([
                    "int Outer::calc_tern_slot(int c, int a, int b) { return this->inner->calc_tern_slot(c ? a : b); }",
                    *_pad_lines("// tern_a", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "arg_tern_b.cpp").write_text(
                "\n".join([
                    "int Inner::calc_tern_slot(int x) { return x; }",
                    *_pad_lines("// tern_b", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "arg_py_a.py").write_text(
                "\n".join([
                    "class PyArgWrap:",
                    "    def calc_py_slot(self, x):",
                    "        return self.inner.calc_py_slot(x or 0)",
                    *_pad_lines("# py_arg_a", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            (repo / "src" / "arg_py_b.py").write_text(
                "\n".join([
                    "def calc_py_slot(x):",
                    "    return x",
                    *_pad_lines("# py_arg_b", 50),
                ]) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            pos = _run_triage(repo)
            cg02_evs = " | ".join(item["reason"] for item in pos["triggered_gates"].get("CG-02", []))
            for expected_sym in (
                "compute_slot_id",
                "calc_add_slot",
                "calc_unwrap_slot",
                "calc_tern_slot",
                "calc_py_slot",
            ):
                self.assertIn(expected_sym, cg02_evs, f"missing CG-02 for {expected_sym}: {cg02_evs}")


if __name__ == "__main__":
    unittest.main()
