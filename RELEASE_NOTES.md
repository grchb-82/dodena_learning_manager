# DODENA MATHEMARCH v0.2.10

## Fixes

- Undated Schulmanager homework now respects the configured homework age limit in both source observation and weekly fulfillment. A listing outside every evaluated day's age window no longer creates a phantom obligation.
- An internal observation date no longer makes an old listing relevant to a previous week. Task-free homework categories can be excluded automatically, allowing the remaining relevant categories to determine the Family Link limits.
- Actual deadlines, unresolved ambiguous assignments and conflicting evidence remain protected. Older listings remain in the ledger without being marked as completed; historical coverage is not fabricated.

## Update

Apply the changed files over v0.2.9 and restart Home Assistant. For a previous week with an already saved manual day selection, use **Recalculate and transfer** to apply the corrected result. No homework confirmation or manual exemption is required.
