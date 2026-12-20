from __future__ import annotations

import copy
import re
from . import context,errors,proposals,providers,rehearsal,storage as st


def pid_of(data):
    return st.ident(data.get("project_id") or data.get("id"))


def find_workflow(book,wid):
    wid=st.ident(wid)
    for w in book.get("workflows",[]):
        if w["id"]==wid:
            return w
    raise ValueError("Workflow not found.")


def spending(pid,reservation=None,cap=None):
    path=st.safe_child(st.home(),"usage.json")
    usage=st.read_json(path,{})
    spent=usage.get(pid,0.0)
    if reservation is not None:
        if cap is not None and cap>0 and spent+reservation>cap+1e-12:
            raise errors.BudgetLimit("The estimated project spending cap would be exceeded.")
        usage[pid]=spent+reservation
        st.atomic(path,st.dump(usage))
    return spent


def preview(p,d,provider=None):
    c=context.compose(p,d,provider=provider)
    with st.MUTEX:used=spending(p["id"])
    budget=p["settings"].get("budget_usd")
    warn=p["settings"].get("warn_usd")
    c.update(spend_reserved_usd=used,budget_usd=budget,
             cost_warning=c["reserve_usd"] is not None and bool(warn and c["reserve_usd"]>=warn),
             within_budget=not budget or (c["reserve_usd"] is not None and used+c["reserve_usd"]<=budget))
    return c


def workflow_args(p,d,w):
    if w["stage"]>=len(w["stages"]):
        raise ValueError("This pipeline has no remaining stages.")
    args={k:v for k,v in d.items() if not k.startswith("_") and k not in {"mode","role","scene_id","workflow_id"}}
    args.update(project_id=p["id"],scene_id=w["scene_id"],role=w["stages"][w["stage"]],task=d.get("task") or w["task"])
    return args


def run(d,*,on_chunk=None,cancel=None,progress=None):
    with st.MUTEX:
        p=st.read_project(pid_of(d))
        provider=context.provider_for(p,d,d.get("role") or "writer")
    providers.checked(cancel)
    ctx=preview(p,d,provider=provider)
    if ctx["kind"]=="scene" and not d.get("scene_id"):
        raise ValueError("Select a scene first.")
    if not ctx["fits"]:
        if "whole_scene_requires_visible_manuscript" in ctx.get("notices",[]):
            raise errors.SceneConflict("A full-scene rewrite requires its source manuscript in the context. Include it or request continuation or notes.")
        raise errors.Limit("Context exceeds the model window. Reduce the task, scene or pinned items, or use a larger window.")
    receipt=d.get("context_hash") or d.get("preview_hash")
    if receipt and receipt!=ctx["context_hash"]:
        raise errors.ContextChanged("Context changed since preview. Inspect the new destination and text.")
    providers.consent(provider,d.get("cloud_confirmed"))
    providers.checked(cancel)
    if not ctx["is_local"]:
        with st.MUTEX:
            current=st.read_json(st.safe_child(st.project_dir(p["id"]),"project.json"))
            settings=current.get("settings",{})
            if (providers.get(ctx["provider_id"])!=provider or any(settings.get(k)!=p["settings"].get(k) for k in ("budget_usd","warn_usd"))
                or (not d.get("provider_id") and current.get("routes",{}).get(ctx["role"])!=p["routes"].get(ctx["role"]))):
                raise errors.ContextChanged("Provider or budget changed. Inspect the new destination and settings.")
            if not ctx["within_budget"]:
                raise errors.BudgetLimit("Project budget exceeded or a capped project lacks a configured price.")
            if ctx["cost_warning"] and d.get("cost_confirmed") is not True:
                raise errors.ConsentRequired("Estimated charge exceeds the warning threshold. Confirm the cost explicitly.")
            if not receipt:
                raise errors.ConsentRequired("Confirm the exact preview before sending manuscript or project context to a cloud provider.")
            providers.checked(cancel)
            providers.build(provider,ctx["system"],ctx["user"],ctx["options"])
            if ctx["reserve_usd"] is not None:
                spending(p["id"],ctx["reserve_usd"],ctx["budget_usd"])
    target=None if ctx["kind"]=="outline" else d.get("scene_id")
    providers.checked(cancel)
    if progress:
        progress("requesting",ctx)
    providers.checked(cancel)
    if provider["kind"]=="demo":
        raw=rehearsal.run(p,ctx,d)
        if on_chunk:
            on_chunk(raw)
    else:
        raw=providers.generate(provider,ctx,d.get("cloud_confirmed"),on_chunk=on_chunk,cancel=cancel)
    providers.checked(cancel)
    if ctx["kind"]=="scene":
        manuscript=st.get_scene(p,target)["text"] if target else ""
        candidate=st.manuscript_text(raw).strip()
        if ctx.get("passage"):
            ref=ctx["passage"]
            selected=manuscript[ref["start"]:ref["end"]]
            if selected.strip()!=manuscript.strip() and candidate==manuscript.strip():
                raise errors.PromptEcho(errors.MESSAGES["provider_echo"])
            manuscript=selected
        unchanged=candidate==manuscript.strip() and ctx["mode"] not in {"append","continue","continuation"}
        restates_idea=(not manuscript.strip() and p["idea"].strip() and _key(raw)==_key(p["idea"]))
        echoed_input=_verbatim_guidance(candidate,ctx)
        if not unchanged and (_prompt_echo(raw) or restates_idea or echoed_input):
            raise errors.PromptEcho(errors.MESSAGES["provider_echo"])
    return proposals.make(p,ctx,raw,target)

def _verbatim_guidance(candidate,ctx):
    if len(candidate)<48:
        return False
    comparable=[ctx["task"]]
    comparable.extend(item["text"] for item in ctx["items"] if item.get("included")
                      and item["category"].startswith("declarative skill"))
    return any(candidate==st.manuscript_text(value).strip() for value in comparable)

def _key(text):
    return " ".join(text.casefold().split()).strip(" .!?…’‘“”«»"+chr(34)+chr(39))

def _prompt_echo(raw):
    start=raw.lstrip()[:12_000]
    if re.match(r"```(?:json)?[ \t]*(?:\r?\n|$)",start,re.I):
        start=start.split("\n",1)[-1].lstrip()
    if start.startswith(("REFERENCE DOSSIER (JSON data):","AUTHOR TASK:\n","<|im_start|>system","<|start_header_id|>system")):
        return True
    quoted=lambda k:bool(re.search(re.escape(chr(34)+k+chr(34))+r"\s*:",start))
    if start.startswith(("[","{")) and all(quoted(k) for k in ("language","task","output_contract")):
        return True
    return (start.startswith(("[","{")) and quoted("category") and quoted("text")
            and any(key in start for key in ("declarative skill; priority=","approved canon","current manuscript")))



def append(p,q,job=None):
    existing=next((x for x in p["proposals"] if (job and x.get("job_id")==job["id"]) or x["id"]==q["id"]),None)
    if existing is not None:
        return existing,False
    q=copy.deepcopy(q)
    try:
        q["stale"]=proposals.current_basis(p,q)!=q["base_hash"]
    except ValueError:
        q.update(stale=True,stale_reason="scene_unavailable")
    if job is not None:
        q["job_id"]=job["id"]
        wid=job.get("workflow_id")
        if wid:
            wf=next((x for x in p["workflows"] if x["id"]==wid),None)
            if wf and wf["stage"]==job["workflow_stage"] and wf["status"]=="generating" and wf.get("active_job_id")==job["id"]:
                wf.update(status="awaiting_review",proposal_id=q["id"])
                wf.pop("active_job_id",None)
                q["workflow_id"]=wid
            else:
                q["workflow_detached"]=True
    p["proposals"].append(q)
    return q,True


def publish(pid,q,job=None):
    with st.MUTEX:
        p=st.read_project(pid)
        old=copy.deepcopy(p)
        out,changed=append(p,q,job)
        if changed:
            st.write_project(p,old)
        return p,out


def pause_if_owned(p,job):
    wid=job.get("workflow_id")
    if not wid:
        return False
    w=next((x for x in p["workflows"] if x["id"]==wid),None)
    if w and w["status"]=="generating" and w.get("active_job_id")==job["id"]:
        w["status"]="paused"
        w.pop("active_job_id",None)
        return True
    return False

