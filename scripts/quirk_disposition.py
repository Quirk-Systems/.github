"""Candidate QC-110 evidence-status helper. Pure, deny-only advice; no authority.

Inputs are assertions, not authenticated provider observations. The caller must
resolve evidence and check trust, coverage, policy and freshness independently.
"""
import re
from pathlib import PureWindowsPath

SHA = re.compile(r"[0-9a-f]{40}")
KINDS = {"fixture", "local", "hosted", "live"}
FAILURES = {"failure", "cancelled", "timed_out", "action_required", "stale"}
NOT_RUN = {"skipped", "neutral", "pending", "queued", "in_progress", None}


def _paths(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(
            isinstance(p, str) and bool(p) and not p.startswith("/")
            and chr(0) not in p and not PureWindowsPath(p).drive
            and chr(92) not in p and all(s not in {"", ".", ".."} for s in p.split("/"))
            for p in value
        )
        and len(value) == len(set(value))
    )


def classify(expected, report):
    """Return a claim qualification; never issue permission or a pass verdict."""
    def result(state, recommendation="HOLD"):
        return {
            "evidence_state": state,
            "recommendation": recommendation,
            "independently_verified": False,
            "authority_effect": "none",
        }

    if not isinstance(expected, dict) or not isinstance(report, dict):
        return result("INVALID")
    if (
        not isinstance(expected.get("head"), str)
        or not SHA.fullmatch(expected["head"])
        or not _paths(expected.get("paths"))
        or not isinstance(expected.get("kind"), str)
        or expected["kind"] not in KINDS
    ):
        return result("INVALID")
    if report.get("configured") is not True:
        return result("UNESTABLISHED")
    if report.get("executed") is not True:
        return result("CONFIGURED_NOT_RUN")
    conclusion = report.get("conclusion")
    if conclusion is not None and not isinstance(conclusion, str):
        return result("INVALID")
    if conclusion in FAILURES:
        return result("FAILED_OR_BLOCKED", "REVISE")
    if conclusion in NOT_RUN:
        return result("NOT_RUN")
    if conclusion != "success":
        return result("UNKNOWN_CONCLUSION")
    if type(report.get("executed_steps")) is not int or report["executed_steps"] < 1:
        return result("EXECUTION_UNESTABLISHED")
    if report.get("head") != expected["head"]:
        return result("REVISION_MISMATCH")
    if not _paths(report.get("paths")) or not set(expected["paths"]).issubset(report["paths"]):
        return result("COVERAGE_UNESTABLISHED")
    if report.get("kind") != expected["kind"]:
        return result("EVIDENCE_KIND_MISMATCH")
    if report.get("current") is not True:
        return result("FRESHNESS_UNESTABLISHED")
    if not isinstance(report.get("receipt_ref"), str) or not report["receipt_ref"].strip():
        return result("MISSING_RECEIPT")
    return result("REPORTED_SUCCESS_ELIGIBLE_FOR_REVIEW", "ADVANCE_TO_REVIEW")
