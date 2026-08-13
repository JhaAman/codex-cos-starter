---
name: plan-overview
description: Summarize the Chief of Staff vault at a high level from the one to three primary project notes and Current Context worker state. Use when asked what is in flight, where projects stand, what is blocked, who owns the next action, or for a portfolio snapshot.
---

# Plan Overview

Produce a concise snapshot after one immediate bounded refresh of the relevant approved Codex tasks and authoritative Git branch or pull-request state. This remains read-oriented; use `$check-in` for a broader live-source refresh.

## Sources

Read `PROFILE.md`, the `projects/index.md` Active Context section and its one to three linked notes, plus `threads/index.md` Current Context. Treat those records as a cache, then cross-check touched tasks against live Codex state and authoritative branch or pull-request state. Do not scan supporting projects or task History by default. If the user names an absent project or task, consult the supporting or historical section before claiming no context. Runtime completed, idle, or `notLoaded` is non-authoritative: a task is terminal only when its durable result and remaining action are recorded.

Reconcile meaningful drift found in touched work, including a landed dependency, task completion, unresolved user action, pull-request-ready or merged state, duplicate or superseded task, or completed producer handoff. If refresh is unavailable, label the state `Last known`, say when it was checked, and identify the missing source. Do not create or message workers from this skill. Do not turn routine archive housekeeping into portfolio status; mention a closure gap only when it obscures an active project's result, owner, blocker, or next action.

Target cache consistency no later than the next meaningful Chief turn or scheduled heartbeat. Perfect instant freshness would require polling or noisy callbacks and is not promised.

## Output

Use a compact table:

| Project | Status | Owner | Next action | Blocker / wait |
| --- | --- | --- | --- | --- |

Add sequencing notes only when they materially affect what can start. Link project notes and titled PRs when useful. For every specific Codex task with a known ID, link its recognizable title as `[Task title](codex://threads/<thread-id>)`; if the ID is unknown, say the link is pending.
