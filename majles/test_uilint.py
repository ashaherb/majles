"""Tests for the screen checks in `majles lint` (majles/uilint.py, DECISIONS.md entry 43)."""

import contextlib
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from majles import cli, uilint  # noqa: E402


class Lines(unittest.TestCase):
    """check_line, one line at a time."""

    def hits(self, line, kind=".tsx", colours=False):
        return uilint.check_line(line, kind, colours)

    def test_inert_controls(self):
        for line in ('<a href="#">Pricing</a>', "<a href='#'>", '<a href={"#"}>', '<a href="">',
                     '<a href="javascript:void(0)">', "<button onClick={() => {}}>Save</button>",
                     "<button onClick={()=>{}}>", "<button onclick=\"\">", '<button @click="">',
                     "<button on:click={() => {}}>", "<button onClick={function() {}}>",
                     "<button disabled>Coming soon</button>", '<a class="nav">Exports (coming soon)</a>'):
            found = self.hits(line, ".html")
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn("build it or leave it out", found[0])

    def test_working_controls_pass(self):
        for line in ('<a href="#pricing">', '<a href="/en/">', "<button onClick={save}>",
                     "<button onClick={() => save()}>", "<p>Exports are coming soon.</p>",
                     "<abbr>coming soon</abbr>"):
            self.assertEqual(self.hits(line, ".html"), [], line)

    def test_physical_direction_names_the_logical_one(self):
        cases = [("margin-left: 4px;", ".css", "margin-inline-start"),
                 ("padding-right: 1rem;", ".scss", "padding-inline-end"),
                 ("border-left: 1px solid;", ".css", "border-inline-start"),
                 ("text-align: right;", ".css", "text-align: end"),
                 ("float: left;", ".css", "float: inline-start"),
                 ("  left: 0;", ".css", "inset-inline-start:"),
                 ('<div style="right: 2px">', ".html", "inset-inline-end:"),
                 ("style={{ marginLeft: 8 }}", ".jsx", "marginInlineStart"),
                 ('<div className="ml-4 flex">', ".tsx", "ms-4"),
                 ('<div class="md:-mr-2">', ".vue", "me-2"),
                 ('<div className="pl-[12px]">', ".tsx", "ps-[12px]"),
                 ('<div className="pr-px">', ".tsx", "pe-px"),
                 ('<div className="absolute left-1/2">', ".tsx", "start-1/2"),
                 ('<div className="right-0">', ".svelte", "end-0"),
                 ('<p className="text-left">', ".tsx", "text-start"),
                 ("@apply text-right;", ".css", "text-end")]
        for line, kind, logical in cases:
            found = self.hits(line, kind)
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn(f"use {logical}", found[0], line)
            self.assertIn("i18n.md", found[0])

    def test_logical_and_unrelated_names_pass(self):
        for line, kind in [("margin-inline-start: 4px;", ".css"), ("inset-inline-end: 0;", ".css"),
                           ('<div className="ms-4 pe-2 start-0 text-start">', ".tsx"),
                           ('<div class="right-panel left-arrow">', ".html"),
                           ("const pane = { left: a, right: b };", ".ts"),
                           ("const x = flip ? e.left : e.right;", ".html"),
                           ("a::before { content: ''; }", ".css"),
                           ("const items = rows.slice(1)", ".ts")]:
            self.assertEqual(self.hits(line, kind), [], line)

    def test_colours_only_where_they_count(self):
        for line in ("color: #fff;", "background: #1a2b3c;", "border-color: #1a2b3c80;",
                     "color: rgb(0, 0, 0);", "color: hsla(10, 50%, 50%, .5);"):
            found = self.hits(line, ".css", colours=True)
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn("design token", found[0])
            self.assertEqual(self.hits(line, ".css", colours=False), [], line)
        for line in ("color: var(--ink);", "color: rgb(var(--ink) / .5);", "&#039;", '<a href="#faq">',
                     "clipPath={`url(#face-${id})`}"):
            self.assertEqual(self.hits(line, ".html", colours=True), [], line)


class Project(unittest.TestCase):
    """lint_ui over a project, and through `majles lint`."""

    def setUp(self):
        self.project = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.project)
        self.modules(["core", "ui", "i18n"])

    def modules(self, modules):
        (self.project / cli.LOCK).write_text(json.dumps({"modules": modules, "files": {}}))

    def write(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def lint(self):
        return cli.lint_ui(self.project)

    def test_finds_each_kind_with_its_place(self):
        self.write("design/tokens.css", ":root { --ink: #111; }\n")
        self.write("src/App.tsx", 'const a = 1;\n<a href="#">x</a>\n')
        self.write("src/app.css", "h1 { color: #222; margin-left: 2px; }\n")
        out = self.lint()
        self.assertEqual(len(out), 3, out)
        self.assertTrue(out[0].startswith("src/App.tsx:2: a link that goes nowhere"), out)
        self.assertTrue(all(o.startswith("src/app.css:1: ") for o in out[1:]), out)

    def test_colours_wait_for_a_token_file(self):
        self.write("src/app.css", "h1 { color: #222; }\n")
        self.assertEqual(self.lint(), [])
        self.write("src/useAuthToken.ts", "export {}\n")  # not a token file
        self.assertEqual(self.lint(), [])
        self.write("src/styles/tokens/colour.json", "{}\n")
        self.assertEqual(len(self.lint()), 1)

    def test_the_opt_out_covers_its_line_and_the_next(self):
        self.write("src/chart.css", "/* majles-allow: the axis never mirrors */\n.axis { left: 0; }\n"
                                    ".tick { right: 0; } /* majles-allow: same axis */\n\n.legend { right: 0; }\n")
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertTrue(out[0].startswith("src/chart.css:5:"), out)

    def test_skips_dependencies_build_output_tests_and_other_files(self):
        for rel in ("node_modules/x/index.css", "dist/app.css", "build/app.css", "tests/a.css",
                    "e2e/a.ts", "src/App.test.tsx", "src/app.spec.ts", "src/app.min.css",
                    "docs/notes.css", "README.md", "src/notes.txt"):
            self.write(rel, "a { margin-left: 0; }\n")
        self.assertEqual(self.lint(), [])

    def test_in_a_git_repo_ignored_files_are_not_read(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.write(".gitignore", "generated/\n")
        self.write("generated/app.css", "a { margin-left: 0; }\n")
        self.write("src/app.css", "a { margin-right: 0; }\n")
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertTrue(out[0].startswith("src/app.css:1:"), out)

    def test_direction_waits_for_the_i18n_module(self):
        self.write("src/app.css", "a { margin-left: 0; }\n")
        self.write("src/App.tsx", '<a href="#" className="ml-4">x</a>\n')
        self.modules(["core", "ui"])
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertIn("a link that goes nowhere", out[0])
        self.assertEqual(uilint.check_line("margin-left: 0;", ".css", False, direction=False), [])

    def test_the_module_off_or_no_lock_finds_nothing(self):
        self.write("src/app.css", "a { margin-left: 0; }\n")
        self.assertEqual(len(self.lint()), 1)
        self.modules(["core", "i18n"])
        self.assertEqual(self.lint(), [])
        (self.project / cli.LOCK).unlink()
        self.assertEqual(self.lint(), [])

    def test_warns_and_fails_only_under_strict(self):
        self.write("src/app.css", "a { margin-left: 0; }\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.cmd_lint(self.project), 0)
            self.assertEqual(cli.cmd_lint(self.project, strict=True), 1)
        self.assertIn("warning: src/app.css:1: margin-left", out.getvalue())
        self.assertIn("1 screen line off ui-defaults.md", cli.lint_notice(self.project))


if __name__ == "__main__":
    unittest.main()
