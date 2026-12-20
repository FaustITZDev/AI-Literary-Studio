from __future__ import annotations

from dataclasses import dataclass,field
import copy
from pathlib import Path
import re
import threading
from . import context,errors,generation,providers,storage as st

LOCK=threading.RLock()
RUNNING={}
RECENT={}
ACTIVE={"running","cancelling"}
RESTARTABLE={"error","cancelled","interrupted"}
TERMINAL={"error","cancelled","interrupted","done"}
JOB_ID=re.compile(r"(?:[a-f0-9]{32}|[a-f0-9]{64})\Z")
LIMIT=2
ANSWER_LIMIT=24*1024*1024


@dataclass
class Active:
    state: dict
    signal: object = field(default_factory=providers.CancelSignal)
    finished: threading.Event = field(default_factory=threading.Event)
    partial: str = ""
    result: tuple|None = None
    exception: Exception|None = None


def _root():
    return st.safe_child(st.home(),"jobs")


def _path(root,jid,answer=False):
    if not isinstance(jid,str) or not JOB_ID.fullmatch(jid):
        raise errors.JobMissing("Job not found.")
    return st.safe_child(root,jid+(".answer.json" if answer else ".json"))


def _read(root,jid):
    path=_path(root,jid)
    try:
        if path.stat().st_size>256*1024:
            raise ValueError("Oversized generation record.")
        row=st.read_json(path)
        if not isinstance(row,dict) or row.get("format")!=1 or row.get("id")!=jid:
            raise ValueError("Invalid generation record.")
        st.ident(row["project_id"])
        return row
    except FileNotFoundError:
        raise errors.JobMissing("Job not found or expired.") from None


def _record(root,row,**changes):
    updated={**row,**changes,"updated_at":st.now()}
    st.atomic(_path(root,row["id"]),st.dump(updated))
    row.clear()
    row.update(updated)


def _records(root,pid):
    if not root.is_dir():
        return []
    out=[]
    for f in root.glob("*.json"):
        if not JOB_ID.fullmatch(f.stem):
            continue
        try:
            row=_read(root,f.stem)
            if row["project_id"]==pid:
                out.append(row)
        except (OSError,ValueError,TypeError):
            continue
    return sorted(out,key=lambda r:(r.get("created_at",""),r["id"]),reverse=True)


def _request(d):
    out={"project_id":generation.pid_of(d)}
    if d.get("mode")=="passage":
        from . import passages
        out.update(passages.request(d))
    for k in ("scene_id","provider_id","role"):
        if d.get(k):
            out[k]=st.ident(d[k])
    for key,cap in (("task",24_000),("brief",15_000),("mode",150),("language",8)):
        if key in d and d[key] is not None:
            out[key]=st.string(d[key],cap)
    if "language" in out and out["language"] not in ("ru","en"):
        raise ValueError("Unsupported book language.")
    for key,lo,hi,whole in (("temperature",0,2,False),("top_p",.01,1,False),("max_tokens",32,32768,True),("variant",0,100,True)):
        if d.get(key) is not None:
            out[key]=st.number(d[key],lo,hi,whole)
    for k in ("excluded","pinned"):
        if k not in d:
            continue
        val=d[k]
        if not isinstance(val,list) or len(val)>1200:
            raise ValueError("Invalid inspector selection.")
        out[k]=list(dict.fromkeys(st.string(x,160,True) for x in val))
    for k in ("retrieval","semantic","include_following_plan"):
        if k in d:
            if type(d[k]) is not bool:
                raise ValueError("Invalid context option.")
            out[k]=d[k]
    return out


def _execution(d,request):
    args=dict(request)
    receipt=d.get("context_hash") or d.get("preview_hash")
    if receipt is not None:
        if not isinstance(receipt,str) or not re.fullmatch(r"[a-f0-9]{64}",receipt):
            raise errors.ContextChanged("Invalid context preview. Inspect the payload again.")
        args["context_hash"]=receipt
    for k in ("cloud_confirmed","cost_confirmed"):
        if k in d:
            args[k]=d[k] is True
    return args


def _public(root,row):
    live=RUNNING.get((root,row["id"]))
    out={k:v for k,v in row.items() if k not in {"format","fingerprint","request","workflow_stage"}}
    out["partial"]=live.partial if live else RECENT.get((root,row["id"]),"")
    if live and live.partial and row["phase"]=="requesting":
        out["phase"]="receiving"
    out["restartable"]=out["state"] in RESTARTABLE
    out["can_cancel"]=bool(live and out["state"]=="running" and row["phase"] not in {"saving","done"})
    return out


def has_active():
    with LOCK:
        return bool(RUNNING)


def _answer(root,job):
    f=_path(root,job["id"],True)
    if f.stat().st_size>ANSWER_LIMIT:
        raise ValueError("Oversized saved model answer.")
    obj=st.read_json(f)
    if not isinstance(obj,dict) or obj.get("job_id")!=job["id"] or obj.get("project_id")!=job["project_id"] or not isinstance(obj.get("proposal"),dict):
        raise ValueError("Unreadable saved model answer.")
    return obj["proposal"]


def _forget_answer(root,row):
    try:
        _path(root,row["id"],True).unlink(missing_ok=True)
        st.fsync_dir(root)
    except OSError:
        pass


def _pause(row):
    with st.MUTEX:
        p=st.read_project(row["project_id"])
        old=copy.deepcopy(p)
        if generation.pause_if_owned(p,row):
            st.write_project(p,old)


def _worker(root,active,args):
    row=active.state
    key=(root,row["id"])
    try:
        def progress(phase,ctx):
            with LOCK:
                providers.checked(active.signal)
                _record(root,row,phase=phase,network=ctx["network"],provider_id=ctx["provider_id"],model=ctx["model"],
                        may_have_been_charged=ctx["network"]=="cloud")
        def chunk(text):
            with LOCK:
                if not active.signal.is_set():
                    active.partial=(active.partial+text)[-100_000:]
        q=generation.run(args,on_chunk=chunk,cancel=active.signal,progress=progress)
        with LOCK:
            providers.checked(active.signal)
            payload=st.dump({"job_id":row["id"],"project_id":row["project_id"],"proposal":q})
            if len(payload.encode("utf-8"))>ANSWER_LIMIT:
                raise ValueError("Saved model answer is too large; request a shorter scene.")
            st.atomic(_path(root,row["id"],True),payload)
            row["phase"]="saving"
            _record(root,row,phase="saving")
        p,answer=generation.publish(row["project_id"],q,row)
        with LOCK:
            _record(root,row,state="done",phase="done",proposal_id=answer["id"],error="",error_code="")
            _forget_answer(root,row)
        active.result=(p,answer)
    except Exception as exc:
        cancelled=isinstance(exc,providers.Cancelled)
        active.exception=exc
        have_answer=_path(root,row["id"],True).is_file()
        if not have_answer:
            try:_pause(row)
            except (OSError,ValueError):pass
        with LOCK:
            code,msg=errors.job_error(exc)
            state="cancelled" if cancelled else "recoverable" if have_answer else "error"
            if cancelled:
                code=msg=""
                active.partial=""
            elif have_answer:
                code="result_recoverable";msg=errors.MESSAGES[code]
            try:
                _record(root,row,state=state,phase="saving" if have_answer else "done",error_code=code,error=msg,
                        retry_after=getattr(exc,"retry_after",None))
            except OSError:
                row.update(state=state,error_code=code,error=msg)
    finally:
        with LOCK:
            if active.partial:
                RECENT[key]=active.partial
                while len(RECENT)>12:
                    RECENT.pop(next(iter(RECENT)))
            RUNNING.pop(key,None)
            active.finished.set()


def _start(d,*,workflow=False,parent=None):
    root=_root();pid=generation.pid_of(d)
    if workflow:
        wid=st.ident(d.get("workflow_id"))
    else:
        wid=None
    key=d.get("request_id")
    if key is not None:
        jid=st.digest(["studio-job-v1",pid,wid,parent["id"] if parent else None,st.ident(key)])
    else:
        jid=st.uid()
    raw_request=_request(d)
    fingerprint=st.digest([_execution(d,raw_request),wid,parent["id"] if parent else None])
    with st.MUTEX:
        p=st.read_project(pid)
        old=copy.deepcopy(p) if workflow else None
        with LOCK:
            path=_path(root,jid)
            if path.exists():
                existing=_read(root,jid)
                if existing["fingerprint"]!=fingerprint:
                    raise errors.SceneConflict("Request ID conflict. Generate a new request ID for different parameters.")
                return existing,RUNNING.get((root,jid)),p
            if len(RUNNING)>=LIMIT:
                raise errors.JobBusy("Two generation jobs are already running.")
            req=raw_request
            stage=None
            if workflow:
                w=generation.find_workflow(p,wid)
                if w["status"] not in {"ready","paused"}:
                    raise errors.SceneConflict("Review the current workflow stage before continuing.")
                if parent is not None and w["stage"]!=parent.get("workflow_stage"):
                    raise errors.SceneConflict("This workflow has advanced. Start its current stage instead.")
                stage=w["stage"]
                req=_request(generation.workflow_args(p,d,w))
            args=_execution(d,req)
            row={"format":1,"id":jid,"fingerprint":fingerprint,"project_id":pid,"request":req,"state":"running",
                 "phase":"validating","created_at":st.now(),"proposal_id":None,"scene_id":req.get("scene_id"),
                 "role":req.get("role"),"workflow_id":wid,"workflow_stage":stage,
                 "network":None,"provider_id":req.get("provider_id"),"model":None,"error":"","error_code":"",
                 "may_have_been_charged":False,"previous_job_id":parent["id"] if parent else None}
            _record(root,row)
            if workflow:
                w.update(status="generating",proposal_id=None,active_job_id=jid)
                try:st.write_project(p,old)
                except (OSError,ValueError):
                    raise
            live=Active(row)
            RUNNING[(root,jid)]=live
            worker=threading.Thread(target=_worker,args=(root,live,args),name="studio-model-job",daemon=True)
            try:worker.start()
            except Exception:
                RUNNING.pop((root,jid),None)
                raise
            return row,live,p


def start(d,*,workflow=False):
    row,live,p=_start(d,workflow=workflow)
    if live is None:
        row=reconcile(row["id"])
    with LOCK:
        return {"job":_public(_root(),row)},p


def start_and_wait(d):
    row,live,p=_start(d,workflow=True)
    if live is not None:
        live.finished.wait()
        if live.result is not None:
            return live.result
        if live.exception is not None:
            raise live.exception
    row=reconcile(row["id"])
    if row["state"]!="done":
        raise RuntimeError(errors.MESSAGES.get(row.get("error_code"),errors.MESSAGES["internal"]))
    with st.MUTEX:
        p=st.read_project(row["project_id"])
        q=next(x for x in p["proposals"] if x["id"]==row["proposal_id"])
        return p,q


def reconcile(jid):
    root=_root()
    with st.MUTEX:
        with LOCK:
            live=RUNNING.get((root,jid))
            if live:
                return live.state
            row=_read(root,jid)
            if row["state"]=="done":
                if _path(root,jid,True).exists():
                    _forget_answer(root,row)
                return row
            if row["state"] in TERMINAL and not _path(root,jid,True).exists():
                return row
        try:
            p=st.read_project(row["project_id"])
            q=next((x for x in p["proposals"] if x.get("job_id")==jid),None)
            if q is None and _path(root,jid,True).exists():
                q0=_answer(root,row)
                p,q=generation.publish(row["project_id"],q0,row)
            if q is not None:
                with LOCK:
                    _record(root,row,state="done",phase="done",proposal_id=q["id"],error_code="",error="")
                    _forget_answer(root,row)
                return row
            if row["state"] in ACTIVE:
                old=copy.deepcopy(p)
                if generation.pause_if_owned(p,row):
                    st.write_project(p,old)
                with LOCK:
                    _record(root,row,state="interrupted",phase="done",error_code="interrupted",error=errors.MESSAGES["interrupted"])
        except (OSError,ValueError,KeyError):
            if _path(root,jid,True).exists():
                row.update(state="recoverable",phase="saving",error_code="result_recoverable",error=errors.MESSAGES["result_recoverable"])
            elif row["state"] in ACTIVE:
                row.update(state="interrupted",phase="done",error_code="interrupted",error=errors.MESSAGES["interrupted"])
        return row


def reconcile_book(pid):
    root=_root()
    for row in _records(root,pid):
        if row["state"] in ACTIVE | {"recoverable"}:
            reconcile(row["id"])


def get(jid):
    row=reconcile(jid)
    with LOCK:
        return {"job":_public(_root(),row)}


def list_for(pid):
    pid=st.ident(pid)
    root=_root()
    reconcile_book(pid)
    with LOCK:
        return {"jobs":[_public(root,row) for row in _records(root,pid)[:40]]}


def cancel(jid):
    root=_root()
    with LOCK:
        live=RUNNING.get((root,jid))
        if live:
            row=live.state
            if row["phase"] not in {"saving","done"} and row["state"]=="running":
                _record(root,row,state="cancelling")
                live.signal.set()
            return {"job":_public(root,row)}
    return get(jid)


def preview_again(jid,d=None):
    row=reconcile(jid)
    p=None
    with st.MUTEX:
        p=st.read_project(row["project_id"])
        req=dict(row["request"])
        if d:
            for k in ("excluded","pinned","retrieval","semantic"):
                if k in d:
                    req[k]=d[k]
            req=_request(req)
        provider=context.provider_for(p,req,req.get("role") or "writer")
    ctx=generation.preview(p,req,provider=provider)
    with LOCK:
        return {**ctx,"context":dict(ctx),"request":req,"job":_public(_root(),row)}


def restart(jid,d):
    row=reconcile(jid)
    if row["state"] not in RESTARTABLE:
        raise ValueError("Only stopped jobs without a saved answer can restart.")
    req=dict(row["request"])
    for k in ("excluded","pinned","retrieval","semantic"):
        if k in d:
            req[k]=d[k]
    req.update(cloud_confirmed=d.get("cloud_confirmed") is True,cost_confirmed=d.get("cost_confirmed") is True)
    if d.get("context_hash") is not None:
        req["context_hash"]=d["context_hash"]
    elif req["cloud_confirmed"]:
        raise errors.ConsentRequired("Confirm a fresh preview to restart a cloud request.")
    req["request_id"]=d.get("request_id") or st.digest(["retry",jid])[:32]
    if row.get("workflow_id"):
        req["workflow_id"]=row["workflow_id"]
    result,live,_=_start(req,workflow=bool(row.get("workflow_id")),parent=row)
    if live is None:
        result=reconcile(result["id"])
    with LOCK:
        return {"job":_public(_root(),result)}

