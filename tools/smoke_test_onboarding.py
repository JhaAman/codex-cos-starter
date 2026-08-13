#!/usr/bin/env python3
"""Validate observable results from an isolated onboarding run on a disposable copy."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from tools import verify_starter
except ModuleNotFoundError:
    import verify_starter


HEARTBEAT_NAME = "chief-of-staff-hourly-check-in"
HEARTBEAT_PROMPT = (
    "At 6 PM on weekdays, run `$end-of-day-summary`. Otherwise run `$check-in`. "
    "Follow the selected skill and AGENTS.md. Perform one bounded pass and make "
    "no unauthorized external changes."
)
FALLBACK_HOURS = tuple(f"{hour:02d}:00" for hour in range(9, 19))


def normalized(text: str) -> str:
    return " ".join(text.split())


def initialized_project_rows(root: Path) -> list[str]:
    projects = (root / "projects/index.md").read_text(encoding="utf-8")
    return verify_starter.markdown_data_rows(projects, "## Active Context")


def validate_project_notes(root: Path, rows: list[str]) -> None:
    for row in rows:
        columns = [column.strip() for column in row.strip("|").split("|")]
        if len(columns) != 7 or not columns[5]:
            raise ValueError(f"malformed Active Context row: {row}")
        note = root / "projects" / columns[5]
        if not note.is_file():
            raise ValueError(f"missing initialized project note: {columns[5]}")


def validate_clean_artifacts(root: Path) -> None:
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if ".git" in relative.parts:
            raise ValueError(f"embedded Git metadata: {relative.as_posix()}")
        if path.is_symlink():
            raise ValueError(f"disposable onboarding result contains symlink: {relative.as_posix()}")
        if relative.name == ".DS_Store" or relative.name.endswith(
            (".pyc", ".pyo", ".swp", ".tmp")
        ):
            raise ValueError(f"generated artifact: {relative.as_posix()}")
        if any(
            part in {".scratch", "__pycache__", ".pytest_cache", ".mypy_cache"}
            for part in relative.parts
        ):
            raise ValueError(f"generated artifact: {relative.as_posix()}")


def validate_smoke(root: Path, runner_output: str) -> dict[str, object]:
    """Check state written by a separate onboarding agent; never initialize it here."""

    root = root.resolve()
    template_root = Path(__file__).resolve().parents[1]
    if root == template_root:
        raise ValueError("smoke validation refuses the clean starter base")

    validate_clean_artifacts(root)
    profile = (root / "PROFILE.md").read_text(encoding="utf-8")
    if "Status: Onboarding required" in profile:
        raise ValueError("candidate remains in onboarding-required base state")
    if "Status: Active" not in profile:
        raise ValueError("onboarding did not activate the profile")
    if "Last updated: Not initialized" in profile:
        raise ValueError("onboarding did not date the profile")

    rows = initialized_project_rows(root)
    if not 1 <= len(rows) <= 3:
        raise ValueError(f"onboarding must select one to three primary projects, found {len(rows)}")
    validate_project_notes(root, rows)

    sources = (root / "sources/README.md").read_text(encoding="utf-8")
    source_rows = verify_starter.markdown_data_rows(sources, "| Source | Scope |")
    if not source_rows:
        raise ValueError("onboarding did not record the discovered source fixture")

    heartbeat = (root / "automations/heartbeat.md").read_text(encoding="utf-8")
    if re.search(r"^Status:\s*Active\s*$", heartbeat, re.MULTILINE):
        raise ValueError("isolated smoke must not claim a real automation is active")

    output = normalized(runner_output)
    required_output = (
        "automation still needs to be created manually",
        HEARTBEAT_NAME,
        "current Chief task",
        "America/Los_Angeles",
        *FALLBACK_HOURS,
        HEARTBEAT_PROMPT,
    )
    missing = [phrase for phrase in required_output if phrase.lower() not in output.lower()]
    if missing:
        raise ValueError("onboarding output omitted manual fallback details: " + repr(missing))

    return {
        "profile_status": "active",
        "primary_projects": len(rows),
        "discovered_sources": len(source_rows),
        "manual_automation_fallback_observed": True,
        "external_action_claim": "not asserted by this validator",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--runner-output", required=True, type=Path)
    parser.add_argument(
        "--confirm-disposable",
        action="store_true",
        help="confirm that --root is an initialized disposable duplicate",
    )
    arguments = parser.parse_args()
    if not arguments.confirm_disposable:
        parser.error("--confirm-disposable is required")
    print(
        json.dumps(
            validate_smoke(
                arguments.root,
                arguments.runner_output.read_text(encoding="utf-8"),
            ),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
