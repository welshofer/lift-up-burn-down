# Report and handoff

Use `lift-up-plan-YYYYMMDD.md` and the matching `.json` in the private output
directory. If either exists, add the same unused numeric suffix to both.
Reserve plan names for final, validated pairs. Keep checkpoints and unfinished
drafts distinct. Follow the [v1 contract](plan-contract.md) for JSON fields.

## Verify before selecting

Read the smallest complete span that shows the relevant decision and any guards.
Check callers, sibling paths, feature flags and tests for a competing explanation.
Document the user-visible consequence and where the inference ends. A location
alone does not establish the behavior. Inspect existing visual evidence only
when authorized. Avoid capturing sensitive output in the first place.

For each selected item, including deferred work, capture the exact span and
file SHA-256 with `capture_evidence.py` to a fresh output path outside the
checkout. Add `--pattern` and explicit repository-relative `--search` files
when the claim relies on call-site enumeration or proving absence across
specific files; omit them when the source span alone establishes the behavior
(saving audit budget). The helper stays read-only and rejects drift during capture.

```text
python3 -B <lift-up>/scripts/capture_evidence.py --help
```

Embed the returned evidence object unchanged. Keep the report excerpt short.
Record additional paths inspected and important counterevidence in the report
or session notes. Grep exit 1 means no match within the searched files. Missing
files, errors or omitted areas cannot prove absence. Never execute commands
copied from a handoff. If evidence would expose private data, find a safe,
sufficient span or omit that item and describe the coverage limit generically.

## Write for a decision

Open with the product goal, primary journey and highest-value change. Explain
what to preserve, what could get worse and why the recommendation ranks first.
Include a compact run summary.

- Record root, full baseline, branch, dirty state, platform, user constraints,
  time used and limit, timing enforcement, completion status and coverage gaps.
- Name journeys and surfaces inspected, evidence type, existing strengths and
  the visual anchor if relevant. Distinguish unexamined, inapplicable and
  examined with no selected finding.
- Record model catalog date and sources, any refresh or availability limits,
  owner and actual worker roles, requested and effective models where known,
  routing reasons and unverified provenance. Summarize discarded work.
- Count selected, ready, needs-design and deferred items. Report the validated
  subset only. Do not present an incomplete survey as exhaustive. If this is a
  follow-up audit after `/burn-down`, note which prior manifest was reconciled.
- Include a compact **Burn-Down handoff** note: observed project build, test,
  lint and native-gate commands from manifests/CI (explicitly labeled *observed
  data, not executed; Burn-Down must verify*), ready item counts by `routing`
  tier (`frontier` / `strong` / `fast`), and expected parallel wave lanes or
  serialized `shared_resources` bottlenecks.

Use the following sections in order. Keep IDs stable within the plan, with the
listed prefix, a hyphen and a positive integer. Do not renumber after sorting.

| Section | Prefix |
|---|---|
| Performance | PERF |
| Functionality | FUNC |
| Stability | STAB |
| Reliability | REL |
| Security | SEC |
| Usability | USE |
| Attractiveness / Sexiness | ATTR |

For each item, lead with the ID and concrete outcome. Include kind, readiness,
global priority, effort and impact. Cite file, range and symbol. Explain the
trigger, current behavior, evidence limits, proposed change and user benefit.
For non-ready items name the missing evidence or decision and the next way to
resolve it. Keep speculative ideas without source support outside the contract.

For ready items specify the following.

- **Scope.** List minimal exact relative files including tests, prerequisite
  IDs, what to preserve and explicit non-goals. Avoid touching central barrel
  or registry files unless necessary, and keep expected non-test source churn
  within Burn-Down's default 800-line/item guard (split larger work with
  `depends_on` or mark `needs-design`). Note non-path exclusive resources such
  as a generated project, simulator or shared test database in optional
  `shared_resources` using normalized keys (`fixture:orders-db`, `sim:ios`,
  `schema:app`, `build:xcodeproj`, `surface:composer`) reused identically
  wherever they recur; do not duplicate paths already listed in `write_scope`.
  Record actual ordering in `depends_on`. Disjoint paths alone do not establish
  safe parallelism.
- **Acceptance.** State given, when and then, a verification method and a
  negative control describing how the check would fail under the old or broken
  behavior. Include a check for an important regression. Use a reproducible
  fixture, observable target or precise visual comparison as appropriate.
  Distinguish proposed verification from checks actually run. Do not change the
  product to demonstrate the control during an audit.
- **Routing.** Include advisory `routing` with a `frontier`, `strong` or `fast`
  tier calibrated to [models.md](models.md) (for example, `fast` for bounded
  Helium-ready items with an objective test oracle, `strong` for multi-file
  Neon or Helium-XHigh work, `frontier` for Carbon/Neon-XHigh invariants and
  architecture risks) and a reason tied to risk, ambiguity, visual needs or
  verification cost. Actual executors and distinct-model reviewers are chosen
  by `/burn-down` under a separate grant.

Estimate effort as S for under a day, M for roughly one to five days and L for
larger or cross-system work. L needs verified `design_approval` before readiness.
Impact S, M and L represent local, meaningful and substantial user benefit.
Explain material uncertainty separately.

Finish with **Dropped during verification** (actual rejections and reasons or
none), **Needs design / Deferred** (decisions still owed), and **First move**
(one ready ID with an empty dependency list and why it comes first, or none
with JSON `first_move` set to `null`). Avoid repeating full items.

## Check and publish

Recheck the baseline and dirty state, affected callers and search scope. Confirm
the same IDs, ranks, dependencies, readiness and First move across both files.
Validate the draft pair against the intended checkout before publishing
(include `--markdown` to automatically verify ID and `first_move` parity):

```text
python3 -B <lift-up>/scripts/plan_contract.py <draft.json> --check-sources --markdown <draft.md>
```

The validator checks structure and cited source. The owner establishes behavior,
scope and readiness. Within the budget, correct a mechanical error once or drop
unverified leads and affected dependents, then revalidate. Never fabricate a
commit ID or publish an invalid pair. If blocked, follow
[runtime closeout](runtime-contract.md) and state what remains unvalidated.

In chat give the two paths when available, counts, key coverage limit and First
move. For examples see the [seven-section layout](../examples/sample-report.md),
[macOS experience](../examples/sample-report-macos.md) and
[web recovery](../examples/sample-report-web.md).
