import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "research_docs.py"


class ResearchDocumentsTest(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.library = Path(self.tempdir.name) / "research"
        self.library.mkdir()
        self.state = self.library / ".state.json"

    def tearDown(self):
        self.tempdir.cleanup()

    def run_cli(self, *arguments, check=True):
        return subprocess.run(
            [
                sys.executable,
                str(CLI),
                "--root",
                str(self.library),
                "--state",
                str(self.state),
                *arguments,
            ],
            text=True,
            capture_output=True,
            check=check,
        )

    def write_document(self, name, body):
        path = self.library / name
        path.write_text(body, encoding="utf-8")
        return path

    def test_first_discovery_repeats_until_explicit_acknowledgement(self):
        document = self.write_document(
            "runtime-plan.md",
            "# Runtime plan\n\nReplace the recurring terminal runtime with a supervised agent.\n",
        )
        first = self.run_cli("check-in").stdout
        first_state = self.state.read_text(encoding="utf-8")
        second = self.run_cli("check-in").stdout
        self.assertIn("Runtime plan", first)
        self.assertIn(str(document), first)
        self.assertIn("supervised agent", first)
        self.assertEqual(first, second)
        self.assertEqual(first_state, self.state.read_text(encoding="utf-8"))

        self.run_cli("acknowledge", "--path", str(document), "--handled-by", "the user")
        self.assertEqual(self.run_cli("check-in").stdout.strip(), "No unread research documents.")
        state = json.loads(self.state.read_text(encoding="utf-8"))
        entry = next(iter(state["documents"].values()))
        self.assertEqual(entry["status"], "handled")
        self.assertEqual(entry["handled_by"], "the user")

    def test_renders_linked_document_and_source_task(self):
        document = self.write_document(
            "linked.md",
            "# Linked research\n\n"
            "Source task: [CoS · Linked task](codex://threads/00000000-0000-0000-0000-000000000000)\n\n"
            "Research question: What should this linked research answer?\n\n"
            "The conclusion.\n",
        )
        output = self.run_cli("check-in").stdout
        self.assertIn(f"[Linked research]({document.resolve()})", output)
        self.assertIn(
            "[CoS · Linked task](codex://threads/00000000-0000-0000-0000-000000000000)",
            output,
        )
        self.assertIn("**Question:** What should this linked research answer?", output)

    def test_missing_or_invalid_source_task_is_not_rendered_as_a_link(self):
        self.write_document("missing.md", "# Missing\n\nNo source task.\n")
        self.write_document(
            "invalid.md",
            "# Invalid\n\nSource task: [Broken](codex://threads/not-a-task)\n\nResearch question:\n\nConclusion.\n",
        )
        output = self.run_cli("check-in").stdout
        self.assertEqual(output.count("Original task unavailable"), 2)
        self.assertEqual(output.count("Question unavailable"), 2)
        self.assertNotIn("codex://threads/not-a-task", output)

    def test_malformed_question_header_is_unavailable(self):
        self.write_document(
            "malformed-question.md",
            "# Malformed\n\nResearch question without a colon\n\nConclusion.\n",
        )
        output = self.run_cli("check-in").stdout
        self.assertIn("Question unavailable", output)
        self.assertNotIn("Research question without a colon", output)

    def test_task_metadata_is_cached_when_the_document_is_unchanged(self):
        self.write_document(
            "cached.md",
            "# Cached\n\n"
            "Source task: [CoS · Cached task](codex://threads/00000000-0000-0000-0000-000000000000)\n\n"
            "Research question: Does cached metadata remain stable?\n\n"
            "Conclusion.\n",
        )
        self.run_cli("check-in")
        first_state = self.state.read_text(encoding="utf-8")
        second = self.run_cli("check-in").stdout
        self.assertEqual(first_state, self.state.read_text(encoding="utf-8"))
        self.assertIn("CoS · Cached task", second)

    def test_rename_preserves_unread_state_and_deletion_remains_visible(self):
        original = self.write_document("chief-plan.md", "# Chief plan\n\nA thin orchestration layer.\n")
        self.run_cli("sync")
        renamed = self.library / "renamed-chief-plan.md"
        original.rename(renamed)
        after_rename = self.run_cli("check-in").stdout
        self.assertIn(str(renamed.resolve()), after_rename)
        state = json.loads(self.state.read_text(encoding="utf-8"))
        entry = next(iter(state["documents"].values()))
        self.assertEqual(entry["path"], str(renamed.resolve()))

        renamed.unlink()
        after_delete = self.run_cli("check-in").stdout
        self.assertIn("Missing before acknowledgement", after_delete)
        self.assertIn(str(renamed.resolve()), after_delete)
        result = self.run_cli(
            "acknowledge", "--path", str(renamed), "--handled-by", "the user", check=False
        )
        self.assertNotEqual(result.returncode, 0)
        self.run_cli(
            "acknowledge",
            "--path",
            str(renamed),
            "--handled-by",
            "the user",
            "--allow-missing",
        )
        self.assertEqual(self.run_cli("check-in").stdout.strip(), "No unread research documents.")

    def test_state_retains_only_bounded_header_not_full_document_contents(self):
        self.write_document(
            "private.md",
            "# Private research\n\nA short description.\n" + "X" * 12000 + "SECRET-TRAILER",
        )
        self.run_cli("sync")
        state_text = self.state.read_text(encoding="utf-8")
        self.assertIn("A short description.", state_text)
        self.assertNotIn("SECRET-TRAILER", state_text)

    def test_source_metadata_is_not_used_as_the_repeated_description(self):
        self.write_document(
            "research.md",
            "# Research\n\nSource task: codex://threads/example\n\nThe actual conclusion.\n",
        )
        output = self.run_cli("check-in").stdout
        self.assertIn("The actual conclusion.", output)
        self.assertNotIn("Source task:", output)

    def test_metadata_is_bounded_before_it_is_persisted_or_rendered(self):
        document = self.write_document("long.md", "# " + "T" * 500 + "\n\n" + "D" * 1000)
        output = self.run_cli("check-in").stdout
        state_text = self.state.read_text(encoding="utf-8")
        self.assertIn("…", output)
        self.assertLess(len(next(iter(json.loads(state_text)["documents"].values()))["title"]), 200)
        self.assertLess(len(next(iter(json.loads(state_text)["documents"].values()))["description"]), 300)
        self.assertIn(str(document.resolve()), output)

    def test_outside_paths_are_rejected(self):
        outside = Path(self.tempdir.name) / "outside.md"
        outside.write_text("# Outside\n\nDo not track.\n", encoding="utf-8")
        linked = self.library / "linked.md"
        os.symlink(outside, linked)
        hard_linked = self.library / "hard-linked.md"
        os.link(outside, hard_linked)
        self.assertEqual(self.run_cli("check-in").stdout.strip(), "No unread research documents.")
        result = self.run_cli(
            "acknowledge", "--path", str(outside), "--handled-by", "the user", check=False
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must stay within", result.stderr)

    def test_recreated_identity_is_new_unread_research(self):
        document = self.write_document("recreated.md", "# Original\n\nOriginal description.\n")
        self.run_cli("check-in")
        state = json.loads(self.state.read_text(encoding="utf-8"))
        identifier, entry = next(iter(state["documents"].items()))
        entry["status"] = "missing"
        entry["status_before_missing"] = "handled"
        entry["birth_ns"] = -1
        self.state.write_text(json.dumps(state), encoding="utf-8")
        output = self.run_cli("check-in").stdout
        refreshed = json.loads(self.state.read_text(encoding="utf-8"))["documents"][identifier]
        self.assertIn(str(document.resolve()), output)
        self.assertEqual(refreshed["status"], "unread")

    def test_hostile_filename_is_rendered_without_breaking_markdown(self):
        document = self.write_document(
            "odd`name.md",
            "# Safe * title\n\n"
            "Source task: [Unsafe * task](codex://threads/00000000-0000-0000-0000-000000000000)\n\n"
            "Research question: Can * hostile markdown stay safe?\n\n"
            "Safe description.\n",
        )
        output = self.run_cli("check-in").stdout
        self.assertIn(str(document.resolve()).replace("`", "%60"), output)
        self.assertIn("[Safe \\* title]", output)
        self.assertIn("[Unsafe \\* task](codex://threads/", output)
        self.assertIn("Can \\* hostile markdown stay safe?", output)


if __name__ == "__main__":
    unittest.main()
