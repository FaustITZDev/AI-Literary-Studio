import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from core import planning, proposals, providers, storage as st
from core.api import handle, has_active_jobs


class BookRevision(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"AI_LITERARY_STUDIO_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.p = handle("create_project", {
            "title": "Письма двух берегов", "idea": "Реставратор находит вскрытое письмо.", "language": "ru"
        })["project"]
        self.pid = self.p["id"]
        self.sid = self.p["scenes"][0]["id"]
        self.dir = st.project_dir(self.pid)

    def call(self, action, **data):
        return handle(action, {"project_id": self.pid, **data})

    def read(self):
        return self.call("open_project")["project"]

    def scene(self, sid=None):
        return next(s for s in self.read()["scenes"] if s["id"] == (sid or self.sid))

    def edit(self, sid=None, **changes):
        s = self.scene(sid)
        return self.call("save_scene", scene_id=s["id"], expected_revision=s["revision"], base_hash=s["hash"], **changes)

    def stage(self, **data):
        return self.call("generate", role="outliner", mode="book_outline", provider_id="demo",
                         task="План для двух томов. Решения должны менять следующую сцену.", **data)["proposal"]

    def stash(self, scene, text, seq=1, **more):
        return self.call("stash_draft", scene_id=scene["id"], draft_id="draft-item", title=scene["title"], text=text,
                         status=more.pop("status", "draft"), expected_revision=scene["revision"], base_hash=scene["hash"],
                         seq=seq, **more)

    def test_from_idea_to_two_volumes_to_final_and_resumable(self):
        q = self.stage(scene_id=self.sid)
        self.assertEqual("outline", q["kind"])
        self.assertEqual(8, len(q["changes"]))
        self.assertTrue(q["reuses_opening_slot"])
        self.assertEqual("plan", self.read()["readiness"]["stage"])
        self.assertEqual("Первая сцена", self.scene()["title"])
        reply = self.call("apply_proposal", proposal_id=q["id"], selected=[0, 3, 4, 7])
        p = reply["project"]
        self.assertEqual("partial", reply["proposal"]["status"])
        self.assertEqual(self.sid, reply["added_scene_ids"][0])
        self.assertEqual((2, 4), (p["readiness"]["counts"]["volumes"], p["readiness"]["counts"]["chapters"]))
        self.assertTrue(all(s["status"] == "outline" and s["beats"] and s["text"] == "" for s in p["scenes"]))
        handle("save_preferences", {"resume": {"project_id": self.pid, "scene_id": reply["added_scene_ids"][2]}})
        self.assertEqual(reply["added_scene_ids"][2], handle("bootstrap", {})["preferences"]["resume"]["scene_id"])
        for s in p["scenes"]:
            req = {"scene_id": s["id"], "role": "writer", "task": "Продолжи с конкретным поступком героя."}
            draft = self.call("generate", **req)["proposal"]
            self.call("apply_proposal", proposal_id=draft["id"], selected=[0, 2])
            audit = self.edit(s["id"], status="final", auto_summary=True)["proposal"]
            chosen = [x["index"] for x in audit["changes"] if x["type"] in {"macro", "meso"}]
            self.call("apply_proposal", proposal_id=audit["id"], selected=chosen)
        final = self.call("release_check")
        self.assertTrue(final["ready"])
        self.assertEqual("release", final["stage"])
        self.assertEqual(4, final["counts"]["audits_current"])
        self.assertEqual(2, self.call("release_check", volume="2")["counts"]["final"])

    def test_book_outline_context_uses_cards_not_raw_prose(self):
        self.edit(text="Скрытая рукопись: синяя корона.", beats="Цель: проверить печать.")
        self.call("add_scene", title="Новый вход", volume="2", chapter="1")
        ctx = self.call("preview_context", mode="book_outline", role="outliner", scene_id=self.sid, task="План двух томов.")
        self.assertEqual("outline", ctx["kind"])
        self.assertIn("Цель: проверить печать", ctx["user"])
        self.assertNotIn("синяя корона", ctx["user"])
        self.assertIn("book_outline_no_scene_prose", ctx["notices"])
        self.assertIn("JSON object", ctx["user"])

    def test_invalid_outline_never_creates_scene_and_raw_response_is_reviewable(self):
        p=st.read_project(self.pid)
        c=self.call("preview_context", mode="book_outline", role="outliner")
        x=proposals.make(p,c,'{"scenes":[{"title":"Missing the address"}]}')
        self.assertEqual("notes",x["kind"]);self.assertTrue(x["parse_warning"])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.call("stage_outline", scenes=[{"volume":"1","chapter":"1","title":"Письмо"},
                                               {"volume":"1","chapter":"1","title":"ПИСЬМО"}])
        self.assertEqual(1,len(self.read()["scenes"]))
        self.assertEqual("1", planning.parse_outline('{"volumes":[{"title":"1","chapters":[{"title":"Глава","scenes":[{"title":"Письмо"}]}]}]}')[0]["volume"])

    def test_existing_scene_is_not_rewritten_and_rebase_has_no_model_call(self):
        opening = self.edit(title="Конверт без печати", chapter="1. Письмо", text="Авторский текст.")["scene"]
        q = self.stage()
        self.assertFalse(q["reuses_opening_slot"])
        self.assertFalse(q["changes"][0]["available"])
        with self.assertRaisesRegex(ValueError, "Choose only"):
            self.call("apply_proposal", proposal_id=q["id"], selected=[0])
        self.call("add_scene", title="Другое письмо", chapter="3")
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.call("apply_proposal", proposal_id=q["id"], selected=[4])
        with patch("core.providers.fetch", side_effect=AssertionError("not a model operation")):
            new = self.call("rebase_outline", proposal_id=q["id"])["proposal"]
            self.assertEqual(q["id"], new["rebased_from"])
            self.call("apply_proposal", proposal_id=new["id"], selected=[4])
        self.assertEqual(opening["text"], self.scene()["text"])
        self.assertEqual(3, len(self.read()["scenes"]))

    def test_working_copy_protects_the_first_scene_from_reuse(self):
        q = self.stage()
        self.stash(self.scene(), "Первый абзац пока не сохранён.")
        self.assertTrue(self.call("get_proposal", proposal_id=q["id"])["proposal"]["stale"])
        new = self.call("rebase_outline", proposal_id=q["id"])["proposal"]
        self.assertFalse(new["reuses_opening_slot"])
        p = self.call("apply_proposal", proposal_id=new["id"], selected=[0])["project"]
        self.assertEqual(2,len(p["scenes"]))
        self.assertEqual(self.sid,p["recovery_drafts"][0]["scene_id"])

    def test_outline_atomic_recovery_after_interruption_does_not_duplicate(self):
        self.edit(text="Действующий авторский текст.")
        q = self.stage()
        original_atomic = st.atomic
        def fail_manifest(path, content):
            if Path(path).name == "project.json":
                raise OSError("power interrupted before manifest rename")
            original_atomic(path, content)
        with patch("core.storage.atomic", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                self.call("apply_proposal",proposal_id=q["id"],selected=[0,4])
        self.assertTrue((self.dir/".pending.json").is_file())
        p = self.read()
        self.assertEqual(3,len(p["scenes"]))
        self.assertEqual("Действующий авторский текст.", self.scene()["text"])
        self.assertEqual("partial", p["proposals"][-1]["status"])
        with self.assertRaisesRegex(ValueError,"reviewed"):
            self.call("apply_proposal",proposal_id=q["id"],selected=[0,4])
        self.assertFalse((self.dir/".pending.json").exists())

    def test_bulk_section_rename_checks_revision_and_preserves_manuscript(self):
        q = self.stage()
        p = self.call("apply_proposal",proposal_id=q["id"],selected=[0,1,4])["project"]
        first = self.edit(text="Старинная печать цела.",status="final")["scene"]
        p = self.read()
        r = [{"id":s["id"],"volume":"I. До прилива" if s["volume"]=="1" else s["volume"],"chapter":"Перед письмом"} for s in p["scenes"]]
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.call("save_structure",expected_revision=p["revision"]-1,scenes=r)
        with self.assertRaisesRegex(ValueError,"scene IDs"):
            self.call("save_structure",expected_revision=p["revision"],scenes=[r[0]]*3)
        latest = self.call("save_structure",expected_revision=p["revision"],scenes=r)["project"]
        self.assertEqual(["I. До прилива","2"],[v["volume"] for v in latest["readiness"]["volumes"]])
        self.assertEqual(first["hash"],self.scene()["hash"])
        self.assertEqual("final",self.scene()["status"])
        self.assertEqual(first["approved_hash"],self.scene()["approved_hash"])

    def test_archiving_does_not_delete_text_and_restoring_keeps_identity(self):
        self.edit(text="Рукопись можно вернуть.",status="draft")
        draft = self.call("generate",scene_id=self.sid,task="Редакция")["proposal"]
        s = self.scene()
        p = self.call("archive_scene",scene_id=self.sid,expected_revision=s["revision"],base_hash=s["hash"])["project"]
        self.assertEqual([],p["scenes"]); self.assertEqual(self.sid,p["archived_scenes"][0]["id"])
        self.assertEqual("Рукопись можно вернуть.",(self.dir/"scenes"/(self.sid+".md")).read_text("utf-8"))
        self.assertTrue(self.call("get_proposal",proposal_id=draft["id"])["proposal"]["stale"])
        self.call("unarchive_scene",scene_id=self.sid,expected_revision=p["revision"])
        self.assertEqual(s["text"],self.scene()["text"])
        self.assertGreater(self.scene()["revision"],s["revision"])

    def test_crash_reopen_in_fresh_process_and_restore_exact_working_text(self):
        s = self.scene(); text = "Сначала тишина.\n\n— Потом шаг. 𐐷"
        self.stash(s,text)
        expr='import json,sys; from core.api import handle; print(json.dumps(handle("open_project",{"id":sys.argv[1]})["project"]["recovery_drafts"],ensure_ascii=True))'
        stdout=subprocess.check_output([sys.executable,"-B","-c",expr,self.pid], text=True, cwd=Path(__file__).resolve().parents[1], timeout=15)
        self.assertEqual("draft-item",json.loads(stdout)[0]["id"])
        self.assertEqual("",self.scene()["text"])
        r=self.call("get_recovery_draft",draft_id="draft-item")
        self.assertTrue(r["can_replace"]);self.assertEqual(text,r["draft"]["text"])
        p=self.call("recover_draft",draft_id="draft-item",mode="replace")["project"]
        self.assertEqual([],p["recovery_drafts"])
        self.assertEqual(text,self.scene()["text"])

    def test_conflict_recovery_copy_does_not_replace_current_or_make_a_final(self):
        s=self.edit(text="Утверждённое предложение.",status="final")["scene"]
        self.stash(s,"Вторая трактовка.",status="final")
        f=self.dir/"scenes"/(self.sid+".md")
        f.write_text("Новая внешняя версия.","utf-8")
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.call("recover_draft",draft_id="draft-item",mode="replace")
        r=self.call("recover_draft",draft_id="draft-item",mode="copy")
        self.assertNotEqual(self.sid,r["scene"]["id"])
        self.assertEqual("draft",r["scene"]["status"])
        self.assertEqual("Вторая трактовка.",r["scene"]["text"])
        self.assertEqual("Новая внешняя версия.",self.scene()["text"])
        self.assertEqual([],r["project"]["recovery_drafts"])

    def test_reordered_stash_and_save_ack_do_not_delete_newer_typing(self):
        s=self.scene()
        self.stash(s,"Набор два.",seq=2)
        r=self.stash(s,"Запоздавший набор.",seq=1)
        self.assertTrue(r["older_request_ignored"])
        saved=self.edit(text="Чуть более ранняя копия.",status="draft",draft_id="draft-item",draft_seq=1)["scene"]
        row=self.call("get_recovery_draft",draft_id="draft-item")["draft"]
        self.assertEqual("Набор два.",row["text"])
        self.edit(text=row["text"],status="draft",draft_id="draft-item",draft_seq=2)
        self.assertEqual([],self.read()["recovery_drafts"])
        self.assertEqual("Набор два.",self.scene()["text"])
        ack=self.stash(self.scene(),"Набор два.",seq=2)
        self.assertTrue(ack["already_committed"])

    def test_changed_final_text_does_not_pass_publish_gate_after_external_edit(self):
        with self.assertRaisesRegex(ValueError,"manuscript"):
            self.edit(status="final")
        saved=self.edit(text="Соль.\\r\\n\\r\\nПена.".replace("\\r","\r").replace("\\n","\n"),status="final")["scene"]
        self.assertEqual(saved["hash"],self.scene()["hash"])
        self.assertTrue(self.call("release_check")["ready"])
        changed=self.edit(text="Новая строка после утверждения.",status="final")["scene"]
        self.assertEqual("review",changed["status"])
        self.assertFalse(self.call("release_check")["ready"])
        self.edit(status="final")
        self.assertTrue(self.call("release_check")["ready"])
        f=self.dir/"scenes"/(self.sid+".md")
        f.write_text("Тихо изменено вне студии.","utf-8")
        self.assertEqual("review",self.scene()["status"])
        self.assertIn("changed_after_approval",{w["code"] for w in self.call("release_check")["warnings"]})
        self.assertFalse(self.call("release_check")["ready"])

    def test_restoring_old_version_keeps_review_history_and_increases_revision(self):
        a=self.edit(text="Первый текст.",status="draft")["scene"]
        snap=self.call("snapshot_project",label="До развилки")["snapshot"]
        q=self.call("generate",scene_id=self.sid,role="writer",task="Вариант")["proposal"]
        self.call("reject_proposal",proposal_id=q["id"])
        b=self.edit(text="Второй текст.",status="review")["scene"]
        self.call("restore_snapshot",snapshot_id=snap["id"])
        c=self.scene()
        self.assertGreater(c["revision"],b["revision"]);self.assertEqual(a["text"],c["text"])
        self.assertEqual("rejected",self.call("get_proposal",proposal_id=q["id"])["proposal"]["status"])
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.call("save_scene",scene_id=self.sid,text="Устаревший редактор",base_hash=a["hash"],expected_revision=a["revision"])

    def test_context_is_in_publish_order_and_prior_changes_block_stale_continuity(self):
        self.edit(text="Первая бумага.",status="draft")
        next_volume=self.call("add_scene",title="Том второй",volume="2",chapter="1")["scene"]
        tail=self.call("add_scene",title="Конец тома первого",volume="1",chapter="2")["scene"]
        self.edit(tail["id"],text="Малиновая печать в конце тома.",status="draft")
        c=self.call("preview_context",scene_id=next_volume["id"],role="continuity",task="Проверить переход")
        self.assertIn("Малиновая печать",c["user"])
        q=self.call("generate",scene_id=next_volume["id"],role="continuity",task="Сводка")["proposal"]
        self.edit(tail["id"],text="Зелёная печать вместо малиновой.")
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.call("apply_proposal",proposal_id=q["id"])

    def test_legacy_manifest_pending_and_snapshot_open_without_rewriting(self):
        s=self.edit(text="Сцена из старой версии.",status="draft")["scene"]
        root=self.dir
        p=st.read_project(self.pid)
        ctx=self.call("preview_context",scene_id=self.sid,role="writer",task="Продолжить")
        old=proposals.make(p,ctx,"Старое предложение, которое автор ещё не рассмотрел.",self.sid)
        old["base_hash"] = proposals.basis(p,self.sid,1)
        for k in ("basis_version","source_scene_hash","source_scene_revision"):
            old.pop(k,None)
        manifest=st.read_json(root/"project.json")
        manifest.pop("archived_scenes")
        manifest["proposals"]=[old]
        (root/"project.json").write_text(st.dump(manifest),"utf-8")
        before=(root/"project.json").read_bytes()
        opened=self.read()
        self.assertEqual(before,(root/"project.json").read_bytes())
        self.assertEqual(s["text"],opened["scenes"][0]["text"])
        self.assertEqual([],opened["archived_scenes"])
        snap=self.call("snapshot_project",label="Снимок")["snapshot"]
        f=root/"history"/(snap["id"]+".json")
        old_snap=st.read_json(f);old_snap["lists"].pop("archived_scenes")
        f.write_text(st.dump(old_snap),"utf-8")
        self.assertFalse(self.call("compare_snapshot",snapshot_id=snap["id"])["changes"])
        self.call("apply_proposal",proposal_id=old["id"])
        self.assertIn("Старое предложение",self.scene()["text"])

    def test_interrupted_target_generation_keeps_output_only_as_stale_proposal(self):
        model=handle("save_provider",{"provider":{"name":"Fixture","kind":"local","base_url":"http://127.0.0.1:1234/v1","model":"offline"}})["provider"]
        started=threading.Event(); release=threading.Event()
        def fake(*args,**kwargs):
            started.set();release.wait(3)
            return "Предложение не может попасть в архивный оригинал."
        with patch("core.providers.generate",side_effect=fake):
            j=self.call("start_job",scene_id=self.sid,role="writer",provider_id=model["id"],task="Проверка")["job"]
            try:
                self.assertTrue(started.wait(2));self.assertTrue(has_active_jobs())
                s=self.scene()
                self.call("archive_scene",scene_id=self.sid,expected_revision=s["revision"],base_hash=s["hash"])
            finally:
                release.set()
            for _ in range(200):
                r=handle("get_job",{"job_id":j["id"]})["job"]
                if r["state"]!="running":break
                time.sleep(.005)
            self.assertEqual("done",r["state"])
        q=self.call("get_proposal",proposal_id=r["proposal_id"])["proposal"]
        self.assertTrue(q["stale"]);self.assertEqual("scene_unavailable",q["stale_reason"])
        self.assertFalse((self.dir/"scenes"/(self.sid+".md")).read_text("utf-8"))

    def test_cloud_requires_exact_preview_even_when_confirm_flag_true(self):
        p=handle("save_provider",{"provider":{"name":"Double","kind":"custom","base_url":"https://model.example.test/v1","model":"fixture"}})["provider"]
        args={"scene_id":self.sid,"role":"writer","provider_id":p["id"],"task":"Точный текст."}
        ctx=self.call("preview_context",**args)
        with patch("core.providers.fetch",side_effect=AssertionError("no network")):
            with self.assertRaisesRegex(PermissionError,"preview"):
                self.call("generate",**args,cloud_confirmed=True)
            with self.assertRaisesRegex(ValueError,"changed"):
                self.call("generate",**{**args,"task":"Другой текст."},cloud_confirmed=True,context_hash=ctx["context_hash"])
        with patch("core.providers.fetch",return_value={"choices":[{"message":{"content":"Local test double."}}]}) as request:
            self.call("generate",**args,cloud_confirmed=True,context_hash=ctx["context_hash"])
        self.assertEqual(1,request.call_count)

    def test_partial_review_preserves_extra_spacing_in_untouched_paragraphs(self):
        before="\n\nA.\n \n\nOld.\n\n\nKeep.\n\nOld ending.\n\n"
        after="A.\n\nNew.\n\nKeep.\n\nNew ending."
        changes=proposals.diff(before,after)
        self.assertEqual(2,len(changes))
        self.assertEqual(before.replace("Old.","New."),proposals.patch(before,after,changes,{0}))

    def test_emoji_offsets_can_be_applied_to_utf16_editor_ranges(self):
        a=self.call("analyze",text="𐐷 Сердце пропустило удар.")
        mark=next(m for m in a["highlights"] if m["kind"]=="cliche")
        self.assertEqual(2,mark["start"]);self.assertEqual(3,mark["start_utf16"])

if __name__=="__main__":
    unittest.main()

