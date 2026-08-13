#!/usr/bin/env python3
"""Track unread private research documents without retaining their full contents."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote


DEFAULT_ROOT = Path(
    os.environ.get(
        "CHIEF_RESEARCH_ROOT",
        str(Path.home() / "Documents" / "research-docs"),
    )
).expanduser()
DEFAULT_STATE = Path(__file__).resolve().parents[1] / "notes" / "research-documents-state.json"
HEADER_BYTES = 8192
TITLE_LIMIT = 160
DESCRIPTION_LIMIT = 280
QUESTION_LIMIT = 240
SCHEMA_VERSION = 3
TASK_HEADER_RE = re.compile(
    r"^(?:Source|Practical) task:\s+\[([^\]\r\n]+)\]"
    r"\(codex://threads/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\)\s*$",
    re.IGNORECASE,
)
QUESTION_HEADER_RE = re.compile(r"^Research question:\s*(.+?)\s*$", re.IGNORECASE)


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def state_path(root: Path, override: str | None) -> Path:
    return Path(override).resolve() if override else DEFAULT_STATE


def load_state(path: Path, root: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_version": SCHEMA_VERSION, "root": str(root), "documents": {}}
    with path.open(encoding="utf-8") as handle:
        state = json.load(handle)
    if state.get("schema_version") in {1, 2}:
        state["schema_version"] = SCHEMA_VERSION
    elif state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported research state schema: {state.get('schema_version')}")
    stored_root = state.get("root")
    if stored_root is None and not state["documents"]:
        state["root"] = str(root)
    elif not isinstance(stored_root, str) or Path(stored_root).resolve() != root:
        raise ValueError("research state belongs to a different root")
    if not isinstance(state.get("documents"), dict):
        raise ValueError("research state documents must be an object")
    return state


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def document_identity(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_dev}:{stat.st_ino}"


def fallback_title(path: Path) -> str:
    return path.stem.replace("-", " ").replace("_", " ").title()


def compact(value: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= limit else f"{value[: limit - 1].rstrip()}…"


def header_metadata(path: Path) -> tuple[str, str, str | None, str | None, str | None]:
    with path.open("rb") as handle:
        header = handle.read(HEADER_BYTES).decode("utf-8", errors="replace")
    lines = [line.strip() for line in header.splitlines()]
    title = next((line[2:].strip() for line in lines if line.startswith("# ")), "")
    task_title = None
    task_id = None
    for line in lines:
        task_match = TASK_HEADER_RE.match(line)
        if task_match:
            task_title = compact(task_match.group(1), TITLE_LIMIT)
            task_id = task_match.group(2).lower()
            break
    research_question = None
    for line in lines:
        question_match = QUESTION_HEADER_RE.match(line)
        if question_match:
            research_question = compact(question_match.group(1), QUESTION_LIMIT)
            break
    ignored = {"", "---"}
    description = ""
    for line in lines:
        if line in ignored or line.startswith("#") or line.lower().startswith(
            "research question"
        ) or line.startswith(
            (
                "Last updated:",
                "Source plan:",
                "Source task:",
                "Practical task:",
                "Research question:",
                "Source artifact:",
            )
        ):
            continue
        if line.startswith(("- ", "* ", "> ", "```")):
            continue
        description = line
        break
    return (
        compact(title or fallback_title(path), TITLE_LIMIT),
        compact(description or "New research document.", DESCRIPTION_LIMIT),
        task_title,
        task_id,
        research_question,
    )


def scan(root: Path) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    found: list[dict[str, Any]] = []
    for candidate in root.rglob("*.md"):
        if candidate.name.startswith(".") or candidate.is_symlink() or not candidate.is_file():
            continue
        resolved = candidate.resolve()
        if not within(resolved, root):
            continue
        stat = resolved.stat()
        if stat.st_nlink != 1:
            continue
        found.append(
            {
                "id": document_identity(resolved),
                "path": str(resolved),
                "mtime_ns": stat.st_mtime_ns,
                "size": stat.st_size,
                "birth_ns": int(
                    getattr(stat, "st_birthtime", stat.st_ctime) * 1_000_000_000
                ),
            }
        )
    return sorted(found, key=lambda document: document["path"])


def synchronize(root: Path, state_file: Path) -> dict[str, Any]:
    state = load_state(state_file, root)
    documents: dict[str, dict[str, Any]] = state["documents"]
    seen: set[str] = set()
    timestamp = now()
    for current in scan(root):
        identifier = current.pop("id")
        seen.add(identifier)
        previous = documents.get(identifier)
        if previous is None:
            title, description, task_title, task_id, research_question = header_metadata(
                Path(current["path"])
            )
            documents[identifier] = {
                **current,
                "title": title,
                "description": description,
                "task_title": task_title,
                "task_id": task_id,
                "research_question": research_question,
                "status": "unread",
                "discovered_at": timestamp,
                "last_seen_at": timestamp,
            }
            continue
        if (
            previous.get("status") == "missing"
            and previous.get("birth_ns") != current["birth_ns"]
        ):
            title, description, task_title, task_id, research_question = header_metadata(
                Path(current["path"])
            )
            documents[identifier] = {
                **current,
                "title": title,
                "description": description,
                "task_title": task_title,
                "task_id": task_id,
                "research_question": research_question,
                "status": "unread",
                "discovered_at": timestamp,
                "last_seen_at": timestamp,
            }
            continue
        metadata_changed = (
            previous.get("mtime_ns") != current["mtime_ns"]
            or previous.get("size") != current["size"]
            or previous.get("path") != current["path"]
        )
        missing_task_metadata = "task_title" not in previous or "task_id" not in previous
        missing_question_metadata = "research_question" not in previous
        if metadata_changed or missing_task_metadata or missing_question_metadata:
            title, description, task_title, task_id, research_question = header_metadata(
                Path(current["path"])
            )
        else:
            title, description = previous["title"], previous["description"]
            task_title, task_id = previous["task_title"], previous["task_id"]
            research_question = previous["research_question"]
        status = previous.get("status", "unread")
        restored = status == "missing"
        if status == "missing":
            status = previous.get("status_before_missing", "unread")
        documents[identifier] = {
            **previous,
            **current,
            "title": title,
            "description": description,
            "task_title": task_title,
            "task_id": task_id,
            "research_question": research_question,
            "status": status,
        }
        if metadata_changed or missing_task_metadata or missing_question_metadata or restored:
            documents[identifier]["last_seen_at"] = timestamp
        documents[identifier].pop("missing_at", None)
        documents[identifier].pop("status_before_missing", None)

    for identifier, document in documents.items():
        if identifier in seen or document.get("status") == "missing":
            continue
        document["status_before_missing"] = document.get("status", "unread")
        document["status"] = "missing"
        document["missing_at"] = timestamp

    save_state(state_file, state)
    return state


def escape(value: str) -> str:
    return re.sub(r"([\\`*_\[\]])", r"\\\1", re.sub(r"\s+", " ", value).strip())


def markdown_link(label: str, target: str) -> str:
    return f"[{escape(label)}]({quote(target, safe='/:._~-')})"


def unread_documents(state: dict[str, Any]) -> list[dict[str, Any]]:
    documents = []
    for document in state["documents"].values():
        if document.get("status") == "unread":
            documents.append(document)
        elif document.get("status") == "missing" and document.get("status_before_missing") != "handled":
            documents.append(document)
    return sorted(documents, key=lambda document: document["path"])


def render_markdown(state: dict[str, Any]) -> str:
    documents = unread_documents(state)
    if not documents:
        return "No unread research documents."
    lines = ["## Unread Research"]
    for document in documents:
        document_link = markdown_link(document["title"], document["path"])
        task_title = document.get("task_title")
        task_id = document.get("task_id")
        research_question = document.get("research_question")
        if isinstance(task_title, str) and isinstance(task_id, str) and TASK_HEADER_RE.match(
            f"Source task: [{task_title}](codex://threads/{task_id})"
        ):
            task_link = markdown_link(task_title, f"codex://threads/{task_id}")
        else:
            task_link = "Original task unavailable"
        if isinstance(research_question, str) and research_question:
            question_line = escape(research_question)
        else:
            question_line = "Question unavailable"
        if document.get("status") == "missing":
            description = "Missing before acknowledgement; recover or decide how to handle it."
        else:
            description = escape(document["description"])
        lines.append(f"- **{document_link}:** {task_link}")
        lines.append(f"  - **Question:** {question_line}")
        lines.append(f"  - {description}")
    return "\n".join(lines)


def acknowledge(
    root: Path,
    state_file: Path,
    path_argument: str,
    handled_by: str,
    allow_missing: bool,
) -> None:
    state = synchronize(root, state_file)
    requested = Path(path_argument)
    resolved = (root / requested).resolve() if not requested.is_absolute() else requested.resolve()
    if not within(resolved, root):
        raise ValueError("research document path must stay within the configured root")
    for document in state["documents"].values():
        if Path(document["path"]) != resolved:
            continue
        if document.get("status") == "missing" and not allow_missing:
            raise ValueError("cannot acknowledge a missing research document")
        document["status"] = "handled"
        document["handled_at"] = now()
        document["handled_by"] = handled_by
        save_state(state_file, state)
        return
    raise ValueError("research document is not tracked")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="private research root")
    parser.add_argument("--state", help="private state file (defaults to the vault notes directory)")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("check-in", help="discover and render unread research")
    subcommands.add_parser("sync", help="discover research without rendering it")
    acknowledge_parser = subcommands.add_parser("acknowledge", help="record explicit handling")
    acknowledge_parser.add_argument("--path", required=True, help="path inside the research root")
    acknowledge_parser.add_argument("--handled-by", default="the user", help="person who explicitly handled it")
    acknowledge_parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="record the user's explicit handling of a deleted document",
    )
    return parser.parse_args()


def main() -> int:
    arguments = parse_args()
    root = Path(arguments.root).resolve()
    if not root.exists():
        raise ValueError(f"research root does not exist: {root}")
    if not root.is_dir():
        raise ValueError(f"research root is not a directory: {root}")
    state_file = state_path(root, arguments.state)
    if arguments.command == "acknowledge":
        acknowledge(
            root,
            state_file,
            arguments.path,
            arguments.handled_by,
            arguments.allow_missing,
        )
        print("Research document marked handled.")
        return 0
    state = synchronize(root, state_file)
    if arguments.command == "check-in":
        print(render_markdown(state))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"research-docs: {error}", file=sys.stderr)
        raise SystemExit(2)
