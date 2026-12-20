# DODENA MATHEMARCH v0.1.9

## Fixes

- Apply inferred timetable deadlines to uniquely matched, open personal homework copies without an existing due date.
- Protect explicit school deadlines, manual personal deadlines and ambiguous homework copies from automatic changes.

## Features

- **DODENA MATHEMARCH:** New integration name and native Home Assistant sidebar with a family overview, daily learning plan, learning journal, subject and exam filters, target/actual preparation history and screen-time status.
- **Role-based access:** Administrators manage all profiles; individually authorized learners view and log their own study activities.
- **DODENA phase6:** Optional connection to the independent phase6 integration. Import actual study duration and card counts as cumulative journal records, account for learning time in the daily budget and offer bounded vocabulary practice after exam allocations. Administrators can explicitly associate vocabulary activity with a relevant exam and topic.
- **Family Link:** Optional individual weekly screen-time adjustments on Mondays from 05:00, based on the previous week's complete phase6 progress. Limits are rounded to five minutes, bounded by configured minimums and maximums, and confirmed per day.
- **Sensors:** Optional phase6 learning duration, planned cards, weekly completion and confirmed screen-time totals.

## Configuration

For phase6, install DODENA phase6 v0.1.4 or newer with learning snapshot schema 1, then map the individual profiles and optionally their vocabulary collections in MATHEMARCH's options. Configure learner sidebar access and enable Family Link adjustments only after selecting the seven minute-based target entities and normal daily limits. Disable competing screen-time automations for those targets.

Update the existing `dodena_learning_manager` integration and restart Home Assistant.
