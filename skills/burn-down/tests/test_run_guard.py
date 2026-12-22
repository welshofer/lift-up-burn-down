"""Real commands and commits in temporary repositories. Never contact a remote."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import shutil

from test_plan_waves import item, A, B, C, SCRIPT

GUARD = SCRIPT.with_name("run_guard.py")
sys.path.insert(0, str(GUARD.parent))
import run_guard


class RunGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / "repo"
        self.repo.mkdir()
        self.plan = self.home / "plan.json"
        self.state = self.home / "run.json"
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL":os.devnull, "GIT_CONFIG_NOSYSTEM":"1",
                    "GIT_AUTHOR_NAME":"Fixture", "GIT_COMMITTER_NAME":"Fixture",
                    "GIT_AUTHOR_EMAIL":"fixture@example.invalid", "GIT_COMMITTER_EMAIL":"fixture@example.invalid"}
        self.git("init", "-q")
        tasks = [item(A, 1), item(B, 2, depends_on=[A]), item(C, 3)]
        for row in tasks:
            path = self.repo / row["evidence"]["path"]
            path.write_text("return data\n")
            row["evidence"]["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.git("add", ".")
        self.git("commit", "-qm", "Start")
        self.plan.write_text(json.dumps({"schema_version":1, "first_move":A, "items":tasks,
                             "repository":{"root":str(self.repo), "baseline":self.git("rev-parse","HEAD")}}))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def call(self, verb, *args, code=0):
        result = subprocess.run([sys.executable, "-B", GUARD, verb, "--state", self.state, *args],
                                cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=12)
        self.assertEqual(result.returncode, code, (verb, result.stdout, result.stderr))
        return json.loads(self.state.read_text()) if self.state.exists() else None

    def start(self, *args, code=0):
        return self.call("init", "--plan", self.plan, "--authorization", "Temporary fixture",
                         "--required-check", "behavior", *args, code=code)

    def claim(self, key=A, code=0):
        return self.call("claim", "--item", key, "--model", "model-a", code=code)

    def wrapped(self, verb, src, code=0, key=A):
        return self.call(verb, "--item", key, "--check-name", "behavior", "--",
                         sys.executable, "-c", src, code=code)

    def advance(self, stage, proof=None, code=0):
        args = []
        if proof is not None:
            path = self.home / "proof.json"
            path.write_text(json.dumps(proof))
            args = ["--proof", path]
        return self.call("advance", "--item", A, "--stage", stage, *args, code=code)

    def validate_edit(self):
        self.claim()
        command = f"from pathlib import Path; Path('{A}.py').write_text('bounded')"
        task = self.wrapped("edit", command)["items"][A]
        self.assertEqual(task["reworks"], 0)
        self.assertNotEqual(task["receipts"][-1]["before"], task["receipts"][-1]["after"])
        self.advance("validated", code=2)
        self.wrapped("run", f"assert open('{A}.py').read() == 'bounded'")
        task = self.advance("validated")["items"][A]
        self.wrapped("edit", command, code=2)
        return task["validated_digest"]

    def test_unattended_requires_host_and_grant(self):
        self.start("--mode", "unattended", code=2)
        self.start("--max-writers","2",code=2)
        self.start("--approve-item", B, code=2)
        self.start("--approve-item", "UNKNOWN", code=2)
        state = self.start("--approve-item", C)
        self.assertIsNone(state["first_move"])
        self.claim(A, code=2)
        self.claim(C)

    def test_concurrent_commands_and_disjoint_claims(self):
        # Simulate the host boundary. The two temporary repositories and command groups are real.
        caps = self.home / "caps.json"
        checks = ["tool_gate", "agent_cancellation", "workspace_permissions", "protected_ledger"]
        declared = {k: {"verified": True, "evidence": "test-only host double"} for k in checks}
        caps.write_text(json.dumps(declared))
        options = ("--mode","unattended","--max-writers","2","--capabilities",str(caps))
        self.start(*options,code=2)
        declared["writer_isolation"] = declared["tool_gate"]
        caps.write_text(json.dumps(declared))
        self.start(*options)
        first, second = self.home / "one", self.home / "two"
        for path in [first, second]:
            shutil.copytree(self.repo, path)
        # Only simulate Git's common-dir relationship. No external worktrees are created.
        original = run_guard.git
        def common_dir(root, *args):
            if args[-1] == "--git-common-dir":
                return str(self.repo / ".git")
            return original(root, *args)
        with run_guard.locked(self.state) as state, patch.object(run_guard,"git",common_dir):
            with self.assertRaises(run_guard.Denied):
                run_guard.claim(state,A,"test",self.repo)
            run_guard.claim(state,A,"test",first)
            with self.assertRaises(run_guard.Denied):
                run_guard.claim(state,C,"test",first)
            state["items"][A]["shared_resources"] = ["UI"]
            state["items"][C]["shared_resources"] = ["ui"]
            with self.assertRaises(run_guard.Denied):
                run_guard.claim(state,C,"test",second)
            for key in (A,C):
                state["items"][key].pop("shared_resources")
            run_guard.claim(state,C,"test",second)
        def start_worker(key, peer):
            cmd = [sys.executable, "-B", GUARD, "run", "--item", key, "--state", self.state,
                   "--check-name", "behavior", "--timeout", "8", "--", sys.executable, "-c",
                   "from pathlib import Path\nimport time\n"
                   f"Path({str(self.home/key)!r}).touch()\n"
                   f"while not Path({str(self.home/peer)!r}).exists(): time.sleep(.01)\n"
                   f"assert Path({(key+'.py')!r}).is_file()"]
            return subprocess.Popen(cmd, cwd=self.repo, env=self.env)
        with start_worker(A,C) as one, start_worker(C,A) as two:
            self.assertEqual(one.wait(timeout=12),0)
            self.assertEqual(two.wait(timeout=12),0)
        state = json.loads(self.state.read_text())
        self.assertFalse(run_guard.running(state))
        for key in (A,C):
            receipts = state["items"][key]["receipts"]
            self.assertEqual(len(receipts),1)
            self.assertEqual(receipts[0]["exit_code"],0)
            self.assertEqual(receipts[0]["digest"],run_guard.digest(state["items"][key]))

    def test_local_checkpoint_releases_batch_only_after_commit(self):
        self.start("--delivery","local","--approve-item", A, "--approve-item", B, "--batch-size", "1")
        digest = self.validate_edit()
        report = self.home / "review.md"
        report.write_text("Fixture-only review of the bounded input.")
        proof = {"commit":self.git("rev-parse", "HEAD"),
                 "advisory":{"reviewer":"fixture", "limitations":"same model", "verdict":"approve",
                             "digest":digest, "artifact":str(report)}}
        self.advance("local", proof, code=2)
        self.git("commit","-qam","Local change")
        proof["commit"] = self.git("rev-parse","HEAD")
        self.advance("local", {"commit":proof["commit"]}, code=2)
        state = self.advance("local", proof)
        self.assertEqual(state["items"][A]["status"],"local")
        self.assertIsNone(state["items"][A]["review"])
        self.advance("merged", code=2)
        self.claim(B, code=2)
        self.call("checkpoint", "--message", "Continue dependent work")
        result = subprocess.run([sys.executable,"-B",SCRIPT,self.plan,"--state",self.state],
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["waves"], [[B]])
        self.claim(B)

    def test_finish_only_at_declared_target(self):
        self.start("--delivery","local","--approve-item",A)
        self.call("finish","--message","Premature",code=2)
        digest = self.validate_edit()
        report = self.home / "review.md"
        report.write_text("Local-only fixture review")
        self.call("run","--item",A,"--check-name","commit","--","git","commit","-qam","Fix")
        commit = self.git("rev-parse","HEAD")
        self.advance("local", {"commit":commit, "advisory":{"digest":digest,"reviewer":"owner",
                     "limitations":"self-review","verdict":"approve","artifact":str(report)}})
        final = self.call("finish","--message","Local, no release")
        snapshot = json.loads(Path(final["events"][-1]["artifact"]).read_text())
        self.assertEqual(snapshot["status"],"completed")
        self.assertEqual(snapshot["items"][A]["delivery"], {"state":"local","commit":commit})
        self.call("check",code=2)

    def test_review_and_exact_commit(self):
        self.start()
        digest = self.validate_edit()
        report = self.home / "review.md"
        report.write_text("Synthetic exact-scope review")
        proof = {"digest":digest, "artifact":str(report), "verdict":"approve"}
        for model in ("unknown", "openai/MODEL-A ", "model-a", "model-a-high", None):
            self.advance("reviewed", {**proof, "model":model}, code=2)
        self.advance("reviewed", {**proof, "model":"model-b"})
        self.advance("integrated", {"commit":self.git("rev-parse","HEAD")}, code=2)
        self.git("commit","-qam","Integrated change")
        self.advance("integrated", {"commit":self.git("rev-parse","HEAD")})

    def test_gemini_model_keys_and_cross_model_review(self):
        cases = {
            "Gemini Carbon (High)": "gemini-4-carbon",
            "Gemini 4 Carbon (Medium)": "gemini-4-carbon",
            "google/models/gemini-4-carbon": "gemini-4-carbon",
            "Gemini Neon (XHigh)": "gemini-4-neon",
            "gemini-neon-high": "gemini-4-neon",
            "Gemini 4 Neon (Extra High)": "gemini-4-neon",
            "gemini/gemini-4-neon": "gemini-4-neon",
            "Gemini Helium (High)": "gemini-helium",
            "gemini-4-helium-xhigh": "gemini-helium",
            "gemini-helium-minimal": "gemini-helium",
            "Gemini Hydrogen (High)": "gemini-4-hydrogen",
            "gemini-hydrogen-low": "gemini-4-hydrogen",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(run_guard.model_key(raw), expected)
        for bad in (
            "Orchestrator (Neon)", "Orchestrator (Carbon)", "google/orchestrator",
            "inherit", "inherited", "flash", "flash_lite", "pro",
            "unknown", "owner review", "Gemini Neon (Custom)", "", None,
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(run_guard.model_key(bad))

        self.start()
        self.call("claim", "--item", A, "--model", "Gemini Neon (XHigh)")
        self.wrapped("edit", f"from pathlib import Path; Path('{A}.py').write_text('bounded')")
        self.wrapped("run", f"assert open('{A}.py').read() == 'bounded'")
        digest = self.advance("validated")["items"][A]["validated_digest"]
        report = self.home / "review-gemini.md"
        report.write_text("Cross-model Gemini review artifact")
        proof = {"digest": digest, "artifact": str(report), "verdict": "approve"}
        for same_or_opaque in (
            "Gemini Neon (High)", "gemini-4-neon", "google/gemini-neon-medium",
            "Orchestrator (Carbon)", "inherit", "flash", "pro",
        ):
            self.advance("reviewed", {**proof, "model": same_or_opaque}, code=2)
        self.advance("reviewed", {**proof, "model": "Gemini Carbon (High)"})

        # Helium executor rejected for Helium XHigh reviewer, accepted for Neon reviewer
        self.git("commit", "-qam", "Land A")
        self.advance("integrated", {"commit": self.git("rev-parse", "HEAD")})
        self.call("claim", "--item", C, "--model", "Gemini Helium (High)")
        self.wrapped("edit", f"from pathlib import Path; Path('{C}.py').write_text('fast')", key=C)
        self.wrapped("run", f"assert open('{C}.py').read() == 'fast'", key=C)
        digest_c = self.call("advance", "--item", C, "--stage", "validated")["items"][C]["validated_digest"]
        proof_c = {"digest": digest_c, "artifact": str(report), "verdict": "approve"}
        path_c = self.home / "proof-c.json"
        for rejected in ("Gemini Helium (XHigh)", "gemini-4-helium-medium", "google/gemini-helium"):
            path_c.write_text(json.dumps({**proof_c, "model": rejected}))
            self.call("advance", "--item", C, "--stage", "reviewed", "--proof", path_c, code=2)
        path_c.write_text(json.dumps({**proof_c, "model": "Gemini Neon (High)"}))
        self.call("advance", "--item", C, "--stage", "reviewed", "--proof", path_c)

    def test_scope_and_rework(self):
        self.start()
        self.claim()
        fail = self.wrapped("run", "raise SystemExit(1)", code=1)
        self.assertEqual(fail["items"][A]["reworks"],1)
        state = self.wrapped("edit", "open('other','w').write('out')", code=124)
        self.assertEqual(state["status"], "stopped")
        self.assertTrue((self.repo / "other").is_file())

    def test_interrupted_success_invalidates_old_receipts_and_stops_children(self):
        self.start()
        self.claim()
        self.wrapped("run", "pass")
        pidfile = self.home / "pid"
        child = ("import os,signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN);"
                 f"open({str(pidfile)!r},'w').write(str(os.getpid()));time.sleep(15)")
        parent = ("import signal,sys,subprocess,time;signal.signal(signal.SIGTERM,lambda *_:sys.exit(0));"
                  f"subprocess.Popen([sys.executable,'-c',{child!r}]);time.sleep(15)")
        state = self.call("run","--check-name","behavior","--item",A,"--timeout","1","--",
                          sys.executable,"-c",parent,code=124)
        task = state["items"][A]
        self.assertEqual(task["reworks"],1)
        self.assertEqual(task["receipts"][-1]["exit_code"],0)
        self.assertIsNone(task["receipts"][-1]["digest"])
        self.assertFalse(run_guard.process_exists(int(pidfile.read_text())))
        self.advance("validated",code=2)

    def test_review_wait_and_resume(self):
        self.start("--batch-size","1")
        digest = self.validate_edit()
        with run_guard.locked(self.state) as state:
            state["items"][A]["started_at"] -= state["item_seconds"]+1
        state = self.call("status")
        self.assertEqual(state["items"][A]["status"],"blocked")
        self.call("stop","--reason","Expired")
        self.call("checkpoint","--message","Await scope renewal")
        state = self.call("resume","--item",A,"--authorization","Test renewal")
        self.assertEqual(state["items"][A]["validated_digest"],digest)
        self.assertEqual(state["items"][A]["status"],"validated")
        self.assertEqual(state["batch_items"],[A])
        self.claim(C,code=2)

    def test_stop_cancels_command_and_resume_keeps_budget(self):
        self.start()
        self.claim()
        self.wrapped("run","raise SystemExit(1)",code=1)
        marker = self.home / "marker"
        cmd = [sys.executable,"-B",GUARD,"run","--item",A,"--state",self.state,"--",
               sys.executable,"-c",f"import time;open({str(marker)!r},'w').close();time.sleep(8)"]
        with subprocess.Popen(cmd, cwd=self.repo, env=self.env) as proc:
            deadline = time.monotonic()+5
            while not marker.exists() and time.monotonic()<deadline:
                time.sleep(.03)
            self.assertTrue(marker.exists())
            self.call("stop","--reason","Fixture cancellation")
            self.assertEqual(proc.wait(timeout=4),124)
        self.assertIsNone(json.loads(self.state.read_text())["active_command"])
        self.call("resume","--item",A,code=2)
        state = self.call("resume","--item",A,"--authorization","Fixture renewed","--minutes","1")
        self.assertEqual(state["items"][A]["reworks"],1)
        self.assertEqual(state["items"][A]["status"],"implementing")

    def test_amend_scope_audited_and_guarded(self):
        self.start("--delivery", "local")
        self.claim()
        # Fail one check to verify amend-scope never resets reworks
        self.wrapped("run", "raise SystemExit(1)", code=1)
        # Missing reason/auth, traversal, or already-in-scope paths are rejected
        self.call("amend-scope", "--item", A, "--add-path", "extra.py", code=2)
        self.call("amend-scope", "--item", A, "--add-path", "../escape.py",
                  "--reason", "Bad", "--authorization", "Owner", code=2)
        self.call("amend-scope", "--item", A, "--add-path", A + ".py",
                  "--reason", "Dup", "--authorization", "Owner", code=2)
        # Valid audited scope amendment lets us touch extra.py and preserves reworks
        state = self.call("amend-scope", "--item", A, "--add-path", "extra.py",
                          "--reason", "Coupled manifest update", "--authorization", "Owner approved")
        self.assertEqual(state["items"][A]["write_scope"], [A + ".py", "extra.py"])
        self.assertEqual(state["items"][A]["reworks"], 1)
        self.assertEqual(state["items"][A]["scope_amendments"][-1]["added"], ["extra.py"])
        (self.repo / f"{A}.py").write_text("updated\n")
        (self.repo / "extra.py").write_text("coupled = True\n")
        self.call("record-edit", "--item", A, "--summary", "Update source and coupled manifest")
        self.wrapped("run", f"assert open('{A}.py').read() == 'updated\\n'")
        self.advance("validated")
        # Cannot amend scope after validation
        self.call("amend-scope", "--item", A, "--add-path", "later.py",
                  "--reason", "Too late", "--authorization", "Owner", code=2)

    def test_record_edit_native_receipts_and_scope_checks(self):
        self.start("--delivery", "local")
        self.claim()
        # Reject empty summary
        self.call("record-edit", "--item", A, code=2)
        # Native file edit recorded with distinct before/after digests
        (self.repo / f"{A}.py").write_text("native edit\n")
        state = self.call("record-edit", "--item", A, "--summary", "Fix via native editor")
        receipt = state["items"][A]["receipts"][-1]
        self.assertTrue(receipt["edit"])
        self.assertTrue(receipt["native"])
        self.assertEqual(receipt["summary"], "Fix via native editor")
        self.assertNotEqual(receipt["before"], receipt["after"])
        # Out-of-scope native file edit is rejected by record-edit
        (self.repo / "rogue.py").write_text("oops\n")
        self.call("record-edit", "--item", A, "--summary", "Should fail", code=2)
        (self.repo / "rogue.py").unlink()
        self.wrapped("run", f"assert open('{A}.py').read() == 'native edit\\n'")
        self.advance("validated")
        # Cannot record-edit after validation
        self.call("record-edit", "--item", A, "--summary", "Post-validation", code=2)

    def test_allow_unrelated_dirty_protects_wip_in_local_mode(self):
        # Rejected in PR delivery mode
        self.start("--allow-unrelated-dirty", code=2)
        # Prepare pre-existing unrelated modified tracked file + untracked file
        (self.repo / "wip.txt").write_text("initial\n")
        self.git("add", "wip.txt")
        self.git("commit", "-qm", "Add wip")
        (self.repo / "wip.txt").write_text("user local wip\n")
        (self.repo / "notes.tmp").write_text("scratch\n")

        self.start("--delivery", "local", "--allow-unrelated-dirty", "--approve-item", A, "--approve-item", C)
        # Dirty file overlapping write_scope still blocks claim
        (self.repo / f"{C}.py").write_text("dirty overlap\n")
        self.claim(C, code=2)
        self.git("checkout", "--", f"{C}.py")

        # Claim A cleanly while unrelated wip.txt and notes.tmp exist
        state = self.claim(A)
        self.assertEqual(set(state["items"][A]["baseline_dirty"]), {"wip.txt", "notes.tmp"})

        # Mutating unrelated user WIP is detected and denied
        (self.repo / "wip.txt").write_text("tampered\n")
        self.call("check", "--item", A, code=2)
        (self.repo / "wip.txt").write_text("user local wip\n")

        # Native edit on A + validation + scoped local commit succeeds with WIP intact
        (self.repo / f"{A}.py").write_text("clean fix\n")
        self.call("record-edit", "--item", A, "--summary", "Apply bounded fix")
        self.wrapped("run", f"assert open('{A}.py').read() == 'clean fix\\n'")
        digest = self.advance("validated")["items"][A]["validated_digest"]
        report = self.home / "review-wip.md"
        report.write_text("Advisory review with unrelated WIP preserved")

        # Committing ONLY A.py succeeds
        self.git("commit", "-qm", "Fix A only", "--", f"{A}.py")
        commit = self.git("rev-parse", "HEAD")
        final = self.advance("local", {
            "commit": commit,
            "advisory": {"digest": digest, "reviewer": "owner", "limitations": "self-review",
                         "verdict": "approve", "artifact": str(report)},
        })
        self.assertEqual(final["items"][A]["status"], "local")
        self.assertEqual((self.repo / "wip.txt").read_text(), "user local wip\n")
        self.assertEqual((self.repo / "notes.tmp").read_text(), "scratch\n")

        # Verify accidentally committing unrelated WIP on C is denied
        self.claim(C)
        (self.repo / f"{C}.py").write_text("fix c\n")
        self.call("record-edit", "--item", C, "--summary", "Apply fix C")
        self.wrapped("run", f"assert open('{C}.py').read() == 'fix c\\n'", key=C)
        digest_c = self.call("advance", "--item", C, "--stage", "validated")["items"][C]["validated_digest"]
        self.git("commit", "-qam", "Oops swept wip.txt too")
        bad_proof = self.home / "bad-local.json"
        bad_proof.write_text(json.dumps({
            "commit": self.git("rev-parse", "HEAD"),
            "advisory": {"digest": digest_c, "reviewer": "owner", "limitations": "self-review",
                         "verdict": "approve", "artifact": str(report)},
        }))
        self.call("advance", "--item", C, "--stage", "local", "--proof", bad_proof, code=2)

    def test_test_file_churn_exemptions_across_ecosystems(self):
        exempt = [
            "README.md", "docs/guide.md", "tests/foo.py", "src/__tests__/bar.ts",
            "ios/MeekerTests/Agenda.swift", "ios/MeekerUITests/Projects.swift",
            "apple/Sources/MacAgentTests.swift", "src/Panel.test.tsx",
            "src/auth.spec.ts", "e2e/login.e2e.ts", "pkg/store_test.go",
            "src/parser_test.rs", "test_guard.py", "conftest.py",
            "src/OrderTest.java", "src/ParserSpec.kt",
        ]
        for name in exempt:
            with self.subTest(exempt=name):
                self.assertTrue(run_guard.is_exempt_from_source_churn(name))
        production = [
            "STAB-1.py", "src/contest.py", "src/latest.ts",
            "src/attestation.swift", "src/manifest.json", "src/inspector.tsx",
        ]
        for name in production:
            with self.subTest(production=name):
                self.assertFalse(run_guard.is_exempt_from_source_churn(name))

        # End-to-end churn limit check: 20 lines in colocated tests pass limit=5, 10 lines in contest.py fail
        self.start("--delivery", "local", "--source-line-limit", "5")
        self.claim(A)
        self.call("amend-scope", "--item", A,
                  "--add-path", "src/Panel.test.tsx",
                  "--add-path", "ios/AppTests/AppTests.swift",
                  "--add-path", "pkg/store_test.go",
                  "--add-path", "src/contest.py",
                  "--reason", "Add multi-ecosystem test files", "--authorization", "Owner")
        for rel in ("src/Panel.test.tsx", "ios/AppTests/AppTests.swift", "pkg/store_test.go"):
            target = self.repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(f"// line {i}" for i in range(20)) + "\n")
        self.call("record-edit", "--item", A, "--summary", "Write thorough tests")
        # Now exceed source-line limit in production file src/contest.py
        (self.repo / "src/contest.py").write_text("\n".join(f"x = {i}" for i in range(10)) + "\n")
        self.call("check", "--item", A, code=2)

    def test_report_renders_accurate_markdown_manifest_and_handoff(self):
        self.start("--delivery", "local", "--approve-item", A, "--approve-item", C)
        self.call("claim", "--item", A, "--model", "Gemini Helium (High)")
        self.call("amend-scope", "--item", A, "--add-path", "coupled.txt",
                  "--reason", "Coupled resource", "--authorization", "Owner")
        (self.repo / f"{A}.py").write_text("fixed\n")
        (self.repo / "coupled.txt").write_text("ok\n")
        self.call("record-edit", "--item", A, "--summary", "Fix A and coupled resource")
        self.wrapped("run", f"assert open('{A}.py').read() == 'fixed\\n'")
        digest = self.advance("validated")["items"][A]["validated_digest"]
        report_file = self.home / "advisory.md"
        report_file.write_text("Fresh advisory review")
        self.git("add", f"{A}.py", "coupled.txt")
        self.git("commit", "-qm", "Land A")
        commit = self.git("rev-parse", "HEAD")
        self.advance("local", {
            "commit": commit,
            "advisory": {"digest": digest, "reviewer": "Gemini Neon (High)",
                         "limitations": "local advisory", "verdict": "approve",
                         "artifact": str(report_file)},
        })
        before_bytes = self.state.read_bytes()
        result = subprocess.run(
            [sys.executable, "-B", GUARD, "report", "--state", self.state],
            cwd=self.repo, env=self.env, capture_output=True, text=True, check=True, timeout=12,
        )
        # report must be strictly read-only
        self.assertEqual(self.state.read_bytes(), before_bytes)
        md = result.stdout
        self.assertIn("## Burn-Down Manifest (`active`)", md)
        self.assertIn(commit[:12], md)
        self.assertIn(digest[:12], md)
        self.assertIn("Gemini Helium (High)", md)
        self.assertIn("advisory (`Gemini Neon (High)`)", md)
        self.assertIn("### Follow-up `/lift-up` handoff", md)
        self.assertIn(f"`{A}` (`{commit[:12]}`)", md)
        self.assertIn(f"`{C}` (ready / planned)", md)
        self.assertIn("coupled.txt", md)
