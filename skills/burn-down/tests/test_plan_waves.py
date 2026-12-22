"""CLI behavior on disposable plan and run_guard snapshots."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "plan_waves.py"
A, B, C, D, E = (f"STAB-{i}" for i in range(1, 6))


def item(key, priority, **changes):
    return {
        "id": key, "dimension": "Stability", "priority": priority,
        "title": "Validate input", "do": "Check size", "why": "Avoid overflow",
        "readiness": "ready", "kind": "defect", "effort": "S", "impact": "M",
        "write_scope": [key + ".py"], "depends_on": [],
        "preserve": ["Valid input"], "non_goals": ["Change format"],
        "acceptance": [{"given": "Oversized input", "when": "Parsed", "then": "Reject",
                        "verification": "Unit test", "negative_control": "Remove guard"}],
        "evidence": {"path": key + ".py", "symbol": "parse", "claim": "No bound",
                     "quote": "return data", "source_sha256": "b" * 64,
                     "start_line": 1, "end_line": 1,
                     "search": {"argv": ["false"], "exit_code": 1, "stdout": "", "stderr": ""}},
        **changes,
    }


class TestPlanWaves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root / "plan.json"
        self.plan = {"schema_version": 1, "repository": {"root": str(self.root / "repo"), "baseline": "a" * 40},
                     "first_move": A, "items": [item(B, 1, depends_on=[A]), item(C, 2), item(A, 4)]}

    def ledger(self, **stages):
        return {"schema_version": 1, "status": "active", "plan": str(self.path),
                "repository": self.plan["repository"]["root"], "first_move": A,
                "plan_sha256": hashlib.sha256(json.dumps(self.plan).encode()).hexdigest(),
                "delivery": "pr", "approved_items": [i["id"] for i in self.plan["items"]],
                "items": {i["id"]: {**i, "status": stages.get(i["id"], "planned")} for i in self.plan["items"]}}

    def invoke(self, *args, state=None, invalid=False):
        self.path.write_text(json.dumps(self.plan))
        if state is not None:
            snapshot = self.root / "run.json"
            snapshot.write_text(json.dumps(state))
            args = (*args, "--state", snapshot)
        before = {p: p.read_bytes() for p in self.root.iterdir()}
        result = subprocess.run([sys.executable, "-B", SCRIPT, self.path, *args], cwd=self.root,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.iterdir()})
        self.assertEqual(result.returncode, 2 if invalid else 0, result.stderr)
        if invalid:
            self.assertFalse(result.stdout)
            self.assertIn("error", json.loads(result.stderr))
        else:
            return json.loads(result.stdout)

    def test_priority_dependencies_and_width(self):
        self.plan["items"].extend([item(D, 3), item(E, 5, depends_on=[B, C])])
        result = self.invoke("--workers", "2")
        self.assertTrue(result["advisory"])
        self.assertEqual(result["waves"], [[A, C], [B, D], [E]])
        self.plan["items"].reverse()
        self.assertEqual(result, self.invoke("--workers", "2"))
        self.assertEqual(self.invoke("--workers", "1")["waves"], [[A], [B], [C], [D], [E]])

    def test_test_files_and_named_resources_serialize(self):
        self.plan["items"] = [
            item(A, 4, write_scope=["a.py", "Tests/Café.py"], shared_resources=["Simulator"]),
            item(B, 1, write_scope=["b.py", "tests/cafe\u0301.PY"]),
            item(C, 2, shared_resources=["simulator"]), item(D, 3),
        ]
        result = self.invoke()
        self.assertEqual(result["waves"], [[A, D], [B, C]])
        self.assertEqual(result["conflicts"], [
            {"items": [A, B], "paths": ["tests/café.py"], "shared_resources": []},
            {"items": [A, C], "paths": [], "shared_resources": ["simulator"]},
        ])

    def test_selection_never_adds_prerequisites(self):
        self.plan["items"] += [item(D, 3, readiness="needs-design", reason="Decide format"),
                               item(E, 5, readiness="deferred", kind="research", reason="Measure first")]
        result = self.invoke("--item", B, "--item", C)
        self.assertEqual(result["waves"], [[C]])
        self.assertIn(A, result["blocked"][B])
        self.assertEqual(set(result["skipped"]), {A, D, E})

    def test_state_selection_cannot_expand_the_run(self):
        state = self.ledger(**{A: "deferred", B: "deferred"})
        state.update(first_move=None, approved_items=[C])
        self.assertEqual(self.invoke(state=state)["waves"], [[C]])
        self.assertFalse(self.invoke("--item", A, state=state)["waves"])

    def test_live_writer_limit_and_first_move(self):
        state = {**self.ledger(), "max_writers": 1}
        self.assertEqual(self.invoke("--workers","3",state=state)["waves"], [[A],[B],[C]])
        result = self.invoke("--item",C,state=state)
        self.assertFalse(result["waves"])
        self.assertEqual(result["tiers"], {})
        self.assertIn(A,result["blocked"][C])

    def test_tiers_follow_waves_deterministically(self):
        self.plan["items"] = [
            item(B, 1, depends_on=[A], routing={"tier": "strong", "reason": "Multi-file fix"}),
            item(C, 2, routing={"tier": "fast", "reason": "Localized guard"}),
            item(A, 4, routing={"tier": "frontier", "reason": "Shared invariant"}),
        ]
        result = self.invoke("--workers", "2")
        self.assertEqual(result["waves"], [[A, C], [B]])
        self.assertEqual(result["tiers"], {A: "frontier", C: "fast", B: "strong"})
        self.plan["items"].reverse()
        self.assertEqual(result, self.invoke("--workers", "2"))

    def test_skip_wip_and_block_conflicts_and_dependents(self):
        self.plan["items"].append(item(D, 3, write_scope=["stab-1.py"]))
        for stage in ("implementing", "blocked", "reviewed", "validated", "cancelled"):
            with self.subTest(stage=stage):
                result = self.invoke(state=self.ledger(**{A: stage}))
                self.assertEqual(result["waves"], [[C]])
                self.assertEqual(set(result["blocked"]), {B, D})
                self.assertEqual(result["skipped"], {A: stage})

    def test_integrated_work_and_local_checkpoints(self):
        for stage in ("integrated", "pr-open", "merged", "local"):
            with self.subTest(stage=stage):
                state = self.ledger(**{A: stage})
                if stage == "local":
                    self.invoke(state=state, invalid=True)
                    state["delivery"] = "local"
                self.assertEqual(self.invoke("--item", B, state=state)["waves"], [[B]])

    def test_rebased_legacy_snapshot_requires_same_scope(self):
        state = self.ledger(**{A: "merged"})
        for key in ("plan_sha256", "approved_items", "delivery"):
            del state[key]
        state["items"][B]["evidence"] = {**state["items"][B]["evidence"], "quote": "return updated"}
        self.assertEqual(self.invoke(state=state)["waves"], [[B, C]])
        state["items"][B]["write_scope"] = ["other.py"]
        self.invoke(state=state, invalid=True)

    def test_audited_scope_amendments_accepted_and_conflict_checked(self):
        state = self.ledger(**{A: "implementing"})
        state["items"][A]["write_scope"] = [A + ".py", C + ".py"]
        state["items"][A]["scope_amendments"] = [{
            "at": 1.0, "added": [C + ".py"],
            "reason": "Coupled generated file", "authorization": "Owner approved",
        }]
        result = self.invoke(state=state)
        self.assertEqual(result["waves"], [])
        self.assertIn(A, result["blocked"][C])
        # Tampered amendment without authorization must be rejected
        state["items"][A]["scope_amendments"][0]["authorization"] = ""
        self.invoke(state=state, invalid=True)

    def test_invalid_state_has_no_waves(self):
        for field, value in (("plan", "/other"), ("plan_sha256", "0" * 64), ("repository", "/other"),
                             ("status", "stopped"), ("items", {}), ("approved_items", [B])):
            with self.subTest(field=field):
                self.invoke(state={**self.ledger(), field: value}, invalid=True)
        self.invoke(state=self.ledger(**{A: "unexpected"}), invalid=True)
        self.invoke(state={**self.ledger(**{A: "merged"}), "delivery": "local"}, invalid=True)
        partial = self.ledger()
        del partial["plan_sha256"]
        self.invoke(state=partial, invalid=True)

    def test_invalid_input_has_no_waves(self):
        self.invoke("--workers", "0", invalid=True)
        self.invoke("--workers", "-3", invalid=True)
        self.invoke("--item", D, invalid=True)
        self.plan["items"].append(item(D, 3, shared_resources="simulator"))
        self.invoke(invalid=True)
        self.plan["items"][-1] = item(D, 3, depends_on=[C])
        self.plan["items"][1]["depends_on"] = [D]
        self.invoke(invalid=True)


if __name__ == "__main__":
    unittest.main()
