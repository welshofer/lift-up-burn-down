# Lift-Up Plan for Inkling

*Fictional layout example. Real reports include the run summary, baseline,
routing provenance and captured JSON evidence described in
[output format](../references/output-format.md). No commands or tests ran here.*

Give writers a way to take a finished entry with them. The existing exporter
already produces the intended format. Restoring access to it has a clear test
and preserves the editing experience.

**Scope** — iPad journal editor, selection, export and local drafts. Source
only. No renders, device tests or network paths examined. Two selected items,
one ready (`fast`: 1), one needing design, none deferred. Observed test suite
(not executed; Burn-Down must verify): `swift test` (`EditorCommandTests`).

## Performance

No selected finding in the edit and export paths. Large journals remain untested.

## Functionality

### FUNC-1. Enable Export for a selected entry

defect · ready · priority 1 · effort S · impact M

`Editor/Commands.swift:28-39`, `EditorCommands.export`, always disables the
command even when the current entry is available. The handler calls the existing
exporter. The editor help promises export for a selected entry.

Enable the command when an entry is selected. Keep it disabled without a
selection. Retain the exporter, content, format, undo and error handling.
Exclude storage changes.

**Acceptance** — Given a synthetic journal with two entries, select the second
and invoke Export. Verify in the command test that only the selected entry
reaches the exporter, once and unchanged. Clear selection and confirm Export
is disabled. The current unconditional disablement fails the first check.

**Scope** — `Editor/Commands.swift` and `Tests/EditorCommandTests.swift`.
No dependencies. Suggest `fast` because the handler and test harness exist
and the command state can be checked directly.

## Stability

No additional finding in the command path.

## Reliability

### REL-1. Decide how to reopen an unsaved draft

enhancement · needs-design · priority 2 · effort M · impact M

`Editor/Drafts.swift:61-76`, `Drafts.reopen`, selects the last saved revision.
A local draft can also exist. Decide whether to offer both revisions or restore
the newer one automatically. Preserve both until the writer chooses. No loss
incident is established by this inspection.

## Security

The local export review does not cover remote storage or identity.

## Usability

The command state is covered by FUNC-1. No separate finding.

## Attractiveness / Sexiness

The editor's restrained typography is the inferred design anchor. No rendered
screens were inspected.

## Dropped during verification

Undo is already connected through the editor's command handler.

## Needs design / Deferred

REL-1 needs a policy for selecting a revision when reopening the editor.

## First move

**FUNC-1** restores a documented action without requiring a decision about
recovery behavior.
