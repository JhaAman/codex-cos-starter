---
name: end-of-day-summary
description: Draft a concise end-of-day summary from live GitHub state, the one to three primary project notes, Current Context worker tasks, and user-facing actions. Use when asked what happened today, what needs review, what is blocked, or what should be picked up next.
---

# End-of-Day Summary

Perform one immediate bounded refresh for the weekday complete reconciliation that routine hourly check-ins intentionally defer. Keep it fail-soft: preserve prior facts, cursors, and complete inventories when a source is capped or unavailable; label affected claims `Last known` with the prior check time.

## Workflow

1. Read `sources/README.md`, `PROFILE.md`, `notes/reminders.md`, today's meaningful check-ins, the complete one to three Active Context project notes, and the worker Current Context section. This is the full project-note review deferred by routine check-ins; read supporting history only for a named or active dependency.
2. Get compact snapshots for every Current Context worker. Open a full transcript only for a changed task, unresolved user request, terminal candidate, or dependency transition; refresh authoritative Git branch or pull-request state for touched tasks.
3. Apply the `Explicit Reminder Lifecycle` in `.agents/skills/check-in/SKILL.md`. Use each reminder's requested timing or context, never default to hourly, surface a due reminder at most once per intended interval, and keep it active until the user says the issue is resolved, handled, withdrawn, or superseded.
4. Run `python3 tools/research_docs.py check-in` and include every returned item under `Unread Research`. It discovers existing documents only; it does not authorize or cause research-document creation. Explicitly requested research documents carry one bounded `Research question:` header; surface the returned document link, task link, exact question, and description without rereading full documents. If the question is unavailable, say so rather than inferring one. Keep surfacing each item until the user explicitly says it was read and handled; then the Chief records it with `research_docs.py acknowledge --path <returned path> --handled-by the user` (and `--allow-missing` only if the user explicitly handles a deleted document).
5. Run the complete Product Feedback inventory sweep for `notes/product-feedback-state.json`. Use `mode: full`, read at most 200 roots after the durable watermark, and recheck every tracked non-closed item up to the 200-thread cap. Record both discovery and recheck coverage. Dry-run `python3 tools/product_feedback.py reconcile --evidence <file>`, then rerun with `--write`. A cursor, cap, or source error leaves `last_full_reconcile_at` unchanged and must be reported honestly; never drop untouched inventory. Include every full-mode actionable exception under `Product Feedback`. This complete inventory reconciliation occurs only here, not in a routine check-in.
6. Include only material progress, review-ready work, blockers, decisions, and tomorrow's next action.
   - Treat a valid one-time worker `NEEDS_USER` or `NEEDS_USER_INTERVIEW` callback as immediate discovery of the same task-local need and put it under `Needs you`; never reproduce an interview question.
   - Put `NEEDS_USER_TEXT_APPROVAL` under `Needs you` with the exact target and complete proposed text or diff; do not rewrite it.
   - Discover routine `Blockers only` completion from task-local evidence; do not require or reward a completion callback.
   - `WAITING_ON_DEPENDENCY` and `DEPENDENCY_READY` coordination are not user alerts unless the user must act.
   - Reconcile landed dependencies still shown as waiting, active rows whose tasks completed, completed rows still needing the user, pull-request-ready or merged state missing from project notes, duplicate or superseded tasks, and producers that already handed off.
   - Apply the declared dependency contract from `AGENTS.md`: the producer sends at most one direct `DEPENDENCY_READY` to a predeclared dependent that must act; the dependent records verification and downstream use task-locally and sends nothing back; failed sends remain task-local for pull discovery; and the Chief never repairs routine state by messaging a worker.
   - Never message a completed, abandoned, superseded, archived, unrelated, or no-action worker.
   - Never create a user-facing turn merely to narrate a background-only acknowledgement, completion, dependency, CI, or ledger update. Use `DONT_NOTIFY` when nothing actionable or meaningfully reportable changed.
7. Run one bounded closure scan of at most three recent terminal-looking Current Context rows using evidence already exposed by the normal refresh.
   - Apply the proportional closure gate in `AGENTS.md`; runtime state alone never proves closure.
   - Use a ledger or project-note result for routine work, a worker report plus the relevant note for important/reusable/decision-bearing work, and a stop reason plus reusable output and restart condition for abandoned or superseded work.
   - Leave missing-evidence or unresolved-user/dependency work unarchived. Do not reopen long transcripts, rewrite history, or bulk-archive.
8. Reconcile all compaction metadata for the primary Chief task since the last completed full-reconciliation cursor in `context-compaction-log.md`. Deduplicate by platform window ID. If the metadata source is capped or unavailable, preserve the cursor, record the gap, and do not claim the reconciliation complete.
9. Review `reports/quality.md` once. Update it only when a value or exact evidence changed; surface only a new miss, stale row, explicit unnecessary-interruption report, or meaningful delay change.
10. Exclude routine activity, repeated status, drafts that need no action, abandonment already recorded elsewhere, and closure maintenance that does not affect the user or a primary project. Product Feedback exceptions and due explicit reminders are separate repeated-status exceptions under their own lifecycle rules.
11. Save the private summary under `reports/YYYY-MM-DD.md` only when the user asks for durable retention or the active workflow requires it. Keep it brief and factual; private operational reports do not require `NEEDS_USER_TEXT_APPROVAL`.

One bounded refresh per closeout is enough. Do not loop to force completeness. Record exact stale sources and retained cursors so the next weekday end-of-day run can continue safely.

## Output

Keep it brief and group by action:

- **Needs you:** decisions, access, reviews, or replies.
- **Ready for colleagues:** non-draft PRs or artifacts ready for review.
- **Unread Research:** every document still awaiting the user's explicit read-and-handled acknowledgement.
- **Product Feedback:** every exception rendered by the durable Product Feedback inbox, one line each.
- **Completed:** landed or durably finished work.
- **Next:** the smallest safe next action.

Use titled PR links. For every specific Codex task with a known ID, link its recognizable title as `[Task title](codex://threads/<thread-id>)`; if the ID is unknown, say the link is pending. Do not send the summary externally without explicit approval.
