from __future__ import annotations

from dataclasses import dataclass
from . import errors,storage as st

RECEIPTS="command_receipts"
MAX_RECEIPTS=192
SUPPORTED={"save_scene","apply_proposal","reject_proposal","archive_scene","unarchive_scene","save_structure","recover_draft",
           "add_scene","stage_outline","rebase_outline","start_workflow","reorder_scenes","restore_snapshot","merge_branch","save_project","save_cover","remove_cover","apply_skill_preset"}
VALID_EXTRAS=("archived_scene_id","added_scene_ids","snapshot","cover")


@dataclass(frozen=True)
class Receipt:
    key:str
    action:str
    fingerprint:str


def prepare(p,action,data):
    if action not in SUPPORTED:
        return None
    wire_id=data.get("request_id")
    if wire_id is not None:
        wire_id=["explicit",st.ident(wire_id)]
    elif action=="save_scene" and data.get("draft_id") is not None and data.get("draft_seq") is not None:
        wire_id=["draft",st.ident(data["draft_id"]),st.number(data["draft_seq"],0,10**12,True)]
    else:
        return None
    rec={k:v for k,v in data.items() if k not in {"request_id","seq","project_id","id"}}
    try:
        fingerprint=st.digest(rec)
    except (TypeError,ValueError,UnicodeError):
        raise ValueError("Invalid command data.") from None
    return Receipt(st.digest(["author-command-v1",p["id"],action,wire_id]),action,fingerprint)


def replay(p,receipt):
    if receipt is None:
        return None
    row=next((x for x in reversed(p.get(RECEIPTS,[])) if x["key"]==receipt.key),None)
    if row is None:
        return None
    if row["fingerprint"]!=receipt.fingerprint:
        raise errors.SceneConflict("Request ID conflict. Use a new request ID for different author changes.")
    out={"replayed":True,"committed_revision":row["revision"]}
    if row.get("scene_id"):
        actual=next((s for s in p["scenes"] if s["id"]==row["scene_id"]),None)
        if receipt.action=="save_scene" and (not actual or (actual["hash"],actual["revision"])!=(row["scene_hash"],row["scene_revision"])):
            raise errors.DraftChanged("That save was already committed, and the scene has changed again. Review the current scene or keep a separate working copy.")
        if actual:
            out["scene"]=actual
    if row.get("proposal_id"):
        q=next((q for q in p["proposals"] if q["id"]==row["proposal_id"]),None)
        if q:
            out["proposal"]=q
    if row.get("workflow_id"):
        w=next((w for w in p["workflows"] if w["id"]==row["workflow_id"]),None)
        if w:
            out["workflow"]=w
    out.update(row.get("extras",{}))
    return out


def record(p,receipt,extras):
    if receipt is None:
        return
    row={"key":receipt.key,"action":receipt.action,"fingerprint":receipt.fingerprint,"revision":p["revision"]+1}
    if extras.get("scene"):
        s=extras["scene"]
        row.update(scene_id=s["id"],scene_hash=s["hash"],scene_revision=s["revision"])
    if extras.get("proposal"):
        row["proposal_id"]=extras["proposal"]["id"]
    if extras.get("workflow"):
        row["workflow_id"]=extras["workflow"]["id"]
    row["extras"]={k:extras[k] for k in VALID_EXTRAS if k in extras}
    prior=p.get(RECEIPTS,[])
    p[RECEIPTS]=([r for r in prior if r["key"]!=receipt.key]+[row])[-MAX_RECEIPTS:]

