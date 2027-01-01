# DODENA MATHEMARCH

Local, rule-based learning planning for Home Assistant. The integration uses existing school calendars, homework sources, personal To-do lists and notification targets. It creates per-child budget and planning diagnostics sensors, planning buttons and optional grade and feedback sensors, supports scheduled family summaries, opt-in exam reminders and actionable learner feedback, but creates no helpers and does not access school accounts directly.

## Installation

Target platform: Home Assistant Core 2025.12 or newer. Install the WebUntis and/or Schulmanager Online integrations and configure a writable personal To-do list for each child. Local To-do is a suitable choice.

**HACS:** Upload this repository's contents to your own GitHub repository, create release `v1.0.3`, then add its URL to HACS as a custom repository of type Integration. Download the integration and restart Home Assistant. The manifest contains the proposed repository URL `https://github.com/grchb-82/dodena_learning_manager`; change the documentation, issue tracker and code owner if you use a different repository.

**Manual installation:** Copy `custom_components/dodena_learning_manager` to the Home Assistant configuration directory under `custom_components/`, then restart.

Go to **Settings → Devices & services → Add integration → DODENA MATHEMARCH**. Configure the parent devices first, select the school system, then create the first child profile. Open the integration's options to add or edit more children. Enter the child name and optional birthday first, then select sources. Options are available in German and English. Generated task and notification content is German in this release.

## Profile configuration

| Field | Meaning |
|---|---|
| Name | Child's display name, unique within the family. |
| Birthday | Optional ISO date (`YYYY-MM-DD`); automatically updates age band. |
| Age band | Only shown when no birthday is supplied. |
| School system | WebUntis or Schulmanager Online. |
| Exam calendar | Original school exam/works calendar, not a copied family calendar. |
| Timetable calendar | Original lesson calendar. |
| Homework source | WebUntis sensor with the `homeworks` attribute, or Schulmanager homework To-do list. Not required when the homework model is at school. |
| Personal To-do | Separate writable list with create, update, delete, due date and description support. |
| Notification | A `notify.*` entity or existing `notify.mobile_app_*` action; empty disables child push. |
| Time budget override | Normal short-day time guide in minutes; 0 uses age defaults. Other day types scale proportionally. Overrides may reduce the guide but cannot bypass age/day-specific overload protection. |
| Deduct homework | Subtract eligible homework effort from the daily learning budget. Default on. Does not disable the homework source or evening summaries. |
| Maximum homework age | 0, 3, 7, 14 days or `all` (unlimited). Default 7 days; applies even when a personal copy exists. |
| Include undated homework | Include work without an original school due or recognized listing date. Default off. |
| Subjects not taken | Subjects that this child does not attend although the school lists their homework for the whole class, separated by commas, for example `ev. Religion, Ethik`. Their homework and exams are ignored in planning, summaries and weekly fulfillment. Case, spaces and punctuation do not matter. Also available in the sidebar under **Settings → Learning budget & fulfillment**. |
| Grade planning | Optional: use actual grades and target grades when prioritizing upcoming exams. Default off. |

### School and learning profiles

| Field | Meaning |
|---|---|
| School-day model | Automatic, half-day or full-day school. Actual timetable times inform all three modes. |
| Fallback school/care minutes | 0 = automatic: 360 minutes for a weekday with no lesson data, 480 minutes for full-day. A full-day weekday uses this care-duration floor even if the lesson calendar is shorter. Adjust the floor to match actual care. |
| Homework model | At home (100% estimate), mixed (configurable percentage, default 50%), or at school (no home homework source required, read or charged). |
| School type | Primary, basic secondary, intermediate secondary, community school, Gymnasium, vocational Gymnasium, other or unspecified. |
| Class year | 0 = unspecified, otherwise 1–13. |
| Educational level | Automatic, primary, G, M, E or upper secondary. Sets learning-method guidance and contributes to the optional bounded budget suggestion. |
| Subject levels | Optional assignments such as `Mathematik=G; Französisch=E`. Use actual school subjects, G/M/E, separated by semicolons or newlines. An unambiguous subject-specific level overrides the general profile. |
| Time strategy | Flexible (default) or strict. Strict does not exceed the adjusted guide. Flexible permits bounded additional time for near exams on suitable days. |
| Weekly rest day | Automatic (Sunday off if sessions were planned or completed on all six previous days), fixed Saturday, fixed Sunday or none. |
| Session feedback | Optional three-button learner response following completed owned study sessions. Default off. |
| Workload feedback | Optional evening self-assessment on learning days, default off; frequency defaults to at most three times per week. |
| Adapt plans from feedback | Default on when feedback is enabled. Re-evaluates study needs immediately after an accepted reply. |
| Parent help notification | Optional notification when the child explicitly requests help. Default off. |
| Feedback HA user ID | Optional explicit 32-character hexadecimal user ID. Otherwise the registered Mobile App user is used when available. |

A successfully read timetable without lessons has zero school minutes; this does not prove a general exemption from learning. A failed calendar read stops planning. On weekdays with confirmed lessons, full-day mode uses the configured care floor because homework supervision and care can be missing from the lesson calendar. A configured school holiday also has zero school minutes. In automatic or half-day mode actual shorter lesson spans reduce estimated school load. In full-day mode adjust the care floor when it does not reflect the child's actual schedule.

Parent targets are comma-separated notify entity IDs or legacy mobile-app actions. Do not assign a child's device as a parent target. The integration checks exact identifiers and aliases resolved to the same loaded Mobile App registration.

## Daily planning

| Time | Behavior |
|---|---|
| 06:30 | Compute each child's study plan. |
| 30 min after the last lesson (not before 11:00) | Replan, accounting for homework changes and completed work. On days without lessons, replan around 15:30; full-day weekdays after the later of actual lesson end and estimated care end (default around 16:30). Optionally send the child a combined list of confirmed open learning tasks after the afternoon plan. The check runs on a five-minute timer; there is no new automatic learning plan after 18:30. |
| Every 5 min, 07:00–20:30 | When enabled, observe completion of owned tasks for optional feedback. At 19:00–20:30, eligible workload questions may be sent. Accepted replies can trigger immediate re-evaluation at any time, without adding work. |
| 18:00 (configurable) | Optional grouped exam reminders for children and parent devices on selected days before exams. |
| 19:00 (configurable) | Send relevant open school tasks to each child and a combined family summary to parent devices. Optional positive summaries after observed study completions. No push if there is nothing to report. Missing sources can be re-read until 21:00; partial family summaries are allowed after 20:30. |

After a restart, missed planning is caught up within the planning window. Notifications are caught up only within their configured same-day windows. HA's configured time zone is used. There is no midnight job; carryover is resolved during the next planning run. A notification attempt is persisted before delivery; ambiguous or failed sends are not blindly repeated. The afternoon slot is not marked complete while managed task writes or cleanup remain unconfirmed.

### Preparation phases

| Days until exam | Phase | Examples |
|---|---|---|
| 21–15 | Orientation | Clarify scope, check materials, split topics, note questions. |
| 14–8 | Development | Work through content, summarize, do initial exercises. |
| 7–4 | Practice | Recall without notes, solve problems and correct errors. |
| 3–2 | Consolidation | Short practice test, targeted gaps, ask someone to quiz you. |
| 1 | Review | Short review and pack materials. |
| 0 / past | No study session | Remove related open owned tasks during reconciliation; keep completed items. |

A session is generated only when due for the current phase and when genuine exam-related work fits the age/day-specific allowance. Baseline spacing after a completed session: 4 days in orientation, 3 in development, 2 in practice, and 1 in consolidation/review. Baseline durations are 5, 10, 15, 20 and 10 minutes, scaled by the age-specific session cap; the oldest group receives five extra minutes in development, practice and consolidation. The final day is deliberately short. These are conservative planning heuristics, not measured durations or universal pedagogical prescriptions. There is no second pass to fill unused minutes.

The planner also considers the accumulated, exam-specific preparation evidence. Four or five days before a major or unclassified exam, a single previous day of preparation, very brief recorded effort, or missing substantive practice can justify a shorter learning check one day after the last session. The check is capped at 10 minutes for ages 6–9 and 15 minutes otherwise, within the existing day and session allowances. A recognized short test can retain normal spacing after one substantive practice day. No missing phase is assigned retroactively; no total-minute quota is enforced. Valid confidence feedback takes precedence over thin recorded preparation. Daily workload feedback is not evidence of subject mastery. The number of recorded sessions, minutes, distinct days and completed phases are descriptive, not a measure of mastery.

One unfinished owned task per exam is reused if it remains useful. No-longer-needed or unallocated open owned tasks are removed, rather than moved into an ever-growing backlog. Completed To-do items are retained; their local records support spaced learning and are pruned 90 days after the exam, without deleting completed list items. Phase transitions may replace obsolete open sessions, with a reminder about unfinished material. The exam's supplied description is included; the integration does not invent exam topics. The next day's lessons may supply a prompt to prepare questions. Level-specific instructions range from guided basic examples to independent transfer and reasoning; they do not increase the time allocation.

### Default total time guide (homework + preparation, minutes)

| Age | Up to 4 h school | >4–6 h | >6–8 h | >8 h | Saturday | Sunday | Maximum extra on suitable days | Max session | Max sessions/day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6–9 | 30 | 25 | 15 | 10 | 20 | 10 | 5 | 10 | 1 |
| 10–12 | 45 | 40 | 25 | 15 | 30 | 15 | 10 | 15 | 2 |
| 13–15 | 60 | 50 | 30 | 20 | 40 | 20 | 15 | 20 | 2 |
| 16–18 | 90 | 75 | 45 | 30 | 60 | 30 | 20 | 30 | 3 |

The table is a guide, not a daily minimum. The school span includes breaks between lessons and recognized care events; cancelled and all-day events are excluded. Ending at or after 15:00 also lowers the weekday guide to at most the >6–8-hour allowance. Flexible headroom is available only for exams within seven days, on suitable shorter days, not on long/full-day school days or Sundays. A high legacy time override is capped by the age/day-specific guide, and lower overrides reduce it proportionally. When homework and completed or retained study already exceed the ceiling, the manager does not create further mandatory study sessions; original homework is neither removed nor marked complete. Repeated overload is reported in the parent evening summary, at most once per child/parent per seven days. The rest-day setting suppresses new sessions but cannot remove unresolved tasks safely.

The integration estimates homework duration using simple text rules, e.g. signatures 2 min, vocabulary 10 min, worksheets 15 min and essays 30 min. In mixed mode only the configured fraction (rounded up) is charged to the home allowance. It retains the highest observed daily charged estimate under the same homework policy so checking off homework does not automatically create extra study time. The old estimate is invalidated on the first successful plan after upgrading to v0.1.4 or changing the source, target or filter/model policy. An explicit manual reset replaces the stored estimate with the currently eligible remaining work, so it may free time already spent on homework; use it to correct overestimates. Newly observed completion without a reliable timestamp is charged on the observation day. These are estimates, not measured durations.

Dated homework due by tomorrow is considered for planning. Evening summaries include only tasks due today or earlier, plus eligible undated work. For Schulmanager, a leading `[YYYY-MM-DD]` or `[DD.MM.YYYY]` date in the homework title is treated as a listing date, not a confirmed deadline. A structured school due date takes precedence. The oldest included date is today minus the configured age limit (inclusive); `0` includes only current work and tomorrow's actual deadlines. `all` removes the age limit but does not enable undated work. An exact personal homework ID marker can confirm completion or supply a unique due date for scheduling when neither a school due date nor an inferred deadline exists; it cannot bypass the school age or undated filter. Future listing dates without a due date are excluded. When no explicit deadline exists, the manager tries to infer the next matching subject lesson from the assignment/listing date; see the deadline rules below. If no recognized date or usable lesson is available, the existing undated policy applies. Original school homework is never modified or deleted. Existing uniquely matched personal copies can receive inferred deadlines.

Existing profiles with the former backlog option off use a seven-day limit and exclude undated work automatically. Profiles with the option explicitly on map to unlimited age and inclusion of undated homework until edited. Both options can be changed independently. Switching off deduction affects only the time charged against the learning budget; school-source validation and filtered evening summaries remain active when homework is done at home or mixed. This intentionally opts out of homework-based overload protection. School-only mode skips the homework source entirely. Old entries remain in the original and copied lists.

Schulmanager exam descriptions are parsed for explicit `Fach:` and `Art:` lines. A unique subject is used for task titles, study hints, timetable matching and grade matching; the original calendar title and exam identity are retained. The assessment type is included in task details. Missing or ambiguous fields fall back to the original title.


### Actionable learner feedback

Enable the desired feedback switches in the child profile. Use a single notification recipient: a Mobile App `notify.*` entity or an existing `notify.mobile_app_*` action (Android or iOS). The registered device route is resolved automatically to send interactive feedback. Generic notify entities without a Mobile App registration cannot send feedback. On upgrade, a legacy feedback-only target is moved to the notification field; if two different legacy targets cannot be verified as the same registration, feedback is disabled until you review the recipient and enable it again. See the [Companion documentation](https://companion.home-assistant.io/docs/notifications/actionable-notifications/).

After an owned learning session is observed as completed, the learner can choose **Kann ich sicher** (secure), **Muss ich noch üben** (practice), or **Ich brauche Hilfe** (help). Responses are tied to the exact session, exam and supplied content scope. A secure reply immediately re-evaluates the plan, skips near-term repetition for at least 2–3 days (or the longer baseline interval), and allows only a short check later if needed. No replacement tasks are created to fill freed time. A practice reply shortens the repetition interval where appropriate and focuses on uncertain material; help requests use shorter, guided exercises and can notify the configured parent devices. The planner does not infer mastery of an entire subject from a single answer. A changed exam description invalidates the old feedback scope. Legacy sessions without the new content scope may need a fresh planned session before scope-specific adaptation applies.

The optional workload question offers **Zu wenig**, **Genau richtig**, or **Zu viel**. A current-day `over` response reduces the guide, ceiling and planned session durations to 75% (session durations round down to five-minute blocks). Two of the latest three workload responses indicating overload within fourteen days reduce them to 80%. Later responses can restore the standard allowance; `under` does not generate arbitrary additional work. Repeated estimated or reported overload prompts a parent summary reminder. It states on which days the child answered **Zu viel** and on which days more was due than the learning budget allows. Feedback is an indication of the child's experience, not a diagnosis or verified mastery. Grade priorities remain a separate optional input and never increase the time allowance.

The combined limit is two feedback prompts per day. Only current-day observed completions and eligible learning days trigger prompts. No new feedback prompts are sent outside 07:00–20:30, and unanswered prompts are not repeated. The selected workload frequency is also capped per week. Ordinary evening reminders are separate. A response remains valid for 24 hours; one-time random action IDs, profile/recipient checks and optional user-ID binding protect against duplicate and misdirected replies. Replies use the `mobile_app_notification_action` event. If neither an explicit user ID nor a registration user is available, the action ID is a capability token rather than proof of identity; HA users with access to notification traces/events may see it. Use individual HA accounts and leave the expected ID empty to use the registered user, or set an explicit binding. Pending requests from before this hotfix are invalidated; accepted feedback history is retained. Companion delivery and event user IDs depend on the phone and HA installation.

Feedback is stored locally for 90 days, including on removed profiles while the integration is running; expired pending requests are pruned. Feedback events immediately re-evaluate existing tasks under the same planner lock. The immediate pass never adds work, and after a positive/overload reply to an already planned day, further same-day planning does not fill the freed slots. A reply received before the first normal plan of the day does not suppress valid work for other subjects. If source data is temporarily unavailable, the response is retained and applied on the next successful plan. No external learning service is used. The latest learning and workload answers can be shown through opt-in feedback sensors; detailed feedback history remains local. Parent help/overload summaries and notifications can still be visible on phones and in HA history.

### Manual planning and source refresh

Use **Developer tools → Actions → DODENA MATHEMARCH: Run learning plan now**, or press **Run learning plan now** on a child device or the **DODENA MATHEMARCH** family device. Direct user calls require administrator access; Home Assistant automations may call the actions as usual.

```yaml
action: dodena_learning_manager.plan_now
data:
  child: Lukas
response_variable: learning_plan
```

Use the configured child name or stable profile ID. Omit `child` (or omit the entire `data` block) to run for all children. An unknown, empty or ambiguous selector is rejected. Manual planning uses the same planner, ownership ledger, homework estimate and age-based budget as automatic planning. It reads current source data and bypasses the time window and daily scheduling markers, but does not reset or consume the scheduled planning slots or send push notifications. Overlapping manual runs are serialized with scheduled planning and grade changes. It creates preparation tasks only for eligible upcoming exams, not copies of school homework.

To correct an inflated stored homework estimate, run the planner with an explicit reset:

```yaml
action: dodena_learning_manager.plan_now
data:
  child: Lukas
  reset_homework: true
```

The reset applies to the selected child (or all children if omitted) after valid source reads, preserves the task ledger and completed study time, and sends no notifications. A regular planning button or action does not reset the daily estimate. An administrator may use this option to correct an overestimate, not to measure actual time spent.

```yaml
action: dodena_learning_manager.refresh_sources
data:
  child: Lukas
response_variable: refreshed_sources
```

`refresh_sources` requests `homeassistant.update_entity` on the selected child's configured timetable, exam calendar and applicable homework source, then reads and validates them. School-only homework sources are skipped. It does not write To-do items, planning state or notifications. The upstream integration controls whether a fresh remote fetch occurs; a successful read does not prove that the remote data changed. To refresh and plan, call these actions in sequence.

Optional response data has a `children` list with profile IDs and `status` (`ok` or `error`). A failed child's operation does not prevent attempts for other children. Without a response request, the action reports an error if any child fails or if task creation due today remains unconfirmed. Planning responses include `budget_minutes`, `homework_minutes`, `completed_minutes`, `reserved_minutes`, `available_minutes` (before allocating new work), `upcoming_exams`, `allocated_minutes` (proposed), `confirmed_open_today` (confirmed owned open tasks due today or earlier) and `unconfirmed_writes` (unconfirmed creations due today or earlier). Additional fields are `homework_counts` (total, included, ignored_old, ignored_undated, ignored_future, completed, duplicate and empty), `homework_current_minutes` (currently eligible estimate before deduction), `homework_deducted`, `homework_max_age`, `homework_include_undated` and `planning_reason`. `homework_minutes` is the actual charged estimate, which can exceed the current estimate until reset or day rollover. Planning reasons include `allocated`, `no_upcoming_exams`, `homework_budget_exhausted` (less than five minutes remain after homework), `insufficient_budget`, `no_eligible_sessions`, `rest_day`, `task_cleanup_unconfirmed` and `task_write_unconfirmed`. New fields include `planning_ceiling_minutes`, `school_minutes`, `timetable_fallback`, `rest_day`, `overload`, `workload_factor`, `max_daily_sessions` and `unconfirmed_cleanup`. `budget_minutes` is the adjusted guide, `planning_ceiling_minutes` the guarded upper bound; unused time is not a target. The count of confirmed open tasks is authoritative for the final To-do list. Failed input reads return a source-specific reason: `timetable_source_failed`, `exam_source_failed`, `homework_source_failed` or `personal_todo_source_failed`; other failures return `source_or_planning_failed`. A refresh response includes `lesson_events`, `upcoming_exams`, `homework_records` and `homework_source_counts` (before applying personal-list completion), not school content. An upstream failure or uncertain write can leave partial changes; the planner keeps its ownership ledger and does not blindly duplicate entries.

Retained tasks from temporarily missing exams or unconfirmed previous-phase deletion reserve their outstanding time and task slots, including future-due work. Unconfirmed updates retain the previous confirmed duration and a durable proposal until reconciled. New sessions for an exam may be delayed while an earlier phase is unresolved. Existing work that is retained for safety may itself already exceed the current budget; the planner does not add more learning time in that case.

## Grade book

Open **Settings → Devices & services → DODENA MATHEMARCH → Configure → Manage grades**, select a child, then add, edit or delete grades, set a target, configure a subject's weighting or open the grade summary for a school year or half. The same grade book is available in **MATHEMARCH → Grades** to administrators and assigned guardians. Learners can read their own grades. Choose grades (1–6, decimal comma/period and +/−) or points (0–100) explicitly. The grade date cannot be in the future. Enter the exam title manually or leave it empty; a new classwork grade is linked to a unique same-day matching exam when available. Otherwise the grade is saved without a link. Other assessment types do not require a calendar entry.

Default classwork weight is 2; tests, oral work, presentations, practical work and other grades default to 1. Set a per-subject/per-type weight, or override the weight on an individual grade. A weight of 0 resets a subject/type override; target 0 removes the target. Existing grades without an individual override use the current subject/type weight. Averages are weighted per subject; the overall mean gives each graded subject equal weight. These values are estimates, not official report-card grades.

School periods use fixed defaults: September 1 starts the school year, February 1 starts its second half. Historical grades remain accessible by school year and half. Monthly trends are cumulative weighted subject averages. Target grades and weights apply across years. Known subject abbreviations are normalized; ambiguous exam titles do not receive a grade-based priority adjustment. When enabled in the profile, grades influence priority within exam urgency bands, never increase the daily budget or supersede an exam tomorrow. Without a target, grades worse than 3 receive additional priority. Changes take effect during the next scheduled planning pass.

### School-specific assessment rules

Open **MATHEMARCH → Settings → Assessment system of the school** (German:
**Einstellungen → Bewertungssystem der Schule**). Assign the actual school
name to each child; the same name (case-insensitive) shares a single rule.
New community-school assignments default to points, other schools to grades.
Unassigned profiles use traditional grades and the standard IHK points table
when points are selected. Choose the school's default scale and, if required,
adjust the sign offset (default ±0.3). For example, 2+ = 1.7 and 2− = 2.3;
decimal grades such as 2,45 retain their precision. Values are bounded to 1–6.

The default points conversion uses the published [IHK examination grading
key](https://www.ihk.de/heilbronn-franken/produktmarken/bildung/pruefung/notenschluessel-pruefungen-4810540)
with tenth-grade values for integer scores. Examples: 100 → 1.0, 92 → 1.4,
85 → 2.0, 70 → 3.2 and 50 → 4.4. Fractional point scores interpolate
between adjacent integer results; this interpolation is a MATHEMARCH convention.
A school may instead enter custom minimum-score bands, one per line,
e.g. `90=1`, `75=2`, `60=3`, `45=4`, `20=5`, `0=6`.
Bands must cover zero and preserve the better-grade/higher-points ordering.
Leaving the list empty selects IHK. Choose the appropriate school-specific
key instead if the actual school uses different boundaries.

Optional advanced subject/level rules are a JSON list, e.g.
`[{"subject":"Mathe","level":"E","scale":"points","trend_step":0.25}]`.
A rule can contain subject, level (G/M/E), scale, trend_step and point_bands;
a subject or level is required. Subject+level overrides subject, which overrides
level, which overrides school defaults. Custom bands are arrays of
`[minimum_points, grade]` pairs. Grade reports default to the applicable rule;
for manual grade entries select the scale explicitly.

The original input, scale, normalized grade and grading rule are stored with
each new assessment. Historical grade values are not automatically recalculated
when a school changes its key. Weighted averages and trends, target comparisons
and optional grade-based prioritization use the normalized value, not raw
points. Confirming a grade report keeps its original assessment; conflicting
existing exam grades must be reconciled instead of silently overwritten. Only
the completion of grade reporting, not the result, affects screen-time fulfillment.

### Entities and actions

Each child has a device and a learning-budget sensor (minutes, age band, and whether today's timetable was confirmed). It also exposes the adjusted planning ceiling, school duration, rest-day and overload flags. Until today's planning runs it shows a conservative fallback/weekend estimate. Enable the **Grade average** sensor manually if you want to display the current school-year average, per-subject targets, counts and trends on a dashboard. It is disabled by default because HA entity states can be visible to other users and stored in Recorder. No private dashboard/card is created. Administrators can use the integration options or these actions under Developer tools → Actions:

| Action | Fields |
|---|---|
| `dodena_learning_manager.add_grade` | child, subject, date, kind, grade; optional scale, weight, exam, note |
| `dodena_learning_manager.update_grade` | same fields plus grade_id (replaces the full record) |
| `dodena_learning_manager.delete_grade` | child, grade_id |
| `dodena_learning_manager.set_target` | child, subject, target |
| `dodena_learning_manager.set_weight` | child, subject, kind, weight |
| `dodena_learning_manager.get_grades` | child; optional school_year (`2026/2027`) and half (`1` or `2`); returns grade IDs, entries and summaries |

`child` accepts the configured name or stable ID. `kind` is one of `exam`, `test`, `oral`, `presentation`, `practical`, `other`. Example:

```yaml
action: dodena_learning_manager.add_grade
data:
  child: Example child
  subject: Mathematik
  date: "2026-12-10"
  kind: exam
  grade: "2,5"
```

Native Home Assistant grade actions are admin-only (trusted HA system automations can also call them). For points, pass `scale: points`; an omitted scale means traditional grades. Assigned guardians use the authenticated MATHEMARCH panel instead of native actions. Do not expose grade-entry scripts to untrusted users. Individual notes and grades remain in private local integration storage, not sensor attributes. Action data and enabled sensors may still appear in HA logs, traces or history depending on configuration. Removing a child retains its local ledger and grade history; uninstalling the integration removes the private store. Back up HA before an upgrade.

## Branding

The supplied DODENA icon and light/dark wordmarks are bundled in `brand/` at standard and high-resolution sizes. Home Assistant 2026.3+ serves these files locally; older supported versions can run the integration without local branding. The Home Assistant frontend controls the exact logo placement.

## Safety and data handling

- All reads and writes use Home Assistant's documented calendar, To-do and notify actions. No external API or AI service is contacted by this integration.
- The original school sources are read-only to the manager. Only the configured personal To-do targets receive write actions.
- Each managed entry has a locally persisted ownership ledger. New entries use a temporary per-family/per-child marker until the exact payload and UID are confirmed. Confirmed entries keep only the human-readable description; subsequent updates and deletion require the stored UID and accepted content signature (or a durable pending update). Duplicate markers, conflicting UIDs, unexpected payload edits and UID/title collisions stop reconciliation.
- Invalid or unavailable sources abort a child's planning before changes. A different child's planning is attempted independently. A missing future exam must remain absent on a successful read on a later calendar day before its tasks are removed; open tasks for known expired exams are removed following a successful source read; completed items remain. Shifted exams are identified by their title/start/end, because standard calendar actions do not guarantee a stable exam ID. A shifted exam may have an old and new task temporarily. An upstream integration that incorrectly returns valid but incomplete or empty results on successive days cannot be detected reliably.
- The ledger and send receipts survive routine restarts. On an ambiguous create result, no blind retry is made until the item is confirmed. Expired unresolved creations are retained as local tombstones for 90 days, but stop reserving future study time after the exam day if still absent. To-do updates are confirmed by a fresh read before committing the revised task duration. Exactly-once delivery is not guaranteed if a remote write is delayed, HA stops between a push and storing its receipt, or another client edits a list concurrently. A service success is not a phone delivery receipt.
- On a target change, confirmed open owned tasks are cleaned up from the old list during planning only if that list is no longer assigned as any child's source or target. Completed, unconfirmed, unavailable or protected entries are retained. Profile removal leaves old entries in place. Uninstalling removes private storage but not To-do entries.
- No dashboard or helpers are created. Configured birthdays and the task ledger are local HA configuration/storage data, not encrypted by this integration; protect HA access and backups. Pushes go through the selected existing notification system and may be visible on a lock screen.

## Scope

Existing family-calendar synchronization and homework-copy automations can continue running alongside MATHEMARCH. The optional built-in exam reminders replace a separate scheduled reminder automation; do not enable both. The manager owns preparation tasks, optional learner-feedback prompts and configured notifications and summaries. It does not write calendar events or sync homework completion back to school systems. Measured learning time is imported from phase6 when configured.


## Notifications and summaries (v0.1.5)

Upgrade by applying the v0.1.5 changed-file archive **on top of v0.1.4.2**, preserving the repository's existing files and paths. Restart Home Assistant. Open the integration options and choose **Notifications and summaries**.

| Setting | Default |
| --- | --- |
| Exam reminders | Off (enable after disabling the old automation) |
| Remind children / parents | On / on, subject to the main reminder switch |
| Days before exams | 21, 14, 7, 3, 1 (comma-separated, unique integers 1–21) |
| Reminder time | 18:00 local |
| Study plan after school | Off (optional) |
| Evening summary for children / parents | On / on |
| Evening summary time | 19:00 local |
| Positive summary | Off (optional) |

Reminder and evening times accept HH:MM from 16:00 through 20:30. Workload feedback retains its separate 19:00–20:30 window and existing per-child feedback quota. Child profiles can independently opt out of exam reminders, after-school summaries and evening summaries; parental summaries are controlled by the family switches. Existing parent and child notification recipients are reused. Only one standard summary or reminder of each kind per recipient is attempted each day; multiple exams and children are grouped. An existing mobile-app action and its matching notification entity are treated as the same registered device where resolvable. Conflicting child/parent assignments are excluded. There is no attempt to infer members of external generic notify groups; use individual recipients for privacy.

Exam reminders read each child's configured **exam calendar directly**, not the family calendar. Cancelled and duplicate events are filtered, and Schulmanager subject descriptions are used when available. They reflect the current phase, valid learner feedback or overload/rest information; they do not assign extra tasks or force additional study time. Parents receive one grouped reminder per configured device, not one notification per exam. Children only receive their own reminders. No reminder is sent for an empty matching exam list. When a school source is unavailable, the successful child reminders can still be sent; the parent summary waits for complete data until 20:30, then explicitly reports unavailable sources. Messages are bounded in length.

After-school summaries require a confirmed afternoon planning slot and are limited to confirmed, managed open learning tasks due by that day. There is no message when no such work exists. Evening summaries include filtered relevant homework and managed open study tasks; completed study sessions can be counted. Optional positive summaries require actual observed study completion and no relevant open work, not merely an empty school calendar. No separate homework-completion congratulation is inferred from old source records.

Receipts are persisted before sending to avoid repeated pushes on restart or after a timeout. An accepted send means the HA notification action returned successfully, not that the phone displayed the message. An unconfirmed attempt is visible in the diagnostic sensor; it is not retried that day. Empty summaries are considered evaluated for the day, so later-added events will be evaluated on the next eligible day. The old external exam automation must be disabled manually; this integration does not control it or deduplicate messages sent by other automations.

## Planning diagnostics and activity

Each child's device now has timestamps for morning, afternoon, manual and feedback-triggered planning attempts, the next pending scheduled slot, status and reason, charged homework effort, confirmed open study minutes/tasks, completed study minutes, upcoming exams and the last child notification. The family device exposes the last parent-notification attempt. A scheduled slot can be overdue or estimated; it is not a guaranteed future execution time. Historical v0.1.4.2 date-only markers cannot reconstruct exact past timestamps, so those sensors start unknown until actual planning occurs. The next afternoon slot uses the latest timetable read and configured care floor; it is provisional when the timetable is missing.

The status distinguishes successful plans, including legitimately empty plans, unconfirmed task changes, failed input/plan stages and interrupted runs. Plan-derived values are for today's latest recorded plan. Open study task counts and minutes and completed study minutes are refreshed by normal five-minute polling without creating assignments. The values carry snapshot timestamps and a stale flag when progress cannot be confirmed. Charged homework minutes remain estimates from the latest plan; they are not measured time. The two personal feedback sensors are disabled by default; enable them deliberately if other HA users may see the data. Operational activity is added to the HA logbook when its service and the corresponding entity are available. Activity messages contain status codes but no grade values, assignment text or feedback payloads. Parent-notification diagnostics refer to the latest recipient attempt, not a delivery confirmation for all phones.


## Exam preparation overview (v0.1.6)

Apply the v0.1.6 changed-file archive on top of v0.1.5 and restart Home Assistant. Existing managed task history is reused; the next eligible planning run re-evaluates today's work once under the new preparation policy. A manual `dodena_learning_manager.plan_now` can also be used. No reset of the local store is necessary.

Each child's device adds six sensors:

| Sensor | Meaning |
|---|---|
| Total exam preparation | Estimated minutes from completed managed sessions for currently upcoming exams; per-exam details in `exams` attributes. |
| Completed exam study sessions | Number of recorded completed sessions for upcoming exams. |
| Current study phase | Common current phase, or multiple phases. |
| Next estimated study session | Earliest date of a confirmed open session due today or a pedagogical estimate for a later day; no guarantee of future allocation. |
| Preparation status | Descriptive evidence/feedback category; disabled by default. |
| Knowledge status | Recent valid session feedback, unknown without it; disabled by default. |

Totals are for upcoming exams in the 21-day planning window, not a lifetime total. Per-exam records are separated by calendar identity and supplied content scope. Older completed sessions without a scope can contribute only to the same exam identity. Confirmed completed evidence survives personal-list changes; open-task writes remain restricted to their configured targets. Previous source data, untracked study, and exact mastery cannot be reconstructed. Completion minutes are the planned estimates, not measured durations. Preparation sensors update after a plan and on normal progress polling; they are unknown until a current-day plan has produced a snapshot. Later-date estimates use current evidence and explicit rest days; future homework, school load, automatic rest decisions and new feedback can change the outcome. The detailed planning reason includes per-exam explanations, including review spacing, completed daily work, confidence feedback, workload, rest, task limits and deferred work. No extra tasks are created by diagnostic polling.

Preparation and knowledge assessments are opt-in sensor entities. Other diagnostic sensors can expose subjects, dates, preparation counts and planning reason codes to HA users and Recorder. Enable or disable these according to your household's privacy needs. Grade-based prioritization continues to be optional; grades and educational levels do not create a mandatory time quota.


## Learning journal and preparation progress (v0.1.7)

The journal records **observed** managed task completions independently of the personal To-do list. Reopening an item invalidates its previous evidence; deleting an uncompleted task does not count as study. Existing completed records are imported when available. It cannot reconstruct old deleted or unobserved completions, unknown subjects/methods, or missing historical exam metadata. Managed durations are estimates; manually logged durations are reported actual minutes, not measured by a timer. The journal uses the same private local integration store. Daily progress snapshots are recorded on actual planning/observation days, not fabricated for missed days. An exam is archived by date; this does not prove attendance. A changed exam identity or content scope does not inherit mastery automatically.

Under **Developer tools → Actions**, administrators can read the journal and manage its data:

```yaml
action: dodena_learning_manager.get_journal
data:
  child: Lukas
  limit: 50
```

The response contains exam IDs, activity IDs, totals and grade links. Add `exam_id` to retrieve one exam and its daily progress history. Use `offset` and `limit` (1–100) for pages. Full data is not exposed as entity attributes. `method_comparisons` reports descriptive grade averages for comparable archived examinations; methods may overlap and these data do not establish causality.

```yaml
action: dodena_learning_manager.set_journal_topics
data:
  child: Lukas
  exam_id: YOUR_JOURNAL_EXAM_ID
  topics: "Vokabeln Kapitel 3; Grammatik Kapitel 3"
```

Replace these example topics with the teacher's actual syllabus. The integration also recognizes a single explicit `Themen:`, `Prüfungsstoff:` or `Topics:` line in the calendar description; separate topics with semicolons. It does not infer a curriculum from subject names. Use `set_goal_exemption` with `exam_id`, `topic` and a documented `reason` to exclude an unnecessary topic, or an empty reason to revoke the exemption. An exemption is not recorded as performed work.

```yaml
action: dodena_learning_manager.log_study
data:
  child: Lukas
  subject: Französisch
  date: "2026-12-12"
  minutes: 12
  method: retrieval
  exam_id: YOUR_JOURNAL_EXAM_ID
  topic: Vokabeln Kapitel 3
  evidence_type: self_check
  correct: 5
  questions: 5
```

Omit `exam_id` for independent subject study without a specific exam; it still contributes to today's workload. Omit scores and use `answer: secure`, `practice`, `help` or `unknown` as appropriate. `confidence` is a subjective estimate, `self_check` a learner-reported check and `external_check` an administrator-reported external check. Optional `activity_id` beginning with `manual_` is an idempotency key. `update_study` replaces the manual entry using the same fields and its ID; `delete_study` removes a manual entry, not a school or managed task. The `log_own_study` action permits authenticated learners to record their own study only if the selected child's verified Companion App registration belongs to that unique Home Assistant user; it cannot report external checks or read other children's journals. A dashboard form can call that action with the authenticated user's context; the MATHEMARCH sidebar also provides learner entry.

From v0.1.7.1, corrections and deletions of manually recorded activities are reflected in the daily workload and session counts on the next planning or progress reconciliation. Previously charged entries for another date are removed from today’s allowance. Correcting a journal entry does not automatically create replacement assignments. Managed task effort already observed today is still reserved to protect against over-allocation.

Use `set_journal_retention` (`child`, `days`, 30–1095; default 730 days) for the journal's rolling retention. Other HA stores and existing ownership records have independent lifecycles; lowering retention is not a global deletion of school or Recorder data. Use `link_journal_grade` with `child`, `exam_id`, `grade_id` to link a matching grade explicitly; an empty grade ID removes the explicit link. Grade entry is still managed in the grade book. Archived results do not retroactively change recorded study. An optional method preference when grade-based planning is enabled requires at least three comparable graded exams for each of two suitable methods and a difference of at least half a grade point. This is a conservative observational tie-breaker, not evidence of cause, and does not increase duration.

### Progress indicators

- Actual preparation percentage describes the currently required process/goal milestones, not knowledge mastery. For explicit topics, three milestones per topic represent work, substantive practice/reported check and confirmation. A successful delayed self-check or reported external check can close a goal; justified exemptions close goals without inventing work. New gaps can reopen them. For unknown topics, four generic process milestones replace topic-specific percentages; a single completed task or confidence reply is not confirmation of the entire syllabus.
- The orientation target starts from the first observed preparation day (at most 21 days before the exam), reaches 100% on the day before the exam and never creates a compulsory backlog. The actual percentage never increases solely because time passes. It may remain below 100% at the exam.
- Enable the journal sensors in the child's device entity registry. They are disabled by default to avoid exposing personal data. Progress sensors show the nearest upcoming exam and bounded per-exam values in attributes; topic percentages are unavailable when topics are unknown. Weekly/monthly/school-year totals are recorded minutes, not performance rankings.
- Feedback uses at most three actionable buttons for Android compatibility. For suitable retrieval/application/review tasks a short self-check is included in the allocated time, and the notification asks for the reported result; it is not an extra exercise or an automatically graded test. No reply is necessary. Immediate replanning never fills the freed space with new assignments. Existing age, timetable, homework, overload and rest-day constraints still apply.


## Timetable deadlines and parallel exam preparation (v0.1.8)

### Homework deadlines

Explicit school deadlines are authoritative. For homework without one, WebUntis `date_assigned` and `subject`, or the dated Schulmanager homework title and subject, provide an anchor for the next matching timed lesson. Before the timetable, a deadline written in the text counts, for example `Abgabe am 29.01.2027`, `bis Mo, 18.01.` or `bis zum 18. Januar`. Without a year it is the next such date after the assignment; a wrong weekday, several different dates or a date more than 180 days ahead are not accepted. Known subject aliases are matched exactly, not by arbitrary substrings, regardless of case, spaces and punctuation; cancellations and all-day events are excluded. When the assignment contains a reliable time, later lessons on the same day are eligible; with a date only, lessons on the assignment day are excluded. The lookup covers available timetable events from up to 45 days in the past through 56 days ahead. A source may supply less history or fewer future events. An already past inferred deadline is frozen, not rolled to each new lesson; a covered future deadline can be revised if the class changes. When the calendar does not contain the assignment day any more, the usual weekdays of the subject decide, provided that the school listed homework around that day. If it has listed none since, as during the holidays, the first known lesson counts. When the assignment date or subject is missing, the established undated/listing-date rules apply rather than reviving old work. Inferred dates are planning metadata and may also be written to a uniquely matched open personal homework copy (see below). Original homework and explicit deadlines are protected. The age and planning horizon use inferred dates where available; the charged daily estimate still uses its existing high-water protection. The homework effort sensor and manual planning response expose inferred deadline dates and counts (source records, not necessarily today's included tasks).

### Parallel preparation

The 21-day preparation window remains in place. Exams tomorrow have absolute priority. Within the other urgency bands, the planner uses journal progress, lack of previous preparation, and actual competition on prior dates. Two eligible deferral days since the previous confirmed assignment/completion lift an exam into the next-most-urgent band. A five-minute regular allowance may be reserved for another eligible exam when the available budget and session count permit it. Flexible headroom remains restricted to exams within seven days; it may be spent on a near exam while protecting the regular allowance for a later exam. A rest day, overload, positive feedback, completed preparation, review spacing, no available budget or an unconfirmed task is not a reason to force additional work. These are configurable-policy-compatible scheduling heuristics, not scientific time targets.

The planning reason `other_exam_priority` and `deferred_days` distinguish competition from insufficient budget or a review interval. The journal's exam records contain `deferred_days` and `assignment_days`; retries on the same day do not artificially age an exam. The data are scoped to the exact exam and content identity and follow journal retention. The history starts with observed decisions after this update; earlier missing decisions cannot be reconstructed.

### Clean To-do descriptions

Confirmed managed tasks with retained ownership records are migrated during normal observation/planning. Only the marker line is removed; the visible study description, task UID and completion status are preserved. New tasks use a temporary marker for unambiguous creation recovery and remove it after confirmation. A timeout does not trigger a second creation. Older entries without retained ownership records are not modified; entries without a confirmable due date or with conflicting evidence may keep their marker. If a confirmed entry is externally edited so its content no longer matches the durable signature, the integration stops reconciliation rather than risk updating/deleting a foreign item. Do not manually change managed descriptions, titles or dates; check them off normally. Back up the integration store and To-do lists before upgrading. An older version expects visible markers, so a rollback requires restoring matching pre-upgrade data rather than simply installing the old code.


## MATHEMARCH sidebar and connected learning

### Sidebar

Open **MATHEMARCH** in the Home Assistant sidebar (path `/dodena_mathemarch`).
The panel contains a family overview, daily plan, searchable learning journal by
subject and exam, exam progress with target/actual history, and weekly screen time.
Administrators and explicitly assigned guardians see all profiles, manage
learning topics and entries, link phase6 activities, review learning controls,
manage grades and learning policies, and correct the previous week's configured
screen-time transfer. In **Options → Guardians**, an administrator enters the
active non-admin HA user IDs of guardians, separated by commas or newlines.
Remove an ID to revoke the family role. Do not assign a child's account to
this role; a conflicting learner/guardian binding does not grant family access.
Technical configuration (user mappings, source entities, notification destinations
and Family Link destinations) remains administrator-only.

A learner can see only their own profile and register their own learning
activities. In **Options → Sidebar access**, assign the learner's HA user ID,
or use an existing verified Mobile App user binding. An unassigned or ambiguously
assigned non-administrator is denied access. The panel does not change Home
Assistant's global permissions for other entities, dashboards or To-do lists.

### Homework copy deadlines

When no explicit school deadline exists, use the next matching timetable lesson
after the assignment date. The school source's date is authoritative.
An external automation may continue creating homework copies. MATHEMARCH can
set the missing due date of an existing open personal copy with an exact
`[Untis:ID]`, `Untis-ID: ID` or `[Schulmanager:UID]` marker on its own
description line. Copies with an existing date, conflicting markers, multiple
matches, completion, or managed preparation-task ownership are not changed.
A future inferred date can be revised only when MATHEMARCH previously set and
confirmed that exact date and the copy identity and content still match.
If a service call has an uncertain outcome, the proposed date is retained for
read-back rather than blindly rewriting it. No copy is created by MATHEMARCH.

### DODENA phase6

Install or update the separate DODENA phase6 integration to **v0.1.6 or newer**
with local learning snapshot schema 1. Configure the phase6 account there,
then select **Options → phase6** and assign each child individually to their
phase6 profile. Optionally map each vocabulary collection to a school subject.
MATHEMARCH reads the cached local snapshot; no second login is needed.
The time of a card is taken from the **seconds per card** that phase6 has measured for
the child with this collection during the last 14 days. A collection that was not
practiced in that time starts with 20 seconds. A new value changes the estimated time
of today's plan at once, but not its number of cards; the next plan uses it for both.
Cumulative activity for a collection/day is updated in place, preserving
actual seconds and card counts. Missing dates do not establish inactivity.
Regular phase6 recommendations fit within the remaining daily learning guide
after exam assignments, without extra work on rest days or relief replans.
Recommendations appear in the sidebar and applicable summaries, not as duplicate
personal To-do items. Actual phase6 time is counted in the daily budget; do not
repeat that work as a manual journal entry. Exam/topic association requires an
explicit administrator selection. Vocabulary activity is not a mastery score.

Four optional sensors (disabled by default) expose today's imported phase6 time,
planned cards, previous-week phase6 completion, and confirmed weekly screen time.
The sensor **Planned study time** carries the vocabulary as attributes for other
integrations such as DODENA AKUDIKO. `vocabulary` lists every collection with cards that are
still open today: `title`, `subject`, `open` and `open_minutes`; `cards` and `minutes` repeat them.
Open is what MATHEMARCH has assigned for today and what was not practiced yet. It never exceeds
the recommendation of phase6, the daily limit of the collection or the learning time of the day.
What does not fit stays in phase6 and is assigned on the following days. `vocabulary_planned` is
false until the first plan of the day, `vocabulary_recommended` is the number that phase6 recommends.
`vocabulary_books` lists all collections with `subject`, `seconds_per_card`, `learned_today`,
`seconds_today` and `last_practiced`. `vocabulary_open_minutes`,
`vocabulary_minutes` and `vocabulary_completed_minutes` are the totals. `vocabulary_complete`
is false while phase6 data are missing or incomplete. `vocabulary_as_of` is the time at which
DODENA phase6 read them. The state of the sensor covers exam preparation only.

### Free screen time / Family Link

Optional, disabled by default. In **Options → Screen time**, choose seven distinct
minute-based writable `number.*` entities for the child's Monday–Sunday
Family Link limits, enter the normal minutes per day, confirm the unit, and set
minimum/maximum minutes (multiples of five). Disable any other automation
writing the same entities first. On Monday from 05:00 local time, the rule uses
by default, that child's complete phase6 previous Monday–Sunday result. In combined mode the same rule automatically uses the weighted fulfillment percentage instead, without weekly parental approval:

`daily limit = clamp(round_half_up(base minutes × weekly percent / 100 to 5 minutes), minimum, maximum)`

For example, 90 minutes at 65% becomes 60 minutes. Missing/incomplete results,
unavailable targets, incompatible units/steps, or shared targets prevent new
writes. An attempted value is stored before calling `number.set_value`; the
same target is not blindly overwritten after an ambiguous response. Each new
receipt records the calculation model and timestamp of the first attempt.
Previously attempted values are not extended automatically after a model
change, nor when a legacy receipt has no recorded model. Confirmation may be
observed later. An administrator or assigned guardian can explicitly recalculate and replace
confirmed limits for the current previous week as described below. Seven distinct remote calls cannot be atomic; inspect
the sidebar for individual confirmation status. A missed Monday does not
cause a later automatic adjustment. No phase6 data is sent to Family Link;
only the calculated minute value is written.

The visible integration name is DODENA MATHEMARCH. Keep the existing technical
domain `dodena_learning_manager` and repository path when updating an
existing installation so its configured profiles, entities, services and
local journal remain associated.


### Verified weekly fulfillment (v0.2.0)

The MATHEMARCH sidebar contains an individual seven-day forecast, learning
tasks, journal, grade reporting, weekly fulfillment and screen-time status.
Administrators and assigned guardians additionally manage parent checks and learning settings. The forecast
is not an assignment and does not create remote tasks. Learners can complete
their confirmed own preparation tasks, optionally with a persistent
start/pause/resume timer. Homework can be marked complete as well: a uniquely identified
personal copy is checked off in the To-do list, homework without a copy only in
MATHEMARCH. Checking off a copy in the To-do list is taken over within seconds;
homework finished after its deadline is shown as completed late, and homework
without a deadline does not count in the weekly result. School systems are
read-only.

In **Settings → Learning budget & fulfillment**, select the combined model to
use the weighted previous Monday–Sunday result for free screen time. Suggested
weights: preparation 35%, homework 30%, phase6 25%, grade reporting 10%.
Adjust to your family's needs (total 100%). Categories without obligations are
excluded and the remaining weights are normalized. A successful current
homework-source read with no relevant obligations in the evaluation period
automatically excludes homework, even when individual historical homework
observations are missing. Previously recorded homework obligations and unclear
or disputed records remain relevant; an unavailable or invalid source is not
an empty list. No parent confirmation is required for a task-free category.

Missing required coverage, ambiguous or disappeared open tasks and unverified
returned grades prevent automatic transfer rather than creating a penalty.
Successful empty school sources establish task-free coverage for the observed
day; historical coverage gaps are not backfilled. The observation period for
other required categories still applies. A school-confirmed completed homework
entry, or one checked off by the child, without a verified deadline is excluded without timely credit, unless
existing deadline evidence or conflicting reviews require clarification.
For undated Schulmanager entries, the listing date and configured homework age
limit determine relevance on each evaluated day. An older listing outside
every included day is not an obligation for that week. The internal
observation date is never treated as its submission deadline. Previously
verified deadlines, disputed entries, unresolved ambiguities and open
homework without an identifiable listing date remain protected. If
a normal plan was not confirmed, an evening read of the exam calendar and
personal list can verify a task-free current day when no exams or unresolved
preparation tasks are pending. The sidebar lists the missing dates and specific
reasons blocking transfer. Pending optional learning
checks alone do not block the calculation; explicit parent reviews still
affect the evidence. On Monday from 05:00 local time, the weekly result is
transferred automatically if the required data and targets are valid.
The integration does not make a new automatic weekly adjustment outside Monday.
An administrator or assigned guardian may explicitly correct the previous week on another day.
Only free screen-time number entities explicitly selected by the administrator
are changed. Prior to activation, configure and verify the seven targets.
The existing phase6-only model is the default.

The register distinguishes timely completion, late/outstanding work, unclear
evidence and excused obligations. A parent can confirm, partially credit,
reject, excuse or flag a claim as unclear with a reason. Random checks are
selected from claimed completions, with configurable weekly frequency and
bounded increased sampling after discrepancies. Understanding is recorded
separately from task completion and only confirmed evidence can inform a
future study session. A timed session measures elapsed time, not understanding.
Unmeasured completions retain their estimated duration.

Grade reporting is created only for an examination with recorded preparation,
not every calendar event. A learner reports the result; a parent confirms it
into the grade book. Before the grade is returned, the obligation does not
count against fulfillment. Parents establish the grace period by indicating
return. The numerical grade is never used in the screen-time calculation.
Optional child and parent reminders, learning checks and a
Monday weekly summary use the assigned notification destinations. The weekly
summary includes the actual screen-time transfer status and blocking reasons,
plus the recorded calculation model and timestamp when available. If the configured
evening notification window is still open, a later full confirmation can be
reported once.

Automatic budget suggestions consider age band, school form, educational
level, timetable, school model, homework and prior measured work. A bounded
five-minute refinement may be applied after at least six measured sessions
and three exam grades with configured targets; these are planning heuristics,
not a validated individual learning-time prediction. Manual budget choices and
age/day workload caps take precedence. Configure holidays, illness or other
excused dates in the sidebar. School holidays remove school load, not learning
obligations: due phase6 cards and actual assigned work remain relevant. Illness
and other excused dates exclude learning obligations and suppress new learning
assignments on those days.

The weekly fulfillment sensor is disabled by default, like other sensitive
individual progress sensors. An authenticated learner receives only their
uniquely assigned profile; assigned guardians receive the family view. This is
not general HA-wide entity access isolation: use appropriate HA user/device
permissions and avoid exposing other children's entities in dashboards.
Data sources, user mappings and notification destinations remain configurable
in the native integration options; the sidebar exposes the learning, grade,
notification and screen-time policy settings.


### Learning checks

**Lernkontrollen pro Woche** in the learning settings is the number of checks per child
and week. MATHEMARCH draws a task that the child has completed on the same day and asks a
parent in the evening to look at it. The message names the task and what to do.

Assign a Home Assistant person to every parent number and choose the leading parent under
**Settings → Signal**. If the leading parent is at home, only this parent gets the message, even
if both are at home. If only the other one is at home, that parent gets it. If nobody is at home or
the presence is unknown, both get it. MATHEMARCH only reads whether a person is at home.
Without assigned persons all configured parent destinations are notified.

### Learning check history

The **Lernkontrollen** tab separates open checks from completed ones.
A completed check is archived independently of the mutable learning task,
including its title, decision, mastery observation, comment, reviewer and
timestamp. It stays visible after task changes and normal fulfillment pruning.
Existing resolved checks still present in storage appear in the history;
unknown historical reviewers or times are not invented. Checks already
deleted before upgrading cannot be recovered. The history is available only
to administrators and assigned guardians within MATHEMARCH. Historical
decisions are records of the review, not additional screen-time penalties.

### Correct the previous week's screen time

In the **Screen time** sidebar, administrators and assigned guardians can select one or more previous
Monday–Sunday dates to exclude for the selected learner, then select
**Recalculate and transfer**. Use this for a blocked day, travel, a vacation,
or another deliberate exemption. The selection applies only to that
previous-week period and the selected learner, not to the current or future
learning plan. Remove the selections and execute the action again to restore
the ordinary calculation. The action refreshes the applicable source data and
recalculates the existing combined or phase6-only model. On the included days,
all normal evidence requirements apply.

The calculation excludes preparation, homework and grade obligations due on
the selected dates. For phase6, it subtracts the target and credited cards
from the selected dates from the verified weekly totals and computes the
ratio from the remaining counts. Daily counts must reconcile with the source
aggregate; unavailable or inconsistent daily counts do not permit a partial
phase6 calculation. A deliberately excluded full week has no unmet
obligations and can use the configured full base limits when the applicable
source checks permit it. The original task, grade and learning records are
not marked complete or deleted.

The explicit action can run on any day of the current week, including after
the scheduled Monday transfer. Automatic transfer must be enabled and all
seven Family Link minute targets must be correctly configured. It can replace
a previously confirmed receipt; the earlier receipt is preserved in the
bounded local revision history. If an earlier remote write remains
unconfirmed, a new competing write is blocked until readback establishes
the previous value. The sidebar shows the selected dates, calculation
blockers, actual receipt and confirmation count. Once an explicit correction
is requested, further writes for that previous week require another explicit
action; automatic Monday transfer resumes normally for the following week.

### Homework deadline reconciliation

The regular obligation refresh also reconciles inferred deadlines with uniquely
matched open personal homework copies independently of the daily planning
windows. This covers copies created after the day's learning plan. The
homework effort sensor exposes deadline synchronization counts: undated source
records, inferred and unresolved deadlines, missing or ambiguous copies,
copies with or without a date, and successful updates. If source history or
a matching future lesson is unavailable, no deadline is guessed.

### Optional Signal notifications

In the MATHEMARCH sidebar, an administrator can open **Settings** and select
Companion App, Signal or both for each learner and for the parent group.
Enter the learner's own international telephone number and, if desired, the
numbers of the parents (for example `+491234567890`), each with the matching person. Numbers must be unique
across the configured recipients. A mode using Signal requires saved valid
numbers and an existing Home Assistant `notify.signal` service. The combined
mode also requires the corresponding app destination(s).

The test buttons send a neutral message to the saved Signal recipients only;
service acceptance is not a delivery confirmation. Tests are limited to one
attempt per recipient per minute. Regular learning summaries, exam reminders,
grade reminders and parent notifications follow the selected channels. Signal
messages are text only; interactive learning feedback requires the Companion
App and is paused in Signal-only mode. Signal phone numbers are only included
in the administrator's MATHEMARCH settings payload, not the learner panel.
Home Assistant administrators and access to its configuration storage still
require appropriate protection.
