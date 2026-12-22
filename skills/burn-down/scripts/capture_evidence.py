#!/usr/bin/env python3
"""Capture source and optional read-only grep evidence. This does not prove a behavior claim."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from plan_contract import inside


def capture(root, source, start, end, symbol, claim, pattern=None, search_paths=None):
    root = Path(root).resolve()
    path = inside(root, source)
    before = path.read_bytes()
    lines = before.decode("utf-8").splitlines()
    if start < 1 or end < start or end > len(lines):
        raise ValueError("source range does not resolve")
    if bool(pattern is not None) != bool(search_paths):
        raise ValueError("provide both --pattern and --search together, or omit both")
    search = None
    hashes = {}
    if pattern is not None:
        files = [str(inside(root, name)) for name in search_paths]
        if not files or any(not Path(name).is_file() for name in files):
            raise ValueError("search paths must be explicit files, not directories")
        hashes = {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in files}
        argv = ["grep", "-nEH", "--", pattern, *files]
        result = subprocess.run(argv, capture_output=True, text=True, timeout=10)
        if result.returncode not in (0, 1):
            raise ValueError(f"search failed ({result.returncode}): {result.stderr.strip()}")
        search = {"argv": argv, "exit_code": result.returncode,
                  "stdout": result.stdout, "stderr": result.stderr}
    if path.read_bytes() != before or any(
        hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest
        for name, digest in hashes.items()
    ):
        raise ValueError("source changed during evidence capture")
    evidence = {
        "path": source, "symbol": symbol, "claim": claim,
        "start_line": start, "end_line": end, "quote": "\n".join(lines[start - 1:end]),
        "source_sha256": hashlib.sha256(before).hexdigest(),
    }
    if search is not None:
        evidence["search"] = search
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--claim", required=True)
    parser.add_argument("--pattern")
    parser.add_argument("--search", action="append")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if output.is_relative_to(args.root.resolve()):
            raise ValueError("write evidence to the session/output directory outside the source tree")
        evidence = capture(args.root, args.source, args.start, args.end, args.symbol,
                           args.claim, args.pattern, args.search)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x") as stream:
            json.dump(evidence, stream, indent=2)
            stream.write("\n")
        summary = {"evidence": str(output)}
        if "search" in evidence:
            summary["search_exit"] = evidence["search"]["exit_code"]
        print(json.dumps(summary))
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired, UnicodeError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
