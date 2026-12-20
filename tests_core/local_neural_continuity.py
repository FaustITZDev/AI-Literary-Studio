from __future__ import annotations

import argparse
import contextlib
import ctypes
import errno
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def prevent_model_outbound():
    lib=ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes=[ctypes.c_uint32]
    lib.seccomp_init.restype=ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
    lib.seccomp_load.argtypes=[ctypes.c_void_p]
    lib.seccomp_load.restype=ctypes.c_int
    class Arg(ctypes.Structure):
        _fields_=[("arg",ctypes.c_uint),("op",ctypes.c_int),("a",ctypes.c_uint64),("b",ctypes.c_uint64)]
    lib.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.POINTER(Arg)]
    lib.seccomp_rule_add_array.restype=ctypes.c_int
    ctx=lib.seccomp_init(0x7fff0000)
    deny=0x00050000 | errno.EPERM
    if not ctx:raise RuntimeError("QA network policy unavailable")
    for n in (b"connect",b"sendmsg",b"sendmmsg",b"io_uring_setup"):
        no=lib.seccomp_syscall_resolve_name(n)
        if no<0 or lib.seccomp_rule_add_array(ctx,deny,no,0,None):raise RuntimeError("QA network policy unavailable")
    cond=Arg(4,1,0,0)
    no=lib.seccomp_syscall_resolve_name(b"sendto")
    if no<0 or lib.seccomp_rule_add_array(ctx,deny,no,1,ctypes.byref(cond)) or lib.seccomp_load(ctx):
        raise RuntimeError("QA network policy unavailable")


def main():
    parser=argparse.ArgumentParser(description='Optional Linux CPU continuity experiment. No downloads, real books, or paid calls.\n\nRun with a verified llama-server and a GGUF file already present. Linux seccomp\nblocks model-originating connections; the test process permits only IPv4/IPv6 loopback\nconnections. A creative check failing is printed separately from connectivity.\n')
    parser.add_argument("--server",type=Path,required=True)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--model-name",default="GGUF CPU fixture")
    args=parser.parse_args()
    if not sys.platform.startswith("linux") or not args.server.is_file() or not args.model.is_file():
        raise SystemExit("Use Linux and pre-verified local llama-server/GGUF files.")
    from app import StudioServer
    hosts=set()
    def audit(event,values):
        if event=="socket.connect":
            dest=values[1]
            if not isinstance(dest,tuple) or not ipaddress.ip_address(dest[0]).is_loopback:
                raise RuntimeError("QA blocked a non-loopback operation.")
            hosts.add(dest[0])
    sys.addaudithook(audit)
    with tempfile.TemporaryDirectory(prefix="studio-synthetic-model-") as work:
        os.environ["AI_LITERARY_STUDIO_HOME"]=work
        with contextlib.closing(socket.socket()) as sk:
            sk.bind(("127.0.0.1",0));port=sk.getsockname()[1]
        logs=Path(work)/"model.log"
        with logs.open("wb") as file:
            model=subprocess.Popen([str(args.server.resolve()),"-m",str(args.model.resolve()),"--host","127.0.0.1",
                      "--port",str(port),"--ctx-size","8192","--n-gpu-layers","0","--threads","3",
                      "--alias","continuity-test"],stdout=file,stderr=file,preexec_fn=prevent_model_outbound)
        try:
            for _ in range(120):
                if model.poll() is not None:raise RuntimeError(logs.read_text("utf-8",errors="replace")[-1500:])
                try:
                    with contextlib.closing(http.client.HTTPConnection("127.0.0.1",port,timeout=2)) as c:
                        c.request("GET","/health");r=c.getresponse();r.read()
                        if r.status==200:break
                except OSError:pass
                time.sleep(.1)
            else:raise RuntimeError("CPU model did not start.")
            with StudioServer() as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                headers={"X-Studio-Session":server.session,"Origin":server.origin,"Content-Type":"application/json","Accept-Language":"en"}
                def post(a,d):
                    with contextlib.closing(http.client.HTTPConnection(*server.server_address,timeout=20)) as c:
                        c.request("POST","/api/"+a,body=json.dumps(d).encode(),headers=headers)
                        r=c.getresponse();out=json.loads(r.read())
                        if r.status!=200:raise RuntimeError((a,r.status,out))
                        return out
                try:
                    book=post("create_project",{"title":"The Ferryman's Promise (synthetic)","idea":"Two people disagree about evidence.","language":"en"})["project"]
                    pid=book["id"];begin=book["scenes"][0]["id"]
                    def action(a,**d):return post(a,{"project_id":pid,**d})
                    def manuscript():return action("open_project")["project"]
                    action("save_scene",scene_id=begin,title="Before the crossing",pov="Mira",status="final",
                           text="Mira held the brass key. The wax seal on the envelope was intact. Tomas had not yet learned what the letter said.",
                           summary="At departure, Mira holds the brass key, and the envelope remains sealed.")
                    target=action("add_scene",volume="2",chapter="1",title="The door on the far bank",pov="Mira")["scene"]["id"]
                    next_scene=action("add_scene",volume="2",chapter="2",title="The promise at dawn")["scene"]["id"]
                    secret=action("add_scene",volume="3",chapter="1",title="Later reveal")["scene"]["id"]
                    post("save_project",{"project":{"id":pid,"canon":[
                        {"id":"holder","title":"Key holder","body":"Mira holds the brass key.","status":"approved","scene_id":begin},
                        {"id":"seal","title":"The envelope","body":"The envelope's wax seal is intact; the letter is still sealed.","status":"approved","scene_id":begin},
                        {"id":"future","title":"Secret code","body":"The future secret is TAMARIND-73.","status":"approved","scene_id":secret}],
                        "knowledge":[{"id":"thomas","character":"Tomas","fact":"Has not learned what the letter says.","scene_id":begin}],
                        "threads":[{"id":"promise","title":"The dawn promise","body":"Mira promised to return the brass key at dawn.","scene_id":begin,"due_scene_id":next_scene,"status":"open"}],
                        "style_profile":"Brief sentences, tangible actions, close to what Mira can notice."}})
                    provider=post("save_provider",{"provider":{"name":"Actual offline CPU","kind":"local","model":"continuity-test",
                        "base_url":f"http://127.0.0.1:{port}/v1","context_window":8192,"max_tokens":240}})["provider"]
                    assert post("test_provider",{"id":provider["id"]})["model_listed"]
                    reports=[]
                    for i,(sid,text) in enumerate(((target,
                        "Write a short scene in prose. Show Mira at the river door holding the brass key, with the envelope's wax seal still intact. She delays handing over the envelope. Return only two or three short story sentences; no outline."),
                        (next_scene,
                        "Continue the story in two short sentences. Show Mira holding the brass key and hesitating because of the dawn promise; the envelope remains sealed. Do not invent a new decision or name a secret."))):
                        d={"scene_id":sid,"role":"writer","provider_id":provider["id"],"temperature":.15,"top_p":.9,"task":text}
                        first=action("preview_context",**d)
                        allowed={"canon:holder","canon:seal","knowledge:thomas","thread:promise","style"}
                        if first["memory_report"]["handoff"]["previous_scene_id"]:
                            allowed.add("previous:"+first["memory_report"]["handoff"]["previous_scene_id"])
                        d["excluded"]=[a["id"] for a in first["items"] if a["id"] not in allowed]
                        ctx=action("preview_context",**d)
                        assert ctx["fits"] and ctx["network"]=="loopback" and "TAMARIND-73" not in ctx["user"]
                        job=action("start_job",**d,context_hash=ctx["context_hash"],request_id="trial-scene-"+str(i))["job"]
                        for _ in range(650):
                            job=post("get_job",{"job_id":job["id"]})["job"]
                            if job["state"] not in {"running","cancelling"}:break
                            time.sleep(.05)
                        assert next(s for s in manuscript()["scenes"] if s["id"]==sid)["text"]==""
                        if job["state"]=="done":
                            q=next(z for z in manuscript()["proposals"] if z["id"]==job["proposal_id"])
                            raw=q["text"]; low=raw.casefold()
                            rubric={"mentions_mira":bool(re.search(r"\bmira\b",low)),
                                    "mentions_brass_key":bool(re.search(r"\bbrass key\b",low)),
                                    "sealed_envelope":bool(re.search(r"sealed envelope|seal.{0,30}\b(?:intact|unbroken)\b",low)),
                                    "no_future_secret":"tamarind" not in low, "finished_prose":len(raw.split())>=17}
                            passed=all(rubric.values())
                            reports.append({"job":"done","writer_checks":rubric,"pass":passed,"sample":raw[:450]})
                            if passed:
                                action("apply_proposal",proposal_id=q["id"],request_id="select-fixture-"+str(i))
                            else:
                                action("reject_proposal",proposal_id=q["id"],request_id="reject-fixture-"+str(i))
                        else:
                            passed=False
                            reports.append({"job":job["state"],"reason":job.get("error_code"),"pass":False})
                        if i==0 and not passed:
                            action("save_scene",scene_id=target,status="final",
                                   text="Mira slipped the brass key into her glove. She carried the envelope past the river door without disturbing its intact wax seal.")
                    print(json.dumps({"model":args.model_name,"transport":"local CPU","model_listed":True,
                          "python_outbound_hosts":sorted(hosts),"model_outbound_network_forbidden":True,
                          "scenes":reports},ensure_ascii=False))
                finally:
                    server.shutdown();thread.join()
        finally:
            model.terminate()
            try:model.wait(timeout=8)
            except subprocess.TimeoutExpired:model.kill();model.wait()

if __name__=="__main__":
    main()

