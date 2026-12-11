# DODENA Learning Manager

Local, rule-based learning planning for Home Assistant. The integration uses existing school calendars, homework sources, personal To-do lists and notification targets. It creates per-child budget sensors and optional grade sensors but no helpers and does not access school accounts directly.

## Installation

Target platform: Home Assistant Core 2025.12 or newer. Install the WebUntis and/or Schulmanager Online integrations and configure a writable personal To-do list for each child. Local To-do is a suitable choice.

**HACS:** Upload this repository's contents to your own GitHub repository, create release `v0.1.3`, then add its URL to HACS as a custom repository of type Integration. Download the integration and restart Home Assistant. The manifest contains the proposed repository URL `https://github.com/grchb-82/dodena_learning_manager`; change the documentation, issue tracker and code owner if you use a different repository.

**Manual installation:** Copy `custom_components/dodena_learning_manager` to the Home Assistant configuration directory under `custom_components/`, then restart.

Go to **Settings → Devices & services → Add integration → DODENA Learning Manager**. Configure the parent devices first, select the school system, then create the first child profile. Open the integration's options to add or edit more children. Enter the child name and optional birthday first, then select sources. Options are available in German and English. Generated task and notification content is German in this release.

## Profile configuration

| Field | Meaning |
|---|---|
| Name | Child's display name, unique within the family. |
| Birthday | Optional ISO date (`YYYY-MM-DD`); automatically updates age band. |
| Age band | Only shown when no birthday is supplied. |
| School system | WebUntis or Schulmanager Online. |
| Exam calendar | Original school exam/works calendar, not a copied family calendar. |
| Timetable calendar | Original lesson calendar. |
| Homework source | WebUntis sensor with the `homeworks` attribute, or Schulmanager homework To-do list. |
| Personal To-do | Separate writable list with create, update, delete, due date and description support. |
| Notification | A `notify.*` entity or existing `notify.mobile_app_*` action; empty disables child push. |
| Time budget override | Normal school-day budget in minutes; 0 uses age defaults. Other day types scale proportionally. |
| Deduct homework | Subtract eligible homework effort from the daily learning budget. Default on. Does not disable the homework source or evening summaries. |
| Maximum homework age | 0, 3, 7, 14 days or `all` (unlimited). Default 7 days; applies even when a personal copy exists. |
| Include undated homework | Include work without an original school due or recognized listing date. Default off. |
| Grade planning | Optional: use actual grades and target grades when prioritizing upcoming exams. Default off. |

Parent targets are comma-separated notify entity IDs or legacy mobile-app actions. Do not assign a child's device as a parent target. The integration validates exact identifiers but cannot detect two aliases that refer to the same physical phone.

## Daily planning

| Time | Behavior |
|---|---|
| 06:30 | Compute each child's study plan. |
| 30 min after the last lesson | Replan once, accounting for homework changes and completed work. On days without lessons, replan around 15:30. The check runs on a five-minute timer; there is no new automatic learning plan after 18:30. |
| 19:00 | Send open school tasks to the child and a combined family summary to parent devices. No push if there is nothing to report. Unconfirmed sends are retried until 21:00; partial family summaries are allowed after 20:30. |

After a restart, missed planning is caught up within the planning window. Evening pushes are caught up only within the evening window. HA's configured time zone is used. There is no midnight job; carryover is resolved during the next planning run.

### Preparation phases

| Days until exam | Phase | Examples |
|---|---|---|
| 21–15 | Orientation | Clarify scope, check materials, split topics, note questions. |
| 14–8 | Development | Work through content, summarize, do initial exercises. |
| 7–4 | Practice | Recall without notes, solve problems and correct errors. |
| 3–2 | Consolidation | Short practice test, targeted gaps, ask someone to quiz you. |
| 1 | Review | Short review and pack materials. |
| 0 / past | No study session | Remove the manager's related tasks during reconciliation. |

One budgeted study session per exam per day is planned where possible, using the current phase and subject-specific suggestions. Completed sessions are not created again that day; an unfinished session is moved to the next day without copying it. At a phase transition previous-phase tasks are removed, and uncompleted material is noted as a potential gap. The exam's supplied description is included; the integration does not invent exam topics. The next day's lessons may provide an additional prompt to prepare questions. Insufficient time may mean an exam receives no new session today; existing unfinished sessions are deferred rather than accumulating indefinitely. Tasks are not generated more than 21 days in advance.

### Default total time budget (homework + preparation)

| Age | Normal school day | Long school day | Saturday | Sunday |
|---|---:|---:|---:|---:|
| 6–9 | 30 | 20 | 30 | 20 |
| 10–12 | 45 | 30 | 45 | 30 |
| 13–15 | 60 | 40 | 60 | 40 |
| 16–18 | 90 | 60 | 90 | 60 |

These are adjustable planning defaults, not pedagogical limits. A day is long if the last lesson ends at or after 15:00 or the timetable spans at least seven hours. A weekday without lessons conservatively uses the normal weekday budget. Weekends use their own budgets. Cancelled lessons with recognized cancellation words are excluded. The integration estimates homework duration using simple text rules, e.g. signatures 2 min, vocabulary 10 min, worksheets 15 min and essays 30 min. It retains the highest observed remaining homework estimate of the day under the same homework policy so that checking off homework does not automatically create extra study time. The old estimate is invalidated on the first successful plan after upgrading to v0.1.3 or changing the source, target or filter policy. An explicit manual reset replaces the stored estimate with the currently eligible remaining work, so it may free time already spent on homework; use it to correct overestimates. Completion time is estimated from the scheduled date if a provider does not expose a timestamp. These are estimates, not measured durations.

Dated homework due by tomorrow is considered for planning. Evening summaries include only tasks due today or earlier, plus eligible undated work. For Schulmanager, a leading `[YYYY-MM-DD]` or `[DD.MM.YYYY]` date in the homework title is treated as a listing date, not a confirmed deadline. A structured school due date takes precedence. The oldest included date is today minus the configured age limit (inclusive); `0` includes only current work and tomorrow's actual deadlines. `all` removes the age limit but does not enable undated work. An exact personal ID marker can confirm completion or supply a unique due date for scheduling when no school due date exists; it cannot bypass the original school age or undated filter. Future listing dates without a due date are excluded. If the school integration supplies no recognized date, the homework is classified as undated rather than guessing a date. No homework is imported, modified or deleted by this integration.

Existing profiles with the former backlog option off use a seven-day limit and exclude undated work automatically. Profiles with the option explicitly on map to unlimited age and inclusion of undated homework until edited. Both options can be changed independently. Switching off deduction affects only the time charged against the learning budget; school-source validation and filtered evening summaries remain active. Old entries remain in the original and copied lists.

Schulmanager exam descriptions are parsed for explicit `Fach:` and `Art:` lines. A unique subject is used for task titles, study hints, timetable matching and grade matching; the original calendar title and exam identity are retained. The assessment type is included in task details. Missing or ambiguous fields fall back to the original title.


### Manual planning and source refresh

Use **Developer tools → Actions → DODENA Learning Manager: Run learning plan now**, or press **Run learning plan now** on a child device or the **DODENA Learning Manager** family device. Direct user calls require administrator access; Home Assistant automations may call the actions as usual.

```yaml
action: dodena_learning_manager.plan_now
data:
  child: Simon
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
  child: Simon
response_variable: refreshed_sources
```

`refresh_sources` requests `homeassistant.update_entity` on the selected child's configured timetable, exam calendar and homework source, then reads and validates them. It does not write To-do items, planning state or notifications. The upstream integration controls whether a fresh remote fetch occurs; a successful read does not prove that the remote data changed. To refresh and plan, call these actions in sequence.

Optional response data has a `children` list with profile IDs and `status` (`ok` or `error`). A failed child's operation does not prevent attempts for other children. Without a response request, the action reports an error if any child fails or if task creation due today remains unconfirmed. Planning responses include `budget_minutes`, `homework_minutes`, `completed_minutes`, `reserved_minutes`, `available_minutes` (before allocating new work), `upcoming_exams`, `allocated_minutes` (proposed), `confirmed_open_today` (confirmed owned open tasks due today or earlier) and `unconfirmed_writes` (unconfirmed creations due today or earlier). Additional fields are `homework_counts` (total, included, ignored_old, ignored_undated, ignored_future, completed, duplicate and empty), `homework_current_minutes` (currently eligible estimate before deduction), `homework_deducted`, `homework_max_age`, `homework_include_undated` and `planning_reason`. `homework_minutes` is the actual charged estimate, which can exceed the current estimate until reset or day rollover. Planning reasons include `allocated`, `no_upcoming_exams`, `homework_budget_exhausted` (less than five minutes remain after homework), `insufficient_budget`, `no_eligible_sessions` and `task_write_unconfirmed`. The count of confirmed open tasks is authoritative for the final To-do list. Failed input reads return a source-specific reason: `timetable_source_failed`, `exam_source_failed`, `homework_source_failed` or `personal_todo_source_failed`; other failures return `source_or_planning_failed`. A refresh response includes `lesson_events`, `upcoming_exams`, `homework_records` and `homework_source_counts` (before applying personal-list completion), not school content. An upstream failure or uncertain write can leave partial changes; the planner keeps its ownership ledger and does not blindly duplicate entries.

Retained tasks from temporarily missing exams or unconfirmed previous-phase deletion reserve their outstanding time when due today or earlier. New sessions for an exam may be delayed while an earlier phase is unresolved. Existing work that is retained for safety may itself already exceed the current budget; the planner does not add more learning time in that case.

## Grade book

Open **Settings → Devices & services → DODENA Learning Manager → Configure → Manage grades**, select a child, then add, edit or delete grades, set a target, configure a subject's weighting or open the grade summary for a school year or half. The grade scale is 1–6, including decimal values (comma or period). The grade date cannot be in the future. Enter the exam title manually or leave it empty; a new classwork grade is linked to a unique same-day matching exam when available. Otherwise the grade is saved without a link. Other assessment types do not require a calendar entry.

Default classwork weight is 2; tests, oral work, presentations, practical work and other grades default to 1. Set a per-subject/per-type weight, or override the weight on an individual grade. A weight of 0 resets a subject/type override; target 0 removes the target. Existing grades without an individual override use the current subject/type weight. Averages are weighted per subject; the overall mean gives each graded subject equal weight. These values are estimates, not official report-card grades.

School periods use fixed defaults: September 1 starts the school year, February 1 starts its second half. Historical grades remain accessible by school year and half. Monthly trends are cumulative weighted subject averages. Target grades and weights apply across years. Known subject abbreviations are normalized; ambiguous exam titles do not receive a grade-based priority adjustment. When enabled in the profile, grades influence priority within exam urgency bands, never increase the daily budget or supersede an exam tomorrow. Without a target, grades worse than 3 receive additional priority. Changes take effect during the next scheduled planning pass.

### Entities and actions

Each child has a device and a learning-budget sensor (minutes, age band, and whether today's timetable was confirmed). Until today's planning runs it shows an estimated normal-day/weekend budget. Enable the **Grade average** sensor manually if you want to display the current school-year average, per-subject targets, counts and trends on a dashboard. It is disabled by default because HA entity states can be visible to other users and stored in Recorder. No private dashboard/card is created. Administrators can use the integration options or these actions under Developer tools → Actions:

| Action | Fields |
|---|---|
| `dodena_learning_manager.add_grade` | child, subject, date, kind, grade; optional weight, exam, note |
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

All grade actions are admin-only (trusted HA system automations can also call them). Do not expose grade-entry scripts to untrusted users. Individual notes and grades remain in private local integration storage, not sensor attributes. Action data and enabled sensors may still appear in HA logs, traces or history depending on configuration. Removing a child retains its local ledger and grade history; uninstalling the integration removes the private store. Back up HA before an upgrade.

## Branding

The supplied DODENA icon and light/dark wordmarks are bundled in `brand/` at standard and high-resolution sizes. Home Assistant 2026.3+ serves these files locally; older supported versions can run the integration without local branding. The Home Assistant frontend controls the exact logo placement.

## Safety and data handling

- All reads and writes use Home Assistant's documented calendar, To-do and notify actions. No external API or AI service is contacted by this integration.
- The original school sources are read-only to the manager. Only the configured personal To-do targets receive write actions.
- Each owned entry has a per-family/per-child marker and a locally persisted task ledger. Updates and deletion require the marker and matching UID; duplicate markers and UID/title collisions stop reconciliation. Do not manually edit the marker.
- Invalid or unavailable sources abort a child's planning before changes. A different child's planning is attempted independently. A missing future exam must remain absent on a successful read on a later calendar day before its tasks are removed; known expired exams are removed following a successful source read. Shifted exams are identified by their title/start/end, because standard calendar actions do not guarantee a stable exam ID. A shifted exam may have an old and new task temporarily. An upstream integration that incorrectly returns valid but incomplete or empty results on successive days cannot be detected reliably.
- The ledger and send receipts survive routine restarts. On an ambiguous create result, no blind same-day retry is made. Exactly-once delivery is not guaranteed if a remote write is delayed, HA stops between a push and storing its receipt, or another client edits a list concurrently. A service success is not a phone delivery receipt.
- On a target change, confirmed open owned tasks are cleaned up from the old list during planning only if that list is no longer assigned as any child's source or target. Completed, unconfirmed, unavailable or protected entries are retained. Profile removal leaves old entries in place. Uninstalling removes private storage but not To-do entries.
- No dashboard or helpers are created. Configured birthdays and the task ledger are local HA configuration/storage data, not encrypted by this integration; protect HA access and backups. Pushes go through the selected existing notification system and may be visible on a lock screen.

## Scope

The existing family-calendar synchronization, homework-copy automations and scheduled exam reminders can continue running alongside the Learning Manager. The manager owns only preparation tasks and the evening summary. It does not write calendar events, sync homework completion back to school systems, measure actual learning duration, or create a custom dashboard card.
