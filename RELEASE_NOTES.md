# DODENA MATHEMARCH v0.2.9

## Fixes

- The combined weekly screen-time calculation automatically excludes homework when a successful current school-source observation and the recorded evidence show no relevant homework obligations. Missing historical homework polling dates alone no longer block a task-free category.
- No manual homework confirmation or change to the configured weights is necessary. Categories with actual obligations remain part of the normalized calculation.
- Previously recorded or unresolved homework obligations remain protected. Invalid or unavailable sources are not treated as empty lists. Missing required evidence in the other learning categories still prevents automatic transfer.
- The calculation records the current observation as its basis without fabricating historical coverage or awarding unproven completion credit. The rule applies to both the automatic transfer and the existing previous-week recalculation.

## Update

Apply the changed files over v0.2.8 and restart Home Assistant. The corrected evaluation applies automatically on subsequent eligible weekly calculations. If a previous-week correction has already been saved, use the existing **Recalculate and transfer** action to apply it; no additional homework exemption or confirmation is needed.
