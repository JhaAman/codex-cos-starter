#!/usr/bin/env python3
"""Reconcile bounded Product Feedback evidence into the private durable inbox."""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo


SCHEMA_VERSION = 1
DEFAULT_STATE = Path(__file__).resolve().parents[1] / "notes" / "product-feedback-state.json"
CHANNEL_NAME = "#product-feedback"
BOOTSTRAP_DAYS = 30
MAX_SLICE_DAYS = 30
FULL_MAX_ROOTS = 200
ROUTINE_MAX_ROOTS = 50
FULL_MAX_TRACKED_THREADS = 200
ROUTINE_MAX_TRACKED_THREADS = 10
MAX_ROOTS = FULL_MAX_ROOTS
SUMMARY_LIMIT = 180
STALE_WEEKDAYS = 3
LOCAL_TIMEZONE = ZoneInfo(os.environ.get("CHIEF_TIMEZONE", "UTC"))
ACTIONABLE_STATES = {
    "new_unacknowledged",
    "acknowledged_unowned_or_unticketed",
    "stalled_or_unclear",
    "fixed_pending_reporter_reply",
}
URGENT_STATES = {
    "new_unacknowledged",
    "fixed_pending_reporter_reply",
}
MODES = {"routine", "full"}
TERMINAL_DISPOSITIONS = {
    "fixed",
    "wont_fix",
    "duplicate",
    "not_product_feedback",
    "already_resolved",
}
LINEAR_TERMINAL = {"done", "completed", "canceled", "cancelled"}


def empty_state() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "revision": 0,
        "channel": {"id": None, "name": CHANNEL_NAME},
        "discovery": {
            "watermark_ts": None,
            "bootstrap_from_ts": None,
            "bootstrap_completed_at": None,
            "lookback_days": BOOTSTRAP_DAYS,
            "max_slice_days": MAX_SLICE_DAYS,
            "max_roots": FULL_MAX_ROOTS,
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


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_state()
    with path.open(encoding="utf-8") as handle:
        state = json.load(handle)
    validate_state(state)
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


@contextmanager
def state_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / f".{path.name}.lock"
    with lock_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def write_if_current(
    path: Path,
    evidence: dict[str, Any],
    updated: dict[str, Any],
) -> None:
    with state_lock(path):
        latest = load_state(path)
        if latest["revision"] != evidence["base_revision"]:
            raise ValueError("state changed after evidence was collected; rerun from fresh state")
        save_state(path, updated)


def validate_state(state: dict[str, Any]) -> None:
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"unsupported product-feedback state schema: {state.get('schema_version')}"
        )
    if not isinstance(state.get("revision"), int) or state["revision"] < 0:
        raise ValueError("state revision must be a non-negative integer")
    if not isinstance(state.get("items"), dict):
        raise ValueError("state items must be an object")
    if not isinstance(state.get("discovery"), dict):
        raise ValueError("state discovery must be an object")


def parse_time(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def parse_slack_ts(value: str, field: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field} must be a Slack timestamp") from error
    if parsed <= 0:
        raise ValueError(f"{field} must be a positive Slack timestamp")
    return parsed


def validate_https(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.startswith("https://"):
        raise ValueError(f"{field} must be an https URL")


def source_healthy(source: dict[str, Any] | None) -> bool:
    return bool(
        isinstance(source, dict)
        and source.get("checked") is True
        and source.get("complete") is True
        and not source.get("error")
        and not source.get("unavailable")
    )


def validate_source(source: Any, field: str) -> None:
    if not isinstance(source, dict):
        raise ValueError(f"{field} must be an object")
    for key in ("checked", "complete"):
        if not isinstance(source.get(key), bool):
            raise ValueError(f"{field}.{key} must be a boolean")
    error = source.get("error")
    if error is not None and not isinstance(error, str):
        raise ValueError(f"{field}.error must be null or a string")


def compact(value: Any, limit: int = SUMMARY_LIMIT) -> str:
    if not isinstance(value, str):
        raise ValueError("feedback summary must be a string")
    result = re.sub(r"\s+", " ", value).strip()
    if not result:
        raise ValueError("feedback summary must not be empty")
    return result if len(result) <= limit else f"{result[: limit - 1].rstrip()}…"


def validate_evidence(state: dict[str, Any], evidence: dict[str, Any]) -> None:
    if evidence.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported evidence schema")
    if evidence.get("base_revision") != state["revision"]:
        raise ValueError(
            f"evidence base revision {evidence.get('base_revision')} does not match "
            f"state revision {state['revision']}"
        )
    checked = parse_time(evidence.get("checked_at"), "checked_at")
    mode = evidence.get("mode")
    if mode not in MODES:
        raise ValueError("evidence mode must be routine or full")
    channel = evidence.get("channel")
    if not isinstance(channel, dict) or channel.get("name") != CHANNEL_NAME:
        raise ValueError(f"evidence channel must be {CHANNEL_NAME}")
    if not isinstance(channel.get("id"), str) or not channel["id"]:
        raise ValueError("evidence channel.id must be present")
    existing_channel = state.get("channel", {}).get("id")
    if existing_channel and existing_channel != channel["id"]:
        raise ValueError("evidence belongs to a different Slack channel")

    discovery = evidence.get("discovery")
    if not isinstance(discovery, dict):
        raise ValueError("evidence discovery must be an object")
    start = parse_slack_ts(discovery.get("from_ts"), "discovery.from_ts")
    end = parse_slack_ts(discovery.get("through_ts"), "discovery.through_ts")
    if end < start:
        raise ValueError("discovery through_ts must not precede from_ts")
    if end - start > timedelta(days=MAX_SLICE_DAYS).total_seconds() + 1:
        raise ValueError(f"discovery slice must not exceed {MAX_SLICE_DAYS} days")
    if end > checked.timestamp() + 1:
        raise ValueError("discovery through_ts must not exceed checked_at")
    watermark = state["discovery"].get("watermark_ts")
    bootstrap_start = state["discovery"].get("bootstrap_from_ts")
    expected_start = (
        float(watermark)
        if watermark
        else float(bootstrap_start)
        if bootstrap_start
        else (checked - timedelta(days=BOOTSTRAP_DAYS)).timestamp()
    )
    if abs(start - expected_start) > 1:
        raise ValueError("discovery from_ts must equal the durable watermark")
    for field in ("complete",):
        if not isinstance(discovery.get(field), bool):
            raise ValueError(f"discovery.{field} must be a boolean")
    for field in ("page_count", "root_count", "max_roots"):
        if not isinstance(discovery.get(field), int) or discovery[field] < 0:
            raise ValueError(f"discovery.{field} must be a non-negative integer")
    if discovery["page_count"] < 1:
        raise ValueError("discovery.page_count must be at least one")
    root_budget = FULL_MAX_ROOTS if mode == "full" else ROUTINE_MAX_ROOTS
    if discovery["max_roots"] != root_budget:
        raise ValueError(f"{mode} discovery.max_roots must be {root_budget}")
    if discovery["root_count"] > root_budget:
        raise ValueError(f"{mode} discovery.root_count must not exceed {root_budget}")
    if discovery.get("complete"):
        if discovery.get("next_cursor") is not None or discovery.get("error"):
            raise ValueError("complete discovery requires next_cursor null and no error")

    recheck = evidence.get("recheck")
    if not isinstance(recheck, dict):
        raise ValueError("evidence recheck must be an object")
    if not isinstance(recheck.get("complete"), bool):
        raise ValueError("recheck.complete must be a boolean")
    for field in ("selected_count", "max_threads"):
        if not isinstance(recheck.get(field), int) or recheck[field] < 0:
            raise ValueError(f"recheck.{field} must be a non-negative integer")
    recheck_budget = (
        FULL_MAX_TRACKED_THREADS if mode == "full" else ROUTINE_MAX_TRACKED_THREADS
    )
    if recheck["max_threads"] != recheck_budget:
        raise ValueError(f"{mode} recheck.max_threads must be {recheck_budget}")
    if recheck["selected_count"] > recheck_budget:
        raise ValueError(
            f"{mode} recheck selected_count must not exceed {recheck_budget}"
        )
    if recheck["complete"] and (
        recheck.get("next_cursor") is not None or recheck.get("error")
    ):
        raise ValueError("complete recheck requires next_cursor null and no error")

    threads = evidence.get("threads")
    if not isinstance(threads, list):
        raise ValueError("evidence threads must be an array")
    seen: set[str] = set()
    discovered_roots = 0
    for item in threads:
        if not isinstance(item, dict):
            raise ValueError("each thread evidence item must be an object")
        timestamp = item.get("thread_ts")
        numeric_ts = parse_slack_ts(timestamp, "thread.thread_ts")
        if timestamp in seen:
            raise ValueError(f"duplicate thread evidence: {timestamp}")
        seen.add(timestamp)
        if not isinstance(item.get("discovered"), bool):
            raise ValueError("thread.discovered must be a boolean")
        if item["discovered"]:
            if not start < numeric_ts <= end:
                raise ValueError("discovered thread must fall inside the discovery slice")
            discovered_roots += 1
        validate_source(item.get("slack"), "thread.slack")
        validate_source(item.get("linear"), "thread.linear")
        validate_source(item.get("github"), "thread.github")
        if (
            timestamp not in state["items"]
            and not item.get("known_open")
            and not item["discovered"]
        ):
            raise ValueError("new thread must be discovered in this slice or marked known_open")
        communication = item.get("reporter_communication")
        if not isinstance(communication, dict):
            raise ValueError("thread.reporter_communication must be an object")
        if communication.get("resolved"):
            validate_https(
                communication.get("evidence_url"),
                "reporter_communication.evidence_url",
            )
            parse_time(communication.get("at"), "reporter_communication.at")
        if communication.get("waived"):
            if communication.get("authorized_by") != "the user":
                raise ValueError("reporter communication waiver requires user authorization")
            parse_time(communication.get("at"), "reporter_communication.at")
        disposition = item.get("disposition")
        if not isinstance(disposition, dict):
            raise ValueError("thread.disposition must be an object")
        if disposition.get("kind") not in TERMINAL_DISPOSITIONS | {None}:
            raise ValueError("thread.disposition.kind is unsupported")
        if disposition.get("kind"):
            parse_time(disposition.get("at"), "disposition.at")
            validate_https(disposition.get("evidence_url"), "disposition.evidence_url")
        if source_healthy(item.get("slack")):
            validate_https(item.get("permalink"), "thread.permalink")
            reporter = item.get("reporter")
            if not isinstance(reporter, dict) or not reporter.get("name"):
                raise ValueError("thread.reporter.name must be present")
            compact(item.get("summary"))
            if item.get("last_progress_at"):
                parse_time(item["last_progress_at"], "thread.last_progress_at")
            acknowledgement = item.get("acknowledgement")
            if not isinstance(acknowledgement, dict) or not isinstance(
                acknowledgement.get("acknowledged"), bool
            ):
                raise ValueError("thread.acknowledgement.acknowledged must be a boolean")
            if acknowledgement["acknowledged"]:
                if not isinstance(acknowledgement.get("by"), str) or not acknowledgement["by"]:
                    raise ValueError("thread.acknowledgement.by must be present")
                parse_time(acknowledgement.get("at"), "thread.acknowledgement.at")
                validate_https(
                    acknowledgement.get("evidence_url"),
                    "thread.acknowledgement.evidence_url",
                )
            owner = item.get("owner")
            if owner is not None and (
                not isinstance(owner, dict)
                or not isinstance(owner.get("name"), str)
                or not owner["name"]
            ):
                raise ValueError("thread.owner.name must be present when owner is set")
        linear = item["linear"]
        if linear.get("id"):
            if not isinstance(linear["id"], str):
                raise ValueError("thread.linear.id must be a string")
            validate_https(linear.get("url"), "thread.linear.url")
        implementation = item.get("implementation") or {}
        if implementation.get("url"):
            validate_https(implementation["url"], "thread.implementation.url")
    if discovered_roots != discovery["root_count"]:
        raise ValueError("discovery root_count does not match discovered thread evidence")
    selected_count = len([timestamp for timestamp in seen if timestamp in state["items"]])
    if selected_count != recheck["selected_count"]:
        raise ValueError("recheck selected_count does not match tracked thread evidence")

    required = {
        timestamp
        for timestamp, item in state["items"].items()
        if item.get("lifecycle") != "closed"
    }
    missing = sorted(required - seen)
    if mode == "full" and recheck["complete"]:
        sweep_started_at = state.get("full_recheck_started_at")
        uncovered = []
        for timestamp in missing:
            last_attempted_at = state["items"][timestamp].get("last_attempted_at")
            if not sweep_started_at or not last_attempted_at:
                uncovered.append(timestamp)
                continue
            if parse_time(last_attempted_at, "item.last_attempted_at") < parse_time(
                sweep_started_at, "full_recheck_started_at"
            ):
                uncovered.append(timestamp)
        if uncovered:
            raise ValueError(
                f"missing recheck evidence for open threads: {', '.join(uncovered)}"
            )


def merge_source(
    previous: dict[str, Any] | None,
    current: dict[str, Any],
) -> dict[str, Any]:
    if source_healthy(current) or previous is None:
        return copy.deepcopy(current)
    merged = copy.deepcopy(previous)
    for key in ("checked", "complete", "error", "unavailable"):
        if key in current:
            merged[key] = current[key]
    return merged


def merge_thread(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    slack_ok = source_healthy(current["slack"])
    if previous is None and not slack_ok:
        raise ValueError("a newly tracked thread requires complete Slack evidence")
    result = copy.deepcopy(previous) if previous else {}
    result["thread_ts"] = current["thread_ts"]
    if slack_ok:
        result["permalink"] = current.get("permalink")
        result["reporter"] = copy.deepcopy(current.get("reporter"))
        result["summary"] = compact(current.get("summary"))
        result["acknowledgement"] = copy.deepcopy(current.get("acknowledgement"))
        result["owner"] = copy.deepcopy(current.get("owner"))
        result["last_progress_at"] = current.get("last_progress_at")
        incoming_communication = copy.deepcopy(current.get("reporter_communication"))
        prior_communication = result.get("reporter_communication") or {}
        if prior_communication.get("resolved") and not incoming_communication.get("resolved"):
            incoming_communication = prior_communication
        if prior_communication.get("waived") and not incoming_communication.get("waived"):
            incoming_communication = prior_communication
        result["reporter_communication"] = incoming_communication
    result["slack"] = merge_source(result.get("slack"), current["slack"])
    result["linear"] = merge_source(result.get("linear"), current["linear"])
    result["github"] = merge_source(result.get("github"), current["github"])
    if source_healthy(current["github"]):
        result["implementation"] = copy.deepcopy(current.get("implementation"))
    elif "implementation" not in result:
        result["implementation"] = copy.deepcopy(current.get("implementation"))
    incoming_disposition = current.get("disposition") or {}
    if incoming_disposition.get("kind"):
        result["disposition"] = copy.deepcopy(incoming_disposition)
    elif "disposition" not in result:
        result["disposition"] = copy.deepcopy(incoming_disposition)
    return result


def weekday_age(last_progress_at: str, checked_at: str) -> int:
    start = parse_time(last_progress_at, "last_progress_at").astimezone(LOCAL_TIMEZONE).date()
    end = parse_time(checked_at, "checked_at").astimezone(LOCAL_TIMEZONE).date()
    if end <= start:
        return 0
    count = 0
    cursor = start + timedelta(days=1)
    while cursor <= end:
        if cursor.weekday() < 5:
            count += 1
        cursor += timedelta(days=1)
    return count


def source_problem(item: dict[str, Any]) -> str | None:
    if not source_healthy(item.get("slack")):
        return "Slack"
    if not source_healthy(item.get("linear")):
        return "Linear"
    implementation = item.get("implementation") or {}
    if implementation.get("url") and not source_healthy(item.get("github")):
        return "GitHub"
    return None


def communication_complete(item: dict[str, Any]) -> bool:
    communication = item.get("reporter_communication") or {}
    return bool(communication.get("resolved") or communication.get("waived"))


def communication_follows_disposition(item: dict[str, Any]) -> bool:
    if not communication_complete(item):
        return False
    communication_at = parse_time(
        item["reporter_communication"]["at"], "reporter_communication.at"
    )
    anchors: list[datetime] = []
    disposition_at = (item.get("disposition") or {}).get("at")
    if disposition_at:
        anchors.append(parse_time(disposition_at, "disposition.at"))
    implementation = item.get("implementation") or {}
    if implementation.get("delivery_state") in {"landed", "deployed"}:
        updated_at = implementation.get("updated_at")
        if updated_at:
            anchors.append(parse_time(updated_at, "implementation.updated_at"))
    return not anchors or communication_at >= max(anchors)


def fix_complete(item: dict[str, Any]) -> bool:
    disposition = (item.get("disposition") or {}).get("kind")
    implementation = item.get("implementation") or {}
    delivered = implementation.get("delivery_state") in {"landed", "deployed"}
    return disposition == "fixed" or (
        implementation.get("state") == "merged" and delivered
    )


def linear_cleanup(item: dict[str, Any], fixed: bool) -> str | None:
    linear = item.get("linear") or {}
    identifier = linear.get("id")
    status = linear.get("status")
    if not identifier:
        return None
    if not status:
        return (
            f"Linear {identifier} status is unavailable; confirm the real status and exact "
            "cleanup with the user"
        )
    normalized = status.lower()
    disposition = (item.get("disposition") or {}).get("kind")
    if fixed and normalized not in LINEAR_TERMINAL:
        return (
            f"After the user confirms the authoritative disposition, update Linear {identifier} "
            f"from {status} to Done"
        )
    if disposition in TERMINAL_DISPOSITIONS - {"fixed"} and normalized not in LINEAR_TERMINAL:
        return (
            f"After the user confirms the {disposition} disposition, update Linear {identifier} "
            f"from {status} to Canceled"
        )
    if normalized in LINEAR_TERMINAL and not disposition:
        return (
            f"Linear {identifier} is {status} but feedback disposition is unresolved; "
            "confirm the real status and the exact Linear cleanup with the user"
        )
    owner = (item.get("owner") or {}).get("name")
    assignee = linear.get("assignee")
    if owner and assignee != owner:
        assignment = f"assigned to {assignee}" if assignee else "unassigned"
        return (
            f"Confirm owner {owner}; Linear {identifier} is {assignment}, "
            "so any assignee change needs the user's confirmation"
        )
    return None


def classify(item: dict[str, Any], checked_at: str) -> tuple[str, str]:
    disposition = (item.get("disposition") or {}).get("kind")
    terminal = disposition in TERMINAL_DISPOSITIONS

    problem = source_problem(item)
    if problem:
        subject = "Slack thread" if problem == "Slack" else problem
        return (
            "stalled_or_unclear",
            f"Retry {subject} evidence; keep the feedback open until the source is readable",
        )

    implementation = item.get("implementation") or {}
    if (
        implementation.get("state") == "merged"
        and implementation.get("delivery_state") not in {"landed", "deployed"}
        and disposition != "fixed"
    ):
        return (
            "stalled_or_unclear",
            "Confirm whether the linked merged PR has landed; do not close or report it fixed yet",
        )

    fixed = fix_complete(item)
    cleanup = linear_cleanup(item, fixed)
    reporter = (item.get("reporter") or {}).get("name") or "the reporter"
    follow_through_complete = communication_follows_disposition(item)
    if fixed and follow_through_complete and not terminal:
        actions = ["Record the explicit issue disposition from authoritative evidence"]
        if cleanup:
            actions.append(cleanup)
        return "stalled_or_unclear", "; ".join(actions)

    if fixed and not follow_through_complete:
        actions = []
        if cleanup:
            actions.append(cleanup)
        actions.append(f"Reply to {reporter} in the Slack thread, then record the reply")
        return "fixed_pending_reporter_reply", "; ".join(actions)

    if terminal and not follow_through_complete:
        return (
            "stalled_or_unclear",
            f"Reply to {reporter} in the Slack thread with the {disposition} disposition, "
            "then record the reply or a user-authorized waiver",
        )

    if cleanup:
        return "stalled_or_unclear", cleanup

    if terminal and follow_through_complete:
        return "closed", "None"

    acknowledgement = item.get("acknowledgement") or {}
    if not acknowledgement.get("acknowledged"):
        return (
            "new_unacknowledged",
            f"Acknowledge {reporter} in the Slack thread and record an owner or next step",
        )

    owner = (item.get("owner") or {}).get("name")
    linear = item.get("linear") or {}
    if not owner or not linear.get("id"):
        missing = []
        if not owner:
            missing.append("an owner")
        if not linear.get("id"):
            missing.append("a Linear ticket")
        return (
            "acknowledged_unowned_or_unticketed",
            f"Add {' and '.join(missing)} or record why it is unnecessary",
        )

    last_progress = item.get("last_progress_at")
    if not last_progress:
        return "stalled_or_unclear", "Confirm current progress; no activity timestamp is recorded"
    if weekday_age(last_progress, checked_at) >= STALE_WEEKDAYS:
        return (
            "stalled_or_unclear",
            "Get a current owner/status update; no useful progress is recorded for three weekdays",
        )
    return "owned_ticketed_active", "None"


def material_item(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if item is None:
        return None
    return {
        key: copy.deepcopy(value)
        for key, value in item.items()
        if key not in {"last_attempted_at", "last_checked_at", "last_changed_at"}
    }


def reconcile_with_delta(
    state: dict[str, Any], evidence: dict[str, Any]
) -> tuple[dict[str, Any], set[str]]:
    validate_state(state)
    validate_evidence(state, evidence)
    updated = copy.deepcopy(state)
    mode = evidence["mode"]
    checked_at = evidence["checked_at"]
    updated["channel"] = copy.deepcopy(evidence["channel"])
    if updated["discovery"].get("bootstrap_from_ts") is None:
        updated["discovery"]["bootstrap_from_ts"] = evidence["discovery"]["from_ts"]
    discovery = evidence["discovery"]
    if discovery["complete"]:
        updated["discovery"]["watermark_ts"] = discovery["through_ts"]
        updated["discovery"]["next_cursor"] = None
        updated["discovery_warning"] = None
        if float(discovery["through_ts"]) >= parse_time(
            evidence["checked_at"], "checked_at"
        ).timestamp() - 1:
            updated["discovery"]["bootstrap_completed_at"] = evidence["checked_at"]
    else:
        updated["discovery"]["next_cursor"] = discovery.get("next_cursor")
        reason = discovery.get("error")
        if not reason and discovery.get("next_cursor"):
            reason = f"pagination remains at cursor {discovery['next_cursor']}"
        reason = reason or "source coverage is incomplete"
        updated["discovery_warning"] = (
            f"Product feedback discovery is incomplete ({reason}); watermark did not advance"
        )

    recheck = evidence["recheck"]
    recheck_cursors = updated.setdefault(
        "recheck_cursors", {"routine": None, "full": None}
    )
    recheck_warnings = updated.setdefault(
        "recheck_warnings", {"routine": None, "full": None}
    )
    if recheck["complete"]:
        recheck_cursors[mode] = None
        recheck_warnings[mode] = None
    else:
        recheck_cursors[mode] = recheck.get("next_cursor")
        reason = recheck.get("error")
        if not reason and recheck.get("next_cursor"):
            reason = f"pagination remains at cursor {recheck['next_cursor']}"
        reason = reason or "source coverage is incomplete"
        recheck_warnings[mode] = (
            f"Product feedback tracked-thread recheck is incomplete ({reason}); "
            "untouched inventory remains last known"
        )
        if mode == "full" and not updated.get("full_recheck_started_at"):
            updated["full_recheck_started_at"] = checked_at

    changed_ids: set[str] = set()
    for current in evidence["threads"]:
        timestamp = current["thread_ts"]
        previous = updated["items"].get(timestamp)
        merged = merge_thread(previous, current)
        merged["last_attempted_at"] = checked_at
        if source_problem(merged) is None:
            merged["last_checked_at"] = checked_at
        elif previous and previous.get("last_checked_at"):
            merged["last_checked_at"] = previous["last_checked_at"]
        else:
            merged["last_checked_at"] = None
        lifecycle, next_action = classify(merged, checked_at)
        merged["lifecycle"] = lifecycle
        merged["next_action"] = next_action
        if material_item(previous) != material_item(merged):
            merged["last_changed_at"] = checked_at
            changed_ids.add(timestamp)
        elif previous and previous.get("last_changed_at"):
            merged["last_changed_at"] = previous["last_changed_at"]
        updated["items"][timestamp] = merged

    updated["last_checked_at"] = checked_at
    if mode == "routine":
        updated["last_routine_reconcile_at"] = checked_at
    elif recheck["complete"]:
        unhealthy = [
            timestamp
            for timestamp, item in updated["items"].items()
            if item.get("lifecycle") != "closed" and source_problem(item) is not None
        ]
        if unhealthy:
            if not updated.get("full_recheck_started_at"):
                updated["full_recheck_started_at"] = checked_at
            recheck_warnings["full"] = (
                "Product feedback full recheck has unavailable source evidence for "
                f"{len(unhealthy)} open item(s); full reconciliation remains last known"
            )
        elif discovery["complete"]:
            updated["last_full_reconcile_at"] = checked_at
            updated["full_recheck_started_at"] = None
        elif not updated.get("full_recheck_started_at"):
            updated["full_recheck_started_at"] = checked_at
    updated["revision"] += 1
    return updated, changed_ids


def reconcile(state: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    updated, _ = reconcile_with_delta(state, evidence)
    return updated


def escape(value: str) -> str:
    return re.sub(r"([\\`*_\[\]])", r"\\\1", re.sub(r"\s+", " ", value).strip())


def markdown_link(label: str, target: str) -> str:
    return f"[{escape(label)}]({quote(target, safe='/:._~?&=%#-')})"


LABELS = {
    "new_unacknowledged": "Unacknowledged",
    "acknowledged_unowned_or_unticketed": "Acknowledged but unowned/unticketed",
    "stalled_or_unclear": "Stalled or unclear",
    "fixed_pending_reporter_reply": "Fixed; reporter reply needed",
    "owned_ticketed_active": "Active",
    "closed": "Closed",
}


def render_item(item: dict[str, Any], coverage_note: str | None = None) -> str:
    lifecycle = item["lifecycle"]
    slack = markdown_link("Slack thread", item["permalink"])
    linear = item.get("linear") or {}
    links = [slack]
    if linear.get("id") and linear.get("url"):
        links.append(markdown_link(linear["id"], linear["url"]))
    action = escape(item["next_action"])
    problem = source_problem(item)
    if problem:
        last_known = item.get("last_checked_at") or "unknown"
        action += f"; Last known from {escape(last_known)}; {problem} unavailable"
    if coverage_note:
        action += f"; {escape(coverage_note)}"
    return (
        f"- **{LABELS[lifecycle]} — {escape(item['summary'])}:** "
        f"{' · '.join(links)} — {action}"
    )


def render_warnings(state: dict[str, Any], mode: str) -> list[str]:
    lines: list[str] = []
    if state.get("discovery_warning"):
        lines.append(
            "- **Product feedback discovery incomplete:** "
            f"{escape(state['discovery_warning'])}"
        )
    recheck_warning = (state.get("recheck_warnings") or {}).get(mode)
    if recheck_warning:
        lines.append(
            "- **Product feedback recheck incomplete:** "
            f"{escape(recheck_warning)}"
        )
    return lines


def render_actionable(state: dict[str, Any]) -> str:
    lines = render_warnings(state, "full")
    for item in sorted(state["items"].values(), key=lambda value: value["thread_ts"]):
        lifecycle = item.get("lifecycle")
        if lifecycle not in ACTIONABLE_STATES:
            continue
        lines.append(render_item(item))
    return "\n".join(lines)


def item_is_urgent(item: dict[str, Any]) -> bool:
    return item.get("lifecycle") in URGENT_STATES or source_problem(item) is not None


def render_routine(
    state: dict[str, Any],
    changed_ids: set[str],
    checked_ids: set[str] | None = None,
) -> str:
    checked_ids = checked_ids or set()
    lines = render_warnings(state, "routine")
    for item in sorted(state["items"].values(), key=lambda value: value["thread_ts"]):
        if item["thread_ts"] not in changed_ids and not item_is_urgent(item):
            continue
        coverage_note = None
        if item["thread_ts"] not in checked_ids:
            last_known = item.get("last_checked_at") or "unknown"
            coverage_note = (
                f"Last known from {last_known}; not rechecked in this bounded pass"
            )
        lines.append(render_item(item, coverage_note))
    last_full = state.get("last_full_reconcile_at") or "not yet recorded"
    lines.append(
        "- **Full inventory:** `notes/product-feedback-state.json` "
        f"(last complete reconciliation: {escape(last_full)})"
    )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", default=str(DEFAULT_STATE), help="durable tracker path")
    subcommands = parser.add_subparsers(dest="command", required=True)
    reconcile_parser = subcommands.add_parser(
        "reconcile", help="validate and reconcile a normalized evidence snapshot"
    )
    reconcile_parser.add_argument("--evidence", required=True, help="normalized evidence JSON")
    reconcile_parser.add_argument(
        "--write", action="store_true", help="atomically persist the reconciled tracker"
    )
    render_parser = subcommands.add_parser(
        "render", help="render the currently tracked feedback items"
    )
    render_parser.add_argument("--mode", choices=sorted(MODES), default="full")
    return parser.parse_args()


def main() -> int:
    arguments = parse_args()
    state_path = Path(arguments.state).resolve()
    state = load_state(state_path)
    if arguments.command == "render":
        output = (
            render_routine(state, set())
            if arguments.mode == "routine"
            else render_actionable(state)
        )
        print(output)
        return 0
    with Path(arguments.evidence).open(encoding="utf-8") as handle:
        evidence = json.load(handle)
    updated, changed_ids = reconcile_with_delta(state, evidence)
    if arguments.write:
        write_if_current(state_path, evidence, updated)
    if evidence["mode"] == "routine":
        checked_ids = {item["thread_ts"] for item in evidence["threads"]}
        print(render_routine(updated, changed_ids, checked_ids))
    else:
        print(render_actionable(updated))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"product-feedback: {error}", file=sys.stderr)
        raise SystemExit(2)
