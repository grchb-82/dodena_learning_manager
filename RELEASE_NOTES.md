# DODENA MATHEMARCH v0.2.5

## Fixes

- Successfully retrieved timetables without lessons, including cancelled lessons and school-free weekdays, now produce zero school minutes. School-free days are not automatically treated as learning rest days.
- Unavailable timetable data use clearly marked estimates in the budget and weekly outlook. Unverified estimates do not authorize actual task allocation. Explicitly configured learning exemptions remain respected.
- Family Link mappings, daily base times, limits and minute confirmation are saved even when automatic transfer is disabled.
- Settings drafts survive failed saves. Saved values are reloaded from Home Assistant, with a clear confirmation or error message.
- Configuration reloads keep the sidebar available without repeating settings writes. Switching learning profiles displays their own saved settings.

## Update

Apply the changed files over an installed v0.2.4 integration and restart Home Assistant. Preserve the existing configuration and stored learning records. The next planning run refreshes the school-time budget and weekly outlook.
