# v0.1.8 – Timetable Deadlines and Parallel Exam Preparation

## Fixes

- Avoid leaving unprepared exams behind repeatedly prioritized examinations. Eligible deferrals are recorded per exam and content scope and increase priority after two separate days of competition since the last confirmed assignment or completion. Exams tomorrow retain absolute priority.
- Remove technical ownership IDs from confirmed managed To-do descriptions. The exact creation payload and UID must be confirmed before removing the temporary marker. Confirmed tasks use their persisted UID and accepted content signature; ambiguous writes do not trigger duplicate creation.

## Homework Deadlines

- Infer missing deadlines from the next matching timed lesson using WebUntis assignment metadata or the dated Schulmanager homework title. Explicit school deadlines take precedence.
- Skip known cancellations and match recognized subject labels and aliases. Freeze past inferred deadlines and revise future deadlines when a relevant timetable change is visible.
- Apply inferred dates to the homework age filter, daily effort estimate and evening summary. Missing or insufficient timetable data falls back to the existing homework policy; school and copied homework items are not edited.
- Expose inferred deadline counts and dates through the homework effort sensor and manual planning response.

## Parallel Exam Preparation

- Combine exam urgency, actual journal progress, lack of previous preparation and prior eligible deferrals to distribute study across overlapping exam windows.
- Protect a short regular allowance for another eligible exam when budget and daily session slots permit it. Flexible headroom remains restricted to near exams. No new work is forced on rest days, after relief feedback, or beyond workload and session limits.
- Store `deferred_days` and `assignment_days` in each journal exam record. The planning reason `other_exam_priority` identifies a competing exam; repeated planning on the same day does not inflate waiting credit.

## Upgrade Notes

Apply this changed-file archive over v0.1.7.1 and restart Home Assistant. The planner reevaluates the current plan in its next eligible run. `dodena_learning_manager.plan_now` can trigger an immediate reevaluation.

Existing managed To-do entries with confirmable ownership are migrated as they are observed. Older entries without retained ledger records, or entries whose identity cannot be confirmed, are not modified. The marker may remain temporarily until a remote write is confirmed. Do not edit the title, due date or description of managed study tasks manually; conflicting content stops reconciliation to protect unrelated items. Check off the task normally.

Inferred deadlines are based on the calendar data actually exposed by the school integration. Date-only assignment metadata cannot reliably identify a later lesson on the same day. Incomplete historical schedules and unknown subject matches cannot safely reconstruct a missing deadline. The daily high-water homework estimate still protects against assigning additional work after previously observed homework effort.

Back up the integration store and To-do lists before upgrading. An older version expects visible ownership markers; rollback requires restoring matching pre-upgrade data, not merely the older integration files.
