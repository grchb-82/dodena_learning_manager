# DODENA MATHEMARCH v0.2.7

## Fixes

- Successfully observed days without homework or preparation tasks are recognized as task-free. The weekly combined calculation excludes categories with no obligations and normalizes the remaining weights.
- School-confirmed completed homework without a verified deadline no longer creates a phantom obligation or earns unproven timely credit. Previously verified deadlines are retained; outstanding undated work, conflicting evidence and unresolved ambiguities remain blockers.
- School holidays remove school-time load while keeping due phase6 cards and actual learning obligations relevant. Illness and explicitly excused days remain learning exemptions.
- The sidebar shows missing observation dates, specific calculation and transfer blockers, and the recorded calculation model and timestamp for new Family Link receipts. The parent weekly summary includes the available calculation and transfer details.
- Previously attempted Family Link limits are protected from automatic changes when the calculation model or settings change. Older receipts without a recorded model are not extended automatically.

## Update

Apply the changed files over v0.2.6 and restart Home Assistant. Keep the combined model and automatic transfer configured for each learner, and leave competing screen-time automations disabled.

A complete, verified previous Monday–Sunday observation period is required. This update does not backfill missing historical evidence or repeat past Family Link writes. A new complete eligible week can be transferred automatically on Monday from 05:00 local time.
