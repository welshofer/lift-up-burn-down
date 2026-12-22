#!/usr/bin/env python3
"""Bounded run ledger and command watchdog; not a filesystem or model sandbox."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid

from plan_contract import check_source, inside, relative_path, validate

STAGES = ["planned", "implementing", "validated", "reviewed", "integrated", "pr-open", "merged"]
TERMINAL = {"blocked", "deferred", "cancelled", "merged", "local"}


class Denied(ValueError):
    pass


def positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise Denied(f"{name} must be finite and positive")
    return value


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise Denied(result.stderr.strip() or "git operation failed")
    return result.stdout.strip()


def digest(item, *, root=None, commit=None):
    root = Path(root or item["worktree"])
    records = []
    for name in sorted(item["write_scope"]):
        path = inside(root, name)
        if commit is None:
            data = path.read_bytes() if path.is_file() else None
        elif git(root, "ls-tree", commit, "--", ":(literal)" + name):
            result = subprocess.run(["git", "show", commit + ":" + name], cwd=root,
                                    capture_output=True, timeout=15)
            if result.returncode:
                raise Denied("cannot read the committed file: " + name)
            data = result.stdout
        else:
            data = None
        records.append([name, hashlib.sha256(data).hexdigest() if data is not None else None])
    return hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()


def folded_path(name):
    return unicodedata.normalize("NFC", Path(name).as_posix().casefold())


def dirty_paths(root):
    result = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain=v1", "-z", "-uall"],
        capture_output=True, timeout=15,
    )
    if result.returncode:
        raise Denied(result.stderr.decode("utf-8", "replace").strip() or "git status failed")
    tokens = result.stdout.split(b"\x00")
    paths = []
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        status = entry[:2].decode("ascii", "replace")
        path = entry[3:].decode("utf-8", "surrogateescape")
        paths.append(path)
        if (status[0] in ("R", "C") or status[1] in ("R", "C")) and i < len(tokens) and tokens[i]:
            paths.append(tokens[i].decode("utf-8", "surrogateescape"))
            i += 1
    return sorted(set(paths))


def snapshot_path(root, name):
    path = inside(root, name)
    worktree_hash = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    idx = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--stage", "--", ":(literal)" + name],
        capture_output=True, text=True, timeout=15,
    )
    if idx.returncode:
        raise Denied(idx.stderr.strip() or "git ls-files failed")
    return {"worktree": worktree_hash, "index": idx.stdout.strip() or None}


def verify_baseline_dirty(root, baseline_dirty):
    for name, expected in (baseline_dirty or {}).items():
        if snapshot_path(root, name) != expected:
            raise Denied("unrelated user work modified: " + name)


TEST_DIRS = {"tests", "test", "__tests__", "spec", "specs"}


def is_exempt_from_source_churn(name):
    """Exclude docs and test files across ecosystems from production source-line churn."""
    path = Path(name)
    if name.lower().endswith(".md"):
        return True
    parts = [p.lower() for p in path.parts]
    for parent in parts[:-1]:
        if parent in TEST_DIRS or parent.endswith(("tests", "uitests")):
            return True
    stem = path.stem.lower()
    if stem == "conftest" or stem.startswith("test_"):
        return True
    if stem.endswith(("_test", "_tests", "_spec", ".test", ".spec", ".e2e")):
        return True
    if re.search(r"[A-Za-z0-9](?:Tests|UITests|Test|Spec)$", path.stem):
        return True
    return False


def changes(item):
    root = Path(item["worktree"])
    baseline_dirty = item.get("baseline_dirty") or {}
    verify_baseline_dirty(root, baseline_dirty)
    changed = git(root, "diff", "--name-only", item["start_commit"]).splitlines()
    changed += git(root, "diff", "--cached", "--name-only").splitlines()
    changed += git(root, "ls-files", "--others", "--exclude-standard").splitlines()
    scoped = set(item["write_scope"])
    outside = sorted(set(changed) - scoped - set(baseline_dirty))
    if outside:
        raise Denied("write scope exceeded: " + ", ".join(outside))
    total = 0
    for name in set(changed) & scoped:
        path = inside(root, name)
        if is_exempt_from_source_churn(name):
            continue
        # Count source churn, not the total size of pre-existing files.
        stat = git(root, "diff", "--numstat", item["start_commit"], "--", name)
        if stat:
            added, removed, _ = stat.split("\t", 2)
            if not added.isdigit() or not removed.isdigit():
                raise Denied("binary source changes require a separate approval")
            total += int(added) + int(removed)
        elif path.is_file():
            total += len(path.read_bytes().splitlines())
    return total


def running(state):
    """Keep the original single-command ledger readable during upgrades."""
    if state.get("max_writers", 1) > 1:
        return state["active_commands"]
    active = state["active_command"]
    return {active["item"]: active} if active else {}


def reserve(state, ident, active):
    if state.get("max_writers", 1) > 1:
        if active:
            state["active_commands"][ident] = active
        else:
            state["active_commands"].pop(ident)
    else:
        state["active_command"] = active


def check_slot(state, ident, worktree):
    limit = state.get("max_writers", 1)
    busy = running(state)
    others = [other for key, other in state["items"].items() if key != ident and
              (other["status"] == "implementing" or key in busy)]
    if len(others) >= limit or ident in busy:
        raise Denied("no free writer slot")
    if limit == 1:
        return
    if state.get("mode") != "unattended" or state.get("delivery") != "pr":
        raise Denied("parallel writers need verified isolation and separate integration")
    root = Path(worktree).resolve()
    def overlapping(a, b):
        return a.is_relative_to(b) or b.is_relative_to(a)
    if overlapping(root, Path(state["repository"])) or root != Path(git(root, "rev-parse", "--show-toplevel")).resolve():
        raise Denied("use a separate worktree root for each writer")
    def exclusive(task):
        def fold(s):
            return unicodedata.normalize("NFC", s.casefold())
        return ({("path", fold(Path(name).as_posix())) for name in task["write_scope"]} |
                {("resource", fold(name.strip())) for name in task.get("shared_resources", [])})
    wanted = exclusive(state["items"][ident])
    for key, other in state["items"].items():
        if key == ident or not other.get("worktree"):
            continue
        if other["status"] not in ("implementing", "validated", "reviewed", "cancelled", "blocked") and key not in busy:
            continue
        if overlapping(root, Path(other["worktree"])) or wanted & exclusive(other):
            raise Denied("worktree, write path or resource conflict with " + key)


def event(state, kind, **fields):
    state["events"].append({"at": time.time(), "kind": kind, **fields})


def refresh_limits(state):
    if state["status"] != "active":
        return
    now = time.time()
    if now >= state["deadline"]:
        stop(state, "run time budget exhausted")
        return
    if (state["credit_limit"] is not None and state["credits_used"] is not None
            and state["credits_used"] >= state["credit_limit"]):
        stop(state, "credit budget exhausted")
        return
    for ident, item in state["items"].items():
        if (item["status"] in STAGES[1:-1]
                and now - item["started_at"] >= state["item_seconds"]):
            item["status"] = "blocked"
            item["reason"] = "item time budget exhausted"
            event(state, "blocked", item=ident, reason=item["reason"])


def gate(state, item_id=None, heartbeat=True, check_scope=True):
    now = time.time()
    if state["status"] != "active":
        raise Denied("run is " + state["status"])
    if now >= state["deadline"]:
        raise Denied("run time budget exhausted")
    if state["credit_limit"] is not None:
        if state["credits_used"] is None:
            raise Denied("credit usage is unavailable; do not invent it")
        if state["credits_used"] >= state["credit_limit"]:
            raise Denied("credit budget exhausted")
    if heartbeat and now - state["checkpoint_at"] >= state["checkpoint_seconds"]:
        raise Denied("checkpoint overdue; report progress before more work")
    if item_id:
        item = state["items"].get(item_id)
        if not item:
            raise Denied("unknown item")
        if item["status"] in TERMINAL:
            raise Denied("item is " + item["status"])
        if item.get("started_at") and now - item["started_at"] >= state["item_seconds"]:
            raise Denied("item time budget exhausted")
        if check_scope and item.get("worktree") and changes(item) > state["source_line_limit"]:
            raise Denied("source diff budget exceeded; split or request explicit scope approval")


@contextlib.contextmanager
def locked(path, timeout=0):
    path = Path(path).resolve()
    with path.with_suffix(path.suffix + ".lock").open("a+") as lock:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as exc:
                if time.monotonic() >= deadline:
                    raise Denied("ledger busy; retry without performing the side effect") from exc
                time.sleep(0.02)
        state = json.loads(path.read_text())
        try:
            yield state
        except BaseException:
            raise
        else:
            fd, temporary = tempfile.mkstemp(prefix=".ledger-", dir=path.parent)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump(state, stream, indent=2)
                    stream.write("\n")
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)


def initialize(plan_path, state_path, authorization, minutes=60, item_minutes=30,
               batch_size=3, max_reworks=2, source_line_limit=800,
               checkpoint_minutes=10, required_checks=None, mode="bounded",
               capabilities=None, credit_limit=None, delivery="pr", approved_items=None,
               max_writers=1, allow_unrelated_dirty=False):
    raw_plan = Path(plan_path).read_bytes()
    plan = json.loads(raw_plan)
    errors = validate(plan, check_sources=True)
    if errors:
        raise Denied("; ".join(errors))
    if not authorization.strip():
        raise Denied("record the user's scope authorization")
    if delivery not in {"pr", "local"} or mode not in {"bounded", "unattended"}:
        raise Denied("unknown delivery target or run mode")
    ready = {i["id"]: i for i in plan["items"] if i["readiness"] == "ready"}
    approved = set(ready if approved_items is None else approved_items)
    if not approved or approved - ready.keys():
        raise Denied("approve at least one item and only ready IDs")
    for ident in approved:
        if not set(ready[ident]["depends_on"]).issubset(approved):
            raise Denied("unapproved prerequisite for " + ident)
    for name, value in locals().copy().items():
        if name in {"minutes", "item_minutes", "batch_size", "max_reworks", "source_line_limit", "checkpoint_minutes"}:
            positive(value, name)
    for value in (batch_size, max_reworks, source_line_limit):
        if type(value) is not int:
            raise Denied("batch, rework and source-line limits must be integers")
    if credit_limit is not None:
        positive(credit_limit, "credit_limit")
    checks = required_checks or ["acceptance", "build", "test"]
    if (not isinstance(checks, list) or not checks
            or not all(isinstance(x, str) and x.strip() for x in checks)
            or len(set(checks)) != len(checks)):
        raise Denied("required checks must be distinct, nonempty names")
    capabilities = capabilities or {}
    if not isinstance(capabilities, dict):
        raise Denied("capabilities must be an object of verified host evidence")
    if type(max_writers) is not int or max_writers < 1 or max_writers > batch_size:
        raise Denied("writer count must be between one and the batch size")
    if max_writers > 1:
        isolation = capabilities.get("writer_isolation")
        if (mode != "unattended" or delivery != "pr" or not isinstance(isolation, dict)
                or isolation.get("verified") is not True or not isolation.get("evidence")):
            raise Denied("parallel writers require isolated workers and separate integration")
    if allow_unrelated_dirty and (delivery != "local" or max_writers != 1):
        raise Denied("allow_unrelated_dirty requires single-writer local delivery")
    if mode == "unattended":
        for feature in ("tool_gate", "agent_cancellation", "workspace_permissions", "protected_ledger"):
            entry = capabilities.get(feature, {})
            if not isinstance(entry, dict) or entry.get("verified") is not True or not entry.get("evidence"):
                raise Denied("unattended mode requires verified host capability: " + feature)
    root = Path(plan["repository"]["root"]).resolve()
    state_path = Path(state_path).resolve()
    if state_path.is_relative_to(root):
        raise Denied("keep the ledger and command logs outside the source checkout")
    git(root, "merge-base", "--is-ancestor", plan["repository"]["baseline"], "HEAD")
    now = time.time()
    state = {
        "schema_version": 1, "run_id": str(uuid.uuid4()), "status": "active",
        "repository": str(root), "plan": str(Path(plan_path).resolve()),
        "baseline": plan["repository"]["baseline"],
        "authorization": authorization, "mode": mode, "capabilities": capabilities,
        "deadline": now + minutes * 60, "item_seconds": item_minutes * 60,
        "checkpoint_at": now, "checkpoint_seconds": checkpoint_minutes * 60,
        "batch_size": batch_size, "batch_items": [], "max_reworks": max_reworks,
        "source_line_limit": source_line_limit, "credit_limit": credit_limit, "credits_used": None,
        "required_checks": checks,
        "first_move": plan["first_move"] if plan["first_move"] in approved else None,
        "active_command": None, "active_commands": {}, "max_writers": max_writers,
        "allow_unrelated_dirty": bool(allow_unrelated_dirty),
        "events": [], "delivery": delivery,
        "plan_sha256": hashlib.sha256(raw_plan).hexdigest(), "approved_items": sorted(approved),
        "items": {
            item["id"]: {**item, "status": "planned" if item["id"] in approved else "deferred",
                         "reworks": 0, "executors": [], "receipts": [], "review": None}
            for item in plan["items"]
        },
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.open("x") as stream:
        os.chmod(state_path, 0o600)
        json.dump(state, stream, indent=2)
        stream.write("\n")
    return state


def claim(state, ident, executor, worktree):
    refresh_limits(state)
    gate(state)
    item = state["items"].get(ident)
    if not item or item["status"] != "planned" or ident not in state.get("approved_items", state["items"]):
        raise Denied("only a ready, planned item can be claimed")
    if not executor.strip():
        raise Denied("record the actual executor model")
    if len(state["batch_items"]) >= state["batch_size"]:
        raise Denied("batch full; deliver or checkpoint it before starting another")
    if not state["batch_items"] and state["first_move"]:
        first = state["items"][state["first_move"]]
        if first["status"] == "planned" and ident != state["first_move"]:
            raise Denied("start the first-move item first")
    worktree = str(Path(worktree).resolve())
    check_slot(state, ident, worktree)
    for dep in item["depends_on"]:
        predecessor = state["items"][dep]
        if not (predecessor["status"] in ("integrated", "pr-open", "merged") or
                (predecessor["status"] == "local" and state.get("delivery") == "local")):
            raise Denied("unresolved dependency: " + dep)
        git(worktree, "merge-base", "--is-ancestor", predecessor["commit"], "HEAD")
    common = git(state["repository"], "rev-parse", "--path-format=absolute", "--git-common-dir")
    if git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir") != common:
        raise Denied("worktree belongs to a different repository")
    if state.get("baseline"):
        git(worktree, "merge-base", "--is-ancestor", state["baseline"], "HEAD")
    dirty = dirty_paths(Path(worktree))
    baseline_dirty = {}
    if dirty:
        if not state.get("allow_unrelated_dirty"):
            raise Denied("worktree is dirty; preserve user work before claiming")
        if state.get("delivery") != "local" or state.get("max_writers", 1) > 1:
            raise Denied("unrelated dirty worktrees require single-writer local delivery")
        scoped_folded = {folded_path(name) for name in item["write_scope"]}
        overlap = [name for name in dirty if folded_path(name) in scoped_folded]
        if overlap:
            raise Denied("worktree has dirty files overlapping write_scope: " + ", ".join(overlap))
        baseline_dirty = {name: snapshot_path(Path(worktree), name) for name in dirty}
    if state.get("delivery") == "local" and worktree != state["repository"]:
        raise Denied("local checkpoints use the designated checkout")
    source = inside(Path(worktree), item["evidence"]["path"]).read_bytes()
    if hashlib.sha256(source).hexdigest() != item["evidence"]["source_sha256"]:
        raise Denied("source drift; owner must rebase the behavior contract before claiming")
    item.update(status="implementing", worktree=worktree, start_commit=git(worktree, "rev-parse", "HEAD"),
                started_at=time.time(), executors=[executor], baseline_dirty=baseline_dirty)
    item["last_digest"] = digest(item)
    state["batch_items"].append(ident)
    event(state, "claimed", item=ident, executor=executor, worktree=worktree,
          baseline_dirty_count=len(baseline_dirty))


def reject(state, ident, reason, kind):
    item = state["items"][ident]
    if item["status"] in TERMINAL or item["status"] == "planned":
        raise Denied("item is not in an active acceptance cycle")
    if ident in running(state):
        raise Denied("wait for the check receipt before recording a rejection")
    if item["status"] != "implementing" and item["reworks"] + 1 < state["max_reworks"]:
        check_slot(state, ident, item["worktree"])
    item["reworks"] += 1
    item["receipt_start"] = len(item["receipts"])
    item["review"] = None
    item["status"] = "blocked" if item["reworks"] >= state["max_reworks"] else "implementing"
    item["reason"] = reason
    event(state, "rejected", item=ident, check=kind, reason=reason, reworks=item["reworks"])


UNRESOLVED_MODELS = {
    "default", "unknown", "unavailable", "none", "null",
    "inherit", "inherited", "unverified",
    "flash", "flash_lite", "flash-lite", "pro",
}
PROVIDER_PREFIXES = ("openai/", "google/", "gemini/", "models/", "vertex/", "anthropic/")
EFFORT_WORDS = {
    "minimal", "low", "medium", "high", "xhigh",
    "extra-high", "extra_high", "quick", "ultra", "persistent",
}
EFFORT_SUFFIXES = (
    "extra-high", "extra_high", "xhigh", "minimal",
    "low", "medium", "high", "quick", "ultra", "persistent",
)
GEMINI_CANONICAL = {
    "gemini-carbon": "gemini-4-carbon",
    "gemini-4-carbon": "gemini-4-carbon",
    "carbon": "gemini-4-carbon",
    "gemini-neon": "gemini-4-neon",
    "gemini-4-neon": "gemini-4-neon",
    "neon": "gemini-4-neon",
    "gemini-helium": "gemini-helium",
    "gemini-4-helium": "gemini-helium",
    "helium": "gemini-helium",
    "gemini-hydrogen": "gemini-4-hydrogen",
    "gemini-4-hydrogen": "gemini-4-hydrogen",
    "hydrogen": "gemini-4-hydrogen",
}


def model_key(value):
    """Compare explicit effective base-model IDs across hosts.

    Normalizes known provider prefixes, Antigravity Gemini display names, and
    trailing thinking/effort qualifiers so effort changes cannot establish a
    distinct reviewer. Rejects generic aliases and composite Orchestrator modes.
    """
    if not isinstance(value, str):
        return None
    key = value.strip().casefold()
    if not key:
        return None
    changed = True
    while changed:
        changed = False
        for prefix in PROVIDER_PREFIXES:
            if key.startswith(prefix):
                key = key[len(prefix):]
                changed = True
                break
    if not key or key.startswith("orchestrator"):
        return None
    match = re.fullmatch(r"(.*?)\s*\(([^()]+)\)", key)
    if match:
        qualifier = re.sub(r"\s+", "-", match.group(2).strip())
        if qualifier not in EFFORT_WORDS:
            return None
        key = match.group(1).strip()
    gemini_display = re.fullmatch(r"gemini(?:\s+4)?\s+(carbon|neon|helium|hydrogen)", key)
    if gemini_display:
        key = "gemini-" + gemini_display.group(1)
    if not re.fullmatch(r"[a-z0-9][a-z0-9._/-]*", key):
        return None
    for suffix in EFFORT_SUFFIXES:
        if key.endswith("-" + suffix) and len(key) > len(suffix) + 1:
            candidate = key[:-(len(suffix) + 1)]
            if suffix == "ultra" and candidate.startswith("gemini-1"):
                break
            key = candidate
            break
    key = GEMINI_CANONICAL.get(key, key)
    if key in UNRESOLVED_MODELS or not re.fullmatch(r"[a-z0-9][a-z0-9._/-]*", key):
        return None
    return key


def amend_scope(state, ident, add_paths, reason, authorization):
    """Owner-audited write_scope extension; never resets reworks or drops existing scope."""
    gate(state, ident, check_scope=False)
    item = state["items"][ident]
    if ident in running(state):
        raise Denied("wait for the active command receipt before amending scope")
    if item["status"] not in ("planned", "implementing"):
        raise Denied("scope can only be amended for planned or implementing items")
    if not add_paths or not reason.strip() or not authorization.strip():
        raise Denied("amend-scope needs --add-path, --reason and --authorization")
    root = Path(item.get("worktree") or state["repository"])
    cleaned = []
    for raw in add_paths:
        if not relative_path(raw):
            raise Denied("amend-scope path must be an exact repository-relative path: " + str(raw))
        inside(root, raw)
        if raw not in cleaned:
            cleaned.append(raw)
    new_paths = [p for p in cleaned if p not in item["write_scope"]]
    if not new_paths:
        raise Denied("all requested paths are already in write_scope")
    baseline_folded = {folded_path(name) for name in (item.get("baseline_dirty") or {})}
    dirty_hit = [p for p in new_paths if folded_path(p) in baseline_folded]
    if dirty_hit:
        raise Denied("cannot amend write_scope with pre-existing dirty user files: " + ", ".join(dirty_hit))
    if state.get("max_writers", 1) > 1:
        added_folded = {folded_path(p) for p in new_paths}
        busy = running(state)
        for key, other in state["items"].items():
            if key == ident or not other.get("worktree"):
                continue
            if other["status"] not in ("implementing", "validated", "reviewed", "cancelled", "blocked") and key not in busy:
                continue
            other_folded = {folded_path(p) for p in other["write_scope"]}
            if added_folded & other_folded:
                raise Denied("amended write_scope conflicts with " + key)
    item["write_scope"].extend(new_paths)
    amendment = {"at": time.time(), "added": new_paths, "reason": reason.strip(),
                 "authorization": authorization.strip()}
    item.setdefault("scope_amendments", []).append(amendment)
    item.pop("validated_digest", None)
    item["review"] = None
    if item.get("worktree"):
        if changes(item) > state["source_line_limit"]:
            raise Denied("source diff budget exceeded after scope amendment")
        item["last_digest"] = digest(item)
    event(state, "scope-amended", item=ident, added=new_paths,
          reason=amendment["reason"], authorization=amendment["authorization"])


def record_edit(state, ident, summary):
    """Record a native-tool edit receipt with before/after digests and scope checks."""
    gate(state, ident)
    item = state["items"][ident]
    if ident in running(state):
        raise Denied("wait for the active command receipt before recording a native edit")
    if item["status"] != "implementing":
        raise Denied("record-edit requires an active implementation claim")
    if not isinstance(summary, str) or not summary.strip():
        raise Denied("record-edit requires a concise --summary of the change")
    before = item.get("last_digest")
    if before is None:
        before = digest(item, commit=item["start_commit"])
    after = digest(item)
    receipt = {
        "token": str(uuid.uuid4()), "check": "edit", "argv": [],
        "exit_code": 0, "digest": None, "edit": True, "native": True,
        "summary": summary.strip(), "before": before, "after": after,
        "stdout": None, "stderr": None, "interrupted": None,
    }
    item["receipts"].append(receipt)
    item["last_digest"] = after
    if before != after:
        item.pop("validated_digest", None)
        item["review"] = None
    event(state, "native-edit", item=ident, **receipt)


def accept_local(state, ident, item, proof):
    """Seal one verified local commit without promoting it to a mergeable state."""
    if state.get("delivery") != "local" or item["status"] not in ("validated", "reviewed"):
        raise Denied("local delivery requires a local grant and current validation")
    current = digest(item)
    commit = proof.get("commit", "")
    root = state["repository"]
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
        raise Denied("local delivery needs a full commit ID")
    baseline_dirty = item.get("baseline_dirty") or {}
    verify_baseline_dirty(Path(root), baseline_dirty)
    remaining_dirty = set(dirty_paths(Path(root)))
    if (commit == item["start_commit"] or git(root, "rev-parse", "HEAD") != commit
            or remaining_dirty != set(baseline_dirty)):
        raise Denied("expected a new local commit and clean checkout")
    git(root, "merge-base", "--is-ancestor", item["start_commit"], commit)
    committed = set(git(root, "diff", "--name-only", item["start_commit"], commit).splitlines())
    if (not committed or not committed.issubset(set(item["write_scope"]))
            or item.get("validated_digest") != current or digest(item, root=root, commit=commit) != current):
        raise Denied("local changes must match the validated file contents")
    if item["status"] == "validated":
        advisory = proof.get("advisory") or {}
        artifact = Path(advisory.get("artifact", ""))
        if (advisory.get("verdict") != "approve" or advisory.get("digest") != current
                or not advisory.get("reviewer") or not advisory.get("limitations")
                or not artifact.is_file() or not artifact.stat().st_size):
            raise Denied("local-only review requires a digest, reviewer, artifact and limitations")
        item["local_advisory"] = advisory
    item.update(status="local", commit=commit, delivery={"state": "local", "commit": commit})
    event(state, "local", item=ident, commit=commit, digest=current, independent=bool(item["review"]))


def advance(state, ident, stage, proof=None):
    gate(state, ident)
    item = state["items"][ident]
    if ident in running(state):
        raise Denied("wait for the active command receipt")
    if stage == "local":
        return accept_local(state, ident, item, proof or {})
    if state.get("delivery") == "local" and stage in {"integrated", "pr-open", "merged"}:
        raise Denied("this grant ends at local checkpoints")
    if stage not in STAGES or STAGES.index(stage) != STAGES.index(item["status"]) + 1:
        raise Denied("invalid transition; states cannot skip acceptance or delivery")
    current = digest(item)
    if stage not in ("implementing", "validated") and item.get("validated_digest") != current:
        raise Denied("code changed after validation; record a rejection and revalidate")
    if stage == "validated":
        passed = {r["check"] for r in item["receipts"][item.get("receipt_start", 0):]
                  if r["exit_code"] == 0 and not r.get("interrupted") and r["digest"] == current}
        if not set(state["required_checks"]).issubset(passed):
            raise Denied("missing current-digest command receipts for required checks")
        item["validated_digest"] = current
    elif stage == "reviewed":
        review = proof or {}
        artifact = Path(review.get("artifact", ""))
        reviewer = model_key(review.get("model"))
        executors = {model_key(x) for x in item["executors"]}
        if (review.get("verdict") != "approve" or review.get("digest") != current
                or not reviewer or not executors or None in executors or reviewer in executors
                or not artifact.is_file() or not artifact.stat().st_size):
            raise Denied("independent review evidence must match this exact scope digest")
        item["review"] = review
    elif stage == "integrated":
        commit = (proof or {}).get("commit", "")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
            raise Denied("an integrated item needs its actual commit")
        git(state["repository"], "merge-base", "--is-ancestor", commit, "HEAD")
        if not item["review"] or item["review"]["digest"] != current:
            raise Denied("code changed after review")
        integrated = {**item, "worktree": state["repository"]}
        if digest(integrated) != current or digest(integrated, commit=commit) != current:
            raise Denied("integration contents do not match the reviewed item")
        item["commit"] = commit
    elif stage in ("pr-open", "merged"):
        receipt = proof or {}
        url = receipt.get("url", "")
        match = re.fullmatch(r"https://github\.com/([^/]+/[^/]+)/pull/[1-9][0-9]*", url) if isinstance(url, str) else None
        if not match:
            raise Denied("this adapter requires an actual GitHub PR URL; other hosts need an adapter")
        origin = git(state["repository"], "remote", "get-url", "origin").removesuffix(".git")
        if origin not in ("https://github.com/" + match[1], "git@github.com:" + match[1]):
            raise Denied("PR belongs to a different repository")
        result = subprocess.run(
            ["gh", "pr", "view", url, "--json", "url,state,headRefOid,mergeCommit"],
            cwd=state["repository"], capture_output=True, text=True, timeout=20,
        )
        if result.returncode:
            raise Denied("could not verify remote PR state: " + result.stderr.strip())
        remote = json.loads(result.stdout)
        if remote.get("url") != url or remote.get("state") not in ("OPEN", "MERGED"):
            raise Denied("PR is not open or merged")
        git(state["repository"], "merge-base", "--is-ancestor", item["commit"], remote["headRefOid"])
        if stage == "merged" and (remote["state"] != "MERGED" or not remote.get("mergeCommit")):
            raise Denied("remote PR is not merged")
        item["delivery"] = remote
    item["status"] = stage
    event(state, "advanced", item=ident, status=stage, digest=current)


def stop(state, reason):
    if state["status"] == "completed":
        raise Denied("run already completed")
    state["status"] = "stopped"
    state["reason"] = reason
    for item in state["items"].values():
        if item["status"] == "implementing":
            item["status"] = "cancelled"
    event(state, "stopped", reason=reason)


def resume(state, authorization, minutes, ident=None):
    if state["status"] != "stopped" or running(state) or not authorization.strip():
        raise Denied("resume requires a stopped, quiescent run and renewed authorization")
    seconds = positive(minutes, "minutes") * 60
    previous = {}
    now = time.time()
    if ident:
        item = state["items"][ident]
        budget_blocked = (item["status"] == "blocked"
                          and item.get("reason") == "item time budget exhausted")
        if (item["status"] != "cancelled" and not budget_blocked
                or item["reworks"] >= state["max_reworks"]):
            raise Denied("only cancelled or time-budget-blocked, non-exhausted work may resume")
        check_slot(state, ident, item["worktree"])
        if changes(item) > state["source_line_limit"]:
            raise Denied("resumed work exceeds its source budget")
        stage = "implementing"
        if budget_blocked:
            phase = next((entry for entry in reversed(state["events"])
                          if entry.get("item") == ident
                          and entry["kind"] in ("advanced", "claimed", "rejected")), {})
            if phase.get("kind") == "advanced":
                stage = phase["status"]
            if stage not in STAGES[1:-1]:
                raise Denied("budget-blocked work has no resumable acceptance stage")
            if stage != "implementing":
                current = digest(item)
                if item.get("validated_digest") != current:
                    raise Denied("resumed code changed after validation; renew its acceptance contract")
                if stage in ("reviewed", "integrated", "pr-open"):
                    review = item.get("review")
                    if not review or review.get("digest") != current:
                        raise Denied("resumed code does not match its independent review")
        if ident not in state["batch_items"]:
            if len(state["batch_items"]) >= state["batch_size"]:
                raise Denied("resumed work must fit the original batch limit")
            state["batch_items"].append(ident)
        previous = {"item": ident, "previous_status": item["status"],
                    "previous_started_at": item["started_at"],
                    "previous_item_seconds": state["item_seconds"],
                    "retained_reworks": item["reworks"], "resumed_stage": stage}
        item["status"] = stage
        item["started_at"] = now
        item.pop("reason", None)
    state["deadline"] = now + seconds
    state["checkpoint_at"] = now
    state["status"] = "active"
    event(state, "resumed", authorization=authorization, **previous)


def terminate(process):
    # Called for the process group just started here. Never signal PIDs from a saved ledger.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            process.poll()
            return True
        until = time.monotonic() + 2
        while time.monotonic() < until:
            process.poll()
            if not process_exists(process.pid, group=True):
                return True
            time.sleep(0.05)
    return False


def settle_command(state, completion):
    token, ident, receipt = completion["token"], completion["item"], completion["receipt"]
    if any(r.get("token") == token for r in state["items"][ident]["receipts"]):
        return
    if running(state).get(ident, {}).get("token") != token:
        raise Denied("completion does not own the active command")
    if completion.get("group_unconfirmed"):
        stop(state, "command group termination unconfirmed")
        event(state, "unconfirmed", item=ident, token=token)
        return
    reserve(state, ident, None)
    item = state["items"][ident]
    item["receipts"].append(receipt)
    if receipt.get("after") is not None:
        item["last_digest"] = receipt["after"]
    event(state, "command", item=ident, **receipt)
    interruption = receipt["interrupted"]
    if interruption in ("run deadline", "credit budget", "scope violation"):
        stop(state, completion.get("reason") or interruption)
    elif interruption == "item deadline":
        item["status"] = "blocked"
        item["reason"] = "item time budget exhausted"
    elif item["status"] not in TERMINAL and (interruption or receipt["exit_code"] != 0 or
            (receipt["digest"] is None and not receipt.get("edit"))):
        reject(state, ident, interruption or "command failed or changed source", receipt["check"])


def reservation(state, ident):
    tasks = running(state)
    if ident is None and len(tasks) > 1:
        raise Denied("choose one active command with --item")
    return tasks.get(ident) if ident is not None else next(iter(tasks.values()), None)


def recover_command(state_path, ident=None):
    with locked(state_path, timeout=5) as state:
        active = reservation(state, ident)
        if not active:
            return
        journal = Path(state_path).resolve().parent / (active["token"] + ".complete.json")
        if not journal.is_file():
            raise Denied("no completed-command journal; confirm the owned command has stopped")
        completion = json.loads(journal.read_text())
        if completion.get("run_id") != state["run_id"]:
            raise Denied("completion belongs to another run")
        settle_command(state, completion)


def process_exists(pid, group=False):
    try:
        if group:
            os.killpg(pid, 0)
        else:
            os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def abandon_command(state, authorization, reason, ident=None):
    active = reservation(state, ident)
    if state["status"] != "stopped" or not active or not authorization.strip() or not reason.strip():
        raise Denied("abandon requires a stopped run and explicit authorization confirming owned work ceased")
    if active.get("pid") and process_exists(active["pid"], group=True):
        raise Denied("recorded command group still exists; confirm and stop it through the host first")
    if active.get("wrapper_pid") and process_exists(active["wrapper_pid"]):
        raise Denied("recorded command wrapper still exists")
    receipt = {"token": active["token"], "check": active["check"], "argv": [],
               "exit_code": 125, "digest": None, "stdout": None, "stderr": None,
               "interrupted": "wrapper lost; outcome unknown"}
    state["items"][active["item"]]["receipts"].append(receipt)
    reserve(state, active["item"], None)
    event(state, "command-abandoned", item=active["item"], authorization=authorization,
          reason=reason, **receipt)


def checkpoint(state, state_path, message):
    if not isinstance(message, str) or not message.strip():
        raise Denied("checkpoint needs a literal progress message and next delivery boundary")
    now = time.time()
    snapshot = {
        "run_id": state["run_id"], "at": now, "status": state["status"],
        "remaining_seconds": max(0, state["deadline"] - now),
        "active_items": sorted(running(state)),
        "message": message,
        "items": {ident: {"status": item["status"], "reworks": item["reworks"],
                          "executors": item["executors"], "commit": item.get("commit"),
                          "delivery": item.get("delivery"), "digest": item.get("validated_digest")}
                  for ident, item in state["items"].items()},
    }
    path = Path(state_path).resolve().parent / ("checkpoint-" + str(uuid.uuid4()) + ".json")
    with path.open("x") as stream:
        os.chmod(path, 0o600)
        json.dump(snapshot, stream, indent=2)
        stream.write("\n")
    state["checkpoint_at"] = now
    if (state["status"] == "active" and not running(state)
            and all(state["items"][i]["status"] in TERMINAL for i in state["batch_items"])):
        state["batch_items"] = []
    event(state, "checkpoint", artifact=str(path))
    return path


def run_command(state_path, ident, check, argv, timeout=300, edit=False):
    positive(timeout, "timeout")
    if not argv or any(not isinstance(x, str) or "\x00" in x for x in argv):
        raise Denied("provide a literal argv after --; no shell is invoked")
    token = str(uuid.uuid4())
    directory = Path(state_path).resolve().parent
    with locked(state_path, timeout=5) as state:
        gate(state, ident)
        item = state["items"][ident]
        if item["status"] not in STAGES[1:-1] or ident in running(state):
            raise Denied("a command needs an available active owner")
        check_slot(state, ident, item["worktree"])
        if edit and item["status"] != "implementing":
            raise Denied("edits require an active implementation claim")
        if edit:
            check = "edit"
        before = digest(item)
        cwd = item["worktree"]
        run_deadline = state["deadline"]
        item_deadline = item["started_at"] + state["item_seconds"]
        command_deadline = time.time() + timeout
        reserve(state, ident, {"token": token, "item": ident, "check": check,
                               "wrapper_pid": os.getpid(), "reserved_at": time.time()})
    output = directory / (token + ".stdout")
    error = directory / (token + ".stderr")
    interrupted = None
    group_unconfirmed = False
    code = 125
    try:
        with output.open("x") as stdout, error.open("x") as stderr:
            os.chmod(output, 0o600)
            os.chmod(error, 0o600)
            try:
                with locked(state_path, timeout=5) as state:
                    gate(state, ident)
                    if running(state).get(ident, {}).get("token") != token:
                        raise Denied("command ownership was withdrawn before launch")
                    process = subprocess.Popen(argv, cwd=cwd, stdout=stdout, stderr=stderr, start_new_session=True)
                    running(state)[ident]["pid"] = process.pid
            except Denied as exc:
                interrupted = str(exc)
                raise
            try:
                while process.poll() is None:
                    live = json.loads(Path(state_path).read_text())
                    credits_exhausted = (live["credit_limit"] is not None and (
                        live["credits_used"] is None or live["credits_used"] >= live["credit_limit"]))
                    now = time.time()
                    if live["status"] != "active":
                        interrupted = "stop requested"
                    elif credits_exhausted:
                        interrupted = "credit budget"
                    elif now >= run_deadline:
                        interrupted = "run deadline"
                    elif now >= item_deadline:
                        interrupted = "item deadline"
                    elif now >= command_deadline:
                        interrupted = "command timeout"
                    if interrupted:
                        break
                    time.sleep(0.05)
            finally:
                if interrupted or process.poll() is None or process_exists(process.pid, group=True):
                    interrupted = interrupted or "unfinished command group"
                    group_unconfirmed = not terminate(process)
            code = process.returncode if process.returncode is not None else 125
    finally:
        reason = None
        try:
            after = digest(item)
            if changes(item) > state["source_line_limit"]:
                raise Denied("source diff budget exceeded")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            after = None
            interrupted, reason = "scope violation", str(exc)
        receipt = {"token": token, "check": check, "argv": argv, "exit_code": code,
                   "digest": after if not edit and not interrupted and before == after else None,
                   "edit": edit, "before": before, "after": after,
                   "stdout": str(output), "stderr": str(error), "interrupted": interrupted}
        completion = {"run_id": state["run_id"], "token": token, "item": ident,
                      "group_unconfirmed": group_unconfirmed,
                      "receipt": receipt, "reason": reason}
        journal = directory / (token + ".complete.json")
        fd, temporary = tempfile.mkstemp(prefix=".completion-", dir=directory)
        try:
            with os.fdopen(fd, "w") as stream:
                json.dump(completion, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, journal)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        # Completion is durable before the ledger lock: a busy status writer
        # cannot lose the receipt or require hand-editing active_command.
        recover_command(state_path, ident)
    return code if not interrupted else 124


def render_report(state):
    """Render a deterministic Markdown checkpoint/closeout manifest from the ledger."""
    remaining = max(0, int(state["deadline"] - time.time()))
    items = state["items"]
    counts = {}
    for item in items.values():
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    summary = ", ".join(f"{k}: {counts[k]}" for k in sorted(counts))
    lines = [
        f"## Burn-Down Manifest (`{state['status']}`)",
        "",
        f"- **Run ID:** `{state['run_id']}` · **Delivery:** `{state.get('delivery', 'pr')}` · **Mode:** `{state.get('mode', 'bounded')}`",
        f"- **Repository:** `{state['repository']}` · **Baseline:** `{state['baseline']}`",
        f"- **Remaining budget:** `{remaining}s` · **Counts:** {summary}",
        "",
        "| ID | Readiness | Status | Tier | Executors | Review | Reworks | Delivery / Notes | Digest |",
        "|---|---|---|---|---|---|---:|---|---|",
    ]
    first = state.get("first_move")
    ordered = sorted(items, key=lambda k: (k != first, items[k]["priority"], k))
    landed, unresolved, amended = [], [], []
    for ident in ordered:
        item = items[ident]
        tier = (item.get("routing") or {}).get("tier", "—")
        executors = ", ".join(item.get("executors") or []) or "—"
        if item.get("review"):
            review = f"independent (`{item['review'].get('model', 'unknown')}`)"
        elif item.get("local_advisory"):
            review = f"advisory (`{item['local_advisory'].get('reviewer', 'unknown')}`)"
        else:
            review = "—"
        delivery = item.get("delivery") or {}
        if delivery.get("url"):
            outcome = f"{delivery.get('state', item['status'])} ({delivery['url']})"
        elif item.get("commit"):
            outcome = f"{item['status']} (`{item['commit'][:12]}`)"
        elif item.get("reason"):
            outcome = item["reason"].replace("|", "\\|").replace("\n", " ")
        else:
            outcome = "—"
        short_digest = f"`{item['validated_digest'][:12]}`" if item.get("validated_digest") else "—"
        lines.append(
            f"| {ident} | {item['readiness']} | {item['status']} | {tier} | {executors} "
            f"| {review} | {item.get('reworks', 0)} | {outcome} | {short_digest} |"
        )
        if item["status"] in ("local", "integrated", "pr-open", "merged"):
            landed.append(f"`{ident}` (`{item['commit'][:12]}`)" if item.get("commit") else f"`{ident}`")
        else:
            detail = f" — {item['reason']}" if item.get("reason") else ""
            unresolved.append(f"`{ident}` ({item['readiness']} / {item['status']}){detail}")
        for entry in item.get("scope_amendments") or []:
            amended.append(f"`{ident}` +{', '.join(entry['added'])} ({entry['reason']})")
    head = None
    try:
        head = git(state["repository"], "rev-parse", "HEAD")
    except (Denied, OSError, subprocess.SubprocessError):
        pass
    lines.extend(["", "### Follow-up `/lift-up` handoff", ""])
    lines.append(f"- **Current checkout HEAD:** `{head}`" if head else "- **Current checkout HEAD:** unavailable")
    lines.append("- **Landed IDs:** " + (", ".join(landed) if landed else "none"))
    lines.append("- **Remaining / unresolved:** " + ("; ".join(unresolved) if unresolved else "none"))
    if amended:
        lines.append("- **Audited scope amendments:** " + "; ".join(amended))
    lines.append("- **Out-of-scope observations:** *(owner: list any unrelated leads noted without editing)*")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "status", "report", "check", "claim", "reject", "advance", "rebase", "executor", "recover", "abandon",
                                         "amend-scope", "record-edit",
                                         "checkpoint", "finish", "stop", "resume", "credits", "run", "edit"])
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--item")
    parser.add_argument("--model")
    parser.add_argument("--worktree")
    parser.add_argument("--reason", default="")
    parser.add_argument("--authorization", default="")
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--item-minutes", type=float, default=30)
    parser.add_argument("--checkpoint-minutes", type=float, default=10)
    parser.add_argument("--batch-size", type=int, default=3)
    parser.add_argument("--max-writers", type=int, default=1)
    parser.add_argument("--max-reworks", type=int, default=2)
    parser.add_argument("--source-line-limit", type=int, default=800)
    parser.add_argument("--required-check", action="append")
    parser.add_argument("--approve-item", action="append")
    parser.add_argument("--delivery", choices=["pr", "local"], default="pr")
    parser.add_argument("--allow-unrelated-dirty", action="store_true")
    parser.add_argument("--add-path", action="append")
    parser.add_argument("--summary", default="")
    parser.add_argument("--mode", choices=["bounded", "unattended"], default="bounded")
    parser.add_argument("--capabilities", type=Path)
    parser.add_argument("--credit-limit", type=float)
    parser.add_argument("--used", type=float)
    parser.add_argument("--stage")
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--message", default="")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--check-name", default="acceptance")
    arguments = sys.argv[1:]
    split = arguments.index("--") if "--" in arguments else len(arguments)
    argv = arguments[split + 1:] if split < len(arguments) else []
    args = parser.parse_args(arguments[:split])
    try:
        if args.action == "init":
            capabilities = json.loads(args.capabilities.read_text()) if args.capabilities else None
            initialize(args.plan, args.state, args.authorization, args.minutes, args.item_minutes,
                       args.batch_size, args.max_reworks, args.source_line_limit, args.checkpoint_minutes,
                       args.required_check, args.mode, capabilities, args.credit_limit,
                       args.delivery, args.approve_item, args.max_writers, args.allow_unrelated_dirty)
        elif args.action in {"run", "edit"}:
            return run_command(args.state, args.item, args.check_name, argv, args.timeout, args.action == "edit")
        elif args.action == "report":
            state = json.loads(Path(args.state).read_text())
            if not isinstance(state, dict) or state.get("schema_version") != 1 or not isinstance(state.get("items"), dict):
                raise Denied("expected a v1 run ledger")
            print(render_report(state), end="")
            return 0
        elif args.action == "recover":
            recover_command(args.state, args.item)
        else:
            with locked(args.state, timeout=5) as state:
                refresh_limits(state)
                if args.action == "check":
                    gate(state, args.item)
                elif args.action == "claim":
                    claim(state, args.item, args.model or "", args.worktree or state["repository"])
                elif args.action == "reject":
                    if not args.reason:
                        raise Denied("rejection needs a concrete reason")
                    reject(state, args.item, args.reason, args.check_name)
                elif args.action == "advance":
                    advance(state, args.item, args.stage, json.loads(args.proof.read_text()) if args.proof else None)
                elif args.action == "executor":
                    gate(state, args.item)
                    item = state["items"][args.item]
                    if item["status"] != "implementing" or not args.model:
                        raise Denied("executor changes require an implementation state and actual model")
                    if args.model not in item["executors"]:
                        item["executors"].append(args.model)
                    event(state, "executor", item=args.item, model=args.model)
                elif args.action == "rebase":
                    gate(state)
                    item = state["items"][args.item]
                    if item["status"] != "planned" or not args.reason or not args.authorization or not args.proof:
                        raise Denied("rebase needs a planned item, fresh evidence, reason and owner authorization")
                    evidence = json.loads(args.proof.read_text())
                    candidate = {**item, "evidence": evidence}
                    raw_plan = Path(state["plan"]).read_bytes()
                    if state.get("plan_sha256") and state["plan_sha256"] != hashlib.sha256(raw_plan).hexdigest():
                        raise Denied("the original handoff changed")
                    plan = json.loads(raw_plan)
                    plan["items"] = [candidate if x["id"] == args.item else x for x in plan["items"]]
                    errors = validate(plan) + check_source(evidence, state["repository"])
                    if errors:
                        raise Denied("; ".join(errors))
                    old = item["evidence"]["source_sha256"]
                    item["evidence"] = evidence
                    event(state, "rebased", item=args.item, old_source=old,
                          new_source=evidence["source_sha256"], reason=args.reason,
                          authorization=args.authorization)
                elif args.action == "amend-scope":
                    amend_scope(state, args.item, args.add_path or [], args.reason, args.authorization)
                elif args.action == "record-edit":
                    record_edit(state, args.item, args.summary)
                elif args.action == "stop":
                    stop(state, args.reason or "user requested stop")
                elif args.action == "abandon":
                    abandon_command(state, args.authorization, args.reason, args.item)
                elif args.action == "resume":
                    resume(state, args.authorization, args.minutes, args.item)
                elif args.action == "credits":
                    if args.used is None or not math.isfinite(args.used) or args.used < (state["credits_used"] or 0):
                        raise Denied("usage must be real, finite and monotonic")
                    state["credits_used"] = args.used
                elif args.action == "checkpoint":
                    checkpoint(state, args.state, args.message)
                elif args.action == "finish":
                    gate(state, heartbeat=False)
                    target = "local" if state.get("delivery") == "local" else "merged"
                    approved = state.get("approved_items", [])
                    if not approved or running(state) or any(state["items"][k]["status"] != target for k in approved):
                        raise Denied("finish requires every approved item at the delivery target and no active commands")
                    state["status"] = "completed"
                    event(state, "finished", delivery=target)
                    checkpoint(state, args.state, args.message)
                print(json.dumps({"run_id": state["run_id"], "status": state["status"],
                                  "active_items": sorted(running(state)),
                                  "remaining_seconds": max(0, int(state["deadline"] - time.time())),
                                  "digests": {k: v["validated_digest"] for k, v in state["items"].items()
                                              if v.get("validated_digest") and v["status"] != "implementing"},
                                  "items": {k: v["status"] for k, v in state["items"].items()}}, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"denied": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
