# DODENA MATHEMARCH v0.2.1

## Fixes

- Reconcile missing homework deadlines with the next matching timetable lesson during recurring obligation refreshes.
- Improve subject matching, support reliable assignment timestamps, and extend future timetable lookup to 56 days.
- Expose unresolved homework deadlines and missing or ambiguous personal copies through deadline synchronization status.

## Features

- Configure a learner's Signal phone number and optional parent recipients in the MATHEMARCH settings.
- Select Companion App, Signal, or both for scheduled learning summaries, exam and grade reminders, and parent notifications.
- Send neutral test messages to saved Signal recipients from the administrator panel.
- Track notification attempts independently per recipient and channel.

## Configuration

- Configure the existing Home Assistant Signal notifier before enabling Signal delivery.
- Use unique international telephone numbers. Companion App remains the default channel.
- Interactive learning feedback is available through the Companion App; Signal-only mode pauses these interactive prompts.
