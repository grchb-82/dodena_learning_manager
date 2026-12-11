# DODENA Learning Manager v0.1.2 – On-demand learning plans

## Fixes

- Reserve learning time for retained tasks when an exam temporarily disappears or previous-phase cleanup has not been confirmed.
- Prevent unconfirmed task creation from being retried when no learning time is available.
- Preserve previous-phase reminders on repeated planning runs.

## New features

- Run today's learning plan immediately, for a single child or the whole family, regardless of the automatic planning window.
- Use **Run learning plan now** buttons on child devices or on the family device.
- Request a school-source refresh separately, without creating or changing To-do items.
- Optionally receive per-child results with the learning budget, estimated homework effort, completed learning time, reserved time, allocated time and confirmed open learning tasks.
- Manual operations do not send evening notifications or consume scheduled planning slots.

## Actions

Plan for one child (configured name or ID):

```yaml
action: dodena_learning_manager.plan_now
data:
  child: Simon
```

Plan for all children:

```yaml
action: dodena_learning_manager.plan_now
```

Request a refresh of the configured school sources:

```yaml
action: dodena_learning_manager.refresh_sources
data:
  child: Simon
```

Both actions support optional response data. Administrator access is required for direct user calls, including the planning buttons.

## Notes

The source refresh requests a Home Assistant entity update; the school integration determines whether fresh remote data can be fetched. Learning tasks are generated for eligible upcoming exams and available learning time. Unconfirmed remote changes may delay task creation. Restart Home Assistant after upgrading to load the new actions and buttons.
