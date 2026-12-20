import json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from core import proposals,storage as st
from core.api import handle

class Workshop(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"AI_LITERARY_STUDIO_HOME":tmp.name});env.start();self.addCleanup(env.stop)
        self.p=handle("create_project",{"title":"Атлас 𐐷","idea":"Море возвращает отосланные письма.","language":"ru"})["project"]
        self.pid=self.p["id"];self.sid=self.p["scenes"][0]["id"]
    def cmd(self,cmd,**d):return handle(cmd,{"project_id":self.pid,**d})
    def read(self):return self.cmd("open_project")["project"]
    def make(self,role="writer",**d):return self.cmd("generate",scene_id=self.sid,role=role,provider_id="demo",task="Проверить сцену",**d)["proposal"]
    def save(self,**d):return handle("save_project",{"project":{"id":self.pid,**d}})["project"]
    def test_bootstrap_no_keys_or_network(self):
        with patch("core.providers.fetch",side_effect=AssertionError("network")):
            b=handle("bootstrap",{});self.assertEqual(11,len(b["roles"]));self.assertEqual(11,len(b["skills"]))
            self.assertEqual([],b["skill_warnings"]);self.assertEqual("none",b["providers"][0]["network"])
            self.assertEqual(self.pid,b["projects"][0]["id"]);self.assertEqual("pending",self.make()["status"])
    def test_author_files_are_portable_and_external_edit_survives(self):
        s=self.read()["scenes"][0]
        self.cmd("save_scene",scene_id=self.sid,text="Моя строка.\n\nСнова я.",status="draft")
        root=st.project_dir(self.pid);path=root/"scenes"/(self.sid+".md")
        self.assertEqual("Моя строка.\n\nСнова я.",path.read_text("utf-8"))
        self.assertNotIn("Моя строка",(root/"project.json").read_text("utf-8"))
        path.write_text("Внешняя правка","utf-8")
        self.assertEqual("Внешняя правка",self.read()["scenes"][0]["text"])
        with self.assertRaisesRegex(ValueError,"conflict"):self.cmd("save_scene",scene_id=self.sid,text="Old",base_hash=s["hash"])
    def test_project_validates_id_and_canon_and_ignores_model_fields(self):
        with self.assertRaises(ValueError):handle("open_project",{"id":"../x"})
        with self.assertRaises(ValueError):handle("open_project",{"id":"CON"})
        with self.assertRaises(ValueError):self.save(canon=[{"title":"X","status":"sure"}])
        p=self.save(proposals=[{"id":"some"}],scenes=[],secret="no",idea="Новый вопрос")
        self.assertEqual([],p["proposals"]);self.assertEqual(1,len(p["scenes"]));self.assertNotIn("secret",p)
        with self.assertRaisesRegex(ValueError,"conflict"):self.save(revision=0,title="stale")
    def test_journal_replays_an_interrupted_save(self):
        real=st.atomic
        def fail_midway(path,content):
            if Path(path).name=="project.json":raise OSError("simulated interrupted commit")
            real(path,content)
        with patch("core.storage.atomic",side_effect=fail_midway):
            with self.assertRaises(OSError):self.cmd("save_scene",scene_id=self.sid,title="Новый заголовок",text="Новый текст")
        self.assertTrue((st.project_dir(self.pid)/".pending.json").is_file())
        p=self.read();self.assertEqual(("Новый заголовок","Новый текст"),(p["scenes"][0]["title"],p["scenes"][0]["text"]))
        self.assertFalse((st.project_dir(self.pid)/".pending.json").exists())
    def test_editor_guard_and_reorder(self):
        s=self.cmd("add_scene",title="Deuxième",volume="Том II",chapter="7")["scene"]
        self.cmd("save_scene",scene_id=s["id"],text="A",expected_revision=0)
        with self.assertRaisesRegex(ValueError,"conflict"):self.cmd("save_scene",scene_id=s["id"],text="B",expected_revision=0)
        with self.assertRaises(ValueError):self.cmd("reorder_scenes",order=[self.sid,self.sid])
        p=self.cmd("reorder_scenes",order=[s["id"],self.sid])["project"]
        self.assertEqual(s["id"],p["scenes"][0]["id"]);self.assertEqual("Том II",p["scenes"][0]["volume"])
    def test_preview_caches_rules_then_task_and_exclusion(self):
        c=self.cmd("preview_context",role="writer",scene_id=self.sid,task="Выбор героя")
        self.assertTrue(c["fits"]);self.assertEqual(c["cost_usd"],0)
        self.assertLess(c["user"].index("REFERENCE DOSSIER"),c["user"].index("AUTHOR TASK"))
        self.assertEqual(c["context_hash"],self.cmd("preview_context",role="writer",scene_id=self.sid,task="Выбор героя")["context_hash"])
        self.assertIn("skill:scene-turn",c["user"])
        z=self.cmd("preview_context",role="writer",scene_id=self.sid,excluded=["idea"],pinned=["book"],task="Выбор героя")
        self.assertNotIn(self.p["idea"],z["user"]);self.assertNotEqual(c["context_hash"],z["context_hash"])
        with self.assertRaises(ValueError):self.cmd("preview_context",pinned=["gone"])
        with self.assertRaisesRegex(ValueError,"changed"):self.cmd("generate",role="writer",scene_id=self.sid,task="Other",context_hash=c["context_hash"])
    def test_skill_scope_import_local_drop_and_precedence(self):
        sample='---\r\nid: tempo\r\nname: "Tempo"\r\nscope: scene\r\nscene_id: '+self.sid+'\r\npriority: 99\r\ngroup: rhythm\r\n---\r\n\r\nUnequal sentences.'
        x=self.cmd("import_skill",text=sample);self.assertEqual("tempo",x["skill"]["id"])
        self.cmd("save_skill",skill={"id":"alternate","name":"Other","body":"Try short sentences.","priority":20,"group":"rhythm","scope":"project"})
        c=self.cmd("preview_context",scene_id=self.sid,role="writer")
        self.assertIn("Unequal sentences.",c["user"]);self.assertEqual("tempo",c["skill_conflicts"][0]["higher"])
        other=self.cmd("add_scene",title="Later")["scene"]
        self.assertNotIn("Unequal sentences.",self.cmd("preview_context",scene_id=other["id"],role="writer")["user"])
        folder=st.project_dir(self.pid)/"skills";(folder/"broken.md").write_text("no metadata","utf-8")
        self.assertEqual("broken.md",self.cmd("list_skills")["warnings"][0]["file"])
        with self.assertRaises(ValueError):self.cmd("import_skill",text='---\nname: "Bad"\nscript: false\n---\n\nBody')
    def test_through_idea_draft_continuity_then_partial_approval(self):
        note=self.make("outliner");self.assertEqual("notes",note["kind"]);self.assertFalse(self.read()["notes"])
        self.cmd("apply_proposal",proposal_id=note["id"],selected=[0]);self.assertTrue(self.read()["notes"])
        draft=self.make();self.assertEqual("",self.read()["scenes"][0]["text"])
        p=self.cmd("apply_proposal",proposal_id=draft["id"],selected=[0,2])["project"]
        self.assertEqual("partial",p["proposals"][-1]["status"]);self.assertEqual("\n\n".join([draft["paragraphs"][0],draft["paragraphs"][2]]),p["scenes"][0]["text"])
        audit=self.make("continuity");self.assertEqual("summary",audit["kind"]);self.assertEqual([],p["summaries"])
        chosen=[x["index"] for x in audit["changes"] if x["type"] in {"macro","meso"}]
        p=self.cmd("apply_proposal",proposal_id=audit["id"],selected=chosen)["project"]
        self.assertTrue(p["summaries"][0]["macro"]);self.assertEqual([],p["canon"])
        with self.assertRaisesRegex(ValueError,"reviewed"):self.cmd("apply_proposal",proposal_id=audit["id"])
    def test_pending_reject_and_fact_level_authority(self):
        a=self.make("worldbuilder");self.assertEqual("canon",a["kind"]);self.assertFalse(self.read()["canon"])
        self.cmd("reject_proposal",proposal_id=a["id"]);self.assertEqual([],self.read()["canon"])
        b=self.make("worldbuilder")
        k=next(x["index"] for x in b["changes"] if x["type"]=="fact")
        p=self.cmd("apply_proposal",proposal_id=b["id"],selected=[k])["project"]
        self.assertEqual(1,len(p["canon"]));self.assertEqual("approved",p["canon"][0]["status"])
        self.assertEqual("",p["scenes"][0]["text"])
    def test_stale_approval_does_not_replace_manual_text_or_external_canon(self):
        q=self.make();self.cmd("save_scene",scene_id=self.sid,text="Авторский текст",status="final")
        with self.assertRaisesRegex(ValueError,"conflict"):self.cmd("apply_proposal",proposal_id=q["id"])
        q=self.make();path=st.project_dir(self.pid)/"canon.json"
        path.write_text(json.dumps([{"id":"door","title":"Дверь","body":"Закрыта","status":"approved","kind":"fact"}]),"utf-8")
        with self.assertRaisesRegex(ValueError,"conflict"):self.cmd("apply_proposal",proposal_id=q["id"])
        self.assertEqual("Авторский текст",self.read()["scenes"][0]["text"])
    def test_review_selection_preserves_rejected_original_paragraphs(self):
        a="Keep.\n\nReplace A.\n\nReplace B.\n\nDelete?\n\nEnd.";b="Keep.\n\nNew A.\n\nNew B.\n\nEnd."
        ch=proposals.diff(a,b)
        self.assertEqual("Keep.\n\nNew A.\n\nReplace B.\n\nDelete?\n\nEnd.",proposals.patch(a,b,ch,{0}))
        self.assertEqual(b,proposals.patch(a,b,ch,{0,1,2}))
        with self.assertRaises(ValueError):proposals.select(ch,[True])
    def test_training_mode_and_pending_auto_summary_never_connect(self):
        with patch("core.providers.fetch",side_effect=AssertionError("unexpected network")):
            r=self.cmd("save_scene",scene_id=self.sid,text="Вышли в полдень. Ночью вернулись.",status="final",auto_summary=True)
            self.assertEqual("pending",r["proposal"]["status"]);self.assertEqual([],r["project"]["summaries"])
    def test_plain_text_from_audit_is_a_note_not_canon(self):
        p=self.read();c=self.cmd("preview_context",scene_id=self.sid,role="continuity",task="audit")
        x=proposals.make(p,c,"The model did not return JSON.",self.sid)
        self.assertEqual("notes",x["kind"]);self.assertTrue(x["parse_warning"])
        with self.assertRaises(ValueError):proposals.make(p,c,'{"facts":[{"title":"X","body":2}]}',self.sid)
    def test_glossary_knowledge_and_future_spoilers_are_not_sent(self):
        later=self.cmd("add_scene",title="Будущее")["scene"]
        self.cmd("save_scene",scene_id=later["id"],text="Кодовое слово: каланхоэ")
        self.save(canon=[{"title":"Ранний факт","body":"Зеркало синее","status":"approved"},
          {"title":"Поздний факт","body":"Осведомитель — Анна","scene_id":later["id"],"status":"approved"},{"title":"Гипотеза","body":"Тайна в рукаве","status":"proposed"}],
          knowledge=[{"character":"Анна","fact":"Ранний ключ","scene_id":self.sid},{"character":"Анна","fact":"Пароль XX","scene_id":later["id"]}],
          glossary=[{"term":"Серёжка","definition":"Корабль"}])
        c=self.cmd("preview_context",scene_id=self.sid,role="writer",task="Кого видит Анна?")
        for s in ["Зеркало синее","Ранний ключ","Корабль"]:self.assertIn(s,c["user"])
        for s in ["Осведомитель","Тайна в рукаве","Пароль XX","каланхоэ"]:self.assertNotIn(s,c["user"])
    def test_custom_role_and_role_routing(self):
        self.save(custom_roles=[{"id":"reader","name":"First reader","instructions":"Read for clarity."}],routes={"reader":"demo"})
        c=self.cmd("preview_context",role="reader",task="Read",scene_id=self.sid)
        self.assertIn("Read for clarity.",c["system"]);self.assertEqual("demo",c["provider_id"])
    def test_workflow_requires_approval_at_each_stage(self):
        w=self.cmd("start_workflow",scene_id=self.sid,stages=["screenwriter","writer"],task="Plan then draft")["workflow"]
        q=self.cmd("advance_workflow",workflow_id=w["id"])["proposal"]
        with self.assertRaises(ValueError):self.cmd("advance_workflow",workflow_id=w["id"])
        self.cmd("apply_proposal",proposal_id=q["id"]);self.assertEqual("ready",self.read()["workflows"][-1]["status"])
        q=self.cmd("advance_workflow",workflow_id=w["id"])["proposal"]
        self.cmd("reject_proposal",proposal_id=q["id"]);self.assertEqual("paused",self.read()["workflows"][-1]["status"])
        q=self.cmd("advance_workflow",workflow_id=w["id"])["proposal"];self.cmd("apply_proposal",proposal_id=q["id"])
        self.assertEqual("completed",self.read()["workflows"][-1]["status"])
    def test_arena_assembles_only_selected_paragraphs_then_reviews(self):
        a=self.make(variant=0);b=self.make(variant=1)
        self.assertNotEqual(a["paragraphs"][0],b["paragraphs"][0])
        x=self.cmd("assemble_arena",picks=[{"proposal_id":a["id"],"index":0},{"proposal_id":b["id"],"index":2}])["proposal"]
        self.assertEqual([a["paragraphs"][0],b["paragraphs"][2]],x["paragraphs"])
        self.assertEqual("",self.read()["scenes"][0]["text"])
    def test_branch_compare_merge_restore_and_conflict(self):
        self.cmd("save_scene",scene_id=self.sid,text="Original.")
        snap=self.cmd("snapshot_project",label="Before the fork")["snapshot"];br=self.cmd("branch_project",title="What if?")["project"]
        handle("save_scene",{"project_id":br["id"],"scene_id":self.sid,"text":"Alternative."})
        ch=self.cmd("compare_branch",branch_id=br["id"])["changes"];self.assertFalse(ch[0]["conflict"])
        p=self.cmd("merge_branch",branch_id=br["id"],scene_ids=[self.sid])["project"];self.assertEqual("Alternative.",p["scenes"][0]["text"])
        ch=self.cmd("compare_snapshot",snapshot_id=snap["id"])["changes"];self.assertEqual("Original.",ch[0]["after"])
        self.cmd("restore_snapshot",snapshot_id=snap["id"]);self.assertEqual("Original.",self.read()["scenes"][0]["text"])
        self.cmd("save_scene",scene_id=self.sid,text="Independent change")
        with self.assertRaisesRegex(ValueError,"conflict"):self.cmd("merge_branch",branch_id=br["id"],scene_ids=[self.sid])
    def test_search_rebuilds_after_external_change_and_corrupt_index(self):
        self.cmd("save_scene",scene_id=self.sid,text="At sunset an amber telescope lay on the desk.")
        self.assertEqual("scene:"+self.sid,self.cmd("search",query="amber",mode="semantic")["results"][0]["id"])
        (st.project_dir(self.pid)/"scenes"/(self.sid+".md")).write_text("Утром принесли гранит.","utf-8")
        self.assertTrue(self.cmd("search",query="гранит")["results"]);self.assertFalse(self.cmd("search",query="amber")["results"])
        (st.project_dir(self.pid)/"index.sqlite3").write_bytes(b"not an index")
        self.assertTrue(self.cmd("search",query="гранит")["results"])
    def test_local_quality_and_style_never_commit(self):
        a=self.cmd("analyze",text="Все стихло. Сердце пропустило удар.\n\n— Взгляни, слово слово слово.")
        self.assertTrue(a["highlights"]);self.assertGreater(a["dialogue_ratio"],0)
        tx="The lantern went out. Nobody spoke. She turned the key, then stopped to listen to the rain."
        dna=handle("style_dna",{"text":tx,"language":"en"});self.assertIn("Sample guide",dna["profile"])
        self.assertEqual("",self.read()["style_profile"])
    def test_preferences_survive_handler_restart(self):
        handle("save_preferences",{"language":"en","mode":"studio"})
        prefs=handle("bootstrap",{})["preferences"]
        self.assertEqual(("en","studio"),(prefs["language"],prefs["mode"]))
        self.assertEqual({"theme":"paper","font_size":18,"inspector":"scene"},prefs["appearance"])
    def test_background_demo_returns_pending_proposal(self):
        j=self.cmd("start_job",scene_id=self.sid,role="writer",task="Opening")["job"]
        for _ in range(100):
            x=handle("get_job",{"job_id":j["id"]})["job"]
            if x["state"]!="running":break
            time.sleep(.015)
        self.assertEqual("done",x["state"]);self.assertTrue(x["proposal_id"]);self.assertEqual("pending",self.read()["proposals"][-1]["status"])

if __name__=="__main__":unittest.main()

