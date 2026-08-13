# Codex Chief of Staff Starter

Run this, you'll get a single persistent thread (Chief) that you assign ALL your work to - all work will be delegated to worker agents. Context will be automatically managed. You get peace of mind.

## Setup

1 - Replace the two placeholders, then paste this prompt into a Codex task:

    Starter source: https://github.com/JhaAman/codex-cos-starter
    Destination: ~/Documents/Codex/chief-of-staff

    Create a private Chief of Staff vault at Destination from Starter source. Refuse to overwrite or merge into an existing destination. If Starter source is a Git URL, clone it into a disposable temporary directory and copy its working tree; if it is a local folder, copy that folder directly. Exclude every .git directory or file from the destination. Preserve the starter structure and file contents, remove temporary files, and leave the destination non-Git. Run python3 tools/verify_starter.py and python3 -m unittest discover -s tests -v from the destination. Do not personalize the vault, create external resources, install connectors, create automations, or claim the folder is a saved Codex project. Report the destination and validation results.

2 - Add the ~/Documents/Codex/chief-of-staff folder as a saved project in Codex desktop app

3 - Paste another prompt to your Codex task

    In the Codex desktop app, find the new saved project for the Codex chief of staff. It should be named something along the lines of "chief of staff". Create one local task in that project, name it exactly "Chief of Staff", pin it, and send this initial message to that task: "Use $bootstrap-chief-of-staff to discover my current work and initialize this Chief of Staff vault." Do not create a projectless task, install connectors, send external messages, or create any additional task. Report the linked Chief of Staff task after the message is accepted, and tell the user to navigate to their new chief, and no other information. One sentence max.


That should be it. Begin assigning work to your new Chief of Staff. 

## Skills

| Skill | Use it for |
| --- | --- |
| `$check-in` | Refresh live work, surface blockers and pending asks, and identify what can run next. |
| `$plan-overview` | See a read-only portfolio snapshot of active projects, owners, blockers, and next actions. |
| `$end-of-day-summary` | Reconcile the day's work, reviews, blockers, and next steps. |
