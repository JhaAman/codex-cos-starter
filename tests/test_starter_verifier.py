import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import verify_starter


ROOT = Path(__file__).resolve().parents[1]


class StarterVerifierTest(unittest.TestCase):
    def test_clean_starter_passes(self):
        with mock.patch.dict(os.environ, {"STARTER_PRIVATE_TERMS": ""}):
            self.assertEqual(verify_starter.verify(ROOT), [])

    def test_required_private_terms_rejects_blank_configuration(self):
        with mock.patch.dict(
            os.environ,
            {"STARTER_PRIVATE_TERMS": " \n\t"},
        ):
            errors = verify_starter.verify(ROOT, require_private_terms=True)

        self.assertIn(
            "private-term scan required but STARTER_PRIVATE_TERMS has no nonblank terms",
            errors,
        )

    def test_cli_default_reports_generic_private_term_scope(self):
        environment = os.environ.copy()
        environment.pop("STARTER_PRIVATE_TERMS", None)

        result = subprocess.run(
            [sys.executable, "tools/verify_starter.py", "--root", str(ROOT)],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "Starter verification passed (generic checks only; "
            "arbitrary private identifiers were not checked).\n",
        )

    def test_cli_strict_mode_requires_private_terms(self):
        environment = os.environ.copy()
        environment.pop("STARTER_PRIVATE_TERMS", None)

        result = subprocess.run(
            [
                sys.executable,
                "tools/verify_starter.py",
                "--root",
                str(ROOT),
                "--require-private-terms",
            ],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            result.stderr,
            "FAIL: private-term scan required but STARTER_PRIVATE_TERMS has no "
            "nonblank terms\n",
        )

    def test_personal_absolute_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "starter"
            shutil.copytree(
                ROOT,
                candidate,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            leak = "/" + "Users" + "/example/private"
            (candidate / "leak.txt").write_text(leak, encoding="utf-8")

            errors = verify_starter.verify(candidate)

        self.assertTrue(
            any("absolute macOS user path" in error for error in errors),
            errors,
        )

    def test_configured_private_term_is_rejected_without_echoing_it(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "starter"
            shutil.copytree(
                ROOT,
                candidate,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            private_term = "Sentinel" + "Quasar"
            (candidate / "leak.txt").write_text(
                private_term.upper(),
                encoding="utf-8",
            )

            with mock.patch.dict(
                os.environ,
                {"STARTER_PRIVATE_TERMS": private_term.lower()},
            ):
                errors = verify_starter.verify(
                    candidate,
                    require_private_terms=True,
                )

        matching_errors = [
            error for error in errors if "configured private term" in error
        ]
        self.assertEqual(matching_errors, ["configured private term: leak.txt"])
        self.assertNotIn(private_term.lower(), "\n".join(errors).lower())

    def test_cli_strict_mode_does_not_echo_configured_private_term(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "starter"
            shutil.copytree(
                ROOT,
                candidate,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
            private_term = "Sentinel" + "Nebula"
            (candidate / "leak.txt").write_text(private_term, encoding="utf-8")
            environment = os.environ.copy()
            environment["STARTER_PRIVATE_TERMS"] = private_term.lower()

            result = subprocess.run(
                [
                    sys.executable,
                    "tools/verify_starter.py",
                    "--root",
                    str(candidate),
                    "--require-private-terms",
                ],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("FAIL: configured private term: leak.txt", result.stderr)
        self.assertNotIn(private_term.lower(), result.stderr.lower())
        self.assertNotIn(private_term.lower(), result.stdout.lower())

    def test_source_inventory_classifies_every_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            starter = root / "starter"
            (source / ".scratch").mkdir(parents=True)
            starter.mkdir()
            (source / "keep.txt").write_text("same", encoding="utf-8")
            (starter / "keep.txt").write_text("same", encoding="utf-8")
            (source / "PROFILE.md").write_text("personal", encoding="utf-8")
            (starter / "PROFILE.md").write_text("clean", encoding="utf-8")
            (source / ".scratch" / "temp.txt").write_text("state", encoding="utf-8")

            inventory = verify_starter.classify_source_paths(source, starter)

        self.assertEqual(inventory["keep.txt"], "retained")
        self.assertEqual(inventory["PROFILE.md"], "reset")
        self.assertEqual(inventory[".scratch"], "removed")
        self.assertEqual(inventory[".scratch/temp.txt"], "removed")
        self.assertNotIn("unclassified", inventory.values())


if __name__ == "__main__":
    unittest.main()
