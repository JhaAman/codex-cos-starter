# Chief Context Compaction Log

Last updated: Not initialized

This is the metadata-only record of context compactions affecting the primary Chief task and of later problems credibly caused by bounded context. Never copy raw transcripts, replacement summaries, prompts, or secrets here.

## Reconciliation State

- Routine metadata cursor: Not initialized.
- Last completed full metadata reconciliation: Never.
- Full reconciliation cursor: Not initialized.
- If a pass is capped or unavailable, retain the prior cursor and record the exact gap.

## Classification And Attribution Rules

- Observed: an explicit compacted or context_compacted event.
- Strongly inferred: platform metadata shows both a new context-window lineage and compaction-produced replacement history without an explicit marker.
- Token drops, summaries, omissions, contradictions, repeated work, and ordinary model mistakes are not sufficient evidence.
- Deduplicate events by full platform window ID when available.
- Record a later impact only when concrete evidence supports both causation and the counterfactual that unbounded context likely would have prevented it.
- Periodic fresh-Chief handoffs are deferred and inactive.

## Compaction Events

| Log ID | Timestamp | Affected Chief task | Status | Evidence | Window ID | Known measurements | Retained or lost | Immediate mitigation / follow-up |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

## Credibly Attributable Impacts

None.
