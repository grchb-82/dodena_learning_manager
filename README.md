# DODENA Learning Manager

Local, rule-based learning planning for Home Assistant. The integration uses existing school calendars, homework sources, personal To-do lists and notification targets. It creates no additional entities or helpers and does not access school accounts directly.

## Installation

Target platform: Home Assistant Core 2025.12 or newer. Install the WebUntis and/or Schulmanager Online integrations and configure a writable personal To-do list for each child. Local To-do is a suitable choice.

**HACS:** Upload this repository's contents to your own GitHub repository, create release `v0.1.0`, then add its URL to HACS as a custom repository of type Integration. Download the integration and restart Home Assistant. The manifest contains the proposed repository URL `https://github.com/grchb-82/dodena_learning_manager`; change the documentation, issue tracker and code owner if you use a different repository.

**Manual installation:** Copy `custom_components/dodena_learning_manager` to the Home Assistant configuration directory under `custom_components/`, then restart.

Go to **Settings → Devices & services → Add integration → DODENA Learning Manager**. Configure the parent devices first, select the school system, then create the first child profile. Open the integration's options to add or edit more children. Options are available in German and English. Generated task and notification content is German in this release.

## Profile configuration

| Field | Meaning |
|---|---|
| Name | Child's display name, unique within the family. |
| Birthday | Optional ISO date (`YYYY-MM-DD`); automatically updates age band. |
| Age band | Fallback when no birthday is supplied. |
| School system | WebUntis or Schulmanager Online. |
| Exam calendar | Original school exam/works calendar, not a copied family calendar. |
| Timetable calendar | Original lesson calendar. |
| Homework source | WebUntis sensor with the `homeworks` attribute, or Schulmanager homework To-do list. |
| Personal To-do | Separate writable list with create, update, delete, due date and description support. |
| Notification | A `notify.*` entity or existing `notify.mobile_app_*` action; empty disables child push. |
| Time budget override | Normal school-day budget in minutes; 0 uses age defaults. Other day types scale proportionally. |
| Include backlog | Also include old or undated school homework without a corresponding personal list entry. Default off. |

Parent targets are comma-separated notify entity IDs or legacy mobile-app actions. Do not assign a child's device as a parent target. The integration validates exact identifiers but cannot detect two aliases that refer to the same physical phone.

## Daily planning

| Time | Behavior |
|---|---|
| 06:30 | Compute each child's study plan. |
| 30 min after the last lesson | Replan once, accounting for homework changes and completed work. On days without lessons, replan around 15:30. The check runs on a five-minute timer; there is no new learning plan after 18:30. |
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

These are adjustable planning defaults, not pedagogical limits. A day is long if the last lesson ends at or after 15:00 or the timetable spans at least seven hours. A weekday without lessons conservatively uses the normal weekday budget. Weekends use their own budgets. Cancelled lessons with recognized cancellation words are excluded. The integration estimates homework duration using simple text rules, e.g. signatures 2 min, vocabulary 10 min, worksheets 15 min and essays 30 min. It retains the highest observed remaining homework estimate of the day so that checking off homework does not automatically create extra study time. Completion time is estimated from the scheduled date if a provider does not expose a timestamp. These are estimates, not measured durations.

Dated homework due by tomorrow is considered. Old homework more than seven days overdue and undated homework are excluded by default unless matched to a personal-list entry. The existing homework-copy automations' exact `Untis` and `Schulmanager` ID markers are supported, including the legacy Untis marker. Completion in either matching list suppresses an open homework item. Enable backlog if all old or undated tasks should affect planning. Schulmanager currently does not expose a structured due date in its homework To-do interface; the integration does not treat the date embedded in its title as a due date. Consequently, without a corresponding personal-list entry undated work is excluded unless backlog is enabled. No homework is imported, modified or deleted by this integration.

## Safety and data handling

- All reads and writes use Home Assistant's documented calendar, To-do and notify actions. No external API or AI service is contacted by this integration.
- The original school sources are read-only to the manager. Only the configured personal To-do targets receive write actions.
- Each owned entry has a per-family/per-child marker and a locally persisted task ledger. Updates and deletion require the marker and matching UID; duplicate markers and UID/title collisions stop reconciliation. Do not manually edit the marker.
- Invalid or unavailable sources abort a child's planning before changes. A different child's planning is attempted independently. A missing future exam must remain absent on a successful read on a later calendar day before its tasks are removed; known expired exams are removed following a successful source read. Shifted exams are identified by their title/start/end, because standard calendar actions do not guarantee a stable exam ID. A shifted exam may have an old and new task temporarily. An upstream integration that incorrectly returns valid but incomplete or empty results on successive days cannot be detected reliably.
- The ledger and send receipts survive routine restarts. On an ambiguous create result, no blind same-day retry is made. Exactly-once delivery is not guaranteed if a remote write is delayed, HA stops between a push and storing its receipt, or another client edits a list concurrently. A service success is not a phone delivery receipt.
- When a child profile is removed or its target changes, old list entries are deliberately left in place. Remove the manager's old learning tasks manually if desired; unrelated tasks must not be deleted. Uninstalling removes the integration's private storage but not the To-do entries.
- No separate sensors, dashboards or helpers are created. Configured birthdays and the task ledger are local HA configuration/storage data, not encrypted by this integration; protect HA access and backups. Pushes go through the selected existing notification system and may be visible on a lock screen.

## Scope

The existing family-calendar synchronization, homework-copy automations and scheduled exam reminders can continue running alongside the Learning Manager. The manager owns only preparation tasks and the evening summary. It does not write calendar events, sync homework completion back to school systems, measure actual learning duration, or create a dashboard card.
