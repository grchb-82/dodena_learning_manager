# DODENA MATHEMARCH v0.2.1.1

## Fixes

- Repair the startup import failure caused by the missing journal effort interface.
- Restore missing workflow modules and reconcile their dependencies for installations using the v0.2.1 patch without v0.2.0.
- Restore weekly fulfillment, parent checks, grade reporting, persistent study timers and the seven-day learning outlook.
- Reconcile measured study effort and parent-approved combined Family Link adjustments.
- Protect uniquely identified homework and preparation tasks, and improve confirmation of ambiguous completion attempts.
- Restore the fulfillment sensor labels in German and English.

## Installation

This cumulative repair targets the v0.2.1 installation with missing v0.2.0 modules. Copy the included integration files over the existing installation and restart Home Assistant. No intermediate release or integration removal is required. Existing storage and configured profiles are retained. The weekly combined model requires complete observed evidence and parental approval.
