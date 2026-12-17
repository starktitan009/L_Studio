"""Settings: General, Appearance (themes), Models & performance, Web search, Cloud & API keys, Data, About."""
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QThread, QRectF, QSize
from PySide6.QtGui import QPainter, QColor, QPixmap, QFont, QImage, QPainterPath
from PySide6.QtWidgets import *
import themes, providers, icons, websearch, winstyle, vault
import info as projinfo
from audio import IntroMusic, resolve_track
from config import APP_NAME, APP_VERSION, APP_DIR, ASSETS_DIR


class SearchTestWorker(QThread):
    done = Signal(str, bool)
    def __init__(self, settings): super().__init__(); self.settings = settings
    def run(self):
        try: self.done.emit(websearch.test_search(self.settings), True)
        except Exception as e: self.done.emit(str(e), False)


def round_pixmap(path, size):
    img = QImage(str(path))
    if img.isNull(): return QPixmap()
    side = min(img.width(), img.height()); img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out = QPixmap(size, size); out.fill(Qt.transparent); p = QPainter(out); p.setRenderHint(QPainter.Antialiasing)
    path_ = QPainterPath(); path_.addEllipse(0, 0, size, size); p.setClipPath(path_); p.drawImage(0, 0, img); p.end(); return out


class FetchWorker(QThread):
    done = Signal(str, object, str)
    def __init__(self, pid): super().__init__(); self.pid = pid
    def run(self):
        try: self.done.emit(self.pid, providers.CloudClient(self.pid).list_models(), "")
        except Exception as e: self.done.emit(self.pid, [], str(e))


class ThemeCard(QFrame):
    clicked = Signal(str)
    def __init__(self, name):
        super().__init__(); self.name = name; self.selected = False; self.setFixedSize(150, 96); self.setCursor(Qt.PointingHandCursor)
    def mousePressEvent(self, e): self.clicked.emit(self.name)
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        specs = [themes.get(self.name, True)] if self.name != themes.SYSTEM else [themes.get("x", True), themes.get("Light")]
        r = QRectF(2, 2, self.width() - 4, self.height() - 4)
        for i, pal in enumerate(specs):
            p.save()
            if len(specs) == 2:
                half = QRectF(r.x() + (r.width() / 2 if i else 0), r.y(), r.width() / 2, r.height()); p.setClipRect(half)
            p.setBrush(QColor(pal["bg"])); p.setPen(Qt.NoPen); p.drawRoundedRect(r, 12, 12)
            p.setBrush(QColor(pal["side"])); p.drawRoundedRect(QRectF(r.x(), r.y(), 30, r.height()), 12, 12); p.drawRect(QRectF(r.x() + 18, r.y(), 12, r.height()))
            p.setBrush(QColor(pal["bubble"])); p.drawRoundedRect(QRectF(r.x() + 46, r.y() + 12, 70, 16), 8, 8)
            p.setBrush(QColor(pal["fg"])); p.setOpacity(0.55); p.drawRoundedRect(QRectF(r.x() + 40, r.y() + 36, 82, 5), 2.5, 2.5); p.drawRoundedRect(QRectF(r.x() + 40, r.y() + 46, 58, 5), 2.5, 2.5); p.setOpacity(1)
            p.setBrush(QColor(pal["panel"])); p.drawRoundedRect(QRectF(r.x() + 40, r.y() + r.height() - 26, 100, 16), 8, 8)
            p.setBrush(QColor(pal["accent"])); p.drawEllipse(QRectF(r.x() + 124, r.y() + r.height() - 24, 12, 12))
            p.restore()
        p.setClipping(False)
        pal = specs[0]; p.setPen(QColor(pal["accent"] if self.selected else pal["line"])); p.setBrush(Qt.NoBrush)
        pen = p.pen(); pen.setWidth(3 if self.selected else 1); p.setPen(pen); p.drawRoundedRect(r, 12, 12)
        p.setPen(QColor(specs[0]["muted"])); f = QFont(self.font()); f.setPointSize(8); p.setFont(f)
        p.drawText(QRectF(r.x() + 6, r.y() + 4, r.width() - 12, 14), Qt.AlignRight, "" )


class DocDialog(QDialog):
    """Shows one of the bundled documents (licence, security policy, ...)."""
    DOCS = {"license": ("License", None), "contributing": ("Contributing", "CONTRIBUTING.md"), "security": ("Security policy", "SECURITY.md"),
            "privacy": ("Privacy & data", "PRIVACY.md"), "third": ("Third-party software", "THIRD_PARTY.md"), "contact": ("Contact & issues", "CONTACT.md")}

    def __init__(self, key, parent=None):
        super().__init__(parent); title, fname = self.DOCS[key]; self.setWindowTitle(title); self.resize(780, 660)
        v = QVBoxLayout(self); v.setContentsMargins(16, 16, 16, 12)
        view = QTextBrowser(); view.setOpenExternalLinks(True); v.addWidget(view, 1)
        try:
            if key == "license": view.setPlainText(projinfo.read_doc("NOTICE.txt") + "\n" + "-" * 78 + "\n\n" + projinfo.read_doc("LICENSE.txt"))
            else: view.setMarkdown(projinfo.read_doc(fname))
        except Exception as e: view.setPlainText(f"Could not load this document: {e}")
        row = QHBoxLayout(); row.addStretch(1); b = QPushButton("Close"); b.setObjectName("primary"); b.clicked.connect(self.accept); row.addWidget(b); v.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        if self.parent() is not None and hasattr(self.parent(), "pal"): winstyle.apply(self, self.parent().pal)


class SettingsDialog(QDialog):
    theme_preview = Signal(str)
    FIELD_W = 460

    def __init__(self, settings, models, parent=None, fg="#cccccc"):
        super().__init__(parent); self.s = dict(settings); self.models = models; self.fg = fg; self._fetchers = []
        self.setWindowTitle("Settings"); self.resize(1020, 740); self.theme = self.s.get("theme", "Lawlite Dark")
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        body = QHBoxLayout(); body.setSpacing(0); root.addLayout(body, 1)
        self.nav = QListWidget(); self.nav.setObjectName("nav2"); self.nav.setFixedWidth(220); self.nav.setIconSize(QSize(18, 18)); body.addWidget(self.nav)
        self.stack = QStackedWidget(); body.addWidget(self.stack, 1)
        self.avatar_src = self.s.get("avatar_path", ""); self.music = None
        for name, ic, builder in (("Profile", "user", self.page_profile), ("General", "gear", self.page_general), ("Appearance", "palette", self.page_appearance),
                                  ("Startup & sound", "play", self.page_startup), ("Models & performance", "cpu", self.page_models), ("Web search", "globe", self.page_web),
                                  ("Cloud & API keys", "key", self.page_cloud), ("Shortcuts", "bolt", self.page_shortcuts), ("Data & privacy", "folder", self.page_data), ("About", "info", self.page_about)):
            it = QListWidgetItem(icons.icon(ic, fg, 18), "  " + name); self.nav.addItem(it)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); w = QWidget(); sc.setWidget(w); builder(w); self.stack.addWidget(sc)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex); self.nav.setCurrentRow(0)
        foot = QHBoxLayout(); foot.setContentsMargins(20, 10, 20, 14); foot.addStretch(1)
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject); foot.addWidget(cancel)
        save = QPushButton("Save"); save.setObjectName("primary"); save.setMinimumWidth(110); save.clicked.connect(self.accept); foot.addWidget(save)
        root.addLayout(foot)

    def open_page(self, page):
        """Select a tab by its name (e.g. "General", "Cloud & API keys") or by index. Name-based so adding tabs never breaks callers."""
        row = page
        if isinstance(page, str):
            row = next((i for i in range(self.nav.count()) if self.nav.item(i).text().strip().lower() == page.strip().lower()), 0)
        row = max(0, min(int(row), self.nav.count() - 1))
        self.nav.setCurrentRow(row); self.stack.setCurrentIndex(row)

    # ---- helpers ----
    def _page(self, w, title, sub=""):
        v = QVBoxLayout(w); v.setContentsMargins(34, 28, 34, 28); v.setSpacing(12)
        h = QLabel(title); h.setObjectName("h1"); v.addWidget(h)
        if sub: l = QLabel(sub); l.setObjectName("muted"); l.setWordWrap(True); v.addWidget(l)
        return v

    def _check(self, v, text, key, default=False, tip=""):
        c = QCheckBox(text); c.setChecked(bool(self.s.get(key, default))); c.setToolTip(tip); v.addWidget(c); return c

    def _row(self, v, label, widget):
        r = QHBoxLayout(); r.setSpacing(16); l = QLabel(label); l.setFixedWidth(230); l.setWordWrap(True); r.addWidget(l)
        widget.setMinimumWidth(220); widget.setMaximumWidth(self.FIELD_W); r.addWidget(widget); r.addStretch(1); v.addLayout(r); return widget

    def showEvent(self, e):
        super().showEvent(e)
        if self.parent() is not None and hasattr(self.parent(), "pal"): winstyle.apply(self, self.parent().pal)

    def done(self, r):
        if self.music: self.music.stop()
        super().done(r)

    # ---- pages ----
    def page_profile(self, w):
        v = self._page(w, "Profile", "Who you are to Lawlite. This personalises your greeting and the answers.")
        card = QFrame(); card.setObjectName("card"); ch = QHBoxLayout(card); ch.setContentsMargins(22, 20, 22, 20); ch.setSpacing(22)
        self.av_lbl = QLabel(); self.av_lbl.setFixedSize(96, 96); ch.addWidget(self.av_lbl, 0, Qt.AlignTop)
        col = QVBoxLayout(); col.setSpacing(8)
        nl = QLabel("Display name"); nl.setObjectName("muted"); col.addWidget(nl)
        self.name = QLineEdit(self.s.get("user_name", "")); self.name.setPlaceholderText("Used in your greeting"); self.name.setMaximumWidth(380); self.name.textChanged.connect(lambda _: self.paint_avatar()); col.addWidget(self.name)
        br = QHBoxLayout(); br.setSpacing(8)
        b1 = QPushButton("Change picture…"); b1.clicked.connect(self.choose_avatar); br.addWidget(b1)
        b2 = QPushButton("Remove"); b2.clicked.connect(lambda: (setattr(self, "avatar_src", ""), self.paint_avatar())); br.addWidget(b2); br.addStretch(1); col.addLayout(br)
        hint = QLabel("Your picture and name appear in the sidebar. Pictures are cropped to a circle and kept on this PC."); hint.setObjectName("muted"); hint.setWordWrap(True); col.addWidget(hint)
        ch.addLayout(col, 1); v.addWidget(card)
        sec = QLabel("PERSONALISATION"); sec.setObjectName("section"); v.addWidget(sec)
        l1 = QLabel("What should Lawlite know about you?"); l1.setStyleSheet("font-weight:600"); v.addWidget(l1)
        self.about = QTextEdit(); self.about.setPlainText(self.s.get("about_me", "")); self.about.setPlaceholderText("e.g. I'm a 2nd-year CSE student learning machine learning."); self.about.setFixedHeight(96); v.addWidget(self.about)
        l2 = QLabel("How should Lawlite respond?"); l2.setStyleSheet("font-weight:600"); v.addWidget(l2)
        self.reply_edit = QTextEdit(); self.reply_edit.setPlainText(self.s.get("reply_style", "")); self.reply_edit.setPlaceholderText("e.g. Explain simply with examples. Keep answers short unless I ask for detail."); self.reply_edit.setFixedHeight(96); v.addWidget(self.reply_edit)
        n = QLabel("These two notes are added to every conversation so you don't have to repeat yourself."); n.setObjectName("muted"); n.setWordWrap(True); v.addWidget(n)
        v.addStretch(1); self.paint_avatar()

    def paint_avatar(self):
        pm = round_pixmap(self.avatar_src, 96) if self.avatar_src and Path(self.avatar_src).exists() else QPixmap()
        if pm.isNull():
            pm = QPixmap(96, 96); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setBrush(QColor("#888")); p.setPen(Qt.NoPen); p.drawEllipse(0, 0, 96, 96)
            p.setPen(QColor("#fff")); f = QFont("Segoe UI", 34); f.setBold(True); p.setFont(f); p.drawText(pm.rect(), Qt.AlignCenter, (self.s.get("user_name") or "?")[:1].upper()); p.end()
        self.av_lbl.setPixmap(pm)

    def choose_avatar(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a profile picture", str(Path.home()), "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path: self.avatar_src = path; self.paint_avatar()

    def page_startup(self, w):
        v = self._page(w, "Startup & sound", "The intro plays while the app loads.")
        self.style_box = self._row(v, "Startup style", QComboBox())
        for label, key in (("Cinematic: about 10 s, window maximises, with music", "cinematic"), ("Fast: short intro, like V9", "fast"), ("Off: open straight away", "none")): self.style_box.addItem(label, key)
        self.style_box.setCurrentIndex(max(0, self.style_box.findData(self.s.get("startup_style", "cinematic"))))
        self.music_on = self._check(v, "Play the intro music", "intro_music", True, "Turn this off for a silent startup.")
        r = QHBoxLayout(); r.addWidget(QLabel("Volume")); self.vol = QSlider(Qt.Horizontal); self.vol.setRange(0, 100); self.vol.setValue(int(self.s.get("intro_volume", 70))); r.addWidget(self.vol, 1)
        self.vol_lbl = QLabel(f"{self.vol.value()}%"); self.vol.valueChanged.connect(lambda x: self.vol_lbl.setText(f"{x}%")); r.addWidget(self.vol_lbl); v.addLayout(r)
        self.track = self._row(v, "Music file", QLineEdit(self.s.get("intro_music_path", ""))); self.track.setPlaceholderText("Optional: choose a file, or add personal_audio/L_theme.mp3")
        br = QHBoxLayout(); b1 = QPushButton("Browse…"); b1.clicked.connect(self.pick_track); br.addWidget(b1); b2 = QPushButton("Use default"); b2.clicked.connect(lambda: self.track.setText("")); br.addWidget(b2)
        self.prev_btn = QPushButton("▶  Preview"); self.prev_btn.clicked.connect(self.preview_music); br.addWidget(self.prev_btn); br.addStretch(1); v.addLayout(br)
        note = QLabel("Only use music you have the right to use. If you share Lawlite Studio publicly, don't include copyrighted tracks."); note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note)
        self.reduce = self._check(v, "Reduce motion (no sidebar slide animation)", "reduce_motion", False)
        v.addStretch(1)

    def pick_track(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose music", str(Path.home()), "Audio (*.mp3 *.wav *.ogg *.m4a *.flac)")
        if path: self.track.setText(path)

    def preview_music(self):
        if self.music is None: self.music = IntroMusic(self)
        if self.prev_btn.text().startswith("■"): self.music.stop(); self.prev_btn.setText("▶  Preview"); return
        p = resolve_track({"intro_music_path": self.track.text().strip()})
        if not self.music.play(p, self.vol.value() / 100.0, 300): QMessageBox.information(self, "Preview", "No playable music file was found, or audio output isn't available."); return
        self.prev_btn.setText("■  Stop")

    def page_shortcuts(self, w):
        v = self._page(w, "Shortcuts", "Keyboard shortcuts.")
        for k, d in (("Ctrl + N", "New chat"), ("Ctrl + K", "Search chats"), ("Ctrl + B", "Show or hide the sidebar"), ("Ctrl + ,", "Open Settings"),
                     ("Ctrl + Shift + E", "Export the current chat as PDF"), ("Enter", "Send message (Shift + Enter for a new line; can be changed in General)"),
                     ("Ctrl + V", "Paste an image or file into the message box"), ("Esc", "Skip the startup intro")):
            r = QHBoxLayout(); a = QLabel(k); a.setStyleSheet("font-weight:700"); a.setMinimumWidth(170); r.addWidget(a); r.addWidget(QLabel(d), 1); v.addLayout(r)
        v.addStretch(1)

    def page_general(self, w):
        v = self._page(w, "General", "Personal settings and everyday behaviour.")
        self.enter_send = self._check(v, "Press Enter to send (otherwise Ctrl+Enter sends and Enter makes a new line)", "enter_to_send", True)
        self.route = self._check(v, "Choose the best local model for each question automatically", "auto_route", True, "Only applies when a local model is selected.")
        self.agent = self._check(v, "Agent mode by default (knowledge base + web together)", "agent_mode", False)
        self.thinking = self._check(v, "Let reasoning models think before answering", "thinking", True)
        v.addStretch(1)

    def page_appearance(self, w):
        v = self._page(w, "Appearance", "Pick a theme. It previews instantly; press Save to keep it.")
        grid = QGridLayout(); grid.setSpacing(14); self.cards = {}
        for i, n in enumerate(themes.NAMES):
            c = ThemeCard(n); c.clicked.connect(self.pick_theme); self.cards[n] = c
            cell = QVBoxLayout(); cell.setSpacing(4); cell.addWidget(c)
            lab = QLabel(n); lab.setAlignment(Qt.AlignHCenter); cell.addLayout(QVBoxLayout()); cell.addWidget(lab)
            host = QWidget(); host.setLayout(cell); grid.addWidget(host, i // 4, i % 4)
        v.addLayout(grid); self.pick_theme(self.theme, preview=False)
        self.font = QSlider(Qt.Horizontal); self.font.setRange(13, 22); self.font.setValue(int(self.s.get("chat_font_px", 16)))
        self.font_lbl = QLabel(f"{self.font.value()} px"); self.font.valueChanged.connect(lambda x: self.font_lbl.setText(f"{x} px"))
        r = QHBoxLayout(); r.addWidget(QLabel("Chat text size")); r.addWidget(self.font, 1); r.addWidget(self.font_lbl); v.addLayout(r)
        self.cw = self._row(v, "Chat width", QComboBox())
        for label, key in (("Narrow", "narrow"), ("Normal", "normal"), ("Wide", "wide"), ("Full", "full")): self.cw.addItem(label, key)
        self.cw.setCurrentIndex(max(0, self.cw.findData(self.s.get("chat_width", "normal"))))
        sec = QLabel("SIDEBAR"); sec.setObjectName("section"); v.addWidget(sec)
        sr = QHBoxLayout(); sr.addWidget(QLabel("Sidebar width")); self.sw = QSlider(Qt.Horizontal); self.sw.setRange(200, 340); self.sw.setValue(int(self.s.get("sidebar_width", 236))); sr.addWidget(self.sw, 1)
        self.sw_lbl = QLabel(f"{self.sw.value()} px"); self.sw.valueChanged.connect(lambda x: self.sw_lbl.setText(f"{x} px")); sr.addWidget(self.sw_lbl); v.addLayout(sr)
        self.autohide = self._check(v, "Hide the sidebar automatically when I'm not using it (move the mouse to the left edge to bring it back)", "sidebar_autohide", False)
        self.collapsed = self._check(v, "Start with the sidebar collapsed", "sidebar_collapsed", False)
        v.addStretch(1)

    def pick_theme(self, name, preview=True):
        self.theme = name
        for n, c in self.cards.items(): c.selected = (n == name); c.update()
        if preview: self.theme_preview.emit(name)

    def page_models(self, w):
        v = self._page(w, "Models & performance", "How local models are loaded and generate.")
        self.unload = self._check(v, "Free memory when I switch models (unload the previous one first)", "unload_on_switch", True, "Keeps only the model you chose in RAM. Recommended.")
        self.preload = self._check(v, "Load a model into memory as soon as I select it", "preload_on_select", True, "The first answer starts faster.")
        self.kv = self._check(v, "Memory saver: quantised context cache (q8). Applied when this app starts Ollama", "kv_cache_q8", False)
        self.temp = self._row(v, "Temperature", QDoubleSpinBox()); self.temp.setRange(0, 2); self.temp.setSingleStep(0.1); self.temp.setValue(float(self.s.get("temperature", 0.7)))
        self.ctx = self._row(v, "Context window (tokens)", QSpinBox()); self.ctx.setRange(1024, 262144); self.ctx.setSingleStep(1024); self.ctx.setValue(int(self.s.get("num_ctx", 8192)))
        self.keep = self._row(v, "Keep model loaded for", QLineEdit(self.s.get("keep_alive", "10m")))
        self.threads = self._row(v, "CPU threads (0 = automatic)", QSpinBox()); self.threads.setRange(0, 64); self.threads.setValue(int(self.s.get("cpu_threads", 0)))
        self.maxload = self._row(v, "Models kept loaded at once (applied when this app starts Ollama)", QSpinBox()); self.maxload.setRange(1, 4); self.maxload.setValue(int(self.s.get("max_loaded_models", 3)))
        def combo(key):
            c = QComboBox(); c.setEditable(True); c.addItem(""); c.addItems(self.models); c.setCurrentText(self.s.get(key, "")); return c
        self.general = self._row(v, "Preferred general model", combo("preferred_general")); self.coding = self._row(v, "Preferred coding model", combo("preferred_coding"))
        self.reason = self._row(v, "Preferred reasoning model", combo("preferred_reasoning")); self.vision = self._row(v, "Preferred vision model", combo("preferred_vision"))
        v.addWidget(QLabel("System prompt")); self.sys = QTextEdit(); self.sys.setPlainText(self.s.get("system_prompt", "")); self.sys.setMinimumHeight(110); v.addWidget(self.sys)
        v.addStretch(1)

    def page_web(self, w):
        v = self._page(w, "Web search", "How models search the internet and read pages.")
        self.web = self._check(v, "Enable web search", "web_search", True)
        self.rewrite = self._check(v, "Let the model write the search queries (better results, a few seconds slower)", "web_rewrite", True)
        self.pages = self._row(v, "Pages to read per answer", QSpinBox()); self.pages.setRange(0, 8); self.pages.setValue(int(self.s.get("web_pages", 4)))
        self.nsrc = self._row(v, "Sources to collect", QSpinBox()); self.nsrc.setRange(2, 10); self.nsrc.setValue(int(self.s.get("web_sources", 5)))
        self.region = self._row(v, "Search region", QComboBox())
        for label, key in (("Worldwide / auto", "wt-wt"), ("United States", "us-en"), ("India", "in-en"), ("United Kingdom", "uk-en"), ("Australia", "au-en"), ("Canada", "ca-en")): self.region.addItem(label, key)
        self.region.setCurrentIndex(max(0, self.region.findData(self.s.get("web_region", "us-en"))))
        tr = QHBoxLayout(); self.test_btn = QPushButton("Test web search"); self.test_btn.clicked.connect(self.run_search_test); tr.addWidget(self.test_btn)
        self.test_lbl = QLabel(""); self.test_lbl.setObjectName("muted"); self.test_lbl.setWordWrap(True); tr.addWidget(self.test_lbl, 1); v.addLayout(tr)
        sec = QLabel("OPTIONAL SEARCH APIS (more reliable than DuckDuckGo)"); sec.setObjectName("section"); v.addWidget(sec)
        self.tavily = self._row(v, "Tavily API key", QLineEdit(self.s.get("tavily_key", ""))); self.tavily.setEchoMode(QLineEdit.Password)
        self.brave = self._row(v, "Brave Search API key", QLineEdit(self.s.get("brave_key", ""))); self.brave.setEchoMode(QLineEdit.Password)
        v.addStretch(1)

    def run_search_test(self):
        self.test_lbl.setText("Testing…"); self.test_btn.setEnabled(False)
        cfg = {**self.s, "tavily_key": self.tavily.text().strip(), "brave_key": self.brave.text().strip(), "web_region": self.region.currentData()}
        wk = SearchTestWorker(cfg); self._fetchers.append(wk); wk.done.connect(self._search_tested); wk.start()

    def _search_tested(self, msg, ok):
        self.test_btn.setEnabled(True); self.test_lbl.setText(("✓ " if ok else "✗ Search failed. ") + msg)

    def page_cloud(self, w):
        v = self._page(w, "Cloud & API keys", "Use cloud models next to your local ones. Keys are only sent to the provider you choose, and usage is billed by that provider. " + vault.describe())
        self.cfg = providers.config(); self.keys = {pid: providers.get_key(pid) for pid in self.cfg}
        split = QHBoxLayout(); v.addLayout(split, 1)
        left = QVBoxLayout(); self.plist = QListWidget(); self.plist.setFixedWidth(230); left.addWidget(self.plist, 1)
        self.p_new = QPushButton("＋  Add another provider"); self.p_new.clicked.connect(self.add_provider); left.addWidget(self.p_new)
        self.p_del = QPushButton("Remove this provider"); self.p_del.clicked.connect(self.del_provider); left.addWidget(self.p_del); split.addLayout(left)
        self.fill_providers()
        card = QFrame(); card.setObjectName("card"); cv = QVBoxLayout(card); cv.setContentsMargins(18, 16, 18, 16); cv.setSpacing(8); split.addWidget(card, 1)
        self.p_enable = QCheckBox("Enable this provider"); self.p_enable.toggled.connect(lambda x: self._p_set("enabled", x)); cv.addWidget(self.p_enable)
        cv.addWidget(QLabel("API key")); self.p_key = QLineEdit(); self.p_key.setEchoMode(QLineEdit.Password); self.p_key.textEdited.connect(lambda t: self._key_set(t)); cv.addWidget(self.p_key)
        cv.addWidget(QLabel("Base URL")); self.p_base = QLineEdit(); self.p_base.textEdited.connect(lambda t: self._p_set("base", t.strip())); cv.addWidget(self.p_base)
        mh = QHBoxLayout(); mh.addWidget(QLabel("Models in the model picker")); mh.addStretch(1)
        self.p_fetch = QPushButton("Fetch from provider"); self.p_fetch.clicked.connect(self.fetch_models); mh.addWidget(self.p_fetch); cv.addLayout(mh)
        self.p_models = QListWidget(); self.p_models.setSelectionMode(QAbstractItemView.ExtendedSelection); cv.addWidget(self.p_models, 1)
        ah = QHBoxLayout(); self.p_add = QLineEdit(); self.p_add.setPlaceholderText("Add a model ID, e.g. gpt-4o-mini"); self.p_add.returnPressed.connect(self.add_model); ah.addWidget(self.p_add, 1)
        b = QPushButton("Add"); b.clicked.connect(self.add_model); ah.addWidget(b); r = QPushButton("Remove selected"); r.clicked.connect(self.remove_models); ah.addWidget(r); cv.addLayout(ah)
        self.p_status = QLabel(""); self.p_status.setObjectName("muted"); self.p_status.setWordWrap(True); cv.addWidget(self.p_status)
        self.plist.currentRowChanged.connect(self.show_provider); self.plist.setCurrentRow(0)

    def fill_providers(self, select=None):
        self.plist.blockSignals(True); self.plist.clear()
        for pid, c in self.cfg.items():
            it = QListWidgetItem(c["name"] + ("" if c.get("builtin", True) else "  ·  yours")); it.setData(Qt.UserRole, pid); self.plist.addItem(it)
        self.plist.blockSignals(False)
        for i in range(self.plist.count()):
            if select and self.plist.item(i).data(Qt.UserRole) == select: self.plist.setCurrentRow(i); break

    def add_provider(self):
        dlg = QDialog(self); dlg.setWindowTitle("Add a provider"); dlg.resize(480, 300); f = QFormLayout(dlg)
        name = QLineEdit(); name.setPlaceholderText("e.g. My company gateway"); base = QLineEdit(); base.setPlaceholderText("https://api.example.com/v1")
        kind = QComboBox(); kind.addItem("OpenAI-compatible (most providers)", "openai"); kind.addItem("Anthropic-compatible", "anthropic")
        key = QLineEdit(); key.setEchoMode(QLineEdit.Password); key.setPlaceholderText("optional for local servers")
        f.addRow("Name", name); f.addRow("Base URL", base); f.addRow("API format", kind); f.addRow("API key", key)
        note = QLabel("Everything here is filled in by you. The key is encrypted on this PC."); note.setObjectName("muted"); note.setWordWrap(True); f.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
        if dlg.exec() and name.text().strip() and base.text().strip().startswith("http"):
            pid = providers.add_custom(name.text(), base.text(), kind.currentData(), key.text())
            self.cfg = providers.config(); self.keys[pid] = key.text().strip(); self.fill_providers(pid)
        elif dlg.result() and not base.text().strip().startswith("http"): QMessageBox.information(self, "Add a provider", "The base URL must start with http:// or https://")

    def del_provider(self):
        pid = self.cur_pid()
        if pid and not self.cfg[pid].get("builtin", True) and QMessageBox.question(self, "Remove provider", f"Remove {self.cfg[pid]['name']} and its saved key?") == QMessageBox.Yes:
            providers.remove_custom(pid); self.cfg = providers.config(); self.keys.pop(pid, None); self.fill_providers(); self.plist.setCurrentRow(0)

    def cur_pid(self):
        it = self.plist.currentItem(); return it.data(Qt.UserRole) if it else None

    def _p_set(self, k, val):
        pid = self.cur_pid()
        if pid and not self._loading: self.cfg[pid][k] = val

    def _key_set(self, t):
        pid = self.cur_pid()
        if pid: self.keys[pid] = t.strip()

    _loading = False
    def show_provider(self, _):
        pid = self.cur_pid()
        if not pid: return
        self.p_del.setEnabled(not self.cfg[pid].get("builtin", True))
        self._loading = True; c = self.cfg[pid]
        self.p_enable.setChecked(c["enabled"]); self.p_key.setText(self.keys.get(pid, "")); self.p_base.setText(c["base"])
        self.p_models.clear(); self.p_models.addItems(c["models"]); self.p_status.setText("")
        sug = providers.PRESETS.get(pid, {}).get("suggest", [])
        if sug and not c["models"]: self.p_status.setText("Suggested model IDs: " + ", ".join(sug) + "  (type one below and press Add)")
        self._loading = False

    def add_model(self):
        pid = self.cur_pid(); m = self.p_add.text().strip()
        if pid and m and m not in self.cfg[pid]["models"]:
            self.cfg[pid]["models"].append(m); self.p_models.addItem(m); self.p_add.clear()

    def remove_models(self):
        pid = self.cur_pid()
        for it in self.p_models.selectedItems():
            self.cfg[pid]["models"].remove(it.text()); self.p_models.takeItem(self.p_models.row(it))

    def fetch_models(self):
        pid = self.cur_pid()
        if not pid: return
        if not self.keys.get(pid) and providers.needs_key(pid): self.p_status.setText("Enter the API key first."); return
        providers.set_key(pid, self.keys.get(pid, ""))          # the client reads the saved key
        c = providers.config(); c[pid]["base"] = self.cfg[pid]["base"]; providers.save_config(c)
        self.p_status.setText("Contacting provider…"); self.p_fetch.setEnabled(False)
        w = FetchWorker(pid); self._fetchers.append(w); w.done.connect(self._fetched); w.start()

    def _fetched(self, pid, models, err):
        self.p_fetch.setEnabled(True)
        if err: self.p_status.setText("Could not fetch models: " + err); return
        self.p_status.setText(f"Key works. {len(models)} models available. Select the ones you want and they will be added.")
        picks = QDialog(self); picks.setWindowTitle("Choose models"); picks.resize(420, 520); l = QVBoxLayout(picks)
        lst = QListWidget(); lst.setSelectionMode(QAbstractItemView.ExtendedSelection); lst.addItems(models); l.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(picks.accept); bb.rejected.connect(picks.reject); l.addWidget(bb)
        if picks.exec() and pid == self.cur_pid():
            for it in lst.selectedItems():
                if it.text() not in self.cfg[pid]["models"]: self.cfg[pid]["models"].append(it.text()); self.p_models.addItem(it.text())
            self.cfg[pid]["enabled"] = True; self.p_enable.setChecked(True)

    def page_data(self, w):
        v = self._page(w, "Data & backup", "Everything is stored locally on this PC.")
        v.addWidget(QLabel(f"Data folder:  {APP_DIR}"))
        self.backup = self._check(v, "Create an automatic backup when the app closes", "auto_backup", True)
        self.confirm_del = self._check(v, "Ask before deleting a chat or project", "confirm_delete", True, "Untick this (or tick \"Don't ask again\" in the delete box) to delete instantly.")
        row = QHBoxLayout()
        for label, fn in (("Open data folder", "open_data_folder"), ("Export backup…", "export_backup"), ("Import backup…", "import_backup")):
            b = QPushButton(label); b.clicked.connect(lambda _=False, f=fn: getattr(self.parent(), f, lambda: None)()); row.addWidget(b)
        row.addStretch(1); v.addLayout(row)
        sec = QLabel("PRIVACY"); sec.setObjectName("section"); v.addWidget(sec)
        d = QPushButton("Delete all chats…"); d.setObjectName("danger"); d.setMaximumWidth(220); d.clicked.connect(self.delete_all); v.addWidget(d)
        note = QLabel("Chats are stored only on this PC. Deleting them cannot be undone (your documents and settings stay)."); note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note)
        v.addStretch(1)

    def delete_all(self):
        if QMessageBox.question(self, "Delete all chats", "Delete every chat and message on this PC? This cannot be undone.") == QMessageBox.Yes:
            par = self.parent()
            if par is not None and hasattr(par, "store"):
                par.store.delete_all_chats(); par.chat_id = None; par.refresh_chats(); par.new_chat()

    def page_about(self, w):
        v = self._page(w, "About")
        head = QHBoxLayout(); head.setSpacing(18)
        lg = QLabel(); lg.setPixmap(QPixmap(str(ASSETS_DIR / "logo_white.png")).scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)); head.addWidget(lg)
        col = QVBoxLayout(); t = QLabel(f"{APP_NAME}"); t.setObjectName("h1"); col.addWidget(t)
        ver = QLabel(f"Version {APP_VERSION}  ·  Apache License 2.0"); ver.setObjectName("muted"); col.addWidget(ver)
        tag = QLabel("A private AI workspace that runs models on your own PC through Ollama, with optional cloud models."); tag.setWordWrap(True); col.addWidget(tag)
        head.addLayout(col, 1); v.addLayout(head)
        i = projinfo.load(); card = QFrame(); card.setObjectName("card"); g = QGridLayout(card); g.setContentsMargins(20, 16, 20, 16); g.setHorizontalSpacing(24); g.setVerticalSpacing(8)
        def link(text, url): l = QLabel(f'<a href="{url}" style="color:{self.fg}">{text}</a>' if url else f"<span style='opacity:.6'>{text}</span>"); l.setOpenExternalLinks(True); return l
        gh = i.get("github", "").strip(); ghurl = gh if gh.startswith("http") else (f"https://github.com/{gh}" if gh else "")
        rows = (("Author", link(i["owner"], "") if i.get("owner") else link("not set yet", "")), ("Contact", link(i["email"], "mailto:" + i["email"]) if i.get("email") else link("not set yet", "")),
                ("GitHub", link(ghurl.replace("https://", ""), ghurl) if ghurl else link("not set yet", "")), ("Copyright", QLabel(f"© {i.get('year', 2026)} {i.get('owner') or 'the Lawlite Studio author'}")))
        for r, (k, wd) in enumerate(rows):
            kl = QLabel(k); kl.setObjectName("muted"); g.addWidget(kl, r, 0); g.addWidget(wd, r, 1)
        g.setColumnStretch(1, 1); v.addWidget(card)
        sec = QLabel("PROJECT"); sec.setObjectName("section"); v.addWidget(sec)
        grid = QGridLayout(); grid.setSpacing(10)
        for n, (key, label, ic) in enumerate((("license", "License (Apache-2.0)", "file"), ("contributing", "Contributing", "edit"), ("security", "Security policy", "key"),
                                               ("privacy", "Privacy & data", "eye"), ("third", "Third-party software", "library"), ("contact", "Report an issue / Contact", "info"))):
            b = QPushButton("  " + label.replace("&", "&&")); b.setIcon(icons.icon(ic, self.fg, 16)); b.clicked.connect(lambda _=False, k=key: DocDialog(k, self).exec()); grid.addWidget(b, n // 2, n % 2)
        v.addLayout(grid)
        note = QLabel("This is a fun project. Security fixes and patches may stop after version 9.3.2. Contributions are welcome in any format; AI assistance is fine, and please leave core files alone. See Contributing and Security.")
        note.setObjectName("muted"); note.setWordWrap(True); v.addWidget(note)
        small = QLabel("Chat rendering uses Qt WebEngine and maths uses KaTeX. Local models are downloaded from the Ollama library."); small.setObjectName("muted"); small.setWordWrap(True); v.addWidget(small)
        v.addStretch(1)

    # ---- result ----
    def accept(self):
        if self.avatar_src and Path(self.avatar_src).exists() and Path(self.avatar_src).parent != APP_DIR:
            img = QImage(self.avatar_src); side = min(img.width(), img.height())
            img = img.copy((img.width() - side) // 2, (img.height() - side) // 2, side, side).scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            dest = APP_DIR / "avatar.png"; img.save(str(dest), "PNG"); self.avatar_src = str(dest)
        for pid in self.cfg: self.cfg[pid]["models"] = list(dict.fromkeys(self.cfg[pid]["models"]))
        providers.save_config(self.cfg)
        for pid, k in self.keys.items():
            if k != providers.get_key(pid): providers.set_key(pid, k)
        super().accept()

    def values(self):
        return {**self.s, "user_name": self.name.text().strip(), "about_me": self.about.toPlainText().strip(), "reply_style": self.reply_edit.toPlainText().strip(),
                "avatar_path": self.avatar_src, "enter_to_send": self.enter_send.isChecked(), "chat_width": self.cw.currentData(), "sidebar_width": self.sw.value(),
                "startup_style": self.style_box.currentData(), "intro": self.style_box.currentData() != "none", "intro_music": self.music_on.isChecked(),
                "intro_volume": self.vol.value(), "intro_music_path": self.track.text().strip(), "reduce_motion": self.reduce.isChecked(),
                "cpu_threads": self.threads.value(), "max_loaded_models": self.maxload.value(), "web_region": self.region.currentData(),
                "auto_route": self.route.isChecked(),
                "agent_mode": self.agent.isChecked(), "thinking": self.thinking.isChecked(), "theme": self.theme, "chat_font_px": self.font.value(),
                "sidebar_autohide": self.autohide.isChecked(), "sidebar_collapsed": self.collapsed.isChecked(),
                "unload_on_switch": self.unload.isChecked(), "preload_on_select": self.preload.isChecked(), "kv_cache_q8": self.kv.isChecked(),
                "temperature": self.temp.value(), "num_ctx": self.ctx.value(), "keep_alive": self.keep.text().strip() or "10m",
                "preferred_general": self.general.currentText(), "preferred_coding": self.coding.currentText(),
                "preferred_reasoning": self.reason.currentText(), "preferred_vision": self.vision.currentText(), "system_prompt": self.sys.toPlainText(),
                "web_search": self.web.isChecked(), "web_rewrite": self.rewrite.isChecked(), "web_pages": self.pages.value(), "web_sources": self.nsrc.value(),
                "tavily_key": self.tavily.text().strip(), "brave_key": self.brave.text().strip(), "auto_backup": self.backup.isChecked(),
                "confirm_delete": self.confirm_del.isChecked()}
