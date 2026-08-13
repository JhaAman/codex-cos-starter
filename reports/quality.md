# Chief Quality Signals

Last updated: Not initialized

Review this once at the daily 18:00 pass. Update it only when a value or its exact evidence changes. Pre-change history is `Unknown`; do not reconstruct it from weak proxies.

## Snapshot

| Signal | Current value | Evidence coverage |
| --- | --- | --- |
| Completed-task-to-notification delay | Unknown | No samples |
| Stale current-ledger rows | 0 | Empty starter ledger |
| Unresolved requests missed by check-ins | 0 confirmed misses | No completed check-ins |
| Interruptions the user considered unnecessary | 0 confirmed examples | No user feedback recorded |

## Definitions

- Completed-task-to-notification delay: elapsed time from an exact task-local completion timestamp to the first exact Chief user-facing completion timestamp.
- Stale current-ledger rows: Current Context rows whose exact Last checked timestamp is more than 24 hours old.
- Unresolved requests missed by check-ins: scheduled check-ins that ran after a user request was known but omitted the linked task.
- Interruptions the user considered unnecessary: immediate alerts the user explicitly said were unnecessary.
- Never infer satisfaction or dissatisfaction from silence.

## Evidence Log

| Event time | Signal | Task | Related time | Mode / evidence |
| --- | --- | --- | --- | --- |
