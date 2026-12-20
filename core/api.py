from __future__ import annotations
import copy,os
from .preferences import preferences
from . import analysis,catalog,commands,context,covers,errors,generation,jobs,planning,proposals,providers,recovery,rehearsal,roles,search,skills,storage as st

has_active_jobs=jobs.has_active
pid_of=generation.pid_of
preview=generation.preview
_find_workflow=generation.find_workflow

def scene_view(s):
    status = st.actual_status(s)
    if status != s["status"]:
        return {**s,"status":status,"recorded_status":s["status"],"approval_stale":True}
    return s

def view(p):
    v,w=skills.load(p["id"])
    by_id={s["id"]:s for s in p["scenes"]}
    rows=[]
    for q in p["proposals"]:
        if q["status"]!="pending" or not q.get("scene_id"):
            rows.append(q); continue
        target=by_id.get(q["scene_id"])
        if not target or (q.get("source_scene_revision") is not None and
                         (q["source_scene_revision"]!=target["revision"] or q.get("source_scene_hash")!=target["hash"])):
            rows.append({**q,"stale":True,"stale_reason":"scene_changed" if target else "scene_unavailable"})
        else:
            rows.append(q)
    return {**{k:v for k,v in p.items() if not k.startswith("_") and k!=commands.RECEIPTS},"scenes":[scene_view(s) for s in st.manuscript_order(p["scenes"])],"proposals":rows,
            "archived_scenes":[{k:v for k,v in x.items() if k!="text"} for x in p["archived_scenes"]],
            "readiness":planning.readiness(p),"recovery_drafts":recovery.summaries(p),
            "skills":v,"skill_warnings":w,"recovery_events":recovery.events(p),"cover":covers.public(p)}
def bootstrap():
    g,w=skills.load()
    return {"projects":[{**p,"cover":covers.public(p)} for p in st.list_projects()],"providers":providers.list_all(),"provider_presets":providers.PRESETS,"roles":roles.list_roles(),
      "skills":g,"skill_warnings":w,"skill_presets":skills.PRESETS,"presets":skills.PRESETS,"preferences":preferences(),"secure_key_storage":os.name=="nt","schema_version":1,"prompt_version":roles.ROLE_VERSION,
      "scene_statuses":list(st.SCENE_STATES),"canon_statuses":list(st.CANON_STATES)}
def commit(p,old,receipt=None,**extra):
    commands.record(p,receipt,extra)
    return {"project":view(st.write_project(p,old)),**extra}

def generate(d,*,on_chunk=None,cancel=None):
    q=generation.run(d,on_chunk=on_chunk,cancel=cancel)
    providers.checked(cancel)
    p,q=generation.publish(pid_of(d),q)
    return {"project":view(p),"proposal":q}

def advance_workflow(d):
    p,q=jobs.start_and_wait(d)
    return {"project":view(p),"proposal":q}

def _branch(d,p):
    source=st.read_snapshot(p["id"],d["snapshot_id"]) if d.get("snapshot_id") else {"project":p,"meta":st.snapshot(p,"Branch base / Основа ветки")}
    cp=copy.deepcopy(source["project"]);cp["id"]=st.uid();cp["title"]=st.string(d.get("title"),400,True)
    cp["branch"]={"parent_id":p["id"],"base_snapshot_id":source["meta"]["id"]}
    cp["created_at"]=st.now();cp["revision"]=0;cp["workflows"]=[];cp["proposals"]=[];cp.pop(commands.RECEIPTS,None)
    artwork=covers.active_asset(source["project"])
    if artwork:
        meta={k:v for k,v in artwork.items() if k!="data"}
        covers.install(cp,(artwork["data"],meta))
    st.write_project(cp)
    src=st.safe_child(st.project_dir(p["id"]),"skills")
    if src.is_dir():
        for f in src.glob("*.md"):
            if not f.is_symlink() and f.is_file():st.atomic(st.safe_child(st.project_dir(cp["id"]),"skills",f.name),st.read_text(f,260_000))
    return {"project":view(cp),"projects":st.list_projects()}
def scene_version(s):return {k:v for k,v in s.items() if k not in {"hash","revision"}}
def _compare(a,b):
    lhs={s["id"]:s for s in a["scenes"]};rhs={s["id"]:s for s in b["scenes"]};changes=[]
    for sid in dict.fromkeys([*lhs,*rhs]):
        x=lhs.get(sid,{});y=rhs.get(sid,{})
        if scene_version(x)==scene_version(y):continue
        changes.append({"scene_id":sid,"title":y.get("title") or x.get("title"),"kind":"add" if not x else "remove" if not y else "edit",
          "before":x.get("text",""),"after":y.get("text",""),"changes":proposals.diff(x.get("text",""),y.get("text",""))})
    return {"changes":changes,"canon_changed":a["canon"]!=b["canon"],"notes_changed":a["notes"]!=b["notes"]}
PROJECT_ACTIONS={"open_project","preview_context","search","rebuild_index","analyze","add_scene","save_scene","reorder_scenes","apply_proposal","reject_proposal",
 "assemble_arena","start_workflow","recover_workflow","snapshot_project","list_snapshots","compare_snapshot","restore_snapshot","branch_project","compare_branch","merge_branch","export_project",
 "stage_outline","rebase_outline","save_structure","release_check","archive_scene","unarchive_scene","get_proposal",
 "stash_draft","get_recovery_draft","discard_recovery_draft","recover_draft","get_recovery_event","save_cover","remove_cover","apply_skill_preset"}
def handle(action:str,data:dict)->dict:
    if not isinstance(action,str) or not isinstance(data,dict):raise ValueError("Invalid local request.")
    if any(str(k).startswith("_") for k in data):raise ValueError("Reserved request field.")
    d=data
    if action=="generate":return generate(d)
    if action=="start_job":
        result,_=jobs.start(d)
        return result
    if action=="start_workflow_job":
        result,p=jobs.start(d,workflow=True)
        return {**result,"project":view(p)}
    if action=="list_jobs":return jobs.list_for(pid_of(d))
    if action in {"get_job","cancel_job","resume_job","preview_job","retry_save_job"}:
        jid=d.get("job_id") or d.get("id")
        if action=="cancel_job":return jobs.cancel(jid)
        if action=="resume_job":return jobs.restart(jid,d)
        if action=="preview_job":return jobs.preview_again(jid,d)
        return jobs.get(jid)
    if action=="advance_workflow":return advance_workflow(d)
    if action=="discover_models":return catalog.discover(d)
    if action=="test_provider":
        with st.MUTEX:p=providers.get(d.get("id") or d.get("provider_id"))
        return providers.test(p,d.get("cloud_confirmed"))
    if action=="get_cover":
        pid=pid_of(d)
        with st.MUTEX:
            base=st.project_dir(pid)
            st.recover(base)
            manifest=st.read_json(st.safe_child(base,"project.json"))
            if manifest.get("id")!=pid or manifest.get("schema_version")!=1:
                raise ValueError("Unsupported or mismatched project manifest.")
        return covers.get(manifest)
    prepared_cover=covers.prepare(d) if action=="save_cover" else None
    if action in {"preview_context","memory_overview","search","rebuild_index","analyze","release_check"}:
        with st.MUTEX:
            p=st.read_project(pid_of(d))
            provider=context.provider_for(p,d,d.get("role") or "writer") if action in {"preview_context","memory_overview"} else None
        if action in {"preview_context","memory_overview"}:
            ctx=preview(p,d,provider=provider)
            if action=="memory_overview":return {"memory_report":ctx["memory_report"]}
            return {**ctx,"context":dict(ctx)}
        if action=="search":
            return search.search(p,st.string(d.get("query"),15_000),d.get("mode") or "lexical",limit=st.number(d.get("limit",20),1,100,True))
        if action=="rebuild_index":return search.rebuild(p,d.get("semantic") is True)
        if action=="release_check":
            result=planning.readiness(p,d.get("volume"));return {**result,"readiness":result}
        body=d["text"] if "text" in d else st.get_scene(p,d["scene_id"])["text"] if d.get("scene_id") else "\n\n".join(s["text"] for s in p["scenes"])
        met=analysis.analyze(st.string(body,20_000_000),p["stoplist"]);return {**met,"metrics":met}
    with st.MUTEX:
        if action=="bootstrap":return bootstrap()
        if action=="save_preferences":return {"preferences":preferences(d)}
        if action=="save_provider":return providers.save(d)
        if action=="delete_provider":return providers.delete(d.get("id") or d.get("provider_id"))
        if action=="create_project":
            opts=dict(d);opts.setdefault("language",preferences()["language"]);return {"project":view(st.create(opts))}
        if action=="save_skill":
            x=skills.save(d.get("project_id"),d["skill"],d.get("expected_content_hash"));items,w=skills.load(d.get("project_id"))
            return {"skill":x,"skills":items,"warnings":w,"presets":skills.PRESETS,**({"project":view(st.read_project(d["project_id"]))} if d.get("project_id") else {})}
        if action=="import_skill":
            x=skills.parse(st.string(d.get("text"),70_000,True),"project" if d.get("project_id") else "global")
            return handle("save_skill",{"project_id":d.get("project_id"),"skill":x})
        if action=="list_skills":
            items,w=skills.load(d.get("project_id"));return {"skills":items,"warnings":w,"presets":skills.PRESETS}
        if action=="save_project":
            x=d.get("project")
            if not isinstance(x,dict):raise ValueError("Project must be an object.")
            p=st.read_project(st.ident(x.get("id")));old=copy.deepcopy(p)
            receipt=commands.prepare(p,action,d); prior=commands.replay(p,receipt)
            if prior is not None:return {"project":view(p),**prior}
            st.check_revision(p["revision"],x.get("revision"))
            st.apply_project_fields(p,x);return commit(p,old,receipt)
        if action=="style_dna":return analysis.style_dna(st.string(d.get("text"),300_000),st.one(d.get("language","ru"),("ru","en")))
        if action not in PROJECT_ACTIONS:raise ValueError("Unknown action.")
        pid=pid_of(d)
        if action=="open_project":
            jobs.reconcile_book(pid)
        p=st.read_project(pid)
        if action=="open_project":return {"project":view(p),"roles":roles.list_roles(p)}
        if action=="get_recovery_event":return recovery.get_event(p,d.get("recovery_id"),d.get("file"))
        if action=="stash_draft":return recovery.stash(p,d)
        if action=="get_recovery_draft":return recovery.get(p,d.get("draft_id"))
        if action=="discard_recovery_draft":
            recovery.discard(p,d.get("draft_id"));return {"project":view(p)}
        if action=="get_proposal":
            q=copy.deepcopy(proposals.find(p,d.get("proposal_id")))
            if q["status"]=="pending":
                try:q["stale"]=proposals.current_basis(p,q)!=q["base_hash"]
                except ValueError:q.update(stale=True,stale_reason="scene_unavailable")
            return {"proposal":q}
        old=copy.deepcopy(p)
        receipt=commands.prepare(p,action,d)
        prior=commands.replay(p,receipt)
        if prior is not None:
            if "scene" in prior:
                if action=="save_scene":
                    recovery.committed(p,prior["scene"],d.get("draft_id"),d.get("draft_seq"))
                prior["scene"]=scene_view(prior["scene"])
            return {"project":view(p),**prior}
        if action in {"save_cover","remove_cover"}:
            st.check_revision(p["revision"],d.get("expected_revision"))
            if action=="save_cover":
                covers.install(p,prepared_cover)
            else:
                p["cover"]=None
            if p.get("cover")==old.get("cover"):return {"project":view(p),"cover":covers.public(p)}
            return commit(p,old,receipt,cover=covers.public(p))
        if action=="apply_skill_preset":
            st.check_revision(p["revision"],d.get("expected_revision"))
            skills.choose_preset(p,d.get("preset_id"),d.get("enabled",True))
            if p["skill_presets"]==old["skill_presets"]:
                return {"project":view(p),"skills":skills.load(pid)[0],"presets":skills.PRESETS}
            result=commit(p,old,receipt)
            return {**result,"skills":result["project"]["skills"],"presets":skills.PRESETS}
        if action in {"stage_outline","rebase_outline"}:
            st.check_revision(p["revision"],d.get("expected_revision"))
            if action=="stage_outline":
                q=planning.make_outline(p,{"task":st.string(d.get("task",""),24_000)},d.get("scenes"))
            else:
                prev=proposals.find(p,d.get("proposal_id"))
                if prev.get("kind")!="outline":raise ValueError("Select an outline proposal.")
                q=planning.make_outline(p,prev,prev["outline"]);q["rebased_from"]=prev["id"]
                if prev["status"]=="pending":
                    prev.update(status="rejected",reviewed_at=st.now(),superseded_by=q["id"])
            p["proposals"].append(q);return commit(p,old,receipt,proposal=q)
        if action=="save_structure":
            planning.stage_structure(p,d)
            if p["scenes"]==old["scenes"]:return {"project":view(p)}
            snap=st.snapshot(old,"Before changing book structure / До изменения структуры книги")
            return commit(p,old,receipt,snapshot=snap)
        if action=="recover_draft":
            x=recovery.read(p,d.get("draft_id"))
            if d.get("mode","copy")=="copy" and len(p["scenes"])+len(p["archived_scenes"])>=st.MAX_RECORDS:
                raise ValueError("Scene count limit reached.")
            s=recovery.restore(p,x,d.get("mode","copy"))
            st.snapshot(old,"Before recovering working copy / До восстановления рабочей копии")
            commands.record(p,receipt,{"scene":s})
            st.write_project(p,old)
            recovery.committed(p,{**s,"id":x["scene_id"],"title":x["title"]},x["id"],x["seq"])
            return {"project":view(p),"scene":scene_view(s)}
        if action=="archive_scene":
            s=st.get_scene(p,d.get("scene_id"))
            if d.get("expected_revision") is None or d.get("base_hash") is None:
                raise ValueError("The scene revision and current text hash are required to archive it.")
            st.check_revision(s["revision"],d["expected_revision"])
            if d["base_hash"]!=s["hash"]:raise errors.DraftChanged("Revision conflict. The scene was edited externally.")
            idx=p["scenes"].index(s);p["scenes"].pop(idx)
            s.update(revision=s["revision"]+1,archived_at=st.now(),archive_index=idx)
            s.pop("starter",None);p["archived_scenes"].append(s)
            snap=st.snapshot(old,"Before archiving scene / До архивации сцены")
            return commit(p,old,receipt,archived_scene_id=s["id"],snapshot=snap)
        if action=="unarchive_scene":
            if d.get("expected_revision") is None:raise ValueError("Current project revision is required.")
            st.check_revision(p["revision"],d["expected_revision"])
            sid=st.ident(d.get("scene_id"))
            s=next((x for x in p["archived_scenes"] if x["id"]==sid),None)
            if not s:raise ValueError("Archived scene not found.")
            idx=s.pop("archive_index",len(p["scenes"]));s.pop("archived_at",None);s["revision"]+=1
            p["archived_scenes"].remove(s);p["scenes"].insert(max(0,idx),s)
            p["scenes"]=st.manuscript_order(p["scenes"])
            return commit(p,old,receipt,scene=scene_view(s))
        if action=="add_scene":
            if len(p["scenes"])+len(p["archived_scenes"])>=st.MAX_RECORDS:raise ValueError("Scene count limit reached.")
            s=st.scene(d.get("title"),d.get("chapter") or "1",d.get("volume") or "1")
            if "beats" in d:s.update(beats=st.string(d["beats"],20_000),status="outline")
            if "pov" in d:s["pov"]=st.string(d["pov"],400)
            p["scenes"]=st.manuscript_order([*p["scenes"],s]);return commit(p,old,receipt,scene=s)
        if action=="save_scene":
            s=st.get_scene(p,d.get("scene_id"));st.check_revision(s["revision"],d.get("expected_revision"))
            if d.get("base_hash") and d["base_hash"]!=s["hash"]:raise errors.DraftChanged("Revision conflict. The scene was edited externally.")
            for k in ("title","text","status","chapter","volume","pov","tension","summary","plotline","color","beats","story_time"):
                if k not in d:continue
                if k=="status":v=st.one(d[k],st.SCENE_STATES)
                elif k in {"chapter","volume"}:v=st.label(d[k])
                elif k=="tension":v=st.number(d[k],0,10)
                elif k=="text":v=st.manuscript_text(d[k])
                else:v=st.string(d[k],20_000 if k in {"beats","summary"} else 400,k=="title")
                s[k]=v
            prev=st.get_scene(old,s["id"])
            s["hash"]=st.digest(s["text"])
            did,seq=d.get("draft_id"),d.get("draft_seq")
            approved=d.get("approve_revision") is True
            changed_text=(s["hash"],s["title"])!=(prev["hash"],prev["title"])
            if prev["status"]=="final" and changed_text and s["status"]=="final" and not approved:
                s["status"]="review"
            if s["status"]=="final" and st.actual_status(prev)!="final" and ("status" not in d and not approved):
                s["status"]="review"
            if s["status"]=="final":
                if not search.WORD.search(s["text"]):raise ValueError("Add manuscript text before marking a scene final.")
                if approved or prev.get("status")!="final" or (st.actual_status(prev)!="final" and d.get("status")=="final"):
                    s.update(approved_hash=s["hash"],approved_at=st.now())
            else:
                s.pop("approved_hash",None);s.pop("approved_at",None)
            if prev==s:
                recovery.committed(p,s,did,seq)
                return {"project":view(p),"scene":scene_view(s)}
            if prev["status"]=="final":st.snapshot(old,"Before editing approved scene / До правки утверждённой сцены")
            s["revision"]+=1;s.pop("starter",None)
            if (s["volume"],s["chapter"])!=(prev["volume"],prev["chapter"]):
                p["scenes"]=st.manuscript_order(p["scenes"])
            if s["status"]=="final" and (st.actual_status(prev)!="final" or changed_text) and d.get("auto_summary") is True:
                cd={"project_id":p["id"],"scene_id":s["id"],"role":"continuity","provider_id":"demo","task":"Extract local summary / Локальная выжимка","retrieval":False}
                c=context.compose(p,cd);q=proposals.make(p,c,rehearsal.run(p,c,cd),s["id"]);p["proposals"].append(q)
                commands.record(p,receipt,{"scene":s,"proposal":q})
                st.write_project(p,old)
                recovery.committed(p,s,did,seq)
                return {"project":view(p),"scene":scene_view(s),"proposal":q}
            commands.record(p,receipt,{"scene":s})
            st.write_project(p,old)
            recovery.committed(p,s,did,seq)
            return {"project":view(p),"scene":scene_view(s)}
        if action=="reorder_scenes":
            order=d.get("order")
            if not isinstance(order,list) or sorted(order)!=sorted(s["id"] for s in p["scenes"]):raise ValueError("Provide every scene ID exactly once.")
            st.check_revision(p["revision"],d.get("expected_revision"));by={s["id"]:s for s in p["scenes"]};p["scenes"]=st.manuscript_order([by[x] for x in order]);return commit(p,old,receipt)
        if action in {"apply_proposal","reject_proposal"}:
            x=proposals.find(p,d.get("proposal_id"))
            if x["status"]!="pending":raise ValueError("Proposal already reviewed.")
            if action=="apply_proposal" and x["kind"]=="outline":
                selected=planning.select_outline(p,x,d.get("selected"))
                snap=st.snapshot(old,"Before accepting book outline / До утверждения плана книги")
                ids=planning.apply_outline(p,x,selected)
                return commit(p,old,receipt,proposal=x,added_scene_ids=ids,snapshot=snap)
            if action=="apply_proposal":
                proposals.verify(p,x);proposals.select(x["changes"],d.get("selected"));st.snapshot(old,"Before accepted proposal / До принятия предложения")
                proposals.apply(p,x,d.get("selected"))
            else:x.update(status="rejected",reviewed_at=st.now())
            if x.get("workflow_id"):
                wf=_find_workflow(p,x["workflow_id"])
                if wf["status"]=="awaiting_review" and wf.get("proposal_id")==x["id"]:
                    if action=="apply_proposal":
                        wf["stage"]+=1;wf["status"]="completed" if wf["stage"]==len(wf["stages"]) else "ready"
                    else:wf["status"]="paused"
                    wf["proposal_id"]=None
            return commit(p,old,receipt,proposal=x)
        if action=="assemble_arena":
            x=proposals.assemble(p,d.get("picks"));p["proposals"].append(x);return commit(p,old,receipt,proposal=x)
        if action=="start_workflow":
            stages=d.get("stages") or p["pipeline"]
            if not isinstance(stages,list) or not 1<=len(stages)<=25:raise ValueError("Invalid workflow stages.")
            for a in stages:roles.get_role(p,a)
            s=st.get_scene(p,d.get("scene_id"));wf={"id":st.uid(),"scene_id":s["id"],"stages":stages,"stage":0,"status":"ready","proposal_id":None,
                "task":st.string(d.get("task") or p["idea"] or s["title"],24_000,True),"created_at":st.now()}
            p["workflows"].append(wf);return commit(p,old,receipt,workflow=wf)
        if action=="recover_workflow":
            wf=_find_workflow(p,d.get("workflow_id"))
            if wf["status"]!="generating":raise ValueError("Only interrupted generation can be recovered.")
            job_id=wf.get("active_job_id")
            if job_id:
                result=jobs.get(job_id)["job"]
                if result["state"] in {"running","cancelling","recoverable"}:
                    raise errors.JobBusy("This workflow is still running or has a saved answer. Inspect its job first.")
                p=st.read_project(pid);old=copy.deepcopy(p);wf=_find_workflow(p,d.get("workflow_id"))
                if wf["status"]!="generating":return {"project":view(p),"workflow":wf}
            wf["status"]="paused";wf.pop("active_job_id",None)
            return commit(p,old,receipt,workflow=wf)
        if action=="snapshot_project":
            snap=st.snapshot(p,d.get("label") or p["title"]);return {"project":view(p),"snapshot":snap,"snapshots":st.snapshots(p["id"])}
        if action=="list_snapshots":return {"snapshots":st.snapshots(p["id"])}
        if action=="compare_snapshot":return _compare(p,st.read_snapshot(p["id"],d.get("snapshot_id"))["project"])
        if action=="restore_snapshot":
            st.check_revision(p["revision"],d.get("expected_revision"));target=st.read_snapshot(p["id"],d.get("snapshot_id"))["project"]
            st.snapshot(p,"Before restore / До восстановления")
            current={s["id"]:s for s in p["scenes"]+p["archived_scenes"]}
            for s in target["scenes"]+target["archived_scenes"]:
                s["revision"]=max(p["revision"]+1,s["revision"]+1,current.get(s["id"],{}).get("revision",0)+1)
            target["proposals"]=p["proposals"]
            target["workflows"]=p["workflows"]
            target[commands.RECEIPTS]=p.get(commands.RECEIPTS,[])
            return commit(target,p,receipt)
        if action=="branch_project":return _branch(d,p)
        if action in {"compare_branch","merge_branch"}:
            br=st.read_project(st.ident(d.get("branch_id")))
            if br.get("branch",{}).get("parent_id")!=p["id"]:raise ValueError("Choose a branch of this project.")
            base=st.read_snapshot(p["id"],br["branch"]["base_snapshot_id"])["project"];res=_compare(base,br)
            current={s["id"]:s for s in p["scenes"]};origin={s["id"]:s for s in base["scenes"]}
            for c in res["changes"]:
                sid=c["scene_id"];c["conflict"]=scene_version(current.get(sid,{}))!=scene_version(origin.get(sid,{}))
            if action=="compare_branch":return res
            chosen=d.get("scene_ids")
            if not isinstance(chosen,list) or not chosen:raise ValueError("Select branch scenes to merge.")
            by={c["scene_id"]:c for c in res["changes"]}
            if any(k not in by or by[k]["conflict"] or by[k]["kind"]=="remove" for k in chosen):raise ValueError("Revision conflict or unsupported removal. Compare both scenes manually.")
            st.snapshot(p,"Before branch merge / До слияния ветки")
            for sid in dict.fromkeys(chosen):
                s=copy.deepcopy(st.get_scene(br,sid))
                if sid in current:
                    n=p["scenes"].index(current[sid]);s["revision"]=current[sid]["revision"]+1;p["scenes"][n]=s
                else:p["scenes"].append(s)
            return commit(p,old,receipt)
        if action=="export_project":
            from exports import export_book
            import base64
            filename,mime,content=export_book(view(p),d.get("format"),language=d.get("language"),volume=d.get("volume"),approved_only=d.get("approved_only",False))
            return {"filename":filename,"mime":mime,"content_b64":base64.b64encode(content).decode("ascii")}
    raise ValueError("Unknown action.")

