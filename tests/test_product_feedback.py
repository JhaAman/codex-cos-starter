import copy
import json
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools import product_feedback


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "product_feedback.py"
CHECKED_AT = "2099-08-05T20:00:00Z"
CHANNEL = {"id": "C-PRODUCT-FEEDBACK", "name": "#product-feedback"}


def slack_ts(moment: datetime) -> str:
    return f"{moment.timestamp():.6f}"


def evidence_for(
    state,
    *threads,
    mode="full",
    complete=True,
    next_cursor=None,
    recheck_complete=True,
    recheck_cursor=None,
    recheck_error=None,
    checked_at=CHECKED_AT,
):
    checked = datetime.fromisoformat(checked_at.replace("Z", "+00:00"))
    watermark = state["discovery"]["watermark_ts"]
    start = (
        datetime.fromtimestamp(float(watermark), timezone.utc)
        if watermark
        else checked - timedelta(days=30)
    )
    end = min(start + timedelta(days=product_feedback.MAX_SLICE_DAYS), checked)
    normalized_threads = []
    for item in threads:
        normalized = copy.deepcopy(item)
        timestamp = float(normalized["thread_ts"])
        normalized.setdefault(
            "discovered",
            not normalized.get("known_open") and start.timestamp() < timestamp <= end.timestamp(),
        )
        normalized_threads.append(normalized)
    return {
        "schema_version": 1,
        "base_revision": state["revision"],
        "mode": mode,
        "checked_at": checked_at,
        "channel": CHANNEL,
        "discovery": {
            "from_ts": slack_ts(start),
            "through_ts": slack_ts(end),
            "complete": complete,
            "page_count": 1,
            "root_count": len([item for item in normalized_threads if item["discovered"]]),
            "max_roots": (
                product_feedback.FULL_MAX_ROOTS
                if mode == "full"
                else product_feedback.ROUTINE_MAX_ROOTS
            ),
            "next_cursor": next_cursor,
            "error": None,
        },
        "recheck": {
            "complete": recheck_complete,
            "selected_count": len(
                [item for item in normalized_threads if item["thread_ts"] in state["items"]]
            ),
            "max_threads": (
                product_feedback.FULL_MAX_TRACKED_THREADS
                if mode == "full"
                else product_feedback.ROUTINE_MAX_TRACKED_THREADS
            ),
            "next_cursor": recheck_cursor,
            "error": recheck_error,
        },
        "threads": normalized_threads,
    }


def thread(
    *,
    timestamp="4087396800.000000",
    acknowledged=False,
    owner=None,
    linear_id=None,
    linear_status=None,
    linear_assignee=None,
    implementation_state=None,
    delivery_state=None,
    disposition=None,
    reporter_resolved=False,
    reporter_waived=False,
    last_progress_at="2099-08-05T19:00:00Z",
    source_error=None,
    unavailable=False,
    known_open=False,
):
    return {
        "thread_ts": timestamp,
        "permalink": f"https://example.invalid/archives/C-PRODUCT-FEEDBACK/p{timestamp.replace('.', '')}",
        "reporter": {"id": "U-REPORTER", "name": "Fictional Reporter"},
        "summary": "Export * button fails\nfor CSV",
        "known_open": known_open,
        "last_progress_at": last_progress_at,
        "slack": {
            "checked": True,
            "complete": not unavailable,
            "error": "thread unavailable"
            if unavailable
            else source_error
            if source_error == "slack unavailable"
            else None,
            "unavailable": unavailable,
        },
        "acknowledgement": {
            "acknowledged": acknowledged,
            "by": "the user" if acknowledged else None,
            "at": "2099-08-05T18:00:00Z" if acknowledged else None,
            "evidence_url": "https://example.invalid/archives/C-PRODUCT-FEEDBACK/reply"
            if acknowledged
            else None,
        },
        "owner": {"id": "U-OWNER", "name": owner} if owner else None,
        "linear": {
            "checked": source_error != "linear unavailable",
            "complete": source_error != "linear unavailable",
            "error": source_error if source_error == "linear unavailable" else None,
            "id": linear_id,
            "url": f"https://example.invalid/linear/issue/{linear_id}" if linear_id else None,
            "status": linear_status,
            "assignee": linear_assignee,
            "updated_at": "2099-08-05T18:30:00Z" if linear_id else None,
        },
        "github": {
            "checked": source_error != "github unavailable",
            "complete": source_error != "github unavailable",
            "error": source_error if source_error == "github unavailable" else None,
        },
        "implementation": {
            "url": "https://example.invalid/pull/999"
            if implementation_state
            else None,
            "state": implementation_state,
            "delivery_state": delivery_state,
            "updated_at": "2099-08-05T19:00:00Z" if implementation_state else None,
        },
        "disposition": {
            "kind": disposition,
            "at": "2099-08-05T19:00:00Z" if disposition else None,
            "evidence_url": "https://example.invalid/linear/issue/ENG-1" if disposition else None,
        },
        "reporter_communication": {
            "resolved": reporter_resolved,
            "waived": reporter_waived,
            "at": "2099-08-05T19:30:00Z"
            if reporter_resolved or reporter_waived
            else None,
            "evidence_url": "https://example.invalid/archives/C-PRODUCT-FEEDBACK/reporter-reply"
            if reporter_resolved
            else None,
            "authorized_by": "the user" if reporter_waived else None,
        },
    }


class ProductFeedbackTest(unittest.TestCase):
    def test_routine_and_end_of_day_use_distinct_feedback_modes(self):
        check_in = (ROOT / ".agents/skills/check-in/SKILL.md").read_text(encoding="utf-8")
        end_of_day = (ROOT / ".agents/skills/end-of-day-summary/SKILL.md").read_text(
            encoding="utf-8"
        )
        template = (ROOT / "templates/check-in.md").read_text(encoding="utf-8")
        profile = (ROOT / "PROFILE.md").read_text(encoding="utf-8")
        sources = (ROOT / "sources/README.md").read_text(encoding="utf-8")
        for document in (check_in, end_of_day, template):
            with self.subTest(document=document[:40]):
                self.assertIn("tools/product_feedback.py", document)
                self.assertIn("notes/product-feedback-state.json", document)
        self.assertIn("routine", check_in.lower())
        self.assertIn("complete inventory", end_of_day.lower())
        self.assertIn("notes/product-feedback-state.json", template)
        self.assertIn("fixed but the reporter still needs a reply", profile)
        self.assertIn("durable watermark", sources)

    def test_committed_tracker_and_evidence_template_match_schema(self):
        tracker = json.loads(
            (ROOT / "notes/product-feedback-state.json").read_text(encoding="utf-8")
        )
        template = json.loads(
            (ROOT / "templates/product-feedback-evidence.example.json").read_text(
                encoding="utf-8"
            )
        )
        product_feedback.validate_state(tracker)
        self.assertEqual(template["schema_version"], product_feedback.SCHEMA_VERSION)
        self.assertEqual(template["base_revision"], tracker["revision"])

    def test_complete_discovery_advances_watermark_and_incomplete_does_not(self):
        state = product_feedback.empty_state()
        item = thread(timestamp="4087396800.000000")
        complete = evidence_for(state, item)
        updated = product_feedback.reconcile(state, complete)
        self.assertEqual(
            updated["discovery"]["watermark_ts"],
            complete["discovery"]["through_ts"],
        )

        incomplete = evidence_for(
            updated,
            item,
            complete=False,
            next_cursor="next-page",
        )
        still_updated = product_feedback.reconcile(updated, incomplete)
        self.assertEqual(
            still_updated["discovery"]["watermark_ts"],
            updated["discovery"]["watermark_ts"],
        )
        self.assertIn("discovery is incomplete", still_updated["discovery_warning"])

    def test_routine_discovery_cursor_preserves_watermark(self):
        state = product_feedback.empty_state()
        item = thread()
        evidence = evidence_for(
            state,
            item,
            mode="routine",
            complete=False,
            next_cursor="page-2",
        )
        updated = product_feedback.reconcile(state, evidence)
        self.assertIsNone(updated["discovery"]["watermark_ts"])
        self.assertEqual(updated["discovery"]["next_cursor"], "page-2")
        self.assertIn("page-2", updated["discovery_warning"])

    def test_routine_recheck_preserves_untouched_inventory(self):
        state = product_feedback.empty_state()
        first = thread(timestamp="4087396800.000000")
        second = thread(timestamp="4087396801.000000")
        state = product_feedback.reconcile(state, evidence_for(state, first, second))

        changed = thread(
            timestamp=first["thread_ts"],
            acknowledged=True,
            known_open=True,
        )
        routine = evidence_for(state, changed, mode="routine")
        updated = product_feedback.reconcile(state, routine)

        self.assertEqual(len(updated["items"]), 2)
        self.assertEqual(
            updated["items"][second["thread_ts"]],
            state["items"][second["thread_ts"]],
        )
        self.assertEqual(updated["last_routine_reconcile_at"], CHECKED_AT)

    def test_complete_inventory_requires_all_open_threads(self):
        state = product_feedback.empty_state()
        item = thread()
        state = product_feedback.reconcile(state, evidence_for(state, item))

        with self.assertRaisesRegex(ValueError, "missing recheck evidence"):
            product_feedback.reconcile(state, evidence_for(state))

    def test_incomplete_full_recheck_is_fail_soft(self):
        state = product_feedback.empty_state()
        item = thread()
        state = product_feedback.reconcile(state, evidence_for(state, item))
        last_full = state["last_full_reconcile_at"]

        partial = evidence_for(
            state,
            mode="full",
            recheck_complete=False,
            recheck_cursor="open-thread-page-2",
            recheck_error="Slack timeout",
            checked_at="2099-08-06T20:00:00Z",
        )
        updated = product_feedback.reconcile(state, partial)

        self.assertEqual(updated["items"], state["items"])
        self.assertEqual(updated["last_full_reconcile_at"], last_full)
        self.assertEqual(updated["recheck_cursors"]["full"], "open-thread-page-2")
        self.assertIn("Slack timeout", updated["recheck_warnings"]["full"])

        routine = product_feedback.reconcile(
            updated,
            evidence_for(
                updated,
                mode="routine",
                checked_at="2099-08-06T21:00:00Z",
            ),
        )
        self.assertIn("Slack timeout", routine["recheck_warnings"]["full"])

    def test_full_recheck_can_complete_across_bounded_pages(self):
        state = product_feedback.empty_state()
        first_page = [
            thread(timestamp=f"{4087397200 + index}.000000") for index in range(200)
        ]
        state = product_feedback.reconcile(state, evidence_for(state, *first_page))
        final_item = thread(timestamp="4089644200.000000")
        state = product_feedback.reconcile(
            state,
            evidence_for(
                state,
                final_item,
                mode="routine",
                checked_at="2099-08-06T20:00:00Z",
            ),
        )
        prior_full = state["last_full_reconcile_at"]

        page_one = [dict(item, known_open=True) for item in first_page]
        state = product_feedback.reconcile(
            state,
            evidence_for(
                state,
                *page_one,
                mode="full",
                recheck_complete=False,
                recheck_cursor="page-2",
                checked_at="2099-08-07T20:00:00Z",
            ),
        )
        self.assertEqual(state["last_full_reconcile_at"], prior_full)
        self.assertEqual(state["recheck_cursors"]["full"], "page-2")

        state = product_feedback.reconcile(
            state,
            evidence_for(
                state,
                dict(final_item, known_open=True),
                mode="full",
                checked_at="2099-08-07T21:00:00Z",
            ),
        )
        self.assertEqual(state["last_full_reconcile_at"], "2099-08-07T21:00:00Z")
        self.assertIsNone(state["full_recheck_started_at"])
        self.assertIsNone(state["recheck_cursors"]["full"])

    def test_routine_budget_caps_tracked_thread_reads(self):
        state = product_feedback.empty_state()
        items = [
            thread(timestamp=f"{4087396800 + index}.000000") for index in range(11)
        ]
        state = product_feedback.reconcile(state, evidence_for(state, *items))
        routine_items = [dict(item, known_open=True) for item in items]

        with self.assertRaisesRegex(ValueError, "routine recheck selected_count"):
            product_feedback.reconcile(
                state,
                evidence_for(state, *routine_items, mode="routine"),
            )

    def test_routine_budget_caps_root_discovery(self):
        state = product_feedback.empty_state()
        items = [
            thread(timestamp=f"{4087397200 + index}.000000") for index in range(51)
        ]

        with self.assertRaisesRegex(ValueError, "routine discovery.root_count"):
            product_feedback.reconcile(
                state,
                evidence_for(state, *items, mode="routine"),
            )

    def test_routine_render_shows_only_changed_or_urgent_with_inventory_reference(self):
        state = product_feedback.empty_state()
        active = thread(
            timestamp="4087396800.000000",
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
        )
        urgent = thread(timestamp="4087396801.000000")
        state = product_feedback.reconcile(state, evidence_for(state, active, urgent))

        unchanged = dict(active, known_open=True)
        routine = evidence_for(
            state,
            unchanged,
            mode="routine",
            checked_at="2099-08-06T20:00:00Z",
        )
        updated, changed_ids = product_feedback.reconcile_with_delta(state, routine)
        checked_ids = {item["thread_ts"] for item in routine["threads"]}
        output = product_feedback.render_routine(updated, changed_ids, checked_ids)

        self.assertNotIn("ENG-1", output)
        self.assertIn("Unacknowledged", output)
        self.assertIn("not rechecked in this bounded pass", output)
        self.assertIn("notes/product-feedback-state.json", output)

        failed = thread(
            timestamp=active["thread_ts"],
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            source_error="linear unavailable",
            known_open=True,
        )
        changed_state, changed_ids = product_feedback.reconcile_with_delta(
            state,
            evidence_for(
                state,
                failed,
                mode="routine",
                checked_at="2099-08-06T20:00:00Z",
            ),
        )
        changed_output = product_feedback.render_routine(
            changed_state,
            changed_ids,
            {failed["thread_ts"]},
        )
        self.assertIn("ENG-1", changed_output)
        self.assertIn("Retry Linear", changed_output)

    def test_incomplete_bootstrap_reuses_its_original_start_on_a_later_day(self):
        state = product_feedback.empty_state()
        item = thread()
        first = evidence_for(state, item, complete=False, next_cursor="page-2")
        state = product_feedback.reconcile(state, first)
        original_start = state["discovery"]["bootstrap_from_ts"]

        retry = evidence_for(
            state,
            item,
            complete=False,
            next_cursor="page-2",
            checked_at="2099-08-06T20:00:00Z",
        )
        retry["discovery"]["from_ts"] = original_start
        retry["discovery"]["through_ts"] = first["discovery"]["through_ts"]
        state = product_feedback.reconcile(state, retry)
        self.assertEqual(state["discovery"]["bootstrap_from_ts"], original_start)
        self.assertIsNone(state["discovery"]["watermark_ts"])

    def test_lifecycle_moves_from_unacknowledged_to_unowned_to_active(self):
        state = product_feedback.empty_state()
        timestamp = "4087396800.000000"
        state = product_feedback.reconcile(state, evidence_for(state, thread(timestamp=timestamp)))
        self.assertEqual(state["items"][timestamp]["lifecycle"], "new_unacknowledged")

        acknowledged = thread(timestamp=timestamp, acknowledged=True, known_open=True)
        state = product_feedback.reconcile(state, evidence_for(state, acknowledged))
        self.assertEqual(
            state["items"][timestamp]["lifecycle"],
            "acknowledged_unowned_or_unticketed",
        )

        active = thread(
            timestamp=timestamp,
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            known_open=True,
        )
        state = product_feedback.reconcile(state, evidence_for(state, active))
        self.assertEqual(state["items"][timestamp]["lifecycle"], "owned_ticketed_active")
        self.assertEqual(product_feedback.render_actionable(state), "")

    def test_merged_fix_waits_for_landing_and_reporter_reply_before_closure(self):
        state = product_feedback.empty_state()
        timestamp = "4087396800.000000"
        merged = thread(
            timestamp=timestamp,
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            implementation_state="merged",
        )
        state = product_feedback.reconcile(state, evidence_for(state, merged))
        self.assertEqual(state["items"][timestamp]["lifecycle"], "stalled_or_unclear")
        self.assertIn("landed", state["items"][timestamp]["next_action"])

        landed = thread(
            timestamp=timestamp,
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            implementation_state="merged",
            delivery_state="landed",
            known_open=True,
        )
        state = product_feedback.reconcile(state, evidence_for(state, landed))
        current = state["items"][timestamp]
        self.assertEqual(current["lifecycle"], "fixed_pending_reporter_reply")
        self.assertIn("update Linear ENG-1 from In Progress to Done", current["next_action"])
        self.assertIn("reply to fictional reporter", current["next_action"].lower())

        replied = copy.deepcopy(landed)
        replied["linear"]["status"] = "Done"
        replied["disposition"] = {
            "kind": "fixed",
            "at": "2099-08-05T19:15:00Z",
            "evidence_url": replied["implementation"]["url"],
        }
        replied["reporter_communication"] = {
            "resolved": True,
            "waived": False,
            "at": "2099-08-05T19:30:00Z",
            "evidence_url": replied["permalink"] + "?thread-reply=1",
            "authorized_by": None,
        }
        state = product_feedback.reconcile(state, evidence_for(state, replied))
        self.assertEqual(state["items"][timestamp]["lifecycle"], "closed")

    def test_landed_and_replied_stays_open_without_explicit_disposition(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            implementation_state="merged",
            delivery_state="landed",
            reporter_resolved=True,
        )
        state = product_feedback.reconcile(state, evidence_for(state, item))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertIn("authoritative disposition", tracked["next_action"])

    def test_done_linear_issue_without_disposition_is_stalled_not_closed(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Done",
            linear_assignee="Fictional Owner",
        )
        state = product_feedback.reconcile(state, evidence_for(state, item))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertIn("Linear ENG-1 is Done", tracked["next_action"])
        self.assertIn("confirm", tracked["next_action"].lower())

    def test_linked_linear_issue_with_missing_owner_or_status_is_stalled(self):
        for assignee, status, expected in (
            (None, "In Progress", "unassigned"),
            ("Fictional Owner", None, "status is unavailable"),
        ):
            with self.subTest(assignee=assignee, status=status):
                state = product_feedback.empty_state()
                item = thread(
                    acknowledged=True,
                    owner="Fictional Owner",
                    linear_id="ENG-1",
                    linear_status=status,
                    linear_assignee=assignee,
                )
                state = product_feedback.reconcile(state, evidence_for(state, item))
                tracked = next(iter(state["items"].values()))
                self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
                self.assertIn(expected, tracked["next_action"])

    def test_terminal_disposition_requires_durable_evidence(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Canceled",
            linear_assignee="Fictional Owner",
            disposition="duplicate",
            reporter_resolved=True,
        )
        item["disposition"] = {"kind": "duplicate", "at": None, "evidence_url": None}
        with self.assertRaisesRegex(ValueError, "disposition.at"):
            product_feedback.reconcile(state, evidence_for(state, item))

    def test_acknowledgement_requires_durable_provenance(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
        )
        item["acknowledgement"] = {
            "acknowledged": True,
            "by": None,
            "at": None,
            "evidence_url": None,
        }
        with self.assertRaisesRegex(ValueError, "acknowledgement.by"):
            product_feedback.reconcile(state, evidence_for(state, item))

    def test_linked_linear_issue_requires_a_renderable_url(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Done",
            linear_assignee="Fictional Owner",
        )
        item["linear"]["url"] = None
        with self.assertRaisesRegex(ValueError, "linear.url"):
            product_feedback.reconcile(state, evidence_for(state, item))

    def test_reporter_reply_before_fix_does_not_satisfy_follow_through(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Done",
            linear_assignee="Fictional Owner",
            disposition="fixed",
            reporter_resolved=True,
        )
        item["reporter_communication"]["at"] = "2099-08-05T18:00:00Z"
        item["disposition"]["at"] = "2099-08-05T19:00:00Z"
        state = product_feedback.reconcile(state, evidence_for(state, item))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "fixed_pending_reporter_reply")

    def test_repeated_evidence_deduplicates_by_slack_thread(self):
        state = product_feedback.empty_state()
        item = thread()
        state = product_feedback.reconcile(state, evidence_for(state, item))
        item["known_open"] = True
        state = product_feedback.reconcile(state, evidence_for(state, item))
        self.assertEqual(len(state["items"]), 1)

    def test_incomplete_discovery_can_repeat_without_duplicate_or_watermark_loss(self):
        state = product_feedback.empty_state()
        item = thread()
        first = evidence_for(state, item, complete=False, next_cursor="page-2")
        state = product_feedback.reconcile(state, first)
        self.assertIsNone(state["discovery"]["watermark_ts"])

        repeated = evidence_for(state, item, complete=False, next_cursor="page-2")
        state = product_feedback.reconcile(state, repeated)
        self.assertIsNone(state["discovery"]["watermark_ts"])
        self.assertEqual(len(state["items"]), 1)

    def test_non_fix_disposition_closes_only_after_reporter_communication(self):
        state = product_feedback.empty_state()
        duplicate = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Canceled",
            linear_assignee="Fictional Owner",
            disposition="duplicate",
            reporter_resolved=True,
        )
        state = product_feedback.reconcile(state, evidence_for(state, duplicate))
        self.assertEqual(next(iter(state["items"].values()))["lifecycle"], "closed")

    def test_non_fix_disposition_stays_open_until_linear_cleanup(self):
        state = product_feedback.empty_state()
        duplicate = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            disposition="duplicate",
            reporter_resolved=True,
        )
        state = product_feedback.reconcile(state, evidence_for(state, duplicate))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertIn("update Linear ENG-1 from In Progress to Canceled", tracked["next_action"])

    def test_non_fix_disposition_without_reply_stays_visible(self):
        state = product_feedback.empty_state()
        duplicate = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Canceled",
            linear_assignee="Fictional Owner",
            disposition="duplicate",
        )
        state = product_feedback.reconcile(state, evidence_for(state, duplicate))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertIn("Reply to Fictional Reporter", tracked["next_action"])

    def test_source_error_preserves_prior_ticket_and_surfaces_unclear(self):
        state = product_feedback.empty_state()
        healthy = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
        )
        state = product_feedback.reconcile(state, evidence_for(state, healthy))
        prior_success = state["items"][healthy["thread_ts"]]["last_checked_at"]
        failed = thread(
            acknowledged=True,
            owner="Fictional Owner",
            source_error="linear unavailable",
            known_open=True,
        )
        state = product_feedback.reconcile(
            state,
            evidence_for(state, failed, checked_at="2099-08-06T20:00:00Z"),
        )
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["linear"]["id"], "ENG-1")
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertEqual(tracked["last_checked_at"], prior_success)
        self.assertEqual(tracked["last_attempted_at"], "2099-08-06T20:00:00Z")
        self.assertIn("Retry Linear", tracked["next_action"])
        output = product_feedback.render_routine(
            state,
            {tracked["thread_ts"]},
            {tracked["thread_ts"]},
        )
        self.assertIn(f"Last known from {prior_success}", output)
        self.assertIn("Linear unavailable", output)

    def test_unavailable_old_thread_remains_open_without_blocking_discovery(self):
        state = product_feedback.empty_state()
        tracked = thread()
        state = product_feedback.reconcile(state, evidence_for(state, tracked))
        prior_watermark = state["discovery"]["watermark_ts"]

        missing = thread(unavailable=True, known_open=True)
        state = product_feedback.reconcile(
            state,
            evidence_for(state, missing, checked_at="2099-08-06T20:00:00Z"),
        )
        self.assertNotEqual(state["discovery"]["watermark_ts"], prior_watermark)
        current = next(iter(state["items"].values()))
        self.assertEqual(current["lifecycle"], "stalled_or_unclear")
        self.assertIn("Slack thread", current["next_action"])

    def test_missing_open_thread_coverage_and_stale_revision_are_rejected(self):
        state = product_feedback.empty_state()
        state = product_feedback.reconcile(state, evidence_for(state, thread()))
        with self.assertRaisesRegex(ValueError, "missing recheck evidence"):
            product_feedback.reconcile(state, evidence_for(state))

        stale = evidence_for(state, thread(known_open=True))
        stale["base_revision"] -= 1
        with self.assertRaisesRegex(ValueError, "base revision"):
            product_feedback.reconcile(state, stale)

    def test_stale_active_work_is_surfaced_after_three_weekdays(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            last_progress_at="2099-07-31T19:00:00Z",
        )
        state = product_feedback.reconcile(state, evidence_for(state, item))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "stalled_or_unclear")
        self.assertIn("three weekdays", tracked["next_action"])

    def test_active_work_stays_quiet_before_three_weekdays(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="In Progress",
            linear_assignee="Fictional Owner",
            last_progress_at="2099-08-03T19:00:00Z",
        )
        state = product_feedback.reconcile(state, evidence_for(state, item))
        tracked = next(iter(state["items"].values()))
        self.assertEqual(tracked["lifecycle"], "owned_ticketed_active")
        self.assertEqual(product_feedback.render_actionable(state), "")

    def test_rendering_is_one_line_per_item_with_slack_and_linear_links(self):
        state = product_feedback.empty_state()
        item = thread(
            acknowledged=True,
            owner="Fictional Owner",
            linear_id="ENG-1",
            linear_status="Done",
            linear_assignee="Fictional Owner",
        )
        state = product_feedback.reconcile(state, evidence_for(state, item))
        output = product_feedback.render_actionable(state)
        self.assertEqual(len(output.splitlines()), 1)
        self.assertIn("[Slack thread](https://example.invalid/", output)
        self.assertIn("[ENG-1](https://example.invalid/linear/issue/ENG-1)", output)
        self.assertIn("Export \\* button fails for CSV", output)

    def test_dry_run_does_not_write_and_write_is_atomic(self):
        with tempfile.TemporaryDirectory() as tempdir:
            state_path = Path(tempdir) / "state.json"
            evidence_path = Path(tempdir) / "evidence.json"
            state = product_feedback.empty_state()
            state_path.write_text(json.dumps(state), encoding="utf-8")
            evidence_path.write_text(
                json.dumps(evidence_for(state, thread())),
                encoding="utf-8",
            )
            dry_run = subprocess.run(
                [
                    sys.executable,
                    str(CLI),
                    "--state",
                    str(state_path),
                    "reconcile",
                    "--evidence",
                    str(evidence_path),
                ],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertIn("Unacknowledged", dry_run.stdout)
            self.assertEqual(json.loads(state_path.read_text())["revision"], 0)

            subprocess.run(
                [
                    sys.executable,
                    str(CLI),
                    "--state",
                    str(state_path),
                    "reconcile",
                    "--evidence",
                    str(evidence_path),
                    "--write",
                ],
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(json.loads(state_path.read_text())["revision"], 1)

    def test_concurrent_writers_cannot_overwrite_the_same_revision(self):
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            state_path = root / "state.json"
            evidence_path = root / "evidence.json"
            updated_path = root / "updated.json"
            go_path = root / "go"
            state = product_feedback.empty_state()
            evidence = evidence_for(state, thread())
            updated = product_feedback.reconcile(state, evidence)
            state_path.write_text(json.dumps(state), encoding="utf-8")
            evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
            updated_path.write_text(json.dumps(updated), encoding="utf-8")
            script = (
                "import json,sys,time; from pathlib import Path; "
                "from tools import product_feedback as p; "
                "state,evidence,updated,ready,go=map(Path,sys.argv[1:]); "
                "ready.write_text('ready'); "
                "\nwhile not go.exists(): time.sleep(0.005)\n"
                "try: p.write_if_current(state,json.loads(evidence.read_text()),"
                "json.loads(updated.read_text()))\n"
                "except ValueError as error: print(error,file=sys.stderr); sys.exit(2)"
            )
            processes = []
            ready_paths = [root / "ready-1", root / "ready-2"]
            for ready_path in ready_paths:
                processes.append(
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-c",
                            script,
                            str(state_path),
                            str(evidence_path),
                            str(updated_path),
                            str(ready_path),
                            str(go_path),
                        ],
                        cwd=ROOT,
                        text=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                )
            deadline = time.monotonic() + 5
            while not all(path.exists() for path in ready_paths):
                if time.monotonic() >= deadline:
                    self.fail("concurrent writer did not reach the start barrier")
                time.sleep(0.005)
            go_path.write_text("go", encoding="utf-8")
            results = [process.communicate(timeout=5) for process in processes]
            self.assertEqual(sorted(process.returncode for process in processes), [0, 2])
            self.assertTrue(
                any("state changed after evidence" in stderr for _, stderr in results)
            )
            self.assertEqual(json.loads(state_path.read_text())["revision"], 1)


if __name__ == "__main__":
    unittest.main()
