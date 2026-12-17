"""Web search pipeline for local models (V8).

Steps: decide whether to search -> rewrite the question into search queries -> search (Tavily/Brave if a key is
set, else DuckDuckGo with an HTML fallback) -> download and read the top pages -> hand the model numbered sources.
Everything fails soft: if anything breaks the chat simply continues without web context.
"""
import re, json, time, html as _html
from datetime import date
from urllib.parse import urlparse, parse_qs, unquote
from concurrent.futures import ThreadPoolExecutor
import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.8"}
TRIGGER = re.compile(
    r"\b(latest|today|tonight|yesterday|tomorrow|current(ly)?|right now|news|recent(ly)?|this (week|month|year)|20(2[4-9]|3\d)|"
    r"price|prices|cost of|stock|share price|weather|forecast|score|scores|fixture|release[sd]?|released|version|update[sd]?|"
    r"who (is|are|won|was)|when (is|was|did|does|will)|how much|search|google|look ?up|find online|official (site|website)|"
    r"trending|top \d+|best .{0,40} (in|for|of) 20\d\d|exam date|result[s]?|notification|deadline)\b", re.I)
URL_RE = re.compile(r"https?://[^\s<>\")\]]+")
STOP = set("the a an of to in on for and or is are was were be what who when where why how does do did with about this that it its from "
           "by as at into than then can could should would will you your me my i we our their they them".split())


CLOCK_WORDS = set("what whats what's is the todays today's today current date time day now tell me give show right and it hey hi please can you get a".split())


def is_clock_question(prompt):
    words = re.findall(r"[a-z']+", prompt.lower())
    return 0 < len(words) <= 8 and set(words) <= CLOCK_WORDS and any(w in ("date", "time", "day") for w in words)


def needs_search(prompt, mode="auto"):
    if is_clock_question(prompt): return False                     # the system prompt carries the PC's date and time
    if mode == "off": return False
    if mode == "on": return True
    return bool(TRIGGER.search(prompt) or URL_RE.search(prompt))


def _terms(text):
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-\.]{1,}", text.lower()) if w not in STOP]


def make_queries(ollama, model, prompt, history, n=2):
    """Ask the local model for focused search queries; fall back to the raw prompt."""
    plain = " ".join(prompt.split())
    followup = bool(history) and bool(re.search(r"\b(it|its|that|this|they|them|he|she|there|those|these|more|else|also|same|again)\b", plain.lower()))
    if len(plain.split()) <= 18 and not followup:
        q = plain
        for _ in range(4):
            q2 = re.sub(r"(?i)^(hey|hi|please|can you|could you|tell me|search( the web)?( for)?|look up|google|find( me)?)\s+", "", q)
            if q2 == q: break
            q = q2
        return [q[:200] or plain[:200]]
    try:
        ctx = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in history[-4:])
        msg = [{"role": "system", "content": f"Today is {date.today():%d %B %Y}. Turn the user's last message into up to {n} short web search "
                "queries (max 10 words each). Use the conversation for context. Output ONLY the queries, one per line, no numbering, no quotes."},
               {"role": "user", "content": (f"Conversation so far:\n{ctx}\n\n" if ctx else "") + f"Last message: {plain[:600]}"}]
        out = ollama.chat_once(model, msg, {"temperature": 0, "num_predict": 70}, "10m", timeout=40)
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.S)
        qs = [re.sub(r"^[\-\*\d\.\)\s\"']+|[\"']+$", "", ln).strip() for ln in out.splitlines()]
        qs = [q for q in qs if 3 <= len(q) <= 160][:n]
        if qs: return qs
    except Exception:
        pass
    return [plain[:200]]


# ---------- search backends ----------
def _tavily(q, n, key):
    r = requests.post("https://api.tavily.com/search", json={"api_key": key, "query": q, "max_results": n},
                      headers={"Authorization": f"Bearer {key}"}, timeout=15); r.raise_for_status()
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("content", "")} for x in r.json().get("results", [])]


def _brave(q, n, key):
    r = requests.get("https://api.search.brave.com/res/v1/web/search", params={"q": q, "count": n},
                     headers={"X-Subscription-Token": key, "Accept": "application/json"}, timeout=15); r.raise_for_status()
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": re.sub(r"<[^>]+>", "", x.get("description", ""))}
            for x in (r.json().get("web") or {}).get("results", [])]


def _ddgs(q, n, backend="auto", region="us-en"):
    try: from ddgs import DDGS
    except ImportError: from duckduckgo_search import DDGS
    with DDGS() as d:
        try: rows = d.text(q, region=region, max_results=n, backend=backend)
        except TypeError: rows = d.text(q, max_results=n)
        return [{"title": x.get("title", ""), "url": x.get("href", ""), "snippet": x.get("body", "")} for x in rows]


def _wikipedia(q, n):
    from urllib.parse import quote
    r = requests.get("https://en.wikipedia.org/w/api.php", params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": n, "utf8": 1},
                     headers=UA, timeout=12); r.raise_for_status()
    return [{"title": x["title"], "url": "https://en.wikipedia.org/wiki/" + quote(x["title"].replace(" ", "_")),
             "snippet": re.sub(r"<[^>]+>", "", x.get("snippet", ""))} for x in r.json().get("query", {}).get("search", [])]


def _ddg_html(q, n):
    from lxml import html as lh
    r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=UA, timeout=15); r.raise_for_status()
    doc = lh.fromstring(r.text); out = []
    for res in doc.xpath("//div[contains(@class,'result')]"):
        a = res.xpath(".//a[contains(@class,'result__a')]")
        if not a: continue
        href = a[0].get("href", "")
        if "uddg=" in href: href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
        sn = res.xpath(".//*[contains(@class,'result__snippet')]")
        out.append({"title": a[0].text_content().strip(), "url": href, "snippet": sn[0].text_content().strip() if sn else ""})
        if len(out) >= n: break
    return out


def search(q, n, settings):
    """Tries each engine in turn and returns (results, engine_name). Raises with every error if all fail."""
    region = settings.get("web_region", "us-en")
    chain = []
    if settings.get("tavily_key"): chain.append(("Tavily", lambda: _tavily(q, n, settings["tavily_key"])))
    if settings.get("brave_key"): chain.append(("Brave", lambda: _brave(q, n, settings["brave_key"])))
    for be in ("auto", "duckduckgo", "bing", "brave", "yahoo", "mojeek"):
        chain.append((f"Web ({be})", lambda be=be: _ddgs(q, n, be, region)))
    chain += [("DuckDuckGo (HTML)", lambda: _ddg_html(q, n)), ("Wikipedia", lambda: _wikipedia(q, n))]
    errors = []
    for name, fn in chain:
        for attempt in (0, 1):
            try:
                res = [r for r in fn() if r.get("url", "").startswith("http")]
                if res: return res, name
                errors.append(f"{name}: no results"); break
            except Exception as e:
                errors.append(f"{name}: {str(e)[:90]}")
                if attempt == 0 and "ate" in str(e) and "limit" in str(e).lower(): time.sleep(1.2); continue
                break
    raise RuntimeError("; ".join(errors[-6:]) or "no results")


def test_search(settings):
    """Used by Settings > Web search > Test. Returns a human-readable result line."""
    t = time.time(); res, engine = search("Python programming language", 3, settings)
    return f"OK via {engine} in {time.time() - t:.1f}s · first result: {res[0]['title'][:70]}"


# ---------- reading pages ----------
def extract_text(raw):
    from lxml import html as lh
    doc = lh.document_fromstring(raw)
    title = (doc.findtext(".//title") or "").strip()
    for bad in doc.xpath("//script|//style|//noscript|//nav|//footer|//header|//aside|//form|//svg|//iframe|//button|//select"):
        bad.drop_tree()
    root = (doc.xpath("//article") or doc.xpath("//main") or doc.xpath("//*[@role='main']") or [doc.body if doc.body is not None else doc])[0]
    blocks = []
    for el in root.iter("p", "h1", "h2", "h3", "li", "pre", "td", "blockquote"):
        t = " ".join(el.text_content().split())
        if (len(t) >= 45 or (el.tag in ("h1", "h2", "h3") and len(t) > 3)) and (not blocks or blocks[-1] != t):
            blocks.append(t)
    return title, blocks


def pick_blocks(blocks, terms, budget):
    """Keep the opening paragraphs plus the ones that best match the query terms, in original order."""
    if sum(len(b) for b in blocks) <= budget: return blocks
    tset = set(terms)
    scored = sorted(range(len(blocks)), key=lambda i: -(sum(1 for w in _terms(blocks[i]) if w in tset) + (3 if i < 2 else 0)))
    chosen, used = set(), 0
    for i in scored:
        if used + len(blocks[i]) > budget: continue
        chosen.add(i); used += len(blocks[i])
        if used >= budget * 0.95: break
    return [blocks[i] for i in sorted(chosen)]


def fetch_page(url, terms, budget, timeout=7):
    try:
        with requests.get(url, headers=UA, timeout=(5, timeout), stream=True) as r:
            r.raise_for_status()
            ctype = r.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype: return None
            raw = b""
            for chunk in r.iter_content(65536):
                raw += chunk
                if len(raw) > 1_500_000: break
        title, blocks = extract_text(raw)
        text = "\n".join(pick_blocks(blocks, terms, budget))
        return {"title": title, "text": text} if len(text) > 200 else None
    except Exception:
        return None


def run_pipeline(ollama, model, prompt, history, settings, status=lambda s: None, should_stop=lambda: False, start=1):
    """Returns {"queries", "sources", "block", "engine", "error"}. sources: [{n,title,url,domain,snippet,text}]"""
    out = {"queries": [], "sources": [], "block": "", "engine": "", "error": ""}
    max_src = int(settings.get("web_sources", 5)); read_n = int(settings.get("web_pages", 4))
    per = 2000 if int(settings.get("num_ctx", 8192)) >= 8192 else 900
    found, seen = [], set()
    for u in URL_RE.findall(prompt)[:2]:                                   # links typed by the user are read first
        u = u.rstrip(".,;"); seen.add(u); found.append({"title": u, "url": u, "snippet": "", "user_link": True})
    words = len(prompt.split()); direct_only = bool(found) and words <= 12      # e.g. "summarise https://..."
    if direct_only:
        queries = []
    elif settings.get("web_rewrite", True):
        status("Writing search queries…"); queries = make_queries(ollama, model, prompt, history)
    else:
        queries = [" ".join(prompt.split())[:200]]
    for q in queries:
        if should_stop(): return out
        status(f"Searching the web: {q}")
        try:
            res, engine = search(q, max_src, settings); out["engine"] = engine; out["queries"].append(q)
        except Exception as e:
            out["error"] = str(e); continue
        for r in res:
            key = r["url"].split("#")[0]
            if key not in seen: seen.add(key); found.append(r)
    if not found:
        out["error"] = out["error"] or "no results"; return out
    found = found[:max_src + len([f for f in found if f.get("user_link")])]
    terms = _terms(" ".join(queries) + " " + prompt)
    status(f"Reading {min(read_n, len(found))} pages…")
    to_read = found[:read_n]
    with ThreadPoolExecutor(max_workers=4) as ex:
        pages = list(ex.map(lambda r: fetch_page(r["url"], terms, per), to_read))
    for r, p in zip(to_read, pages):
        if p:
            r["text"] = p["text"]
            if p["title"] and (not r["title"] or r.get("user_link")): r["title"] = p["title"][:140]
    for i, r in enumerate(found, 1):
        r["n"] = start + i - 1; r["domain"] = urlparse(r["url"]).netloc.replace("www.", ""); r.setdefault("text", "")
    out["sources"] = found
    parts = [f"WEB SEARCH RESULTS (retrieved {date.today():%d %B %Y}). Use them to answer the question. Cite sources inline as [1], [2]. "
             "If the sources do not contain the answer, say so instead of guessing.\n"]
    for r in found:
        body = r["text"] or r["snippet"]
        parts.append(f"[{r['n']}] {r['title']} ({r['domain']})\nURL: {r['url']}\n{body[:per + 400]}\n")
    out["block"] = "\n\n" + "\n".join(parts)
    return out


def source_lines(sources):
    out = []
    for r in sources:
        title = re.sub(r"[\[\]]", "", r["title"] or r["domain"])[:90]
        out.append(f"{r['n']}. [{title}]({r['url']}) · {r['domain']}")
    return out
