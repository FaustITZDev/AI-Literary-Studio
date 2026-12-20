import re
from . import storage as st

MAX_DRAFTS = 50
MAX_BYTES = 24 * 1024 * 1024


def _folder(p):
    return st.safe_child(st.project_dir(p["id"]), "recovery")


def _path(p, draft_id):
    return st.safe_child(_folder(p), st.ident(draft_id) + ".json")


def _find(scenes, sid):
    return next((s for s in scenes if s["id"] == sid), None)


def _parse(payload, pid=None):
    if not isinstance(payload, dict):
        raise ValueError("Invalid working copy.")
    digest = payload.get("base_hash")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Missing or invalid base scene hash.")
    return {
        "id": st.ident(payload.get("draft_id") or payload.get("id") or pid),
        "scene_id": st.ident(payload.get("scene_id")),
        "seq": st.number(payload.get("seq"), 0, 10**12, True),
        "expected_revision": st.number(payload.get("expected_revision"), 0, 10**12, True),
        "base_hash": digest,
        "title": st.string(payload.get("title", ""), 400),
        "text": st.manuscript_text(payload.get("text", "")),
        "status": st.one(payload.get("status", "draft"), st.SCENE_STATES),
    }


def _files(p):
    folder = _folder(p)
    return list(folder.glob("*.json")) if folder.is_dir() else []


def read(p, did):
    path = _path(p, did)
    if path.stat().st_size > 12 * 1024 * 1024:
        raise ValueError("Working copy file exceeds its limit.")
    original = st.read_json(path)
    d = _parse(original)
    if d["id"] != did:
        raise ValueError("Mismatched working copy ID.")
    d["updated_at"] = st.string(original.get("updated_at", ""), 100)
    if original.get("origin")=="interrupted_transaction":d["origin"]="interrupted_transaction"
    return d


def can_replace(scene, draft):
    return bool(draft.get("origin")!="interrupted_transaction" and scene and scene["revision"] == draft["expected_revision"] and scene["hash"] == draft["base_hash"])


def summaries(p):
    rows = []
    current = {s["id"]: s for s in p["scenes"]}
    for file in _files(p):
        try:
            d = read(p, file.stem)
            scene = current.get(d["scene_id"])
            rows.append({**{k:v for k,v in d.items() if k != "text"}, "can_replace": can_replace(scene, d),
                         "scene_title": scene["title"] if scene else "", "characters": len(d["text"])})
        except (ValueError, OSError, TypeError):
            continue
    return sorted(rows, key=lambda x: (x["updated_at"], x["id"]), reverse=True)


def get(p, did):
    d = read(p, did)
    scene = _find(p["scenes"], d["scene_id"])
    return {"draft": d, "scene": scene, "can_replace": can_replace(scene, d)}


def stash(p, data):
    d = _parse(data, st.uid())
    path = _path(p, d["id"])
    prev = read(p, d["id"]) if path.exists() else None
    if prev:
        if prev["scene_id"] != d["scene_id"]:
            raise ValueError("A working copy is bound to one scene.")
        if prev["seq"] >= d["seq"]:
            return {"draft_id": d["id"], "seq": prev["seq"], "saved": True, "older_request_ignored": True}
    s = _find(p["scenes"], d["scene_id"])
    if not s and not prev and not _find(p.get("archived_scenes", []), d["scene_id"]):
        raise ValueError("Scene not found; reopen the book before stashing a draft.")
    if can_replace(s, d) and s["text"] == d["text"] and s["title"] == d["title"] and st.actual_status(s) == d["status"]:
        if prev:
            discard(p, d["id"])
        return {"draft_id": d["id"], "seq": d["seq"], "saved": False, "already_committed": True}
    d["updated_at"] = st.now()
    payload = st.dump(d)
    current = _files(p)
    if not prev and len(current) >= MAX_DRAFTS:
        raise ValueError("There are too many recovery drafts; restore or discard unneeded copies first.")
    total = sum(st.safe_child(_folder(p), f.name).stat().st_size for f in current if f.name != path.name and not f.is_symlink())
    if total + len(payload.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Working-copy storage is full; recover or download existing working copies.")
    st.atomic(path, payload)
    return {"draft_id": d["id"], "seq": d["seq"], "saved": True}


def discard(p, did):
    f = _path(p, did)
    if f.exists():
        f.unlink()
        st.fsync_dir(f.parent)


def committed(p, s, did, seq):
    if not did or seq is None:
        return
    try:
        row = read(p, did)
        if row["scene_id"] == s["id"] and row["seq"] <= st.number(seq, 0, 10**12, True) and row["title"] == s["title"] and row["text"] == s["text"]:
            discard(p, did)
    except (OSError, ValueError):
        pass


def restore(p, draft, mode):
    st.one(mode, ("copy", "replace"))
    current = _find(p["scenes"], draft["scene_id"])
    title = draft["title"].strip()
    if mode == "replace":
        if not can_replace(current, draft):
            raise ValueError("Revision conflict. The saved version changed. Recover the working text as a separate scene.")
        if not title:
            raise ValueError("Give the recovered scene a title or keep both copies.")
        status = "review" if st.actual_status(current) in {"final", "review"} and draft["text"].strip() else "draft" if draft["text"].strip() else "outline"
        current.update(title=title, text=draft["text"], hash=st.digest(draft["text"]), status=status,
                       revision=current["revision"]+1)
        current.pop("starter", None)
        current.pop("approved_hash", None)
        current.pop("approved_at", None)
        return current
    base = current or _find(p.get("archived_scenes", []), draft["scene_id"]) or {}
    title = title or base.get("title") or ("Рабочая сцена" if p["language"] == "ru" else "Working scene")
    suffix = " (восстановлено)" if p["language"] == "ru" else " (recovered)"
    v, c = base.get("volume", "1"), base.get("chapter", "1")
    known = {s["title"].casefold() for s in p["scenes"] if s["volume"] == v and s["chapter"] == c}
    name = title[:400-len(suffix)] + suffix
    n = 2
    while name.casefold() in known:
        mark = suffix+" "+str(n)
        name = title[:400-len(mark)] + mark
        n += 1
    s = st.scene(name, c, v)
    s.update(text=draft["text"], hash=st.digest(draft["text"]), status="draft" if draft["text"].strip() else "outline")
    for k in ("pov", "color", "plotline", "tension", "beats"):
        if k in base:
            s[k] = base[k]
    if current:
        p["scenes"].insert(p["scenes"].index(current)+1, s)
    else:
        p["scenes"].append(s)
    p["scenes"] = st.manuscript_order(p["scenes"])
    return s


def _event_path(p,rid):
    return st.safe_child(st.project_dir(p["id"]),"recovery_events",st.ident(rid)+".json")

def events(p):
    folder=st.safe_child(st.project_dir(p["id"]),"recovery_events")
    if not folder.is_dir():return []
    answer=[]
    fs=[f for f in folder.glob("*.json") if not f.is_symlink() and f.is_file()]
    for path in sorted(fs,key=lambda f:f.stat().st_mtime_ns,reverse=True)[:12]:
        try:
            event=st.read_json(_event_path(p,path.stem))
            answer.append({k:event[k] for k in ("id","created_at","affected","conflicting","manifest_preserved","scene_drafts")})
        except (ValueError,OSError,KeyError,TypeError):
            continue
    return answer

def get_event(p,rid,name=None):
    event=st.read_json(_event_path(p,rid))
    versions=event.pop("app_versions")
    if name is None:return {"event":event,"files":list(versions)}
    if not isinstance(name,str) or name not in versions:
        raise ValueError("That file is not part of this recovery event.")
    return {"file":name,"text":versions[name]}
