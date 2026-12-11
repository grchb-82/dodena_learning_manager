# DODENA Learning Manager v0.1.1 – Grade Book and Learning Planning

## Fixes

- Show compatible WebUntis homework sources during setup and explain the expected source type.
- Include recent Schulmanager homework even when the source has no structured due date.
- Keep tomorrow’s dated homework out of today’s evening summary.
- Clean up confirmed open owned tasks after changing a personal To-do list, while protecting other sources and completed tasks.
- Preserve completed learning effort when exam phases change during the day.

## New features

- Enter, edit and delete actual grades per child and subject, with optional exam association and comments.
- Set target grades, configure assessment weights and retrieve weighted averages, school periods and monthly trends.
- Optionally prioritize subjects needing support within exam urgency bands, without increasing the daily learning budget.
- Display automatic age bands and estimated budgets during setup; expose a per-child learning budget sensor and an opt-in grade average sensor.
- Manage grades through integration options and administrator actions.
- Include the DODENA graduation-cap icon and light/dark wordmarks for Home Assistant 2026.3 and newer.

## Upgrade

Install via HACS or replace the integration files, then restart Home Assistant. Existing child profiles and local planning data are retained. Grade-based prioritization is opt-in. To display grade summaries on a dashboard, explicitly enable the grade average sensor. Home Assistant Core 2025.12 or newer is supported; local branding requires 2026.3 or newer.
