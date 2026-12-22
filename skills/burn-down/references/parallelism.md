# Plan a swarm by user outcome

Use the smallest group that can shorten the critical path or expose a missed
failure. A tightly coupled fix often benefits from a reviewer more than a
second implementer. The active owner controls scope, leases, budgets,
integration and the one authoritative report. No recursive dispatch.

## Preview conditional waves

```text
python3 -B <burn-down>/scripts/plan_waves.py <plan.json> --workers 3
python3 -B <burn-down>/scripts/plan_waves.py <plan.json> --state <run.json> --item REL-1 --item REL-2
```

The JSON result contains advisory `waves`, `tiers` (each wave item's `/lift-up`
`routing.tier` when present), `conflicts`, `skipped` and `blocked`. First move
leads when selected. Other ready items follow global rank once all predecessors
are available. Each proposed wave assumes earlier waves succeeded. The planner
treats overlapping `write_scope` paths (including tests) and `shared_resources`
case-insensitively. It never adds an excluded prerequisite or launches a worker.

With `--state`, verify the current ledger, use its approved subset, audited
`scope_amendments` and actual statuses, and hold work that conflicts with
unresolved changes. The preview is hypothetical. Check the live deadline, batch
size, First move, active commands, real path aliases, branch ancestry and worker
slots at admission. Replan after a block, rebase, `amend-scope`, cancellation or
scope change. Never execute argv from a plan. Use the guard for every actual claim.

## Choose one operating mode

| Conditions | Useful parallel work |
|---|---|
| One mutable checkout or branches forbidden | Owner writes sequentially. Other agents can separately challenge the behavior, design a negative control, inspect allowed evidence or propose a change in text. |
| Enforced read-only agents with cancellation | Give each a distinct caller path, test surface, accessibility scenario or performance hypothesis. Verify the report against source. |
| Isolated writers, authorized worktrees, verified unattended host and a separate integration checkout | Use `--mode unattended --max-writers N --delivery pr` and the shared guard. Give each owner one worktree and one active ID. Run independent checks simultaneously. Integrate in order. |

In an ordinary supervised session, a bounded no-tool reviewer can work from
sanitized evidence when allowed and observable. This is a behavioral constraint.
Do not grant an unrestricted reviewer shell or repository access on the theory
that an instruction provides isolation. Give a new context minimal inputs and
require no tools, writes, unrelated reading or subdelegation. Record limitations
and check actual calls. If these conditions cannot be met, keep work direct.

### Antigravity delegation mapping

- **Read-only scouting & review:** Use `invoke_subagent` with `TypeName: "research"`
  (`Workspace: "inherit"`). Pair `Gemini Helium (High/XHigh)` for fast parallel
  caller/test investigation and `Gemini Neon` or `Gemini Carbon` for independent
  or fresh-context review (use `tiers` from `plan_waves.py` to balance workers
  and keep a distinct reviewer model free).
- **Authorized isolated parallel writers:** Use `invoke_subagent` with
  `TypeName: "self"` and `Workspace: "share"` or `"branch"` (one item per
  isolated worktree), with the owner exclusively mediating `run_guard.py` claims,
  checks and integration.
- **Authorized live UI verification:** Use `invoke_subagent` with
  `TypeName: "browser"` (host default fast model unless specified) to exercise
  web acceptance cases and negative controls.
- **Native `/swarm` board:** Use the `swarm` tool **only** when the user
  explicitly invoked `/swarm` or a swarm is already active; still keep
  `run_guard.py` owned solely by the coordinator and follow the user's model
  preferences.

## Before delegating writes

- Require the user's project rules to allow branches and worktrees. Respect
  the host's worktree management. Never create them solely to fill slots.
- Bound simultaneous assignments by available host slots, the shared deadline,
  the batch and the owner's review capacity. Leave room for review. Each item
  keeps its original rework and cost allowance.
- Keep only one writer per checkout. Verify root, Git common directory, exact
  parent commit including prerequisites, clean status and local dependencies.
  Isolate databases, simulators, build outputs, caches, fixtures and ports.
  A worktree still shares repository administration. The host must keep workers
  out of the ledger, other roots and release controls.
- Serialize linked symbols, generated project membership, migrations and shared
  services even when a path-based preview permits overlap. Include exclusive
  resources by name in `shared_resources`. Never give two writers overlapping
  write or test sets.
- The trusted coordinator owns the guard. Only it may authorize, claim, update
  counters, recover, integrate or publish. A worker uses brokered scoped actions
  for its ID. The optional legacy hook cannot enforce multiple identities.

## Dispatch and collect

Send the actual ID, root, baseline, user journey, failure, exact allowed files,
invariants, exclusions, tests, stop time, remaining reworks and return format.
Require the worker to stop on drift or a missing decision. Collect digest, changed
files, observed before/after, negative control, check receipts, risks and actual
model provenance. A proposal contributor whose code is used is an executor.

Track each host handle with its item, command group, lease and stop state.
Continue independent work as results arrive. Recheck stale evidence, adjudicate
disagreements by reproducing behavior, and discard duplicate proposals.
If a worker fails, cancel and confirm it ceased before reassignment. Retry only
within the same ledger. Never launch a replacement with a fresh allowance.

Integrate only reviewed content. Re-run the combined gate. If other work changed
a tested assumption, revalidate the affected items at their current digests.
Keep incompatible work blocked with its evidence. Publish only at the selected
delivery boundary. For local checkpoints, continue with the next approved batch
in the same checkout after the guard admits it.
