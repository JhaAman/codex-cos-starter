# Codex Worker Tasks

`index.md` is the only durable registry for worker tasks. Keep all rows in that file under two headings:

- **Current Context:** normally 10–15 active, waiting, externally blocked, or otherwise genuinely current tasks. Default check-ins and overviews scan only this section.
- **History:** every other linked task, with enough result context to remain understandable. Moving a row here does not archive its Codex desktop task.

Current rows include a `Notify` value. Use `Blockers only` by default. Use `Notify on completion` only when the user explicitly requested an immediate completion notification for that exact task.

When a worker needs approval, input, access, or a decision from the user, record its state as `Waiting for the user — <exact approval or input>`. Do not record only `Blocked`.
