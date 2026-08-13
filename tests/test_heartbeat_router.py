import unittest
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEDULED_HOURS = tuple(range(9, 19))
APPROVED_PROMPT = (
    "At 6 PM on weekdays, run `$end-of-day-summary`. Otherwise run `$check-in`. "
    "Follow the selected skill and AGENTS.md. Perform one bounded pass and make "
    "no unauthorized external changes."
)


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def fenced_prompt(document: str) -> str:
    marker = "```text\n"
    start = document.index(marker) + len(marker)
    return document[start : document.index("\n```", start)]


def selected_skills(local_time: datetime) -> list[str]:
    if (
        local_time.weekday() >= 5
        or local_time.hour not in SCHEDULED_HOURS
        or local_time.minute != 0
    ):
        return []
    if local_time.weekday() < 5 and local_time.hour == 18:
        return ["$end-of-day-summary"]
    return ["$check-in"]


class HeartbeatRouterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heartbeat = read("automations/heartbeat.md")
        cls.prompt = fenced_prompt(cls.heartbeat)
        cls.agents = read("AGENTS.md")
        cls.profile = read("PROFILE.md")
        cls.automation_readme = read("automations/README.md")
        cls.root_readme = read("README.md")
        cls.sources = read("sources/README.md")
        cls.check_in = read(".agents/skills/check-in/SKILL.md")
        cls.eod = read(".agents/skills/end-of-day-summary/SKILL.md")

    def test_reviewed_prompt_is_exactly_the_approved_thin_router(self):
        self.assertEqual(self.prompt, APPROVED_PROMPT)
        for document in (
            self.heartbeat,
            self.profile,
            self.automation_readme,
            self.root_readme,
        ):
            with self.subTest(document=document[:40]):
                self.assertIn("09:00 through 18:00", document)

    def test_ordinary_hours_select_only_check_in(self):
        for local_time in (
            datetime(2026, 7, 27, 9),
            datetime(2026, 7, 27, 13),
            datetime(2026, 7, 27, 17),
        ):
            with self.subTest(local_time=local_time):
                self.assertEqual(selected_skills(local_time), ["$check-in"])

    def test_unscheduled_times_do_not_run(self):
        for local_time in (
            datetime(2026, 7, 27, 8),
            datetime(2026, 7, 27, 9, 1),
            datetime(2026, 7, 27, 19),
        ):
            with self.subTest(local_time=local_time):
                self.assertEqual(selected_skills(local_time), [])

    def test_weekday_18_selects_only_end_of_day_summary(self):
        for local_time in (
            datetime(2026, 7, 27, 18),
            datetime(2026, 7, 28, 18),
        ):
            with self.subTest(local_time=local_time):
                self.assertEqual(
                    selected_skills(local_time),
                    ["$end-of-day-summary"],
                )

    def test_weekends_do_not_run(self):
        for local_time in (
            datetime(2026, 8, 1, 18),
            datetime(2026, 8, 2, 18),
        ):
            with self.subTest(local_time=local_time):
                self.assertEqual(selected_skills(local_time), [])

    def test_unused_feature_review_runs_only_at_13(self):
        self.assertIn(
            "Only the 13:00 heartbeat may review an unused Chief feature",
            self.agents,
        )
        self.assertIn(
            "only at 13:00, inspect `skill-usage.md`",
            self.check_in,
        )
        self.assertNotIn("skill-usage.md", self.prompt)

    def test_selected_contracts_own_detailed_behavior(self):
        contracts = {
            "source scope": (
                self.check_in + self.eod,
                "sources/README.md",
            ),
            "unresolved user needs": (
                self.agents,
                "Put every unresolved ordinary request or interview wait",
            ),
            "task-local background inspection": (
                self.check_in,
                "latest task-local status or final report",
            ),
            "dependency handoffs": (
                self.agents,
                "Worker Dependency Handoffs",
            ),
            "bounded freshness": (
                self.agents,
                "Perform only one bounded pass",
            ),
            "compaction logging": (
                self.agents,
                "context-compaction-log.md",
            ),
            "daily feature review": (
                self.agents,
                "Only the 13:00 heartbeat may review an unused Chief feature",
            ),
            "no sleep or polling": (
                self.agents,
                "Never sleep, repeatedly poll",
            ),
            "notification filtering": (
                self.profile,
                "Stay silent when nothing meaningful changed",
            ),
            "safety boundaries": (
                self.agents,
                "Never send Slack or email",
            ),
            "end-of-day formatting": (
                self.eod,
                "**Ready for colleagues:**",
            ),
        }
        for behavior, (document, phrase) in contracts.items():
            with self.subTest(behavior=behavior):
                self.assertIn(phrase, document)

        for duplicated_detail in (
            "NEEDS_USER",
            "DEPENDENCY_READY",
            "context-compaction-log.md",
            "skill-usage.md",
            "Ready for colleagues",
            "same-day pull request",
        ):
            with self.subTest(duplicated_detail=duplicated_detail):
                self.assertNotIn(duplicated_detail, self.prompt)

    def test_source_registry_starts_empty_and_onboarding_discovers_scope(self):
        self.assertIn("| Source | Scope |", self.sources)
        self.assertNotIn("example-org", self.sources)
        self.assertIn(
            "every installed connector the user has already authorized",
            self.sources,
        )
        self.assertIn(
            "not just reachability",
            self.sources,
        )
        self.assertLess(
            self.check_in.index("sources/README.md"),
            self.check_in.index("other approved live sources"),
        )


if __name__ == "__main__":
    unittest.main()
