import json
from pathlib import Path
from . import storage as st
DIR=Path(__file__).resolve().parent.parent/"skills"
HEADERS={"id","name","name_ru","name_en","enabled","scope","role","chapter","scene_id","priority","version","group","volume","description_ru","description_en","body_ru","body_en"}
PRESETS=[
    {"id":"long-book","name_ru":"Связная книга","name_en":"Coherent long-form",
     "description_ru":"Проследите, как решение из одной главы меняет события в следующей.",
     "description_en":"Track consequences, voice, and handoffs between volumes.",
     "skills":["long-arc","volume-handoff","state-ledger","voice-continuity"]},
    {"id":"dialogue","name_ru":"Голоса и подтекст","name_en":"Voice and subtext",
     "description_ru":"Уточните, что слышит герой и о чём умалчивает собеседник.",
     "description_en":"Keep viewpoint boundaries and character voices distinct.",
     "skills":["dialogue-subtext","limited-viewpoint","voice-continuity"]},
    {"id":"mystery","name_ru":"Честная интрига","name_en":"Fair mystery",
     "description_ru":"Проверьте, где появилась улика и кто мог понять её значение до развязки.",
     "description_en":"Check fair clues, revelation timing, and delayed payoffs.",
     "skills":["clue-fairness","audit-evidence","state-ledger"]},
]
SCOPES=("global","project","role","chapter","scene")
def clean(r,default_scope="global"):
    if not isinstance(r,dict):raise ValueError("Skill must be an object.")
    x={"id":st.ident(r["id"]) if r.get("id") else st.uid(),"name":st.string(r.get("name"),200,True),"body":st.string(r.get("body"),30_000,True),
      "enabled":r.get("enabled",True),"scope":st.one(r.get("scope",default_scope),SCOPES),"priority":st.number(r.get("priority",50),0,1000,True)}
    if not isinstance(x["enabled"],bool):raise ValueError("Skill enabled must be true or false.")
    for k in ("role","chapter","volume","scene_id","version","group","name_ru","name_en"):
        if r.get(k):x[k]=st.string(r[k],200,True)
    for k in ("description_ru","description_en","body_ru","body_en"):
        if r.get(k):
            x[k]=st.string(r[k],12_000 if k.startswith("body_") else 1000,True)
    req={"role":"role","chapter":"chapter","scene":"scene_id"}.get(x["scope"])
    if req and not x.get(req):raise ValueError("Skill binding is missing: "+req)
    return x
def parse(text,default_scope="global",default_id=None):
    text=text.removeprefix("\ufeff").replace("\r\n","\n")
    if not text.startswith("---\n"):raise ValueError("A Skill needs a metadata header enclosed by --- lines.")
    head,sep,body=text[4:].partition("\n---\n")
    if not sep or len(head)>40_000:raise ValueError("Invalid Skill header.")
    obj={"body":body.strip()}
    for line in head.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):continue
        k,sep,raw=line.partition(":");k,raw=k.strip(),raw.strip()
        if not sep or k not in HEADERS or k in obj:raise ValueError("Invalid or duplicate Skill metadata field.")
        try:obj[k]=json.loads(raw)
        except json.JSONDecodeError:obj[k]=raw
    if not obj.get("id") and default_id:obj["id"]=default_id
    return clean(obj,default_scope)
def encode(skill):
    return "---\n"+"\n".join(f"{k}: "+json.dumps(v,ensure_ascii=False) for k,v in skill.items() if k!="body")+"\n---\n\n"+skill["body"].strip()+"\n"
def load(pid=None):
    entries,warnings={},[]
    roots=[(DIR,"bundled","global"),(st.safe_child(st.home(),"skills"),"global","global")]
    if pid:roots.append((st.safe_child(st.project_dir(pid),"skills"),"project","project"))
    for root,origin,scope in roots:
        if not root.is_dir():continue
        for path in sorted(root.glob("*.md")):
            try:
                if path.is_symlink() or path.name.startswith("."):continue
                x=parse(st.read_text(path,260_000),scope,path.stem)
                if x["id"]!=path.stem:raise ValueError("Filename must match the Skill identifier.")
                x["content_hash"]=st.digest(encode(x));x["origin"]=origin;entries[x["id"]]=x
            except (ValueError,OSError) as exc:warnings.append({"file":path.name,"reason":str(exc)[:200]})
    if pid:
        manifest=st.read_json(st.safe_child(st.project_dir(pid),"project.json"),{})
        applied=set(manifest.get("skill_presets",[]))
        selected={sid for preset in PRESETS if preset["id"] in applied for sid in preset["skills"]}
        for sid in selected:
            x=entries.get(sid)
            if x and x["origin"]=="bundled":
                x["enabled"]=True
                x["enabled_by_preset"]=True
    return sorted(entries.values(),key=lambda s:(-s["priority"],s["id"])),warnings

def body_for(skill,language):
    return skill.get("body_"+language) or skill["body"]

def choose_preset(p,preset_id,enabled=True):
    st.one(preset_id,tuple(x["id"] for x in PRESETS))
    if type(enabled) is not bool:raise ValueError("Skill preset enabled must be true or false.")
    current=set(p.get("skill_presets",[]))
    if enabled:current.add(preset_id)
    else:current.discard(preset_id)
    p["skill_presets"]=sorted(current)
def save(pid,skill,expected_content_hash=None):
    x=clean(skill,"project" if pid else "global")
    if expected_content_hash is not None:
        current=next((x0 for x0 in load(pid)[0] if x0["id"]==x["id"]),None)
        if current is None or expected_content_hash!=current["content_hash"]:
            from .errors import SceneConflict
            raise SceneConflict("The Skill changed on disk. Reload its current text before saving.")
    if x["scope"] in {"project","chapter","scene"} and not pid:raise ValueError("This Skill belongs to a project.")
    if pid:
        p=st.read_project(pid)
        if x.get("scene_id"):st.get_scene(p,x["scene_id"])
    root=st.safe_child(st.project_dir(pid),"skills") if pid and x["scope"]!="global" else st.safe_child(st.home(),"skills")
    st.atomic(st.safe_child(root,x["id"]+".md"),encode(x))
    return {**x,"content_hash":st.digest(encode(x)),"origin":"project" if pid and x["scope"]!="global" else "global"}
def applies(s,role,scene):
    return bool(s["enabled"] and (not s.get("role") or s["role"]==role)
      and (not s.get("chapter") or (scene and s["chapter"]==scene["chapter"]))
      and (not s.get("volume") or (scene and s["volume"]==scene["volume"]))
      and (not s.get("scene_id") or (scene and s["scene_id"]==scene["id"])))
def conflicts(active):
    out,seen=[],{}
    for s in active:
        if not s.get("group"):continue
        k=s["group"]
        if k in seen:out.append({"group":k,"higher":seen[k],"lower":s["id"]})
        else:seen[k]=s["id"]
    return out

