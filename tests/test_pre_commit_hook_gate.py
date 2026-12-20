#!/usr/bin/env python3
"""Unit tests for deterministic skill routing, lifecycle pairing, and PreToolUse commit gate."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
TRIAGE_SCRIPTS = REPO_ROOT / "skills" / "systems-architecture" / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))
sys.path.insert(0, str(TRIAGE_SCRIPTS))

import _triage_skill_router  # noqa: E402
import diff_gate_triage  # noqa: E402
import pre_commit_hook_gate  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class PreCommitHookAndRouterTest(unittest.TestCase):
    def test_skill_router_and_paired_lifecycle_hints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            (repo / "src").mkdir()
            (repo / "tools" / "live-bench").mkdir(parents=True)
            (repo / "src" / "jtag_hal.c").write_text(
                "void jtag_hal_connect(int p) {\n    (void)p;\n}\n"
                "void jtag_hal_isolate(int p) {\n    (void)p;\n}\n",
                encoding="utf-8",
            )
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "base")

            (repo / "src" / "jtag_hal.c").write_text(
                "void jtag_hal_connect(int p) {\n    int cap = 0;\n    (void)cap;\n    (void)p;\n}\n"
                "void jtag_hal_isolate(int p) {\n    (void)p;\n}\n",
                encoding="utf-8",
            )
            (repo / "tools" / "live-bench" / "hil_probe.py").write_text(
                "print(f'THROUGHPUT={1.2:.2f} MB/s')\n",
                encoding="utf-8",
            )
            report = diff_gate_triage.analyze_repo(repo)
            skill_names = {s["skill"] for s in report["routed_skills"]}
            self.assertIn("benchmark-checklist", skill_names)
            self.assertIn("simulation-testing", skill_names)
            self.assertIn("embedded-usb-debug", skill_names)
            self.assertIn("rust-c-cpp-engineering", skill_names)
            self.assertTrue(
                any("jtag_hal_connect" in h and "jtag_hal_isolate" in h for h in report["paired_lifecycle_hints"]),
                report["paired_lifecycle_hints"],
            )
            human = diff_gate_triage.format_human_report(report)
            self.assertIn("Required Domain Skills to Read", human)
            self.assertIn("Paired Lifecycle Counterparts to Inspect Together", human)

    def test_pre_commit_hook_gate_stamp_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            repo = base / "proj"
            stamp_dir = base / "stamps"
            fake_exempt = base / "other_temp"
            fake_exempt.mkdir()
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            (repo / "a.txt").write_text("v1\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "c1")

            non_commit = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": "git status -sb"}},
                "cwd": str(repo),
            }
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    non_commit, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )["decision"],
                "allow",
            )

            commit_payload = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": 'git commit -m "c2"'}},
                "cwd": str(repo),
            }
            # Temp-exempt repos are always allowed.
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    commit_payload, stamp_dir=stamp_dir, exempt_temp_root=base
                )["decision"],
                "allow",
            )
            # Non-exempt repo without triage stamp is denied.
            denied = pre_commit_hook_gate.evaluate_hook_payload(
                commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("diff_gate_triage.py", denied["reason"])

            # Writing a fresh stamp for current HEAD allows commit.
            _triage_skill_router.write_triage_stamp(repo, [], stamp_dir=stamp_dir)
            self.assertEqual(
                pre_commit_hook_gate.evaluate_hook_payload(
                    commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )["decision"],
                "allow",
            )

            # Advancing HEAD invalidates the previous stamp until re-triaged.
            (repo / "a.txt").write_text("v2\n", encoding="utf-8")
            _git(repo, "add", "-A")
            _git(repo, "commit", "-m", "c2")
            denied_after = pre_commit_hook_gate.evaluate_hook_payload(
                commit_payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied_after["decision"], "deny")

    def test_pre_commit_hook_gate_tracks_cd_and_location_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            super_repo = base / "super"
            child_repo = super_repo / "child"
            stamp_dir = base / "stamps"
            fake_exempt = base / "other_temp"
            fake_exempt.mkdir()
            child_repo.mkdir(parents=True)
            for repo in (super_repo, child_repo):
                _git(repo, "init", "-b", "main")
                _git(repo, "config", "user.name", "Test")
                _git(repo, "config", "user.email", "t@example.com")
                (repo / "f.txt").write_text("v1\n", encoding="utf-8")
                _git(repo, "add", "f.txt")
                _git(repo, "commit", "-m", "init")

            # No False Deny: parent unstamped, child stamped -> cd / Push-Location allowed.
            _triage_skill_router.write_triage_stamp(child_repo, [], stamp_dir=stamp_dir)
            for cmd in (
                'cd child && git commit -m "ok"',
                'Push-Location child; git commit -m "ok"',
            ):
                payload = {
                    "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                    "cwd": str(super_repo),
                }
                res = pre_commit_hook_gate.evaluate_hook_payload(
                    payload, stamp_dir=stamp_dir, exempt_temp_root=fake_exempt
                )
                self.assertEqual(res["decision"], "allow", f"unexpected deny for {cmd}: {res}")

            # No False Allow: parent stamped, child unstamped -> cd child denied on child.
            fresh_stamps = base / "stamps2"
            _triage_skill_router.write_triage_stamp(super_repo, [], stamp_dir=fresh_stamps)
            sneak_payload = {
                "toolCall": {"name": "run_command", "args": {"CommandLine": 'cd child && git commit -m "sneak"'}},
                "cwd": str(super_repo),
            }
            denied = pre_commit_hook_gate.evaluate_hook_payload(
                sneak_payload, stamp_dir=fresh_stamps, exempt_temp_root=fake_exempt
            )
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("child", denied["reason"])

    def test_simulation_testing_precision_and_checklist_slice_and_disabled_plugin_wakeup(self) -> None:
        # Positive case A: tests/ file with FSM signal routes simulation-testing.
        fsm_skills = {
            s["skill"]
            for s in _triage_skill_router.route_domain_skills(
                ["tests/test_motor_fsm.py"],
                {"tests/test_motor_fsm.py": [(1, "def test_step(): assert step_fsm(0) == 1")]},
                {},
            )
        }
        self.assertIn("simulation-testing", fsm_skills)

        # Benign near-miss control B: ordinary unit test + unrelated doc mentioning fsm do NOT route.
        cli_skills = {
            s["skill"]
            for s in _triage_skill_router.route_domain_skills(
                ["tests/test_cli_parser.py", "docs/notes.md"],
                {
                    "tests/test_cli_parser.py": [(1, 'self.assertEqual(parse_kv("a=1"), {"a": "1"})')],
                    "docs/notes.md": [(1, "mentions fsm and pwm in prose")],
                },
                {},
            )
        }
        self.assertNotIn("simulation-testing", cli_skills)

        # Checklist slice extraction populates inline CG-11 (and preserves pipe inside CG-17).
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.name", "Test")
            _git(repo, "config", "user.email", "t@example.com")
            _git(repo, "commit", "--allow-empty", "-m", "base")
            (repo / "src").mkdir()
            (repo / "src" / "clk.py").write_text(
                "import time\nnow = time.time()\n",
                encoding="utf-8",
                newline="\n",
            )
            report = diff_gate_triage.analyze_repo(repo)
            self.assertIn("CG-11", report["triggered_checklist_actions"])
            self.assertIn("local monotonic clocks", report["triggered_checklist_actions"]["CG-11"])
            cg17 = _triage_skill_router.extract_triggered_checklist_actions({"CG-17": []})
            self.assertIn('Workspace: "share"|"branch"', cg17["CG-17"])
            human = diff_gate_triage.format_human_report(report)
            self.assertIn("Canonical Checklist Slice", human)

            # Disabled-plugin wakeup via plugin.json "disabled": true and config.json overrides.
            plugins_root = Path(tmp) / "plugins"
            cfg_path = Path(tmp) / "config.json"
            edr = plugins_root / "embedded-debug-re"
            skill_dir = edr / "skills" / "embedded-usb-debug"
            skill_dir.mkdir(parents=True)
            (edr / "plugin.json").write_text(
                '{"name": "embedded-debug-re", "disabled": true}\n',
                encoding="utf-8",
                newline="\n",
            )
            (skill_dir / "SKILL.md").write_text(
                "---\nname: embedded-usb-debug\ndescription: usb\n---\n",
                encoding="utf-8",
                newline="\n",
            )
            routed = [{"skill": "embedded-usb-debug", "evidence": "src/usb.c"}]
            disabled = _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root)
            self.assertEqual(
                disabled,
                [{"skill": "embedded-usb-debug", "plugin": "embedded-debug-re", "link": "customization://embedded-debug-re"}],
            )
            # config.json enabled=true overrides plugin.json disabled=true.
            cfg_path.write_text(
                json.dumps({"plugins": {"embedded-debug-re": {"enabled": True}}}),
                encoding="utf-8",
                newline="\n",
            )
            self.assertEqual(
                _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root),
                [],
            )
            # config.json enabled=false disables an otherwise enabled plugin.json.
            (edr / "plugin.json").write_text(
                '{"name": "embedded-debug-re"}\n',
                encoding="utf-8",
                newline="\n",
            )
            cfg_path.write_text(
                json.dumps({"plugins": {"embedded-debug-re": {"enabled": False}}}),
                encoding="utf-8",
                newline="\n",
            )
            self.assertEqual(
                _triage_skill_router.find_disabled_routed_plugins(routed, plugins_root=plugins_root),
                [{"skill": "embedded-usb-debug", "plugin": "embedded-debug-re", "link": "customization://embedded-debug-re"}],
            )
            lines = _triage_skill_router.format_routing_and_kb_lines(
                {"routed_skills": routed, "changed_files": ["a", "b", "c", "d"], "disabled_routed_plugins": disabled}
            )
            self.assertTrue(any(">=4 files" in ln for ln in lines), lines)
            self.assertTrue(
                any("[embedded-debug-re](customization://embedded-debug-re)" in ln for ln in lines),
                lines,
            )


if __name__ == "__main__":
    unittest.main()
