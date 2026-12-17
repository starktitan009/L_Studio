"""Cloud model providers (OpenAI-compatible APIs and Anthropic) behind the same interface as the local Ollama client."""
import json, base64
import requests
from config import APP_DIR

CONFIG_PATH = APP_DIR / "providers.json"
SERVICE = "LawlietStudio"      # DO NOT RENAME: keyring entry name used to migrate old saved keys

PRESETS = {
    "openai":     {"name": "OpenAI",        "kind": "openai",    "base": "https://api.openai.com/v1", "suggest": ["gpt-4o-mini", "gpt-4o"]},
    "anthropic":  {"name": "Anthropic Claude", "kind": "anthropic", "base": "https://api.anthropic.com/v1", "suggest": []},
    "gemini":     {"name": "Google Gemini", "kind": "openai",    "base": "https://generativelanguage.googleapis.com/v1beta/openai", "suggest": []},
    "perplexity": {"name": "Perplexity",    "kind": "openai",    "base": "https://api.perplexity.ai", "suggest": ["sonar", "sonar-pro", "sonar-reasoning-pro"]},
    "openrouter": {"name": "OpenRouter",    "kind": "openai",    "base": "https://openrouter.ai/api/v1", "suggest": []},
    "groq":       {"name": "Groq",          "kind": "openai",    "base": "https://api.groq.com/openai/v1", "suggest": []},
    "deepseek":   {"name": "DeepSeek",      "kind": "openai",    "base": "https://api.deepseek.com/v1", "suggest": ["deepseek-chat", "deepseek-reasoner"]},
    "mistral":    {"name": "Mistral",       "kind": "openai",    "base": "https://api.mistral.ai/v1", "suggest": []},
    "xai":        {"name": "xAI Grok",      "kind": "openai",    "base": "https://api.x.ai/v1", "suggest": []},
    "together":   {"name": "Together AI",   "kind": "openai",    "base": "https://api.together.xyz/v1", "suggest": []},
    "custom":     {"name": "Custom (OpenAI-compatible)", "kind": "openai", "base": "http://localhost:1234/v1", "suggest": []},
}


def _load():
    try: return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception: return {}


def _save(d):
    CONFIG_PATH.write_text(json.dumps(d, indent=2), encoding="utf-8")


def _migrate_keys():
    """One-time: move keys from providers.json / the OS keyring into the encrypted vault."""
    import vault
    d = _load(); changed = False
    for pid, key in list(d.get("keys", {}).items()):
        if key: vault.set("provider:" + pid, key)
        changed = True
    if changed: d.pop("keys", None); _save(d)
    try:
        import keyring
        for pid in list(PRESETS) + list(d.get("custom", {})):
            k = keyring.get_password(SERVICE, pid)
            if k:
                if not vault.get("provider:" + pid): vault.set("provider:" + pid, k)
                try: keyring.delete_password(SERVICE, pid)
                except Exception: pass
    except Exception:
        pass


def get_key(pid):
    import vault
    _migrate_once()
    return vault.get("provider:" + pid)


_migrated = False
def _migrate_once():
    global _migrated
    if not _migrated:
        _migrated = True
        try: _migrate_keys()
        except Exception: pass


def set_key(pid, key):
    import vault
    _migrate_once(); vault.set("provider:" + pid, key); return "encrypted vault"


def needs_key(pid):
    return not (pid == "custom" or pid.startswith("custom_"))


def config():
    """{pid: {enabled, base, models[], name, kind, builtin}} - built-in presets plus providers the user added."""
    d = _load(); saved = d.get("providers", {}); out = {}
    for pid, pre in PRESETS.items():
        c = saved.get(pid, {})
        out[pid] = {"enabled": bool(c.get("enabled", False)), "base": c.get("base") or pre["base"], "models": list(c.get("models", [])),
                    "name": c.get("name") or pre["name"], "kind": pre["kind"], "builtin": True}
    for pid, c in d.get("custom", {}).items():
        out[pid] = {"enabled": bool(c.get("enabled", True)), "base": c.get("base", ""), "models": list(c.get("models", [])),
                    "name": c.get("name", pid), "kind": c.get("kind", "openai"), "builtin": False}
    return out


def save_config(cfg):
    d = _load(); d["providers"] = {}; d["custom"] = {}
    for pid, c in cfg.items():
        item = {"enabled": c["enabled"], "base": c["base"], "models": c["models"], "name": c["name"]}
        if c.get("builtin", pid in PRESETS): d["providers"][pid] = item
        else: item["kind"] = c.get("kind", "openai"); d["custom"][pid] = item
    _save(d)


def add_custom(name, base, kind="openai", key=""):
    import re
    d = _load(); custom = d.setdefault("custom", {}); slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "provider"
    pid = "custom_" + slug; n = 2
    while pid in custom or pid in PRESETS: pid = f"custom_{slug}_{n}"; n += 1
    custom[pid] = {"name": name.strip(), "base": base.strip().rstrip("/"), "kind": kind, "models": [], "enabled": True}; _save(d)
    if key: set_key(pid, key)
    return pid


def remove_custom(pid):
    d = _load(); d.get("custom", {}).pop(pid, None); _save(d)
    try: set_key(pid, "")
    except Exception: pass


def cloud_models():
    """List of (model_id 'pid::model', display, provider_name) for enabled providers that have a key (custom providers need none)."""
    out = []
    for pid, c in config().items():
        if not c["enabled"]: continue
        if needs_key(pid) and not get_key(pid): continue
        for m in c["models"]: out.append((f"{pid}::{m}", m, c["name"]))
    return out


def is_cloud(model_id): return "::" in (model_id or "")


def split(model_id):
    pid, _, m = model_id.partition("::"); return pid, m


def friendly(r):
    try: msg = r.json().get("error", {}); msg = msg.get("message") if isinstance(msg, dict) else str(msg)
    except Exception: msg = r.text[:200]
    hint = {401: "Invalid or missing API key.", 403: "Access denied for this key or model.", 404: "Model or endpoint not found.",
            429: "Rate limit or quota reached on this account."}.get(r.status_code, "")
    return f"{hint} {msg or ''}".strip() or f"HTTP {r.status_code}"


def _mime(b64):
    return "image/png" if b64.startswith("iVBOR") else ("image/gif" if b64.startswith("R0lG") else ("image/webp" if b64.startswith("UklG") else "image/jpeg"))


class CloudClient:
    def __init__(self, pid):
        c = config()[pid]; self.pid = pid; self.base = c["base"].rstrip("/"); self.kind = c["kind"]; self.key = get_key(pid)

    # --- model listing for the settings page ---
    def list_models(self):
        if self.kind == "anthropic":
            r = requests.get(f"{self.base}/models", headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"}, params={"limit": 100}, timeout=20)
        else:
            r = requests.get(f"{self.base}/models", headers={"Authorization": f"Bearer {self.key}"}, timeout=20)
        if r.status_code >= 400: raise RuntimeError(friendly(r))
        data = r.json().get("data", [])
        return sorted({(m.get("id") or "").replace("models/", "") for m in data if m.get("id")})

    # --- chat ---
    def _openai_messages(self, messages):
        out = []
        for m in messages:
            imgs = m.get("images")
            if imgs:
                parts = [{"type": "text", "text": m["content"]}] + [{"type": "image_url", "image_url": {"url": f"data:{_mime(i)};base64,{i}"}} for i in imgs]
                out.append({"role": m["role"], "content": parts})
            else: out.append({"role": m["role"], "content": m["content"]})
        return out

    def chat_stream(self, model, messages, options=None, keep_alive=None, think=False):
        options = options or {}
        if self.kind == "anthropic": yield from self._anthropic_stream(model, messages, options); return
        payload = {"model": model, "messages": self._openai_messages(messages), "stream": True}
        if "temperature" in options: payload["temperature"] = options["temperature"]
        self.citations = []
        with requests.post(f"{self.base}/chat/completions", json=payload, headers={"Authorization": f"Bearer {self.key}"}, stream=True, timeout=(20, 300)) as r:
            if r.status_code >= 400: raise RuntimeError(friendly(r))
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"): continue
                data = line[5:].strip()
                if data == "[DONE]": break
                try: obj = json.loads(data)
                except ValueError: continue
                if obj.get("citations"): self.citations = obj["citations"]
                for ch in obj.get("choices", []):
                    d = ch.get("delta") or {}
                    rs = d.get("reasoning_content") or d.get("reasoning")
                    if rs: yield ("thinking", rs)
                    if d.get("content"): yield ("content", d["content"])

    def _anthropic_stream(self, model, messages, options):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        msgs = []
        for m in messages:
            if m["role"] == "system": continue
            imgs = m.get("images")
            if imgs:
                parts = [{"type": "image", "source": {"type": "base64", "media_type": _mime(i), "data": i}} for i in imgs] + [{"type": "text", "text": m["content"]}]
                msgs.append({"role": m["role"], "content": parts})
            else: msgs.append({"role": m["role"], "content": m["content"]})
        payload = {"model": model, "max_tokens": 8192, "messages": msgs, "stream": True}
        if system: payload["system"] = system
        if "temperature" in options: payload["temperature"] = min(float(options["temperature"]), 1.0)
        hdr = {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        with requests.post(f"{self.base}/messages", json=payload, headers=hdr, stream=True, timeout=(20, 300)) as r:
            if r.status_code >= 400: raise RuntimeError(friendly(r))
            for line in r.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"): continue
                try: obj = json.loads(line[5:].strip())
                except ValueError: continue
                if obj.get("type") == "content_block_delta":
                    d = obj.get("delta", {})
                    if d.get("type") == "text_delta": yield ("content", d.get("text", ""))
                    elif d.get("type") == "thinking_delta": yield ("thinking", d.get("thinking", ""))
                elif obj.get("type") == "error": raise RuntimeError((obj.get("error") or {}).get("message", "stream error"))

    def chat_once(self, model, messages, options=None, keep_alive=None, timeout=60):
        return "".join(t for k, t in self.chat_stream(model, messages, options or {}) if k == "content")
