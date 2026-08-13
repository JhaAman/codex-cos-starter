# Notes

Use this directory for short-lived drafts and one-off captures that do not belong in a project note. Remove or consolidate notes when they stop helping.

`product-feedback-state.json` is the focused durable exception: it stores bounded source metadata and lifecycle state for the `#product-feedback` follow-through inbox. It must not contain full Slack messages, Linear descriptions, PR bodies, or other copied source content.

`notes/reminders.md` is the durable register for unresolved reminders the user explicitly requests. Check-ins read every active entry until the user closes it.
