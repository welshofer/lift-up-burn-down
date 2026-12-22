#!/usr/bin/env python3
"""Optional Copilot admission hook. Not installed automatically; not a sandbox."""

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from run_guard import Denied, gate

GUARD = Path(__file__).with_name("run_guard.py").resolve()
READ_TOOLS = {
    "view", "read", "read_file", "view_file", "view_file_outline", "view_code_item",
    "list_dir", "find_by_name", "glob", "rg", "grep", "grep_search", "search",
    "read_bash", "list_resources", "read_resource",
}
CONTROL_ACTIONS = {"init", "status", "report", "check", "claim", "reject", "advance", "amend-scope", "record-edit",
                   "checkpoint", "finish", "stop", "resume", "credits", "run", "edit", "rebase", "executor", "recover", "abandon"}


def control_command(payload, state_path):
    args = payload.get("toolArgs", {})
    if isinstance(args, str):
        args = json.loads(args)
    command = (args.get("command") or args.get("CommandLine")) if isinstance(args, dict) else None
    if not isinstance(command, str) or any(char in command for char in "$`;&|<>\n\r"):
        return False
    words = shlex.split(command)
    idx = 2 if len(words) > 1 and words[1] == "-B" else 1
    if len(words) < idx + 4 or not Path(words[0]).name.startswith("python"):
        return False
    if Path(words[idx]).resolve() != GUARD or words[idx + 1] not in CONTROL_ACTIONS:
        return False
    if words.count("--state") != 1:
        return False
    index = words.index("--state")
    return index + 1 < len(words) and Path(words[index + 1]).resolve() == state_path


def decide(payload, state_path):
    if not state_path:
        return {}
    path = Path(state_path).resolve()
    try:
        if not isinstance(payload, dict):
            raise Denied("malformed hook input")
        tool = str(payload.get("toolName", "")).split(".")[-1].lower()
        if tool in {"bash", "execute", "run_in_terminal", "run_command"} and control_command(payload, path):
            return {}  # Ordinary host permissions still apply; never preapprove.
        state = json.loads(path.read_text())
        if not isinstance(state, dict) or not isinstance(state.get("items"), dict):
            raise Denied("malformed bound ledger")
        if not all(isinstance(item, dict) for item in state["items"].values()):
            raise Denied("malformed bound item")
        gate(state)
        if tool not in READ_TOOLS:
            owners = [i for i, value in state["items"].items() if value["status"] == "implementing"]
            if len(owners) != 1:
                raise Denied("no sole implementation claim; use the run guard first")
            # Hook admission must remain fast; expensive Git scope checks run
            # before/after wrapped commands and at state transitions instead.
            gate(state, owners[0], check_scope=False)
        return {}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        return {"permissionDecision": "deny", "permissionDecisionReason": str(exc)}


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        payload = None
    print(json.dumps(decide(payload, os.environ.get("BURN_DOWN_STATE"))))
