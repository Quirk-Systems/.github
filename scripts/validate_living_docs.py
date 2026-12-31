#!/usr/bin/env python3
"""Validate living documents: intentions, goals, roadmaps, todos, plans, briefs.

Standard library only. Every Markdown file under docs/intentions, docs/goals,
docs/roadmaps, and docs/todos is a living document and must validate; any
other file under docs/ that carries a `Kind:` line in its header opts in
(briefs and plans). The header is parsed into an object and checked against
.quirk/schemas/living-document.schema.json; the body is checked for the
sections that kind requires, for checkbox discipline on every list item in
roadmap and todo sections, and for lineage (at least one `Derived from`
entry; every repository-relative path resolves inside the checkout and
exists). A document whose `Review by` date has passed while it is still
candidate, active, or paused is stale: stale is always reported and fails
the run only with --strict, which scripts/validate.sh passes, so a lapsed
document turns the pull-request gate red until someone re-reads it against
the current head and bumps or retires it. Passing proves shape, lineage,
and freshness, not that an intention is wise, a goal is met, or a task is
done.

With --renewal-base REF (a pull request's base), every document whose
`Review by` date moved later since REF must also show that it was re-read:
`Observed head` must change and the body must change. Moving the date alone
is a date-only renewal, which clears staleness without a review, and fails.
Closing a document (done or retired) is exempt, because a closed document
cannot go stale; reopening one must show a re-read whatever its date.
"""

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / ".quirk" / "schemas" / "living-document.schema.json"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_manifest import _check  # noqa: E402
from validate_templates import REQUIRED_SECTIONS as TEMPLATE_SECTIONS  # noqa: E402

KIND_SECTIONS = {
    "intention": ["## Strength", "## Intention", "## Goals", "## Not this", "## Review"],
    "goal": ["## Outcome", "## Measure", "## Tasks", "## Evidence", "## Review"],
    "roadmap": ["## Now", "## Next", "## Later", "## Done", "## Decisions awaiting an owner"],
    "todo": ["## Open", "## Blocked", "## Done"],
    "plan": TEMPLATE_SECTIONS["PLAN.md"],
    "brief": TEMPLATE_SECTIONS["BRIEF.md"],
}
CHECKBOX_SECTIONS = {
    # Every list item in a roadmap or todo section carries its section's box.
    # "Decisions awaiting an owner" takes an unchecked box and only that: an
    # item there is pending by definition, and a decided one leaves the section.
    "roadmap": {"## Now": "[ ]", "## Next": "[ ]", "## Later": "[ ]", "## Done": "[x]",
                "## Decisions awaiting an owner": "[ ]"},
    "todo": {"## Open": "[ ]", "## Blocked": "[ ]", "## Done": "[x]"},
}
HEADER_KEYS = {
    "Kind": "kind",
    "Status": "status",
    "Owner": "owner",
    "Repository": "repository",
    "Observed head": "observed_head",
    "Reviewed": "reviewed",
    "Review by": "review_by",
    "Derived from": "derived_from",
    "Authority effect": "authority_effect",
}
OPEN_STATUSES = {"candidate", "active", "paused"}
# Every Markdown file in these docs/ subdirectories must be a living document.
CONTRACT_DIRS = ("intentions", "goals", "roadmaps", "todos")
KIND_LINE = re.compile(r"^Kind:\s*\S", re.M)
# Any Markdown list item, ordered or not: a checkbox section rejects every
# marker except its own "- [ ] " / "- [x] ", so `1. task` cannot slip through.
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
HEADER_SCAN_LINES = 15


class LivingDocError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise LivingDocError(message)


def load_schema(root):
    return json.loads((root / ".quirk" / "schemas" / "living-document.schema.json").read_text(encoding="utf-8"))


def strip_markup(value):
    value = re.sub(r"\*\*(.*?)\*\*", r"\1", value.strip())
    return value.replace("`", "").strip()


def is_living_document(text):
    head = "\n".join(text.splitlines()[:HEADER_SCAN_LINES])
    return bool(KIND_LINE.search(head))


def parse_header(path, text):
    """Return (header object, body) from the H1 and the key: value block under it."""
    lines = text.splitlines()
    require(lines and lines[0].startswith("# ") and lines[0][2:].strip(), f"{path}: first line must be an H1 title")
    data = {"schema_version": "living-document.v1", "title": lines[0][2:].strip()}
    seen = set()
    i = 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    while i < len(lines) and lines[i].strip():
        key, sep, value = lines[i].partition(":")
        key = key.strip()
        require(sep and key in HEADER_KEYS, f"{path}: unexpected header line {lines[i].strip()!r}")
        require(key not in seen, f"{path}: duplicate header key {key!r}")
        seen.add(key)
        field = HEADER_KEYS[key]
        if field == "derived_from":
            # Commas separate entries, so a single path or URL cannot contain
            # one; a value that is split wrongly fails the lineage check below
            # rather than being accepted silently.
            data[field] = [strip_markup(item) for item in value.split(",") if item.strip()]
        else:
            data[field] = strip_markup(value)
        i += 1
    return data, "\n".join(lines[i:])


def section_lines(body, heading):
    out, inside = [], False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line.strip() == heading
            continue
        if inside:
            out.append(line)
    return out


def check_sections(path, kind, body):
    for section in KIND_SECTIONS[kind]:
        require(re.search("^" + re.escape(section) + r"\s*$", body, re.M), f"{path}: missing section {section!r}")
    for heading, mark in CHECKBOX_SECTIONS.get(kind, {}).items():
        for line in section_lines(body, heading):
            if LIST_ITEM.match(line):
                require(line.lstrip().startswith(f"- {mark} "),
                        f"{path}: every list item under {heading!r} must start with '- {mark} ': {line.strip()!r}")


def check_lineage(path, root, data):
    root = root.resolve()
    for item in data["derived_from"]:
        if item.startswith(("http://", "https://")):
            continue
        require(not Path(item).is_absolute(), f"{path}: derived-from path must be repository-relative: {item}")
        candidate = (root / item).resolve()
        require(candidate.is_relative_to(root), f"{path}: derived-from path escapes the repository: {item}")
        require(candidate.exists(), f"{path}: derived-from path does not exist: {item}")


def staleness(data, today):
    reviewed = dt.date.fromisoformat(data["reviewed"])
    review_by = dt.date.fromisoformat(data["review_by"])
    require(reviewed <= review_by, f"{data['title']}: Reviewed {reviewed} is after Review by {review_by}")
    if data["status"] in OPEN_STATUSES and review_by < today:
        return f"review was due {review_by} ({(today - review_by).days} days ago) and status is {data['status']}"
    return None


def validate_document(path, root=ROOT, today=None, schema=None):
    """Validate one living document; return (header object, stale message or None)."""
    path = Path(path)
    today = today or dt.date.today()
    text = path.read_text(encoding="utf-8")
    require(is_living_document(text), f"{path}: no 'Kind:' line in the first {HEADER_SCAN_LINES} lines "
            "(every file under docs/intentions, goals, roadmaps, and todos must carry the living-document header)")
    data, body = parse_header(path, text)
    _check(data, schema or load_schema(root), str(path))
    check_sections(path, data["kind"], body)
    check_lineage(path, root, data)
    return data, staleness(data, today)


def renewal_problem(path, root, base_text):
    """Why a renewal against the base version is date-only, or None.

    An open document whose Review by date moved later is a renewal. So is a
    reopened one, whatever its date: otherwise retiring with a later date and
    reopening would carry that date past the check. A document that is done or
    retired cannot go stale, so closing it has nothing to prove.
    """
    head_data, head_body = parse_header(path, Path(path).read_text(encoding="utf-8"))
    base_data, base_body = parse_header(path, base_text)
    if head_data.get("status") not in OPEN_STATUSES:
        return None
    reopened = base_data.get("status") not in OPEN_STATUSES
    if not reopened and head_data.get("review_by", "") <= base_data.get("review_by", ""):
        return None
    missing = []
    if head_data.get("observed_head") == base_data.get("observed_head"):
        missing.append("Observed head is unchanged")
    if head_body.strip() == base_body.strip():
        missing.append("the body is unchanged (no disposition recorded)")
    if not missing:
        return None
    change = (f"reopened from {base_data.get('status')}" if reopened
              else f"Review by moved {base_data.get('review_by')} -> {head_data.get('review_by')}")
    return f"{change} but {' and '.join(missing)}: re-read it against the current head and record what changed"


def _git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def renamed_from(root, base_ref):
    """Map each path renamed since base_ref (to the working tree) to its base path."""
    listed = _git(root, "diff", "--name-status", "-z", "--find-renames", base_ref, "--")
    require(listed.returncode == 0, f"cannot diff against renewal base {base_ref!r}: {listed.stderr.strip()}")
    fields = listed.stdout.split("\0")
    renames, i = {}, 0
    while i < len(fields) - 1:
        status = fields[i]
        if status.startswith(("R", "C")):
            renames[fields[i + 2]] = fields[i + 1]
            i += 3
        else:
            i += 2
    return renames


def renewal_problems(root, base_ref, paths):
    """Date-only renewals among paths, compared with their versions at base_ref.

    A base that does not resolve, or a base version that exists but cannot be
    read, fails loudly: treating a document as new would let any date-only
    renewal pass. A renamed document is compared with its base path, so a
    rename cannot launder a renewal. A document that is new in the range, or
    was ordinary Markdown at the base and only now opts in, has no earlier
    renewal to compare and is skipped.
    """
    resolved = _git(root, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
    require(resolved.returncode == 0, f"renewal base {base_ref!r} does not resolve to a commit")
    base = resolved.stdout.strip()
    renames = renamed_from(root, base)
    problems = []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        base_path = renames.get(relative, relative)
        # Ask the base tree, not the blob: only an absent path is a new document.
        listed = _git(root, "ls-tree", "--full-tree", "-z", base, "--", base_path)
        require(listed.returncode == 0, f"cannot list {base_path} at {base}: {listed.stderr.strip()}")
        if not listed.stdout:
            continue  # new in this range: nothing to renew
        shown = _git(root, "show", f"{base}:{base_path}")
        require(shown.returncode == 0, f"cannot read {base_path} at {base}: {shown.stderr.strip()}")
        if not is_living_document(shown.stdout):
            continue  # ordinary Markdown at the base, opting in now
        message = renewal_problem(path, root, shown.stdout)
        if message:
            label = relative if base_path == relative else f"{relative} (renamed from {base_path})"
            problems.append(f"{label}: {message}")
    return problems


def discover(root):
    """Every Markdown file in the contract directories, plus any other docs/ file that opts in with `Kind:`."""
    docs = root / "docs"
    if not docs.is_dir():
        return []
    contract = {docs / name for name in CONTRACT_DIRS}
    found = []
    for path in sorted(docs.rglob("*.md")):
        mandatory = any(parent in contract for parent in path.parents)
        if mandatory or is_living_document(path.read_text(encoding="utf-8")):
            found.append(path)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (default: this checkout)")
    parser.add_argument("--path", type=Path, action="append", help="validate only this document (repeatable)")
    parser.add_argument("--strict", action="store_true", help="fail when any open document is past its review date")
    parser.add_argument("--today", type=dt.date.fromisoformat, default=None, help="override today's date (YYYY-MM-DD)")
    parser.add_argument("--renewal-base", metavar="REF",
                        help="fail on date-only renewals relative to this git ref (a pull request's base)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    schema = load_schema(root)
    paths = [p.resolve() for p in args.path] if args.path else discover(root)
    counts, stale = {}, []
    for path in paths:
        data, message = validate_document(path, root, args.today, schema)
        counts[data["kind"]] = counts.get(data["kind"], 0) + 1
        if message:
            stale.append(f"{path.relative_to(root)}: {message}")
    for line in stale:
        print(f"STALE: {line}")
    renewals = renewal_problems(root, args.renewal_base, paths) if args.renewal_base else []
    for line in renewals:
        print(f"DATE-ONLY RENEWAL: {line}")
    if renewals:
        print(f"FAIL: {len(renewals)} date-only renewal(s) since {args.renewal_base}.")
        return 1
    summary = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items())) or "none"
    print(f"{'FAIL' if stale and args.strict else 'PASS'}: {len(paths)} living documents ({summary}); "
          f"{len(stale)} stale. Shape, lineage, and freshness only.")
    return 1 if stale and args.strict else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
