# Lift-Up & Burn-Down

[![Tests](https://github.com/welshofer/lift-up-burn-down/actions/workflows/test.yml/badge.svg)](https://github.com/welshofer/lift-up-burn-down/actions/workflows/test.yml)

Two complementary, contract-linked agent skills packaged as an Antigravity plugin (and portable to Codex or any Agent Skills host):

- **`/lift-up`** — Read-only, source-grounded product audit across seven lenses (*Performance, Functionality, Stability, Reliability, Security, Usability, Attractiveness / Sexiness*). Emits a concise Markdown report paired with a validated **JSON v1 handoff** shaped for parallel execution.
- **`/burn-down`** — Guarded, wave-planned implementation loop that executes approved `ready` items from a `/lift-up` plan with behavioral acceptance checks, negative controls, cross-model independent review, bounded budgets, and local or PR delivery—then hands residual and out-of-scope observations back to the next `/lift-up`.

Both skills are optimized for **Gemini 4 & Helium** (`Carbon`, `Neon`, and `Helium`—which supersedes `Hydrogen`) while remaining portable across non-Gemini hosts.

---

## How the Two Skills Work Together

```mermaid
flowchart LR
    A["/lift-up (read-only audit)"] -->|"Markdown report + validated JSON v1 handoff\n(write_scope, shared_resources, depends_on, routing)"| B["Separate execution grant"]
    B --> C["/burn-down (wave-planned execution)"]
    C -->|"plan_waves.py + run_guard.py + capture_evidence.py\n(behavioral checks + cross-model review)"| D["Verified local commits or PRs"]
    D -->|"Follow-up /lift-up seeds\n(new baseline, landed IDs, unresolved/out-of-scope leads)"| A
```

1. **Zero re-auditing on handoff:** `/lift-up` captures exact SHA-256 source spans (`capture_evidence.py`, with `--pattern`/`--search` optional when the span alone proves the defect), validates structure and source correspondence (`plan_contract.py --check-sources`), sizes `ready` items to fit `/burn-down`'s default 800-line non-test source guard, avoids unnecessary `write_scope` collisions, uses normalized non-path `shared_resources` keys (`fixture:`, `sim:`, `schema:`, `build:`, `surface:`), and summarizes observed build/test/lint gates (explicitly labeled as unverified data for `/burn-down` to confirm).
2. **Tier-aware wave planning:** `/burn-down`'s `plan_waves.py` computes conflict-free parallel waves across `depends_on`, `write_scope` (including audited `scope_amendments`), and `shared_resources` while exposing each item's `routing` tier (`frontier`, `strong`, `fast`) so the coordinator can match workers and keep a distinct reviewer model free.
3. **Ergonomic, tamper-resistant guardrails:** `run_guard.py` supports native agent editors (`record-edit`), audited coupled-file extensions (`amend-scope` without restarting the ledger), cross-ecosystem test-file exclusions from the 800-line source churn cap (Swift `*Tests`/`*UITests`, JS/TS `*.test.*`/`*.spec.*`, Go/Rust `*_test.*`, Python `test_*.py`), SHA-256-protected unrelated WIP tolerance in local checkouts (`--allow-unrelated-dirty`), mid-run evidence rebasing (`capture_evidence.py` + `rebase`), and deterministic Markdown closeout generation (`run_guard.py report`).
4. **Closed-loop reverse handoff:** `/burn-down` never widens scope to fix unrelated bugs it notices along the way. Instead, it writes a **Follow-up `/lift-up` handoff** into its closeout manifest (new baseline commit, landed IDs, unresolved `needs-design`/`deferred`/`blocked` items, and out-of-scope leads). The next `/lift-up` reads that manifest first so it won't re-file fixed work.

---

## Gemini Model Routing

Both skills share a byte-identical model catalog ([`models.md`](skills/lift-up/references/models.md)) tuned for Google Antigravity and the Gemini API:

| Plan Tier | Primary Gemini Model | Antigravity Selector / Effort | Typical Role |
|---|---|---|---|
| `frontier` | **Gemini 4 Carbon** (`gemini-4-carbon`) or **Gemini 4 Neon** (`gemini-4-neon`, `XHigh`) | `Gemini Carbon (High)` or `Gemini Neon (XHigh)` | Cross-component invariants, concurrency/security audits, repo-wide `/lift-up` synthesis, demanding independent review |
| `strong` | **Gemini 4 Neon** (`gemini-4-neon`) or **Gemini Helium** (`gemini-helium`, `XHigh`) | `Gemini Neon (High)` / `Medium`, or `Gemini Helium (XHigh)` | Active `/lift-up` or `/burn-down` owner, multi-file fixes with behavioral tests, UI/layout trade-offs, qualified review |
| `fast` | **Gemini Helium** (`gemini-helium`) *(supersedes `gemini-4-hydrogen`)* | `Gemini Helium (High)` / `Medium` / `Low` | Parallel read-only `/lift-up` journey scouts, evidence extraction, bounded low-risk `/burn-down` edits, fast render checks |

### Key Routing Rules
- **Helium replaces Hydrogen:** Always prefer **Gemini Helium** when available. **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) is retained only as a legacy fallback for hosts/plans without Helium or explicit user pins.
- **Cross-model independent review:** For PR delivery, `run_guard.py` enforces canonical base-model distinctness between every executor and the reviewer:
  - `Gemini Helium` executor → **`Gemini Neon (High)`** or **`Gemini Carbon (Medium/High)`** reviewer
  - `Gemini Neon` executor → **`Gemini Carbon (Medium/High)`** reviewer
  - `Gemini Carbon` executor → **`Gemini Neon (High/XHigh)`** reviewer
- **No fake independence:** `run_guard.py` normalizes provider prefixes (`google/`, `gemini/`, `models/`, `openai/`), Antigravity display strings (`Gemini Neon (XHigh)`), and trailing thinking levels so changing effort (`High` vs `XHigh`) on the same model cannot pass as independent review. Generic aliases (`inherit`, `flash`, `pro`, `flash_lite`) and composite modes (`Orchestrator (Neon)`, `Orchestrator (Carbon)`) are rejected for single-model independent review.

---

## Installation

### Google Antigravity (Recommended)

Clone directly into your global Antigravity plugins directory so both skills are discovered across every workspace and their Python helpers run directly inside the standard terminal sandbox:

```bash
git clone https://github.com/welshofer/lift-up-burn-down.git \
  ~/.gemini/config/plugins/lift-up-burn-down
```

Both `/lift-up` and `/burn-down` become available immediately on the next agent turn (and appear under **Customizations → Plugins** as **Lift-Up & Burn-Down**).

### Codex / Other Agent Skills Hosts

To share the exact same single source of truth with Codex (`~/.codex/skills/`), symlink the two skill directories:

```bash
mkdir -p ~/.codex/skills
ln -s ~/.gemini/config/plugins/lift-up-burn-down/skills/lift-up ~/.codex/skills/lift-up
ln -s ~/.gemini/config/plugins/lift-up-burn-down/skills/burn-down ~/.codex/skills/burn-down
```

Or copy/symlink `skills/lift-up` and `skills/burn-down` into a project's `.agents/skills/` directory for team-scoped use.

---

## Usage

### 1. Run a read-only product audit
```text
/lift-up
```
Produces a paired `lift-up-plan-YYYYMMDD.md` and `lift-up-plan-YYYYMMDD.json` outside your repository checkout, validated with:
```bash
python3 -B skills/lift-up/scripts/plan_contract.py <plan.json> --check-sources --markdown <plan.md>
```
A `/lift-up` report never authorizes code edits.

### 2. Implement approved ready items
```text
/burn-down Implement the ready items from lift-up-plan-YYYYMMDD locally
```
Or scope to specific IDs / delivery target (e.g., local commits vs. PRs). `/burn-down` validates the plan, previews waves with `plan_waves.py`, initializes a private `run_guard.py` ledger outside the checkout, runs behavioral checks + negative controls + review, and closes out with a manifest and follow-up `/lift-up` seeds.

---

## Repository Structure

```text
lift-up-burn-down/
├── .github/workflows/test.yml               # CI for tests, plugin.json & cross-skill parity
├── assets/logo.svg                          # Antigravity plugin icon
├── plugin.json                              # Antigravity plugin manifest
├── README.md
├── LICENSE                                  # Apache-2.0
└── skills/
    ├── lift-up/
    │   ├── SKILL.md                         # /lift-up workflow (v3.3.0)
    │   ├── references/
    │   │   ├── dimensions.md                # Journeys & seven lenses
    │   │   ├── models.md                    # Shared Gemini/multi-host catalog (byte-identical)
    │   │   ├── output-format.md             # Report & Burn-Down handoff format
    │   │   ├── plan-contract.md             # Shared JSON v1 contract (byte-identical)
    │   │   └── runtime-contract.md          # Bounded parallelism, clock & closeout
    │   ├── examples/                        # Fictional sample reports
    │   └── scripts/
    │       ├── capture_evidence.py          # Read-only span + grep SHA-256 capture
    │       └── plan_contract.py             # JSON v1 + source drift validator
    └── burn-down/
        ├── SKILL.md                         # /burn-down workflow (v3.3.0)
        ├── references/
        │   ├── deploy-safety.md             # Publication, merge & release guardrails
        │   ├── execution-loop.md            # Behavioral acceptance & reverse handoff
        │   ├── model-routing.md             # Worker & cross-model reviewer pairing
        │   ├── models.md                    # Shared Gemini/multi-host catalog (byte-identical)
        │   ├── parallelism.md               # Wave planning & Antigravity delegation
        │   ├── plan-contract.md             # Shared JSON v1 contract (byte-identical)
        │   └── run-controls.md              # run_guard.py ledger, rebase & recovery
        ├── examples/                        # Fictional sample closeout manifests
        ├── scripts/
        │   ├── capture_evidence.py          # Byte-identical copy for mid-run rebasing
        │   ├── plan_contract.py             # Byte-identical copy for startup validation
        │   ├── plan_waves.py                # Advisory wave & routing-tier planner
        │   ├── pre_tool_use.py              # Optional admission hook helper
        │   └── run_guard.py                 # Bounded ledger, watchdog & review gate
        └── tests/
            ├── test_plan_waves.py
            ├── test_run_guard.py
            └── test_skill_parity.py         # Enforces byte-identity, links & rebase round-trip
```

---

## Running Tests

Requires Python 3.9+ and `git` (pure standard library, zero external dependencies, never contacts a remote):

```bash
python3 -B -m unittest discover -s skills/burn-down/tests -v
```

The test suite verifies wave planning and `tiers` determinism, `run_guard.py` ledgers/timeouts/rework limits/Gemini cross-model review gates, `capture_evidence.py` → `plan_contract.py` → `run_guard.py rebase` round-trips, `pre_tool_use.py` hook guards, zero broken Markdown links, and byte-identity of all shared contract/script files across `lift-up` and `burn-down`.

---

## License

Licensed under the [Apache License 2.0](LICENSE).
