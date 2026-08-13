import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BRANCH_RULE = "user/<feature-name>"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class VaultPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = read("AGENTS.md")
        cls.profile = read("PROFILE.md")
        cls.chief_skill = read(".agents/skills/chief-of-staff/SKILL.md")
        cls.check_in_skill = read(".agents/skills/check-in/SKILL.md")
        cls.eod_skill = read(".agents/skills/end-of-day-summary/SKILL.md")
        cls.heartbeat = read("automations/heartbeat.md")
        cls.notes_index = read("notes/README.md")
        cls.worker_prompt = read("templates/implementation-thread-prompt.md")
        cls.sources = read("sources/README.md")
        cls.root_readme = read("README.md")
        cls.worker_surfaces = (
            cls.agents,
            cls.profile,
            cls.chief_skill,
            cls.worker_prompt,
        )

    def test_every_worker_surface_requires_descriptive_user_branches(self):
        for document in self.worker_surfaces:
            with self.subTest(document=document[:40]):
                self.assertIn(BRANCH_RULE, document)
                self.assertIn("Every newly created Git branch", document)
                self.assertIn("lowercase kebab-case", document)
                self.assertIn("actual user outcome", document)

    def test_private_vault_changes_use_visible_workers_in_the_saved_checkout(self):
        vault_change_surfaces = (
            self.agents,
            self.profile,
            self.chief_skill,
            self.worker_prompt,
        )
        for document in vault_change_surfaces:
            with self.subTest(document=document[:40]):
                self.assertIn("private Chief-of-Staff vault", document)
                self.assertIn("visible", document)
                self.assertIn("worktree, feature branch, or pull request", document)
                self.assertIn("Product and all other repositories", document)

    def test_git_delivery_requires_an_existing_configured_private_backup(self):
        for document in self.worker_surfaces:
            with self.subTest(document=document[:40]):
                self.assertRegex(
                    document,
                    re.compile(
                        r"Git repository.{0,160}configured private backup remote",
                        re.IGNORECASE | re.DOTALL,
                    ),
                )
                self.assertIn("git push origin main", document)

    def test_unconfigured_vault_stays_non_git_and_reports_no_backup(self):
        self.assertIn("clean, non-Git starter", self.root_readme)
        for document in self.worker_surfaces:
            with self.subTest(document=document[:40]):
                self.assertIn("do not initialize Git or configure a remote", document)
                self.assertIn("not backed up", document)

    def test_direct_main_exception_preserves_primary_chief_delegation(self):
        for document in (self.agents, self.profile, self.chief_skill):
            with self.subTest(document=document[:40]):
                self.assertIn("primary Chief", document)
                self.assertIn("delegate", document.lower())
        self.assertIn("Management-only delegation does not change", self.agents)

    def test_worker_surfaces_reject_generic_branch_labels(self):
        for document in self.worker_surfaces:
            with self.subTest(document=document[:40]):
                self.assertNotIn("codex/", document)
                self.assertIn("generic path segments", document)
                self.assertIn("task IDs", document)
                self.assertIn("model names", document)
                self.assertIn("vague labels", document)

    def test_active_policy_has_no_starter_sync_workflow(self):
        active_documents = self.worker_surfaces + (self.sources,)
        obsolete_patterns = (
            re.compile(r"\bstarter[- ]sync", re.IGNORECASE),
            re.compile(r"\bsync(?:hronize)?\b.{0,40}\bstarter\b", re.IGNORECASE),
            re.compile(r"\bstarter\b.{0,40}\b(?:sync|synchronize)", re.IGNORECASE),
            re.compile(r"canonical.{0,40}starter", re.IGNORECASE),
            re.compile(r"\bstarter\b.{0,40}\bparity\b", re.IGNORECASE),
            re.compile(r"\bparity\b.{0,40}\bstarter\b", re.IGNORECASE),
            re.compile(r"\bport\b.{0,80}\bstarter\b", re.IGNORECASE),
            re.compile(r"\bstarter\b.{0,80}\bport\b", re.IGNORECASE),
            re.compile(r"\breusable\b.{0,80}\bstarter\b", re.IGNORECASE),
            re.compile(r"\bstarter\b.{0,80}\breusable\b", re.IGNORECASE),
            re.compile(r"$HOME/Documents/Codex/chief-of-staff-codex-starter"),
        )

        for document in active_documents:
            for pattern in obsolete_patterns:
                with self.subTest(document=document[:40], pattern=pattern.pattern):
                    self.assertNotRegex(document, pattern)

    def test_private_vault_backup_is_configured_without_a_baked_in_destination(self):
        self.assertIn("configured private backup remote", self.agents)
        self.assertIn("private remote's `main` SHA matches local `main`", self.chief_skill)

    def test_explicit_unresolved_reminders_persist_until_user_closure(self):
        reminder_surfaces = (
            self.agents,
            self.profile,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
        )
        for document in reminder_surfaces:
            with self.subTest(document=document[:40]):
                self.assertIn("explicit reminder", document.lower())
                self.assertIn("resolved, handled, withdrawn, or superseded", document)

    def test_reminder_cadence_is_low_noise_and_deduplicated(self):
        for document in (
            self.agents,
            self.profile,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("requested timing or context", document)
                self.assertIn("at most once per intended interval", document)
                self.assertIn("never default to hourly", document)

    def test_reminders_do_not_reclassify_worker_or_check_in_state(self):
        for document in (self.agents, self.chief_skill, self.check_in_skill):
            with self.subTest(document=document[:40]):
                lowered = document.lower()
                self.assertIn("only the user's explicit reminder request", lowered)
                self.assertIn("worker blockers", lowered)
                self.assertIn("check-in alerts", lowered)
                self.assertIn("skill-review reminders", lowered)

    def test_reminders_have_one_globally_scanned_durable_home(self):
        reminder_path = "notes/reminders.md"
        self.assertTrue((ROOT / reminder_path).is_file())
        self.assertIn(reminder_path, self.notes_index)
        for document in (
            self.agents,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn(reminder_path, document)

    def test_due_reminders_are_an_explicit_repeated_status_exception(self):
        for document in (self.check_in_skill, self.eod_skill):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "due explicit reminders are separate repeated-status exceptions",
                    document,
                )

    def test_user_facing_pull_request_references_are_linked_everywhere(self):
        self.assertIn(
            "[Team repository #42](https://example.invalid/pull/42)",
            self.agents,
        )
        for context in (
            "normal replies",
            "check-ins",
            "end-of-day summaries",
            "heartbeat alerts",
            "approval or blocker alerts",
            "task summaries",
        ):
            with self.subTest(context=context):
                self.assertIn(context, self.agents)
        self.assertIn("pull-request link is unavailable", self.agents)
        self.assertIn("never invent a URL", self.agents)
        self.assertIn("Link every pull request reference", self.check_in_skill)
        self.assertIn("Use titled PR links", self.eod_skill)
        self.assertIn("Follow the selected skill and AGENTS.md", self.heartbeat)


if __name__ == "__main__":
    unittest.main()
