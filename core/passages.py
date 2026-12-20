from . import errors, storage as st

def request(data):
    start = st.number(data.get("start"), 0, st.MAX_TEXT, True)
    end = st.number(data.get("end"), start + 1, st.MAX_TEXT, True)
    return {"start": start, "end": end, "source_hash": st.string(data.get("source_hash"), 64, True)}

def validate(scene, role, data):
    if not scene or role not in ("editor", "proofreader"):
        raise ValueError("A passage needs a scene and an editing role.")
    ref = request(data)
    if ref["source_hash"] != scene["hash"] or ref["end"] > len(scene["text"]):
        raise errors.ContextChanged("The selected passage changed. Select it again in the manuscript.")
    if not scene["text"][ref["start"]:ref["end"]].strip():
        raise ValueError("Select some manuscript text.")
    return ref

def replace(scene, ctx, reply):
    ref = validate(scene, ctx["role"], ctx["passage"])
    a, b = ref["start"], ref["end"]
    text = scene["text"]
    old = text[a:b]
    candidate = st.string(reply.strip(), st.MAX_TEXT, True)
    replacement = old[:len(old)-len(old.lstrip())] + candidate + old[len(old.rstrip()):]
    merged = st.manuscript_text(text[:a] + replacement + text[b:])
    changes = [] if replacement == old else [
        {"type":"passage", "index":0, "old":old, "new":replacement}
    ]
    return merged, changes
