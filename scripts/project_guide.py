#!/usr/bin/env python3
"""Check the public guide, or combine it with internal notes inside the members' checkout.

Runs offline. The registry is an input. Only --write updates a page, and internal
output always stays in the checkout that supplied the internal notes.
"""

import argparse
import json
import os
import re
import stat
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORG = "Quirk-Systems"
URL = f"https://github.com/{ORG}/"
# Public repositories outside the historical inventory, independently reviewed.
PUBLIC_ADDITIONS = {"greenfield", "quirk-exchange"}
SECTIONS = {
    "Web apps": "Use a fresh checkout and keep existing environment files intact. Start one development server at a time at [localhost:3000](http://localhost:3000). Run build checks with the server stopped.",
    "Tools and contracts": "Use a separate environment for each project. Follow the linked setup instructions before trying a sample.",
    "Offline examples": "These examples run locally. Use the included sample data.",
    "Organization guides": "These repositories contain documentation and checks. They have no application server.",
    "Reviews and proposals": "Read the linked material. Work on other branches can differ from the source revision shown here.",
    "Issue proposals": "These checkouts contain only a README. Review the linked proposal by hand. There is no local install, launch command or test suite.",
    "Planning references": "These checkouts contain only a README. Each entry points to a plan, a reserved name or an example elsewhere. There is no local application to launch.",
    "Related resources": "These checkouts contain only a README and have no assigned implementation. The links lead to related resources. Run any commands in the linked project.",
}
RUNNABLE = {"Web apps", "Tools and contracts", "Offline examples"}
FIELDS = {"name", "id", "head", "section", "purpose", "run", "check"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def positive(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def notes(data, audience):
    if not isinstance(data, dict) or set(data) != {"observed_on", "audience", "projects"}:
        raise ValueError("Expected dated project notes")
    if data["audience"] != audience:
        raise ValueError("Project notes have the wrong audience")
    stamp = data["observed_on"]
    if not isinstance(stamp, str) or date.fromisoformat(stamp).isoformat() != stamp:
        raise ValueError("Use YYYY-MM-DD for observed_on")
    if not isinstance(data["projects"], list) or not data["projects"]:
        raise ValueError("Expected a nonempty list of projects")
    for item in data["projects"]:
        if not isinstance(item, dict) or set(item) - {"guide_pr"} != FIELDS:
            raise ValueError("Missing or unexpected project fields")
        for key in FIELDS - {"id"}:
            value = item[key]
            if not isinstance(value, str) or not value.strip() or value.splitlines() != [value]:
                raise ValueError(f"Supply one nonempty line for {key}")
        name = item["name"]
        if name in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError("Invalid repository name")
        if not positive(item["id"]) or not re.fullmatch(r"[0-9a-f]{40}", item["head"]):
            raise ValueError(f"Invalid repository ID or source commit for {name}")
        if item["section"] not in SECTIONS or not positive(item.get("guide_pr", 1)):
            raise ValueError(f"Invalid section or guide PR for {name}")
        yield {**item, "visibility": "public" if audience == "public" else "private"}


def projects(registry, public, internal=None):
    known = {r["repository"].removeprefix(ORG + "/"): r["visibility"]
             for r in registry["repositories"] if r["scope"] == "organization"}
    rows = list(notes(public, "public"))
    approved = {name for name, visibility in known.items() if visibility == "public"} | PUBLIC_ADDITIONS
    if {r["name"] for r in rows} != approved:
        raise ValueError("Public notes differ from the reviewed public set")
    if internal is not None:
        rows.extend(notes(internal, "internal"))
    names, ids = set(), set()
    for row in rows:
        name = row["name"]
        if name.casefold() in names or row["id"] in ids:
            raise ValueError(f"Duplicate repository name or ID at {name}")
        names.add(name.casefold())
        ids.add(row["id"])
        if name in known and known[name] != row["visibility"]:
            raise ValueError(f"Visibility differs from the inventory for {name}")
        row["status"] = "LISTED" if name in known else "OBSERVED_UNCLASSIFIED"
    if internal is not None and set(known) - {r["name"] for r in rows}:
        raise ValueError("Member guide omits a listed organization repository")
    return sorted(rows, key=lambda item: item["name"].casefold())


def reconcile(rows, pages, members):
    """Compare with a local gh api --paginate --slurp export. Never execute repository commands."""
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        raise ValueError("Expected an array of GitHub repository pages")
    expected = {r["name"]: (r["id"], r["visibility"]) for r in rows}
    actual = {}
    for page in pages:
        for repo in page:
            if not isinstance(repo, dict) or not positive(repo.get("id")):
                raise ValueError("Missing repository identity in export")
            name, visibility = repo.get("name"), repo.get("visibility")
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or repo.get("full_name") != f"{ORG}/{name}":
                raise ValueError("Unexpected repository owner or name in export")
            if visibility not in ("public", "private"):
                raise ValueError("Unknown visibility in export")
            if not members and visibility != "public":
                continue
            if name in actual:
                raise ValueError("Repeated repository in export")
            actual[name] = (repo["id"], visibility)
    if expected != actual:
        changed = sorted(name for name in expected.keys() | actual.keys() if expected.get(name) != actual.get(name))
        raise ValueError("Check inventory coverage, IDs and visibility for " + ", ".join(changed))


def render(rows, public_date, member_date=None):
    listed = sum(row["status"] == "LISTED" for row in rows)
    sections = {s: [row for row in rows if row["section"] == s] for s in SECTIONS}
    lines = [
        "# Quirk Systems repository guide" if member_date else "# Public Quirk projects",
        "",
        "<!-- Generated by scripts/project_guide.py. Edit the project notes linked below. -->",
        "",
        (f"**Internal** · Public projects observed {public_date} · [Member notes](member-projects.json) observed {member_date}"
         if member_date else f"[Public notes](public-projects.json) observed {public_date}"),
        "",
        ("Choose a project by task or search this page for its name. Each heading opens the current README. "
         + "Source links pin the revision inspected. Use the commands from the project root unless indicated."),
        "",
        f"{len(rows)} repositories · {listed} listed in the [historical inventory]({URL}.github/blob/main/.quirk/repositories.json) "
        f"· {len(rows) - listed} observed outside it.",
        "",
        ("**Observed** means `OBSERVED_UNCLASSIFIED`. These notes describe what you can inspect. "
         + "They assign no owner, lifecycle or approval. Check results depend on your checkout and environment."),
        "",
    ]
    for title, items in sections.items():
        if items:
            lines.append(f"- [{title}](#{title.lower().replace(' ', '-')}) ({len(items)})")
    if member_date:
        lines.extend([
            "",
            ("For a README-only checkout, run `git ls-tree -r --name-only HEAD`. Expect only `README.md` at the cited revision. "
             + "A guide PR is a proposed introduction and can change independently of the cited source."),
        ])
    for title, items in sections.items():
        if not items:
            continue
        lines.extend(["", f"## {title}", "", SECTIONS[title]])
        action = "Run" if title in RUNNABLE else "Start"
        for row in items:
            name, head = row["name"], row["head"]
            repo = URL + name
            status = "Listed" if row["status"] == "LISTED" else "Observed"
            source = f"[{row['visibility'].title()} source `{head[:8]}`]({repo}/tree/{head}) · {status}"
            if "guide_pr" in row:
                pr = row["guide_pr"]
                source += f" · [Guide PR #{pr}]({repo}/pull/{pr})"
            lines.extend([
                "", f"### [{name}]({repo}#readme)", "", row["purpose"], "",
                f"- **{action}** {row['run']}", f"- **Check** {row['check']}", "", source,
            ])
    return "\n".join(lines) + "\n"


def write_page(output, page):
    # A fresh, exclusive temporary file in the trusted checkout directory keeps
    # the destination inode untouched even if a link appears after inspection.
    # Same-directory replacement does not follow the destination symlink.
    try:
        previous = output.lstat()
    except FileNotFoundError:
        previous = None
    if previous is not None and (not stat.S_ISREG(previous.st_mode) or previous.st_nlink != 1):
        raise ValueError("Expected a single regular file as the guide output")

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output.parent,
            prefix=".project-guide-", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(page)
            # Preserve normal read/write bits on an existing guide, without
            # granting execute or special bits. A new file stays private.
            if previous is not None and hasattr(os, "fchmod"):
                handle.flush()
                os.fchmod(handle.fileno(), previous.st_mode & 0o666)
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--members-root", type=Path, help="Path to the members-only governance checkout")
    parser.add_argument("--inventory", type=Path, help="Compare with a paginated GitHub export (use - for stdin)")
    parser.add_argument("--json-output", help="New JSON filename in the members checkout root (member export only)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Fail on a missing or stale page (default)")
    mode.add_argument("--write", action="store_true", help="Regenerate the selected page")
    mode.add_argument("--json", action="store_true", help="Export project notes with inventory status (public stdout or member file)")
    args = parser.parse_args(argv)
    try:
        if args.json_output is not None:
            if not args.json or args.members_root is None:
                raise ValueError("--json-output requires --json and --members-root")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.json", args.json_output):
                raise ValueError("Use a new JSON filename in the members checkout root")
        elif args.json and args.members_root is not None:
            raise ValueError("Member JSON exports require --json-output")
        public = read(ROOT / "docs/public-projects.json")
        registry = read(ROOT / ".quirk/repositories.json")
        internal = None
        output = ROOT / "docs/PROJECTS.md"
        if args.members_root is not None:
            root = args.members_root.resolve()
            manifest = read(root / ".quirk/manifest.json")
            if (root == ROOT or not isinstance(manifest, dict) or manifest.get("repository") != f"{ORG}/.github-private"
                    or manifest.get("data_classification") != "internal"):
                raise ValueError("Use the internal governance checkout for --members-root")
            output = root / "docs/PORTFOLIO.md"
            if output.parent.resolve() != root / "docs":
                raise ValueError("Internal docs directory must be inside the members checkout")
            internal = read(root / "docs/member-projects.json")
        rows = projects(registry, public, internal)
        if args.inventory:
            pages = json.load(sys.stdin) if str(args.inventory) == "-" else read(args.inventory)
            reconcile(rows, pages, internal is not None)
        if args.json:
            payload = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
            if internal is None:
                print(payload, end="")
            else:
                # Exclusive creation prevents overwriting files, following existing
                # symlinks or writing through an existing hard link.
                destination = root / args.json_output
                with os.fdopen(os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                               "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(payload)
            return 0
        page = render(rows, public["observed_on"], internal["observed_on"] if internal else None)
        if output.is_symlink():
            raise ValueError("Refusing a symlink as the guide output")
        if output.exists() and output.stat().st_nlink != 1:
            raise ValueError("Refusing a multiply linked guide output")
        if args.write:
            write_page(output, page)
        elif not output.is_file() or output.read_bytes() != page.encode("utf-8"):
            raise ValueError(f"{output} is missing or stale. Review the project notes and use --write")
        print(f"{len(rows)} projects in {output}")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Project guide error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
