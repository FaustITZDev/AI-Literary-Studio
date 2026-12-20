from urllib.parse import quote

from . import errors, providers, storage as st, vault

MAX_PAGES = 6
MAX_MODELS = 2500


def discover(data):
    kind = st.one(data.get("kind"), providers.BY_KIND)
    if kind in {"demo", "yandex"}:
        raise ValueError("This adapter has no model catalog.")
    base = providers.endpoint(kind, data.get("base_url") or providers.BY_KIND[kind]["base_url"])
    profile = {"kind": kind, "base_url": base}
    providers.consent(profile, data.get("cloud_confirmed"))
    key = ""
    if data.get("api_key"):
        key = vault.validate(data["api_key"])
    elif data.get("id") and not data.get("clear_key"):
        pid = st.ident(data["id"])
        with st.MUTEX:
            saved = next((p for p in providers.all_raw() if p["id"] == pid), None)
            if saved and saved["kind"] == kind and saved["base_url"] == base:
                key = vault.get(saved)
    return list_models(profile, key)


def _identifier(row, kind):
    if not isinstance(row, dict):
        return None
    if kind == "gemini":
        methods = row.get("supportedGenerationMethods")
        if isinstance(methods, list) and "generateContent" not in methods:
            return None
    value = row.get("id") or row.get("name") or row.get("model")
    try:
        model = providers.model_id(kind, value)
    except ValueError:
        return None
    return model.removeprefix("models/") if kind == "gemini" else model


def _cursor(data, kind):
    if kind == "gemini":
        value, field = data.get("nextPageToken"), "pageToken"
    elif kind == "anthropic" and data.get("has_more"):
        value, field = data.get("last_id"), "after_id"
    else:
        return ""
    if not isinstance(value, str) or not 1 <= len(value) <= 2048:
        return ""
    return "?" + field + "=" + quote(value, safe="")


def list_models(profile, key):
    kind = profile["kind"]
    if not key and kind not in providers.LOCAL | {"custom"}:
        raise errors.ProviderFailure("A key is required to load models.", "provider_auth")
    if kind == "yandex":
        return {"ok": False, "network": "none", "message": "Enter a model URI manually."}
    method, path, headers, body = providers.build(profile, "", "", {}, test=True, credential=key)
    names, visited = set(), set()
    cursor = ""
    partial = False
    for _ in range(MAX_PAGES):
        visited.add(cursor)
        data = providers.fetch(profile, (method, path + cursor, headers, body))
        field = "models" if kind in {"ollama", "gemini"} else "data"
        if not isinstance(data, dict) or not isinstance(data.get(field), list):
            raise errors.ProviderFailure("Unexpected model catalog.")
        for row in data[field]:
            model = _identifier(row, kind)
            if not model or (key and key in model):
                continue
            if len(names) >= MAX_MODELS:
                partial = True
                break
            names.add(model)
        cursor = _cursor(data, kind)
        if partial or not cursor or cursor in visited:
            break
    current = profile.get("model", "")
    return {
        "ok": True, "models": sorted(names, key=lambda x: (x.casefold(), x)),
        "partial": partial or bool(cursor),
        "network": "loopback" if kind in providers.LOCAL else "cloud",
        "model_listed": (current.removeprefix("models/") if kind == "gemini" else current) in names,
        "message": "Received a model catalog. Generation access was not tested.",
    }
