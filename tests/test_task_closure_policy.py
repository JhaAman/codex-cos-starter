import csv
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def rows(path: str) -> dict[str, dict[str, str]]:
    with (ROOT / path).open(encoding="utf-8", newline="") as handle:
        return {row["scenario"]: row for row in csv.DictReader(handle)}


class TaskClosurePolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = read("AGENTS.md")
        cls.chief = read(".agents/skills/chief-of-staff/SKILL.md")
        cls.check_in = read(".agents/skills/check-in/SKILL.md")
        cls.eod = read(".agents/skills/end-of-day-summary/SKILL.md")
        cls.plan = read(".agents/skills/plan-overview/SKILL.md")
        cls.heartbeat = read("automations/heartbeat.md")
        cls.worker_prompt = read("templates/implementation-thread-prompt.md")
        cls.closure = rows("tests/fixtures/task_closure_scenarios.csv")
        cls.text_approval = rows("tests/fixtures/text_approval_scenarios.csv")

    def test_tiny_completed_task_needs_no_report(self):
        case = self.closure["tiny completed task"]
        self.assertEqual(
            (case["lane"], case["terminal"], case["report_required"], case["archive_state"]),
            ("routine", "yes", "no", "Ready"),
        )
        self.assertIn("A `reports/workers/` file and extra review are not required", self.agents)

    def test_important_completed_task_keeps_a_report(self):
        case = self.closure["important completed task"]
        self.assertEqual(
            (case["lane"], case["terminal"], case["report_required"], case["archive_state"]),
            ("important", "yes", "yes", "Ready"),
        )
        self.assertIn("Important, reusable, or decision-bearing", self.agents)

    def test_abandoned_and_superseded_tasks_capture_restart_evidence(self):
        for scenario in ("abandoned task", "superseded task"):
            with self.subTest(scenario=scenario):
                case = self.closure[scenario]
                self.assertEqual(case["lane"], "abandoned or superseded")
                self.assertEqual(case["archive_state"], "Ready")
        self.assertIn("exact restart condition or superseding task", self.agents)

    def test_unresolved_user_input_blocks_terminal_state(self):
        case = self.closure["runtime completed with unresolved user input"]
        self.assertEqual(
            (case["terminal"], case["archive_state"], case["user_visible"]),
            ("no", "No", "yes"),
        )
        self.assertIn("waiting on the user or a real external dependency is not terminal", self.agents)

    def test_unresolved_dependency_blocks_terminal_state_without_noise(self):
        case = self.closure["runtime completed with unresolved dependency"]
        self.assertEqual(
            (case["terminal"], case["archive_state"], case["user_visible"]),
            ("no", "No", "no"),
        )
        self.assertIn("waiting on the user or a real external dependency is not terminal", self.agents)

    def test_missing_evidence_stays_unarchived(self):
        case = self.closure["missing evidence"]
        self.assertEqual((case["terminal"], case["archive_state"]), ("no", "No"))
        self.assertIn("Closure pending — <exact missing evidence>", self.agents)

    def test_already_archived_task_is_not_reopened(self):
        case = self.closure["already archived task"]
        self.assertEqual((case["terminal"], case["archive_state"]), ("yes", "Yes"))
        self.assertIn("Skip already-archived tasks", self.check_in)

    def test_manual_and_eod_scans_are_bounded_and_quiet(self):
        self.assertIn("at most three recently checked Current Context rows", self.check_in)
        self.assertIn("at most three recent terminal-looking Current Context rows", self.eod)
        self.assertIn("not during an ordinary unattended heartbeat", self.check_in)
        self.assertIn("Keep closure maintenance out of the user-facing check-in", self.check_in)

    def test_runtime_state_never_proves_closure(self):
        for document in (self.agents, self.chief, self.check_in, self.eod, self.plan):
            with self.subTest(document=document[:40]):
                self.assertIn("runtime", document.lower())
                self.assertIn("terminal", document.lower())

    def test_current_claims_require_one_bounded_live_refresh(self):
        for document in (self.agents, self.chief, self.check_in, self.eod, self.plan):
            with self.subTest(document=document[:40]):
                self.assertIn("one immediate bounded refresh", document)
        self.assertIn("no later than the next meaningful Chief turn or scheduled heartbeat", self.agents)
        self.assertIn("last known", self.agents.lower())

    def test_selected_contracts_reconcile_meaningful_drift_without_polling(self):
        for drift in (
            "landed dependencies still shown as waiting",
            "active rows whose tasks completed",
            "completed rows still needing the user",
            "pull-request-ready or merged state",
            "duplicate or superseded tasks",
            "producers that already handed off",
        ):
            with self.subTest(drift=drift):
                self.assertIn(drift, self.eod)
        self.assertIn("Never sleep, repeatedly poll", self.agents)

    def test_collaborative_repository_text_waits_for_exact_approval(self):
        for scenario in (
            "organizational repository README edit",
            "team repository pull request description edit",
            "user-designated collaborative personal repository",
        ):
            with self.subTest(scenario=scenario):
                case = self.text_approval[scenario]
                self.assertEqual(
                    (case["approval_required"], case["allowed_without_new_approval"]),
                    ("yes", "no"),
                )
        for document in (self.agents, self.chief, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn("NEEDS_USER_TEXT_APPROVAL", document)
                self.assertIn("exact proposed text or exact diff", document)
                self.assertIn("collaborative repository", document.lower())

    def test_solo_repository_text_proceeds_under_existing_authority(self):
        for scenario in (
            "solo repository README edit",
            "solo repository authorized ready pull request title and description",
        ):
            with self.subTest(scenario=scenario):
                case = self.text_approval[scenario]
                self.assertEqual(
                    (case["approval_required"], case["allowed_without_new_approval"]),
                    ("no", "yes"),
                )
        for document in (self.agents, self.chief, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn("personal or solo repository", document.lower())
                self.assertIn("without a second", document.lower())
                self.assertIn("expected ready pull request", document.lower())

    def test_repository_classification_uses_context_and_asks_when_ambiguous(self):
        case = self.text_approval["ambiguous collaboration context"]
        self.assertEqual(
            (case["approval_required"], case["allowed_without_new_approval"]),
            ("clarification", "no"),
        )
        for document in (self.agents, self.chief, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn("collaboration context", document.lower())
                self.assertIn("organizational or work", document.lower())
                self.assertIn("another human reviewer or maintainer", document.lower())
                self.assertIn("bounded clarification", document.lower())
        self.assertIn("Collaboration context: collaborative | solo | unclear", self.worker_prompt)

    def test_exact_user_text_can_proceed_only_unchanged(self):
        case = self.text_approval["exact user-supplied text"]
        self.assertEqual(
            (case["approval_required"], case["allowed_without_new_approval"]),
            ("no", "yes if unchanged"),
        )
        for document in (self.agents, self.chief, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn("authoritative", document)
                self.assertIn("must be used unchanged", document)

    def test_text_policy_does_not_relax_independent_action_gates(self):
        for scenario in (
            "GitHub review comment",
            "resolve review thread",
            "merge",
            "deploy",
        ):
            with self.subTest(scenario=scenario):
                case = self.text_approval[scenario]
                self.assertEqual(
                    (case["approval_required"], case["allowed_without_new_approval"]),
                    ("independent", "no"),
                )
        for gate in (
            "GitHub review comments or replies",
            "resolving review threads",
            "merge",
            "deploy",
            "delete",
            "Slack or email sends",
        ):
            with self.subTest(gate=gate):
                self.assertIn(gate, self.agents)

    def test_machine_maintained_state_does_not_create_text_approval_noise(self):
        for scenario in (
            "private ledger row",
            "task-local machine status",
            "private Chief check-in",
            "private project-status note",
            "private project note",
            "private worker report",
            "test fixture",
            "generated artifact",
        ):
            with self.subTest(scenario=scenario):
                self.assertEqual(self.text_approval[scenario]["approval_required"], "no")
        for excluded in (
            "private Chief check-ins",
            "project-status notes",
            "ledger rows",
            "task-local statuses",
            "worker reports",
            "test fixtures",
            "generated artifacts",
        ):
            with self.subTest(excluded=excluded):
                self.assertIn(excluded, self.agents)

    def test_old_report_for_every_task_rule_is_absent(self):
        self.assertNotIn(
            "Archive a worker only after its result is saved under `reports/workers/`",
            self.agents,
        )
        self.assertNotIn(
            "Return the completed `templates/worker-summary.md` contract as this task's final report",
            self.worker_prompt,
        )


if __name__ == "__main__":
    unittest.main()
