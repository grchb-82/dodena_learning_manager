# v0.1.5 – Exam Reminders, Family Summaries and Planning Transparency

## Fixes

- Do not mark a scheduled planning slot complete when task creation or cleanup remains unconfirmed.
- Distinguish successful empty plans from planning errors and incomplete remote writes.
- Prevent repeated standard notifications after restarts or ambiguous delivery results, and exclude conflicting child and parent recipients.
- Preserve notification settings when editing child and parent profiles.

## Exam Reminders

- Enable integrated exam reminders at configurable intervals of 1–21 days before exams. The default schedule is 21, 14, 7, 3 and 1 day before an exam at 18:00 local time.
- Read each child's configured exam calendar directly and use Schulmanager subject information when available.
- Group each child's reminders into one message and each parent's reminders into one family-wide message.
- Adapt reminder wording to the learning phase, available feedback and workload without assigning extra study tasks.

## Notifications and Summaries

- Optional after-school study-plan messages list confirmed managed tasks after afternoon planning.
- Configure child and parent evening summaries, their send time and optional positive completion summaries.
- Configure each child's participation in exam reminders, after-school messages and evening summaries independently.
- Show explicit missing-source notices in late partial family summaries and persist daily notification attempts.

## Planning Diagnostics

- Expose morning, afternoon, manual and feedback-triggered planning timestamps, next scheduled slot, status and planning reason.
- Provide charged homework minutes, confirmed planned and completed study time, open task counts and upcoming exams.
- Refresh confirmed study progress during normal polling without allocating more work.
- Expose the latest child and parent notification attempt; optionally enable learning and workload feedback sensors.
- Add operational Home Assistant activity entries when the logbook service is available.

## Upgrade Notes

Apply the changed-file archive on top of v0.1.4.2 and restart Home Assistant. Open **Notifications and summaries** in the integration options. Integrated exam reminders and after-school messages are opt-in. Disable the previous external exam-reminder automation before enabling the built-in reminders. Child-specific notification preferences can be edited in each child's configuration.

The default evening summary remains scheduled at 19:00. Reminder and evening times can be configured from 16:00 through 20:30; the existing interactive workload feedback window is separate. A failed or ambiguous standard notification attempt is not automatically repeated that day. A successful Home Assistant action does not guarantee delivery to the phone. Historical date-only planning markers cannot reconstruct earlier exact timestamps. Personal feedback sensors are disabled by default; enable them only when their visibility is appropriate.
