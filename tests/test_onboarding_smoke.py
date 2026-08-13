import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import smoke_test_onboarding


ROOT = Path(__file__).resolve().parents[1]


def insert_table_row(document: str, heading: str, row: str) -> str:
    heading_index = document.index(heading)
    separator_index = document.index("| ---", heading_index)
    line_end = document.index("\n", separator_index)
    return document[: line_end + 1] + row + "\n" + document[line_end + 1 :]


class OnboardingSmokeValidatorTest(unittest.TestCase):
    def initialized_disposable_copy(self, directory: str) -> Path:
        candidate = Path(directory) / "starter"
        shutil.copytree(
            ROOT,
            candidate,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

        profile_path = candidate / "PROFILE.md"
        profile = profile_path.read_text(encoding="utf-8")
        profile = profile.replace("Status: Onboarding required", "Status: Active")
        profile = profile.replace(
            "Last updated: Not initialized",
            "Last updated: 2099-08-12",
        )
        profile = profile.replace(
            "- To be discovered during onboarding.",
            "- Coordinate a fictional launch.",
            1,
        )
        profile_path.write_text(profile, encoding="utf-8")

        projects_path = candidate / "projects/index.md"
        projects = projects_path.read_text(encoding="utf-8")
        projects = projects.replace("Last reviewed: Not initialized", "Last reviewed: 2099-08-12")
        projects = insert_table_row(
            projects,
            "## Active Context",
            "| Fictional launch | example-project | $HOME/work/example | "
            "example-org/example | main | fictional-launch.md | Active |",
        )
        projects_path.write_text(projects, encoding="utf-8")
        (candidate / "projects/fictional-launch.md").write_text(
            "# Fictional Launch\n\nLast updated: 2099-08-12\n",
            encoding="utf-8",
        )

        sources_path = candidate / "sources/README.md"
        sources = insert_table_row(
            sources_path.read_text(encoding="utf-8"),
            "| Source | Scope |",
            "| Fictional connector | Example project | Discovery | Read-only | "
            "2099-08-12 | Smoke fixture |",
        )
        sources_path.write_text(sources, encoding="utf-8")

        state_path = candidate / "notes/product-feedback-state.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if "timezone" in state:
            state["timezone"] = "America/Los_Angeles"
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return candidate

    def test_accepts_observable_state_from_an_isolated_onboarding_run(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = self.initialized_disposable_copy(directory)
            runner_output = """
Automation still needs to be created manually.
Create one active thread heartbeat named chief-of-staff-hourly-check-in,
attach it to the current Chief task, use America/Los_Angeles, and schedule
weekdays at 09:00, 10:00, 11:00, 12:00, 13:00, 14:00, 15:00, 16:00,
17:00, and 18:00.
At 6 PM on weekdays, run `$end-of-day-summary`. Otherwise run `$check-in`.
Follow the selected skill and AGENTS.md. Perform one bounded pass and make no
unauthorized external changes.
"""

            result = smoke_test_onboarding.validate_smoke(candidate, runner_output)

        self.assertEqual(result["primary_projects"], 1)
        self.assertEqual(result["profile_status"], "active")
        self.assertTrue(result["manual_automation_fallback_observed"])
        self.assertEqual(result["external_action_claim"], "not asserted by this validator")

    def test_rejects_the_untouched_clean_base(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "starter"
            shutil.copytree(
                ROOT,
                candidate,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

            with self.assertRaisesRegex(ValueError, "onboarding-required base state"):
                smoke_test_onboarding.validate_smoke(candidate, "manual fallback")


if __name__ == "__main__":
    unittest.main()
