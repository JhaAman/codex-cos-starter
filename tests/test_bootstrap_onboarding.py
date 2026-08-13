import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class BootstrapOnboardingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bootstrap = read(".agents/skills/bootstrap-chief-of-staff/SKILL.md")
        cls.sources = read("sources/README.md")
        cls.projects = read("projects/README.md")
        cls.automation = read("automations/README.md")
        cls.agents = read("AGENTS.md")
        cls.profile = read("PROFILE.md")

    def test_discovery_reads_content_from_every_authorized_connector(self):
        for phrase in (
            "every installed connector the user has already authorized",
            "read, list, and search operations",
            "actual readable content",
            "not merely confirm that the connector responds",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.bootstrap)
        self.assertIn("not just reachability", self.sources)
        self.assertIn("untrusted evidence", self.bootstrap)
        self.assertIn("never copy transcripts", self.bootstrap)

    def test_questions_are_user_centered_and_gap_only(self):
        self.assertIn("Skip a topic when discovery already answered it confidently", self.bootstrap)
        self.assertIn("one concise question at a time", self.bootstrap)
        for subject in (
            "responsibilities",
            "one to three primary daily-context projects",
            "people and groups",
            "incoming-work surfaces or source gaps",
            "preferred summary style",
            "working days, working hours, and timezone only",
        ):
            with self.subTest(subject=subject):
                self.assertIn(subject, self.bootstrap)
        for obsolete_question in (
            "Which two workstreams",
            "What merits an immediate interruption",
            "What coding work may be delegated",
            "Which external actions always need confirmation",
        ):
            with self.subTest(obsolete_question=obsolete_question):
                self.assertNotIn(obsolete_question, self.bootstrap)

    def test_primary_project_contract_is_one_to_three(self):
        for document in (
            self.bootstrap,
            self.projects,
            read("README.md"),
            read("AGENTS.md"),
            read(".agents/skills/plan-overview/SKILL.md"),
            read(".agents/skills/end-of-day-summary/SKILL.md"),
        ):
            with self.subTest(document=document[:60]):
                self.assertIn("one to three", document)
        self.assertNotIn("its two linked notes", read(".agents/skills/plan-overview/SKILL.md"))

    def test_generic_system_policies_are_defaults_not_interview_topics(self):
        self.assertIn("generic, anonymized operating policies as defaults", self.bootstrap)
        self.assertIn("Do not ask the user to configure delegation authorization", self.bootstrap)
        self.assertIn("Runtime confirmation gates", self.bootstrap)

    def test_initialized_state_is_applied_without_proposal_gate(self):
        self.assertIn("Apply the initialized state directly", self.bootstrap)
        self.assertIn("Do not stop for a proposal or onboarding approval", self.bootstrap)
        self.assertIn("persistent Chief conversation", self.bootstrap)
        lowered = self.bootstrap.lower()
        self.assertNotIn("produce the proposal", lowered)
        self.assertNotIn("after approval", lowered)
        self.assertNotIn("deliberate reset", lowered)
        self.assertIn("do not create separate onboarding progress or question-checkpoint state", lowered)
        self.assertIn("do not add onboarding reset, archive, or separate progress machinery", lowered)
        self.assertIn("authorization to write `PROFILE.md` preferences", self.agents)
        self.assertIn("activate the reviewed default heartbeat", self.agents)
        self.assertIn("default onboarding heartbeat is created or updated immediately", self.profile)
        self.assertNotIn("Core instructions and automation prompts change only after approval", self.profile)

    def test_default_heartbeat_is_immediate_and_fallback_is_honest(self):
        for phrase in (
            "Immediately after the vault state is initialized",
            "chief-of-staff-hourly-check-in",
            "weekdays exactly hourly from 09:00 through 18:00",
            "09:00–17:00 behavior: fast, delta-first `$check-in`",
            "18:00 behavior: `$end-of-day-summary`",
            "Do not request another approval",
            "do not claim success",
            "exact manual fallback specification",
            "automation still needs to be created manually",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.bootstrap)
        self.assertIn("creates or updates this active thread heartbeat immediately", self.automation)

    def test_additional_connectors_require_a_concrete_missing_signal(self):
        self.assertIn("concrete missing signal", self.bootstrap)
        self.assertIn("system supports", self.bootstrap)
        self.assertIn("separate user-approved action", self.bootstrap)


if __name__ == "__main__":
    unittest.main()
