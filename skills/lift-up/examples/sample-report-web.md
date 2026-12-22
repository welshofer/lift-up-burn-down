# Cohort dashboard

*Fictional report excerpt showing a partial survey. Assume time remains to
validate the selected subset. Real reports include all seven sections and
captured source evidence.*

**Partial coverage** — The owner verified the dashboard refresh path. A
reader's unfinished settings survey was cancelled before closeout and its stop
was confirmed. One item selected and ready. No deployment or live data inspected.

## Reliability

### REL-1. Keep the selected report visible after a late response

defect · ready · priority 1 · effort M · impact L

`src/ReportPanel.tsx:58-82`, `loadReport`, replaces the visible data on every
successful response. The panel remains mounted when switching dates. Neither
the caller nor the request helper checks whether a response still belongs
to the selected range. A slow first request can overwrite a newer report
while the header shows the new dates.

Only the current request may change the report, error or loading state.
Keep existing filters, date labels and manual refresh. Exclude API and
cache changes.

**Acceptance** — Given two synthetic date ranges, select A then B. Resolve
B first and A last. Assert that the header and rows both describe B. Repeat
with a late error for A and verify that B remains visible. A current error
for B must still offer Retry. Use controlled promises in the component test.
The original unconditional update fails when A resolves last.

**Scope** — `src/ReportPanel.tsx` and `tests/ReportPanel.test.tsx`.
No dependencies. Suggest `strong` for the ordering and recovery cases.

## Security

Settings permissions remain unexamined. No claim of coverage for that surface.

## Dropped during verification

The request helper already supplies a timeout. Extending it would leave the
response ordering issue unresolved.

## Needs design / Deferred

None selected. The incomplete settings review remains a coverage gap.

## First move

**REL-1** prevents a misleading date and data combination with a deterministic
check that requires no live connection.
