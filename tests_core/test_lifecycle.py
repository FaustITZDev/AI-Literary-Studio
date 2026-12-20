from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch

from core import errors,generation,jobs,providers,storage as st
from core.api import handle,has_active_jobs

ROOT=Path(__file__).resolve().parents[1]
TIMEOUT=4


class HeldConnection(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests+=1
        if getattr(self.server, "partial", False):
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            self.wfile.write(b'data: {"choices":[')
            self.wfile.flush()
            self.server.began.set()
            self.server.release.wait(8)
            return
        self.server.began.set()
        self.server.release.wait(8)
        out=json.dumps({"choices":[{"message":{"content":"An eventual reply."},"finish_reason":"stop"}]}).encode()
        with contextlib.suppress(OSError):
            self.send_response(200);self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,{"AI_LITERARY_STUDIO_HOME":tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.p=handle("create_project",{"title":"The false acknowledgement","idea":"The ferry waits.","language":"en"})["project"]
        self.pid=self.p["id"];self.sid=self.p["scenes"][0]["id"]
        self.base=st.project_dir(self.pid)

    def call(self,action,**d):
        return handle(action,{"project_id":self.pid,**d})

    def read(self):
        return self.call("open_project")["project"]

    def current(self):
        return next(x for x in self.read()["scenes"] if x["id"]==self.sid)

    def local(self,url="http://127.0.0.1:1234/v1"):
        return handle("save_provider",{"provider":{"name":"Fixture","kind":"local","base_url":url,"model":"fixture"}})["provider"]["id"]

    def cloud(self):
        return handle("save_provider",{"provider":{"name":"Cloud double (no network)","kind":"custom","base_url":"https://model.example.test/v1","model":"fixture"},
             "api_key":"fixture-secret-not-a-real-key","session_only":True})["provider"]["id"]

    def input(self,pid="demo",**d):
        return {"project_id":self.pid,"scene_id":self.sid,"role":"writer","task":"Write the choice.","provider_id":pid,**d}

    def editing(self,**d):
        s=self.current()
        return {"project_id":self.pid,"scene_id":self.sid,"expected_revision":s["revision"],"base_hash":s["hash"],"title":s["title"],**d}

    def await_state(self,jid,targets=("done",)):
        deadline=time.monotonic()+TIMEOUT
        while time.monotonic()<deadline:
            j=handle("get_job",{"job_id":jid})["job"]
            if j["state"] not in jobs.ACTIVE:
                self.assertIn(j["state"],targets,j)
                return j
            time.sleep(.015)
        self.fail(f"Job did not reach {targets}: {j}")

    def transport(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),HeldConnection)
        server.began=threading.Event();server.release=threading.Event();server.requests=0
        threading.Thread(target=lambda:server.serve_forever(poll_interval=.03),daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        return server,"http://127.0.0.1:"+str(server.server_port)+"/v1"

    def test_duplicate_start_and_lost_queue_ack_never_call_model_twice(self):
        begin,release=threading.Event(),threading.Event()
        def fake(*_,**__):
            begin.set();release.wait(TIMEOUT)
            return "A saved suggestion."
        pid=self.local();args=self.input(pid,request_id="button-command-one")
        with patch("core.providers.generate",side_effect=fake) as provider:
            j=handle("start_job",args)["job"]
            try:
                self.assertTrue(begin.wait(TIMEOUT))
                duplicate=handle("start_job",args)["job"]
                self.assertEqual(j["id"],duplicate["id"])
                with self.assertRaises(errors.SceneConflict):
                    handle("start_job",{**args,"task":"A changed task."})
                self.assertEqual(1,provider.call_count)
            finally:release.set()
            done=self.await_state(j["id"])
            self.assertEqual(done["proposal_id"],handle("start_job",args)["job"]["proposal_id"])
            self.assertEqual(1,provider.call_count)
        self.assertEqual(1,len(self.read()["proposals"]))

    def test_real_process_killed_after_send_is_interrupted_without_replay(self):
        s,url=self.transport()
        args=json.dumps(self.input(self.local(url),request_id="real-relaunch"))
        expr=('from core.api import handle; import json,sys,time; '
              'job=handle("start_job",json.loads(sys.argv[1]))["job"]; print(job["id"],flush=True); '
              'time.sleep(30)')
        proc=subprocess.Popen([sys.executable,"-B","-c",expr,args],cwd=ROOT,text=True,stdout=subprocess.PIPE)
        try:
            self.assertTrue(s.began.wait(TIMEOUT))
            jid=proc.stdout.readline().strip()
            self.assertTrue(jid)
        finally:
            proc.terminate();proc.wait(timeout=10)
            proc.stdout.close()
        j=self.await_state(jid,("interrupted",))
        self.assertFalse(has_active_jobs())
        self.assertEqual("interrupted",j["error_code"])
        self.assertEqual(1,s.requests)
        self.assertFalse(self.read()["proposals"])
        self.assertEqual(jid,self.call("list_jobs")["jobs"][0]["id"])
        new=handle("preview_job",{"job_id":jid})
        self.assertEqual("Write the choice.",new["request"]["task"])
        self.assertNotIn("cloud_confirmed",new["request"])
        self.assertEqual(1,s.requests)

    def test_durable_answer_recovers_without_second_inference_after_disk_failure(self):
        args=self.input(self.local(),request_id="resume-a-saved-answer")
        with patch("core.providers.generate",return_value="A durable proposal.") as model:
            with patch("core.generation.publish",side_effect=OSError("temporary write failure")):
                j=handle("start_job",args)["job"]
                stopped=self.await_state(j["id"],("recoverable",))
                self.assertEqual("result_recoverable",stopped["error_code"])
                self.assertFalse(st.read_project(self.pid)["proposals"])
                self.assertTrue(jobs._path(jobs._root(),j["id"],True).is_file())
            done=handle("retry_save_job",{"job_id":j["id"]})["job"]
            self.assertEqual("done",done["state"])
            self.assertEqual(1,model.call_count)
        self.assertEqual([done["proposal_id"]],[q["id"] for q in self.read()["proposals"]])
        self.assertEqual("pending",self.read()["proposals"][0]["status"])
        self.assertFalse(jobs._path(jobs._root(),j["id"],True).exists())

    def test_crash_after_proposal_commit_does_not_duplicate_review_cards(self):
        original=jobs._record
        def fail_final(root,row,**changes):
            if changes.get("state")=="done":raise OSError("job acknowledgement lost")
            return original(root,row,**changes)
        with patch("core.jobs._record",side_effect=fail_final):
            j=handle("start_job",self.input(request_id="late-ack"))["job"]
            self.await_state(j["id"],("recoverable",))
            self.assertEqual(1,len(st.read_project(self.pid)["proposals"]))
            self.assertEqual("",st.read_project(self.pid)["scenes"][0]["text"])
        settled=handle("get_job",{"job_id":j["id"]})["job"]
        self.assertEqual("done",settled["state"])
        self.assertEqual(1,len(self.read()["proposals"]))
        self.assertEqual(settled["proposal_id"],self.read()["proposals"][0]["id"])

    def test_socket_wait_is_interruptible_without_provider_answer(self):
        s,url=self.transport()
        j=handle("start_job",self.input(self.local(url)))["job"]
        self.assertTrue(s.began.wait(TIMEOUT))
        started=time.monotonic()
        handle("cancel_job",{"job_id":j["id"]})
        j=self.await_state(j["id"],("cancelled",))
        self.assertLess(time.monotonic()-started,2.0)
        self.assertFalse(s.release.is_set())
        self.assertEqual(1,s.requests)
        self.assertFalse(self.read()["proposals"])

    def test_cancel_during_incomplete_event_even_if_shutdown_does_not_wake_reader(self):
        server,url=self.transport()
        server.partial=True
        with patch.object(providers.CancelSignal, "_abort", return_value=None):
            job=handle("start_job",self.input(self.local(url)))["job"]
            self.assertTrue(server.began.wait(TIMEOUT))
            time.sleep(.3)
            started=time.monotonic()
            handle("cancel_job",{"job_id":job["id"]})
            self.await_state(job["id"],("cancelled",))
            self.assertLess(time.monotonic()-started,2.0)
        self.assertEqual(1,server.requests)
        self.assertFalse(server.release.is_set())
        self.assertFalse(self.read()["proposals"])

    def test_delayed_headers_do_not_end_a_healthy_request(self):
        server,url=self.transport()
        timer=threading.Timer(.55,server.release.set)
        timer.start()
        try:
            result=providers.fetch(providers.get(self.local(url)),("POST","/test",{},{}),
                                   cancel=providers.CancelSignal())
            self.assertEqual(result["choices"][0]["message"]["content"],"An eventual reply.")
            self.assertEqual(server.requests,1)
        finally:
            timer.cancel()
            server.release.set()

    def test_provider_truncation_cannot_be_applied_as_a_complete_scene(self):
        original=handle("save_scene",self.editing(text="The complete, approved original.",status="final"))["scene"]
        status={"choices":[{"message":{"content":"A misleading first half."},"finish_reason":"length"}]}
        with patch("core.providers.fetch",return_value=status):
            with self.assertRaises(errors.IncompleteResponse):
                handle("generate",self.input(self.local()))
        self.assertEqual(original["text"],self.current()["text"])
        self.assertEqual("final",self.current()["status"])
        self.assertFalse(self.read()["proposals"])
        with self.assertRaises(errors.IncompleteResponse):
            providers.streamed(io.BytesIO(b'data: {"choices":[{"finish_reason":"length"}]}\n\ndata: [DONE]\n'),"local",None,None)

    def test_cloud_history_never_contains_keys_or_reusable_consent(self):
        req=self.input(self.cloud(),request_id="one-explicit-cloud-action")
        c=handle("preview_context",req)
        with patch("core.providers.generate",return_value="Cloud model simulated in memory."):
            j=handle("start_job",{**req,"context_hash":c["context_hash"],"cloud_confirmed":True,
              "cost_confirmed":True,"api_key":"do-not-keep-this-arbitrary-field"})["job"]
            done=self.await_state(j["id"])
        self.assertTrue(done["may_have_been_charged"])
        ledger=jobs._path(jobs._root(),j["id"]).read_text("utf-8")
        for field in ("fixture-secret-not-a-real-key","do-not-keep-this-arbitrary-field","cloud_confirmed","cost_confirmed",
                      "REFERENCE DOSSIER",c["context_hash"]):
            self.assertNotIn(field,ledger)
        self.assertEqual("",self.current()["text"])

    def test_async_workflow_pauses_on_cancel_and_requires_approval_to_advance(self):
        w=self.call("start_workflow",scene_id=self.sid,stages=["writer","continuity"],task="Write the promise.")["workflow"]
        s,url=self.transport()
        req={"project_id":self.pid,"workflow_id":w["id"],"provider_id":self.local(url),"request_id":"workflow-step-1"}
        j=handle("start_workflow_job",req)["job"]
        self.assertTrue(s.began.wait(TIMEOUT))
        self.assertEqual(j["id"],handle("start_workflow_job",req)["job"]["id"])
        with self.assertRaises(errors.SceneConflict):
            handle("start_workflow_job",{**req,"request_id":"accidental-step-2"})
        handle("cancel_job",{"job_id":j["id"]})
        self.await_state(j["id"],("cancelled",))
        self.assertEqual("paused",self.read()["workflows"][0]["status"])
        with patch("core.providers.generate",return_value="Ready for author review."):
            fresh=handle("preview_job",{"job_id":j["id"]})
            retry=handle("resume_job",{"job_id":j["id"],"context_hash":fresh["context_hash"],"request_id":"pipeline-explicit-retry"})["job"]
            new=self.await_state(retry["id"])
        p=self.read()
        self.assertEqual("awaiting_review",p["workflows"][0]["status"])
        self.assertEqual("",p["scenes"][0]["text"])
        self.assertEqual(0,p["workflows"][0]["stage"])
        self.call("apply_proposal",proposal_id=new["proposal_id"],request_id="accept-first-step")
        self.assertEqual(1,self.read()["workflows"][0]["stage"])
        self.assertEqual("ready",self.read()["workflows"][0]["status"])

    def test_retry_after_commit_returns_same_edit_and_summary_without_duplicate(self):
        d=self.editing(text="A finished scene.",status="final",auto_summary=True,draft_id="editor-alpha",draft_seq=1)
        self.call("stash_draft",**{k:v for k,v in d.items() if k not in {"project_id","draft_seq","auto_summary"}},seq=1)
        real=st.write_project
        def lost_reply(p,old=None):
            real(p,old)
            raise OSError("socket broke before editor acknowledgement")
        with patch("core.storage.write_project",side_effect=lost_reply):
            with self.assertRaises(OSError):
                handle("save_scene",d)
        p=self.read();revision=p["revision"]
        self.assertEqual(1,len(p["proposals"]))
        retry=handle("save_scene",d)
        self.assertTrue(retry["replayed"])
        self.assertEqual(revision,retry["project"]["revision"])
        self.assertEqual(p["proposals"][0]["id"],retry["proposal"]["id"])
        self.assertFalse(retry["project"]["recovery_drafts"])

    def test_retry_does_not_adopt_fresh_hash_after_a_second_author_edit(self):
        d=self.editing(text="First writer's text.",status="draft",draft_id="editor-a",draft_seq=1)
        handle("save_scene",d)
        handle("save_scene",self.editing(text="Another editor's newer text.",status="draft",draft_id="editor-b",draft_seq=1))
        with self.assertRaises(errors.DraftChanged):
            handle("save_scene",d)
        self.assertEqual("Another editor's newer text.",self.current()["text"])

    def test_existing_outline_acceptance_is_idempotent_for_its_confirmation_id(self):
        q=self.call("stage_outline",scenes=[{"volume":"1","chapter":"1","title":"Gate"},
                                           {"volume":"2","chapter":"1","title":"Return"}])["proposal"]
        req={"project_id":self.pid,"proposal_id":q["id"],"selected":[0],"request_id":"author-outline-acceptance"}
        first=handle("apply_proposal",req)
        repeat=handle("apply_proposal",req)
        self.assertTrue(repeat["replayed"])
        self.assertEqual(first["added_scene_ids"],repeat["added_scene_ids"])
        self.assertEqual(first["project"]["revision"],repeat["project"]["revision"])
        with self.assertRaises(errors.SceneConflict):
            handle("apply_proposal",{**req,"selected":[0,1]})
        self.assertEqual(1,len(self.read()["scenes"]))

    def test_crash_journal_preserves_new_external_text_and_app_version_separately(self):
        handle("save_scene",self.editing(text="Common base.",status="draft"))
        target=self.base/"scenes"/(self.sid+".md")
        atomic=st.atomic
        def stop_before_manifest(f,payload):
            if Path(f).name=="project.json":
                raise OSError("power lost after text but before manifest")
            return atomic(f,payload)
        d=self.editing(text="Attempted app edit.",status="draft")
        with patch("core.storage.atomic",side_effect=stop_before_manifest):
            with self.assertRaises(OSError):
                handle("save_scene",d)
        target.write_text("Newer external author version.","utf-8")
        p=self.read()
        self.assertEqual("Newer external author version.",p["scenes"][0]["text"])
        self.assertEqual(1,len(p["recovery_events"]))
        event=p["recovery_events"][0]
        self.assertEqual(["scenes/"+self.sid+".md"],event["conflicting"])
        draft=self.call("get_recovery_draft",draft_id=event["scene_drafts"][0])
        self.assertEqual("Attempted app edit.",draft["draft"]["text"])
        self.assertFalse(draft["can_replace"])
        self.assertEqual(1,len(self.read()["recovery_events"]))
        self.assertFalse((self.base/".pending.json").exists())

    def test_preexisting_version1_journal_recovery_does_not_overwrite_either_version(self):
        f=self.base/"scenes"/(self.sid+".md")
        f.write_text("Newer author text.","utf-8")
        m=st.read_json(self.base/"project.json")
        m["revision"]+=1
        st.atomic(self.base/".pending.json",st.dump({"version":1,"files":{"scenes/"+self.sid+".md":"Unapplied prior session.",
                   "project.json":st.dump(m)}}))
        p=self.read()
        self.assertEqual("Newer author text.",p["scenes"][0]["text"])
        row=p["recovery_events"][0]
        self.assertTrue(row["manifest_preserved"])
        self.assertEqual("Unapplied prior session.",self.call("get_recovery_draft",draft_id=row["scene_drafts"][0])["draft"]["text"])
        self.assertIn("project.json",self.call("get_recovery_event",recovery_id=row["id"])["files"])
        self.assertNotIn("_disk_tags",p)

    def test_slow_index_preflight_does_not_block_an_author_save(self):
        second=self.call("add_scene",title="After the ferry")["scene"]
        writing=self.editing(text="Fresh author text while search is in progress.",status="draft")
        began,release,edited=threading.Event(),threading.Event(),threading.Event()
        found=[]
        def slow(*args,**kwargs):
            began.set();release.wait(TIMEOUT)
            return {"results":[]}
        def composing():
            try:found.append(self.call("preview_context",scene_id=second["id"],role="writer",task="Find prior evidence."))
            except Exception as exc:found.append(exc)
        def writing_now():
            try:handle("save_scene",writing)
            finally:edited.set()
        with patch("core.context.search.search",side_effect=slow):
            t=threading.Thread(target=composing);t.start()
            writer=threading.Thread(target=writing_now)
            try:
                self.assertTrue(began.wait(TIMEOUT))
                writer.start()
                self.assertTrue(edited.wait(1.5),"Indexing kept the manuscript lock")
                self.assertFalse(release.is_set())
            finally:release.set()
            t.join(TIMEOUT);writer.join(TIMEOUT)
        self.assertTrue(found and isinstance(found[0],dict))
        self.assertIn("Fresh author text",self.current()["text"])

    def test_provider_echo_is_not_an_editable_proposal(self):
        sample='[]\n{"language":"English","task":"Write a scene","output_contract":"Prose"}'
        with patch("core.providers.generate",return_value=sample):
            with self.assertRaises(errors.PromptEcho):
                handle("generate",self.input(self.local()))
            j=handle("start_job",self.input(self.local()))["job"]
            self.assertEqual("provider_echo",self.await_state(j["id"],("error",))["error_code"])
        self.assertEqual("",self.current()["text"])
        self.assertFalse(self.read()["proposals"])
        self.assertFalse(generation._prompt_echo('Irina read the ledger aloud. It began: "Task: write a scene".'))

    def test_changed_cloud_budget_while_indexing_requires_a_new_exact_preview(self):
        provider=self.cloud()
        req=self.input(provider)
        current=handle("preview_context",req)
        real=generation.preview
        def changing(p,d,provider=None):
            value=real(p,d,provider=provider)
            handle("save_project",{"project":{"id":self.pid,"settings":{"budget_usd":0.1}}})
            return value
        with patch("core.generation.preview",side_effect=changing),patch("core.providers.fetch",side_effect=AssertionError("remote request was not authorized")):
            with self.assertRaises(errors.ContextChanged):
                handle("generate",{**req,"context_hash":current["context_hash"],"cloud_confirmed":True})
        self.assertFalse(self.read()["proposals"])

    def test_echo_of_an_existing_premise_cannot_be_applied_as_new_prose(self):
        with patch("core.providers.generate",return_value="The ferry waits."):
            with self.assertRaises(errors.PromptEcho):
                handle("generate",self.input(self.local()))
        self.assertFalse(self.read()["proposals"])

    def test_verbatim_skill_or_task_echo_fails_but_author_repetition_is_preserved(self):
        req=self.input(self.local(),task="Tell the opening in one new paragraph. Reveal the marker by a visible action.")
        c=handle("preview_context",req)
        skill=next(x["text"] for x in c["items"] if x["id"]=="skill:scene-turn" and x["included"])
        for echo in (skill,req["task"]):
            with patch("core.providers.generate",return_value=echo),self.assertRaises(errors.PromptEcho):
                handle("generate",req)
        genuine=skill.split(". ",1)[0]+". Irina hid the envelope below the brim of the kettle."
        with patch("core.providers.generate",return_value=genuine):
            self.assertEqual(genuine,handle("generate",req)["proposal"]["text"])
        self.assertEqual("",self.current()["text"])
        handle("save_scene",self.editing(text=skill,status="draft"))
        with patch("core.providers.generate",return_value=skill):
            same=handle("generate",req)["proposal"]
        self.assertEqual([],same["changes"])
        self.assertEqual(skill,self.current()["text"])
        with patch("core.providers.generate",return_value="No."):
            short=handle("generate",{**req,"task":"No.","mode":"continue"})["proposal"]
        self.assertTrue(short["after"].endswith("No."))

    def test_writing_appearance_merges_only_known_values(self):
        handle("save_preferences",{"appearance":{"theme":"ink","font_size":22}})
        handle("save_preferences",{"appearance":{"inspector":"proof"}})
        self.assertEqual({"theme":"ink","font_size":22,"inspector":"proof"},handle("bootstrap",{})["preferences"]["appearance"])
        with self.assertRaises(ValueError):
            handle("save_preferences",{"appearance":{"theme":"invisible"}})

if __name__=="__main__":
    unittest.main()

