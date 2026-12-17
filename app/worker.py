import time
from PySide6.QtCore import QThread, Signal
import websearch as ws
from intelligence import extract_document
from ollama_client import ThinkSplitter
import rag

class PrepWorker(QThread):
    """Knowledge-base retrieval + web search/reading, off the UI thread."""
    done = Signal(object); status = Signal(str)
    def __init__(self, ollama, prompt, use_web, use_kb, web_ctx=None):
        super().__init__(); self.ollama = ollama; self.prompt = prompt; self.use_web = use_web; self.use_kb = use_kb
        self.web_ctx = web_ctx or {}; self._stop = False
    def stop(self): self._stop = True
    def run(self):
        out = {"web": "", "hits": [], "warn": "", "web_sources": [], "web_queries": []}
        if self.use_kb:
            try: out["hits"] = rag.retrieve(self.prompt, self.ollama)
            except Exception as e: out["warn"] = f"Knowledge base lookup failed: {e}"
        if self.use_web and not self._stop:
            try:
                res = ws.run_pipeline(self.web_ctx.get("client", self.ollama), self.web_ctx.get("model", ""), self.prompt, self.web_ctx.get("history", []),
                                      self.web_ctx.get("settings", {}), self.status.emit, lambda: self._stop, start=len(out["hits"]) + 1)
                out["web"] = res["block"]; out["web_sources"] = res["sources"]; out["web_queries"] = res["queries"]
                if not res["sources"]:
                    out["web_error"] = res["error"] or "no results"
                    out["warn"] = (out["warn"] + f" Web search found nothing ({res['error'] or 'no results'}); answering from the local model.").strip()
            except Exception as e:
                out["web_error"] = str(e)
                out["warn"] = (out["warn"] + f" Web search unavailable ({e}); continuing locally.").strip()
        self.done.emit(out)

class IndexWorker(QThread):
    """Chunks a document and embeds it with nomic-embed-text."""
    done = Signal(object)
    def __init__(self, ollama, name, path, body, doc_id):
        super().__init__(); self.ollama = ollama; self.name = name; self.path = path; self.body = body; self.doc_id = doc_id
    def run(self):
        chunks = rag.chunk_text(self.body); vecs = None
        try: vecs = rag.embed_texts(self.ollama, ["search_document: " + c for c in chunks])
        except Exception: vecs = None
        self.done.emit({"name": self.name, "path": self.path, "body": self.body, "doc_id": self.doc_id, "chunks": chunks, "vecs": vecs})

class ChatWorker(QThread):
    chunk = Signal(str, str); failed = Signal(str); finished_text = Signal(str, str)
    def __init__(self, ollama, model, messages, options, keep_alive, think=False):
        super().__init__(); self.ollama = ollama; self.model = model; self.messages = messages
        self.options = options; self.keep_alive = keep_alive; self.think = think; self._stop = False
    def stop(self): self._stop = True
    def run(self):
        content = thinking = ""; sp = ThinkSplitter()
        def handle(items):
            nonlocal content, thinking
            for kind, text in items:
                if kind == "thinking": thinking += text
                else: content += text
                self.chunk.emit(kind, text)
        try:
            gen = self.ollama.chat_stream(self.model, self.messages, self.options, self.keep_alive, self.think)
            for kind, part in gen:
                if self._stop: gen.close(); break
                handle(sp.feed(part) if kind == "content" else [("thinking", part)])
            handle(sp.flush())
            self.finished_text.emit(content, thinking)
        except Exception as e: self.failed.emit(str(e))


class PullWorker(QThread):
    """Downloads a model through Ollama's /api/pull with progress. Partial downloads resume on retry."""
    progress = Signal(str, float, float, float)   # status, done_bytes, total_bytes, bytes_per_second
    finished_ok = Signal(str); failed = Signal(str, str); cancelled = Signal(str)
    def __init__(self, ollama, tag):
        super().__init__(); self.ollama = ollama; self.tag = tag; self._stop = False
    def stop(self): self._stop = True
    def run(self):
        layers = {}; last_t = time.time(); last_b = 0.0; speed = 0.0; saw_success = False
        try:
            gen = self.ollama.pull_stream(self.tag)
            for obj in gen:
                if self._stop:
                    gen.close(); self.cancelled.emit(self.tag); return
                status = obj.get("status", "")
                if status == "success": saw_success = True
                digest = obj.get("digest")
                if digest and obj.get("total"): layers[digest] = (float(obj.get("completed", 0)), float(obj["total"]))
                done = sum(c for c, t in layers.values()); total = sum(t for c, t in layers.values())
                now = time.time()
                if now - last_t >= 1.0:
                    inst = max(done - last_b, 0.0) / (now - last_t)
                    speed = inst if speed == 0 else 0.6 * speed + 0.4 * inst
                    last_t = now; last_b = done
                self.progress.emit(status, done, total, speed)
            if saw_success: self.finished_ok.emit(self.tag)
            else: self.failed.emit(self.tag, "The download ended unexpectedly. Click Download again to resume.")
        except Exception as e:
            self.failed.emit(self.tag, str(e))


class SwitchWorker(QThread):
    """Frees memory held by other models and (optionally) preloads the chosen one, off the UI thread."""
    status = Signal(str); done = Signal(str, bool, str)
    def __init__(self, ollama, target, free_others, preload, keep_alive):
        super().__init__(); self.ollama = ollama; self.target = target or ""; self.free_others = free_others; self.preload = preload; self.keep_alive = keep_alive
    def run(self):
        try:
            try: running = self.ollama.running()
            except Exception: running = []
            names = {m.get("name") for m in running}
            if self.free_others:
                for n in names:
                    if n and n != self.target:
                        self.status.emit(f"Unloading {n}…"); self.ollama.unload(n)
            if self.preload and self.target and self.target not in names:
                self.status.emit(f"Loading {self.target}…"); self.ollama.preload(self.target, self.keep_alive)
            self.done.emit(self.target, True, "")
        except Exception as e:
            self.done.emit(self.target, False, str(e))
