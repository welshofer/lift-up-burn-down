# Shared plan contract v1

`scripts/plan_contract.py` is the executable structural/source validator and
`scripts/capture_evidence.py` is the read-only source/grep evidence helper.
Both scripts and this contract ship with both `/lift-up` and `/burn-down`;
tests require byte-identical copies across the two skills. Validation proves
shape and source correspondence, not causality or authorization.

```json
{
  "schema_version": 1,
  "repository": {"root": "/absolute/checkout", "baseline": "FULL_COMMIT_ID"},
  "first_move": "STAB-1",
  "items": [{
    "id": "STAB-1",
    "dimension": "Stability",
    "title": "Concrete behavior",
    "kind": "defect",
    "readiness": "ready",
    "priority": 1,
    "do": "Bounded implementation outcome.",
    "why": "Observable user benefit.",
    "effort": "S",
    "impact": "M",
    "write_scope": ["src/component.ext", "tests/component.ext"],
    "depends_on": [],
    "shared_resources": ["fixture:orders-db"],
    "preserve": ["Existing content and undo behavior"],
    "non_goals": ["Unrelated architecture rewrite"],
    "routing": {
      "tier": "strong",
      "reason": "Bounded multi-file implementation with an existing behavioral oracle"
    },
    "acceptance": [{
      "given": "A specific valid initial state.",
      "when": "The relevant interaction occurs.",
      "then": "A concrete observable result follows.",
      "verification": "Existing runner plus the test to add; not a claimed pass.",
      "negative_control": "How a broken behavior makes this check fail."
    }],
    "evidence": {
      "path": "src/component.ext",
      "symbol": "Component.method",
      "start_line": 1,
      "end_line": 3,
      "quote": "EXACT COMPLETE SOURCE SPAN",
      "claim": "What this code establishes and what it does not.",
      "source_sha256": "FULL_SOURCE_SHA256",
      "search": {
        "argv": ["grep", "-nEH", "--", "pattern", "/absolute/checkout/src/component.ext"],
        "exit_code": 1,
        "stdout": "",
        "stderr": ""
      }
    }
  }]
}
```

The example's uppercase placeholders are intentionally not valid evidence; replace
them with captured values. The checker rejects placeholder hashes/commits.

Readiness is `ready`, `needs-design`, or `deferred`. Non-ready items carry `reason`.
Research cannot be ready. L-effort ready items also need a nonempty
`design_approval` identifying the approved architecture decision; the owner must
verify that approval, not merely accept an invented string.

`routing` is an optional, backward-compatible v1 addition. When present it has
exactly `tier` (`frontier`, `strong`, or `fast`) and a nonempty `reason`. Lift-Up
includes it for ready items; legacy plans without it remain valid. It conveys
task-fit advice, not a model ID, readiness, permission, or a budget. Burn-Down
resolves it against the current catalog in [models.md](models.md) (for example,
Gemini Carbon/Neon/Helium tiers and distinct-model review pairing), the actual
host, user pins and the acceptance contract. Do not embed credentials, endpoints,
model overrides or authorization in this field. Actual requested/effective
models and escalation history belong in the run's provenance, not this advice.

Evidence is captured by `capture_evidence.py` and embedded unchanged.
`evidence.search` is optional: include a scoped grep when the claim relies on
call-site enumeration or proving absence across specific files, and omit it
when the SHA-256 source span alone establishes the behavior (saving audit
budget). When present, `search` must still record `argv`, `exit_code` (`0` or
`1`), `stdout`, and `stderr`.
`write_scope` lists the minimal exact relative files needed to implement and
verify the item—including intended new or edited test files—with no traversal,
`.git` writes, wildcards, or symlink escape. Avoid pulling central registry or
barrel files into `write_scope` unless genuinely required, and size each `ready`
item to stay within Burn-Down's default 800-line non-test source churn limit
(split larger work with `depends_on` or mark it `needs-design`). If Burn-Down
discovers an omitted coupled file (for example a generated project file or
lockfile), the owner may extend `write_scope` via `run_guard.py amend-scope`
with an audited reason and authorization rather than restarting the ledger.
Dependencies name existing IDs and form an acyclic graph. A ready item cannot
depend on non-ready work. No ready items means `first_move: null`.

Optionally list non-path exclusive resources in `shared_resources` as nonempty
normalized strings (for example `fixture:<name>`, `sim:<platform>`,
`schema:<name>`, `build:<target>`, `surface:<subsystem>`). Reuse the exact same
key wherever two items share a migration, generated project, simulator, port, or
mutable fixture that makes parallel runs unsafe even with distinct paths. Do not
duplicate file paths already listed in `write_scope`; Burn-Down's wave planner
(`plan_waves.py`) and run guard (`run_guard.py`) already conflict-check both
`write_scope` and `shared_resources` case-insensitively. Keep real ordering
prerequisites in `depends_on`. A proposed wave is a scheduling aid and never
grants permission or guarantees isolation.

Legacy Markdown conversion preserves original claims and IDs through an explicit
mapping. It does not promote vague work to ready. If predecessor changes move a
cited symbol during Burn-Down, the owner recaptures evidence with
`capture_evidence.py` and runs `run_guard.py rebase` before claiming; that
operation never resets rework counters or authorizes extra scope.
