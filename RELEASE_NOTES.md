# DODENA MATHEMARCH v0.2.6

## Fixes

- The combined fulfillment model now automatically calculates and transfers the previous week's free screen-time limits to Family Link on Mondays from 05:00 local time. No separate weekly parental approval is required.
- The calculation uses the configured weights for preparation, homework, phase6 and grade reporting. Missing required evidence, failed source reads and invalid target configurations prevent new writes. Previously attempted transfers are not repeated automatically.
- Pending optional parent samples no longer block a complete weekly calculation. Explicit task reviews and the verification of returned grades still affect the underlying evidence.
- The sidebar shows the calculated limits and actual transfer confirmation status without approval or manual percentage override controls.
- The Monday parent summary includes transfer confirmation status and the applied percentage when available.

## Update

Apply the changed files over v0.2.5 and restart Home Assistant. For each learner, select the combined fulfillment model and activate automatic transfer only after configuring the seven correct Family Link minute entities and daily base times. Disable any other automation that writes the same limits before activation. A complete previous-week observation period is required.
