from __future__ import annotations

from collections import Counter,defaultdict
from dataclasses import dataclass,field
from functools import lru_cache
import re
import unicodedata
from . import search,storage as st

VERSION = "long-book-1"
CAPS = {"canon":80,"glossary":48,"knowledge":56,"relationship":44,"thread":44,"timeline":44,
        "rolling_macro":32,"rolling_meso":16,"development_note":16,"question":20,"outline_card":60,"previous":3,"handoff":4}
CLOSED = {"closed","resolved","rejected","paid"}
EXCLUDED_STATES = {"draft","proposed","rejected","question"}
IDENTITY = ("id","title","volume","chapter","hash","status","pov","beats","summary","story_time")
POSSIBLE_NAME = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*",re.UNICODE)


def _tidy(value):
    return " ".join(unicodedata.normalize("NFC",str(value or "")).casefold().replace("ё","е").split())


def _word_keys(word):
    if len(word)>=6:
        return word,word[:5]
    return (word,)


@lru_cache(maxsize=1536)
def _features(snippet):
    result=set()
    for word in search.tokens(snippet):
        result.update(_word_keys(_tidy(word)))
    return frozenset(result)


def _term(str_value):
    return _features(str(str_value)[:2400])


def descriptor(s):
    return {k:s[k] for k in ("id","title","volume","chapter","pov","story_time") if s.get(k)}


def tail(text,max_chars=2600):
    text=text.rstrip()
    if len(text)<=max_chars:
        return text,False
    limit=len(text)-max_chars
    cut=text.find("\n\n",limit)
    if cut!=-1 and len(text)-cut>max_chars//3:
        return text[cut+2:].lstrip(),True
    word=text.find(" ",limit)
    offset=word+1 if word!=-1 and word-limit<120 else limit
    return text[offset:].lstrip(),True


def excerpt(text,limit=3400):
    if len(text)<=limit:
        return text,False
    cut=max(text.rfind("\n\n",0,limit),text.rfind(". ",0,limit)+1)
    if cut<limit//2:
        cut=max(text.rfind(" ",0,limit),limit-150)
    return text[:cut].rstrip(),True


@dataclass
class Memory:
    book: dict
    scene: dict|None
    task: str
    lang: str
    mode: str
    pinned: set
    groups: dict = field(default_factory=lambda:defaultdict(list))
    warnings: dict = field(default_factory=lambda:defaultdict(list))

    def __post_init__(self):
        self.ordered=st.manuscript_order(self.book["scenes"])
        self.order={s["id"]:i for i,s in enumerate(self.ordered)}
        self.by_id={s["id"]:s for s in self.ordered}
        self.proposals={q["id"]:q for q in self.book["proposals"]}
        self.where=self.order[self.scene["id"]] if self.scene is not None else len(self.ordered)
        self.scope="scene" if self.scene else "book"
        current=self.scene or {}
        self.focus=_term(" ".join([self.task[:1000],current.get("title",""),current.get("beats","")[:700],current.get("pov",""),current.get("plotline","")]))
        self.cast=_term(" ".join([current.get("pov",""),current.get("title",""),current.get("plotline","")]))
        self.previous=None
        self.prior_volume=None

    def warn(self,name,ident):
        self.warnings[name].append(ident)

    def locate(self,row,key,field="scene_id"):
        sid=row.get(field)
        if not sid:
            return -1
        if sid not in self.order:
            self.warn("dangling_anchor",key)
            return None
        index=self.order[sid]
        if index>self.where:
            self.warn("future_anchor_withheld",key)
            return None
        return index

    def earlier(self,row,key):
        i=self.locate(row,key)
        return i if i is not None and i<self.where else None

    def rank(self,head,body,p=None):
        keys=_term(head)|_term(body)
        focus=min(14,2*len(self.focus&keys))+min(10,4*len(self.cast&keys))
        if p is None or p<0:
            return focus
        return focus+max(0,7-(self.where-p)//2)

    def add(self,key,cat,label,body,priority,category,*,sid=None,status="",reference="",position=None,clipped=False):
        if not body:
            return
        if not isinstance(body,str):
            body="\n".join(f"{k}: {v}" for k,v in body.items() if v not in (None,"",[]))
        value,cut=excerpt(body) if cat not in {"previous","handoff"} else (body,False)
        if clipped or cut:
            self.warn("source_excerpt",key)
        src={"kind":cat,"scene_id":sid,"status":status,"reference":reference,
             "excerpt":bool(clipped or cut)}
        if position is not None:
            src["position"]=position
        if sid in self.by_id:
            src.update({k:v for k,v in descriptor(self.by_id[sid]).items() if k in {"title","volume","chapter","story_time"}})
        self.groups[cat].append({"id":key,"category":category,"label":label,"text":value,"priority":priority,
                                 "source":src,"memory_category":cat})

    def latest_summaries(self):
        newest={}
        for sm in reversed(self.book["summaries"]):
            sid=sm.get("scene_id")
            if not sid:
                continue
            key="summary:"+sm["id"]
            pos=self.earlier(sm,key)
            if pos is None:
                continue
            s=self.by_id[sid]
            if sm.get("source_hash") and sm["source_hash"]!=s["hash"]:
                self.warn("stale_summary_withheld",key)
                continue
            if sid in newest:
                continue
            status="verified_scene_hash" if sm.get("source_hash") else "legacy_unverified"
            if status=="legacy_unverified":
                self.warn("summary_without_source_hash",key)
            newest[sid]=(sm,pos,status)
        return newest

    def evidence(self):
        conflicts=defaultdict(list)
        for c in self.book["canon"]:
            approved=c.get("status")=="approved"
            if not approved and not (c.get("status")=="question" and self.mode in {"outline","summary"}):
                continue
            key=("canon:" if approved else "question:")+c["id"]
            pos=self.locate(c,key)
            if pos is None:
                continue
            cat="canon" if approved else "question"
            origin=self.proposals.get(c.get("source",""))
            changed=bool(origin and origin.get("source_scene_hash") and origin.get("scene_id") in self.by_id
                         and origin["source_scene_hash"]!=self.by_id[origin["scene_id"]]["hash"])
            if changed:
                self.warn("approved_fact_source_changed",key)
            body=c.get("body","")
            named={"subject":c.get("subject"),"relation":c.get("relation"),"object":c.get("object")}
            if any(named.values()):
                body=body+"\n"+"\n".join(f"{k}: {v}" for k,v in named.items() if v)
            established_here=approved and self.scene is not None and pos==self.where
            if changed:
                catdesc="approved canon (source scene edited after approval; fact remains author-approved)"
            elif established_here:
                catdesc="approved canon anchored to the target scene (do not treat as known at entry)"
            elif approved and c.get("kind") in {"event","timeline","chronology"}:
                catdesc="approved canon (timeline event)"
            else:
                catdesc="approved canon" if approved else "open question (not a fact)"
            ref=c.get("source") if origin else c["id"]
            self.add(key,cat,c["title"],body,(78 if approved else 56)+self.rank(c["title"],body,pos),catdesc,
                     sid=c.get("scene_id"),position=pos,status="approved" if approved else "open",reference=ref)
            if approved and all(named.values()):
                conflicts[(_tidy(named["subject"]),_tidy(named["relation"]),c.get("scene_id"))].append((key,_tidy(named["object"])))
        for rows in conflicts.values():
            if len({v for _,v in rows})>1:
                for key,_ in rows:self.warn("possible_fact_collision",key)

        for g in self.book["glossary"]:
            term=g.get("term") or g.get("title") or ("Термин" if self.lang=="ru" else "Term")
            self.add("glossary:"+g["id"],"glossary",term,
                     {k:g[k] for k in ("term","definition","body","forms","notes") if g.get(k)},74+self.rank(term,g),
                     "author glossary (preferred names and inflections)",status="author",reference=g["id"])

        for k in self.book["knowledge"]:
            if k.get("status") in EXCLUDED_STATES:
                continue
            key="knowledge:"+k["id"]
            pos=self.locate(k,key)
            if pos is None:
                continue
            until=k.get("until_scene_id")
            if until and until not in self.by_id:
                self.warn("dangling_anchor",key)
                continue
            if until and self.where>self.order[until]:
                continue
            gaining=self.scene is not None and pos==self.where
            if gaining:
                self.warn("reveal_in_target",key)
            label=k.get("character") or ("Знание" if self.lang=="ru" else "Knowledge")
            body={j:k[j] for j in ("character","fact","title","body","when") if k.get(j)}
            if gaining:
                body["boundary"]="First revealed during this scene. The character must not act on it before that moment."
            else:
                body["boundary"]="The named character knows this by this point. It is not shared with other characters by default."
            self.add(key,"knowledge",label,body,79+self.rank(label,k,pos),("knowledge gained in target scene" if gaining else "character knowledge at this scene"),
                     sid=k.get("scene_id"),position=pos,status="reveal_here" if gaining else "known",reference=k["id"])

        for r in self.book["relationships"]:
            if r.get("status") in EXCLUDED_STATES:
                continue
            key="relation:"+r["id"]
            pos=self.locate(r,key)
            if pos is None:
                continue
            pair=" → ".join([r.get("from") or r.get("source") or "",r.get("to") or r.get("target") or ""]).strip(" →")
            if not pair:
                continue
            rel=r.get("relation") or r.get("label") or r.get("body")
            self.add(key,"relationship",pair,{"named relationship":pair,"state":rel},75+self.rank(pair,r,pos),
                     "author relationship (scope to named people and stage)",sid=r.get("scene_id"),position=pos,status="author",reference=r["id"])

        for row in self.book.get("timeline",[]):
            if row.get("status") in EXCLUDED_STATES:
                continue
            key="event:"+row["id"]
            pos=self.locate(row,key)
            if pos is None:
                continue
            self.add(key,"timeline",row.get("title") or row.get("date") or ("Событие" if self.lang=="ru" else "Event"),
                     {k:row[k] for k in ("title","date","body","actors","place") if row.get(k)},75+self.rank(row.get("title"),row,pos),
                     "author timeline (story time, not permission to reveal a future scene)",sid=row.get("scene_id"),
                     position=pos,status=row.get("status","author"),reference=row["id"])

        for t in self.book["threads"]:
            if t.get("status") in CLOSED:
                continue
            key="thread:"+t["id"]
            pos=self.locate(t,key)
            if pos is None:
                continue
            due=t.get("due_scene_id")
            schedule=self.order.get(due) if due else None
            if due and schedule is None:
                self.warn("dangling_anchor",key)
            overdue=self.scene is not None and schedule is not None and schedule<self.where
            here=self.scene is not None and schedule==self.where
            if overdue:
                self.warn("thread_overdue",key)
            if here:
                self.warn("thread_due_here",key)
            title=t.get("title") or ("Сюжетная нить" if self.lang=="ru" else "Plot thread")
            body={k:t[k] for k in ("body","setup","kind") if t.get(k)}
            body["state"]="still open"
            if overdue or here:
                body["checkpoint"]="unresolved; its expected payoff point is earlier" if overdue else "unresolved; author planned to address it here"
            self.add(key,"thread",title,body,(86 if overdue or here else 66)+self.rank(title,body,pos),"unresolved plot promise (not a resolved event)",
                     sid=t.get("scene_id"),position=pos,status="overdue" if overdue else "due_here" if here else "open",reference=t["id"])

    def development(self):
        for q in reversed(self.book["proposals"]):
            if q.get("kind")!="notes" or q.get("status") not in {"accepted","partial"} or q.get("role") not in {
                "mentor","outliner","worldbuilder","character","screenwriter"
            }:
                continue
            sid=q.get("scene_id")
            if self.scene is not None and not sid:
                self.warn("global_development_not_auto_sent","development:"+q["id"])
                continue
            key="development:"+q["id"]
            pos=self.locate(q,key)
            if pos is None:
                continue
            choose=q.get("selected")
            if choose is None:
                choose=[r["index"] for r in q.get("changes",[])] if q["status"]=="accepted" else []
            allow=set(choose)
            accepted=[r["new"] for r in q.get("changes",[]) if r.get("index") in allow and r.get("new")]
            if not accepted:
                continue
            text="\n\n".join(accepted)
            label=("Согласованный план" if self.lang=="ru" else "Accepted planning note")
            if sid in self.by_id:
                label+=" · "+self.by_id[sid]["title"]
            rank=99 if pos==self.where else 78+self.rank(label,text,pos)
            self.add(key,"development_note",label,text,rank,"accepted scene plan (not proof that planned events occurred)",
                     sid=sid,position=pos,status="accepted_plan",reference=q["id"])

    def rolling(self):
        ss=self.latest_summaries()
        for sid,(sm,pos,status) in ss.items():
            label=sm.get("title") or self.by_id[sid]["title"]
            if sm.get("macro"):
                self.add("macro:"+sm["id"],"rolling_macro",label,sm["macro"],72+self.rank(label,sm["macro"],pos),
                         "accepted macro summary" if status=="verified_scene_hash" else "accepted legacy macro summary (text version unverified)",
                         sid=sid,position=pos,status=status,reference=sm["id"])
            if sm.get("meso"):
                n=self.where-pos
                self.add("summary:"+sm["id"],"rolling_meso",label,sm["meso"],(86 if n<=2 else 68)+self.rank(label,sm["meso"],pos),
                         "accepted meso summary" if status=="verified_scene_hash" else "accepted legacy meso summary (text version unverified)",
                         sid=sid,position=pos,status=status,reference=sm["id"])
        if self.mode=="outline":
            for sc in self.ordered:
                pos=self.order[sc["id"]]
                self.add("outline:"+sc["id"],"outline_card",sc["title"],{**descriptor(sc),"status":sc["status"],"beats":sc.get("beats","")},
                         68+self.rank(sc["title"],sc.get("beats",""),None),"existing scene card (no manuscript text)",
                         sid=sc["id"],position=pos,status=st.actual_status(sc),reference=sc["id"])
            return
        prior=self.ordered[:self.where]
        actual=[s for s in prior if s["text"].strip()]
        if actual:
            previous=actual[-1]
            self.previous=previous["id"]
            snippet,cut=tail(previous["text"])
            status=st.actual_status(previous)
            self.add("previous:"+previous["id"],"previous",previous["title"],snippet,103,
                     "preceding manuscript ending (working draft is not approved canon)" if status!="final" else "preceding approved scene ending",
                     sid=previous["id"],position=self.order[previous["id"]],status=status,reference=previous["id"],clipped=cut)
            if self.scene and prior and previous["id"]!=prior[-1]["id"]:
                self.warn("intervening_empty_scene",prior[-1]["id"])
            if previous.get("summary"):
                self.add("author-summary:"+previous["id"],"previous",previous["title"],previous["summary"],91,
                         "author-written scene summary (not a substitute for the scene ending)",
                         sid=previous["id"],position=self.order[previous["id"]],status="author",reference=previous["id"])
        if self.scene and prior:
            vv=self.scene["volume"]
            preceding=next((x for x in reversed(prior) if x["volume"]!=vv),None)
            if preceding and self.where-self.order[preceding["id"]]<=5:
                last=next((x for x in reversed(prior) if x["volume"]==preceding["volume"] and x["text"].strip()),None)
                anchor=last or preceding
                sid=anchor["id"];self.prior_volume=sid
                anchor_text={"previous volume":anchor["volume"],"handoff scene":anchor["title"]}
                if sid in ss:
                    sm,_,_=ss[sid]
                    anchor_text["accepted handoff"]=sm.get("macro") or sm.get("meso")
                elif anchor.get("summary"):
                    anchor_text["author handoff note"]=anchor["summary"]
                elif last and sid!=self.previous:
                    anchor_text["ending extract"]=tail(last["text"],1000)[0]
                elif not last:
                    anchor_text["planned handoff (not yet written)"]=anchor.get("beats")
                else:
                    anchor_text["evidence"]="Use the preceding manuscript ending included separately."
                self.add("volume-handoff:"+sid,"handoff",anchor["title"],anchor_text,101,"prior volume handoff; carry consequences, not exposition",
                         sid=sid,position=self.order[sid],status=st.actual_status(anchor),reference=sid)
            prev_chapter=next((x for x in reversed(prior) if x["volume"]==vv and x["chapter"]!=self.scene["chapter"] and x.get("summary") and x["id"]!=self.previous),None)
            if prev_chapter:
                sid=prev_chapter["id"]
                self.add("chapter-handoff:"+sid,"handoff",prev_chapter["title"],prev_chapter["summary"],82,"previous chapter handoff in author notes",
                         sid=sid,position=self.order[sid],status="author",reference=sid)

    def shortlist(self):
        result=[]
        for cat,rows in self.groups.items():
            limited=sorted(rows,key=lambda a:(a["id"] not in self.pinned,-a["priority"],a["id"]))
            cap=max(CAPS.get(cat,24),sum(1 for x in rows if x["id"] in self.pinned))
            if len(rows)>cap:
                for x in limited[cap:]:
                    self.warn("catalog_not_shortlisted",x["id"])
            result.extend(limited[:cap])
        return result

    def report(self,items,input_tokens,output_tokens,window,remaining):
        grouped={}
        counted=Counter(x.get("memory_category") for x in items if x.get("included"))
        visible=Counter(x.get("memory_category") for x in items)
        hidden=defaultdict(list)
        for x in items:
            if x.get("source") and not x["included"]:
                hidden[x["reason"]].append(x["id"])
        for cat,rows in self.groups.items():
            grouped[cat]={"available":len(rows),"included":counted[cat],"omitted":len(rows)-counted[cat],
                          "visible":visible[cat]}
        for cat in ("retrieval","current_tail","scratchpad"):
            if visible[cat]:
                grouped[cat]={"available":visible[cat],"included":counted[cat],"omitted":visible[cat]-counted[cat],"visible":visible[cat]}
        notices={k:list(dict.fromkeys(v)) for k,v in self.warnings.items()}
        for reason,values in hidden.items():
            notices["context_"+reason]=values
        if remaining<0:
            notices["mandatory_context_too_large"]=[x["id"] for x in items if x.get("required") or x.get("pinned")]
        return {
            "version":VERSION,"scope":self.scope,"scene_id":self.scene["id"] if self.scene else None,
            "coverage":grouped,"warnings":[{"code":k,"count":len(v),"ids":v[:50]} for k,v in sorted(notices.items())],
            "handoff":{"previous_scene_id":self.previous,"prior_volume_scene_id":self.prior_volume},
            "selected_sources":[{"id":x["id"],"category":x.get("memory_category",x["category"]),"label":x["label"],
                                 **{k:x["source"].get(k) for k in ("scene_id","status","reference","excerpt")}}
                                for x in items if x.get("source") and x["included"]],
            "tokens":{"input":input_tokens,"output":output_tokens,"window":window,"remaining":remaining},
        }


def build(p,scene,task,lang,mode,pinned):
    m=Memory(p,scene,task,lang,mode,pinned)
    m.evidence()
    m.development()
    m.rolling()
    return m


def basis_snapshot(p,scene_id):
    ordered=st.manuscript_order(p["scenes"])
    order={s["id"]:i for i,s in enumerate(ordered)}
    target=st.get_scene(p,scene_id) if scene_id is not None else None
    n=order[scene_id] if target is not None else len(ordered)
    def visible(row):
        return not row.get("scene_id") or order.get(row["scene_id"],n+1)<=n
    row_filter={"canon":lambda x:x.get("status") in {"approved","question"} and visible(x),
                "summaries":lambda x:visible(x) and x.get("scene_id")!=scene_id}
    return {
        "memory_version":VERSION,
        "target":{k:target.get(k) for k in IDENTITY+("revision","outline_source")} if target else None,
        "ordered_sources":[{k:s.get(k) for k in IDENTITY} for s in ordered[:n]],
        **{key:[row for row in p.get(key,[]) if row_filter.get(key,visible)(row)]
           for key in ("canon","knowledge","relationships","timeline","threads","summaries","glossary")},
        "accepted_development":[(q["id"],q["status"],q.get("selected"),q.get("scene_id"))
            for q in p["proposals"] if visible(q) and q.get("kind")=="notes"
            and q.get("status") in {"accepted","partial"}],
        **{key:p.get(key) for key in ("title","language","idea","bible","notes","style_profile","skill_presets")},
    }

