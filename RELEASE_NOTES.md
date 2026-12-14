# v0.1.8.1 – Journal Startup Recovery

## Fixes

- Restore the required manual-effort reconciliation function in the learning journal to resolve startup failures caused by an older journal module.
- Preserve correct daily workload accounting after manual learning entries are edited, deleted or moved to another day.

## Upgrade

Apply this recovery patch on top of v0.1.8 and restart Home Assistant. Existing configuration and learning journal data do not require a reset.
