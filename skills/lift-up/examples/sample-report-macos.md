# Tide for macOS

*Fictional report excerpt illustrating a visual enhancement. Assume the
referenced screenshots were supplied for the survey. Real reports include
all seven sections and captured source evidence.*

## Attractiveness / Sexiness

### ATTR-1. Keep the countdown steady as the minutes change

enhancement · ready · priority 1 · effort S · impact M

Tide's history view aligns durations in a stable column. Use that as the
visual anchor for the menu panel. In the supplied panel images, the Pause
button shifts left when the countdown changes from 10:00 to 9:59.
`Views/TimerPanel.swift:31-46`, `TimerPanel.body`, places it after a label
sized to its contents. The enclosing panel fixes the outer width only.

Reserve enough space for the longest supported display at the current text
size. Align the digits consistently. Keep the compact panel, existing artwork,
spoken time and keyboard controls. Leave the timer engine alone.

**Acceptance** — Given a fixed panel size, capture the countdown immediately
before and after the minute boundary with the same synthetic timer. Compare
the Pause button's frame in both snapshots. Its position must remain unchanged.
Repeat with larger text and the longest supported duration. All digits and
controls must fit. The existing variable-width layout fails the position check.

**Scope** — `Views/TimerPanel.swift` and `Tests/TimerPanelLayoutTests.swift`.
No dependencies. Suggest `strong` for the layout and accessibility tradeoff.

## Dropped during verification

A usability lead about chasing the moving Pause button has the same cause
and acceptance test as ATTR-1. No separate item.

## Needs design / Deferred

None in this excerpt.

## First move

**ATTR-1** makes the frequently used control predictable without changing
the timer's behavior.
