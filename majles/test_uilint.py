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
from majles import core, lint, uilint  # noqa: E402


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

    # DECISIONS.md entry 47: a colour computed at run time, and a read of geometry, are not found.

    def test_a_computed_colour_is_not_hard_coded(self):
        for line in ("stop(0, `rgb(${r * 255} ${g * 255} ${b * 255})`);", "fill = `hsla(${hue}, 50%, 50%, 1)`;"):
            self.assertEqual(self.hits(line, ".ts", colours=True), [], line)
        found = self.hits("stop(0, 'rgb(10, 20, 30)');", ".ts", colours=True)
        self.assertEqual(len(found), 1, found)
        self.assertIn("rgb(...) is a hard-coded colour", found[0])

    def test_a_read_of_geometry_is_not_layout(self):
        for line in ("x = style.paddingLeft", "const w = box.width - parseFloat(cs.marginRight);",
                     "if (el.style.borderLeft === '') {", "const { paddingLeft } = getComputedStyle(el);"):
            self.assertEqual(self.hits(line, ".ts"), [], line)
        for line, logical in (('el.style.paddingLeft = "4px";', "paddingInlineStart"),
                              ("const box = { paddingLeft: 4 };", "paddingInlineStart"),
                              ('const s = { "marginRight": 8 };', "marginInlineEnd"),
                              ("el.style.marginLeft += 2;", "marginInlineStart"),
                              ("<Box borderRight={1}>", "borderInlineEnd")):
            found = self.hits(line, ".tsx")
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn(f"use {logical}", found[0])

    # DECISIONS.md entry 44: three of the habits in ui-defaults.md, checked in source.

    def test_a_side_bar_counts_only_on_a_rounded_element(self):
        for lines in (['<div className="rounded-xl border-l-4 border-indigo-500 p-4">'],
                      ['<div class="rounded-lg border-s-[6px]">'],
                      [".card {", "  border-radius: 12px;", "  border-left: 4px solid var(--accent);", "}"],
                      ["const card = { borderRadius: 8, borderInlineStartWidth: '3px' };"],
                      ['<div style="border-left: 5px solid red; border-radius: 6px">']):
            self.assertTrue(uilint.side_stripes(lines), lines)
        block = [".card {", "  border-radius: 12px;", "  border-left: 4px solid;", "}"]
        self.assertEqual(uilint.side_stripes(block), {3})
        for lines in (["blockquote { border-left: 4px solid #ccc; }"],        # not rounded
                      ['<div className="rounded border-l-2">'],               # 2px is a rule, not a bar
                      ['<div className="rounded-none border-l-4">'],
                      [".a { border-radius: 0; border-left: 4px solid; }"],
                      [".a { border-radius: 8px; }", ".b { border-left: 4px solid; }"]):  # two elements
            self.assertEqual(uilint.side_stripes(lines), set(), lines)

    def test_glows(self):
        for line in ("box-shadow: 0 0 24px rgba(168, 85, 247, .6);", "box-shadow: 0 0 1rem #22d3ee;",
                     "box-shadow: 0 1px 2px #0002, 0 0 40px var(--glow);",
                     "style={{ boxShadow: '0 0 30px hsl(280 90% 60%)' }}",
                     '<div className="shadow-lg shadow-purple-500/50">', '<div class="shadow-[0_0_30px_#a855f7]">',
                     "background: radial-gradient(circle at top, #7c3aed55, transparent 60%);"):
            found = [f for f in self.hits(line, ".tsx") if "glow" in f]
            self.assertEqual(len(found), 1, (line, found))
            self.assertIn("ui-defaults.md", found[0])
        for line in ("box-shadow: 0 0 0 3px var(--focus);",      # a focus ring: no blur
                     "box-shadow: 0 0 12px rgba(0, 0, 0, .15);",  # a neutral soft shadow
                     "box-shadow: 0 4px 12px #7c3aed55;",         # offset, so a shadow, not a glow
                     "box-shadow: inset 0 0 20px #7c3aed;", "box-shadow: 0 0 20px var(--shadow);",
                     '<div className="shadow-lg shadow-black/20">', "background: linear-gradient(#fff, #eee);"):
            self.assertEqual([f for f in self.hits(line, ".tsx") if "glow" in f], [], line)

    def test_tight_letter_spacing_and_any_below_zero_with_i18n(self):
        tight = ("letter-spacing: -0.05em;", "letter-spacing:-.06em", "letter-spacing: -2px;",
                 "style={{ letterSpacing: -1 }}", '<h1 class="tracking-tighter">', '<h1 class="tracking-[-0.08em]">')
        for line in tight:
            for direction in (False, True):
                found = uilint.check_line(line, ".tsx", False, direction)
                self.assertEqual(len(found), 1, (line, direction, found))
            self.assertIn("too tight", uilint.check_line(line, ".tsx", False, False)[0])
            self.assertIn("breaks the joins of Arabic", uilint.check_line(line, ".tsx", False, True)[0])
        for line in ("letter-spacing: -0.02em;", '<h1 class="tracking-tight">', "letter-spacing: -.5px"):
            self.assertEqual(uilint.check_line(line, ".tsx", False, False), [], line)
            self.assertEqual(len(uilint.check_line(line, ".tsx", False, True)), 1, line)
        for line in ("letter-spacing: 0;", "letter-spacing: .08em;", '<p class="tracking-wide">',
                     "letter-spacing: var(--track);"):
            for direction in (False, True):
                self.assertEqual(uilint.check_line(line, ".css", False, direction), [], line)


class Project(unittest.TestCase):
    """lint_ui over a project, and through `majles lint`."""

    def setUp(self):
        self.project = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.project)
        self.modules(["core", "ui", "i18n"])

    def modules(self, modules):
        (self.project / core.LOCK).write_text(json.dumps({"modules": modules, "files": {}}))

    def write(self, rel, text):
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def lint(self):
        return lint.lint_ui(self.project)

    def test_finds_each_kind_with_its_place(self):
        self.write("design/tokens.css", ":root { --ink: #111; }\n")
        self.write("src/App.tsx", 'const a = 1;\n<a href="#">x</a>\n')
        self.write("src/app.css", "h1 { color: #222; margin-left: 2px; }\n")
        out = self.lint()
        self.assertEqual(len(out), 3, out)
        self.assertTrue(out[0].startswith("src/App.tsx:2: a link that goes nowhere"), out)
        self.assertTrue(all(o.startswith("src/app.css:1: ") for o in out[1:]), out)

    def test_a_side_bar_is_reported_at_its_border_line_and_can_be_allowed(self):
        self.write("src/card.css", ".card {\n  border-radius: 12px;\n  border-inline-start: 4px solid;\n}\n"
                                   ".quote {\n  border-radius: 4px;\n  /* majles-allow: a pull quote */\n"
                                   "  border-inline-start: 4px solid;\n}\n")
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertTrue(out[0].startswith("src/card.css:3: a coloured bar down one side"), out)

    # DECISIONS.md entry 47: comments and the designer's sketches are not screens.

    def test_a_comment_line_is_not_read_and_a_code_line_with_one_is(self):
        self.write("src/a.ts", "// margin-left, text-align: right and rgb(r, g, b) are banned\n"
                               "/** Colours match in any case: #c0ffee is #C0FFEE. */\n"
                               "const a = 1; // margin-left: 4px\n")
        self.write("src/b.scss", "/*\n * margin-left: 4px;\n * box-shadow: 0 0 24px #a855f7;\n */\n"
                                 "  // letter-spacing: -0.05em\n"
                                 "a { margin-left: 4px; } // note\n")
        self.write("src/c.css", "* { margin-left: 0 }\n*:focus { padding-right: 0 }\n")
        self.write("src/d.html", "<!-- a glow: box-shadow: 0 0 30px #22d3ee;\n"
                                 '  <h1 class="tracking-tighter"> was too tight -->\n'
                                 "<p>ok</p>\n")
        out = self.lint()
        self.assertEqual(sorted(o.split(": ")[0] for o in out),
                         ["src/a.ts:3", "src/b.scss:6", "src/c.css:1", "src/c.css:2"], out)

    def test_a_comment_opened_after_code_hides_nothing_below_it(self):
        self.write("src/tailwind.config.js", 'content: ["./src/**/*.tsx"],\nconst a = "ml-4";\n')
        self.write("src/a.css", "a { color: red; } /* a note that runs on\nb { margin-right: 0 }\n")
        out = self.lint()
        self.assertEqual(sorted(o.split(": ")[0] for o in out), ["src/a.css:2", "src/tailwind.config.js:2"], out)

    def test_a_comment_with_code_after_it_is_read(self):
        self.write("src/a.css", "/* old */ a { margin-left: 0 }\n/* one\n two */ b { padding-right: 0 }\n")
        out = self.lint()
        self.assertEqual(sorted(o.split(": ")[0] for o in out), ["src/a.css:1", "src/a.css:3"], out)

    def test_a_side_bar_in_a_comment_is_not_found(self):
        self.write("src/card.css", "/* Was:\n.card { border-radius: 12px; border-left: 4px solid; }\n*/\n"
                                   ".card { border-radius: 12px; }\n")
        self.assertEqual(self.lint(), [])
        self.write("src/card.css", ".card { border-radius: 12px; border-left: 4px solid; }\n")
        self.assertEqual(len([o for o in self.lint() if "one side" in o]), 1)

    def test_sketches_under_design_are_not_read_and_their_tokens_still_count(self):
        self.write("design/tokens.css", ":root { --ink: #111; }\n")
        self.write("design/sketches/board.html", '<div style="margin-left: 4px; color: #222; '
                                                 'box-shadow: 0 0 30px #22d3ee">\n')
        self.assertEqual(self.lint(), [])
        self.write("src/tokens-free.css", "h1 { color: #222; }\n")
        out = self.lint()
        self.assertEqual(len(out), 1, out)
        self.assertTrue(out[0].startswith("src/tokens-free.css:1: #222 is a hard-coded colour"), out)
        self.write("src/design/a.css", "a { margin-left: 0; }\n")  # only the top-level folder is skipped
        self.assertEqual(len(self.lint()), 2)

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
        (self.project / core.LOCK).unlink()
        self.assertEqual(self.lint(), [])

    def test_warns_and_fails_only_under_strict(self):
        self.write("src/app.css", "a { margin-left: 0; }\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(lint.cmd_lint(self.project), 0)
            self.assertEqual(lint.cmd_lint(self.project, strict=True), 1)
        self.assertIn("warning: src/app.css:1: margin-left", out.getvalue())
        self.assertIn("1 screen line off ui-defaults.md", lint.lint_notice(self.project))


if __name__ == "__main__":
    unittest.main()
