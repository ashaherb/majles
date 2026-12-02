"""Checks on how the package's modules depend on each other.   python3 -m unittest discover -s majles -p 'test_*.py'

`cli.py` is the command line: it imports the feature modules, and none of them imports it
back. What they share lives in `core.py`, which imports nothing from the package but
`__version__`. Each check reads the source with `ast`, so it holds for an import inside a
function as well as one at the top of a file.
"""

import ast
import pathlib
import tempfile
import unittest

PACKAGE = pathlib.Path(__file__).resolve().parent
ENTRY_POINTS = {"cli.py", "__main__.py"}  # the two files that may import the command line


def feature_modules():
    """Every module in the package but the entry points and the tests."""
    return sorted(p for p in PACKAGE.glob("*.py")
                  if p.name not in ENTRY_POINTS and not p.name.startswith("test_"))


def imports(path):
    """(line, module, name) for each name a file imports from this package, at any depth.
    `from . import cli` gives ("", "cli"); `from .core import X` gives ("core", "X");
    `import majles.cli` gives ("cli", "")."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), str(path))):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0:
                if module != "majles" and not module.startswith("majles."):
                    continue
                module = module.removeprefix("majles").removeprefix(".")
            found += [(node.lineno, module, alias.name) for alias in node.names]
        elif isinstance(node, ast.Import):
            found += [(node.lineno, alias.name.removeprefix("majles."), "")
                      for alias in node.names if alias.name.startswith("majles.")]
    return found


def imports_cli(module, name):
    return module == "cli" or module.startswith("cli.") or (module == "" and name == "cli")


class Layout(unittest.TestCase):
    def test_the_finder_sees_every_way_to_import_cli(self):
        source = ("from . import cli\nfrom .cli import X\nimport majles.cli\nfrom majles import cli\n"
                  "from majles.cli import Y\ndef f():\n    from . import tools, cli\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sample.py"
            path.write_text(source, encoding="utf-8")
            found = imports(path)
        self.assertEqual([line for line, module, name in found if imports_cli(module, name)],
                         [1, 2, 3, 4, 5, 7])

    def test_no_module_imports_the_command_line(self):
        found = [f"{path.name}:{line}" for path in feature_modules()
                 for line, module, name in imports(path) if imports_cli(module, name)]
        self.assertEqual(found, [], "these import cli; import what they need from core instead")

    def test_core_imports_only_the_version(self):
        self.assertEqual([(module, name) for _, module, name in imports(PACKAGE / "core.py")],
                         [("", "__version__")])


if __name__ == "__main__":
    unittest.main()
