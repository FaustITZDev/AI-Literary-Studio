import ast
import io
import tokenize
import unittest

from scripts.build_source import inventory
from scripts.source_clean import clean_python, without_comments


class SourceEditions(unittest.TestCase):
    def test_source_inventory_and_idempotence(self):
        files = dict(inventory())
        self.assertTrue({"app.py", "ui/connections.js", "ui/faustitzdev.png", "Start Studio.cmd", "LICENSE"} <= files.keys())
        for name, data in files.items():
            with self.subTest(path=name):
                clean = without_comments(name,data)
                self.assertEqual(clean,without_comments(name,clean))
                if name.endswith(".py"):
                    tree = ast.parse(clean)
                    self.assertFalse(any(t.type == tokenize.COMMENT for t in tokenize.tokenize(io.BytesIO(clean).readline)))
                    for node in ast.walk(tree):
                        if isinstance(node,(ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                            self.assertIsNone(ast.get_docstring(node))
                elif name.endswith(".js"):
                    self.assertNotIn(b"/*",clean)
                    self.assertFalse(any(line.strip().startswith(b"//") for line in clean.splitlines()))
                elif name.endswith(".css"):
                    self.assertNotIn(b"/*",clean)
                elif name.endswith((".md",".png",".ttf",".txt")) and name != "requirements.txt":
                    self.assertEqual(data,clean)

    def test_literal_characters_and_help_are_preserved(self):
        original = '''"""Help for the reader."""
class Example:
    """One line."""
url = "https://example.test/a#note"  # comment
tool(description=__doc__)
'''
        result = clean_python(original)
        self.assertIn('url = "https://example.test/a#note"',result)
        self.assertIn("tool(description='Help for the reader.')",result)
        self.assertIn("    pass",result)
        self.assertNotIn("One line.",result)
        self.assertNotIn("# comment",result)
        self.assertEqual(without_comments("a.js",b"// help\nconst link='https://example.test';"),b"const link='https://example.test';")
