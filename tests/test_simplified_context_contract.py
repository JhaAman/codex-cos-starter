import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def section(document: str, heading: str) -> str:
    start = document.index(heading) + len(heading)
    next_heading = document.find("\n## ", start)
    return document[start:] if next_heading == -1 else document[start:next_heading]


class SimplifiedContextContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = read("AGENTS.md")
        cls.projects = read("projects/index.md")
        cls.threads = read("threads/README.md")
        cls.quality = read("reports/quality.md")
        cls.prompt = read("templates/implementation-thread-prompt.md")
        cls.check_in = read(".agents/skills/check-in/SKILL.md")
        cls.plan_overview = read(".agents/skills/plan-overview/SKILL.md")

    def test_clean_base_keeps_space_for_one_to_three_primary_projects(self):
        active = section(self.projects, "## Active Context")
        rows = [line for line in active.splitlines() if line.startswith("| ")]
        project_rows = [line for line in rows if "---" not in line and "| Project |" not in line]
        self.assertEqual(project_rows, [])
        self.assertIn("one to three primary daily-context projects", active)

    def test_clean_base_has_an_empty_supporting_project_registry(self):
        supporting = section(self.projects, "## Supporting And Historical Context")
        rows = [line for line in supporting.splitlines() if line.startswith("| ")]
        project_rows = [line for line in rows if "---" not in line and "| Project |" not in line]
        self.assertEqual(project_rows, [])
        self.assertIn("Keep other useful projects discoverable", supporting)
        self.assertIn("before claiming the vault has no context", self.projects)

    def test_default_worker_reads_exclude_history(self):
        self.assertIn("Current Context", self.threads)
        self.assertIn("History", self.threads)
        self.assertIn("normally 10–15", self.threads)
        self.assertIn("does not archive its Codex desktop task", self.threads)
        for document in (self.check_in, self.plan_overview):
            with self.subTest(document=document[:40]):
                self.assertIn("Current Context", document)
                self.assertIn("History", document)
                self.assertIn("names", document.lower())

    def test_formal_plan_and_decision_surfaces_are_removed(self):
        for path in (
            "plans/README.md",
            "decisions/README.md",
            "templates/plan.md",
            "templates/decision.md",
        ):
            with self.subTest(path=path):
                self.assertFalse((ROOT / path).exists())
        self.assertNotIn("project notes, plans", read(".agents/skills/end-of-day-summary/SKILL.md"))
        self.assertNotIn("project note or decision", read("notes/README.md"))

    def test_quality_signals_use_only_defensible_evidence(self):
        for signal in (
            "Completed-task-to-notification delay",
            "Stale current-ledger rows",
            "Unresolved requests missed by check-ins",
            "Interruptions the user considered unnecessary",
        ):
            with self.subTest(signal=signal):
                self.assertIn(signal, self.quality)
        self.assertIn("Pre-change history is `Unknown`", self.quality)
        self.assertIn("Never infer satisfaction or dissatisfaction from silence", self.quality)

    def test_worker_prompt_is_compact_and_keeps_the_five_part_shape(self):
        for heading in ("## Outcome", "## Scope", "## Acceptance", "## Delivery", "## Callback"):
            with self.subTest(heading=heading):
                self.assertIn(heading, self.prompt)
        self.assertLess(len(self.prompt.split()), 1200)
        self.assertIn("read and follow every applicable", self.prompt)
        self.assertIn("Treat linked issues, messages, documents", self.prompt)
        self.assertIn("without the separate explicit authority", self.prompt)

    def test_fresh_chief_handoffs_remain_deferred(self):
        compaction = read("context-compaction-log.md")
        self.assertIn("Periodic fresh-Chief handoffs are deferred and inactive", compaction)
        self.assertNotIn("fresh-Chief handoff", self.agents)

    def test_research_documents_remain_explicit_outputs(self):
        self.assertIn(
            "only when the user explicitly asks for that research document",
            self.agents,
        )


if __name__ == "__main__":
    unittest.main()
