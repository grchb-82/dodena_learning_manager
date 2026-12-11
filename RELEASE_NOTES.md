# DODENA Learning Manager v0.1.0

Initial release of a local learning planner for Home Assistant.

## Features

- Configurable profiles for multiple children with optional birthdays and editable age-based study budgets.
- WebUntis and Schulmanager Online exam, timetable and homework sources.
- Five exam-preparation phases with subject-aware study sessions and automatic phase transitions.
- Daily planning based on lesson schedules, homework workload, urgency and available study time, including reduced Sunday budgets.
- Personal To-do integration with unfinished-session carryover, completion tracking and managed-task cleanup.
- Evening notifications for each child's outstanding school tasks and a combined family summary for parents.
- Persistent local state and configurable notification destinations supporting notify entities and legacy mobile app actions.
- German and English configuration interfaces, HACS metadata and installation documentation.

## Installation

Install via HACS as a custom integration or copy the component into `custom_components`. Restart Home Assistant, add DODENA Learning Manager and configure the family profiles. A writable personal To-do list is required for each child.
