#!/usr/bin/env python3
"""Preview conditional implementation waves. Never grants approval or starts work."""

import argparse
import hashlib
import json
import sys
import unicodedata
from itertools import combinations
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
from plan_contract import relative_path, validate


# Integrated work satisfies prerequisites. An unresolved owner may still hold WIP.
INTEGRATED = {"integrated", "pr-open", "merged", "local"}
UNRESOLVED = {"implementing", "validated", "reviewed", "blocked", "cancelled"}


def valid_amended_scope(original, record):
    recorded = record.get("write_scope")
    if recorded == original:
        return True
    if not isinstance(original, list) or not isinstance(recorded, list):
        return False
    amendments = record.get("scope_amendments")
    if not isinstance(amendments, list) or not amendments:
        return False
    expected = list(original)
    for entry in amendments:
        if (not isinstance(entry, dict)
                or not isinstance(entry.get("reason"), str) or not entry["reason"].strip()
                or not isinstance(entry.get("authorization"), str) or not entry["authorization"].strip()
                or not isinstance(entry.get("added"), list) or not entry["added"]
                or any(not relative_path(p) for p in entry["added"])):
            return False
        for path in entry["added"]:
            if path not in expected:
                expected.append(path)
    return recorded == expected


def read_statuses(path, plan_bytes, plan, ledger):
    items = {item["id"]: item for item in plan["items"]}
    ready = {key for key, item in items.items() if item["readiness"] == "ready"}
    if ledger is None:
        return ({key: "planned" if key in ready else "deferred" for key in items},
                {key: list(item.get("write_scope", [])) for key, item in items.items()})

    if not isinstance(ledger, dict) or ledger.get("schema_version") != 1 or ledger.get("status") != "active":
        raise ValueError("expected an active v1 ledger")
    legacy = not {"approved_items", "delivery", "plan_sha256"}.intersection(ledger)
    if (ledger.get("plan") != str(path.resolve())
            or ledger.get("repository") != str(Path(plan["repository"]["root"]).resolve())
            or not isinstance(ledger.get("items"), dict) or ledger["items"].keys() != items.keys()
            or (not legacy and ledger.get("plan_sha256") != hashlib.sha256(plan_bytes).hexdigest())):
        raise ValueError("ledger does not match the plan")
    selection = sorted(ready) if legacy else ledger["approved_items"]
    approved = set(selection)
    if (not isinstance(selection, list) or not approved or len(approved) != len(selection)
            or not approved <= ready or any(set(items[k]["depends_on"]) - approved for k in approved)):
        raise ValueError("invalid ledger item selection")
    first = plan.get("first_move")
    delivery = "pr" if legacy else ledger["delivery"]
    if ledger["first_move"] != (first if first in approved else None) or delivery not in ("pr", "local"):
        raise ValueError("inconsistent first move or delivery mode")

    complete = {"local"} if delivery == "local" else INTEGRATED - {"local"}
    allowed = complete | UNRESOLVED | {"planned", "deferred"}
    statuses, scopes = {}, {}
    for key, item in items.items():
        record = ledger["items"][key]
        # Original ledgers lack a plan hash. Evidence, failure reasons and audited
        # scope_amendments may legitimately change after rebase, rejection or amend-scope.
        if (not isinstance(record, dict)
                or not valid_amended_scope(item.get("write_scope"), record)
                or any(
                    record.get(field) != item.get(field)
                    for field in (set(item) | {"shared_resources"}) - {"evidence", "reason", "write_scope"}
                )):
            raise ValueError(f"ledger contract differs for {key}")
        status = record["status"]
        if status not in allowed or (key not in approved and status != "deferred"):
            raise ValueError(f"inconsistent ledger status for {key}")
        statuses[key] = status
        scopes[key] = list(record.get("write_scope", []))
    return statuses, scopes


def folded(name):
    return unicodedata.normalize("NFC", name.casefold())


def preview(plan, statuses, selection, workers, scopes=None):
    items = {item["id"]: item for item in plan["items"]}
    if workers < 1:
        raise ValueError("workers must be positive")
    if selection and set(selection) - items.keys():
        raise ValueError("unknown item IDs: " + ", ".join(sorted(set(selection) - items.keys())))

    skipped, blocked = {}, {}
    pending = []
    for key in sorted(items, key=lambda k: (k != plan.get("first_move"), items[k]["priority"], k)):
        if items[key]["readiness"] != "ready":
            skipped[key] = items[key]["readiness"]
        elif statuses[key] != "planned":
            skipped[key] = statuses[key]
        elif selection and key not in selection:
            skipped[key] = "outside selection"
        else:
            pending.append(key)

    done = {key for key, status in statuses.items() if status in INTEGRATED}
    busy = {key for key, status in statuses.items() if status in UNRESOLVED}
    participants = pending + sorted(busy)
    effective_scopes = scopes if scopes is not None else {k: items[k]["write_scope"] for k in participants}
    paths = {k: {folded(Path(p).as_posix()) for p in effective_scopes[k]} for k in participants}
    resources = {k: {folded(r.strip()) for r in items[k].get("shared_resources", [])} for k in participants}
    conflicts, neighbors = [], {k: set() for k in participants}
    for a, b in combinations(participants, 2):
        overlap = paths[a] & paths[b]
        shared = resources[a] & resources[b]
        if overlap or shared:
            conflicts.append({"items": [a, b], "paths": sorted(overlap), "shared_resources": sorted(shared)})
            neighbors[a].add(b)
            neighbors[b].add(a)

    waves = []
    while pending:
        wave = []
        for key in pending:
            if (set(items[key]["depends_on"]) <= done and neighbors[key].isdisjoint(busy)
                    and neighbors[key].isdisjoint(wave)):
                wave.append(key)
                if len(wave) == workers:
                    break
        if not wave:
            for key in pending:
                owners = neighbors[key] & busy
                missing = set(items[key]["depends_on"]) - done
                blocked[key] = ("conflict with " + ", ".join(sorted(owners)) if owners
                                else "unresolved dependencies: " + ", ".join(sorted(missing)))
            break
        waves.append(wave)
        done.update(wave)
        pending = [key for key in pending if key not in done]

    tiers = {
        key: items[key]["routing"]["tier"]
        for wave in waves
        for key in wave
        if isinstance(items[key].get("routing"), dict) and "tier" in items[key]["routing"]
    }
    return {"advisory": True, "assumes": "Earlier waves integrate successfully.",
            "workers": workers, "waves": waves, "tiers": tiers,
            "skipped": skipped, "blocked": blocked, "conflicts": conflicts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--state", type=Path, help="active run_guard ledger to read")
    parser.add_argument("--item", action="append", help="limit to an ID, repeat for more IDs")
    parser.add_argument("--workers", type=int, default=3, help="maximum width per wave (default 3)")
    args = parser.parse_args()
    try:
        data = args.plan.read_bytes()
        plan = json.loads(data)
        errors = validate(plan)
        if errors:
            raise ValueError("; ".join(errors))
        ledger = json.loads(args.state.read_bytes()) if args.state else None
        if args.state and not isinstance(ledger, dict):
            raise ValueError("expected a ledger")
        statuses, scopes = read_statuses(args.plan, data, plan, ledger)
        width = (ledger or {}).get("max_writers", args.workers)
        if type(width) is not int or width < 1:
            raise ValueError("invalid writer limit")
        result = preview(plan, statuses, args.item, min(width, args.workers), scopes=scopes)
        first = ledger.get("first_move") if ledger else None
        if first and statuses[first] == "planned" and args.item and first not in args.item:
            for wave in result["waves"]:
                for key in wave:
                    result["blocked"][key] = "first move pending: " + first
            result["waves"] = []
            result["tiers"] = {}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
