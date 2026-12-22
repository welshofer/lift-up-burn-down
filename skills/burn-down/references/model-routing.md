# Burn-Down worker selection and review

Use [the shared model guide](models.md) for current candidates, effort
and fallback. Apply [parallelism](parallelism.md) and [run controls](run-controls.md)
before deciding how much work can run at once.

## Before claiming an item

- Read the actual acceptance case, dependencies, preservation rules, `routing`
  advice from `/lift-up` and files in scope. A short edit to a shared invariant
  may need `frontier` reasoning. A long mechanical sweep may need only a
  deterministic check. Resolve design questions with the owner before sending
  out implementation work.
- Identify the native dispatch tool, working directory, permissions, isolation,
  cancellation, quota state and budget controls. Use the fields the host
  actually supports. A fresh conversation can share the same writable checkout.
  Missing named profiles alone do not rule out native agents.
- Prefer concurrent read-only work on separate questions such as tracing callers,
  checking test coverage and looking for a counterexample. Reserve one writer
  for a shared checkout. Unattended writers require verified enforcement.
  Without it, use the bounded owner path. Confirm each worker finished or
  stopped before releasing its scope.
- **Match Gemini tiers and reserve a distinct reviewer:** On Antigravity/Gemini
  hosts, prefer **Gemini Helium** over legacy **Gemini 4 Hydrogen** whenever
  Helium is available:
  - `fast` -> `Gemini Helium (High)` (or `Medium` for mechanical edits), reviewed
    by `Gemini Neon (High)` or `Gemini Carbon (Medium/High)`.
  - `strong` -> `Gemini Neon (High)` (or `Gemini Helium (XHigh)` when scope and
    tests are crisp and parallel wave throughput matters), reviewed by
    `Gemini Carbon (Medium/High)` (for Neon work) or `Gemini Neon (High)` (for
    Helium work).
  - `frontier` -> `Gemini Carbon (High)` or `Gemini Neon (XHigh)`, reviewed by
    the other frontier base model (`Gemini Neon (XHigh)` <-> `Gemini Carbon (High)`).
  - On non-Gemini hosts, apply the same distinct-model pairing rule from
    [models.md](models.md). Avoid consuming every qualified reviewer as an
    executor. A different ID alone never qualifies a lightweight worker
    (for example `Gemini Helium (Low/Medium)` or `Gemini Hydrogen`) for a
    `frontier` or high-risk final gate.

## Review the actual changes

Record every code contributor, including the owner after a fix. Keep the original
runtime evidence and compare canonical effective base-model IDs after resolving
known aliases. `run_guard.py` normalizes provider prefixes (`google/`, `gemini/`,
`models/`, `openai/`), Antigravity display names (for example `Gemini Neon (XHigh)`)
and trailing thinking-level suffixes to canonical base IDs so effort changes
cannot pose as a distinct reviewer, and rejects generic aliases (`inherit`,
`flash`, `pro`, `flash_lite`) and composite modes (`Orchestrator (...)`). The
guard still compares recorded values only; it cannot attest host identity.

Give a non-authoring reviewer the acceptance case, constraints, exact diff and
scope digest, test receipts and relevant callers. Ask them to look for regressions,
missing negative controls and concrete counterexamples. The owner checks
findings against the code. Bind the verdict and artifact to the validated digest.
For independent review, require a capable reviewer with a verified effective
base model distinct from **every** executor. Recheck changed code and repeat
review on the new digest within the same rework allowance.

If identities are unknown, an unexpanded `Orchestrator (...)` session edited
code, or only the same base model is available, a separate read-only agent with
fresh context can provide a **fresh-context advisory review**. Supply raw
evidence without the implementer's conclusions. If even that is unavailable,
record the owner's self-check as such. Checkpoint local validation with the
review gap explicit. Keep independent review pending and stop before any
transition that requires it, including merge. Never use an alias, a thinking-level
change, a new agent thread or a second pass to satisfy an independent review gate.
