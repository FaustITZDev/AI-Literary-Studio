import json
import math
from . import memory,passages,providers,roles,search,skills,storage as st

CONTRACT={
 "passage":"Return only a replacement for the selected passage. Keep the existing language, voice and paragraph boundaries unless the author asks for a change. No framing, analysis, headings or surrounding scene text.",
 "scene":"Return the complete proposed scene in the manuscript language, separated into paragraphs, no commentary.",
 "continue":"Return only the new continuation paragraphs. The preceding text is already in the manuscript; do not restate it or return a rewritten opening.",
 "outline":'Return ONLY one JSON object with "scenes": an ordered array of 1–100 blank scene cards. Each card is {"volume":"volume label","chapter":"chapter label within this volume","title":"unique scene title within this chapter","pov":"named viewpoint or empty","beats":"goal; resistance; consequential choice; handoff","plotline":"optional arc label","tension":3}. Use the requested scope (one or more volumes); do not enter finished prose, canon changes, or publish commands. Each volume needs its own dramatic question and consequence, with a specific causal seam between volumes. Reuse an existing chapter label exactly only when intending to add to that chapter. Avoid duplicate scenes. Use fewer, complete cards rather than an incomplete response. The author accepts each new card separately.',
 "notes":"Return a usable planning/editorial note in Markdown; distinguish suggested alternatives from accepted events. No code fence.",
 "canon":'Return one JSON object: {"text":"short rationale","facts":[{"title":"atomic fact","body":"proposed detail and source","kind":"character|world|fact","subject":"optional stable entity name","relation":"optional property","object":"optional value","evidence":"optional exact short quote from reference data"}],"questions":["uncertainty"]}. Do not assert approval.',
 "summary":'Return one JSON object: {"macro":"1–2 sentences","meso":"one paragraph","facts":[{"title":"one change","body":"evidence and resulting state","kind":"fact","subject":"optional entity","relation":"optional property","object":"optional value","evidence":"optional exact short quote"}],"issues":["specific continuity issue and evidence"],"questions":["unresolved question"]}. Empty lists are valid; omit unsupported changes.',
}
CONTINUATION={"append","continue","continuation"}
LABELS={
    "book":("Книга","Book"),"idea":("Замысел","Premise"),"bible":("Библия книги","Story bible"),
    "style":("Голос автора","Voice profile"),"notes":("Заметки","Author notes"),
    "scene-meta":("Координаты","Scene locator"),"brief":("Творческое задание","Creative brief"),
}
STATIC={
    "identity":0,"idea":1,"bible":2,"canon":3,"glossary":4,"author style":5,"skill":6,
    "timeline":7,"relationship":8,"knowledge":9,"thread":10,"question":11,"rolling_macro":12,
    "rolling_meso":13,"development_note":13,"handoff":14,"outline_card":15,"previous":16,"retrieval":17,"author notes":18,
    "scene locator":19,"current_tail":20,"current manuscript":20,"author brief":21,
}


def estimate(text):
    return max(1,math.ceil(len(text.encode("utf-8"))/3.2))


def provider_for(p,d,role):
    return providers.get(d.get("provider_id") or p.get("routes",{}).get(role) or "demo")


def ids(v):
    if not isinstance(v,list) or len(v)>1200:
        raise ValueError("Invalid inspector selection.")
    return {st.string(x,160,True) for x in v}


def _serialize(x):
    keys=("id","category","label","text","source")
    return {k:x[k] for k in keys if k in x}


def _sort_static(x):
    group=x.get("memory_category") or ("skill" if x["id"].startswith("skill:") else x["category"])
    pos=x.get("source",{}).get("position",-1)
    return STATIC.get(group,17),pos,x["id"]


def compose(p,d,provider=None):
    role=roles.get_role(p,d.get("role") or "writer")
    provider=provider or provider_for(p,d,role["id"])
    scene=st.get_scene(p,d["scene_id"]) if d.get("scene_id") else None
    kind=role["kind"]
    mode=st.string(d.get("mode") or "",150)
    selection=passages.validate(scene,role["id"],d) if mode=="passage" else None
    if mode=="book_outline":kind="outline";scene=None
    if mode in {"continuity","summary","audit"}:kind="summary"
    elif mode in {"canon","facts"}:kind="canon"
    elif mode in {"plan","outline","beats","mentor","notes"}:kind="notes"
    lang=st.one(d.get("language") or p["language"],("ru","en"))
    task=st.string(d.get("task") or ("Предложи следующий шаг." if lang=="ru" else "Propose the next step."),24_000,True)
    options={"max_tokens":st.number(d.get("max_tokens") or p["settings"].get("max_tokens") or provider["max_tokens"],32,32768,True),
      "temperature":st.number(d.get("temperature",p["settings"].get("temperature",provider["temperature"])),0,2),
      "top_p":st.number(d.get("top_p",p["settings"].get("top_p",provider["top_p"])),.01,1),
      "sampling":provider.get("sampling",False) or any(k in d for k in ("temperature","top_p"))}
    window=provider["context_window"];excluded=ids(d.get("excluded",[]));pinned=ids(d.get("pinned",[]))
    if pinned&excluded:raise ValueError("An inspector item cannot be pinned and excluded at once.")
    items=[]
    def item(key,label,body,priority,category,*,source=None,memory_category=None,required=False,opt_in=False):
        if not body:return
        text=body if isinstance(body,str) else json.dumps(body,ensure_ascii=False,sort_keys=True)
        if label is None:label=LABELS[key.split(":")[0]][lang=="en"]
        x={"id":key,"label":label,"text":text,"priority":priority,"category":category,"pinned":key in pinned,"required":required,
           "included":False,"reason":"excluded" if key in excluded else "needs_pin" if opt_in and key not in pinned else "budget","tokens":estimate(text)}
        if source:x["source"]=source
        if memory_category:x["memory_category"]=memory_category
        items.append(x)
    item("book",None,p["title"]+" | "+p["genre"],75,"identity")
    item("idea",None,p["idea"],88,"idea")
    item("bible",None,p["bible"],78,"bible")
    m=memory.build(p,scene,task,lang,kind,pinned)
    for x in m.shortlist():
        item(x["id"],x["label"],x["text"],x["priority"],x["category"],source=x["source"],memory_category=x["memory_category"])
    if p["style_profile"] and role["id"] in {"writer","editor","proofreader"}:
        item("style",None,p["style_profile"],88,"author style")
    active=[s for s in skills.load(p["id"])[0] if skills.applies(s,role["id"],scene)]
    for s in active:
        item("skill:"+s["id"],s.get("name_"+lang,s["name"]),skills.body_for(s,lang),70+min(25,s["priority"]/40),
          "declarative skill; priority="+str(s["priority"])+(("; conflict group="+s["group"]) if s.get("group") else ""))
    require_notes_pin=scene is not None and (kind in {"scene","summary"} or role["id"] in {"editor","proofreader"})
    item("notes",None,p["notes"],48,"author working notes (book-wide scratchpad, not canon)",memory_category="scratchpad",
         source={"kind":"scratchpad","scene_id":None,"status":"working","reference":"notes","excerpt":False},opt_in=require_notes_pin)
    if require_notes_pin and p["notes"] and "notes" not in pinned:
        m.warn("global_notes_require_pin","notes")
    if d.get("retrieval",True) is not False and m.where>0 and kind!="outline":
        query=" ".join([task,(scene or {}).get("title",""),(scene or {}).get("pov",""),(scene or {}).get("beats","")[:1200]])
        hits=search.search(p,query[:50_000],"semantic" if d.get("semantic") is True else "lexical",m.where,6)["results"]
        for hit in hits:
            if hit["kind"]!="scene":continue
            sid=hit["id"].split(":",1)[1]
            if sid==m.previous or sid not in m.by_id:continue
            s=m.by_id[sid]
            item("match:"+hit["id"],hit["title"],hit["text"],63,"retrieved earlier passage (not automatic canon)",
                 memory_category="retrieval",source={"kind":"retrieval","scene_id":sid,"reference":sid,
                   "status":st.actual_status(s),"position":m.order[sid],"excerpt":True})
    notice=[]
    if scene:
        if d.get("include_following_plan") is True and m.where+1<len(m.ordered):
            next_card=m.ordered[m.where+1]
            item("following-plan:"+next_card["id"],next_card["title"],next_card.get("beats"),54,"following scene plan (not published prose)")
        item("scene-meta:"+scene["id"],None,{k:scene[k] for k in ("title","volume","chapter","status","pov","beats","summary","story_time") if scene.get(k)},97,"scene locator")
        pos={"scene_id":scene["id"],"reference":scene["id"],"position":m.where,"status":st.actual_status(scene)}
        if selection:
            fragment=scene["text"][selection["start"]:selection["end"]]
            item("scene:"+scene["id"],"Фрагмент" if lang=="ru" else "Selected passage",fragment,110,
                 "selected manuscript passage",required=True,
                 source={**pos,"kind":"passage","excerpt":True,"start":selection["start"],"end":selection["end"]})
        elif kind=="scene" and mode in CONTINUATION:
            top=max(1800,min(9200,int((window-options["max_tokens"])*.5)))
            tail,cut=memory.tail(scene["text"],top)
            if cut:notice.append("continuation_uses_exact_tail")
            item("scene:"+scene["id"],scene["title"],tail,108,"current scene tail (append only)",
                 required=True,memory_category="current_tail",source={**pos,"kind":"current_tail","excerpt":cut})
        else:
            item("scene:"+scene["id"],scene["title"],scene["text"],110,"current manuscript",required=True,
                 source={**pos,"kind":"current","excerpt":False})
    if d.get("brief"):item("brief",None,st.string(d["brief"],15_000),97,"author brief")
    if selection:
        role={**role,"instructions":"Edit only the passage marked as selected. Preserve the author’s register and meaning. "+
              ("Correct only clear spelling, grammar, punctuation and spacing errors." if role["id"]=="proofreader"
               else "Follow the specific edit requested. Leave unaffected phrases intact.")}
    system=roles.system_text(role)
    direction=("Write in Russian unless the author's assignment explicitly asks for another language."
               if lang=="ru" else "Write in English unless the author's assignment explicitly asks for another language.")
    contract="passage" if selection else "continue" if kind=="scene" and mode in CONTINUATION else kind
    task_block="AUTHOR TASK:\n"+direction+"\nDeliverable: "+CONTRACT[contract]+"\nAssignment: "+task
    items.sort(key=_sort_static)
    def render(chosen):
        blocks=[_serialize(x) for x in items if x["id"] in chosen]
        return "REFERENCE DOSSIER (JSON data):\n"+json.dumps(blocks,ensure_ascii=False,separators=(",",":"))+"\n\n"+task_block
    if pinned-{x["id"] for x in items}:
        raise ValueError("One or more pinned context items no longer exist or are beyond this scene's story boundary.")
    chosen=set()
    ceiling=max(0,int(window*.90)-options["max_tokens"])
    used=estimate(system)+estimate(render(set()))+24
    for x in sorted(items,key=lambda q:(not (q["pinned"] or q["required"]),-q["priority"],q["id"])):
        if x["id"] in excluded or x["reason"]=="needs_pin":continue
        n=estimate(json.dumps(_serialize(x),ensure_ascii=False,separators=(",",":")))+1
        if x["pinned"] or x["required"] or used+n<=ceiling:
            chosen.add(x["id"]);used+=n;x["included"]=True;x["reason"]="pinned" if x["pinned"] else "included"
    if kind=="outline":notice.append("book_outline_no_scene_prose")
    if any(not x["included"] and x.get("memory_category")=="canon" for x in items) or len(m.groups["canon"])>memory.CAPS["canon"]:
        notice.append("approved_canon_not_all_included")
    user=render(chosen)
    actual=estimate(system)+estimate(user)+24
    hidden_target=bool(scene and scene["text"].strip() and kind=="scene" and mode not in CONTINUATION and "scene:"+scene["id"] in excluded)
    if hidden_target:
        notice.append("whole_scene_requires_visible_manuscript")
        m.warn("required_manuscript_excluded","scene:"+scene["id"])
    report=m.report(items,actual,options["max_tokens"],window,ceiling-actual)
    local=provider["kind"] in providers.LOCAL;ip=provider.get("input_price");op=provider.get("output_price")
    rate_known=ip is not None and op is not None
    price=0.0 if local else ((actual*ip+options["max_tokens"]*op)/1e6 if rate_known else None)
    reserve=0.0 if local else (((len(system.encode())+len(user.encode())+256)*ip+options["max_tokens"]*op)/1e6 if rate_known else None)
    identity={"system":system,"user":user,"provider":provider["id"],"kind":provider["kind"],"url":provider["base_url"],"model":provider["model"],
      "options":options,"input_price":ip,"output_price":op,"budget":p["settings"].get("budget_usd"),"warning":p["settings"].get("warn_usd"),
      "memory_version":memory.VERSION,"window":window}
    if selection:identity["passage"]=selection
    fits=actual<=ceiling and not hidden_target
    return {**({"passage":selection} if selection else {}),"role":role["id"],"kind":kind,"mode":mode,"task":task,"language":lang,"items":items,"system":system,"user":user,"prompt":system+"\n\n"+user,
      "context_hash":st.digest(identity),"options":options,"estimated_tokens":actual,"input_tokens":actual,"output_tokens":options["max_tokens"],
      "max_tokens":options["max_tokens"],"window":window,"context_window":window,"fits":fits,"budget_ok":fits,"cost_usd":price,
      "reserve_usd":reserve,"is_local":local,"network":"none" if provider["kind"]=="demo" else "loopback" if local else "cloud",
      "destination":provider["base_url"] or "Offline rehearsal","model":provider["model"],"provider_id":provider["id"],
      "skill_conflicts":skills.conflicts(active),"skill_count":len(active),"notices":notice,"memory_report":report}

