from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter

from . import storage as st
from .search import WORD

MAX_OUTLINE_SCENES = 100
CLOSED_THREADS = {"closed", "resolved", "rejected", "paid"}


def clean_label(value, limit=200):
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    return st.string(" ".join(st.string(value, limit, True).split()), limit, True)


def key(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def path_key(s):
    return tuple(key(s[k]) for k in ("volume", "chapter", "title"))


def validate_outline(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_OUTLINE_SCENES:
        raise ValueError(f"An outline must contain 1–{MAX_OUTLINE_SCENES} scene cards.")
    seen = set()
    parsed = []
    for r in rows:
        if not isinstance(r, dict):
            raise ValueError("An outline scene card must be an object.")
        beats = st.string(r.get("beats", ""), 4000)
        s = {
            "volume": clean_label(r.get("volume")),
            "chapter": clean_label(r.get("chapter")),
            "title": clean_label(r.get("title"), 400),
            "beats": beats.strip(),
            "pov": st.string(r.get("pov", ""), 400).strip(),
            "plotline": st.string(r.get("plotline", ""), 400).strip(),
            "tension": st.number(r.get("tension", 3), 0, 10),
        }
        address = path_key(s)
        if address in seen:
            raise ValueError("The outline has a duplicate scene title in the same chapter.")
        seen.add(address)
        parsed.append(s)
    return parsed


def parse_outline(raw):
    text = raw.strip()
    wrapper = re.fullmatch(r"\x60{3}(?:json)?[ \t]*\r?\n(.*)\r?\n\x60{3}", text, re.S | re.I)
    if wrapper:
        text = wrapper[1]
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError("An outline response must be an object.")
    if "scenes" in result:
        return validate_outline(result["scenes"])
    rows = []
    volumes = result.get("volumes")
    if not isinstance(volumes, list) or not 1 <= len(volumes) <= MAX_OUTLINE_SCENES:
        raise ValueError("The outline did not provide a scene list.")
    for v in volumes:
        if not isinstance(v, dict) or not isinstance(v.get("chapters"), list) or not v["chapters"]:
            raise ValueError("An outline volume needs chapters.")
        for c in v["chapters"]:
            if not isinstance(c, dict) or not isinstance(c.get("scenes"), list) or not c["scenes"]:
                raise ValueError("An outline chapter needs scenes.")
            for s in c["scenes"]:
                if not isinstance(s, dict) or len(rows) >= MAX_OUTLINE_SCENES:
                    raise ValueError("Invalid or oversized outline.")
                rows.append({**s, "volume": v.get("title"), "chapter": c.get("title")})
    return validate_outline(rows)


def reusable_opening(p):
    if len(p["scenes"]) != 1:
        return None
    s = p["scenes"][0]
    if s.get("revision") != 0 or s.get("status") != "idea" or s["text"].strip():
        return None
    if not s.get("starter") and s["title"] not in {"Первая сцена", "Opening scene"}:
        return None
    if s.get("volume") != "1" or s.get("chapter") != "1" or any(s.get(k) for k in ("pov", "summary", "plotline", "color", "beats")):
        return None
    if any(row.get("scene_id") == s["id"] for table in ("canon", "knowledge", "threads", "relationships", "workflows", "proposals", "summaries") for row in p.get(table, [])):
        return None
    from . import recovery
    if any(row.get("scene_id") == s["id"] for row in recovery.summaries(p)):
        return None
    return s


def structure_hash(p):
    opening = reusable_opening(p)
    return st.digest({
        "layout": [[s[k] for k in ("id", "volume", "chapter", "title", "pov", "beats")] for s in st.manuscript_order(p["scenes"])],
        "opening": opening["id"] if opening else None,
        "premise": [p["title"], p["idea"], p["genre"], p["language"], p["bible"]],
        "canon": [c for c in p["canon"] if c.get("status") == "approved"],
    })


def describe(card):
    fields = [card["volume"]+" / "+card["chapter"]+" / "+card["title"]]
    if card["pov"]:
        fields.append("POV: "+card["pov"])
    if card["beats"]:
        fields.append(card["beats"])
    return "\n".join(fields)


def make_outline(p, ctx, rows):
    outline = validate_outline(rows)
    opening = reusable_opening(p)
    existing = {path_key(s) for s in p["scenes"] if s is not opening}
    changes = []
    for i, card in enumerate(outline):
        present = path_key(card) in existing
        new = describe(card)
        changes.append({
            "index": i, "type": "outline_scene", "scene": card, "new": new,
            "old": new.split("\n", 1)[0] if present else "", "available": not present,
            **({"reason": "already_exists"} if present else {}),
        })
    text = "\n\n".join(c["new"] for c in changes)
    return {
        "id": st.uid(), "kind": "outline", "scene_id": None, "role": ctx.get("role", "outliner"),
        "mode": "book_outline", "status": "pending", "task": ctx.get("task", ""),
        "before": "", "after": text, "text": text, "changes": changes, "paragraphs": [],
        "outline": outline, "reuses_opening_slot": opening is not None, "created_at": st.now(),
        "provider_id": ctx.get("provider_id", "author"), "model": ctx.get("model", "Author"),
        "context_hash": ctx.get("context_hash", ""), "language": ctx.get("language", p["language"]),
        "estimated_tokens": ctx.get("estimated_tokens", 0), "estimated_cost_usd": ctx.get("cost_usd", 0),
        "revision": p["revision"], "base_hash": structure_hash(p), "basis_version": 2,
    }


def select_outline(p, q, selected):
    if q["status"] != "pending":
        raise ValueError("Proposal already reviewed.")
    if q["base_hash"] != structure_hash(p):
        raise ValueError("Revision conflict. The book plan changed; preview the outline again without generating new text.")
    available = {c["index"] for c in q["changes"] if c["available"]}
    if selected is None:
        selected = sorted(available)
    elif not isinstance(selected, list) or any(type(i) is not int or i not in available for i in selected):
        raise ValueError("Choose only outline scenes that are not already present.")
    chosen = set(selected)
    if not chosen:
        raise ValueError("No new scenes selected. Review the existing outline or reject this proposal.")
    if len(p["scenes"])+len(p["archived_scenes"])+len(chosen)-int(reusable_opening(p) is not None) > st.MAX_RECORDS:
        raise ValueError("Scene count limit reached.")
    return chosen


def apply_outline(p, q, chosen):
    opening = reusable_opening(p)
    new_ids = []
    for entry in q["changes"]:
        if entry["index"] not in chosen:
            continue
        card = entry["scene"]
        if opening and not new_ids:
            s = opening
            s.pop("starter", None)
            s["revision"] += 1
        else:
            s = st.scene(card["title"], card["chapter"], card["volume"])
            p["scenes"].append(s)
        s.update(card, status="outline", outline_source=q["id"])
        new_ids.append(s["id"])
    p["scenes"] = st.manuscript_order(p["scenes"])
    q.update(status="accepted" if len(chosen)==len(q["changes"]) else "partial",
             selected=sorted(chosen), reviewed_at=st.now(), added_scene_ids=new_ids)
    return new_ids


def stage_structure(p, data):
    if data.get("expected_revision") is None:
        raise ValueError("Current project revision is required for changing book structure.")
    st.check_revision(p["revision"], data["expected_revision"])
    rows = data.get("scenes")
    if not isinstance(rows, list) or len(rows) != len(p["scenes"]):
        raise ValueError("Supply all scene IDs once in the new book order.")
    current = {s["id"]: s for s in p["scenes"]}
    order = []
    touched = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid structure row.")
        sid = st.ident(row.get("id"))
        if sid not in current or sid in touched:
            raise ValueError("Supply all scene IDs once in the new book order.")
        touched.add(sid)
        s = current[sid]
        v, c = clean_label(row.get("volume")), clean_label(row.get("chapter"))
        if (v, c) != (s["volume"], s["chapter"]):
            s.update(volume=v, chapter=c, revision=s["revision"]+1)
            s.pop("starter", None)
        order.append(s)
    p["scenes"] = st.manuscript_order(order)


def readiness(p, volume=None):
    if volume not in (None, "", "all"):
        volume = st.label(volume)
    else:
        volume = None
    scenes = [s for s in st.manuscript_order(p["scenes"]) if volume is None or s["volume"] == volume]
    scene_ids = {s["id"] for s in scenes}
    vols, counts, blockers, warnings = {}, Counter(), [], []
    empty, unfinished, unverified, external, unaudited = [], [], [], [], []
    audits = {(q.get("scene_id"), q.get("source_hash")) for q in p["summaries"] if q.get("macro") or q.get("meso")}
    chapter_count = set()
    def report(where, code, ids=(), size=None):
        where.append({"code": code, "count": len(ids) if size is None else size, "scene_ids": list(ids)})
    for s in scenes:
        v = vols.setdefault(s["volume"], {"volume": s["volume"], "chapter_labels": set(), "scenes": 0, "words": 0, "final": 0, "empty": 0})
        chapter_count.add((s["volume"], s["chapter"])); v["chapter_labels"].add(s["chapter"])
        n = len(WORD.findall(s["text"]))
        blank = n == 0
        status = st.actual_status(s)
        v["scenes"] += 1; counts["scenes"] += 1
        v["words"] += n; counts["words"] += n
        if status != "final" or blank:
            unfinished.append(s["id"])
        else:
            v["final"] += 1; counts["final"] += 1
            if not s.get("approved_hash"):
                unverified.append(s["id"])
        if blank:
            v["empty"] += 1; counts["empty"] += 1; empty.append(s["id"])
        if s.get("status") == "final" and status != "final":
            external.append(s["id"])
        if (s["id"], s["hash"]) in audits:
            counts["audits_current"] += 1
        elif status == "final" and not blank:
            unaudited.append(s["id"])
        counts["status_"+status] += 1
    counts["volumes"] = len(vols); counts["chapters"] = len(chapter_count)
    pending = [q for q in p["proposals"] if q.get("status") == "pending" and
               (volume is None or q.get("scene_id") in scene_ids or any(c.get("volume") == volume for c in q.get("outline", [])))]
    counts["pending_proposals"] = len(pending)
    for k in ("scenes", "words", "final", "empty", "audits_current"):
        counts.setdefault(k, 0)
    if not scenes: report(blockers, "no_scenes", size=0)
    if empty: report(blockers, "empty_scenes", empty)
    if unfinished: report(blockers, "unapproved_scenes", unfinished)
    if external: report(warnings, "changed_after_approval", external)
    if unverified: report(warnings, "legacy_approval_unverified", unverified)
    if unaudited: report(warnings, "no_current_audit", unaudited)
    if pending: report(warnings, "pending_proposals", size=len(pending))
    relevant = lambda row: volume is None or not row.get("scene_id") or row["scene_id"] in scene_ids
    threads = [t for t in p["threads"] if t.get("status") not in CLOSED_THREADS and relevant(t)]
    due = [t for t in threads if t.get("due_scene_id") in scene_ids]
    questions = [c for c in p["canon"] if c.get("status") == "question" and relevant(c)]
    if due: report(warnings, "outstanding_payoffs", [t["due_scene_id"] for t in due])
    if threads: report(warnings, "open_threads", size=len(threads))
    if questions: report(warnings, "open_questions", size=len(questions))
    has_plan = any(s.get("beats") or s.get("status") == "outline" for s in scenes)
    stage = "release" if not blockers else "plan" if not counts["words"] and not has_plan else "draft" if empty or counts["status_draft"] or counts["status_outline"] or counts["status_idea"] else "review"
    summaries = [{**{k:v for k,v in row.items() if k != "chapter_labels"}, "chapters": len(row["chapter_labels"])} for row in vols.values()]
    return {"volume": volume, "counts": dict(counts), "volumes": summaries, "stage": stage,
            "next_scene_id": (empty or unfinished or [None])[0], "ready": not blockers, "blockers": blockers, "warnings": warnings}

