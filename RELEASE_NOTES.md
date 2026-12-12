# v0.1.6 – Cumulative Exam Preparation and Learning Progress

## Fixes

- Avoid relying solely on the most recent session and its review interval when recorded exam preparation is limited.
- Distinguish workload feedback from subject knowledge feedback. A completed task alone is not proof of mastery.
- Preserve observed completed study history and daily effort when a child's personal To-do list changes.
- Provide specific reasons for empty plans, including review spacing, confidence feedback, completed daily work, workload and rest days.

## Adaptive Preparation

- Evaluate completed study minutes, sessions, distinct study days and covered phases for each upcoming exam.
- Four or five days before a major or unclassified exam, limited preparation can trigger a short learning check one day after the previous session. Recognized short tests can keep their normal spacing after substantive practice.
- Respect valid confidence feedback, the existing age and workload allowances, rest days and the daily session cap. No fixed total-minute target or retroactive phase backlog is created.
- Keep preparation evidence tied to the exact exam and content scope. Existing grade-based prioritization and educational-level guidance remain applicable without imposing additional time quotas.

## Preparation Diagnostics

- Add total exam preparation minutes, completed session counts, current learning phase, estimated next study date, preparation status and knowledge status sensors.
- Include per-exam progress and detailed reasons in diagnostic attributes and manual planning responses.
- Update observed preparation progress during regular polling without assigning further tasks.

## Upgrade Notes

Apply the changed-file archive on top of v0.1.5 and restart Home Assistant. The next eligible planning run evaluates the existing task ledger under the new policy. Use `dodena_learning_manager.plan_now` to re-evaluate immediately.

The preparation totals represent planned estimates of observed completed tasks for currently upcoming exams, not measured learning time or a mastery percentage. Unrecorded study is not inferred. Dates of later sessions are estimates subject to future workload and feedback. Preparation and knowledge assessment sensors are disabled by default; enable them deliberately if their visibility is appropriate.
