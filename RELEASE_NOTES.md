# v0.1.7 – Learning Journal and Evidence-Based Preparation Progress

## Fixes

- Preserve observed completed work beyond task-list changes and ownership-ledger cleanup. Reopening a task revokes its previous completion evidence; stale notification replies cannot validate a new completion of the same task.
- Separate topic-specific confidence from overall exam preparation and distinguish recorded effort from learning evidence.
- Include independently reported study in the existing daily workload and session limits.

## Persistent Learning Journal

- Automatically record observed managed study completions, learning methods, topic and exam scope, estimated duration, known completion date and associated feedback.
- Record, correct or remove independent study with reported duration, method, optional exam and topic, and optional self-reported check results. Learners can submit their own study through a uniquely bound Companion App account; external checks and administrative changes require an administrator.
- Keep daily progress snapshots, historical examination records, workload responses and grade links in local storage. The default journal retention is 730 days and is configurable per child.
- Read paginated journal entries with `get_journal`; use `log_study`, `log_own_study`, `update_study`, `delete_study`, `set_journal_topics`, `set_goal_exemption`, `set_journal_retention` and `link_journal_grade` as appropriate.

## Adaptive Preparation

- Track confirmed topics only when explicitly supplied in a calendar description or by an administrator. Where topics are unknown, report generic preparation-process milestones instead of invented curriculum coverage.
- Use preparation progress, worked topics, topics with reported successful checks and topics with reported external checks as distinct indicators. The orientation target progresses toward the day before an exam; actual progress depends on evidence and can decrease when new gaps are reported.
- Close a topic after a successful time-separated check, a reported external check or a justified exemption. General confidence and a single self-check can reduce the immediate workload without claiming complete preparation.
- Use age and school workload limits, rest days and the existing daily task limit. A completed preparation plan requires no additional routine assignments. Gaps do not trigger quota-driven catch-up work.
- Ask about the outcome of short self-checks embedded in suitable study sessions. Positive answers affect the next plan directly; no response is required. Keep confidence and external verification separate.
- When grade-based planning is enabled, comparable archived exams can provide a conservative tie-breaker between suitable active study methods after sufficient observations. This is not a causal assessment and never increases the time allowance.

## Sensors and journal access

- Add optional actual and orientation-target preparation percentage, preparation gap, worked/checked/externally checked topic percentage, open and closed goals, study time today/this week/this month/this school year, completed activities and archived exams.
- The progress sensors display the nearest upcoming exam with individual exam values in their attributes. Unknown topic coverage is unavailable rather than shown as zero. Detailed journal data remains accessible through administrator actions, not large sensor attributes.

## Upgrade notes

Apply this changed-file archive to v0.1.6 and restart Home Assistant. Existing observed completed records are imported when reconciled; previously missing activity or exam metadata cannot be reconstructed. Run `dodena_learning_manager.plan_now` to evaluate the new rules immediately.

Enable journal sensors deliberately if their visibility and Recorder retention are suitable. The journal stores observed completion estimates and reported actual durations separately. A value of 100% indicates the currently required preparation milestones are met, not a validated mastery score or a guaranteed grade.

Use the exam ID returned by `get_journal` for explicit topic, grade and activity links. Calendar topics are recognized only from a single labelled `Themen:`, `Prüfungsstoff:` or `Topics:` line with semicolon-separated items. No actual exam answers are generated or assessed automatically. The notification response remains voluntary and reported by the learner. Historical grade associations are made only when unambiguous or explicitly linked.

The full journal is accessed through actions and sensors; no dedicated frontend card is installed. A separate Companion App user binding is required for learner-owned entry. Local journal retention does not change grade-book, To-do provider or Home Assistant Recorder retention.
