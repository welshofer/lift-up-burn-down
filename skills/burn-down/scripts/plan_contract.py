#!/usr/bin/env python3
"""Validate the shared lift-up/burn-down handoff, without executing its commands."""

import argparse
import hashlib
import json
import re
from pathlib import Path

DIMENSIONS = {
    "Performance": "PERF", "Functionality": "FUNC", "Stability": "STAB",
    "Reliability": "REL", "Security": "SEC", "Usability": "USE",
    "Attractiveness / Sexiness": "ATTR",
}


def relative_path(value):
    return (isinstance(value, str) and bool(value) and not Path(value).is_absolute()
            and not any(part in {"..", ".git"} for part in Path(value).parts)
            and not any(char in value for char in "*?[]\\\n\r"))


def inside(root, name):
    if not relative_path(name):
        raise ValueError("expected an exact repository-relative path")
    resolved = (root / name).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("path resolves outside the repository")
    return resolved


def check_source(evidence, root):
    errors = []
    try:
        data = inside(Path(root), evidence["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != evidence["source_sha256"]:
            errors.append("source drift")
        lines = data.decode("utf-8").splitlines()
        start, end = evidence["start_line"], evidence["end_line"]
        if (type(start) is not int or type(end) is not int or start < 1 or end < start
                or end > len(lines) or "\n".join(lines[start - 1:end]) != evidence["quote"]):
            errors.append("quote does not resolve")
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
        errors.append("source evidence cannot be read: " + str(exc))
    return errors


def validate(plan, check_sources=False):
    errors = []
    if not isinstance(plan, dict):
        return ["plan must be an object"]
    if plan.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    repo = plan.get("repository", {})
    if not isinstance(repo, dict):
        return errors + ["repository must be an object"]
    root = repo.get("root")
    if not isinstance(root, str) or not Path(root).is_absolute():
        errors.append("repository.root must be absolute")
    if not re.fullmatch(r"[0-9a-f]{40,64}", str(repo.get("baseline", ""))):
        errors.append("repository.baseline must be a full commit ID")
    items = plan.get("items")
    if not isinstance(items, list):
        return errors + ["items must be an array"]
    if len(items) > 35:
        return errors + ["at most 35 selected items; keep further research outside the execution contract"]
    by_id = {}
    counts = dict.fromkeys(DIMENSIONS, 0)
    for item in items:
        if not isinstance(item, dict):
            errors.append("each item must be an object")
            continue
        ident = item.get("id", "")
        label = str(ident) or "(missing ID)"
        dimension = item.get("dimension")
        prefix = DIMENSIONS.get(dimension) if isinstance(dimension, str) else None
        if not prefix or not re.fullmatch(prefix + r"-[1-9][0-9]*", str(ident)):
            errors.append(f"{label}: ID must match its canonical dimension")
        else:
            counts[dimension] += 1
        if not isinstance(ident, str) or ident in by_id:
            errors.append(f"{label}: duplicate or invalid ID")
        else:
            by_id[ident] = item
        for field in ("title", "do", "why"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append(f"{label}: missing {field}")
        for field in ("effort", "impact"):
            if item.get(field) not in ("S", "M", "L"):
                errors.append(f"{label}: invalid {field}")
        if type(item.get("priority")) is not int or item["priority"] < 1:
            errors.append(f"{label}: priority must be a positive integer")
        if item.get("kind") not in ("defect", "enhancement", "research"):
            errors.append(f"{label}: invalid kind")
        readiness = item.get("readiness")
        if readiness not in ("ready", "needs-design", "deferred"):
            errors.append(f"{label}: invalid readiness")
        routing = item.get("routing")
        if "routing" in item and (
            not isinstance(routing, dict) or set(routing) != {"tier", "reason"}
            or routing.get("tier") not in ("frontier", "strong", "fast")
            or not isinstance(routing.get("reason"), str) or not routing["reason"].strip()
        ):
            errors.append(f"{label}: routing needs only a frontier/strong/fast tier and a nonempty reason")
        dependencies = item.get("depends_on")
        if not isinstance(dependencies, list) or not all(isinstance(x, str) for x in dependencies):
            errors.append(f"{label}: depends_on must be an array of IDs")
        resources = item.get("shared_resources", [])
        if not isinstance(resources, list) or any(not isinstance(x, str) or not x.strip() for x in resources):
            errors.append(f"{label}: shared_resources must be an array of nonempty names")
        evidence = item.get("evidence")
        if not isinstance(evidence, dict):
            errors.append(f"{label}: evidence must be an object")
            continue
        for field in ("path", "symbol", "quote", "claim"):
            if not isinstance(evidence.get(field), str) or not evidence[field].strip():
                errors.append(f"{label}: evidence.{field} is required")
        if not relative_path(evidence.get("path")):
            errors.append(f"{label}: evidence path is not repository-relative")
        start, end = evidence.get("start_line"), evidence.get("end_line")
        if type(start) is not int or type(end) is not int or start < 1 or end < start:
            errors.append(f"{label}: invalid evidence range")
        if not re.fullmatch(r"[0-9a-f]{64}", str(evidence.get("source_sha256", ""))):
            errors.append(f"{label}: evidence needs a source SHA-256")
        if "search" in evidence and evidence["search"] is not None:
            search = evidence["search"]
            if (not isinstance(search, dict) or type(search.get("exit_code")) is not int
                    or search.get("exit_code") not in (0, 1)
                    or not isinstance(search.get("argv"), list) or not search["argv"]
                    or not all(isinstance(x, str) for x in search["argv"])
                    or not isinstance(search.get("stdout"), str)
                    or not isinstance(search.get("stderr"), str)):
                errors.append(f"{label}: search evidence, when provided, needs exit/argv/stdout/stderr")
        if readiness == "ready":
            for field in ("write_scope", "preserve", "non_goals"):
                values = item.get(field)
                if not isinstance(values, list) or not values or not all(isinstance(x, str) and x.strip() for x in values):
                    errors.append(f"{label}: ready items need nonempty {field}")
            scope = item.get("write_scope")
            if isinstance(scope, list) and any(not relative_path(x) for x in scope):
                errors.append(f"{label}: write_scope must list exact relative files")
            cases = item.get("acceptance")
            if not isinstance(cases, list) or not cases:
                errors.append(f"{label}: ready items need acceptance cases")
            else:
                for case in cases:
                    if not isinstance(case, dict) or any(
                        not isinstance(case.get(x), str) or not case[x].strip()
                        for x in ("given", "when", "then", "verification", "negative_control")
                    ):
                        errors.append(f"{label}: acceptance needs given/when/then/verification/negative_control")
            if item.get("kind") == "research":
                errors.append(f"{label}: research is not implementation-ready")
            if item.get("effort") == "L" and not (
                isinstance(item.get("design_approval"), str) and item["design_approval"].strip()
            ):
                errors.append(f"{label}: L-effort work needs recorded design approval")
        elif not isinstance(item.get("reason"), str) or not item["reason"].strip():
            errors.append(f"{label}: non-ready items need a reason")
        if check_sources and isinstance(root, str) and Path(root).is_absolute():
            errors.extend(f"{label}: {error}" for error in check_source(evidence, root))
    for dimension, count in counts.items():
        if count > 5:
            errors.append(f"{dimension}: at most five selected items")
    for ident, item in by_id.items():
        deps = item.get("depends_on", [])
        if isinstance(deps, list):
            for dependency in deps:
                if isinstance(dependency, str) and (dependency not in by_id or dependency == ident):
                    errors.append(f"{ident}: unknown or self dependency {dependency}")
                elif (isinstance(dependency, str) and item.get("readiness") == "ready"
                      and by_id[dependency].get("readiness") != "ready"):
                    errors.append(f"{ident}: dependency {dependency} is not ready")
    visiting, visited = set(), set()

    def visit(ident):
        if ident in visiting:
            errors.append(f"{ident}: dependency cycle")
            return
        if ident in visited:
            return
        visiting.add(ident)
        deps = by_id[ident].get("depends_on", [])
        for dep in deps if isinstance(deps, list) else []:
            if isinstance(dep, str) and dep in by_id:
                visit(dep)
        visiting.remove(ident)
        visited.add(ident)

    for ident in by_id:
        visit(ident)
    first = plan.get("first_move")
    ready = [i for i in by_id.values() if i.get("readiness") == "ready"]
    if ready and (not isinstance(first, str) or first not in by_id
                  or by_id[first].get("readiness") != "ready" or by_id[first].get("depends_on")):
        errors.append("first_move must be a ready item without unresolved prerequisites")
    if not ready and first is not None:
        errors.append("first_move must be null when no item is ready")
    return errors


def check_markdown(plan, text):
    """Verify companion Markdown report mentions every selected ID, first_move, and has no orphan item headings."""
    if not isinstance(plan, dict):
        return []
    errors = []
    items = plan.get("items") or []
    ids = {item["id"] for item in items if isinstance(item, dict) and isinstance(item.get("id"), str)}
    for ident in sorted(ids):
        if not re.search(rf"(?<![A-Za-z0-9_-]){re.escape(ident)}(?![A-Za-z0-9_-])", text):
            errors.append(f"{ident}: missing from companion Markdown report")
    prefixes = "|".join(DIMENSIONS.values())
    heading_re = re.compile(rf"^#{{2,4}}\s+[*_`]*((?:{prefixes})-[1-9][0-9]*)(?![A-Za-z0-9_-])", re.MULTILINE)
    for found in sorted(set(heading_re.findall(text))):
        if found not in ids:
            errors.append(f"{found}: Markdown item heading missing from JSON plan")
    first = plan.get("first_move")
    if isinstance(first, str):
        section = re.search(r"^#{2,3}\s+First\s+move\b[^\n]*\n(.*?)(?=^#{1,3}\s|\Z)", text, re.MULTILINE | re.IGNORECASE | re.DOTALL)
        if section and not re.search(rf"(?<![A-Za-z0-9_-]){re.escape(first)}(?![A-Za-z0-9_-])", section.group(1)):
            errors.append(f"first_move ({first}) missing from Markdown First move section")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--check-sources", action="store_true")
    parser.add_argument("--markdown", type=Path, help="optional companion Markdown plan to check for ID/first_move parity")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text())
        errors = validate(plan, args.check_sources)
        if args.markdown is not None:
            errors.extend(check_markdown(plan, args.markdown.read_text()))
    except (OSError, ValueError) as exc:
        errors = [str(exc)]
    print(json.dumps({"valid": not errors, "errors": errors}, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
