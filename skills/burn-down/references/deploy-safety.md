# Publication and release safety

Local edits, push/PR creation, merge, signing, data migrations and deployment are
different permissions. Do not call deployment the only risky operation.

## Before publication

Confirm repository, branch, batch IDs, actual commits, required checks, review
scope digest, user grant and branch protections. A draft PR is a visible checkpoint,
not evidence that work is accepted. Never merge red or bypass protections.
Verify remote state with PR tooling; an implementation worker cannot declare a
merge complete. Do not create hosted macOS CI; use the project's real local native
gates when required.

## Determine release impact

Inspect actual workflows/configuration, not only folder names. A frontend change
may deploy through CI-on-merge; static hosting is a release surface too. If the
batch is local-only, say so. Do not invent a deploy or live URL.

## Deployment grant

Proceed only when the target/environment is unambiguous, deployment is authorized,
environment-specific keys are confirmed for that target without printing secrets,
the rollback command/release is verified, and live smoke cases are runnable.
Missing conditions mean stop, not guessing. First unattended production deployment
requires explicit authorization.

Record the previous live release before deploying. Preserve App Check/auth keys,
dependency format compatibility, data permissions and existing reads/writes.
No destructive migration or irreversible user-data change is inferred from a
general improvement request.

## Failure

On a live failure, restore the recorded healthy release first, confirm recovery,
then diagnose. Do not blame caches, users or networks before inspecting the changed
code and restoring service. If rollback cannot be guaranteed, do not deploy.

Smoke coverage includes reachability, authentication, authorized data access and
the changed user-visible feature. A skipped or unavailable smoke is not a pass.
Record actual release/check evidence and final status: not needed, deployed-green,
rolled-back, or blocked.
