import email.utils, http.client, io, ipaddress, json, re, socket, ssl, threading, time
from urllib.parse import urlsplit,urlunsplit,quote
from . import errors,storage as st,vault

PRESETS=[
 {"kind":"demo","name":"Offline rehearsal / Локальный пример","base_url":"","model":"deterministic-template"},
 {"kind":"local","name":"LM Studio / llama.cpp (OpenAI-compatible)","base_url":"http://127.0.0.1:1234/v1","model":""},
 {"kind":"ollama","name":"Ollama","base_url":"http://127.0.0.1:11434","model":""},
 {"kind":"openai","name":"OpenAI","base_url":"https://api.openai.com/v1","model":""},
 {"kind":"anthropic","name":"Anthropic","base_url":"https://api.anthropic.com/v1","model":""},
 {"kind":"gemini","name":"Google Gemini","base_url":"https://generativelanguage.googleapis.com/v1beta","model":""},
 {"kind":"openrouter","name":"OpenRouter","base_url":"https://openrouter.ai/api/v1","model":""},
 {"kind":"deepseek","name":"DeepSeek","base_url":"https://api.deepseek.com","model":""},
 {"kind":"yandex","name":"YandexGPT","base_url":"https://llm.api.cloud.yandex.net/foundationModels/v1","model":""},
 {"kind":"custom","name":"Custom HTTPS (OpenAI-compatible)","base_url":"","model":""}]
LOCAL={"demo","ollama","local"};BY_KIND={p["kind"]:p for p in PRESETS}
DEMO={**PRESETS[0],"id":"demo","enabled":True,"context_window":32768,"max_tokens":1500,"input_price":0,"output_price":0,"temperature":.7,"top_p":1.0,"sampling":False}
def endpoint(kind,raw):
    if kind=="demo":return ""
    s=st.string(raw,800,True)
    if not s.isascii() or any(ord(c)<33 or ord(c)>126 for c in s) or any(c in s for c in "\\#?@%"):raise ValueError("Endpoint must be a plain base URL, with no credentials, query, escapes or fragment.")
    try:u=urlsplit(s);host,port=u.hostname or "",u.port
    except ValueError:raise ValueError("Malformed provider endpoint.") from None
    if not host or u.username or u.password or re.search(r"(?:^|/)\.{1,2}(?:/|$)",u.path) or not re.fullmatch(r"[/A-Za-z0-9._~-]*",u.path):raise ValueError("Invalid provider hostname or path.")
    if kind in LOCAL:
        if host=="localhost":host="127.0.0.1"
        try:ip=ipaddress.ip_address(host)
        except ValueError:raise ValueError("Local providers must use a numeric loopback address or localhost.") from None
        if not ip.is_loopback or u.scheme not in {"http","https"}:raise ValueError("Local providers can connect only to loopback.")
        host=f"[{ip}]" if ip.version==6 else str(ip)
    else:
        if u.scheme!="https" or not re.fullmatch(r"[a-zA-Z0-9.-]+",host):raise ValueError("Cloud providers require direct HTTPS.")
        expected=BY_KIND[kind]["base_url"]
        if expected and (host!=urlsplit(expected).hostname or port not in (None,443)):raise ValueError("Use the official host for this provider or explicitly configure Custom HTTPS.")
    return urlunsplit((u.scheme,host+(f":{port}" if port else ""),u.path.rstrip("/"),"",""))
def conf_file():return st.safe_child(st.home(),"providers.json")
def all_raw():return [dict(DEMO)]+st.read_json(conf_file(),[])
def public(p):return {**p,"has_key":vault.has(p),"is_local":p["kind"] in LOCAL,"local":p["kind"] in LOCAL,
   "network":"none" if p["kind"]=="demo" else "loopback" if p["kind"] in LOCAL else "cloud"}
def list_all():return [public(p) for p in all_raw()]
def get(pid):
    pid=st.ident(pid)
    for p in all_raw():
        if p["id"]==pid:
            if not p["enabled"]:raise ValueError("Provider disabled.")
            p["base_url"]=endpoint(p["kind"],p["base_url"]);return p
    raise ValueError("Provider not found.")
def model_id(kind,value):
    model=st.string(value,220,True).strip()
    if any(ord(c)<32 for c in model):raise ValueError("Invalid model identifier.")
    if kind=="ollama" and (model.endswith(":cloud") or model.endswith("-cloud")):raise ValueError("Cloud-routed Ollama models are not local models.")
    if kind=="gemini" and not re.fullmatch(r"(?:models/)?[A-Za-z0-9_.-]+",model):raise ValueError("Gemini expects a bare model identifier.")
    if kind=="yandex" and not re.fullmatch(r"gpt://[A-Za-z0-9_-]+/[A-Za-z0-9_./-]+",model):raise ValueError("YandexGPT expects gpt://FOLDER_ID/MODEL[/VERSION].")
    return model
def save(d):
    x=d.get("provider")
    if not isinstance(x,dict):raise ValueError("Provider must be an object.")
    raw=all_raw()[1:];pid=st.ident(x["id"]) if x.get("id") else st.uid()
    old=next((p for p in raw if p["id"]==pid),None);x={**(old or {}),**x};kind=st.one(x.get("kind"),BY_KIND)
    if pid=="demo" or kind=="demo":raise ValueError("The offline rehearsal is built in.")
    model=model_id(kind,x.get("model"))
    p={"id":pid,"name":st.string(x.get("name",kind),200,True),"kind":kind,"model":model,"base_url":endpoint(kind,x.get("base_url") or BY_KIND[kind]["base_url"]),
      "enabled":x.get("enabled",True),"sampling":x.get("sampling",False),"context_window":st.number(x.get("context_window",32768),2048,4_000_000,True),
      "max_tokens":st.number(x.get("max_tokens",1500),32,32768,True),"temperature":st.number(x.get("temperature",.7),0,2),"top_p":st.number(x.get("top_p",1),.01,1),
      "input_price":None if x.get("input_price") in (None,"") else st.number(x["input_price"],0,100000),
      "output_price":None if x.get("output_price") in (None,"") else st.number(x["output_price"],0,100000)}
    if not isinstance(p["enabled"],bool) or not isinstance(p["sampling"],bool):raise ValueError("Provider flags must be booleans.")
    if p["max_tokens"]>=p["context_window"]:raise ValueError("Output reservation must be smaller than the context window.")
    k=d.get("api_key")
    if k:vault.put(p,k,d.get("session_only") is True)
    elif d.get("clear_key") is True:vault.remove(p)
    if old and vault.identity(old)!=vault.identity(p):vault.remove(old)
    st.atomic(conf_file(),st.dump([r for r in raw if r["id"]!=pid]+[p]));return {"provider":public(p),"providers":list_all()}
def delete(pid):
    raw=all_raw()[1:];p=next((x for x in raw if x["id"]==st.ident(pid)),None)
    if not p:raise ValueError("Built-in or unknown provider.")
    vault.remove(p);st.atomic(conf_file(),st.dump([x for x in raw if x["id"]!=pid]));return {"providers":list_all()}
def consent(p,flag):
    if p["kind"] not in LOCAL and flag is not True:raise errors.ConsentRequired("Confirm this cloud destination before sending any request.")
def build(p,system,user,options,stream=False,test=False,*,credential=None):
    k=p["kind"];h={"Accept":"application/json","Content-Type":"application/json"};key=vault.get(p) if credential is None else credential
    if k not in LOCAL|{"custom"} and not key:raise ValueError("This provider requires an API key.")
    if key:
        if k=="anthropic":h["x-api-key"]=key
        elif k=="gemini":h["x-goog-api-key"]=key
        else:h["Authorization"]=("Api-Key " if k=="yandex" else "Bearer ")+key
    if k=="anthropic":h["anthropic-version"]="2023-06-01"
    if test:return "GET","/api/tags" if k=="ollama" else "/models",h,None
    model=p["model"];cap=options["max_tokens"]
    sampling={k:options[k] for k in ("temperature","top_p")} if options["sampling"] else {}
    msgs=[{"role":"system","content":system},{"role":"user","content":user}]
    if k=="anthropic":return "POST","/messages",h,{"model":model,"system":system,"messages":msgs[1:],"max_tokens":cap,"stream":stream}
    if k=="gemini":
        if stream:h["Accept"]="text/event-stream"
        config={"maxOutputTokens":cap}
        if sampling:config.update(temperature=sampling["temperature"],topP=sampling["top_p"])
        return "POST","/models/"+quote(model.removeprefix("models/"),safe="")+(":streamGenerateContent?alt=sse" if stream else ":generateContent"),h,{
          "systemInstruction":{"parts":[{"text":system}]},"contents":[{"role":"user","parts":[{"text":user}]}],"generationConfig":config}
    if k=="ollama":return "POST","/api/chat",h,{"model":model,"messages":msgs,"stream":stream,"options":{"num_predict":cap,"num_ctx":p["context_window"],**sampling}}
    if k=="yandex":return "POST","/completion",h,{"modelUri":model,"completionOptions":{"stream":False,"maxTokens":str(cap),**({"temperature":sampling["temperature"]} if sampling else {})},
      "messages":[{"role":m["role"],"text":m["content"]} for m in msgs]}
    return "POST","/chat/completions",h,{"model":model,"messages":msgs,"stream":stream,("max_completion_tokens" if k=="openai" else "max_tokens"):cap,**sampling}
class Cancelled(RuntimeError):pass

class CancelSignal:
    def __init__(self):
        self._event=threading.Event()
        self._lock=threading.Lock()
        self._socket=None

    def is_set(self):
        return self._event.is_set()

    def wait(self,delay=None):
        return self._event.wait(delay)

    def set(self):
        self._event.set()
        with self._lock:
            self._abort()

    def _abort(self):
        if self._socket is not None:
            try:self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:pass

    def attach(self,sock):
        with self._lock:
            self._socket=sock
            if self._event.is_set():self._abort()

    def detach(self):
        with self._lock:self._socket=None


def checked(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Generation cancelled; manuscript unchanged.")


class _ResponseReader(io.RawIOBase):

    def __init__(self, sock, owner, cancel):
        self.socket = sock
        self.owner = owner
        self.cancel = cancel
        self.timeout = sock.gettimeout()
        sock.settimeout(min(.2, self.timeout))

    def readable(self):
        return True

    def readinto(self, buffer):
        deadline = time.monotonic() + self.timeout
        while True:
            checked(self.cancel)
            try:
                count = self.socket.recv_into(buffer)
            except TimeoutError:
                checked(self.cancel)
                if time.monotonic() >= deadline:
                    raise
            else:
                checked(self.cancel)
                return count

    def close(self):
        if not self.closed:
            try:
                self.owner.close()
            finally:
                super().close()


def _cancellable_response(cancel):
    def response(sock, *args, **kwargs):
        reply = http.client.HTTPResponse(sock, *args, **kwargs)
        reply.fp = io.BufferedReader(_ResponseReader(sock, reply.fp, cancel))
        return reply
    return response


def _require_complete(reason):
    if isinstance(reason,str) and reason.casefold() in {
        "length","max_tokens","model_length","max_output_tokens","truncated","alternative_status_truncated",
        "content_filter","content_filtered","safety","recitation"
    }:
        raise errors.IncompleteResponse("The model stopped before completing the response. No editable proposal was created.")


def clean_text(j,k):
    if k=="anthropic":
        _require_complete(j.get("stop_reason"))
        return "".join(x["text"] for x in j["content"] if x.get("type")=="text")
    if k=="gemini":
        _require_complete(j["candidates"][0].get("finishReason"))
        return "".join(x["text"] for x in j["candidates"][0]["content"]["parts"] if "text" in x and not x.get("thought"))
    if k=="ollama":
        _require_complete(j.get("done_reason")); return j["message"]["content"]
    if k=="yandex":
        item=j["result"]["alternatives"][0]
        _require_complete(item.get("status")); return item["message"]["text"]
    choice=j["choices"][0]
    _require_complete(choice.get("finish_reason"))
    return choice["message"]["content"]

def streamed(resp,k,on_chunk,cancel):
    parts=[];total=0;terminal=False
    while True:
        checked(cancel);line=resp.readline(1_200_001)
        if not line:break
        total+=len(line)
        if len(line)>1_200_000 or total>12_000_000:raise ValueError("Provider response exceeds the limit.")
        line=line.strip()
        if not line:continue
        if k!="ollama":
            if not line.startswith(b"data:"):continue
            line=line[5:].strip()
            if line==b"[DONE]":terminal=True;break
        j=json.loads(line)
        if j.get("error") or j.get("type")=="error":raise ValueError("Provider stopped the stream with an error; no changes were applied.")
        if k=="ollama":chunk=j.get("message",{}).get("content","");terminal=bool(j.get("done"));_require_complete(j.get("done_reason"))
        elif k=="anthropic":
            delta=j.get("delta",{});chunk=delta.get("text","") if delta.get("type")=="text_delta" else "";terminal=j.get("type")=="message_stop";_require_complete(delta.get("stop_reason"))
        elif k=="gemini":
            c=(j.get("candidates") or [{}])[0]
            chunk="".join(p.get("text","") for p in c.get("content",{}).get("parts",[]) if not p.get("thought"));terminal=bool(c.get("finishReason"));_require_complete(c.get("finishReason"))
        else:
            c=(j.get("choices") or [{}])[0];chunk=c.get("delta",{}).get("content") or "";terminal=terminal or bool(c.get("finish_reason"));_require_complete(c.get("finish_reason"))
        if chunk:
            parts.append(chunk)
            if on_chunk:on_chunk(chunk)
        if terminal and k in {"ollama","anthropic","gemini"}:break
    if not terminal:raise errors.IncompleteResponse("Incomplete provider stream; no proposal was committed.")
    return "".join(parts)
def retry_delay(h):
    if not h:return .6
    try:return max(0,min(86400,float(h)))
    except ValueError:
        try:return max(0,email.utils.parsedate_to_datetime(h).timestamp()-time.time())
        except (ValueError,TypeError,OverflowError):return 60
def fetch(p,req,*,stream=False,on_chunk=None,cancel=None):
    method,suffix,h,body=req;u=urlsplit(endpoint(p["kind"],p["base_url"]))
    payload=json.dumps(body,ensure_ascii=False,allow_nan=False).encode() if body is not None else None
    for attempt in range(2):
        checked(cancel)
        conn=(http.client.HTTPSConnection(u.hostname,u.port,timeout=12,context=ssl.create_default_context()) if u.scheme=="https" else http.client.HTTPConnection(u.hostname,u.port,timeout=12))
        resp=None
        signal=cancel if isinstance(cancel,CancelSignal) else None
        try:
            conn.connect()
            conn.sock.settimeout(15 if method=="GET" else 120)
            if signal is not None:signal.attach(conn.sock)
            checked(cancel)
            if cancel is not None:
                conn.response_class = _cancellable_response(cancel)
            conn.request(method,u.path.rstrip("/")+suffix,body=payload,headers=h)
            resp=conn.getresponse()
            if (resp.status == 429 or (resp.status == 503 and (p["kind"] in LOCAL or method == "GET"))) and not attempt:
                delay=retry_delay(resp.getheader("Retry-After"))
                if delay<=3:
                    conn.close()
                    if cancel is not None:
                        if cancel.wait(delay):checked(cancel)
                    else:time.sleep(delay)
                    continue
                raise errors.ProviderFailure(f"Provider HTTP {resp.status}; retry after {int(delay)+1} seconds.","provider_rate_limit",retry_after=int(delay)+1)
            if 300<=resp.status<400:raise PermissionError("Provider redirect refused; credentials were not forwarded.")
            if not 200<=resp.status<300:
                code="provider_auth" if resp.status in {401,403} else "provider_rate_limit" if resp.status==429 else "provider"
                after=retry_delay(resp.getheader("Retry-After")) if resp.status==429 else None
                raise errors.ProviderFailure(f"Provider HTTP {resp.status}. Check model, endpoint, credential, balance and rate limit.",code,retry_after=after)
            if stream:return streamed(resp,p["kind"],on_chunk,cancel)
            raw=resp.read(8_000_001);checked(cancel)
            if len(raw)>8_000_000:raise ValueError("Provider response exceeds the limit.")
            return json.loads(raw)
        except PermissionError:
            raise
        except (OSError,http.client.HTTPException):
            checked(cancel)
            raise errors.ProviderFailure("Provider unavailable or request interrupted. It was not replayed; check connection and billing.","provider_connect") from None
        finally:
            if signal is not None:signal.detach()
            try:
                if resp is not None:resp.close()
            finally:
                conn.close()
def generate(p,ctx,confirmed,*,on_chunk=None,cancel=None):
    consent(p,confirmed);stream=bool(on_chunk and p["kind"]!="yandex")
    try:
        r=fetch(p,build(p,ctx["system"],ctx["user"],ctx["options"],stream=stream),stream=stream,on_chunk=on_chunk,cancel=cancel)
        text=r if stream else clean_text(r,p["kind"]);st.string(text,500_000,True);return text.strip()
    except (KeyError,IndexError,TypeError,UnicodeDecodeError,json.JSONDecodeError):raise errors.IncompleteResponse("Provider returned unsupported or empty output.") from None
def test(p,confirmed):
    consent(p,confirmed)
    if p["kind"]=="demo":return {"ok":True,"network":"none","message":"Offline rehearsal is available."}
    from .catalog import list_models
    return list_models(p,vault.get(p))
