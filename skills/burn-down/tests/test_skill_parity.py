"""Cross-skill parity, evidence rebase, and hook compatibility tests."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BURN_DOWN = Path(__file__).resolve().parents[1]
LIFT_UP = BURN_DOWN.parent / "lift-up"
SCRIPTS = BURN_DOWN / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pre_tool_use

SHARED_FILES = [
    "scripts/plan_contract.py",
    "scripts/capture_evidence.py",
    "references/plan-contract.md",
    "references/models.md",
]


class TestSkillParityAndInteroperability(unittest.TestCase):
    def test_shared_files_are_byte_identical_with_lift_up(self):
        if not LIFT_UP.is_dir():
            self.skipTest("sibling lift-up skill directory not present")
        for rel in SHARED_FILES:
            with self.subTest(file=rel):
                a = BURN_DOWN / rel
                b = LIFT_UP / rel
                self.assertTrue(a.is_file(), f"missing in burn-down: {rel}")
                self.assertTrue(b.is_file(), f"missing in lift-up: {rel}")
                self.assertEqual(a.read_bytes(), b.read_bytes(), f"drift between skills: {rel}")
        self.assertFalse((BURN_DOWN / "references" / "openai-models.md").exists())
        self.assertFalse((LIFT_UP / "references" / "openai-models.md").exists())

    def test_markdown_internal_links_and_no_stale_model_refs(self):
        roots = [BURN_DOWN] + ([LIFT_UP] if LIFT_UP.is_dir() else [])
        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        for root in roots:
            for md in root.rglob("*.md"):
                text = md.read_text()
                self.assertNotIn("openai-models.md", text, f"stale link in {md}")
                for target in link_re.findall(text):
                    if target.startswith(("http://", "https://", "#", "file://")):
                        continue
                    rel_target = target.split("#", 1)[0]
                    if not rel_target:
                        continue
                    resolved = (md.parent / rel_target).resolve()
                    self.assertTrue(resolved.exists(), f"broken link {target!r} in {md}")

    def test_capture_evidence_and_rebase_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            repo = home / "repo"
            repo.mkdir()
            env = {
                **os.environ,
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Fixture",
                "GIT_COMMITTER_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
            }
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, env=env, text=True).strip()

            git("init", "-q")
            (repo / "app.py").write_text("def run():\n    return data\n")
            git("add", ".")
            git("commit", "-qm", "Initial")

            ev1 = home / "ev1.json"
            cap = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "capture_evidence.py",
                 "--root", repo, "--source", "app.py", "--start", "1", "--end", "2",
                 "--symbol", "run", "--claim", "Unvalidated return",
                 "--pattern", "return data", "--search", "app.py", "--output", ev1],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(cap.stdout)["search_exit"], 0)
            evidence = json.loads(ev1.read_text())

            plan_path = home / "plan.json"
            plan = {
                "schema_version": 1,
                "repository": {"root": str(repo), "baseline": git("rev-parse", "HEAD")},
                "first_move": "STAB-1",
                "items": [{
                    "id": "STAB-1",
                    "dimension": "Stability",
                    "title": "Guard data",
                    "kind": "defect",
                    "readiness": "ready",
                    "priority": 1,
                    "do": "Validate before returning",
                    "why": "Avoid crash",
                    "effort": "S",
                    "impact": "M",
                    "write_scope": ["app.py"],
                    "depends_on": [],
                    "shared_resources": [],
                    "preserve": ["Existing return value for valid input"],
                    "non_goals": ["Rewrite module"],
                    "routing": {"tier": "fast", "reason": "Single-file guard with unit test"},
                    "acceptance": [{
                        "given": "Empty data",
                        "when": "run() is called",
                        "then": "Raises ValueError",
                        "verification": "Unit test",
                        "negative_control": "Unchecked return succeeds",
                    }],
                    "evidence": evidence,
                }],
            }
            plan_path.write_text(json.dumps(plan))

            val = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--check-sources"],
                capture_output=True, text=True, check=True,
            )
            self.assertTrue(json.loads(val.stdout)["valid"])

            state_path = home / "run.json"
            subprocess.run(
                [sys.executable, "-B", SCRIPTS / "run_guard.py", "init",
                 "--state", state_path, "--plan", plan_path,
                 "--authorization", "Fixture test", "--delivery", "local",
                 "--required-check", "behavior"],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )

            # Simulate a predecessor commit shifting line numbers in app.py
            (repo / "app.py").write_text("# header from predecessor\ndef run():\n    return data\n")
            git("commit", "-qam", "Predecessor")

            # Claim fails due to source drift
            drift = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "run_guard.py", "claim",
                 "--state", state_path, "--item", "STAB-1", "--model", "Gemini Helium (High)"],
                cwd=repo, env=env, capture_output=True, text=True,
            )
            self.assertEqual(drift.returncode, 2)
            self.assertIn("source drift", drift.stderr)

            # Recapture with burn-down's byte-identical capture_evidence.py and rebase
            ev2 = home / "ev2.json"
            subprocess.run(
                [sys.executable, "-B", SCRIPTS / "capture_evidence.py",
                 "--root", repo, "--source", "app.py", "--start", "2", "--end", "3",
                 "--symbol", "run", "--claim", "Unvalidated return after predecessor header",
                 "--pattern", "return data", "--search", "app.py", "--output", ev2],
                capture_output=True, text=True, check=True,
            )
            subprocess.run(
                [sys.executable, "-B", SCRIPTS / "run_guard.py", "rebase",
                 "--state", state_path, "--item", "STAB-1", "--proof", ev2,
                 "--reason", "Predecessor added header comment", "--authorization", "Owner verified"],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )
            subprocess.run(
                [sys.executable, "-B", SCRIPTS / "run_guard.py", "claim",
                 "--state", state_path, "--item", "STAB-1", "--model", "Gemini Helium (High)"],
                cwd=repo, env=env, capture_output=True, text=True, check=True,
            )

    def test_pre_tool_use_antigravity_and_flag_b(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp).resolve() / "run.json"
            state.write_text(json.dumps({
                "status": "active",
                "deadline": 10**12,
                "credit_limit": None,
                "credits_used": None,
                "checkpoint_at": 10**12,
                "checkpoint_seconds": 600,
                "items": {},
            }))
            guard = (SCRIPTS / "run_guard.py").resolve()
            # Allows Antigravity run_command with python3 -B including v3.2/v3.3 actions
            for action in ("status", "report", "amend-scope", "record-edit"):
                allowed = pre_tool_use.decide(
                    {"toolName": "run_command", "toolArgs": {"CommandLine": f"python3 -B {guard} {action} --state {state}"}},
                    str(state),
                )
                self.assertEqual(allowed, {})
            # Blocks shell metacharacters even on run_command
            blocked_meta = pre_tool_use.decide(
                {"toolName": "run_command", "toolArgs": {"CommandLine": f"python3 -B {guard} status --state {state}; rm -rf /"}},
                str(state),
            )
            self.assertEqual(blocked_meta.get("permissionDecision"), "deny")
            # Allows Antigravity read-only tools without an active claim
            for tool in ("read_file", "grep_search", "list_dir"):
                self.assertEqual(pre_tool_use.decide({"toolName": tool, "toolArgs": {}}, str(state)), {})
            # Denies write tools without a sole implementation claim
            denied_write = pre_tool_use.decide({"toolName": "edit_file", "toolArgs": {}}, str(state))
            self.assertEqual(denied_write.get("permissionDecision"), "deny")

    def test_capture_evidence_optional_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            repo = home / "repo"
            repo.mkdir()
            (repo / "mod.py").write_text("def check(x):\n    return x\n")
            ev_path = home / "ev-no-search.json"
            cap = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "capture_evidence.py",
                 "--root", repo, "--source", "mod.py", "--start", "1", "--end", "2",
                 "--symbol", "check", "--claim", "Direct span proof without grep",
                 "--output", ev_path],
                capture_output=True, text=True, check=True,
            )
            self.assertNotIn("search_exit", json.loads(cap.stdout))
            evidence = json.loads(ev_path.read_text())
            self.assertNotIn("search", evidence)

            # Reject mismatched --pattern without --search
            bad_cap = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "capture_evidence.py",
                 "--root", repo, "--source", "mod.py", "--start", "1", "--end", "2",
                 "--symbol", "check", "--claim", "Missing search files",
                 "--pattern", "check", "--output", home / "bad.json"],
                capture_output=True, text=True,
            )
            self.assertEqual(bad_cap.returncode, 2)

            plan = {
                "schema_version": 1,
                "repository": {"root": str(repo), "baseline": "a" * 40},
                "first_move": "STAB-1",
                "items": [{
                    "id": "STAB-1", "dimension": "Stability", "title": "Validate x",
                    "kind": "defect", "readiness": "ready", "priority": 1,
                    "do": "Reject None", "why": "Prevent crash", "effort": "S", "impact": "M",
                    "write_scope": ["mod.py"], "depends_on": [], "shared_resources": [],
                    "preserve": ["Valid values unchanged"], "non_goals": ["Rewrite API"],
                    "routing": {"tier": "fast", "reason": "Single-file guard"},
                    "acceptance": [{
                        "given": "None input", "when": "check(None) runs",
                        "then": "Raises ValueError", "verification": "Unit test",
                        "negative_control": "Returns None today",
                    }],
                    "evidence": evidence,
                }],
            }
            plan_path = home / "plan.json"
            plan_path.write_text(json.dumps(plan))
            ok = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--check-sources"],
                capture_output=True, text=True, check=True,
            )
            self.assertTrue(json.loads(ok.stdout)["valid"])

            # Still reject malformed search when explicitly supplied
            plan["items"][0]["evidence"]["search"] = {"exit_code": 2}
            plan_path.write_text(json.dumps(plan))
            bad = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--check-sources"],
                capture_output=True, text=True,
            )
            self.assertEqual(bad.returncode, 1)
            self.assertFalse(json.loads(bad.stdout)["valid"])

    def test_plan_contract_markdown_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            plan = {
                "schema_version": 1,
                "repository": {"root": str(home), "baseline": "a" * 40},
                "first_move": "STAB-1",
                "items": [{
                    "id": "STAB-1", "dimension": "Stability", "title": "Validate x",
                    "kind": "defect", "readiness": "ready", "priority": 1,
                    "do": "Reject None", "why": "Prevent crash", "effort": "S", "impact": "M",
                    "write_scope": ["mod.py"], "depends_on": [], "shared_resources": [],
                    "preserve": ["Valid values unchanged"], "non_goals": ["Rewrite API"],
                    "acceptance": [{
                        "given": "None input", "when": "check(None) runs",
                        "then": "Raises ValueError", "verification": "Unit test",
                        "negative_control": "Returns None today",
                    }],
                    "evidence": {
                        "path": "mod.py", "symbol": "check", "start_line": 1, "end_line": 1,
                        "quote": "return x", "claim": "Unchecked", "source_sha256": "b" * 64,
                    },
                }],
            }
            plan_path = home / "plan.json"
            plan_path.write_text(json.dumps(plan))
            md_path = home / "plan.md"

            # Valid matching Markdown
            md_path.write_text("# Plan\n\n### STAB-1. Validate x\n\n## First move\n\n**STAB-1** comes first.\n")
            ok = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--markdown", md_path],
                capture_output=True, text=True, check=True,
            )
            self.assertTrue(json.loads(ok.stdout)["valid"])

            # Missing JSON ID in Markdown
            md_path.write_text("# Plan\n\n## First move\n\nNone.\n")
            miss = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--markdown", md_path],
                capture_output=True, text=True,
            )
            self.assertEqual(miss.returncode, 1)
            errs = json.loads(miss.stdout)["errors"]
            self.assertTrue(any("missing from companion Markdown" in e for e in errs))
            self.assertTrue(any("first_move (STAB-1) missing" in e for e in errs))

            # Orphan Markdown item heading not present in JSON
            md_path.write_text("# Plan\n\n### STAB-1. Validate x\n\n### FUNC-9. Orphan item\n\n## First move\n\n**STAB-1**.\n")
            orphan = subprocess.run(
                [sys.executable, "-B", SCRIPTS / "plan_contract.py", plan_path, "--markdown", md_path],
                capture_output=True, text=True,
            )
            self.assertEqual(orphan.returncode, 1)
            self.assertTrue(any("FUNC-9" in e for e in json.loads(orphan.stdout)["errors"]))

    def test_plugin_manifest_and_logo_asset(self):
        plugin_root = BURN_DOWN.parents[1]
        manifest = plugin_root / "plugin.json"
        if not manifest.is_file():
            self.skipTest("not running inside plugin bundle")
        data = json.loads(manifest.read_text())
        version = data["version"]
        logo = plugin_root / data["logo"]
        self.assertTrue(logo.is_file(), f"missing logo asset: {logo}")
        self.assertIn("<svg", logo.read_text())
        for skill_dir in (BURN_DOWN, LIFT_UP):
            if skill_dir.is_dir():
                text = (skill_dir / "SKILL.md").read_text()
                self.assertIn(f'version: "{version}"', text)


if __name__ == "__main__":
    unittest.main()
