from __future__ import annotations

import copy, hashlib, json, math, os, re, tempfile, threading, uuid
from datetime import datetime, timezone
from pathlib import Path

MUTEX=threading.RLock()
MAX_TEXT=2_000_000
MAX_RECORDS=10_000
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}\Z")
SCENE_STATES=("idea","outline","draft","review","final")
CANON_STATES=("approved","draft","proposed","question","rejected")
META_DEFAULTS={"notes":"","bible":"","language":"ru","author":"","genre":"","canon":[],"knowledge":[],"threads":[],"glossary":[],
 "relationships":[],"custom_roles":[],"routes":{},"proposals":[],"summaries":[],"style_profile":"","pipeline":["screenwriter","writer","continuity","editor"],
 "stoplist":[],"settings":{},"workflows":[],"archived_scenes":[],"timeline":[],"skill_presets":[],"cover":None}
COLLECTIONS=("canon","knowledge","threads","glossary","relationships","timeline","custom_roles")

def uid():return uuid.uuid4().hex
def now():return datetime.now(timezone.utc).isoformat(timespec="microseconds")
def ident(v):
    if not isinstance(v,str) or not ID.fullmatch(v) or v.upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(10)),*(f"LPT{i}" for i in range(10))}:
        raise ValueError("Invalid identifier.")
    return v
def string(v,limit=MAX_TEXT,required=False):
    if not isinstance(v,str) or len(v)>limit or "\x00" in v or (required and not v.strip()):raise ValueError("Invalid text, or text exceeds the size limit.")
    try:v.encode("utf-8")
    except UnicodeEncodeError:raise ValueError("Invalid Unicode text.") from None
    return v
def number(v,lo,hi,whole=False):
    if isinstance(v,bool):raise ValueError("Invalid number.")
    try:n=float(v)
    except (TypeError,ValueError,OverflowError):raise ValueError("Invalid number.") from None
    if not math.isfinite(n) or not lo<=n<=hi or (whole and n!=int(n)):raise ValueError("Number outside the allowed range.")
    return int(n) if whole else n
def one(v,choices):
    if v not in choices:raise ValueError("Unknown option.")
    return v
def dump(v):return json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
def digest(v):
    if not isinstance(v,str):v=json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(v.encode("utf-8")).hexdigest()
def home():
    override=os.environ.get("AI_LITERARY_STUDIO_HOME") or os.environ.get("ALS_HOME")
    path=Path(override) if override else Path(os.environ.get("LOCALAPPDATA") or Path.home()/".local"/"share")/"AI Literary Studio"
    path.mkdir(parents=True,exist_ok=True)
    return path.resolve()
def safe_child(root,*parts):
    root=Path(root)
    if root.is_symlink() or any(Path(x).name!=x or x in {"",".",".."} for x in parts):raise ValueError("Unsafe local path.")
    path=root
    for part in parts:
        path=path/part
        if path.is_symlink() or (path.exists() and path.resolve()!=path.absolute()):raise ValueError("Linked project paths are not supported.")
    return path
def project_dir(pid):return safe_child(home(),"projects",ident(pid))
def fsync_dir(path):
    if os.name=="nt":return
    try:
        fd=os.open(path,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    except OSError:pass
def atomic(path,content):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".studio-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(content if isinstance(content,bytes) else content.encode("utf-8"))
            stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path);fsync_dir(path.parent)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass
def read_text(path,max_bytes=96*1024*1024):
    if path.stat().st_size>max_bytes:raise ValueError("Local file exceeds the supported size.")
    return path.read_text(encoding="utf-8-sig")
def read_json(path,default=None):
    if not path.exists() and default is not None:return copy.deepcopy(default)
    return json.loads(read_text(path))
def _journal_target(base,name):
    if name in {"project.json","notes/author.md","notes/story-bible.md","canon.json"}:return safe_child(base,*name.split("/"))
    match=re.fullmatch(r"scenes/([A-Za-z0-9_-]+)\.md",name)
    if match:return safe_child(base,"scenes",ident(match.group(1))+".md")
    raise ValueError("Invalid recovery journal path; preserve the project for recovery.")
def _bytes(path, max_bytes=96*1024*1024):
    if path.stat().st_size>max_bytes:
        raise ValueError("Local file exceeds the supported size.")
    data=path.read_bytes()
    if len(data)>max_bytes:
        raise ValueError("Local file exceeds the supported size.")
    return data

def byte_hash(data):
    return hashlib.sha256(data).hexdigest()

def file_hash(path):
    try:
        return byte_hash(_bytes(path))
    except FileNotFoundError:
        return None

def _checked_hash(value):
    if value is not None and (not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{64}",value)):
        raise ValueError("Invalid journal file identity.")
    return value

def _save_conflict(base,j,apply,conflicts,manifest_blocked):
    rid=ident(j["id"])
    failed=[name for name,_,_ in apply if name in conflicts or manifest_blocked]
    events={
        "id":rid,"created_at":now(),"affected":failed,"conflicting":sorted(conflicts),
        "manifest_preserved":manifest_blocked,"scene_drafts":[],"app_versions":{},
    }
    manifest=next((x["body"] for name,_,x in apply if name=="project.json"),"{}")
    data=json.loads(manifest)
    by_scene={x["id"]:x for x in data.get("scenes",[])+data.get("archived_scenes",[])}
    for name,_,plan in apply:
        if name not in failed:
            continue
        if not name.startswith("scenes/"):
            events["app_versions"][name]=plan["body"]
            continue
        sid=name.split("/")[1].removesuffix(".md")
        row=by_scene.get(sid,{})
        draft_id="tx-"+digest([rid,sid])[:36]
        f=safe_child(base,"recovery",draft_id+".json")
        if not f.exists():
            atomic(f,dump({
                "id":draft_id,"scene_id":sid,"seq":1,"title":row.get("title",""),"text":plan["body"],
                "status":"draft","expected_revision":0,
                "base_hash":digest(["interrupted-transaction",rid,sid]),"updated_at":events["created_at"],
                "origin":"interrupted_transaction",
            }))
        events["scene_drafts"].append(draft_id)
    event_path=safe_child(base,"recovery_events",rid+".json")
    atomic(event_path,dump(events))

def recover(base):
    journal=safe_child(base,".pending.json")
    if not journal.exists():
        return ()
    j=read_json(journal)
    if not isinstance(j,dict) or not isinstance(j.get("files"),dict):
        raise ValueError("Unreadable recovery journal; no project data was discarded.")
    if j.get("version")==1:
        legacy=j["files"]
        if "project.json" not in legacy:
            raise ValueError("Invalid old recovery journal; no project data was discarded.")
        j={"version":2,"id":digest(["legacy-journal-copy",legacy])[:32],"files":{
            name:{"before":None,"after":byte_hash(string(body,90*1024*1024).encode("utf-8")),"body":body}
            for name,body in legacy.items()}}
    if j.get("version")!=2 or "project.json" not in j["files"]:
        raise ValueError("Unsupported recovery journal; no project data was discarded.")
    ident(j.get("id"))
    plans=[]
    for name,item in j["files"].items():
        path=_journal_target(base,name)
        if not isinstance(item,dict) or set(item)!={"before","after","body"}:
            raise ValueError("Invalid recovery payload.")
        before,after=_checked_hash(item["before"]),_checked_hash(item["after"])
        body=string(item["body"],90*1024*1024)
        if after!=byte_hash(body.encode("utf-8")):
            raise ValueError("Corrupt recovery record; keep project files for recovery.")
        plans.append((name,path,{"before":before,"after":after,"body":body}))
    plans.sort(key=lambda result:result[0]=="project.json")
    conflicts={name for name,path,item in plans if file_hash(path) not in (item["before"],item["after"])}
    manifest_blocked="project.json" in conflicts
    if manifest_blocked or conflicts:
        _save_conflict(base,j,plans,conflicts,manifest_blocked)
    if not manifest_blocked:
        for name,path,item in plans:
            if name in conflicts:
                continue
            current=file_hash(path)
            if current==item["after"]:
                continue
            if current!=item["before"]:
                conflicts.add(name)
                manifest_blocked=name=="project.json"
                _save_conflict(base,j,plans,conflicts,manifest_blocked)
                if manifest_blocked:
                    break
                continue
            atomic(path,item["body"])
    journal.unlink()
    fsync_dir(base)
    return tuple(sorted(conflicts))

def label(s):return string(str(s) if isinstance(s,int) and not isinstance(s,bool) else s,200,True)
def scene(title,chapter="1",volume="1"):
    return {"id":uid(),"title":string(title,400,True),"chapter":label(chapter),"volume":label(volume),
      "text":"","status":"idea","revision":0,"hash":digest(""),"pov":"","tension":3,"summary":"","plotline":"","color":"","beats":""}
def manuscript_text(value):
    return string(value).replace("\r\n", "\n").replace("\r", "\n")

def manuscript_order(scenes):
    groups = {}
    for entry in scenes:
        groups.setdefault(entry["volume"], {}).setdefault(entry["chapter"], []).append(entry)
    return [entry for chapters in groups.values() for rows in chapters.values() for entry in rows]

def actual_status(s):
    if s.get("status") == "final" and (not s["text"].strip() or
            (s.get("approved_hash") and s["approved_hash"] != s["hash"])):
        return "review"
    return s.get("status", "idea")

def get_scene(p,sid):
    sid=ident(sid)
    for s in p["scenes"]:
        if s["id"]==sid:return s
    raise ValueError("Scene not found.")
def read_project(pid):
    base=project_dir(pid);recover(base)
    tags={}
    def text(*parts,limit=96*1024*1024):
        raw=_bytes(safe_child(base,*parts),limit)
        tags["/".join(parts)]=byte_hash(raw)
        return raw.decode("utf-8-sig").replace("\r\n","\n").replace("\r","\n")
    m=json.loads(text("project.json"))
    if m.get("id")!=pid or m.get("schema_version")!=1:
        raise ValueError("Unsupported or mismatched project manifest.")
    p={**copy.deepcopy(META_DEFAULTS),**m};seen=set()
    for scene in p["scenes"]+p["archived_scenes"]:
        sid=ident(scene["id"])
        if sid in seen:raise ValueError("Duplicate scene identifier.")
        seen.add(sid)
        body=text("scenes",sid+".md",limit=8_100_000)
        scene["text"]=string(body);scene["hash"]=digest(body)
    p["notes"]=text("notes","author.md")
    p["bible"]=text("notes","story-bible.md")
    p["canon"]=json.loads(text("canon.json"))
    p["_disk_tags"]=tags
    return p
def write_project(p,previous=None):
    base=project_dir(p["id"]);base.mkdir(parents=True,exist_ok=True);recover(base)
    p["revision"]=(previous or p).get("revision",0)+1;p["updated_at"]=now()
    old = {s["id"]:s for s in previous["scenes"]+previous.get("archived_scenes", [])} if previous else {}
    files = {}
    m = {k:v for k,v in p.items() if not k.startswith("_") and k not in ("notes","bible","canon","scenes","archived_scenes")}
    seen = set()
    for collection in ("scenes","archived_scenes"):
        m[collection] = []
        for s in p.get(collection, []):
            sid = ident(s["id"])
            if sid in seen:
                raise ValueError("Duplicate scene identifier.")
            seen.add(sid)
            body = manuscript_text(s["text"])
            if sid not in old or old[sid]["text"] != body:
                files["scenes/"+sid+".md"] = body
            s["text"] = body
            s["hash"] = digest(body)
            m[collection].append({k:v for k,v in s.items() if k not in ("text","hash")})
    for field,name in (("notes","notes/author.md"),("bible","notes/story-bible.md"),("canon","canon.json")):
        if previous is None or p[field]!=previous.get(field):files[name]=dump(p[field]) if field=="canon" else p[field]
    files["project.json"]=dump(m)
    prior=(previous or {}).get("_disk_tags",{})
    plans={}
    for name,body in files.items():
        current=file_hash(_journal_target(base,name))
        expected=prior.get(name) if name in prior else current
        after=byte_hash(body.encode("utf-8"))
        if current not in (expected,after):
            from .errors import SceneConflict
            raise SceneConflict("A project file changed while saving. The newer disk version was not overwritten.")
        plans[name]={"before":expected,"after":after,"body":body}
    journal=dump({"version":2,"id":uid(),"files":plans})
    if len(journal.encode("utf-8"))>95*1024*1024:raise ValueError("Recovery journal exceeds its safe read limit; split the operation.")
    atomic(safe_child(base,".pending.json"),journal)
    conflicts=recover(base)
    if conflicts:
        from .errors import SceneConflict
        raise SceneConflict("A project file changed during commit. The newer disk version was preserved; inspect Recovery.")
    p["_disk_tags"]={**prior,**{name:item["after"] for name,item in plans.items()}}
    return p
def create(d):
    lang=one(d.get("language","ru"),("ru","en"))
    opening = scene("Первая сцена" if lang=="ru" else "Opening scene")
    opening["starter"] = True
    return write_project({**copy.deepcopy(META_DEFAULTS),"id":uid(),"schema_version":1,"revision":0,"title":string(d.get("title"),400,True),
      "author":string(d.get("author",""),400),"genre":string(d.get("genre",""),400),
      "idea":string(d.get("idea",""),50_000),"language":lang,"created_at":now(),"scenes":[opening]})
def list_projects():
    folder=safe_child(home(),"projects");ans=[]
    if not folder.exists():return ans
    for f in folder.iterdir():
        if not f.is_dir() or f.is_symlink() or not ID.fullmatch(f.name):continue
        try:
            b=project_dir(f.name);recover(b);m=read_json(safe_child(b,"project.json"))
            ans.append({k:m.get(k) for k in ("id","title","idea","language","updated_at","revision","cover","author","genre")}|{"scene_count":len(m["scenes"])})
        except (OSError,ValueError,KeyError,TypeError):ans.append({"id":f.name,"title":f.name,"error":"Project needs recovery","updated_at":""})
    return sorted(ans,key=lambda x:x.get("updated_at",""),reverse=True)
def check_revision(actual,expected):
    if expected is not None and number(expected,0,10**12,True)!=actual:raise ValueError("Revision conflict. Reopen or compare the current version before saving.")
def validate_records(name,records):
    if not isinstance(records,list) or len(records)>MAX_RECORDS:raise ValueError("Invalid record collection.")
    fields={
      "canon":{"title","name","body","text","kind","type","status","source","scene_id","subject","relation","object","tags","source_hash","evidence","evidence_status","evidence_source"},
      "knowledge":{"character","fact","title","body","scene_id","until_scene_id","source","status","when"},
      "threads":{"title","body","status","scene_id","due_scene_id","payoff_scene_id","kind","setup","payoff"},
      "glossary":{"term","title","definition","body","forms","notes"},"relationships":{"source","target","from","to","relation","label","scene_id","status","body"},
      "timeline":{"title","body","date","scene_id","status","actors","place"},
      "custom_roles":{"name","name_ru","name_en","instructions","description","kind"}}[name]
    out=[];seen=set()
    for r in records:
        if not isinstance(r,dict):raise ValueError("Record must be an object.")
        v={"id":ident(r["id"]) if r.get("id") else uid()}
        if v["id"] in seen:raise ValueError("Duplicate record identifier.")
        seen.add(v["id"])
        for k in fields&r.keys():
            v[k]=[string(t,200) for t in r[k][:50]] if k in {"tags","forms"} and isinstance(r[k],list) else string(r[k],40_000)
        if name=="canon":
            v["title"]=string(v.get("title") or v.get("name") or "",400,True)
            v["body"]=string(v.get("body",v.get("text","")),40_000);v["status"]=one(v.get("status","draft"),CANON_STATES)
            v["kind"]=string(v.get("kind") or v.get("type") or "fact",100,True)
        if name=="custom_roles":
            string(v.get("name") or v.get("name_ru") or v.get("name_en"),200,True);string(v.get("instructions"),15_000,True)
        out.append(v)
    return out
def apply_project_fields(p,d):
    for k in ("title","idea","notes","bible","author","genre","style_profile"):
        if k in d:p[k]=string(d[k],{"title":400,"author":400,"genre":400,"idea":50_000}.get(k,MAX_TEXT),k=="title")
    if "language" in d:p["language"]=one(d["language"],("ru","en"))
    for k in COLLECTIONS:
        if k in d:p[k]=validate_records(k,d[k])
    if "routes" in d:
        r=d["routes"]
        if not isinstance(r,dict) or len(r)>250:raise ValueError("Invalid routing table.")
        p["routes"]={ident(k):ident(v) for k,v in r.items() if v}
    if "pipeline" in d:
        if not isinstance(d["pipeline"],list) or not 1<=len(d["pipeline"])<=25:raise ValueError("Pipeline must contain 1–25 role identifiers.")
        p["pipeline"]=[ident(x) for x in d["pipeline"]]
    if "stoplist" in d:
        if not isinstance(d["stoplist"],list) or len(d["stoplist"])>500:raise ValueError("Invalid stop-list.")
        p["stoplist"]=[string(x,200,True) for x in d["stoplist"]]
    if "settings" in d:
        v=d["settings"]
        if not isinstance(v,dict):raise ValueError("Invalid settings.")
        for k,(lo,hi) in {"temperature":(0,2),"top_p":(.01,1),"max_tokens":(32,32768),"budget_usd":(0,1e6),"warn_usd":(0,1e6)}.items():
            if k in v:p["settings"][k]=number(v[k],lo,hi,k=="max_tokens")
def _object(base,v):
    oid=digest(["snapshot-object-v2",v]);path=safe_child(base,"history","objects",oid+".json")
    if not path.exists():atomic(path,dump(v))
    return oid
def _load_object(base,oid):
    if not isinstance(oid,str) or not re.fullmatch(r"[a-f0-9]{64}",oid):raise ValueError("Invalid snapshot object reference.")
    v=read_json(safe_child(base,"history","objects",oid+".json"))
    if digest(["snapshot-object-v2",v])!=oid:raise ValueError("Snapshot object changed on disk; original project was not replaced.")
    return v
def snapshot(p,label):
    sid=uid();m={"id":sid,"label":string(label,400,True),"created_at":now(),"revision":p["revision"]};base=project_dir(p["id"])
    many={k:[_object(base,x) for x in p.get(k,[])] for k in ("scenes","proposals","canon","summaries","archived_scenes")}
    single={k:_object(base,p[k]) for k in ("notes","bible")}
    head={k:v for k,v in p.items() if not k.startswith("_") and k!="command_receipts" and k not in many and k not in single}
    atomic(safe_child(base,"history",sid+".json"),dump({"meta":m,"format":2,"head":head,"lists":many,"values":single}));return m
def read_snapshot(pid,sid):
    base=project_dir(pid);s=read_json(safe_child(base,"history",ident(sid)+".json"))
    if s.get("format")==2:
        if set(s["lists"]) not in ({"scenes","proposals","canon","summaries"}, {"scenes","proposals","canon","summaries","archived_scenes"}) or set(s["values"])!={"notes","bible"}:raise ValueError("Invalid snapshot field table.")
        p={**s["head"],**{k:[_load_object(base,o) for o in refs] for k,refs in s["lists"].items()},
           **{k:_load_object(base,o) for k,o in s["values"].items()}}
        s={"meta":s["meta"],"project":p}
    if s["project"]["id"]!=pid:raise ValueError("Mismatched snapshot.")
    s["project"].setdefault("archived_scenes", [])
    return s
def snapshots(pid):
    f=safe_child(project_dir(pid),"history")
    if not f.exists():return []
    return sorted((read_json(safe_child(f,ident(x.stem)+".json"))["meta"] for x in f.glob("*.json")),key=lambda m:m["created_at"],reverse=True)

