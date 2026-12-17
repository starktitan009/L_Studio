import re, sqlite3
import numpy as np
from config import DB_PATH

EMBED_MODEL = "nomic-embed-text"
STOP = {"the","and","for","with","that","this","what","how","are","you","was","from","have","about","your"}

def chunk_text(text, size=1200, overlap=200):
    text = re.sub(r"[ \t]+", " ", text)
    chunks, cur = [], ""
    for p in re.split(r"\n\s*\n", text):
        p = p.strip()
        if not p: continue
        if len(cur) + len(p) + 2 <= size:
            cur = (cur + "\n\n" + p) if cur else p
        else:
            if cur: chunks.append(cur)
            while len(p) > size:
                chunks.append(p[:size]); p = p[size - overlap:]
            cur = p
    if cur: chunks.append(cur)
    return chunks

def embed_texts(ollama, texts, batch=16):
    out = []
    for i in range(0, len(texts), batch):
        for v in ollama.embed(texts[i:i + batch], EMBED_MODEL):
            a = np.asarray(v, dtype=np.float32); n = np.linalg.norm(a)
            out.append(a / n if n else a)
    return out

def retrieve(query, ollama, limit=5):
    """Hybrid search: semantic (nomic-embed-text) + keyword. Own DB connection (thread-safe)."""
    con = sqlite3.connect(DB_PATH, timeout=10)
    try:
        rows = con.execute("SELECT c.idx,c.text,c.vec,d.name FROM chunks c JOIN documents d ON d.id=c.doc_id").fetchall()
    finally:
        con.close()
    if not rows: return []
    terms = {t for t in re.findall(r"\w+", query.lower()) if len(t) > 2 and t not in STOP}
    kw = [sum(r[1].lower().count(t) for t in terms) for r in rows]
    mx = max(kw) or 1
    sem = [0.0] * len(rows)
    if any(r[2] for r in rows):
        try:
            q = embed_texts(ollama, ["search_query: " + query])[0]
            for i, r in enumerate(rows):
                if r[2]:
                    v = np.frombuffer(r[2], dtype=np.float32)
                    if v.shape == q.shape: sem[i] = float(v @ q)
        except Exception:
            pass
    order = sorted(range(len(rows)), key=lambda i: 0.7 * max(sem[i], 0) + 0.3 * kw[i] / mx, reverse=True)
    hits = []
    for i in order[:limit]:
        if sem[i] < 0.4 and kw[i] == 0: continue
        hits.append({"name": rows[i][3], "idx": rows[i][0], "text": rows[i][1]})
    return hits
