# Automations

Onboarding creates or updates this active thread heartbeat immediately after the vault is initialized.

- Name: chief-of-staff-hourly-check-in
- Target: the current pinned Chief task
- Timezone: the user's timezone
- Schedule: weekdays exactly hourly from 09:00 through 18:00
- 09:00–17:00: fast delta-first check-in
- 18:00: complete end-of-day reconciliation

heartbeat.md is the reviewed prompt and fallback contract. If the automation tool is unavailable or activation fails, onboarding must provide the exact manual specification and must not claim the heartbeat is active.
