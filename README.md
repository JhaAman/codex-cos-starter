# Codex Chief of Staff Starter

This folder is a clean, non-Git starter. Onboarding discovers the user's work, selects one to three primary daily-context projects, and activates the default weekday heartbeat from 09:00 through 18:00 in the user's timezone. Setup has exactly three phases.

## Phase 1 — Copy and prepare the vault

Replace the two placeholders, then paste this prompt into a Codex task:

    Starter source: <LOCAL_FOLDER_OR_GIT_URL>
    Destination: <ABSOLUTE_DESTINATION_PATH>

    Create a private Chief of Staff vault at Destination from Starter source. Refuse to overwrite or merge into an existing destination. If Starter source is a Git URL, clone it into a disposable temporary directory and copy its working tree; if it is a local folder, copy that folder directly. Exclude every .git directory or file from the destination. Preserve the starter structure and file contents, remove temporary files, and leave the destination non-Git. Run python3 tools/verify_starter.py and python3 -m unittest discover -s tests -v from the destination. Do not personalize the vault, create external resources, install connectors, create automations, or claim the folder is a saved Codex project. Report the destination and validation results.

## Phase 2 — Add one saved Codex project

In the Codex desktop app, add the resulting destination folder as a saved project. This is the only manual step: native Codex tools do not expose a create-project action, and Computer Use cannot control com.openai.codex.

## Phase 3 — Create and start the Chief task

Replace the placeholder with the saved project name, then paste this prompt into any Codex task:

    Saved project: <SAVED_PROJECT_NAME>

    In the Codex desktop app, find the saved project whose name exactly matches Saved project. Create one local task in that project, name it exactly "Chief of Staff", pin it, and send this initial message to that task: "Use $bootstrap-chief-of-staff to discover my current work and initialize this Chief of Staff vault." Do not create a projectless task, install connectors, send external messages, or create any additional task. Report the linked Chief of Staff task after the message is accepted.

## Skills

| Skill | Use it for |
| --- | --- |
| `$bootstrap-chief-of-staff` | Run onboarding or refresh the Chief's responsibilities, priorities, sources, and preferences. |
| `$check-in` | Refresh live work, surface blockers and pending asks, and identify what can run next. |
| `$plan-overview` | See a read-only portfolio snapshot of active projects, owners, blockers, and next actions. |
| `$end-of-day-summary` | Reconcile the day's work, reviews, blockers, and next steps. |
| `$chief-of-staff` | Scope, delegate, steer, inspect, and close authorized work through Codex worker tasks. |
