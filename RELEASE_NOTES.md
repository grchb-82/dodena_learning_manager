# v0.1.4 – Adaptive Learning and Learner Feedback

## Fixes

- Stop filling unused study time simply because an exam is approaching.
- Re-evaluate and remove unnecessary open preparation tasks instead of accumulating overdue study sessions; preserve completed tasks.
- Keep unresolved task changes from triggering duplicate or excessive assignments.
- Account for late-observed completions and preserve their study effort.

## Adaptive learning planning

- Use age-specific time guides, per-session durations, maximum daily session counts and spaced repetition intervals.
- Allow limited additional preparation for exams within seven days on suitable days, with overload protection and no automatic extension on long school days or Sundays.
- Use reduced weekend allowances and configurable weekly rest days. A day without study tasks is a valid planning result.
- Consider the actual school-day span and configurable fallback care duration. Full-day school, mixed homework and school-only homework are supported; school-only homework does not require a homework source.
- Configure school type, class year, G/M/E or upper-secondary learning profiles and subject-specific levels. Learning methods adapt to the selected level without automatically increasing study time.

## Learner feedback

- Enable optional actionable Companion App notifications after completed learning sessions and optional workload questions.
- Secure responses reduce upcoming repetition and trigger immediate re-evaluation of existing tasks without filling freed time with replacement assignments.
- Practice and help responses adapt repetition intervals and learning methods. Optional parent notifications support explicit help requests.
- Reported overload reduces actual session lengths and the available time guide; repeated overload can be included in the parent summary.
- Use one-time response tokens, a 24-hour response window, optional HA user binding, a shared limit of two feedback prompts per day and local 90-day history retention.

## Configuration and upgrade

- Restart Home Assistant after installing the release, then edit each child's profile to select their school-day model, homework model, educational level and feedback preferences.
- Flexible planning is the default. Strict planning is available; age/day-specific ceilings also constrain high legacy budget overrides.
- For interactive feedback, configure a `notify.mobile_app_<device>` action, either as the regular notification target or as the dedicated feedback target. Session and workload questions are opt-in. The existing homework age filter remains configurable per child.
- Run `dodena_learning_manager.plan_now` to re-evaluate the current day. Use `reset_homework: true` only to correct the charged homework estimate.
- Planning responses and budget sensors include school duration, the adjusted guide, the flexible ceiling, rest-day and overload information. A missing weekday timetable uses a conservative fallback rather than assuming a day off.

Time values are conservative planning heuristics, not mandatory homework durations. The integration uses the announced exam content and learner responses rather than inferring mastery of an entire subject.
