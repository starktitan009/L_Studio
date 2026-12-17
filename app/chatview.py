"""ChatGPT-style chat view (QtWebEngine), markdown/math/code rendering and whole-chat PDF export."""
import re, json, random, html as H
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QTimer, QUrl, QMarginsF, QEvent
from PySide6.QtGui import QColor, QDesktopServices, QPageLayout, QPageSize
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QWidget
import markdown
from pygments import highlight
from pygments.lexers import get_lexer_by_name, TextLexer
from pygments.formatters import HtmlFormatter

ASSETS = Path(__file__).parent / "assets"
BASE_URL = QUrl.fromLocalFile(str(ASSETS) + "/")
_FMT = HtmlFormatter(nowrap=True)
DARK_CODE_CSS = HtmlFormatter(style="github-dark").get_style_defs("html.dark .code pre")
LIGHT_CODE_CSS = HtmlFormatter(style="default").get_style_defs("html.light .code pre")
PRINT_CODE_CSS = HtmlFormatter(style="default").get_style_defs(".code pre")

CODE_RE = re.compile(r"```[ \t]*([\w+#.\-]*)[^\n]*\n(.*?)(?:```|\Z)", re.S)
INLINE_RE = re.compile(r"`([^`\n]+)`")
MATH_RES = [(re.compile(r"\$\$(.+?)\$\$", re.S), 1), (re.compile(r"\\\[(.+?)\\\]", re.S), 1),
            (re.compile(r"\\\((.+?)\\\)", re.S), 0), (re.compile(r"(?<![\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)"), 0)]
URL_RE = re.compile(r"(?<![\(\[<\"'=])(https?://[^\s<>\)\]]+[^\s<>\)\].,;:!?])")
LIST_RE = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
SRC_SPLIT = re.compile(r"\n+---\n\*\*Sources\*\*\n+")


def _highlight(code, lang):
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except Exception:
        lexer = TextLexer()
    return highlight(code.rstrip("\n"), lexer, _FMT)


def _fix_lists(text):
    out, prev = [], ""
    for line in text.split("\n"):
        if LIST_RE.match(line) and prev.strip() and not LIST_RE.match(prev) and not prev.startswith((" ", "\t")):
            out.append("")
        out.append(line); prev = line
    return "\n".join(out)


def md_to_html(text):
    """Markdown -> safe HTML with highlighted code blocks (copy button) and KaTeX-ready math spans."""
    blocks, inl, maths = [], [], []
    def code_sub(m):
        lang = (m.group(1) or "").lower()
        blocks.append(f'<div class="code"><div class="code-h"><span>{H.escape(lang or "code")}</span>'
                      f'<button onclick="copyCode(this)">Copy</button></div><pre>{_highlight(m.group(2), lang)}</pre></div>')
        return f"\n\nZZBLK{len(blocks) - 1}ZZ\n\n"
    text = CODE_RE.sub(code_sub, text)
    def inl_sub(m):
        inl.append(f"<code>{H.escape(m.group(1))}</code>"); return f"ZZINC{len(inl) - 1}ZZ"
    text = INLINE_RE.sub(inl_sub, text)
    def make_math(display):
        def sub(m):
            tag = "div" if display else "span"
            maths.append(f'<{tag} class="math" data-d="{int(display)}">{H.escape(m.group(1).strip())}</{tag}>')
            return f"\n\nZZMTH{len(maths) - 1}ZZ\n\n" if display else f"ZZMTH{len(maths) - 1}ZZ"
        return sub
    for rx, display in MATH_RES:
        text = rx.sub(make_math(bool(display)), text)
    text = text.replace("<", "&lt;")
    text = URL_RE.sub(r"[\1](\1)", text)
    text = _fix_lists(text)
    out = markdown.markdown(text, extensions=["tables", "sane_lists", "nl2br"])
    out = out.replace("<table>", '<div class="tablewrap"><table>').replace("</table>", "</table></div>")
    for i, b in enumerate(blocks):
        out = out.replace(f"<p>ZZBLK{i}ZZ</p>", b).replace(f"ZZBLK{i}ZZ", b)
    for i, c in enumerate(inl):
        out = out.replace(f"ZZINC{i}ZZ", c)
    for i, mth in enumerate(maths):
        out = out.replace(f"<p>ZZMTH{i}ZZ</p>", mth).replace(f"ZZMTH{i}ZZ", mth)
    return out


def sources_html(block):
    chips = []
    for line in block.strip().splitlines():
        line = line.strip()
        m = re.match(r"^(\d+)\.\s*\[(.+?)\]\((https?://\S+?)\)\s*·\s*(.+)$", line)
        k = re.match(r"^\[(\d+)\]\s*(.+)$", line)
        if m:
            chips.append(f'<a class="src" href="{H.escape(m.group(3))}"><span class="n">{m.group(1)}</span>'
                         f'<span class="t">{H.escape(m.group(2))}</span><span class="d">{H.escape(m.group(4))}</span></a>')
        elif k:
            chips.append(f'<span class="src plain"><span class="n">{k.group(1)}</span><span class="t">{H.escape(k.group(2))}</span></span>')
    return f'<div class="sources"><div class="s-h">Sources</div>{"".join(chips)}</div>' if chips else ""


def user_html(text):
    return f'<div class="msg u"><div class="bubble">{H.escape(text).replace(chr(10), "<br>")}</div></div>'


def assistant_html(body, thinking="", include_thinking=True, model=""):
    parts = SRC_SPLIT.split(body, maxsplit=1)
    main = parts[0]; src = sources_html(parts[1]) if len(parts) > 1 else ""
    think = ""
    if include_thinking and (thinking or "").strip():
        think = (f'<details class="think"><summary>Reasoning · {len(thinking.split())} words</summary>'
                 f'<div>{H.escape(thinking.strip()).replace(chr(10), "<br>")}</div></details>')
    label = f'<div class="who">{H.escape(model)}</div>' if model else ""
    return (f'<div class="msg a">{label}{think}<div class="md">{md_to_html(main)}</div>{src}'
            f'<div class="actions"><button onclick="copyMsg(this)">Copy</button></div></div>')


SUBTITLES = ["What do you want to work on today?", "What are we learning today?", "Ask anything. It runs on your own PC.",
             "Ready when you are.", "Pick a topic and let's dig in."]


def hero_html(name=""):
    h = datetime.now().hour
    greet = "Good morning" if h < 12 else ("Good afternoon" if h < 17 else "Good evening")
    who = f", {H.escape(name)}" if name else ""
    return ('<div class="hero"><img class="lg lg-w" src="logo_white.png"><img class="lg lg-b" src="logo_black.png">'
            f'<div class="h1">{greet}{who}</div><div class="sub">{random.choice(SUBTITLES)}</div><div class="chips">'
            '<button onclick="chip(\'Explain this topic simply: \')">Explain a topic simply</button>'
            '<button onclick="chip(\'Summarise the attached notes into key points.\')">Summarise my notes</button>'
            '<button onclick="chip(\'Quiz me with 5 questions on: \')">Quiz me</button>'
            '<button onclick="chip(\'Search the web and tell me the latest on: \')">Search the web</button></div></div>')


COMMON_CSS = """
*{box-sizing:border-box}
.md p{margin:0 0 14px}.md ul,.md ol{margin:0 0 14px;padding-left:26px}.md li{margin:4px 0}.md h1,.md h2,.md h3,.md h4{margin:22px 0 10px;line-height:1.3}
.md h1{font-size:1.5em}.md h2{font-size:1.28em}.md h3{font-size:1.1em}
.md blockquote{margin:0 0 14px;padding:2px 16px;border-left:3px solid var(--line)}
.md hr{border:0;border-top:1px solid var(--line);margin:20px 0}
.md a{color:var(--link);text-decoration:none}.md a:hover{text-decoration:underline}
.md code{background:var(--codebg);padding:2px 6px;border-radius:6px;font:0.88em Consolas,'Cascadia Mono',monospace}
.code{margin:0 0 16px;border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--preBg)}
.code-h{display:flex;justify-content:space-between;align-items:center;padding:7px 14px;background:var(--hdr);color:var(--muted);font-size:12px}
.code-h button,.actions button{background:none;border:0;color:var(--muted);cursor:pointer;font-size:12px;padding:3px 8px;border-radius:6px}
.code-h button:hover,.actions button:hover{background:var(--hover);color:var(--fg)}
.code pre{margin:0;padding:14px 16px;overflow-x:auto;font:13.5px/1.55 Consolas,'Cascadia Mono',monospace;white-space:pre}
.code pre code{background:none;padding:0}
.tablewrap{overflow-x:auto;margin:0 0 16px}
table{border-collapse:collapse;min-width:50%}th,td{border:1px solid var(--line);padding:7px 12px;text-align:left}th{background:var(--hdr)}
.math[data-d='1']{margin:0 0 14px;overflow-x:auto;text-align:center}.math:not(.done){font-family:Consolas,monospace;color:var(--muted)}
.think{margin:0 0 14px;color:var(--muted);font-size:14px}.think summary{cursor:pointer;user-select:none}
.think div{margin-top:8px;padding-left:14px;border-left:2px solid var(--line);line-height:1.6}
.sources{margin:6px 0 4px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}.s-h{font-size:12px;color:var(--muted);width:100%;text-transform:uppercase;letter-spacing:.06em}
.src{display:inline-flex;align-items:center;gap:8px;max-width:100%;padding:6px 12px;border:1px solid var(--line);border-radius:999px;font-size:13px;color:var(--fg);text-decoration:none;background:var(--hdr)}
a.src:hover{background:var(--hover)}.src .n{background:var(--accent);color:var(--accentFg);border-radius:50%;width:18px;height:18px;display:inline-flex;align-items:center;justify-content:center;font-size:11px;flex:none}
.src .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:300px}.src .d{color:var(--muted);font-size:12px}
"""

APP_CSS = """
:root{--bg:#212121;--fg:#ececec;--muted:#a4a4a4;--line:#3a3a3a;--hdr:#2a2a2a;--hover:#343434;--codebg:#303030;--preBg:#161616;--link:#7ab7ff;--bubble:#303030;--accent:#ececec;--accentFg:#212121}
html,body{margin:0;background:var(--bg);color:var(--fg);font:var(--fs,16px)/1.7 system-ui,'Segoe UI',Arial,sans-serif}
#col{max-width:var(--colw,780px);margin:0 auto;padding:26px 22px 40px}
.msg{margin:0 0 26px}.msg.u{display:flex;justify-content:flex-end}
.bubble{background:var(--bubble);border-radius:22px;padding:10px 18px;max-width:78%;white-space:normal;word-wrap:break-word}
.who,.live-h{font-size:12px;color:var(--muted);margin:0 0 6px;letter-spacing:.02em}.actions{margin-top:2px;opacity:.0;transition:opacity .15s}.msg.a:hover .actions{opacity:1}
.live-h .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--fg);margin-right:8px;animation:pulse 1s infinite ease-in-out}
@keyframes pulse{0%,100%{opacity:.25;transform:scale(.8)}50%{opacity:1;transform:scale(1.1)}}
.typing span{display:inline-block;width:7px;height:7px;margin-right:5px;border-radius:50%;background:var(--muted);animation:pulse 1.1s infinite}.typing span:nth-child(2){animation-delay:.15s}.typing span:nth-child(3){animation-delay:.3s}
.hero{text-align:center;margin-top:12vh}.lg{width:68px;height:68px;margin-bottom:14px;opacity:.95}html.dark .lg-b,html.light .lg-w{display:none}.hero .h1{font-size:30px;font-weight:600;margin-bottom:8px}.hero .sub{color:var(--muted);margin-bottom:26px}
.chips{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}.chips button{background:none;border:1px solid var(--line);color:var(--fg);padding:9px 16px;border-radius:999px;font-size:14px;cursor:pointer}.chips button:hover{background:var(--hover)}
.err{color:#ff9b9b;margin:0 0 20px}
#drop{display:none;position:fixed;inset:12px;border:2px dashed #7ab7ff;border-radius:20px;background:rgba(33,33,33,.92);z-index:50;pointer-events:none;align-items:center;justify-content:center;text-align:center;font-size:20px}
#drop.on{display:flex}#drop small{color:var(--muted);font-size:14px}
::-webkit-scrollbar{width:10px}::-webkit-scrollbar-thumb{background:#3d3d3d;border-radius:8px}::-webkit-scrollbar-track{background:transparent}
""" + COMMON_CSS + DARK_CODE_CSS + LIGHT_CODE_CSS

PRINT_CSS = """
:root{--bg:#fff;--fg:#1f2328;--muted:#656d76;--line:#d0d7de;--hdr:#f6f8fa;--hover:#eef1f4;--codebg:#eff1f3;--preBg:#f6f8fa;--link:#0b61c4;--accent:#1f2328;--accentFg:#fff}
body{margin:0;color:var(--fg);font:11pt/1.55 'Segoe UI',Arial,sans-serif;background:#fff}
h1.title{font-size:20pt;margin:0 0 4px}.meta{color:var(--muted);font-size:9.5pt;margin-bottom:22px;padding-bottom:10px;border-bottom:1px solid var(--line)}
.turn{margin:0 0 16px}.role{font-size:8.5pt;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
.turn.user .body{background:#f1f3f5;border-radius:12px;padding:8px 14px}.turn.user .body{white-space:normal}
.actions,.code-h button{display:none}.code{break-inside:avoid-page}.code pre{white-space:pre-wrap;word-break:break-word;font-size:9pt}
.think{font-size:9.5pt}.think div{display:block}tr,img{break-inside:avoid}
""" + COMMON_CSS + PRINT_CODE_CSS

TEMPLATE = ("<!doctype html><html class='dark'><head><meta charset='utf-8'><link rel='stylesheet' href='katex/katex.min.css'><style>" + APP_CSS +
            "</style></head><body><div id='col'></div><div id='drop'><div>Drop files to attach<br><small>PDF, Word, text, code and images</small></div></div>"
            "<script src='katex/katex.min.js'></script><script>" + r"""
var col=document.getElementById('col'),stick=true;
function near(){return (document.documentElement.scrollHeight-window.innerHeight-window.scrollY)<150;}
window.addEventListener('scroll',function(){stick=near();});
function bottom(force){if(force||stick){window.scrollTo(0,document.documentElement.scrollHeight);}}
function renderMath(root){if(!window.katex)return;(root||document).querySelectorAll('.math:not(.done)').forEach(function(el){try{katex.render(el.textContent,el,{displayMode:el.dataset.d==='1',throwOnError:false});}catch(e){}el.classList.add('done');});}
function setChat(h){col.innerHTML=h;renderMath(col);stick=true;bottom(true);}
function addMsg(h){var live=document.getElementById('live'),t=document.createElement('div');t.innerHTML=h;while(t.firstChild){if(live)col.insertBefore(t.firstChild,live);else col.appendChild(t.firstChild);}var hero=col.querySelector('.hero');if(hero)hero.remove();renderMath(col);stick=true;bottom(true);}
function setLive(h,phase){var el=document.getElementById('live');if(!el){var hero=col.querySelector('.hero');if(hero)hero.remove();el=document.createElement('div');el.id='live';el.className='msg a';col.appendChild(el);}
 var d=el.querySelector('details.think'),was=d?d.open:null,old=el.dataset.phase;el.innerHTML=h;el.dataset.phase=phase;
 d=el.querySelector('details.think');if(d&&was!==null&&old===phase)d.open=was;renderMath(el);bottom(false);}
function clearLive(){var el=document.getElementById('live');if(el)el.remove();}
function copyText(t){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy');}catch(e){}a.remove();}
function flash(b){var o=b.dataset.l||b.textContent;b.dataset.l=o;b.textContent='Copied';setTimeout(function(){b.textContent=o;},1200);}
function copyCode(b){copyText(b.closest('.code').querySelector('pre').innerText);flash(b);}
function copyMsg(b){copyText(b.closest('.msg').querySelector('.md').innerText);flash(b);}
function setTheme(v,dark,fs,cw){var r=document.documentElement;for(var k in v){r.style.setProperty(k,v[k]);}r.className=dark?'dark':'light';r.style.setProperty('--fs',fs+'px');r.style.setProperty('--colw',cw+'px');}
function chip(t){location.href='app://prompt/'+encodeURIComponent(t);}
var dz=document.getElementById('drop'),dt=null;
function showDrop(on){clearTimeout(dt);if(on){dz.classList.add('on');dt=setTimeout(function(){dz.classList.remove('on');},900);}else{dz.classList.remove('on');}}
""" + "</script></body></html>")


def print_html(title, meta, messages, include_thinking=False):
    turns = []
    for m in messages:
        if m["role"] == "user":
            turns.append(f'<div class="turn user"><div class="role">You</div><div class="body">{H.escape(m["content"]).replace(chr(10), "<br>")}</div></div>')
        else:
            parts = SRC_SPLIT.split(m["content"], maxsplit=1)
            body = md_to_html(parts[0]); src = sources_html(parts[1]) if len(parts) > 1 else ""
            think = ""
            th = (m["thinking"] if "thinking" in m.keys() else "") or ""
            if include_thinking and th.strip():
                think = f'<details class="think" open><summary>Reasoning</summary><div>{H.escape(th.strip()).replace(chr(10), "<br>")}</div></details>'
            turns.append(f'<div class="turn"><div class="role">Assistant</div>{think}<div class="md">{body}</div>{src}</div>')
    return ("<!doctype html><html><head><meta charset='utf-8'><link rel='stylesheet' href='katex/katex.min.css'><style>" + PRINT_CSS +
            f"</style></head><body><h1 class='title'>{H.escape(title)}</h1><div class='meta'>{H.escape(meta)}</div>{''.join(turns)}"
            "<script src='katex/katex.min.js'></script></body></html>")


class ChatPage(QWebEnginePage):
    action = Signal(str); files = Signal(list)

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        scheme = url.scheme()
        if scheme in ("http", "https"):
            QDesktopServices.openUrl(url); return False
        if scheme == "app":
            self.action.emit(url.toString()); return False
        if scheme == "file":
            local = url.toLocalFile()
            if local and Path(local).resolve().is_relative_to(ASSETS.resolve()):
                return True                                    # our own template/assets
            if local:
                self.files.emit([local])                       # a file dropped onto the page
            return False
        return True


class ChatView(QWebEngineView):
    action = Signal(str); files_dropped = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.chat_page = ChatPage(self); self.setPage(self.chat_page)
        self.chat_page.action.connect(self.action); self.chat_page.files.connect(self.files_dropped)
        self.chat_page.setBackgroundColor(QColor("#212121"))
        self.ready = False; self.queue = []; self.live = None; self.user_name = ""; self.theme_args = None
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(70); self.timer.timeout.connect(self._flush)
        self.loadFinished.connect(self._loaded)
        self._hooked = set(); self._last_over = 0.0
        self.setHtml(TEMPLATE, BASE_URL)

    def event(self, e):
        if e.type() in (QEvent.ChildPolished, QEvent.ChildAdded): self._hook_children()
        return super().event(e)

    def _hook_children(self):
        for ch in [self.focusProxy()] + self.findChildren(QWidget):
            if ch is not None and id(ch) not in self._hooked:
                self._hooked.add(id(ch)); ch.installEventFilter(self); ch.setAcceptDrops(True)

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.DragEnter, QEvent.DragMove):
            md = e.mimeData()
            if md.hasUrls() and any(u.isLocalFile() for u in md.urls()):
                e.setDropAction(Qt.CopyAction); e.accept()
                import time as _t
                if _t.monotonic() - self._last_over > 0.25: self._last_over = _t.monotonic(); self.js('showDrop(true);')
                return True
        elif t == QEvent.DragLeave:
            self.js('showDrop(false);')
        elif t == QEvent.Drop:
            md = e.mimeData(); paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []
            if paths:
                e.setDropAction(Qt.CopyAction); e.accept(); self.js('showDrop(false);'); self.files_dropped.emit(paths); return True
        return super().eventFilter(obj, e)

    def _loaded(self, ok):
        self.ready = True; self._hook_children()
        if self.theme_args: self.queue.insert(0, self.theme_args)
        for code in self.queue: self.page().runJavaScript(code)
        self.queue = []

    def js(self, code):
        if self.ready: self.page().runJavaScript(code)
        else: self.queue.append(code)

    def apply_theme(self, palette, vars_, font_px=16, col_px=780):
        self.chat_page.setBackgroundColor(QColor(palette["bg"]))
        self.theme_args = f"setTheme({json.dumps(vars_)},{json.dumps(bool(palette['dark']))},{int(font_px)},{int(col_px)});"
        if self.ready: self.page().runJavaScript(self.theme_args)

    def set_user_name(self, name): self.user_name = name or ""

    # ----- API used by the main window -----
    def show_chat(self, messages):
        self.live = None; self.timer.stop()
        html = "".join(user_html(m["content"]) if m["role"] == "user" else assistant_html(m["content"], m["thinking"] or "")
                       for m in messages) or hero_html(self.user_name)
        self.js(f"setChat({json.dumps(html)});")

    def add_message(self, role, text, thinking=""):
        self.js(f"addMsg({json.dumps(user_html(text) if role == 'user' else assistant_html(text, thinking))});")

    def live_update(self, model, thinking, content, status=""):
        self.live = (model, thinking, content, status)
        if not self.timer.isActive(): self.timer.start()

    def _flush(self):
        if not self.live: return
        model, thinking, content, status = self.live
        head = f'<div class="live-h"><span class="dot"></span>{H.escape(model)} · {H.escape(status or "generating")}</div>'
        think = ""
        if thinking.strip():
            think = (f'<details class="think"{"" if content else " open"}><summary>Reasoning</summary>'
                     f'<div>{H.escape(thinking.strip()).replace(chr(10), "<br>")}</div></details>')
        body = f'<div class="md">{md_to_html(content)}</div>' if content else ("" if thinking.strip() else '<div class="typing"><span></span><span></span><span></span></div>')
        phase = "answer" if content else "think"
        self.js(f"setLive({json.dumps(head + think + body)},{json.dumps(phase)});")

    def live_end(self):
        self.live = None; self.timer.stop(); self.js("clearLive();")

    def show_error(self, text):
        self.js(f"addMsg({json.dumps(f'<div class=err>' + H.escape(text) + '</div>')});")


def export_pdf(parent, path, title, meta, messages, include_thinking, done):
    """Prints the whole conversation to a PDF using the same renderer (code highlighting + math). Returns the page; keep a reference."""
    page = QWebEnginePage(parent)
    page.setBackgroundColor(QColor("#ffffff"))
    layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(16, 16, 16, 18), QPageLayout.Millimeter)
    page.pdfPrintingFinished.connect(lambda p, ok: done(bool(ok), p))
    def loaded(ok):
        if not ok: done(False, path); return
        page.runJavaScript("(function(){var r=document.querySelectorAll('.math');if(window.katex){r.forEach(function(el){try{katex.render(el.textContent,el,{displayMode:el.dataset.d==='1',throwOnError:false});}catch(e){}});}return r.length;})()")
        QTimer.singleShot(700, lambda: page.printToPdf(path, layout))
    page.loadFinished.connect(loaded)
    page.setHtml(print_html(title, meta, messages, include_thinking), BASE_URL)
    return page
