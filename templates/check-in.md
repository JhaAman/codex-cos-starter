# Chief of Staff Check-In

Date and time:
Scope:
Projects:

## Needs You Now

- **Short title:** Full action and why it matters.
- Put every unresolved `Waiting for the user —` approval, input, access, or decision request here first, with the linked task title. Repeat it until answered, withdrawn, or superseded.
- Treat a valid one-time `NEEDS_USER` callback as immediate discovery of the same task-local request; use the standard concise alert rather than echoing the raw worker payload.
- For `NEEDS_USER_TEXT_APPROVAL`, name the exact target and include the complete proposed text or exact diff without rewriting it.
- For `NEEDS_USER_INTERVIEW`, use `🚨 CHIEF INTERVIEW WAITING`, link the task, tell the user to open it and complete the interview there, and do not reproduce the question. Repeat until `INTERVIEW_COMPLETE`, withdrawn, or superseded, then clear the ledger state.

## Big Changes

- One short, self-contained change per bullet.

## Product Feedback

- Use routine evidence with a 50-root discovery budget and 10 tracked-thread recheck budget. Reconcile `notes/product-feedback-state.json` with `python3 tools/product_feedback.py reconcile --evidence <normalized snapshot>` and then `--write` only after the dry run validates.
- Include only the routine output: changed or urgent items, coverage warnings, and the reference to the durable full inventory in `notes/product-feedback-state.json`.
- Preserve cursors and prior facts when coverage is incomplete. Never close from Linear Done or a merged pull request alone; disposition and reporter communication must both be accounted for.

## Unread Research

- Run `python3 tools/research_docs.py check-in` during every check-in and include every returned item here with its title, absolute path, and short description.
- Repeat an item until the user explicitly says it is read and handled. The Chief records the acknowledgement with `python3 tools/research_docs.py acknowledge --path <exact returned path> --handled-by the user`; add `--allow-missing` only if the user explicitly handles a document deleted after the user read it. Opening, silence, or a prior check-in is never enough.
- Do not open or reproduce full document content by default. A missing unread document remains visible as missing until the user decides how to handle it.

## Codex Workers

- Include only a completed, blocked, or steerable task that matters now.
- Start with compact snapshots for every Current Context row. Open at most three full transcripts, only for a changed task, unresolved user request, terminal candidate, or dependency transition. Read History only when a named task, project, or declared dependency requires it.
- Validate `TASK_COMPLETED` only when the user explicitly requested an immediate completion notification for that exact task and Current Context says `Notify on completion`; discover `Blockers only` completion from task-local evidence during this bounded check-in.
- Treat `WAITING_ON_DEPENDENCY` and `DEPENDENCY_READY` as coordination, not a user alert unless the user must act. Accept readiness only for a declared task-ID edge and an exact validated source already integrated into the authoritative branch.
- Workers communicate only across a predeclared dependency edge, and only when the recipient must act. Never broadcast worker status or message unrelated workers.
- A producer sends at most one direct `DEPENDENCY_READY` to a predeclared dependent that must act. The dependent records verification and downstream use task-locally and sends nothing back. Failed sends remain task-local for pull discovery; the Chief never retries or repairs routine state by messaging a worker.
- Never message a completed, abandoned, superseded, archived, unrelated, or no-action worker.
- Treat `WAITING_ON_EXTERNAL` as worker-owned monitoring; discover its progress task-locally and do not send a routine lifecycle message.
- Never create a user-facing turn merely to narrate a background-only acknowledgement, completion, dependency, CI, or ledger update. Use `DONT_NOTIFY` when nothing actionable or meaningfully reportable changed.
- Link every known task as `[Task title](codex://threads/<thread-id>)`; if its real ID is not known yet, say the link is pending.

## Closure Maintenance

- Omit this section when no durable record changed.
- For each of at most three scanned tasks, record only the linked task, closure lane, evidence used, missing evidence if any, and archive decision.
- Keep this section out of the user-facing summary unless the user must act, the result is meaningful, or an active project changed.

## Chief Quality

- Weekday end-of-day owns the quality review. Omit this section from routine check-ins.

## Details for Follow-up

- **Same recognizable subject as the summary:** Best source link, time, owner, verified detail, uncertainty, why it matters, and next action.

## Source Coverage

- Sources refreshed, budgets used, retained cursors, and any `Last known` limitation. Name an incomplete Product Feedback discovery or recheck slice, capped compaction metadata, unavailable worker snapshot, or stale project source precisely.

Vault commit:
