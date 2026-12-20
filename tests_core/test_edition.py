import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch

from core import errors, storage as st
from core.api import handle


class Edition(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"AI_LITERARY_STUDIO_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.book = handle("create_project", {
            "title": "Семь мостов", "author": "И. Волкова", "genre": "Детектив"
        })["project"]
        self.pid = self.book["id"]
        self.sid = self.book["scenes"][0]["id"]
        self.original = "🌒 Входной маркер.\n \n\nОна  ждала , молча. \n\nФинальный маркер."

    def call(self, cmd, **params):
        return handle(cmd, {"project_id": self.pid, **params})

    def save(self, body):
        return self.call("save_scene", scene_id=self.sid, text=body, status="draft")["scene"]

    def request(self):
        scene = self.save(self.original)
        return dict(role="editor", mode="passage", task="Исправь пробелы.", scene_id=self.sid,
                    start=self.original.index("Она"), end=self.original.index("молча"),
                    source_hash=scene["hash"], provider_id="demo")

    def test_creation_fields_are_saved_together(self):
        snapshot = handle("bootstrap", {})["projects"][0]
        self.assertEqual((snapshot["author"],snapshot["genre"]), ("И. Волкова","Детектив"))
        self.assertEqual(self.book["revision"], 1)
        with self.assertRaises(ValueError):
            handle("create_project", {"title":"Too long","author":"a"*401})
        self.assertEqual(len(handle("bootstrap",{})["projects"]), 1)

    def test_typography_and_bookmark_survive_bootstrap_without_copying_text(self):
        values = {"leading":"loose","measure":"short","typeface":"sans","compact_nav":True,
                  "motion":"reduced","font_size":26}
        self.call("save_preferences", appearance=values)
        mark = {"project_id":self.pid,"scene_id":self.sid,"paragraph":2}
        self.call("save_preferences", bookmark={**mark,"text":self.original})
        prefs = handle("bootstrap", {})["preferences"]
        self.assertEqual({k:prefs["appearance"][k] for k in values},values)
        self.assertEqual(prefs["bookmarks"][self.pid],{"scene_id":self.sid,"paragraph":2})
        for patch0 in ({"compact_nav":1},{"leading":"x"},{"font_size":1},{"motion":"always"}):
            with self.assertRaises(ValueError):
                self.call("save_preferences", appearance=patch0)
        for replacement in ({"paragraph":-1},{"scene_id":"missing"},{"paragraph":True}):
            with self.assertRaises(ValueError):
                self.call("save_preferences", bookmark={**mark,**replacement})
        self.assertEqual(prefs,handle("bootstrap", {})["preferences"])

    def test_invalid_cached_appearance_does_not_block_start(self):
        (st.home()/"preferences.json").write_text(json.dumps({"appearance":[]}), encoding="utf-8")
        self.assertEqual(handle("bootstrap", {})["preferences"]["appearance"]["font_size"],18)

    def test_malformed_preferences_are_kept_when_rebuilding(self):
        prefs=st.home()/"preferences.json"
        prefs.write_bytes(b'{"appearance":')
        self.assertEqual(handle("bootstrap",{})["preferences"]["language"],"ru")
        self.assertEqual(prefs.read_bytes(),b'{"appearance":')
        handle("save_preferences",{"language":"en"})
        self.assertEqual(handle("bootstrap",{})["preferences"]["language"],"en")
        self.assertEqual([x.read_bytes() for x in st.home().glob("preferences-*.bak")],[b'{"appearance":'])

    def test_passage_is_scoped_and_survives_async_job(self):
        d = self.request()
        c = self.call("preview_context", **d)
        self.assertTrue(c["fits"])
        self.assertIn("Она  ждала , ", c["user"])
        self.assertNotIn("маркер", c["user"])
        job = self.call("start_job", **d, context_hash=c["context_hash"])["job"]
        deadline = time.monotonic()+5
        while job["state"] == "running" and time.monotonic()<deadline:
            time.sleep(.015)
            job = handle("get_job", {"job_id":job["id"]})["job"]
        self.assertEqual(job["state"], "done")
        p = self.call("open_project")["project"]
        self.assertEqual(p["scenes"][0]["text"], self.original)
        q = p["proposals"][0]
        self.assertEqual(q["changes"],[dict(type="passage",index=0,old="Она  ждала , ",new="Она ждала, ")])
        result = self.call("apply_proposal", proposal_id=q["id"],selected=[0])["project"]
        self.assertEqual(result["scenes"][0]["text"],self.original.replace("Она  ждала ,","Она ждала,"))
        self.assertTrue(self.call("list_snapshots")["snapshots"])

    def test_changed_scene_cannot_reuse_selection_or_apply_pending_edit(self):
        d = self.request()
        old = self.call("generate", **d)["proposal"]
        self.save("Новый абзац.\n\n"+self.original)
        with self.assertRaises(errors.ContextChanged):
            self.call("preview_context", **d)
        with self.assertRaises(ValueError):
            self.call("apply_proposal",proposal_id=old["id"])

    def test_range_receipt_and_bad_spans(self):
        d = self.request()
        for bad in ({"role":"writer"},{"end":d["start"]},{"start":-1},{"end":True},{"end":8000}):
            with self.assertRaises(ValueError):
                self.call("preview_context",**{**d,**bad})
        hidden=self.call("preview_context",**d,excluded=["scene:"+self.sid])
        self.assertFalse(hidden["fits"])
        prior=self.call("preview_context",**d)["context_hash"]
        with self.assertRaises(errors.ContextChanged):
            self.call("generate",**{**d,"end":d["end"]+2},context_hash=prior)

    def test_multi_paragraph_replacement_preserves_boundaries(self):
        d = self.request()
        d.update(start=self.original.index("маркер"),end=self.original.index("молча"))
        with patch("core.rehearsal.run",return_value="\nГород.\n\n🌲 Лес.\n"):
            q=self.call("generate",**d)["proposal"]
        self.assertEqual(q["after"], "🌒 Входной Город.\n\n🌲 Лес. молча. \n\nФинальный маркер.")
        self.assertEqual(len(q["changes"]),1)

    def test_noop_remains_reviewable_without_new_scene_version(self):
        d=self.request()
        with patch("core.rehearsal.run",return_value=self.original[d["start"]:d["end"]]):
            q=self.call("generate",**d)["proposal"]
        self.assertEqual(q["changes"],[])
        self.assertEqual(q["after"],self.original)

    def test_empty_reply_never_deletes_the_selection(self):
        d=self.request()
        with patch("core.rehearsal.run",return_value=" \t "):
            with self.assertRaises(ValueError):
                self.call("generate",**d)
        self.assertFalse(self.call("open_project")["project"]["proposals"])


if __name__=="__main__":
    unittest.main()
