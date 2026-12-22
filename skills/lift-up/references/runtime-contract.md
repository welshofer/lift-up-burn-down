# Runtime and ownership

The active owner sets scope, holds the clock, verifies evidence, ranks items and
alone writes artifacts. Use [model routing](models.md) for the current
catalog, host limits, fallback and provenance. Keep user settings. Never create
a probe task, nested orchestrator, API client or recurring job for this survey.

## Match the work to the host

Check actual read, artifact-write, agent, stop and time controls. Record the
capabilities used and which limits are advisory. Prompts and frontmatter cannot
enforce permissions. Follow stricter project, host and user restrictions.

| Available conditions | Useful work |
|---|---|
| Small or tightly coupled scope, no delegation, or no way to stop workers | Work directly. Use parallel owner reads for independent evidence where supported. |
| Supervised shared workspace with cancellable agents | Send a bounded excerpt for a **no-tool review**. Ask for counterevidence, a missing recovery state or a sharper acceptance test. Forbid all tool calls, source access, writes and subdelegation. |
| Cancellable workers with enforced read-only access to permitted sources | Delegate independent repository reads. Restrict tools to the agreed files and read/search operations. Return leads in messages. Keep outputs, state and credentials out of worker reach. |

With shared tools, a no-tool instruction is a behavioral limit. Use it only
where allowed, with permitted, sanitized context and observable calls. Prefer
a fresh context when the parent transcript contains unrelated data. Stop an
out-of-scope worker, check for side effects and disclose any uncertainty.
If safe review or actual read isolation is unavailable, keep that work direct.
A separate prompt, agent name or Git worktree alone provides no isolation.

## Divide by user outcome

Prefer independent journeys or subsystems over one worker per lens. The owner
can trace the common entry point while a reader follows interrupted imports
and another follows search and retrieval. Share a common baseline and put any
overlap under one owner. Send a targeted challenge only when it can change a
decision. Avoid duplicate full surveys.

Default to at most **three concurrent assistants** across all roles. Use the
smallest of that allowance, available slots after other work, independent
questions, and results the owner can check before closeout. Recalculate on
completion or delay. Use fewer or none when coordination costs exceed the
benefit. A larger user-approved budget still respects host limits.

On Antigravity/Gemini hosts, pair a strong owner (`Gemini Neon (High/XHigh)`
for interactive latency or `Gemini Carbon (High)` for deepest cross-system
audits) with up to three read-only `research` subagents running
`Gemini Helium (High)` (or `Gemini Helium (XHigh)` for dense multi-file bug
hunting) on disjoint journeys—preferring Helium over legacy Hydrogen for its
fewer repeat reads and faster synthesis. Reserve `invoke_subagent` (`research`,
`inherit` workspace) for normal read-only delegation; use the native `swarm`
board only when the user explicitly requests `/swarm`. If skill scripts reside
outside a terminal sandbox, stage read-only copies of `capture_evidence.py` and
`plan_contract.py` in the private session scratch directory outside the checkout
rather than copying them into the repository. Once the draft JSON validates,
the owner may optionally run `/burn-down`'s read-only `plan_waves.py` on it to
summarize parallel wave lanes in the report.

Each assignment needs a single question, baseline, relevant user goal and
constraints, disjoint scope or supplied excerpts, permitted actions, a return
deadline and an explicit stop. Request a short response with these elements.

- Trace the triggering state, action and observed result. Cite file, symbol and
  lines or supplied excerpt. Identify what would disprove the claim.
- Give the user consequence or opportunity, a proposed success check, a
  preservation risk, uncertainties and areas skipped. Return no finding when
  appropriate. Do not assign final IDs, readiness or rank.
- Stop on scope conflict, unsafe access, deadline or cancellation. No recursive
  dispatch, output files, implementation or independent retries.

Track assignment, worker, routing, deadline and disposition. Continue useful
independent work while waiting. At return, inspect the actual call path and the
strongest alternative explanation. Resolve disagreements from sources, never by
vote. Merge related leads under one primary lens. Recheck or drop late, stale
or unverified leads and record any lost coverage. A failed dispatch consumes
the same budget. Fall back to owner work where useful.

## Clock, unattended operation and recovery

Use a single budget across agents, retries and resumes. Bound progress primarily
by agreed journeys, assistant slots and the per-lens cap, paired with an advisory
20-minute ceiling including closeout (adjust when auditing huge repos or slow
tool surfaces). Check elapsed time at phase boundaries, before dispatch and at
the 10-minute checkpoint. For shorter runs checkpoint near halfway. Reserve the
final portion for verification, writing and validation. Stop taking new leads
early enough to finish. Never claim a hard limit from instructions.

During supervised work use the host's available controls, disclose advisory
timing and continue without routine confirmation. For a request to work without
interaction, resolve ordinary choices from the goal and repository. State
assumptions. Skip decisions requiring new authority or product direction and
continue independent work. Never infer consent from silence.

A run left unattended needs enforceable source and output permissions, a host
deadline and stop path covering commands and any agents, and durable private
checkpoint storage. Use only modes the host can actually control. Without these
controls, do the bounded work in the current session, explain the limits, and
leave no autonomous tasks running. Do not promise background continuation.

- **Checkpoint.** For unattended work save initial state before dispatch. At
  checkpoints update a private session note with baseline, dirty state, scope,
  start/deadline, remaining budget, active workers, coverage, verified leads,
  evidence locations and next safe action. Keep it separate from plan filenames.
  Send a brief update if the session supports one. Healthy checkpoints continue.
- **Planned closeout.** Stop dispatch, interrupt unfinished work and verify status.
  Before expiry, publish just the validated subset if possible. Mark coverage
  partial in Markdown and state the reason. If validation cannot finish, keep
  clearly named drafts outside the plan naming pattern and report no handoff.
- **Stop now.** On user stop, withdrawn scope or actual expiry, end survey work
  immediately. Cancel owned workers and commands through real host controls.
  Confirm termination or report unknown status. Queuing a message is insufficient
  evidence of cancellation. Preserve existing artifacts. Report
  actual state and outstanding gaps without starting new work.
- **Resume.** Only on an active grant. Reconcile live tasks, source root,
  baseline, local changes, evidence hashes and elapsed time against the note.
  Recheck affected leads or mark gaps. Continue from the last verified point
  with the remaining budget. Expired or withdrawn authority requires renewal.
