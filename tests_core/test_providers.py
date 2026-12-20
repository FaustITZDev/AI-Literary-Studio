import io,json,os,tempfile,threading,time,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from core import providers as pv,vault
from core.api import handle

class LocalModel(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,status,data=b"",mime="application/json",extra=None):
        self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)))
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        self.server.requests.append((self.path,dict(self.headers),None))
        if self.server.mode=="redirect":self.reply(307,extra={"Location":"/not-followed"});return
        self.reply(200,json.dumps({"data":[{"id":"local-model"}],"models":[{"name":"local-model"}]}).encode())
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path,dict(self.headers),body))
        if self.server.mode=="retry" and len(self.server.requests)==1:self.reply(429,extra={"Retry-After":"0"});return
        if self.server.mode=="rate":self.reply(429,extra={"Retry-After":"40"});return
        if body.get("stream"):
            self.reply(200,b'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\ndata: {"choices":[{"delta":{"content":"reader."},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n',"text/event-stream");return
        self.reply(200,json.dumps({"choices":[{"message":{"content":"A local paragraph.\n\nSecond paragraph."}}],"message":{"content":"Ollama paragraph."}}).encode())

class Adapters(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,{"AI_LITERARY_STUDIO_HOME":self.tmp.name});env.start();self.addCleanup(env.stop)
        self.p=handle("create_project",{"title":"Manuscript A","idea":"Private seed","language":"en"})["project"]
        self.pid=self.p["id"];self.sid=self.p["scenes"][0]["id"]
    def cmd(self,action,**d):return handle(action,{"project_id":self.pid,**d})
    def add(self,kind="local",base_url="http://127.0.0.1:1234/v1",model="local-model",key="",**more):
        return handle("save_provider",{"provider":{"name":"Fixture","kind":kind,"model":model,"base_url":base_url,**more},"api_key":key,"session_only":True})["provider"]
    def server(self,mode="ok"):
        s=ThreadingHTTPServer(("127.0.0.1",0),LocalModel);s.mode=mode;s.requests=[]
        threading.Thread(target=lambda:s.serve_forever(poll_interval=.03),daemon=True).start()
        self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
        return s,"http://127.0.0.1:"+str(s.server_port)+"/v1"
    def agent_input(self,p,**extra):return {"project_id":self.pid,"scene_id":self.sid,"provider_id":p["id"],"role":"writer","task":"Write the choice.",**extra}
    def test_numeric_loopback_or_https_approved_domain(self):
        self.assertEqual("http://127.0.0.1:1234/v1",pv.endpoint("local","http://localhost:1234/v1/"))
        self.assertEqual("http://[::1]:11434",pv.endpoint("ollama","http://[::1]:11434"))
        for k,u in [("local","http://example.org/v1"),("local","http://10.0.0.2/v1"),("local","file:///tmp/x"),("custom","http://example.org/v1"),
                    ("openai","https://example.org/v1"),("anthropic","https://api.anthropic.com:9443/v1"),("gemini","https://generativelanguage.googleapis.com/v1?key=x"),
                    ("custom","https://user@example.org"),("custom","https://example.org/../../dir")]:
            with self.subTest(k=k,u=u),self.assertRaises(ValueError):pv.endpoint(k,u)
    def test_cloud_requires_exact_true_before_get_or_post(self):
        p=self.add("custom","https://model.example.test/v1","test")
        with patch("core.providers.fetch",side_effect=AssertionError("unexpected network")):
            for flag in (None,False,1,"yes"):
                with self.subTest(flag=flag),self.assertRaises(PermissionError):handle("generate",self.agent_input(p,cloud_confirmed=flag))
                with self.subTest(flag=flag),self.assertRaises(PermissionError):handle("test_provider",{"id":p["id"],"cloud_confirmed":flag})
            ctx=handle("preview_context",self.agent_input(p));self.assertIsNone(ctx["cost_usd"]);self.assertEqual("cloud",ctx["network"])
    def test_nonwindows_refuses_plaintext_fallback(self):
        if os.name=="nt":self.skipTest("non-Windows behavior")
        with self.assertRaisesRegex(RuntimeError,"DPAPI"):
            handle("save_provider",{"provider":{"kind":"openai","name":"mine","model":"author-model"},"api_key":"test-key-not-a-secret"})
        self.assertFalse(any(f.is_file() and b"test-key-not-a-secret" in f.read_bytes() for f in Path(self.tmp.name).rglob("*")))
    @unittest.skipUnless(os.name=="nt","requires a real Windows user DPAPI session")
    def test_windows_dpapi_current_user_roundtrip(self):
        p=handle("save_provider",{"provider":{"kind":"openai","name":"mine","model":"fixture"},"api_key":"windows-roundtrip-test"})["provider"]
        self.assertTrue(p["has_key"]);self.assertEqual("windows-roundtrip-test",vault.get(pv.get(p["id"])))
        self.assertNotIn(b"windows-roundtrip-test",vault.path(p).read_bytes())
        handle("delete_provider",{"id":p["id"]});self.assertFalse(vault.path(p).exists())
    def test_session_key_never_public_or_written_and_bound_to_destination(self):
        p=self.add("custom","https://first.example.test/v1","test","session-fixture-secret")
        self.assertTrue(p["has_key"]);self.assertNotIn("session-fixture-secret",json.dumps(handle("bootstrap",{})))
        self.assertEqual("session-fixture-secret",vault.get(p))
        newer=handle("save_provider",{"provider":{"id":p["id"],"base_url":"https://second.example.test/v1"}})["provider"]
        self.assertFalse(newer["has_key"]);self.assertFalse(vault.has(p))
        self.assertFalse(any(f.is_file() and b"session-fixture-secret" in f.read_bytes() for f in Path(self.tmp.name).rglob("*")))
    def test_local_openai_compatible_roundtrip_no_cloud_and_no_hidden_send(self):
        s,url=self.server();p=self.add(base_url=url)
        self.assertEqual(0,len(s.requests));ctx=handle("preview_context",self.agent_input(p));self.assertEqual(0,len(s.requests))
        probe=handle("test_provider",{"id":p["id"]});self.assertTrue(probe["model_listed"])
        self.assertEqual(("/v1/models",None),(s.requests[0][0],s.requests[0][2]))
        q=handle("generate",self.agent_input(p,context_hash=ctx["context_hash"]))["proposal"]
        self.assertEqual("pending",q["status"]);self.assertEqual("A local paragraph.\n\nSecond paragraph.",q["text"])
        req=s.requests[-1];self.assertEqual("/v1/chat/completions",req[0]);self.assertEqual(ctx["system"],req[2]["messages"][0]["content"])
        self.assertEqual(ctx["user"],req[2]["messages"][1]["content"]);self.assertNotIn("tools",req[2]);self.assertNotIn("Authorization",req[1])
        handle("apply_proposal",{"project_id":self.pid,"proposal_id":q["id"]})
    def test_discovered_model_drives_generation_and_stale_preview_is_blocked(self):
        server,url=self.server()
        key="local-fixture-key"
        found=handle("discover_models",{"kind":"local","base_url":url,"api_key":key})
        self.assertEqual(["local-model"],found["models"])
        self.assertEqual(1,len(server.requests))
        self.assertEqual("Bearer "+key,server.requests[0][1]["Authorization"])
        self.assertIsNone(server.requests[0][2])
        self.assertEqual(1,len(handle("bootstrap",{})["providers"]))
        saved=self.add(base_url=url,key=key,model=found["models"][0])
        task=self.agent_input(saved)
        preview=handle("preview_context",task)
        self.assertEqual("local-model",preview["model"])
        handle("save_provider",{"provider":{"id":saved["id"],"model":"changed"}})
        with self.assertRaises(ValueError):
            handle("generate",{**task,"context_hash":preview["context_hash"]})
        self.assertEqual(1,len(server.requests))
        handle("generate",task)
        self.assertEqual("changed",server.requests[-1][2]["model"])
        self.assertEqual("Bearer "+key,server.requests[-1][1]["Authorization"])

    def test_ollama_native_wire_contract(self):
        s,url=self.server();p=self.add("ollama",url[:-3],"local-model")
        self.assertTrue(handle("test_provider",{"id":p["id"]})["ok"]);self.assertEqual("/api/tags",s.requests[-1][0])
        q=handle("generate",self.agent_input(p))["proposal"]
        self.assertEqual("Ollama paragraph.",q["text"]);self.assertEqual("/api/chat",s.requests[-1][0]);self.assertEqual(32768,s.requests[-1][2]["options"]["num_ctx"])
    def test_redirect_is_never_followed(self):
        s,url=self.server("redirect");p=self.add(base_url=url,key="mock-on-loopback")
        with self.assertRaisesRegex(PermissionError,"redirect"):handle("test_provider",{"id":p["id"]})
        self.assertEqual(1,len(s.requests));self.assertEqual("/v1/models",s.requests[0][0])
    def test_retry_respects_short_and_long_rate_limits(self):
        s,url=self.server("retry");p=self.add(base_url=url)
        handle("generate",self.agent_input(p));self.assertEqual(2,len(s.requests));s.mode="rate"
        with self.assertRaisesRegex(RuntimeError,"retry after"):handle("generate",self.agent_input(p))
        self.assertEqual(3,len(s.requests))
    def test_budget_and_stale_preview_never_invoke_model(self):
        p=self.add("custom","https://authorized.example.test/v1","test",input_price=30,output_price=100)
        handle("save_project",{"project":{"id":self.pid,"settings":{"budget_usd":.01}}})
        with patch("core.providers.fetch",side_effect=AssertionError("must not send")):
            ctx=handle("preview_context",self.agent_input(p));self.assertGreater(ctx["reserve_usd"],ctx["cost_usd"]);self.assertFalse(ctx["within_budget"])
            with self.assertRaisesRegex(PermissionError,"budget"):handle("generate",self.agent_input(p,cloud_confirmed=True))
            handle("save_project",{"project":{"id":self.pid,"settings":{"budget_usd":100,"warn_usd":.01}}})
            with self.assertRaisesRegex(PermissionError,"warning"):handle("generate",self.agent_input(p,cloud_confirmed=True))
            self.cmd("save_scene",scene_id=self.sid,text="Changed after preview.")
            with self.assertRaisesRegex(ValueError,"changed"):handle("generate",self.agent_input(p,cloud_confirmed=True,context_hash=ctx["context_hash"]))
    def test_cloud_double_uses_receipt_without_sending_to_any_server(self):
        p=self.add("custom","https://authorized.example.test/v1","test",key="stub-auth",input_price=5,output_price=10)
        with patch("core.providers.fetch",return_value={"choices":[{"message":{"content":"Provider fixture."}}]}) as mock:
            ctx=handle("preview_context",self.agent_input(p))
            q=handle("generate",self.agent_input(p,context_hash=ctx["context_hash"],cloud_confirmed=True))["proposal"]
            self.assertEqual("Provider fixture.",q["text"]);self.assertEqual(1,mock.call_count)
            args,_=mock.call_args
            self.assertEqual(p["base_url"],args[0]["base_url"]);self.assertEqual("Bearer stub-auth",args[1][2]["Authorization"])
            self.assertEqual(ctx["user"],args[1][3]["messages"][1]["content"])
            self.assertAlmostEqual(ctx["reserve_usd"],handle("preview_context",self.agent_input(p))["spend_reserved_usd"])
    def test_adapters_encode_and_read_official_shapes(self):
        cases=[
            ("openai","/chat/completions","fixture",{"choices":[{"message":{"content":"Hi."}}]}),
            ("openrouter","/chat/completions","maker/model",{"choices":[{"message":{"content":"Hi."}}]}),
            ("deepseek","/chat/completions","fixture",{"choices":[{"message":{"content":"Hi."}}]}),
            ("anthropic","/messages","fixture",{"content":[{"type":"thinking","thinking":"hidden"},{"type":"text","text":"Hi."}]}),
            ("gemini","/models/fixture:generateContent","models/fixture",{"candidates":[{"content":{"parts":[{"thought":True,"text":"hidden"},{"text":"Hi."}]}}]}),
            ("yandex","/completion","gpt://folder/model/latest",{"result":{"alternatives":[{"message":{"text":"Hi."}}]}})]
        for kind,suffix,model,out in cases:
            with self.subTest(kind=kind):
                p=self.add(kind,pv.BY_KIND[kind]["base_url"],model,"fake-adapter-key")
                method,route,heads,payload=pv.build(p,"System","Context",{"max_tokens":55,"temperature":.5,"top_p":.9,"sampling":False})
                self.assertEqual(("POST",suffix),(method,route));self.assertIn("fake-adapter-key"," ".join(heads.values()));self.assertNotIn("fake-adapter-key",str(payload))
                self.assertEqual("Hi.",pv.clean_text(out,kind))
                if kind=="openai":self.assertEqual(55,payload["max_completion_tokens"])
                if kind=="gemini":self.assertEqual("Context",payload["contents"][0]["parts"][0]["text"])
                if kind=="anthropic":self.assertNotIn("temperature",payload)
    def test_sse_background_stream_and_missing_terminator(self):
        s,url=self.server();p=self.add(base_url=url);j=handle("start_job",self.agent_input(p))["job"]
        for _ in range(250):
            d=handle("get_job",{"job_id":j["id"]})["job"]
            if d["state"]!="running":break
            time.sleep(.007)
        self.assertEqual("done",d["state"]);self.assertEqual("Hello reader.",d["partial"]);self.assertTrue(s.requests[-1][2]["stream"])
        with self.assertRaisesRegex(ValueError,"Incomplete"):pv.streamed(io.BytesIO(b'data: {"choices":[{"delta":{"content":"half"}}]}\n'),"local",None,None)
    def test_cooperative_cancel_and_explicit_restart(self):
        p=self.add();began=threading.Event()
        def paused(provider,ctx,confirmed,*,on_chunk,cancel):
            on_chunk("Partial.");began.set();cancel.wait(1);pv.checked(cancel);return "Error."
        with patch("core.providers.generate",side_effect=paused):
            j=handle("start_job",self.agent_input(p))["job"]
            self.assertTrue(began.wait(2));handle("cancel_job",{"job_id":j["id"]})
            for _ in range(100):
                r=handle("get_job",{"job_id":j["id"]})["job"]
                if r["state"]=="cancelled":break
                time.sleep(.01)
            self.assertEqual("cancelled",r["state"]);self.assertEqual([],self.cmd("open_project")["project"]["proposals"])
        with patch("core.providers.generate",return_value="Restarted."):
            j=handle("resume_job",{"job_id":j["id"]})["job"]
            for _ in range(100):
                r=handle("get_job",{"job_id":j["id"]})["job"]
                if r["state"]=="done":break
                time.sleep(.01)
            self.assertEqual("done",r["state"])
    def test_context_limit_blocks_without_sending(self):
        p=self.add(context_window=2048,max_tokens=256)
        self.cmd("save_scene",scene_id=self.sid,text="Long mandatory manuscript. "*400,status="draft")
        with patch("core.providers.fetch",side_effect=AssertionError("must not send")):
            self.assertFalse(handle("preview_context",self.agent_input(p))["fits"])
            with self.assertRaisesRegex(ValueError,"window"):handle("generate",self.agent_input(p))

if __name__=="__main__":unittest.main()

