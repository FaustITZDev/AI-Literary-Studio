from __future__ import annotations

import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from core import errors,storage as st
from core.api import handle


class LongBook(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"AI_LITERARY_STUDIO_HOME":tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.book=handle("create_project",{"title":"Ведомость отливов","idea":"Ирина держит запись о перевозе.","language":"ru"})["project"]
        self.pid=self.book["id"]
        self.opening=self.book["scenes"][0]["id"]
    def action(self,action,**d):
        return handle(action,{"project_id":self.pid,**d})
    def book_now(self):
        return self.action("open_project")["project"]
    def scene(self,sid):
        return next(x for x in self.book_now()["scenes"] if x["id"]==sid)
    def save(self,sid,**d):
        s=self.scene(sid)
        return self.action("save_scene",scene_id=sid,expected_revision=s["revision"],base_hash=s["hash"],**d)
    def records(self,**d):
        return handle("save_project",{"project":{"id":self.pid,**d}})["project"]
    def local(self):
        return handle("save_provider",{"provider":{"name":"Offline double, not a model","kind":"local",
            "base_url":"http://127.0.0.1:1234/v1","model":"offline-test","context_window":32768}})["provider"]["id"]
    def setup_books(self):
        self.save(self.opening,title="Долг у пристани",pov="Ирина",story_time="Первый день, вечер",status="final",
                  text="Ирина запечатала пакет. Внутри была запись о перевозе. Тихон этого ещё не знал.")
        end=self.action("add_scene",volume="1",chapter="2",title="Перед отливом")["scene"]["id"]
        self.save(end,pov="Ирина",status="final",story_time="Первый день, отлив",
                  text="Серебряный ключ лежал у Ирины в кармане.\n\nПакет оставался запечатанным.",
                  summary="Ключ у Ирины; печать на пакете цела.")
        target=self.action("add_scene",volume="2",chapter="1",title="По чужому берегу")["scene"]["id"]
        self.save(target,pov="Ирина",story_time="Второй день, утро",beats="Видит Тихона. Решает не вскрывать пакет при нём.")
        future=self.action("add_scene",volume="3",chapter="1",title="Третья переправа")["scene"]["id"]
        self.save(future,story_time="Десятый день, ночь",text="КОД ЗУБАСТОГО ЗЕРКАЛА",status="draft")
        self.records(
            canon=[{"id":"seal","title":"Печать на пакете","body":"Пакет остаётся запечатанным до согласия свидетеля.",
                    "status":"approved","scene_id":self.opening,"subject":"пакет","relation":"печать","object":"цела"},
                   {"id":"future-fact","title":"КАЛАНХОЭ","body":"Ирина узнает пароль КАЛАНХОЭ позднее.","status":"approved","scene_id":future},
                   {"id":"rumor","title":"ЧЕРНОВИК ЧУЖОГО","body":"Пакет всегда открыт.","status":"draft"}],
            knowledge=[{"id":"who-key","character":"Ирина","fact":"Знает, что ключ серебряный.","scene_id":self.opening},
                       {"id":"gain-today","character":"Тихон","fact":"Узнаёт местоположение пристани.","scene_id":target},
                       {"id":"late-knowledge","character":"Тихон","fact":"Будущий пароль КАЛАНХОЭ.","scene_id":future}],
            relationships=[{"id":"debt","from":"Ирина","to":"Тихон","relation":"Обещала ему не читать пакет в пути.","scene_id":self.opening},
                           {"id":"later-rel","from":"Тихон","to":"Ирина","relation":"БУДУЩИЙ ПРЕДАТЕЛЬ","scene_id":future}],
            timeline=[{"id":"tide","title":"Утренний прилив","date":"Второй день, утро","body":"Отлив прошлого тома уже закончился.","scene_id":target,"status":"approved"},
                      {"id":"later-time","title":"Будущее","body":"СЕКРЕТ ВЕЧЕРНЕЙ КАРТЫ","scene_id":future,"status":"approved"}],
            threads=[{"id":"promise","title":"Вернуть запись","body":"Ирина обещала вернуть запись владельцу.","setup":"За ней наблюдают.",
                      "scene_id":self.opening,"due_scene_id":end,"payoff":"НЕ ПОКАЗЫВАТЬ БУДУЩУЮ ВЫПЛАТУ","payoff_scene_id":future,"status":"open"}],
            glossary=[{"id":"name","term":"Пакет Прилива","definition":"Пишется с прописной буквы в письмах перевозчиков."}],
            style_profile="Короткие фразы. Близкая перспектива Ирины. У Тихона длинные уклончивые реплики.")
        return end,target,future

    def test_cross_volume_sources_use_body_summary_and_author_state_without_spoilers(self):
        end,target,future=self.setup_books()
        d=dict(scene_id=target,role="writer",task="Ирина встречает Тихона; сохранить серебряный ключ и печать.")
        ctx=self.action("preview_context",**d)
        report=ctx["memory_report"]
        self.assertEqual({"previous_scene_id":end,"prior_volume_scene_id":end},report["handoff"])
        for term in ("Серебряный ключ лежал","печать на пакете цела","Обещала ему не читать","First revealed during this scene",
                     "Утренний прилив","Ирина обещала вернуть запись","Пакет Прилива","Близкая перспектива Ирины"):
            with self.subTest(term=term):self.assertIn(term,ctx["user"])
        for future_detail in ("КАЛАНХОЭ","КОД ЗУБАСТОГО ЗЕРКАЛА","БУДУЩИЙ ПРЕДАТЕЛЬ","СЕКРЕТ ВЕЧЕРНЕЙ КАРТЫ",
                              "НЕ ПОКАЗЫВАТЬ БУДУЩУЮ ВЫПЛАТУ","ЧЕРНОВИК ЧУЖОГО"):
            self.assertNotIn(future_detail,ctx["user"])
        codes={w["code"] for w in report["warnings"]}
        self.assertTrue({"future_anchor_withheld","thread_overdue","reveal_in_target"}<=codes)
        self.assertTrue({"canon","previous","handoff","relationship"}<=report["coverage"].keys())
        cur=next(x for x in ctx["items"] if x["id"]=="previous:"+end)
        self.assertEqual(("1",end,"final"),(cur["source"]["volume"],cur["source"]["scene_id"],cur["source"]["status"]))
        self.assertEqual(ctx["context_hash"],self.action("preview_context",**d)["context_hash"])
        with self.assertRaisesRegex(ValueError,"story boundary"):
            self.action("preview_context",**d,pinned=["canon:future-fact"])

    def test_mocked_sequential_drafts_use_exact_inspected_context_without_approving(self):
        end,target,future=self.setup_books()
        provider=self.local()
        checks=[]
        def fixture(p,ctx,confirmed,**kwargs):
            wording=ctx["user"]
            self.assertIn("Пакет остаётся запечатанным",wording)
            self.assertIn("First revealed during this scene",wording)
            self.assertIn("Короткие фразы",wording)
            self.assertNotIn("КАЛАНХОЭ",wording)
            checks.append(ctx["context_hash"])
            return "Ирина не тронула печать. Серебряный ключ упирался ей в ладонь. Она назвала Тихону пристань и только потом убрала пакет."
        with patch("core.providers.generate",side_effect=fixture):
            d={"scene_id":target,"role":"writer","provider_id":provider,"task":"Дай сцену встречи."}
            ctx=self.action("preview_context",**d)
            q=self.action("generate",**d,context_hash=ctx["context_hash"])["proposal"]
        self.assertEqual([ctx["context_hash"]],checks)
        self.assertEqual("",self.scene(target)["text"])
        self.assertEqual("pending",q["status"])
        self.assertTrue(q["memory_receipt"]["sources"])
        self.action("apply_proposal",proposal_id=q["id"])
        self.assertIn("не тронула печать",self.scene(target)["text"])
        following=self.action("add_scene",title="Закрытая пристань",volume="2",chapter="1")["scene"]["id"]
        nxt=self.action("preview_context",scene_id=following,role="writer",task="Сохранить прежнее решение.")
        self.assertIn("не тронула печать",nxt["user"])

    def test_stale_summary_is_withheld_but_author_approved_fact_keeps_provenance(self):
        end,target,_=self.setup_books()
        provider=self.local()
        audit={"macro":"Подтвердилась ПОЛОСА ЛЬДА.","meso":"ПОЛОСА ЛЬДА наступила перед отливом.",
               "facts":[{"title":"Ключ у Ирины","body":"Ключ всё ещё у Ирины.","kind":"fact",
                         "subject":"ключ","relation":"держатель","object":"Ирина","evidence":"Серебряный ключ лежал у Ирины в кармане."},
                        {"title":"Отсутствующее свидетельство","body":"Это ещё гипотеза.","kind":"fact",
                         "evidence":"Фразы нет ни в одном источнике."}]}
        import json
        with patch("core.providers.generate",return_value=json.dumps(audit,ensure_ascii=False)):
            q=self.action("generate",scene_id=end,role="continuity",provider_id=provider,task="Проверь положение ключа.")["proposal"]
        self.assertEqual(["quote_in_preview","quote_not_in_preview"],[f["evidence_status"] for f in q["facts"]])
        accepted=[i["index"] for i in q["changes"] if i["type"] in {"macro","meso"} or i.get("fact",{}).get("title")=="Ключ у Ирины"]
        self.action("apply_proposal",proposal_id=q["id"],selected=accepted)
        before=self.action("preview_context",scene_id=target,role="writer")
        self.assertIn("ПОЛОСА ЛЬДА",before["user"])
        self.assertIn("Ключ всё ещё у Ирины.",before["user"])
        scene_path=st.project_dir(self.pid)/"scenes"/(end+".md")
        scene_path.write_text("Автор потом переписал сцену. Исчезла прежняя формулировка.",encoding="utf-8")
        after=self.action("preview_context",scene_id=target,role="writer")
        self.assertNotIn("ПОЛОСА ЛЬДА",after["user"])
        self.assertIn("Ключ всё ещё у Ирины.",after["user"])
        self.assertIn("fact remains author-approved",after["user"])
        self.assertTrue({"stale_summary_withheld","approved_fact_source_changed"}<={w["code"] for w in after["memory_report"]["warnings"]})

    def test_novel_sized_canon_shortlist_reports_omissions_and_pin_is_exact(self):
        self.records(canon=[{"id":"fact-"+str(i),"title":"World record "+str(i),"body":"A unique field note "+str(i)+". "+("distant ordinary history. "*75),
            "status":"approved"} for i in range(260)])
        ctx=self.action("preview_context",scene_id=self.opening,role="writer",task="Work on the opening.")
        row=ctx["memory_report"]["coverage"]["canon"]
        self.assertEqual(260,row["available"]);self.assertLessEqual(row["visible"],80)
        self.assertLess(row["included"],row["available"])
        self.assertIn("catalog_not_shortlisted",{w["code"] for w in ctx["memory_report"]["warnings"]})
        pinned=self.action("preview_context",scene_id=self.opening,role="writer",task="Work on the opening.",pinned=["canon:fact-259"])
        self.assertTrue(next(x for x in pinned["items"] if x["id"]=="canon:fact-259")["included"])
        self.assertNotEqual(ctx["context_hash"],pinned["context_hash"])

    def test_long_continuation_keeps_exact_prefix_and_cannot_rewrite_from_truncated_context(self):
        long="УНИКАЛЬНОЕ НАЧАЛО, КОТОРОЕ НЕ УХОДИТ МОДЕЛИ.\n\n"+("У лодки была тихая вода. "*6200)+"\n\nПЕЧАТЬ ЦЕЛА.\n \n\n"
        self.save(self.opening,text=long,status="draft")
        full=self.action("preview_context",scene_id=self.opening,role="editor",max_tokens=350)
        self.assertFalse(full["fits"])
        self.assertIn("mandatory_context_too_large",{w["code"] for w in full["memory_report"]["warnings"]})
        hidden=self.action("preview_context",scene_id=self.opening,role="editor",excluded=["scene:"+self.opening])
        self.assertFalse(hidden["fits"])
        self.assertIn("whole_scene_requires_visible_manuscript",hidden["notices"])
        with patch("core.providers.generate",side_effect=AssertionError("editing with missing source")):
            with self.assertRaises(errors.SceneConflict):
                self.action("generate",scene_id=self.opening,role="editor",excluded=["scene:"+self.opening],provider_id=self.local())
        d={"scene_id":self.opening,"role":"writer","mode":"continue","task":"Продолжи после последней реплики.","provider_id":self.local()}
        ctx=self.action("preview_context",**d)
        self.assertTrue(ctx["fits"]);self.assertIn("ПЕЧАТЬ ЦЕЛА",ctx["user"]);self.assertNotIn("УНИКАЛЬНОЕ НАЧАЛО",ctx["user"])
        self.assertIn("continuation_uses_exact_tail",ctx["notices"])
        with patch("core.providers.generate",return_value="— Я обещала, — сказала Ирина."):
            q=self.action("generate",**d,context_hash=ctx["context_hash"])["proposal"]
        self.assertTrue(q["after"].startswith(long))
        self.assertEqual(long,self.scene(self.opening)["text"])
        self.action("apply_proposal",proposal_id=q["id"])
        self.assertTrue(self.scene(self.opening)["text"].startswith(long))

    def test_later_scene_edit_does_not_invalidate_earlier_draft_but_earlier_state_does(self):
        end,target,future=self.setup_books()
        d={"scene_id":target,"role":"writer","task":"Продолжить путь."}
        q=self.action("generate",**d)["proposal"]
        self.save(future,text="Будущая сцена изменилась.")
        p=self.action("apply_proposal",proposal_id=q["id"])["project"]
        self.assertIn(p["proposals"][-1]["status"],{"accepted","partial"})
        q=self.action("generate",**d)["proposal"]
        self.records(relationships=[{"id":"debt","from":"Ирина","to":"Тихон","relation":"Больше не доверяет ему.","scene_id":self.opening}])
        with self.assertRaisesRegex(ValueError,"conflict"):
            self.action("apply_proposal",proposal_id=q["id"])

    def test_stale_context_after_external_prior_text_change_never_calls_model(self):
        end,target,_=self.setup_books()
        d={"scene_id":target,"role":"writer","provider_id":self.local(),"task":"Не менять исходное состояние."}
        c=self.action("preview_context",**d)
        (st.project_dir(self.pid)/"scenes"/(end+".md")).write_text("Актуальный текст с новым исходом.",encoding="utf-8")
        with patch("core.providers.generate",side_effect=AssertionError("stale send")):
            with self.assertRaises(errors.ContextChanged):
                self.action("generate",**d,context_hash=c["context_hash"])

    def test_only_accepted_scoped_beats_are_handed_to_writer_and_notes_are_explicit(self):
        _,target,future=self.setup_books()
        self.records(notes="ЛИЧНАЯ ГЛОБАЛЬНАЯ ЗАМЕТКА Спойлер развязки.")
        provider=self.local()
        response="Согласованный ход: Ирина оставляет печать нетронутой.\n\nНЕПРИНЯТЫЙ ВАРИАНТ: сжечь письмо."
        with patch("core.providers.generate",return_value=response):
            q=self.action("generate",scene_id=target,role="screenwriter",provider_id=provider,task="Выбор для Ирины.")["proposal"]
        self.assertNotIn("Согласованный ход",self.action("preview_context",scene_id=target,role="writer")["user"])
        self.action("apply_proposal",proposal_id=q["id"],selected=[0])
        with patch("core.providers.generate",return_value="БУДУЩЕЕ РАСКРЫТИЕ только для будущей главы."):
            later=self.action("generate",scene_id=future,role="screenwriter",provider_id=provider,task="Далёкий план.")["proposal"]
        self.action("apply_proposal",proposal_id=later["id"])
        writer=self.action("preview_context",scene_id=target,role="writer")
        self.assertIn("Согласованный ход",writer["user"])
        for untouched in ("ЛИЧНАЯ ГЛОБАЛЬНАЯ ЗАМЕТКА","НЕПРИНЯТЫЙ ВАРИАНТ","БУДУЩЕЕ РАСКРЫТИЕ"):
            self.assertNotIn(untouched,writer["user"])
        self.assertIn("global_notes_require_pin",{w["code"] for w in writer["memory_report"]["warnings"]})
        full=self.action("preview_context",scene_id=target,role="writer",pinned=["notes"])
        self.assertIn("ЛИЧНАЯ ГЛОБАЛЬНАЯ ЗАМЕТКА",full["user"])

    def test_repeated_earlier_sentence_pair_is_flagged_but_remains_for_author_judgment(self):
        old="Mira held the brass key. The envelope's wax seal was intact; the letter was still sealed."
        self.save(self.opening,text=old,status="final")
        following=self.action("add_scene",volume="2",chapter="1",title="The dawn promise")["scene"]["id"]
        with patch("core.providers.generate",return_value=old+" She hesitated because of the dawn promise."):
            q=self.action("generate",scene_id=following,role="writer",provider_id=self.local(),language="en",task="Continue in the second volume.")["proposal"]
        warning=q["quality_warnings"][0]
        self.assertEqual("repeats_earlier_sentence_pair",warning["code"])
        self.assertEqual([self.opening],warning["scene_ids"])
        self.assertEqual("",self.scene(following)["text"])
        self.assertEqual("pending",q["status"])
        self.action("apply_proposal",proposal_id=q["id"])
        self.assertTrue(self.scene(following)["text"].endswith("dawn promise."))

    def test_skill_presets_localize_defaults_do_not_override_author_disablement(self):
        first=self.action("list_skills")
        mystery=next(x for x in first["skills"] if x["id"]=="clue-fairness")
        self.assertFalse(mystery["enabled"])
        self.assertTrue(mystery["description_en"] and mystery["description_ru"] and mystery["body_ru"])
        self.action("apply_skill_preset",preset_id="mystery")
        self.assertTrue(next(x for x in self.action("list_skills")["skills"] if x["id"]=="clue-fairness")["enabled_by_preset"])
        self.action("save_skill",skill={**mystery,"enabled":False},expected_content_hash=mystery["content_hash"])
        override=next(x for x in self.action("list_skills")["skills"] if x["id"]=="clue-fairness")
        self.assertFalse(override["enabled"]);self.assertEqual("project",override["origin"])
        self.action("save_skill",skill={**override,"body":"Авторская инструкция.", "enabled":True},expected_content_hash=override["content_hash"])
        with self.assertRaises(errors.SceneConflict):
            self.action("save_skill",skill=override,expected_content_hash=override["content_hash"])
        ru=self.action("preview_context",scene_id=self.opening,role="writer",language="ru")
        en=self.action("preview_context",scene_id=self.opening,role="writer",language="en")
        self.assertIn("Пусть давление",ru["user"]);self.assertNotIn("Пусть давление",en["user"])

if __name__=="__main__":
    unittest.main()

