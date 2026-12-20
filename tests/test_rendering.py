import json
from pathlib import Path
import shutil
import subprocess
import unittest

from core import proposals
import app


ROOT = Path(__file__).resolve().parents[1]


class StudioAssets(unittest.TestCase):
    def test_inventory_and_social_buttons(self):
        for name in set(app.FILES.values()):
            self.assertTrue((ROOT/"ui"/name).is_file(), name)
        js = (ROOT/"ui/library.js").read_text("utf-8")
        for url in ("https://t.me/FaustITZDevlog","https://www.youtube.com/@FaustITZDev"):
            self.assertEqual(js.count(url),1)
        self.assertIn("noopener noreferrer",js)
        self.assertEqual(app.MIME["png"],"image/png")

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for browser algorithm checks")
    def test_review_and_selection(self):
        fixtures = []
        for before, after in (
            ("\n\nРаз. \n \nДва.\n\n\nТри.\n\n", "Раз. \n\nДвое.\n\nТрое."),
            ("One\n\nTwo\n\nThree","Start\n\nOne\n\nThree\n\nEnd"),
            ("","A\n\nB"),
        ):
            edits = proposals.diff(before,after)
            for mask in range(1<<len(edits)):
                selected = {i for i in range(len(edits)) if mask&(1<<i)}
                fixtures.append([dict(before=before,after=after,changes=edits),sorted(selected),
                                 proposals.patch(before,after,edits,selected)])
        script = """
const assert = require('node:assert/strict');
const window = {addEventListener(){}};
""" + (ROOT/"ui/manuscript.js").read_text("utf-8") + """
assert.deepEqual(passageRange('🌒 кот 🌲',3,9),{start:2,end:7});
assert.equal(passageRange('🌒 abc',1,5),null);
assert.equal(passageRange('     ',1,3),null);
for (const [q,chosen,want] of cases) assert.equal(selectedProse(q,new Set(chosen)),want);
"""
        subprocess.run(["node","-"],input=("const cases = "+json.dumps(fixtures)+";\n"+script).encode(),check=True)
