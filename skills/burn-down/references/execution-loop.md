# Prove the user outcome

For each approved item record **what someone can do afterward**, the failing
condition today, the strongest counterexample, and one quality at risk from
the fix. Use the smallest production path that exercises the real behavior.
Inspect neighboring flows and preserve the user's original content and choices.

1. Reconcile the source, current workspace, scope and remaining time. Establish
   a failing case or safe negative control before editing. For a new capability
   describe what is unreachable and how the user will reach it.
2. Claim once. Check before each side effect. For native editing tools
   (`edit_file`/`write_file`), run `check` before and `record-edit --summary ...`
   immediately after; use `edit -- <argv>` for shell-driven edits, and use
   owner-authorized `amend-scope` if a genuinely coupled file (such as a project
   manifest or lockfile) was missed in `write_scope`. Use `run` for stable
   checks. A check that changes scoped sources is invalid. On failure inspect
   the receipt first. A failed command is already charged. A failed manual check
   or review uses `reject` once. Fixing the issue yourself consumes the same
   allowance.
3. Test the changed path, failure and recovery. Keep meaningful assertions.
   A red build, green mock or missing platform is never a successful feature
   check. Record unavailable checks and remaining exposure.
4. Advance only with successful current-scope receipts. Review the complete
   diff and relevant callers against the proposed outcome. Inspect what a
   passing check would miss. Reproduce any credible contrary evidence. Preserve
   the exact verdict and reviewer provenance as described in [routing](model-routing.md).
5. Integrate and re-run relevant checks together. Confirm the release path
   separately. Finish at the granted local, PR or release boundary.

## Choose evidence people can use

| Quality | Acceptance example | Preservation check |
|---|---|---|
| Performance | Compare the same workload, cold and warm, using time or a production work counter. | Output, cancellation and memory stay within bounds. |
| Functionality | Reach the new capability from the shipping entry point. Complete a real task, then reopen. | Existing workflows and saved content still work. |
| Stability | Deliver a delayed answer after navigation or cancellation. Verify the current view. | An on-time result still appears. |
| Reliability | Interrupt, retry and inspect durable state after restart. | No duplicated or silently lost user actions. |
| Security | Exercise a forbidden input or access boundary with synthetic data. | Allowed access still succeeds and private content stays out of logs. |
| Usability | Walk a first attempt, error and recovery with supported input methods. | Keyboard, assistive technology and narrow layouts remain usable. |
| Visual quality | Compare authorized renders at relevant sizes, content densities and appearances. | Preserve hierarchy, legibility, focus and the product's identity. |

Use real measurements only when available. Code inspection alone cannot prove
a visual improvement. Mark visual or device acceptance outstanding if unavailable.
A hypothesis that needs a benchmark stays research until authorized and measured.

## Return one record per ID

Include status, actor and requested/effective model, actual root and baseline,
exact digest, changed files, commit, before/after behavior, control, preserved
property, gate results and receipt paths, rework count, residual risks, reviewer
and verdict, deployment state, next action or block reason. A worker may report
implemented or validated. Only the owner verifies delivery.

A predecessor can cover a second item only after its own contract, evidence and
review have been checked. Report the relationship without fabricating a second
commit or a guard transition. Keep the remaining items visible in the manifest.

## Hand residual work back to `/lift-up`

Do not widen `write_scope` to fix unrelated defects or opportunities discovered
during implementation or review. Instead, append a brief **Follow-up `/lift-up`
seeds** list to the closeout manifest naming the new baseline commit, landed
IDs, unresolved `needs-design`/`deferred`/`blocked` items, and any out-of-scope
files, symbols and observations so the next `/lift-up` starts warm without
re-auditing already-landed changes.
