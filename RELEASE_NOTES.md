# DODENA Learning Manager v0.1.3 – Homework backlog and subject-aware planning

## Fixes

- Prevent old and undated homework from bypassing the configured filters through matching personal To-do entries.
- Discard stale daily homework estimates when upgrading or changing the homework policy.
- Use the subject and assessment type from Schulmanager exam descriptions for learning tasks and grade matching, while preserving existing exam identities.

## New features

- Configure homework deduction, maximum overdue age (0, 3, 7, 14 days or unlimited), and inclusion of undated homework per child.
- Recalculate the daily homework estimate explicitly without clearing completed learning time.
- Receive detailed homework counts, current and charged homework minutes, planning reasons and source-specific failure codes in manual action responses.

## Usage

After restarting Home Assistant, open the child configuration to adjust the homework policy. The default age limit is seven days; undated homework is excluded. Previously enabled legacy backlog settings map to unlimited age and inclusion of undated work. Original school homework and personal homework copies are not modified by the filters.

To recalculate homework effort and run today's learning plan immediately:

```yaml
action: dodena_learning_manager.plan_now
data:
  child: Lukas
  reset_homework: true
```

A structured school due date takes precedence over a recognized listing date. Personal dates cannot override the original school's age or undated filter. The time estimates remain approximate; current eligible homework can still consume the available learning budget.
