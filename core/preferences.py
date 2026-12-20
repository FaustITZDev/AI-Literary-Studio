import json
from . import storage as st

APPEARANCE_OPTIONS={
    "theme":("paper","ink"), "font_size":(16,18,20,22,24,26), "inspector":("scene","outline","proof"),
    "typeface":("serif","sans"), "leading":("close","normal","loose"), "measure":("short","standard","wide"),
    "compact_nav":(False,True), "motion":("auto","reduced")
}

def preferences(d=None):
    f=st.safe_child(st.home(),"preferences.json")
    defaults={"language":"ru","mode":"mentor"}
    try:
        v=st.read_json(f,defaults)
    except (UnicodeError,json.JSONDecodeError):
        if d is not None:
            st.atomic(st.safe_child(st.home(),"preferences-"+st.uid()+".bak"),f.read_bytes())
        v=defaults
    if not isinstance(v,dict):v={"language":"ru","mode":"mentor"}
    appearance=v.get("appearance",{})
    if not isinstance(appearance,dict):appearance={}
    appearance={k:x for k,x in appearance.items() if k in APPEARANCE_OPTIONS
                and type(x) is type(APPEARANCE_OPTIONS[k][0]) and x in APPEARANCE_OPTIONS[k]}
    v["appearance"]={**{"theme":"paper","font_size":18,"inspector":"scene"},**appearance}
    if d is not None:
        if "language" in d:v["language"]=st.one(d["language"],("ru","en"))
        if "mode" in d:v["mode"]=st.one(d["mode"],("mentor","studio"))
        if "appearance" in d:
            raw=d["appearance"]
            if not isinstance(raw,dict):raise ValueError("Invalid writing appearance.")
            for key,choices in APPEARANCE_OPTIONS.items():
                if key in raw:
                    if type(raw[key]) is not type(choices[0]):raise ValueError("Invalid appearance setting.")
                    v["appearance"][key]=st.one(raw[key],choices)
        if "bookmark" in d:
            raw=d["bookmark"]
            if not isinstance(raw,dict):raise ValueError("Invalid bookmark.")
            pid=st.ident(raw.get("project_id"))
            sid=st.ident(raw.get("scene_id"))
            manifest=st.read_json(st.safe_child(st.project_dir(pid),"project.json"))
            if not any(row["id"]==sid for row in manifest["scenes"]):
                raise ValueError("Scene not found.")
            index=st.number(raw.get("paragraph"),0,st.MAX_TEXT,True)
            marks=v.get("bookmarks",{})
            if not isinstance(marks,dict):marks={}
            marks.pop(pid,None)
            marks[pid]={"scene_id":sid,"paragraph":index}
            v["bookmarks"]=dict(list(marks.items())[-256:])
        if "resume" in d:
            raw = d["resume"]
            if raw is None:
                v.pop("resume",None)
            elif not isinstance(raw,dict):
                raise ValueError("Invalid book resume preference.")
            else:
                pid = st.ident(raw.get("project_id"))
                if not st.safe_child(st.project_dir(pid),"project.json").is_file():
                    raise ValueError("Book to resume was not found.")
                v["resume"] = {"project_id":pid,"scene_id":st.ident(raw["scene_id"]) if raw.get("scene_id") else None}
        st.atomic(f,st.dump(v))
    return v
