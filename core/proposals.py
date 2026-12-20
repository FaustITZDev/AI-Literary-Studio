import difflib,json,re
from . import memory, passages, planning, storage as st
def _layout(body):
    opening = ""
    paragraphs = []
    after = []
    offset = 0
    for gap in re.finditer(r"\n(?:[ \t]*\n)+",body):
        para = body[offset:gap.start()]
        if para:
            paragraphs.append(para); after.append(gap.group())
        elif not paragraphs:
            opening += gap.group()
        else:
            after[-1] += gap.group()
        offset = gap.end()
    if offset < len(body):
        paragraphs.append(body[offset:]); after.append("")
    return opening, paragraphs, after

def paragraphs(body):
    return _layout(body)[1]

def diff(before,after):
    a,b=paragraphs(before),paragraphs(after)
    if len(a)+len(b)>16_000:raise ValueError("This edit is too large for paragraph review; split the scene.")
    changes=[]
    for op,x,y,u,v in difflib.SequenceMatcher(None,a,b,autojunk=True).get_opcodes():
        if op=="equal":continue
        for offset in range(max(y-x,v-u)):
            at=min(x+offset,y);end=min(at+1,y)
            changes.append({"index":len(changes),"old":a[at] if at<y else "","new":b[u+offset] if u+offset<v else "","start":at,"end":end,"type":"paragraph"})
    return changes
def patch(before, after, changes, selected):
    if not selected:
        return before
    if len(selected) == len(changes):
        return after
    opening, paragraphs, separators = _layout(before)
    out = []
    cur = 0

    def originals(x, y):
        out.extend(zip(paragraphs[x:y], separators[x:y]))

    for ch in changes:
        x, y = ch["start"], ch["end"]
        originals(cur, x)
        if ch["index"] in selected:
            if ch["new"]:
                out.append((ch["new"], separators[x] if y>x else ""))
        else:
            originals(x, y)
        cur = y
    originals(cur, len(paragraphs))
    if not out:
        return ""
    return opening + "".join(body+(gap or "\n\n") for body,gap in out[:-1]) + out[-1][0] + (separators[-1] if separators else "")

def basis(p, sid, version=3):
    if version>=3:return st.digest(memory.basis_snapshot(p,sid))
    target = st.get_scene(p, sid) if sid else None
    content = {"scene":{k:v for k,v in (target or {}).items() if k != "text"},
               "approved_canon":[c for c in p["canon"] if c.get("status") == "approved"],
               "knowledge":p["knowledge"],"glossary":p["glossary"],"bible":p["bible"],
               "language":p["language"],"premise":p["idea"]}
    if version >= 2:
        ordered = st.manuscript_order(p["scenes"])
        n = next((i for i,s in enumerate(ordered) if s["id"] == sid), len(ordered))
        content.update(prefix=[(s["id"],s["title"],s["volume"],s["chapter"],s["hash"],s["status"],s.get("summary",""))
                       for s in ordered[:n]], notes=p["notes"], threads=p["threads"],
                       summaries=p["summaries"], style=p["style_profile"], version=2)
    return st.digest(content)

def current_basis(p, proposal):
    if proposal.get("kind") == "outline":
        return planning.structure_hash(p)
    return basis(p, proposal.get("scene_id"), proposal.get("basis_version", 1))

def array(v,n=150):
    if not isinstance(v,list) or len(v)>n:raise ValueError("Provider returned invalid or excessive structured entries.")
    return v
def structured(raw,kind):
    text=raw.strip()
    if text.startswith("\x60\x60\x60"):
        m=re.fullmatch(r"\x60\x60\x60(?:json)?\s*([\s\S]*?)\s*\x60\x60\x60",text,re.I)
        if m:text=m[1]
    try:j=json.loads(text)
    except json.JSONDecodeError:return "notes",{"text":raw,"parse_warning":"Model returned plain text instead of structured JSON; saved as a reviewable note."}
    if not isinstance(j,dict):raise ValueError("Structured provider output must be an object.")
    facts=[]
    for f in array(j.get("facts",[])):
        if not isinstance(f,dict):raise ValueError("Each proposed fact must be an object.")
        card={"title":st.string(f.get("title"),400,True),"body":st.string(f.get("body"),25_000,True),"kind":st.string(f.get("kind") or "fact",100,True)}
        for k,lim in (("subject",500),("relation",500),("object",1600),("evidence",600)):
            if f.get(k):card[k]=st.string(f[k],lim,True)
        facts.append(card)
    out={"text":st.string(j.get("text") or "",100_000),"macro":st.string(j.get("macro") or "",3500),"meso":st.string(j.get("meso") or "",18_000),"facts":facts,
      "issues":[st.string(x,4000,True) for x in array(j.get("issues",[]))],"questions":[st.string(x,4000,True) for x in array(j.get("questions",[]))]}
    if not any(out.values()):raise ValueError("The audit did not contain usable text, facts, or questions.")
    return kind,out
def _repeated_pairs(raw,ctx):
    def pairs(text):
        sentences=[" ".join(x.casefold().split()).strip("«»“”\"'") for x in
                   re.split(r"(?<=[.!?…])\s+|\n+",text[:24_000])]
        clean=[x for x in sentences if x]
        return {(a,b) for a,b in zip(clean,clean[1:]) if min(len(a),len(b))>=18 and len(a)+len(b)>=54}
    candidates=pairs(raw)
    if not candidates:return []
    duplicated=set()
    scenes=set()
    sources=[]
    for x in ctx.get("items",[]):
        if not x.get("included") or not x["id"].startswith(("previous:","match:scene:")):continue
        found=pairs(x["text"])&candidates
        if found:
            duplicated.update(found);sources.append(x["id"])
            sid=x.get("source",{}).get("scene_id")
            if sid:scenes.add(sid)
    return [{"code":"repeats_earlier_sentence_pair","count":len(duplicated),"scene_ids":sorted(scenes),
             "sources":sources}] if duplicated else []


def make(p,ctx,raw,sid=None):
    kind=ctx["kind"];fields={}
    if kind == "outline":
        try:
            return planning.make_outline(p, ctx, planning.parse_outline(raw))
        except (ValueError, TypeError):
            fields["parse_warning"] = "The model did not return valid outline cards. Its reply is a private review note only."
            kind = "notes"; sid = None
    if kind in {"canon","summary"}:
        kind,fields=structured(raw,kind)
        if kind=="notes":raw=fields["text"]
        for f in fields.get("facts",[]):
            if f.get("evidence"):
                source=next((x for x in ctx.get("items",[]) if x.get("included") and
                             not x["id"].startswith("skill:") and f["evidence"] in x["text"]),None)
                f["evidence_status"]="quote_in_preview" if source is not None else "quote_not_in_preview"
                if source is not None:f["evidence_source"]=source["id"]
    quality_warnings=[]
    if kind == "scene":
        raw = st.manuscript_text(raw)
        quality_warnings=_repeated_pairs(raw,ctx)
    before=st.get_scene(p,sid)["text"] if sid and kind=="scene" else ""
    if kind=="scene" and not sid:raise ValueError("Choose a scene before asking for manuscript prose.")
    if kind=="scene" and ctx["mode"] in {"append","continue","continuation"} and before:
        sep="\n\n" if not before.endswith("\n") else "\n" if not before.endswith("\n\n") else ""
        raw=before+sep+raw
    if kind=="scene" and ctx["mode"]=="passage":
        after,changes=passages.replace(st.get_scene(p,sid),ctx,raw)
    elif kind in {"scene","notes"}:after=raw;changes=diff(before,after)
    else:
        changes=[]
        def change(typ,val,meta=None):
            if val:changes.append({"index":len(changes),"type":typ,"old":"","new":val,**({"fact":meta} if meta else {})})
        change("note",fields.get("text",""));change("macro",fields.get("macro",""));change("meso",fields.get("meso",""))
        for f in fields["facts"]:change("fact",f["title"]+"\n"+f["body"],f)
        for q in fields["issues"]:change("issue",q)
        for q in fields["questions"]:change("question",q)
        after="\n\n".join(c["new"] for c in changes)
    return {"id":st.uid(),"scene_id":sid,"role":ctx["role"],"kind":kind,"mode":ctx["mode"],"task":ctx["task"],"provider_id":ctx["provider_id"],
      "model":ctx["model"],"language":ctx["language"],"created_at":st.now(),"before":before,"after":after,"text":after,"changes":changes,
      "paragraphs":paragraphs(after),"status":"pending","base_hash":basis(p,sid),"basis_version":3,"context_hash":ctx["context_hash"],"estimated_tokens":ctx["estimated_tokens"],
      "estimated_cost_usd":ctx["cost_usd"],"revision":p["revision"],
      **({"memory_receipt":{"version":ctx["memory_report"]["version"],"sources":ctx["memory_report"]["selected_sources"][:90],
         "warning_codes":[x["code"] for x in ctx["memory_report"]["warnings"]]}} if ctx.get("memory_report") else {}),**({"parse_warning":fields["parse_warning"]} if fields.get("parse_warning") else {}),
      **({"source_scene_hash":st.get_scene(p,sid)["hash"],"source_scene_revision":st.get_scene(p,sid)["revision"]} if sid else {}),
      "facts":fields.get("facts",[]),"issues":fields.get("issues",[]),"questions":fields.get("questions",[]),"macro":fields.get("macro",""),"meso":fields.get("meso",""),
      "quality_warnings":quality_warnings}
def find(p,proposal_id):
    x=next((x for x in p["proposals"] if x["id"]==st.ident(proposal_id)),None)
    if not x:raise ValueError("Proposal not found.")
    return x
def verify(p,x):
    if x["status"]!="pending":raise ValueError("Proposal already reviewed.")
    if x["base_hash"]!=current_basis(p,x):raise ValueError("Revision conflict. The source scene or approved context changed; regenerate or compare manually.")
def select(changes,selected):
    if selected is None:return set(range(len(changes)))
    if not isinstance(selected,list) or any(type(i) is not int or i<0 or i>=len(changes) for i in selected):raise ValueError("Select valid zero-based change indices.")
    if not selected and changes:raise ValueError("Choose at least one change, or reject the proposal.")
    return set(selected)
def append_note(p,body):p["notes"]=(p["notes"].rstrip()+"\n\n"+body).strip() if p["notes"].strip() else body
def apply(p,x,selected):
    verify(p,x);changes=x["changes"];selected=select(changes,selected)
    if not changes:
        x.update(status="accepted",reviewed_at=st.now(),selected=[]);return
    sid=x["scene_id"];title=st.get_scene(p,sid)["title"] if sid else p["title"]
    if x["kind"]=="scene":
        s=st.get_scene(p,sid);body=patch(x["before"],x["after"],changes,selected)
        s["text"]=st.manuscript_text(body);s["revision"]+=1;s["hash"]=st.digest(s["text"]);s["status"]="review" if s["status"] in {"final","review"} else "draft"
        for key in ("starter", "approved_hash", "approved_at"):
            s.pop(key, None)
    elif x["kind"]=="notes":append_note(p,patch("",x["after"],changes,selected))
    else:
        sm={"id":st.uid(),"scene_id":sid,"title":title,"source_proposal":x["id"],"macro":"","meso":"",
            "source_hash":st.get_scene(p,sid)["hash"] if sid else ""}
        for c in changes:
            if c["index"] not in selected:continue
            t=c["type"]
            if t=="fact":p["canon"].append({"id":st.uid(),**c["fact"],"status":"approved","scene_id":sid or "","source":x["id"],"source_hash":x.get("source_scene_hash","")})
            elif t=="question":p["canon"].append({"id":st.uid(),"title":c["new"][:160],"body":c["new"],"kind":"question","status":"question","scene_id":sid or "","source":x["id"]})
            elif t in {"macro","meso"}:sm[t]=c["new"]
            else:append_note(p,c["new"])
        if sm["macro"] or sm["meso"]:p["summaries"].append(sm)
    x.update(status="accepted" if len(selected)==len(changes) else "partial",reviewed_at=st.now(),selected=sorted(selected))
def assemble(p,picks):
    if not isinstance(picks,list) or not 1<=len(picks)<=500:raise ValueError("Choose paragraphs from the arena.")
    sources=[];texts=[]
    for pick in picks:
        if not isinstance(pick,dict):raise ValueError("Invalid arena selection.")
        src=find(p,pick["proposal_id"]);verify(p,src)
        if src["kind"]!="scene" or (sources and (src["scene_id"],src["base_hash"])!=(sources[0]["scene_id"],sources[0]["base_hash"])):
            raise ValueError("Arena drafts must refer to the same unchanged scene.")
        n=st.number(pick["index"],0,len(src["paragraphs"])-1,True);texts.append(src["paragraphs"][n]);sources.append(src)
    if len({s["id"] for s in sources})>3:raise ValueError("Use up to three drafts.")
    s=sources[0];ctx={k:s[k] for k in ("kind","role","mode","task","provider_id","model","language","context_hash","estimated_tokens")}
    ctx.update(mode="assembly",provider_id="author",model="paragraph assembly",cost_usd=0)
    x=make(p,ctx,"\n\n".join(texts),s["scene_id"]);x["source_proposals"]=list(dict.fromkeys(r["id"] for r in sources));return x

