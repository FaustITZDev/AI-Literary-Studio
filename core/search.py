from collections import Counter,defaultdict
from contextlib import closing
import json,math,os,re,sqlite3,threading,zlib
from . import storage as st
WORD=re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*",re.UNICODE)
STOP=set("a an the and or to of in on with was were for is are as at by from be it that this not he she it they you и в во на под над из что как это а но он она они её его для где или от за к не по с со у я ты".split())
def tokens(txt):return [t for t in (w.casefold() for w in WORD.findall(txt)) if len(t)>1 and t not in STOP][:150_000]
def scorevec(word):
    b=zlib.crc32(word.encode());return b%96,1 if b&0x80000000 else -1
def cosine(a,b):
    if not a or not b:return 0
    return sum(v*b.get(k,0) for k,v in a.items())/((sum(v*v for v in a.values())*sum(v*v for v in b.values()))**.5 or 1)
def documents(p):
    for i,s in enumerate(st.manuscript_order(p["scenes"])):yield "scene:"+s["id"],s["title"],s["text"],i,s["status"]
    for c in p["canon"]:yield "canon:"+c["id"],c.get("title",""),c.get("body",""),-1,c.get("status","draft")
def chunks(body):
    if not body:return [""]
    spans=[];start=0
    while start<len(body):
        end=min(start+1800,len(body))
        if end<len(body):
            cut=max(body.rfind("\n",start+900,end),body.rfind(" ",start+900,end))
            if cut>start:end=cut+1
        spans.append(body[start:end]);start=end
    return spans
def prepare(p,db):
    docs=list(documents(p));sig=st.digest([(i,t,st.digest(b),o,s) for i,t,b,o,s in docs])
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    if db.execute("SELECT value FROM meta WHERE key='signature'").fetchone()==(sig,):return
    with db:
        db.execute("DROP TABLE IF EXISTS passages")
        db.execute("CREATE TABLE passages(id INTEGER PRIMARY KEY,record TEXT,title TEXT,body TEXT,ord INTEGER,status TEXT)")
        db.execute("DROP TABLE IF EXISTS ft")
        fts=True
        try:db.execute("CREATE VIRTUAL TABLE ft USING fts5(title, body, tokenize='unicode61')")
        except sqlite3.OperationalError:fts=False
        for key,title,body,order,status in docs:
            for part in chunks(body):
                row=db.execute("INSERT INTO passages(record,title,body,ord,status) VALUES(?,?,?,?,?)",(key,title,part,order,status))
                if fts:db.execute("INSERT INTO ft(rowid,title,body) VALUES(?,?,?)",(row.lastrowid,title,part))
        db.execute("DELETE FROM meta")
        db.executemany("INSERT INTO meta VALUES(?,?)",[("signature",sig),("fts5","1" if fts else "0")])
        db.execute("DROP TABLE IF EXISTS vectors");db.execute("DROP TABLE IF EXISTS words")
def vectors(db):
    if db.execute("SELECT value FROM meta WHERE key='vectors'").fetchone():return
    totals=Counter()
    for title,body in db.execute("SELECT title,body FROM passages"):totals.update(set(tokens(title+" "+body)))
    top={w for w,n in totals.most_common(6000)};window=defaultdict(Counter)
    docs=db.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
    for title,body in db.execute("SELECT title,body FROM passages"):
        seq=[w for w in tokens(title+" "+body) if w in top]
        for i,w in enumerate(seq):
            for other in seq[max(0,i-2):i]+seq[i+1:i+3]:
                if other!=w:
                    dim,sign=scorevec(other);window[w][dim]+=sign
    vec={}
    for w in top:
        dim,sign=scorevec(w);c=window[w];norm=(sum(v*v for v in c.values())**.5 or 1)
        v={k:round(x/norm,4) for k,x in c.items() if x};v[dim]=v.get(dim,0)+.65*sign;vec[w]=v
    with db:
        db.execute("CREATE TABLE words(term TEXT PRIMARY KEY,weights TEXT,idf REAL)")
        db.execute("CREATE TABLE vectors(id INTEGER PRIMARY KEY,weights TEXT)")
        db.executemany("INSERT INTO words VALUES(?,?,?)",[(w,json.dumps(v),math.log(1+(1+docs)/(1+totals[w]))) for w,v in vec.items()])
        for row,title,body in db.execute("SELECT id,title,body FROM passages"):
            v=Counter()
            for w,n in Counter(tokens(title+" "+body)).items():
                if w not in vec:continue
                scale=(1+math.log(n))*math.log(1+(1+docs)/(1+totals[w]))
                for dim,x in vec[w].items():v[dim]+=scale*x
            db.execute("INSERT INTO vectors VALUES(?,?)",(row,json.dumps(v)))
        db.execute("INSERT OR REPLACE INTO meta VALUES('vectors','1')")
def run(p,query,mode,before,limit):
    with closing(sqlite3.connect(st.safe_child(st.project_dir(p["id"]),"index.sqlite3"),timeout=5)) as db:
        prepare(p,db);terms=list(dict.fromkeys(tokens(query)))[:25]
        if not terms:return [],mode
        allowed=" AND (p.ord < ? OR (p.ord=-1 AND p.status='approved'))" if before is not None else ""
        args=[before] if before is not None else [];scores={}
        if db.execute("SELECT value FROM meta WHERE key='fts5'").fetchone()==("1",):
            q=" OR ".join('"'+term+'"' for term in terms)
            for i,score in db.execute("SELECT p.id,bm25(ft,3.0,1.0) FROM ft JOIN passages p ON p.id=ft.rowid WHERE ft MATCH ?"+allowed+" ORDER BY 2 LIMIT 100",(q,*args)):scores[i]=abs(score)
        else:
            for i,t,b in db.execute("SELECT p.id,p.title,p.body FROM passages p WHERE 1"+allowed,args):
                v=sum((t+" "+b).casefold().count(w) for w in terms)
                if v:scores[i]=v
        if mode=="semantic":
            vectors(db);qvec=Counter()
            for term in terms:
                r=db.execute("SELECT weights,idf FROM words WHERE term=?",(term,)).fetchone()
                if r:
                    for k,v in json.loads(r[0]).items():qvec[k]+=v*r[1]
            peak=max(scores.values(),default=1) or 1;scores={k:.40*v/peak for k,v in scores.items()}
            if qvec:
                for i,vec in db.execute("SELECT p.id,v.weights FROM passages p JOIN vectors v ON v.id=p.id WHERE 1"+allowed,args):
                    c=cosine(qvec,json.loads(vec))
                    if c>.12:scores[i]=scores.get(i,0)+.6*c
        res=[];seen=set()
        for row in sorted(scores,key=lambda k:-scores[k]):
            rid,title,b,o,s=db.execute("SELECT record,title,body,ord,status FROM passages WHERE id=?",(row,)).fetchone()
            if rid in seen:continue
            seen.add(rid);res.append({"id":rid,"title":title,"text":b,"kind":rid.split(":")[0],"score":round(scores[row],6),"order":o,"status":s})
            if len(res)>=limit:break
        return res,mode
INDEX_LOCK=threading.Lock()
PROJECT_LOCKS={}

def _index_lock(p):
    key=st.project_dir(p["id"])
    with INDEX_LOCK:
        return PROJECT_LOCKS.setdefault(key,threading.RLock())

def search(p,query,mode="lexical",before=None,limit=15):
    st.one(mode,("lexical","semantic"));st.string(query,50_000)
    with _index_lock(p):
        try:result,actual=run(p,query,mode,before,limit)
        except sqlite3.DatabaseError as exc:
            path=st.safe_child(st.project_dir(p["id"]),"index.sqlite3")
            if "locked" in str(exc).casefold():raise ValueError("Search index is busy. Try again.") from None
            if path.exists():os.replace(path,st.safe_child(st.project_dir(p["id"]),"index.old-"+st.uid()+".sqlite3"))
            result,actual=run(p,query,mode,before,limit)
    return {"results":result,"mode":actual}

def rebuild(p,semantic=False):
    with _index_lock(p):
        path=st.safe_child(st.project_dir(p["id"]),"index.sqlite3")
        if path.exists():path.unlink()
        search(p,"index","semantic" if semantic else "lexical")
    return {"ok":True,"scene_count":len(p["scenes"])}
