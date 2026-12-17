import subprocess, time, json, os, requests
from config import OLLAMA_URL

THINK_HINTS = ("qwen3", "deepseek-r1", "gpt-oss", "magistral", "phi4-reasoning")

class ThinkSplitter:
    """Splits inline <think>...</think> blocks (older reasoning models) from the answer."""
    def __init__(self): self.buf = ""; self.inside = False
    def _kind(self): return "thinking" if self.inside else "content"
    def feed(self, text):
        self.buf += text; out = []
        while True:
            tag = "</think>" if self.inside else "<think>"
            i = self.buf.find(tag)
            if i >= 0:
                if i: out.append((self._kind(), self.buf[:i]))
                self.buf = self.buf[i + len(tag):]; self.inside = not self.inside; continue
            keep = 0
            for k in range(min(len(tag) - 1, len(self.buf)), 0, -1):
                if tag.startswith(self.buf[-k:]): keep = k; break
            emit = self.buf[:len(self.buf) - keep]
            if emit: out.append((self._kind(), emit))
            self.buf = self.buf[len(self.buf) - keep:]
            return out
    def flush(self):
        out = [(self._kind(), self.buf)] if self.buf else []
        self.buf = ""; return out

class Ollama:
    def online(self):
        try: return requests.get(f"{OLLAMA_URL}/api/tags", timeout=1.5).ok
        except requests.RequestException: return False
    def start(self, extra_env=None):
        if self.online(): return True, "Ollama already running"
        try:
            env = os.environ.copy()
            env.setdefault("OLLAMA_MAX_LOADED_MODELS", "3"); env.setdefault("OLLAMA_NUM_PARALLEL", "2")
            if extra_env: env.update(extra_env)
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for _ in range(24):
                if self.online(): return True, "Ollama started successfully"
                time.sleep(.5)
            return False, "Ollama did not respond. Open Ollama Desktop and retry."
        except FileNotFoundError: return False, "Ollama not found in PATH. Install/open Ollama first."
    def models(self):
        r = requests.get(f"{OLLAMA_URL}/api/tags", timeout=8); r.raise_for_status()
        return r.json().get("models", [])
    def running(self):
        try:
            r = requests.get(f"{OLLAMA_URL}/api/ps", timeout=2.5); r.raise_for_status()
            return r.json().get("models", [])
        except requests.RequestException: return []
    def embed(self, texts, model):
        r = requests.post(f"{OLLAMA_URL}/api/embed", json={"model": model, "input": texts, "keep_alive": "5m"}, timeout=(15, 300))
        r.raise_for_status(); return r.json()["embeddings"]
    def supports_thinking(self, model): return any(h in model.lower() for h in THINK_HINTS)
    def _stream(self, payload):
        with requests.post(f"{OLLAMA_URL}/api/chat", json=payload, stream=True, timeout=(15, 900)) as r:
            r.raise_for_status()
            for line in r.iter_lines(decode_unicode=True):
                if not line: continue
                obj = json.loads(line)
                if obj.get("error"): raise RuntimeError(obj["error"])
                msg = obj.get("message", {})
                if msg.get("thinking"): yield ("thinking", msg["thinking"])
                if msg.get("content"): yield ("content", msg["content"])
                if obj.get("done"): break
    def chat_stream(self, model, messages, options=None, keep_alive="10m", think=False):
        """Yields (kind, text) where kind is 'thinking' or 'content'."""
        payload = {"model": model, "messages": messages, "stream": True, "options": options or {}, "keep_alive": keep_alive}
        if think and self.supports_thinking(model): payload["think"] = "medium" if "gpt-oss" in model.lower() else True
        try:
            yield from self._stream(payload)
        except requests.HTTPError as e:
            if "think" in payload and e.response is not None and e.response.status_code == 400:
                payload.pop("think"); yield from self._stream(payload)
            else: raise
    def chat_once(self, model, messages, options=None, keep_alive="10m", timeout=60):
        """Single non-streaming completion (used for short helper tasks such as search-query rewriting)."""
        payload = {"model": model, "messages": messages, "stream": False, "keep_alive": keep_alive, "options": options or {}}
        if self.supports_thinking(model): payload["think"] = False
        r = requests.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=(15, timeout)); r.raise_for_status()
        return (r.json().get("message") or {}).get("content", "")
    def pull_stream(self, tag):
        """Yields progress dicts from /api/pull. Ollama resumes partial downloads automatically."""
        payload = {"model": tag, "name": tag, "stream": True}
        with requests.post(f"{OLLAMA_URL}/api/pull", json=payload, stream=True, timeout=(15, 180)) as r:
            if r.status_code >= 400:
                try: msg = r.json().get("error") or r.text
                except ValueError: msg = r.text
                raise RuntimeError(msg or f"HTTP {r.status_code}")
            for line in r.iter_lines(decode_unicode=True):
                if not line: continue
                obj = json.loads(line)
                if obj.get("error"): raise RuntimeError(obj["error"])
                yield obj
    def delete_model(self, tag):
        r = requests.delete(f"{OLLAMA_URL}/api/delete", json={"model": tag, "name": tag}, timeout=60)
        if r.status_code >= 400:
            try: msg = r.json().get("error") or r.text
            except ValueError: msg = r.text
            raise RuntimeError(msg or f"HTTP {r.status_code}")
    def show(self, model):
        """Model details: family, parameters, quantisation, context length, capabilities."""
        r = requests.post(f"{OLLAMA_URL}/api/show", json={"model": model, "name": model}, timeout=15); r.raise_for_status()
        return r.json()
    def preload(self, model, keep_alive="10m"):
        """Loads a model into memory without generating anything."""
        r = requests.post(f"{OLLAMA_URL}/api/generate", json={"model": model, "prompt": "", "stream": False, "keep_alive": keep_alive}, timeout=(15, 900))
        r.raise_for_status()
    def unload(self, model):
        try: requests.post(f"{OLLAMA_URL}/api/generate", json={"model": model, "prompt": "", "keep_alive": 0}, timeout=8)
        except requests.RequestException: pass
