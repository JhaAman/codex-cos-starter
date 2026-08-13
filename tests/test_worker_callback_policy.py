import csv
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def rows(path: str) -> dict[str, dict[str, str]]:
    with (ROOT / path).open(encoding="utf-8", newline="") as handle:
        return {row["scenario"]: row for row in csv.DictReader(handle)}


class WorkerCallbackPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = read("AGENTS.md")
        cls.profile = read("PROFILE.md")
        cls.worker_prompt = read("templates/implementation-thread-prompt.md")
        cls.worker_summary = read("templates/worker-summary.md")
        cls.chief_skill = read(".agents/skills/chief-of-staff/SKILL.md")
        cls.check_in_skill = read(".agents/skills/check-in/SKILL.md")
        cls.eod_skill = read(".agents/skills/end-of-day-summary/SKILL.md")
        cls.check_in_template = read("templates/check-in.md")
        cls.threads_readme = read("threads/README.md")
        cls.threads_index = read("threads/index.md")
        cls.heartbeat = read("automations/heartbeat.md")
        cls.coordination = rows(
            "tests/fixtures/dependency_coordination_scenarios.csv"
        )
        cls.active_contract = "\n".join(
            (
                cls.agents,
                cls.profile,
                cls.worker_prompt,
                cls.worker_summary,
                cls.chief_skill,
                cls.check_in_skill,
                cls.eod_skill,
                cls.check_in_template,
                cls.threads_readme,
                cls.heartbeat,
            )
        )

    def test_direct_callbacks_have_a_strict_allowlist(self):
        for document in (self.agents, self.worker_prompt, self.chief_skill):
            with self.subTest(document=document[:40]):
                self.assertIn("`NEEDS_USER`", document)
                self.assertIn("`NEEDS_USER_INTERVIEW`", document)
                self.assertIn("`URGENT_BLOCKER`", document)
                self.assertIn("`TASK_COMPLETED`", document)
                self.assertIn(
                    "the only direct worker-to-chief callbacks allowed",
                    document.lower(),
                )

    def test_true_user_blockers_callback_once_and_repeat_in_check_ins(self):
        self.assertIn("callback must begin `NEEDS_USER`", self.agents)
        self.assertIn("must begin `NEEDS_USER_INTERVIEW`", self.agents)
        for field in (
            "`Task`",
            "`Action`",
            "`Why`",
            "`Blocked`",
            "`Safe options`",
            "`Deadline`",
        ):
            with self.subTest(field=field):
                self.assertIn(field, self.agents)
        for document in (self.agents, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "at most one direct callback per unresolved blocking state",
                    document,
                )
                self.assertIn("Never repeat it directly", document)
        self.assertIn(
            "repeat it on later manual check-ins and heartbeats until answered",
            self.agents,
        )

    def test_interview_callback_never_reproduces_a_question(self):
        for document in (self.agents, self.worker_prompt):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "never include or reproduce an individual interview question",
                    document,
                )
        self.assertIn(
            "Action: Open this task and complete the interview there.",
            self.check_in_skill,
        )

    def test_routine_completion_never_sends_task_completed(self):
        for document in (
            self.agents,
            self.profile,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("Blockers only", document)
                self.assertIn("next hourly working-hours heartbeat", document)
        self.assertIn(
            "A routine worker must never send `TASK_COMPLETED`",
            self.agents,
        )
        self.assertIn(
            "Never send `TASK_COMPLETED` when the prompt says `Blockers only`",
            self.worker_prompt,
        )

    def test_immediate_completion_requires_user_to_request_it_for_the_exact_task(self):
        required = "the user explicitly requested an immediate completion notification for that exact task"
        for document in (
            self.agents,
            self.profile,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
            self.threads_readme,
            self.threads_index,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn(required, document)
        self.assertNotIn(
            "Chief deliberately marks the task",
            self.active_contract,
        )
        self.assertNotIn(
            "genuinely time-sensitive and the user is actively waiting",
            self.active_contract,
        )
        for field in ("`Task`", "`Result`", "`User action`"):
            with self.subTest(field=field):
                self.assertIn(field, self.worker_prompt)

    def test_routine_lifecycle_and_reverse_ack_message_types_are_absent(self):
        forbidden = (
            "DEPENDENCY_READY_ACK_RECORDED",
            "DEPENDENCY_CONSUMED",
            "CONSUMPTION_COMPLETE",
            "ANSWER_RELAY_ACK",
            "DEPENDENCY_ACK",
            "EXTERNAL_RESUME_SENT",
            "EXTERNAL_RESUME_ACK",
        )
        for marker in forbidden:
            with self.subTest(marker=marker):
                self.assertNotIn(marker, self.active_contract)

    def test_background_only_messages_never_create_a_chief_turn(self):
        for document in (self.agents, self.check_in_skill, self.eod_skill):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "never create a user-facing turn merely to narrate",
                    document.lower(),
                )
                self.assertIn("`DONT_NOTIFY`", document)
        self.assertNotIn("no action needed", self.active_contract.lower())

    def test_routine_progress_ci_and_pr_readiness_stay_task_local(self):
        for event in (
            "progress",
            "completion",
            "CI",
            "pull-request readiness",
        ):
            with self.subTest(event=event):
                self.assertIn(event.lower(), self.agents.lower())
        self.assertIn(
            "Do not send completion, PR-readiness, ordinary CI/review, optional "
            "suggestion, capacity, or status callbacks",
            self.worker_prompt,
        )
        self.assertIn(
            "Own non-user waiting, retries, and monitoring inside this task",
            self.worker_prompt,
        )

    def test_answer_relay_is_one_way(self):
        case = self.coordination["user answer relay"]
        self.assertEqual(case["expected_direct_messages"], "one Chief-to-worker answer")
        self.assertEqual(
            case["expected_action"],
            "worker records leaving NEEDS_USER task-locally and sends nothing back",
        )
        for document in (
            self.agents,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("relay the user's exact answer once", document)
                self.assertIn("sends nothing back", document)

    def test_dependency_handoff_is_one_way_and_at_most_one_message(self):
        case = self.coordination["validated dependency ready"]
        self.assertEqual(case["expected_direct_messages"], "one DEPENDENCY_READY")
        self.assertEqual(
            case["expected_action"],
            "dependent verifies and records downstream use task-locally; no reply",
        )
        for document in (
            self.agents,
            self.profile,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
            self.check_in_template,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("at most one direct `DEPENDENCY_READY`", document)
                self.assertIn("sends nothing back", document)

    def test_dependency_handoff_requires_declared_integrated_source(self):
        for phrase in (
            "exact producer task ID",
            "dependent task ID",
            "authoritative source branch",
            "`WAITING_ON_DEPENDENCY`",
            "validated and integrated",
            "Never send or accept `DEPENDENCY_READY` for work that exists only "
            "in an unintegrated branch or worktree",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.agents)
        self.assertIn("Never infer or wake unrelated work", self.worker_prompt)

    def test_failed_dependency_send_does_not_create_a_chief_callback(self):
        case = self.coordination["dependency messaging unavailable"]
        self.assertEqual(case["expected_direct_messages"], "none")
        self.assertEqual(
            case["expected_action"],
            "record the unsent handoff task-locally for pull discovery",
        )
        for document in (self.agents, self.worker_prompt, self.chief_skill):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "If direct task-to-task messaging is unavailable or fails, "
                    "record the unsent handoff task-locally",
                    document,
                )
                self.assertNotIn("fallback `DEPENDENCY_READY` callback", document)

    def test_dependency_consumption_is_task_local_and_sends_nothing_back(self):
        case = self.coordination["dependency consumed"]
        self.assertEqual(case["expected_direct_messages"], "none")
        self.assertEqual(
            case["expected_action"],
            "record verification and downstream use task-locally; no reply",
        )
        for document in (
            self.agents,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
            self.check_in_template,
            self.worker_summary,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("verification and downstream use task-locally", document)

    def test_unrelated_finished_and_no_action_workers_are_never_messaged(self):
        for scenario in (
            "unrelated worker",
            "completed recipient",
            "abandoned recipient",
            "superseded recipient",
            "archived recipient",
            "recipient with no remaining action",
        ):
            case = self.coordination[scenario]
            with self.subTest(scenario=scenario):
                self.assertEqual(case["expected_direct_messages"], "none")
                self.assertEqual(case["expected_action"], "reconcile locally without sending")
        for document in (
            self.agents,
            self.worker_prompt,
            self.chief_skill,
            self.check_in_skill,
            self.eod_skill,
            self.check_in_template,
            self.profile,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn(
                    "Never message a completed, abandoned, superseded, archived, "
                    "unrelated, or no-action worker",
                    document,
                )

    def test_external_waits_are_worker_owned_without_chief_messages(self):
        case = self.coordination["external wait"]
        self.assertEqual(case["expected_direct_messages"], "none")
        self.assertEqual(
            case["expected_action"],
            "worker owns monitoring and records progress task-locally",
        )
        for document in (self.agents, self.worker_prompt, self.chief_skill, self.check_in_skill):
            with self.subTest(document=document[:40]):
                self.assertIn("worker owns monitoring", document.lower())
                self.assertIn("`WAITING_ON_EXTERNAL`", document)

    def test_routine_cache_updates_are_batched(self):
        required = (
            "Do not commit or push the ledger for an individual routine callback, "
            "acknowledgement, completion, CI update, or dependency transition"
        )
        for document in (self.agents, self.chief_skill, self.check_in_skill):
            with self.subTest(document=document[:40]):
                self.assertIn(required, document)
        self.assertIn(
            "A genuine newly discovered user blocker may be recorded immediately",
            self.agents,
        )

    def test_heartbeat_delegates_to_exactly_one_skill_contract(self):
        self.assertIn(
            "At 6 PM on weekdays, run `$end-of-day-summary`. Otherwise run `$check-in`.",
            self.heartbeat,
        )
        self.assertIn("Follow the selected skill and AGENTS.md.", self.heartbeat)


if __name__ == "__main__":
    unittest.main()
