#!/usr/bin/env python3
"""Verify the clean Chief of Staff starter and optional source disposition."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path


REQUIRED_PATHS = {
    ".agents/skills/bootstrap-chief-of-staff/SKILL.md",
    ".agents/skills/check-in/SKILL.md",
    ".agents/skills/chief-of-staff/SKILL.md",
    ".agents/skills/end-of-day-summary/SKILL.md",
    ".agents/skills/plan-overview/SKILL.md",
    "AGENTS.md",
    "PROFILE.md",
    "README.md",
    "automations/heartbeat.md",
    "context-compaction-log.md",
    "notes/product-feedback-state.json",
    "notes/reminders.md",
    "notes/research-documents-state.json",
    "projects/index.md",
    "reports/quality.md",
    "skill-usage.md",
    "sources/README.md",
    "templates/implementation-thread-prompt.md",
    "tests/test_onboarding_smoke.py",
    "tests/test_starter_verifier.py",
    "threads/index.md",
    "tools/product_feedback.py",
    "tools/research_docs.py",
    "tools/smoke_test_onboarding.py",
    "tools/verify_starter.py",
}

RESET_PATHS = {
    "PROFILE.md",
    "context-compaction-log.md",
    "notes/product-feedback-state.json",
    "notes/reminders.md",
    "notes/research-documents-state.json",
    "projects/index.md",
    "reports/quality.md",
    "skill-usage.md",
    "sources/README.md",
    "threads/index.md",
}

EXPECTED_PRODUCT_STATE = {
    "schema_version": 1,
    "revision": 0,
    "channel": {"id": None, "name": "#product-feedback"},
    "discovery": {
        "watermark_ts": None,
        "bootstrap_from_ts": None,
        "bootstrap_completed_at": None,
        "lookback_days": 30,
        "max_slice_days": 30,
        "max_roots": 200,
        "next_cursor": None,
    },
    "discovery_warning": None,
    "recheck_cursors": {"routine": None, "full": None},
    "recheck_warnings": {"routine": None, "full": None},
    "last_checked_at": None,
    "last_routine_reconcile_at": None,
    "last_full_reconcile_at": None,
    "full_recheck_started_at": None,
    "items": {},
}

TEXT_PATTERNS = (
    ("absolute macOS user path", re.compile(re.escape("/" + "Users" + "/"))),
    (
        "email address",
        re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE),
    ),
    (
        "Slack permalink",
        re.compile(r"https?://[^\s)]+slack\.com/archives/", re.IGNORECASE),
    ),
    (
        "real GitHub repository link",
        re.compile(r"(?:https?://github\.com/|git@github\.com:)", re.IGNORECASE),
    ),
    (
        "historical calendar date",
        re.compile(r"\b20(?:0[0-9]|1[0-9]|2[0-9]|30)-[0-9]{2}-[0-9]{2}\b"),
    ),
    (
        "secret-shaped value",
        re.compile(
            r"(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|"
            r"bearer\s+[A-Za-z0-9._-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
            re.IGNORECASE,
        ),
    ),
)

UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
FICTIONAL_UUID = "00000000-0000-0000-0000-000000000000"
PRIVATE_TERMS_ENV = "STARTER_PRIVATE_TERMS"


def configured_private_term_patterns() -> tuple[re.Pattern[str], ...]:
    terms: dict[str, str] = {}
    for line in os.environ.get(PRIVATE_TERMS_ENV, "").splitlines():
        term = line.strip()
        if term:
            terms.setdefault(term.casefold(), term)
    return tuple(
        re.compile(re.escape(terms[key]), re.IGNORECASE) for key in sorted(terms)
    )


def relative_paths(root: Path) -> list[Path]:
    paths = []
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if ".git" in relative.parts:
            continue
        paths.append(relative)
    return sorted(paths, key=lambda item: item.as_posix())


def is_expected_removal(relative: Path) -> bool:
    parts = relative.parts
    if not parts:
        return False
    if parts[0] in {".scratch", ".claude"}:
        return True
    if relative.name == ".DS_Store" or relative.name.endswith(".lock"):
        return True
    if len(parts) == 2 and parts[0] == "check-ins" and relative.name != "README.md":
        return True
    if (
        len(parts) == 2
        and parts[0] == "projects"
        and relative.name not in {"README.md", "index.md"}
    ):
        return True
    if (
        len(parts) == 3
        and parts[:2] == ("reports", "workers")
        and relative.name != ".gitkeep"
    ):
        return True
    return False


def classify_source_paths(source: Path, starter: Path) -> dict[str, str]:
    inventory: dict[str, str] = {}
    for relative in relative_paths(source):
        source_path = source / relative
        starter_path = starter / relative
        key = relative.as_posix()
        if not starter_path.exists() and not starter_path.is_symlink():
            inventory[key] = "removed" if is_expected_removal(relative) else "unclassified"
            continue
        if source_path.is_dir():
            inventory[key] = "retained"
            continue
        if source_path.is_symlink() or starter_path.is_symlink():
            inventory[key] = (
                "retained"
                if source_path.is_symlink()
                and starter_path.is_symlink()
                and source_path.readlink() == starter_path.readlink()
                else "generalized"
            )
            continue
        if source_path.read_bytes() == starter_path.read_bytes():
            inventory[key] = "retained"
        elif key in RESET_PATHS:
            inventory[key] = "reset"
        else:
            inventory[key] = "generalized"
    return inventory


def markdown_data_rows(document: str, heading: str) -> list[str]:
    start = document.find(heading)
    if start < 0:
        return []
    start += len(heading)
    end = document.find("\n## ", start)
    section = document[start:] if end < 0 else document[start:end]
    rows = [line for line in section.splitlines() if line.startswith("| ")]
    return [
        line
        for line in rows
        if not re.match(r"^\|\s*-+", line)
        and not line.startswith("| Project |")
        and not line.startswith("| Task |")
        and not line.startswith("| Log ID |")
        and not line.startswith("| Event time |")
    ]


def text_files(root: Path) -> list[Path]:
    files = []
    for relative in relative_paths(root):
        path = root / relative
        if not path.is_file() or path.is_symlink():
            continue
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        files.append(path)
    return files


def verify(root: Path, *, require_private_terms: bool = False) -> list[str]:
    root = root.resolve()
    errors: list[str] = []
    private_term_patterns = configured_private_term_patterns()
    if require_private_terms and not private_term_patterns:
        errors.append(
            "private-term scan required but "
            f"{PRIVATE_TERMS_ENV} has no nonblank terms"
        )

    for required in sorted(REQUIRED_PATHS):
        if not (root / required).is_file():
            errors.append(f"missing required file: {required}")

    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if ".git" in relative.parts:
            errors.append(f"embedded Git metadata: {relative.as_posix()}")

    for relative in relative_paths(root):
        path = root / relative
        if path.is_symlink():
            errors.append(f"starter must be self-contained, found symlink: {relative.as_posix()}")
        if relative.name in {".DS_Store"} or relative.name.endswith(
            (".pyc", ".pyo", ".swp", ".tmp")
        ):
            errors.append(f"generated or scratch artifact: {relative.as_posix()}")
        if any(
            part in {".scratch", "__pycache__", ".pytest_cache", ".mypy_cache"}
            for part in relative.parts
        ):
            errors.append(f"generated or scratch artifact: {relative.as_posix()}")

    for path in text_files(root):
        content = path.read_text(encoding="utf-8")
        relative = path.relative_to(root).as_posix()
        for label, pattern in TEXT_PATTERNS:
            if pattern.search(content):
                errors.append(f"{label}: {relative}")
        if any(pattern.search(content) for pattern in private_term_patterns):
            errors.append(f"configured private term: {relative}")
        if any(match.group(0).lower() != FICTIONAL_UUID for match in UUID_RE.finditer(content)):
            errors.append(f"non-fictional task or thread UUID: {relative}")

    try:
        product_state = json.loads(
            (root / "notes/product-feedback-state.json").read_text(encoding="utf-8")
        )
        if product_state != EXPECTED_PRODUCT_STATE:
            errors.append("product feedback state is not the documented empty shape")
    except (OSError, json.JSONDecodeError):
        errors.append("product feedback state is unreadable")

    try:
        research_state = json.loads(
            (root / "notes/research-documents-state.json").read_text(encoding="utf-8")
        )
        if research_state != {"schema_version": 3, "root": None, "documents": {}}:
            errors.append("research document state is not the documented empty shape")
    except (OSError, json.JSONDecodeError):
        errors.append("research document state is unreadable")

    profile = (root / "PROFILE.md").read_text(encoding="utf-8")
    if "Status: Onboarding required" not in profile:
        errors.append("profile is not in onboarding-required base state")

    projects = (root / "projects/index.md").read_text(encoding="utf-8")
    if markdown_data_rows(projects, "## Active Context"):
        errors.append("project Active Context contains operational rows")
    if markdown_data_rows(projects, "## Supporting And Historical Context"):
        errors.append("supporting project registry contains operational rows")

    threads = (root / "threads/index.md").read_text(encoding="utf-8")
    if markdown_data_rows(threads, "## Current Context"):
        errors.append("worker Current Context contains operational rows")
    if markdown_data_rows(threads, "## History"):
        errors.append("worker History contains operational rows")

    compaction = (root / "context-compaction-log.md").read_text(encoding="utf-8")
    if markdown_data_rows(compaction, "## Compaction Events"):
        errors.append("compaction log contains historical events")

    quality = (root / "reports/quality.md").read_text(encoding="utf-8")
    if markdown_data_rows(quality, "## Evidence Log"):
        errors.append("quality report contains historical evidence")

    if "## Active\n\nNone." not in (root / "notes/reminders.md").read_text(
        encoding="utf-8"
    ):
        errors.append("reminder register is not empty")

    expected_directory_files = {
        "check-ins": {"README.md"},
        "projects": {"README.md", "index.md"},
        "reports/workers": {".gitkeep"},
    }
    for directory, expected in expected_directory_files.items():
        actual = {
            path.name
            for path in (root / directory).iterdir()
            if path.is_file() or path.is_symlink()
        }
        if actual != expected:
            errors.append(
                f"{directory} has non-base files: {sorted(actual - expected)}"
            )

    readme = (root / "README.md").read_text(encoding="utf-8")
    phase_headings = re.findall(r"^## Phase [1-3] — .+$", readme, re.MULTILINE)
    if len(phase_headings) != 3:
        errors.append("README must contain exactly three setup phases")
    for phrase in (
        "native Codex tools do not expose a create-project action",
        "Computer Use cannot control com.openai.codex",
        'name it exactly "Chief of Staff"',
        "pin it",
        "Use $bootstrap-chief-of-staff to discover my current work",
    ):
        if phrase not in readme:
            errors.append(f"README setup contract missing: {phrase}")

    return sorted(set(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="starter root",
    )
    parser.add_argument("--source", type=Path, help="authoritative source vault")
    parser.add_argument(
        "--inventory",
        action="store_true",
        help="print every source path and its disposition",
    )
    parser.add_argument(
        "--require-private-terms",
        action="store_true",
        help=f"fail unless {PRIVATE_TERMS_ENV} contains a nonblank term",
    )
    arguments = parser.parse_args()

    errors = verify(
        arguments.root,
        require_private_terms=arguments.require_private_terms,
    )
    if arguments.source:
        inventory = classify_source_paths(arguments.source.resolve(), arguments.root.resolve())
        unclassified = sorted(
            path for path, disposition in inventory.items() if disposition == "unclassified"
        )
        if unclassified:
            errors.extend(f"unclassified source path: {path}" for path in unclassified)
        counts = Counter(inventory.values())
        print(
            "Source disposition: "
            + ", ".join(f"{name}={counts[name]}" for name in sorted(counts))
        )
        starter_only = sorted(
            relative.as_posix()
            for relative in relative_paths(arguments.root.resolve())
            if not (arguments.source.resolve() / relative).exists()
        )
        print(f"Starter-only paths: {len(starter_only)}")
        if arguments.inventory:
            for path, disposition in sorted(inventory.items()):
                print(f"{disposition}\t{path}")
            for path in starter_only:
                print(f"added\t{path}")

    if errors:
        for error in sorted(set(errors)):
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    if configured_private_term_patterns():
        print("Starter verification passed (configured private terms checked).")
    else:
        print(
            "Starter verification passed (generic checks only; "
            "arbitrary private identifiers were not checked)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
