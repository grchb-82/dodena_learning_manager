# DODENA MATHEMARCH v0.2.8

## Features

- Administrators can select individual days in the previous Monday–Sunday week and exclude them from a learner's fulfillment evaluation. This supports holidays, blocked days and other deliberate exemptions without altering the underlying learning records.
- The Screen time sidebar includes **Recalculate and transfer**, available throughout the current week for the selected learner. It refreshes applicable sources, recalculates the configured model and transfers eligible minute limits to Family Link.
- Explicit corrections can replace previously confirmed weekly limits. Earlier receipts are retained in a bounded local revision history; ambiguous external writes cannot be overwritten by a competing request.
- Excluded dates and manual transfer details appear in the sidebar and available weekly reporting.

## Calculation

- Preparation, homework and grade obligations due on excluded dates are omitted. phase6 uses the remaining target and credited card counts, verified against its weekly aggregate.
- The calculation requires verified coverage for the remaining dates. Missing or inconsistent phase6 daily counts, outstanding evidence and invalid Family Link targets prevent new writes. If the entire week is deliberately excluded, the configured full base limits can apply when the relevant source checks permit it.
- Corrections are scoped to one learner and one previous week. Once a correction is requested, further transfers for that week require an explicit action. Normal automatic Monday transfer resumes for the next evaluation period.

## Update

Apply the changed files over v0.2.7 and restart Home Assistant. Open **MATHEMARCH → Screen time**, select the learner, select dates to exclude, and use **Recalculate and transfer**. Automatic transfer and the seven Family Link minute entities must be configured. Inspect the confirmation status before relying on the new limits. Other limit-writing automations should remain disabled.
