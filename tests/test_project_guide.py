import contextlib
import copy
import importlib.util
import io
import json
import tempfile
from pathlib import Path
from unittest import TestCase, main, mock, skipUnless

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("project_guide", ROOT / "scripts/project_guide.py")
guide = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guide)


class ProjectGuideTests(TestCase):
    def setUp(self):
        self.inventory = guide.read(ROOT / ".quirk/repositories.json")
        self.public = guide.read(ROOT / "docs/public-projects.json")
        self.rows = guide.projects(self.inventory, self.public)

    def test_atomic_write_never_follows_a_late_destination_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "guide.md"
            outside = root / "outside.md"
            outside.write_text("unchanged", encoding="utf-8")
            replace = guide.os.replace
            for kind in ("symlink", "hardlink"):
                with self.subTest(kind=kind):
                    output.write_text("old", encoding="utf-8")

                    def swap_then_replace(source, destination):
                        destination.unlink()
                        if kind == "symlink":
                            destination.symlink_to(outside)
                        else:
                            destination.hardlink_to(outside)
                        replace(source, destination)

                    with mock.patch.object(guide.os, "replace", side_effect=swap_then_replace) as swap:
                        guide.write_page(output, "generated\n")
                    swap.assert_called_once()
                    self.assertEqual(outside.read_text(encoding="utf-8"), "unchanged")
                    self.assertFalse(output.is_symlink())
                    self.assertEqual(output.stat().st_nlink, 1)
                    self.assertEqual(output.read_bytes(), b"generated\n")
                    self.assertEqual(set(root.iterdir()), {output, outside})

    @skipUnless(hasattr(guide.os, "fchmod"), "POSIX file modes")
    def test_atomic_write_preserves_existing_access_and_starts_private(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "guide.md"
            guide.write_page(output, "new\n")
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            for mode in (0o644, 0o640, 0o664, 0o600, 0o444, 0o755):
                with self.subTest(mode=oct(mode)):
                    output.chmod(mode)
                    guide.write_page(output, "fresh\n")
                    self.assertEqual(output.stat().st_mode & 0o7777, mode & 0o666)
                    self.assertEqual(output.read_bytes(), b"fresh\n")

    @skipUnless(hasattr(guide.os, "fchmod"), "POSIX file modes")
    def test_mode_copy_failure_keeps_the_original_and_removes_the_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "guide.md"
            output.write_text("previous", encoding="utf-8")
            with mock.patch.object(guide.os, "fchmod", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    guide.write_page(output, "replacement")
            self.assertEqual(output.read_bytes(), b"previous")
            self.assertEqual(list(output.parent.iterdir()), [output])

    def test_public_projection_is_current_and_reproducible(self):
        self.assertEqual(guide.main(["--check"]), 0)
        outside = {r["name"] for r in self.rows if r["status"] == "OBSERVED_UNCLASSIFIED"}
        self.assertEqual(outside, {"greenfield", "quirk-exchange"})
        self.public["projects"].reverse()
        page = guide.render(guide.projects(self.inventory, self.public), self.public["observed_on"])
        self.assertEqual(page, (ROOT / "docs/PROJECTS.md").read_text(encoding="utf-8"))
        self.assertEqual(page.count("### ["), len(self.rows))
        self.assertEqual(page.count("- **Check**"), len(self.rows))
        for row in self.rows:
            self.assertIn(f"/{row['name']}/tree/{row['head']}", page)
        for item in self.inventory["repositories"]:
            if item["visibility"] == "private":
                self.assertNotIn(f"github.com/{item['repository']}/", page)
        self.assertIn("[public project guide](PROJECTS.md)", (ROOT / "docs/PORTFOLIO.md").read_text(encoding="utf-8"))

    def test_intro_paragraphs_preserve_sentence_boundaries(self):
        public = guide.render(self.rows, self.public["observed_on"])
        member = guide.render(self.rows, self.public["observed_on"], "2026-12-30")
        shared = [
            "Choose a project by task or search this page for its name. Each heading opens the current README. " +
            "Source links pin the revision inspected. Use the commands from the project root unless indicated.",
            "**Observed** means `OBSERVED_UNCLASSIFIED`. These notes describe what you can inspect. " +
            "They assign no owner, lifecycle or approval. Check results depend on your checkout and environment.",
        ]
        internal = ("For a README-only checkout, run `git ls-tree -r --name-only HEAD`. "
                    + "Expect only `README.md` at the cited revision. "
                    + "A guide PR is a proposed introduction and can change independently of the cited source.")
        for paragraph in shared:
            self.assertEqual(public.splitlines().count(paragraph), 1)
            self.assertEqual(member.splitlines().count(paragraph), 1)
        self.assertNotIn(internal, public.splitlines())
        self.assertEqual(member.splitlines().count(internal), 1)

    def test_bad_rows_are_rejected(self):
        for field, value in (("purpose", " "), ("run", ""), ("check", "two\nlines"), ("name", "../other"),
                             ("head", "main"), ("id", True), ("guide_pr", 0), ("section", "Undecided"),
                             ("owner", "someone")):
            data = copy.deepcopy(self.public)
            data["projects"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                guide.projects(self.inventory, data)
        self.public["projects"].pop()
        with self.assertRaisesRegex(ValueError, "reviewed public set"):
            guide.projects(self.inventory, self.public)

    def test_visibility_names_and_ids_cannot_collide(self):
        first, second = self.public["projects"][:2]
        self.public["projects"].append(dict(first, id=9000))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            guide.projects(self.inventory, self.public)
        self.public["projects"].pop()
        first["id"] = second["id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            guide.projects(self.inventory, self.public)
        self.public["audience"] = "internal"
        with self.assertRaisesRegex(ValueError, "audience"):
            guide.projects(self.inventory, self.public)

    def test_export_checks_coverage_even_for_unlisted_names(self):
        pages = [[{"name": r["name"], "full_name": f"Quirk-Systems/{r['name']}",
                   "id": r["id"], "visibility": "public"}] for r in self.rows]
        pages.append([{"name": "sample", "full_name": "Quirk-Systems/sample", "id": 42, "visibility": "private"}])
        guide.reconcile(self.rows, pages, members=False)
        with self.assertRaisesRegex(ValueError, "sample"):
            guide.reconcile(self.rows, pages, members=True)
        for field, value in (("id", 1), ("full_name", "other/name"), ("visibility", "private")):
            changed = copy.deepcopy(pages)
            changed[0][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                guide.reconcile(self.rows, changed, members=False)
        with self.assertRaises(ValueError):
            guide.reconcile(self.rows, pages[1:], members=False)
        with self.assertRaisesRegex(ValueError, "Repeated"):
            guide.reconcile(self.rows, pages + pages, members=False)

    def test_members_output_and_json_are_scoped_to_the_internal_checkout(self):
        # Fictional content for every reserved slot. No member project notes are needed by public CI.
        private = [r["repository"].split("/")[1] for r in self.inventory["repositories"]
                   if r["scope"] == "organization" and r["visibility"] == "private"]
        records = [{"name": name, "head": "a" * 40, "id": i + 1, "section": "Related resources",
                    "purpose": "Example only.", "run": "Read the example.", "check": "Inspect one result."}
                   for i, name in enumerate([*private, "new-sample"])]
        records[-1]["guide_pr"] = 2
        data = {"audience": "internal", "observed_on": "2026-12-01", "projects": records}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / ".quirk").mkdir()
            (root / "docs/member-projects.json").write_text(json.dumps(data), encoding="utf-8")
            manifest = root / ".quirk/manifest.json"
            manifest.write_text('{"repository":"Quirk-Systems/.github","data_classification":"public"}', encoding="utf-8")
            args = ["--members-root", tmp]
            page = root / "docs/PORTFOLIO.md"
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(guide.main([*args, "--write"]), 1)
            self.assertFalse(page.exists())
            manifest.write_text('{"repository":"Quirk-Systems/.github-private","data_classification":"internal"}', encoding="utf-8")
            self.assertEqual(guide.main([*args, "--write"]), 0)
            self.assertEqual(guide.main(args), 0)
            self.assertIn("new-sample/pull/2", page.read_text(encoding="utf-8"))
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(guide.main([*args, "--json"]), 1)
                for destination in ("../outside.json", "/tmp/outside.json", "docs/outside.json", ".hidden.json"):
                    self.assertEqual(guide.main([*args, "--json", "--json-output", destination]), 1)
                self.assertEqual(guide.main(["--json", "--json-output", "public.json"]), 1)
                export = root / "export.json"
                self.assertEqual(guide.main([*args, "--json", "--json-output", export.name]), 0)
                original = export.read_bytes()
                self.assertEqual(export.stat().st_mode & 0o777, 0o600)
                self.assertEqual(guide.main([*args, "--json", "--json-output", export.name]), 1)
                link = root / "link.json"
                link.symlink_to(export)
                self.assertEqual(guide.main([*args, "--json", "--json-output", link.name]), 1)
                self.assertEqual(export.read_bytes(), original)
            self.assertEqual(out.getvalue(), "")
            # A linked target must not redirect generated member content outside the docs.
            outside = root / "outside.md"
            outside.write_text("unchanged", encoding="utf-8")
            page.unlink()
            page.hardlink_to(outside)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(guide.main([*args, "--write"]), 1)
            self.assertEqual(outside.read_text(encoding="utf-8"), "unchanged")
            rows = {row["name"]: row for row in json.loads(original)}
            self.assertEqual(set(rows), set(private) | {"new-sample"} | {r["name"] for r in self.rows})
            self.assertEqual(rows["new-sample"]["status"], "OBSERVED_UNCLASSIFIED")
            self.assertNotIn("new-sample", (ROOT / "docs/PROJECTS.md").read_text(encoding="utf-8"))
            page.unlink()
            page.write_text("old", encoding="utf-8")
            self.assertEqual(page.stat().st_nlink, 1)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(guide.main([*args, "--check"]), 1)
            self.assertIn("is missing or stale", err.getvalue())
            self.assertEqual(page.read_text(encoding="utf-8"), "old")
            self.assertEqual(outside.read_text(encoding="utf-8"), "unchanged")
        records.pop(0)
        with self.assertRaisesRegex(ValueError, "omits"):
            guide.projects(self.inventory, self.public, data)


if __name__ == "__main__":
    main()
