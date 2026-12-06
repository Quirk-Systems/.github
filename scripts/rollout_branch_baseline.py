"""Preview or add the public default-branch baseline on one Quirk repository."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

OWNER = "Quirk-Systems"
TEMPLATE = Path(__file__).resolve().parents[1] / "templates/rulesets/default-branch.json"


def github(path, *, pages=False, body=None):
    command = ["gh", "api", "--hostname", "github.com"]
    if pages:
        command += ["--paginate", "--slurp"]
    if body is not None:
        command += ["--method", "POST", "--input", "-"]
    run = subprocess.run(command + [path], input=json.dumps(body) if body is not None else None,
                         capture_output=True, text=True, check=False)
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or f"GitHub request failed: {path}")
    data = json.loads(run.stdout)
    return [item for page in data for item in page] if pages else data


def rollout(name, apply=False, api=github):
    """Create only. Existing, inherited, or ambiguous policies stay with their owner."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in {".", ".."}:
        raise ValueError("Supply a single repository name within Quirk-Systems.")
    full_name = f"{OWNER}/{name}"
    base = f"repos/{full_name}"
    repo = api(base)
    result = {"repository": full_name, "wrote_settings": False}
    if repo["full_name"].casefold() != full_name.casefold():
        raise ValueError("Repository was renamed or transferred; reselect the target.")
    if repo["visibility"] != "public" or repo["archived"] or repo["fork"]:
        return dict(result, status="outside-public-originals")
    # GitHub can advertise a default branch name before that ref exists.
    branch = quote(repo["default_branch"], safe="")
    if not api(f"{base}/branches?per_page=1"):
        return dict(result, status="empty-repository")
    ref = api(f"{base}/branches/{branch}")
    if ref["name"] != repo["default_branch"]:
        raise ValueError("Default branch changed during inspection.")
    result.update(branch=ref["name"], head=ref["commit"]["sha"])
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    list_path = f"{base}/rulesets?includes_parents=true&per_page=100"
    listed = api(list_path, pages=True)
    effective_path = f"{base}/rules/branches/{branch}?per_page=100"
    effective = api(effective_path, pages=True)

    def same_target():
        current = api(base)
        return (current["full_name"].casefold() == full_name.casefold()
                and current["visibility"] == "public" and not current["archived"]
                and not current["fork"] and current["default_branch"] == result["branch"])

    def for_id(ruleset_id, rules):
        return [r for r in rules if r.get("ruleset_id") == ruleset_id]

    def covers(rules):
        by_type = {rule["type"]: rule for rule in rules}
        required_types = {rule["type"] for rule in template["rules"]}
        return (required_types <= by_type.keys()
                and by_type["pull_request"].get("parameters", {}).get("required_review_thread_resolution") is True)

    def verify(ruleset_id, rules):
        detail = api(f"{base}/rulesets/{ruleset_id}")
        return (detail.get("enforcement") == "active" and detail.get("target") == "branch"
                and detail.get("source", "").casefold() == full_name.casefold()
                and detail.get("conditions") == template["conditions"] and detail.get("bypass_actors") == []
                and covers(detail["rules"]) and covers(for_id(ruleset_id, rules)))

    same_name = [entry for entry in listed if entry["name"] == template["name"]]
    if same_name:
        if len(same_name) == 1 and same_name[0].get("source_type") == "Repository":
            ruleset_id = same_name[0]["id"]
            if same_name[0].get("source", "").casefold() == full_name.casefold() and verify(ruleset_id, effective):
                if not same_target():
                    return dict(result, status="review-changed-target", ruleset_id=ruleset_id)
                return dict(result, status="verified-active", ruleset_id=ruleset_id)
        return dict(result, status="review-existing-definition", ids=[e["id"] for e in same_name])
    if ref["protected"] or effective:
        return dict(result, status="review-existing-protection")
    if not apply:
        return dict(result, status="eligible", proposed_rules=template["rules"])

    # Recheck the inspected target and protection immediately before creating.
    # GitHub offers no atomic conditional create; post-write readback remains required.
    if not same_target():
        return dict(result, status="review-changed-target")
    fresh_ref = api(f"{base}/branches/{branch}")
    if (fresh_ref["name"] != result["branch"] or fresh_ref["commit"]["sha"] != result["head"]
            or fresh_ref["protected"] or api(effective_path, pages=True)
            or api(list_path, pages=True) != listed or not same_target()):
        return dict(result, status="review-changed-target")

    # Add one ruleset. A failed or interrupted readback must never retry the POST automatically.
    created = api(f"{base}/rulesets", body={**template, "enforcement": "active"})
    ruleset_id = created["id"]
    result.update(wrote_settings=True, ruleset_id=ruleset_id, status="created-readback-incomplete")
    try:
        matching_ids = [entry["id"] for entry in api(list_path, pages=True) if entry["name"] == template["name"]]
        if (matching_ids == [ruleset_id] and same_target()
                and verify(ruleset_id, api(effective_path, pages=True)) and same_target()):
            result["status"] = "verified-active"
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        result["readback_error"] = str(error)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", help="repository name in Quirk-Systems, e.g. quirk-os")
    parser.add_argument("--apply", action="store_true", help="create an active baseline if eligible")
    args = parser.parse_args()
    try:
        result = rollout(args.repository, args.apply)
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        print(f"Unable to complete rollout. Inspect GitHub before retrying. {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    if args.apply and result["status"] != "verified-active":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
