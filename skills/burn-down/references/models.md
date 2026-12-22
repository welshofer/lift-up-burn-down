# Model choices for Lift-Up and Burn-Down

Keep the active owner and respect user pins. The owner interprets the approved
scope, resolves conflicts, verifies evidence and makes acceptance decisions.
Keep work direct when it depends on context already held or a single tool can
answer it.

## Gemini 4 and Helium (Antigravity & Gemini API)

Checked **2026-12-19** against [Antigravity models](https://antigravity.google/docs/models),
[Gemini model selection](https://ai.google.dev/gemini-api/docs/choosing-a-model),
[Gemini models](https://ai.google.dev/gemini-api/docs/models) and the active
Antigravity host. **Gemini Helium** (`gemini-helium`, released 2026-12-18)
supersedes **Gemini 4 Hydrogen** (`gemini-4-hydrogen`): at the same token tier
it uses >40% fewer output tokens at default `high`, completes multi-step coding
up to 2x faster at `xhigh` with ~54% fewer repeat file reads and ~40% fewer
reverted edits, and improves prompt-injection resistance.

| Plan tier | Primary Gemini model | Antigravity selector / effort | Good assignments |
|---|---|---|---|
| `frontier` | **Gemini 4 Carbon** (`gemini-4-carbon`) — or **Gemini 4 Neon** (`gemini-4-neon`, `XHigh`) for interactive latency | `Gemini Carbon (High)` (deepest async) or `Gemini Neon (XHigh)` (interactive frontier) | Cross-component diagnosis, concurrency/lifecycle invariants, security and architecture trade-offs, repo-wide `/lift-up` synthesis, demanding independent review |
| `strong` | **Gemini 4 Neon** (`gemini-4-neon`) — or **Gemini Helium** (`gemini-helium`, `XHigh`) for crisp parallel waves | `Gemini Neon (High)` (default) / `Medium` (lighter); `Gemini Helium (XHigh)` for well-bounded parallel work | Active `/lift-up` or `/burn-down` owner, independent subsystem surveys, multi-file implementation with behavioral tests, UI/layout trade-offs, qualified review of `fast`/`strong` work |
| `fast` | **Gemini Helium** (`gemini-helium`) *(replaces `gemini-4-hydrogen`)* | `Gemini Helium (High)` (default) / `Medium` (quick scans) / `Low` (mechanical triage); API also supports `minimal` | Parallel read-only `/lift-up` journey scouts, repeatable evidence extraction, log triage, bounded low-risk `/burn-down` edits with objective tests, fast visual render comparison |

- **Legacy fallback (`gemini-4-hydrogen`):** Do **not** select `Gemini Hydrogen`
  when `Gemini Helium` is available. Use `Gemini 4 Hydrogen` only on hosts or
  enterprise plans where Helium is absent, on Helium quota exhaustion when no
  higher qualified route fits, or when explicitly pinned by the user.
- **Escalation ladder:** Start `fast` work on `Gemini Helium (High)`, `strong`
  work on `Gemini Neon (High)` (or `Gemini Helium (XHigh)` when scope and tests
  are unambiguous), and `frontier` work on `Gemini Neon (XHigh)` or
  `Gemini Carbon (High)`. If `Gemini Neon (XHigh)` stalls on a deep root cause
  or invariant, escalate to `Gemini Carbon (High)`.
- **Thinking levels:** `Carbon` supports `Low`, `Medium` (default), `High` (no
  `XHigh`). `Neon` supports `Low`, `Medium`, `High` (default), `XHigh`. `Helium`
  supports `Low`, `Medium`, `High` (default), `XHigh` on Antigravity (plus
  `minimal` in the Gemini API for ultra-low-latency extraction). Raise effort
  only when complexity justifies the latency and token spend.
- **Visual evidence:** Use `Gemini Helium` for fast authorized screenshot/frame
  comparisons (including UI regressions) and `Gemini Neon` or `Gemini Carbon`
  for nuanced hierarchy, layout and accessibility trade-offs. Choose `routing.tier`
  by implementation risk and note the visual check in `routing.reason`.
- **Cross-model review pairing (Burn-Down):** Pair distinct base models rather
  than relying on one model for both writing and review:
  - `Gemini Helium` executor -> **`Gemini Neon (High)`** or **`Gemini Carbon (Medium/High)`** reviewer
  - `Gemini Neon` executor -> **`Gemini Carbon (Medium/High)`** reviewer
  - `Gemini Carbon` executor -> **`Gemini Neon (High/XHigh)`** reviewer
  - Do **not** use `Gemini Helium (Low/Medium)` or `Gemini Hydrogen` alone as
    the final independent review gate for `frontier` or high-risk `strong` work.

### Antigravity Orchestrator and native delegation

- **Orchestrator (`Orchestrator (Neon)`, `Orchestrator (Carbon)`):** Pairs a
  reasoning planner (`Neon` or `Carbon`) with a fast executor (`Helium`, or
  `Hydrogen` on older Enterprise defaults) inside one session. It helps
  interactive single-owner turns, **but** does not replace bounded parallel
  workers for disjoint scopes and is a **composite alias**: every model that
  contributes code in an Orchestrator session counts as an executor, and an
  unexpanded `Orchestrator (...)` string cannot satisfy `run_guard.py`'s
  distinct-model independent review check.
- **Native subagents vs. `/swarm`:** On Antigravity, prefer `invoke_subagent`
  for normal bounded delegation: `research` (enforced read-only, `inherit`
  workspace) for parallel `/lift-up` journey audits and fresh-context review;
  `self` (`share` or `branch` workspace when authorized) for isolated parallel
  `/burn-down` writers; and `browser` (default fast model unless specified) for
  authorized live web verification. Invoke the native `swarm` board **only**
  when the user explicitly requests `/swarm` or a swarm is already active, and
  keep worker models aligned with user instructions and quota health.

## Other hosts (OpenAI / Codex portability)

When executing on an OpenAI/Codex host where Gemini models are absent, map the
same plan tiers using the host's `list_agent_models` (snapshot **2026-12-11**;
refresh online when allowed before relying on dated IDs):

| Plan tier | Codex candidate | Notes |
|---|---|---|
| `frontier` | `gpt-6.3-astra` | Deep invariants, architecture trade-offs, demanding review (`ultra` / `persistent` where authorized) |
| `strong` | `gpt-6.2-sol` | Independent subsystem surveys, bounded multi-file implementation and review |
| `fast` | `gpt-6-luna` | Repeatable evidence extraction, log triage, bounded low-risk edits (prefer `high` effort when chosen explicitly) |

Consider `gpt-6.1-terra` for authorized screenshot comparison on Codex hosts.
Codex subagents normally inherit parent model and effort absent overrides.

## Resolve at dispatch

1. Inspect native models, tools, permissions, quota state and effort choices at
   first dispatch and after host changes or resume. A published ID can be absent
   locally, and a listed ID can fail. Prefer native delegation. Never obtain
   credentials, create an API client or launch paid probes for discovery.
2. Limit plan `routing` advice to `tier` (`frontier`, `strong`, `fast`) and
   `reason`. It grants no permissions. Burn-Down reassesses the packet against
   the live host even when a prior `/lift-up` used a different model family or
   supplied no hint.
3. Routine runs can use this dated guidance offline. For a request for the
   latest model or a newly listed candidate, verify official model docs when
   browsing is allowed. Keep project data out of searches. If offline, report
   the snapshot date and uncertainty. Never infer missing IDs from a family name
   or sort by version to select a worker.
4. If dispatch fails or a model exhausts quota, record why. Honor explicit pins.
   Otherwise switch to a qualified available alternative (for example,
   `Gemini Neon` <-> `Gemini Carbon` for frontier/strong, or `Gemini Helium` ->
   `Gemini Neon` or legacy `Gemini Hydrogen` if Helium is unavailable) or
   continue with the owner. Escalation never renews deadlines, rework limits or
   budgets.
5. Log the catalog source and date, host, task and rationale, requested model
   (or inherited), effective base model and effort where exposed, and fallbacks.
   Use host metadata to resolve aliases. Keep unresolved identities unknown.
   Agent names, profiles, self-reports, generic aliases (`inherit`, `flash`,
   `pro`, `flash_lite`), composite modes (`Orchestrator (...)`), speed modes and
   thinking/effort settings (`Low`/`Medium`/`High`/`XHigh`) **cannot** establish
   a distinct reviewer.

Keep this reference byte-identical in both skills.
