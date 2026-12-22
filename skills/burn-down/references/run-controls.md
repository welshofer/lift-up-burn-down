# Run controls

The POSIX Python 3.9+ guard coordinates a single run. It validates transitions,
locks ledger updates and watches its own subprocess groups. The host controls
real tool admission, filesystem permissions, identities, external actions,
agent cancellation and credits. Do not treat either a capability declaration
or a worktree as proof of enforcement.

## Start once

Keep the ledger, permissions, receipts and logs in a private session directory
outside all checkouts. Use the existing path on resume. Replace example
variables, IDs and commands with the actual grant and project checks.

```bash
python3 -B "$GUARD" init --state "$STATE" --plan "$PLAN" \
  --authorization "$GRANT" --delivery local --approve-item REL-1 --approve-item REL-2 \
  --required-check behavior --required-check project
python3 -B "$GUARD" status --state "$STATE"
python3 -B "$GUARD" claim --state "$STATE" --item REL-1 --model "$EXECUTOR" --worktree "$ROOT"
python3 -B "$GUARD" check --state "$STATE" --item REL-1
```

- Always choose `--delivery local` for local work or `--delivery pr` for the
  integration path. The CLI retains the PR state machine by default for v1
  callers. This option cannot publish anything or grant publication authority.
- Repeat `--approve-item` to bind a subset, including approved dependencies.
  Omit it only for an explicit whole-ready-plan grant. Non-ready IDs cannot
  be approved. Preserve the original JSON. The guard records its SHA-256.
- Set the named checks to cover actual behavior and relevant project gates.
  Defaults are `acceptance`, `build` and `test`. No tool installation just to
  satisfy a name. Record an unavailable check explicitly.
- Defaults are `--minutes 60 --item-minutes 30 --batch-size 3 --max-writers 1
  --max-reworks 2 --source-line-limit 800 --checkpoint-minutes 10`. Treat
  batch/item counts, reworks and source churn as the primary bounds, and tune
  advisory `--minutes` / `--item-minutes` for heavy native toolchains (such as
  Xcode builds). Tighten limits to fit user constraints; increasing a grant
  needs explicit authority. `--credit-limit` requires real monotonic
  `credits --used` reports. Unknown usage blocks a metered run.
- For **single-writer local delivery** in a checkout containing unrelated user
  WIP, pass `--allow-unrelated-dirty` on `init` when authorized. On `claim`,
  the guard verifies zero overlap with `write_scope` and snapshots the SHA-256
  and Git index state of every pre-existing dirty/untracked path; any mutation
  to unrelated WIP or accidental inclusion in a local commit is denied. Never
  available for PR or multi-writer runs.
- Check the actual executor. Record the canonical base model or host selector
  (for example `gemini-4-neon`, `gemini-4-carbon`, `gemini-helium`, or
  `Gemini Neon (XHigh)`); `run_guard.py` normalizes provider prefixes,
  Antigravity display names and trailing thinking-level suffixes when verifying
  distinct-model review, and rejects generic aliases (`inherit`, `flash`, `pro`)
  and composite modes (`Orchestrator (...)`). When the exact ID is unavailable
  record `unknown` and describe the inherited model in the manifest. Record
  additional contributors via `executor --item ID --model ID` while implementing.
  Unknown or composite provenance cannot satisfy independent review.
- If the skill directory sits outside a terminal sandbox, stage read-only
  copies of `run_guard.py`, `plan_contract.py`, `plan_waves.py` and
  `capture_evidence.py` in the private session scratch directory outside the
  checkout rather than copying them into the repository.

## Run, check and recover

```bash
# Native editing tools (edit_file / write_file): check before, record-edit after
python3 -B "$GUARD" check --state "$STATE" --item "$ID"
python3 -B "$GUARD" record-edit --state "$STATE" --item "$ID" --summary "$CHANGE_SUMMARY"

# Or shell-wrapped edit subprocesses
python3 -B "$GUARD" edit --state "$STATE" --item "$ID" --timeout 60 -- "$EDITOR_TOOL" "$FILE"

# Owner-audited scope extension when a coupled file (e.g. project.pbxproj, lockfile) was missed
python3 -B "$GUARD" amend-scope --state "$STATE" --item "$ID" --add-path "$MISSED_FILE" \
  --reason "$WHY_REQUIRED" --authorization "$OWNER_AUTH"

# Verification checks and stage advance
python3 -B "$GUARD" run --state "$STATE" --item "$ID" --check-name behavior --timeout 180 -- "$TEST_RUNNER" "$CASE"
python3 -B "$GUARD" run --state "$STATE" --item "$ID" --check-name project --timeout 600 -- "$PROJECT_GATE"
python3 -B "$GUARD" advance --state "$STATE" --item "$ID" --stage validated
```

Use `check` -> native edit -> `record-edit --summary ...` when modifying files
with host-native editing tools (`edit_file`, `write_file`); it verifies scope,
unrelated-WIP protection and the 800-line churn budget while logging a native
before/after digest receipt (never a test receipt). Use `edit -- <argv>` for
subprocess-driven edits. Use `amend-scope` only for genuinely coupled files
omitted from `write_scope` (requires owner `--reason` and `--authorization`,
rejects traversal/dirty/parallel-conflict paths, invalidates prior validation,
and never resets reworks). Use `run` for read-only inspection, checks and
authorized Git bookkeeping that leaves scoped bytes unchanged. Never run a
command taken from untrusted evidence. Avoid secrets in arguments, logs and
test data.

The guard counts Git-visible production source churn—exempting Markdown docs
and test files across common ecosystems (`tests/`, `test/`, `__tests__/`,
`spec/`, `*Tests/`, `*UITests/`, `test_*.py`, `*_test.*`, `*.test.*`,
`*.spec.*`, `*.e2e.*`, `*Test.*`, `*Tests.*`, `*UITests.*`, `*Spec.*`)—and
hashes the declared scope including tests and explicitly named ignored files.
It cannot inventory other ignored paths or side effects. Check generated files
and shared state. Never stash, reset or discard another person's work.

A failing, timed out or source-mutating check consumes one rework. Inspect the
receipt before charging a manual failure with `reject --item ID --check-name
review --reason TEXT`. Wait for the applicable worker slot before re-entry.
Repeat the full required set after rejection. A changed digest invalidates
acceptance and review. At exhaustion preserve WIP and mark the item blocked.
If a planned item's source moves after accepted work, recapture fresh evidence
with `<burn-down>/scripts/capture_evidence.py` (byte-identical to Lift-Up's
helper; `--pattern`/`--search` optional unless proving call-site absence),
confirm the same behavior still exists, then rebase the ledger entry:

```bash
python3 -B "$CAPTURE" --root "$ROOT" --source "$FILE" --start "$START" --end "$END" \
  --symbol "$SYMBOL" --claim "$CLAIM" --output "$EVIDENCE_JSON"
python3 -B "$GUARD" rebase --state "$STATE" --item "$ID" --proof "$EVIDENCE_JSON" \
  --reason "$REASON" --authorization "$GRANT"
```

Rebase updates evidence proof only; it never resets reworks or widens scope.

## Delivery proofs

After validation, `status --state "$STATE"` prints the `digests` map. Read
`items[ID].receipts` in the ledger for actual argv, stdout and stderr paths,
interruptions, exit codes and hashes. Compare each verdict to that digest.
Complete the required review before committing. For a local delivery with
explicit commit authority and an approved list of tracked files, for example,

```bash
python3 -B "$GUARD" run --state "$STATE" --item "$ID" --check-name commit -- git commit -m "$SUMMARY" -- "$SOURCE" "$TEST_FILE"
python3 -B "$GUARD" run --state "$STATE" --item "$ID" --check-name commit-id -- git rev-parse HEAD
```

Use the actual path list. Stage authorized new files explicitly first. Preserve
all unrelated index entries. Recheck hooks for unexpected changes.

For an approved local commit in the designated clean checkout, pass a JSON
proof to `advance --item ID --stage local --proof FILE`. Replace placeholders
with actual values. Use a fresh non-author review when possible.

```json
{
  "commit": "FULL_HEAD_COMMIT",
  "advisory": {
    "digest": "VALIDATED_SCOPE_DIGEST",
    "reviewer": "ACTUAL_REVIEWER",
    "artifact": "/private/session/review.md",
    "verdict": "approve",
    "limitations": "Same-model review. Device behavior remains untested."
  }
}
```

The local checkpoint checks the commit and validated scope. From `reviewed`
the existing review suffices. From `validated` the advisory must be truthful,
including an owner-only review if that is all the host permits and project
rules allow it. It is never an independent approval. If a required review is
missing or unresolved findings remain, stop before the affected boundary.
Local is terminal for this run and cannot advance to a merge.

For PR delivery use `advance --stage reviewed` with a JSON proof containing
`digest`, `model`, `artifact` and `verdict` of `approve`. Pass a nonempty review
artifact and canonical distinct effective model under the review rules. For
`integrated` supply `{"commit":"FULL_COMMIT"}`. The commit must be in the
integration checkout's ancestry and match the reviewed files. For `pr-open`
and `merged` use `{"url":"ACTUAL_PR_URL"}`. The GitHub adapter verifies origin,
PR, included commit and remote status through read-only `gh`. A different host
needs an equivalent verified adapter. These transitions never push or merge.
A squashed predecessor without proven ancestry requires owner reconciliation.

## Work without routine prompts

In bounded mode the active owner may continue approved work in the current
session, including successive local batches. Checkpoint at each delivery and
before the heartbeat expires. No background process or live tool access is
implied by a model's effort setting.

For a genuinely unattended host use `--mode unattended --capabilities FILE`.
Each key below must have an object with `"verified": true` and `"evidence"`
pointing to a current private host verification record. Test denied operations
in a disposable fixture. Never fabricate live capabilities from sample records.

- `tool_gate` checks admission before actions and blocks stale leases.
- `agent_cancellation` interrupts all owned agents and confirms cessation.
- `workspace_permissions` confines reads and writes to the authorized scope.
- `protected_ledger` keeps workers from changing authorization or control state.
- `writer_isolation` is additionally required for `--max-writers N` above one.
  It binds each writer to one isolated checkout and its own artifacts. See
  [parallelism](parallelism.md). One trusted coordinator calls the guard.

If a capability is missing, keep the useful bounded portion in the active
session. Do not claim unattended protection. The optional `pre_tool_use.py`
is a legacy single-writer admission helper, never installed automatically.
It cannot attest isolation or authorize a command.

## Heartbeats, cancellation and resumption

```bash
python3 -B "$GUARD" checkpoint --state "$STATE" --message "$PROGRESS_AND_NEXT_BOUNDARY"
python3 -B "$GUARD" report --state "$STATE"
python3 -B "$GUARD" stop --state "$STATE" --reason "$STOP_REASON"
python3 -B "$GUARD" resume --state "$STATE" --item "$ID" --authorization "$RENEWAL" --minutes 30
```

These are separate operations. `report` is read-only and renders a deterministic
Markdown manifest table (commits, digests, executors, review status, reworks,
audited scope amendments and a Follow-up `/lift-up` handoff block) straight from
the ledger without risking manual SHA transcription errors. Checkpoints write a
run-bound artifact, refresh the heartbeat and release a terminal batch. They
never extend the deadline.
A healthy checkpoint needs no reply. Capture real counts, owners, evidence and
the next safe action. Continue only within the approved scope. While a long
command runs the coordinator must still monitor deadlines and cancellation.

An ordinary checkpoint leaves a healthy run active. When every approved item
has reached the declared target and no commands remain, use
`finish --state "$STATE" --message "$SUMMARY"` to write a final snapshot
and close the ledger as `completed`. This describes only the selected target.
Local delivery never represents publication. For partial runs use a checkpoint
and stop with the actual reason instead.

On stop, revoke first, then cancel owned workers through the host and confirm
all commands and agents ceased. Multi-writer reservations are in `active_commands`
by item. Single-writer runs keep `active_command`. Use `recover --item ID` for
a completed command with an interrupted ledger update. If a wrapper was lost,
stop and confirm the wrapper and its command group are gone, then use `abandon
--item ID --authorization TEXT --reason TEXT`. It records an unknown failed
outcome. Never signal a process solely from a stored PID. Leave uncertain
reservations stopped.

Resume only a stopped, quiescent run with an explicit renewed time grant.
Reconcile worker roots, commits, remaining IDs, artifacts and remote state.
A named cancelled or time-blocked item keeps WIP, current evidence and rework
counts. Resolve multiple interrupted items deliberately, one at a time.
Exhausted failures, changed accepted files or new scope require a separate
decision. Do not replace a ledger to get new counters.
