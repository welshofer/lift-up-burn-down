# Product journeys and the seven lenses

## Choose journeys

Infer the audience and supported surfaces from project guidance, manifests,
entry points, active routes and tests. Scope mixed repositories to the requested
experience and the services it relies on. If unclear, choose a representative
path, state the assumption and flag material alternatives. When following up on
a `/burn-down` closeout manifest, inspect newly landed paths for regressions or
follow-on value, treat recorded out-of-scope observations as leads requiring
fresh source verification, and recheck unresolved `needs-design`/`deferred`
items against the new baseline.

Follow a high-value task end to end. Include first use, repeat use at realistic
scale, interruption or failure, and return where relevant. Record the entry,
state transitions, result the user can recognize, and what persists. Compare
the promise with the actual path. Where does the user wait, repeat work,
lose confidence or miss the benefit entirely? What already feels distinctive
and deserves protection?

For a sound flow, look for a worthwhile enhancement. A search that already
finds the right record could open directly at the matching passage. Check the
existing route, available match data and return behavior. Define success as
reaching the passage in one selection and preserving the prior results when
returning. If the passage location is unknown, investigate feasibility first.

Use the following questions as prompts. Consider all seven, including when one
is inapplicable or has no supported finding. Combine symptoms with a shared
cause. Mention cross-cutting benefits and tradeoffs under the primary lens.
When a defect straddles lenses, pick one primary lens without agonizing:
crashes/hangs/corrupted UI state -> **Stability**; lost/duplicated work or
broken interruption recovery -> **Reliability**; missing/broken capability ->
**Functionality**; discoverability, keyboard/a11y or error guidance -> **Usability**.

## Performance

Where is time lost before first useful content, during an interaction or under
load? Trace work triggered by a representative action through rendering, I/O
and repeated processing. Check cancellation, caching and stale results before
proposing new caches. Inspect any existing authorized benchmarks, Lighthouse
reports or profiler traces in the repo alongside source. Distinguish a provable
count of repeated operations from a timing hypothesis. Propose a fixture, device
or workload, comparison method and acceptable result. Protect memory use,
correctness and responsiveness.

## Functionality

Can the user complete the intended job and get a usable result? Trace visible
actions, flags, permissions and storage through to the final effect. Check
whether an alternate route already provides the capability. Look for missed
value in data or actions the product already supports. Confirm that a gap
fits the product's purpose. A TODO or an absent companion feature alone says
little about user need.

## Stability

Can an ordinary valid interaction lead to a crash, hang or unusable state?
Check actual lifecycle assumptions, empty collections, view dismissal during
async work and restored selections. Trace the reachable input past guards
and type guarantees. A suspicious expression is a lead. Use permitted local
reports if available and never infer incident frequency from code.

## Reliability

What survives a cancellation, failed write, partial response, offline period,
concurrent edit or restart? Trace what commits before success is reported,
which operations can repeat, and whether recovery preserves prior work. Check
both the failure and the next attempt. A credible check can interrupt a
synthetic task, resume it, and verify one complete result with no loss or
duplicates. Preserve intentional all-or-nothing semantics.

## Security

What data does this task need and where may it go? Compare the product's
privacy promises with storage, permissions, logging, exports, network use
and deletion behavior. Review access boundaries and least privilege with
authorized local sources. Recommend defensive checks using synthetic data.
Avoid live probing, dependency uploads, credentials or private samples. Say
which surfaces remain unreviewed. An uneventful sample cannot certify safety.

## Usability

Can a novice discover the next action and an experienced user complete it
efficiently? Trace keyboard and assistive paths, focus order and restoration,
localization, scaled text, undo, and feedback for empty, busy and failed
states. Consider a shorter path where it preserves deliberate consent and
error recovery. Test success in observable terms such as restoring the prior
selection and keyboard focus after cancel.

## Attractiveness / Sexiness

What makes this product feel considered and recognizable at the moment that
matters? Use a user-supplied reference if given, otherwise infer a concrete
design goal from the product's own best screen or conventions. Name the anchor
and its basis. Examine hierarchy, spacing, typography, tone, artwork, transitions
and feedback across real states. Favor an improvement with a clear purpose,
such as keeping the active timer visually stable as its digits change.

Use authorized existing renders—or user-supplied/explicitly authorized live
preview captures—to support visual claims. Code can establish which styles and
transitions are requested. Without a render, describe the visual result as a
hypothesis and propose the comparison needed. Evaluate alternatives in the same
state, size and appearance, including contrast and reduced motion where
relevant. Preserve identity and accessibility.

## Platform cues

| Surface | Evidence worth tracing |
|---|---|
| Web | Route changes, server and client boundaries, hydration, slow responses, responsive layout, focus, browser Back and refresh |
| macOS | Menu and window commands, keyboard paths, large lists, multiple windows, sleep and wake, system appearance |
| iOS and iPadOS | Cold launch, touch and keyboard access, VoiceOver, Dynamic Type, split views, memory pressure, suspended tasks |
| CLI, API or service | Discoverability, examples, progress and error clarity, output stability, retry behavior and resource limits. Mark purely visual questions inapplicable where warranted. |

Use existing, permitted source, tests, fixtures and observations. Describe new
behavioral checks as future verification. Never convert a target, a design
preference or an anticipated benefit into a measured baseline.
