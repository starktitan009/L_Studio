"""Models page: installed + downloadable models with a stats pane. Not-installed models show a download card instead of stats."""
from datetime import datetime
from PySide6.QtCore import Qt, Signal, QThread, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import *
import catalog as cm
import hardware as hwm
import icons

FILTERS = ["All models", "Installed", "Not installed", "Recommended for my PC", "General study", "Reasoning / maths", "Coding", "Images / diagrams", "Fast & light"]
FILTER_CAT = {"General study": "general", "Reasoning / maths": "reasoning", "Coding": "coding", "Images / diagrams": "vision", "Fast & light": "light"}
LEVEL_COLORS = {"great": "#4ade80", "ok": "#facc15", "slow": "#fb923c", "toobig": "#f87171"}
CAP_LABEL = {"vision": "Vision", "tools": "Tools", "thinking": "Thinking", "embedding": "Embeddings", "completion": "Text", "insert": "Code insert"}


def fmt_gb(x): return f"{x:.1f} GB" if x >= 1 else f"{x * 1000:.0f} MB"


class ShowWorker(QThread):
    done = Signal(str, object)
    def __init__(self, ollama, tag): super().__init__(); self.ollama = ollama; self.tag = tag
    def run(self):
        try: self.done.emit(self.tag, self.ollama.show(self.tag))
        except Exception as e: self.done.emit(self.tag, {"error": str(e)})


class RowWidget(QWidget):
    def __init__(self, name, sub, dot, dotcolor, star):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(8, 4, 8, 4); h.setSpacing(10)
        self.dot = QLabel(dot); self.dot.setStyleSheet(f"color:{dotcolor};font-size:13pt"); self.dot.setFixedWidth(18); h.addWidget(self.dot)
        v = QVBoxLayout(); v.setSpacing(0)
        t = QLabel(name + ("  ★" if star else "")); t.setStyleSheet("font-weight:600"); v.addWidget(t)
        self.sub = QLabel(sub); self.sub.setObjectName("muted"); self.sub.setStyleSheet("font-size:8.5pt"); v.addWidget(self.sub)
        h.addLayout(v, 1)


class ModelsPage(QWidget):
    models_changed = Signal(); rescan_requested = Signal(); load_requested = Signal(str); unload_requested = Signal(str); default_requested = Signal(str, str)

    def __init__(self, ollama, downloads, settings_getter, models_getter, running_getter, parent=None):
        super().__init__(parent)
        self.ollama = ollama; self.dl = downloads; self.settings_getter = settings_getter; self.models_getter = models_getter; self.running_getter = running_getter
        self.hw = {}; self.rows = []; self.show_cache = {}; self.pal = {"fg": "#ffffff", "muted": "#999999"}; self._sig = None; self._workers = []
        self.sub_labels = {}
        root = QVBoxLayout(self); root.setContentsMargins(6, 4, 6, 4); root.setSpacing(10)
        head = QHBoxLayout(); h1 = QLabel("Models"); h1.setObjectName("h1"); head.addWidget(h1)
        self.hw_label = QLabel(""); self.hw_label.setObjectName("muted"); self.hw_label.setWordWrap(True); head.addWidget(self.hw_label, 1)
        self.tag_btn = QPushButton("Download by tag…"); self.tag_btn.clicked.connect(self.download_tag); head.addWidget(self.tag_btn)
        self.scan_btn = QPushButton("Re-scan hardware"); self.scan_btn.clicked.connect(self.rescan_requested.emit); head.addWidget(self.scan_btn)
        root.addLayout(head)
        body = QHBoxLayout(); body.setSpacing(14); root.addLayout(body, 1)
        left = QVBoxLayout(); self.search = QLineEdit(); self.search.setPlaceholderText("Search models…"); self.search.textChanged.connect(self.refresh); left.addWidget(self.search)
        self.filter = QComboBox(); self.filter.addItems(FILTERS); self.filter.currentIndexChanged.connect(self.refresh); left.addWidget(self.filter)
        self.hide_big = QCheckBox("Hide models too big for this PC"); self.hide_big.setChecked(True); self.hide_big.toggled.connect(self.refresh); left.addWidget(self.hide_big)
        self.list = QListWidget(); self.list.setSpacing(2); self.list.currentRowChanged.connect(self.on_select); left.addWidget(self.list, 1)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(360); body.addWidget(lw)
        self.pane = QFrame(); self.pane.setObjectName("card"); pv = QVBoxLayout(self.pane); pv.setContentsMargins(22, 20, 22, 20); pv.setSpacing(10)
        self.p_title = QLabel(""); self.p_title.setObjectName("h1"); self.p_title.setWordWrap(True); pv.addWidget(self.p_title)
        self.p_tag = QLabel(""); self.p_tag.setObjectName("muted"); pv.addWidget(self.p_tag)
        self.p_badges = QLabel(""); self.p_badges.setTextFormat(Qt.RichText); pv.addWidget(self.p_badges)
        self.p_note = QLabel(""); self.p_note.setWordWrap(True); pv.addWidget(self.p_note)
        self.grid_host = QWidget(); self.grid_host.setObjectName("clear"); self.grid = QGridLayout(self.grid_host); self.grid.setContentsMargins(0, 8, 0, 8); self.grid.setHorizontalSpacing(30); self.grid.setVerticalSpacing(10); pv.addWidget(self.grid_host)
        self.p_reason = QLabel(""); self.p_reason.setWordWrap(True); self.p_reason.setObjectName("muted"); pv.addWidget(self.p_reason)
        self.p_bar = QProgressBar(); self.p_bar.setRange(0, 1000); self.p_bar.setTextVisible(False); self.p_bar.hide(); pv.addWidget(self.p_bar)
        self.p_prog = QLabel(""); self.p_prog.setObjectName("muted"); pv.addWidget(self.p_prog)
        pv.addStretch(1)
        act = QHBoxLayout(); act.setSpacing(10)
        self.b_dl = QPushButton("Download"); self.b_dl.setObjectName("primary"); self.b_dl.setMinimumHeight(44); self.b_dl.clicked.connect(self.do_download); act.addWidget(self.b_dl)
        self.b_cancel = QPushButton("Cancel download"); self.b_cancel.clicked.connect(self.do_cancel); act.addWidget(self.b_cancel)
        self.b_load = QPushButton("Load into memory"); self.b_load.setObjectName("primary"); self.b_load.clicked.connect(lambda: self.cur() and self.load_requested.emit(self.cur()["e"]["tag"])); act.addWidget(self.b_load)
        self.b_unload = QPushButton("Unload"); self.b_unload.clicked.connect(lambda: self.cur() and self.unload_requested.emit(self.cur()["e"]["tag"])); act.addWidget(self.b_unload)
        self.b_use = QPushButton("Use as default for…"); self.b_use.clicked.connect(self.use_menu); act.addWidget(self.b_use)
        act.addStretch(1)
        self.b_del = QPushButton("Delete"); self.b_del.setObjectName("danger"); self.b_del.clicked.connect(self.do_delete); act.addWidget(self.b_del)
        pv.addLayout(act)
        body.addWidget(self.pane, 1)
        self.dl.changed.connect(self.on_dl_changed)

    # ---------- theme / hardware ----------
    def apply_theme(self, p):
        self.pal = p; self.refresh()

    def set_hardware(self, hw):
        self.hw = hw or {}
        self.hw_label.setText(hwm.summary_line(self.hw) + (f"   ·   usable for models ≈ {cm.ram_budget(self.hw):.0f} GB" if self.hw else ""))
        self.refresh()

    # ---------- data ----------
    def _rows(self):
        installed = {cm.norm(m["name"]): m for m in self.models_getter()}
        running = {cm.norm(m.get("name", "")): m for m in self.running_getter()}
        catalog = cm.load_catalog(); settings = self.settings_getter()
        recs = set(cm.recommend(catalog, self.hw, settings).values()) if catalog else set()
        rows, seen = [], set()
        for e in catalog:
            k = cm.norm(e["tag"]); seen.add(k)
            rows.append({"e": e, "a": cm.assess(e, self.hw, settings), "key": k, "inst": installed.get(k), "run": running.get(k), "rec": e["tag"] in recs})
        for k, m in installed.items():
            if k in seen: continue
            e = {"tag": m["name"], "name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 1), "cats": [], "quality": 0, "params_b": None, "active_b": None,
                 "quant": "", "note": "Installed on your PC (not in the built-in catalog)."}
            try:                                   # derive parameters and mixture-of-experts sparsity from the model's own metadata
                ps = (m.get("details") or {}).get("parameter_size", "") or ""
                params = float(ps.upper().rstrip("B")) if ps.upper().endswith("B") else (float(ps.upper().rstrip("M")) / 1000 if ps.upper().endswith("M") else None)
                info = (self.show_cache.get(k) or {}).get("model_info", {}) or {}
                ec = next((v for kk, v in info.items() if kk.endswith(".expert_count")), 0); eu = next((v for kk, v in info.items() if kk.endswith(".expert_used_count")), 0)
                e["params_b"] = params
                if params and ec and eu: e["active_b"] = round(params * (0.15 + 0.85 * eu / ec), 2)
            except Exception: pass
            rows.append({"e": e, "a": cm.assess(e, self.hw, settings), "key": k, "inst": m, "run": running.get(k), "rec": False})
        return rows

    def cur(self):
        i = self.list.currentRow(); return self.rows[i] if 0 <= i < len(self.rows) else None

    def refresh(self, *_):
        keep = self.cur()["key"] if self.cur() else None
        rows = self._rows(); mode = self.filter.currentText(); q = self.search.text().strip().lower()
        def ok(r):
            e = r["e"]
            if q and q not in e["name"].lower() and q not in e["tag"].lower(): return False
            if mode == "Installed": return bool(r["inst"])
            if mode == "Not installed": res = not r["inst"]
            elif mode == "Recommended for my PC": res = r["rec"]
            elif mode == "All models": res = True
            else: res = FILTER_CAT.get(mode) in e["cats"]
            if res and self.hide_big.isChecked() and not r["inst"] and r["a"]["level"] == "toobig": return False
            return res
        rows = [r for r in rows if ok(r)]
        rows.sort(key=lambda r: (0 if r["run"] else 1, 0 if r["inst"] else 1, not r["rec"], cm.LEVEL_ORDER[r["a"]["level"]], -float(r["e"].get("quality", 0))))
        self.rows = rows; self.sub_labels = {}
        self.list.blockSignals(True); self.list.clear()
        for r in rows:
            e, a = r["e"], r["a"]; st = self.dl.state(e["tag"])
            if r["run"]: dot, col, sub = "●", "#4ade80", f"Loaded · {fmt_gb(e['size_gb'])}"
            elif r["inst"]: dot, col, sub = "●", self.pal.get("muted", "#999"), f"Installed · {fmt_gb(e['size_gb'])} · {a['label']}"
            else: dot, col, sub = "↓", LEVEL_COLORS[a["level"]], f"{fmt_gb(e['size_gb'])} · {a['label']} on this PC"
            if st and st["status"] in ("queued", "downloading"): sub = "Downloading…" if st["status"] == "downloading" else "Queued"
            w = RowWidget(e["name"], sub, dot, col, r["rec"]); self.sub_labels[r["key"]] = w.sub
            it = QListWidgetItem(); it.setSizeHint(QSize(0, 54)); self.list.addItem(it); self.list.setItemWidget(it, w)
        self.list.blockSignals(False)
        idx = next((i for i, r in enumerate(rows) if r["key"] == keep), 0 if rows else -1)
        self.list.setCurrentRow(idx); self.on_select(idx)
        self._sig = self._dl_sig()

    def _dl_sig(self): return tuple((t, self.dl.items[t]["status"]) for t in self.dl.order)

    def on_dl_changed(self):
        if self._dl_sig() != self._sig: self.refresh(); return
        r = self.cur()
        if r: self._paint_progress(r)
        for key, lab in self.sub_labels.items():
            for r2 in self.rows:
                if r2["key"] == key:
                    st = self.dl.state(r2["e"]["tag"])
                    if st and st["status"] == "downloading" and st["total"]: lab.setText(f"Downloading {100 * st['done'] / st['total']:.0f}%")

    # ---------- detail pane ----------
    def _clear_grid(self):
        while self.grid.count():
            it = self.grid.takeAt(0); w = it.widget()
            if w: w.hide(); w.setParent(None); w.deleteLater()

    def _stats(self, pairs):
        self._clear_grid()
        for i, (k, v) in enumerate(pairs):
            kl = QLabel(k); kl.setObjectName("muted"); vl = QLabel(str(v)); vl.setStyleSheet("font-weight:600"); vl.setWordWrap(True)
            self.grid.addWidget(kl, i // 2 * 2, i % 2); self.grid.addWidget(vl, i // 2 * 2 + 1, i % 2)

    def _badge(self, text, color): return f"<span style='background:{color};color:#111;border-radius:8px;padding:2px 8px;font-size:9pt;font-weight:600'>&nbsp;{text}&nbsp;</span>&nbsp; "

    def on_select(self, i):
        r = self.cur()
        for b in (self.b_dl, self.b_cancel, self.b_load, self.b_unload, self.b_use, self.b_del): b.hide()
        if not r:
            self.p_title.setText("No models match"); self.p_tag.setText(""); self.p_badges.setText(""); self.p_note.setText(""); self._clear_grid(); self.p_reason.setText(""); self.p_bar.hide(); self.p_prog.setText(""); return
        e, a = r["e"], r["a"]
        self.p_title.setText(e["name"]); self.p_tag.setText(e["tag"]); self.p_note.setText(e.get("note", ""))
        badges = ""
        if r["run"]: badges += self._badge("Loaded", "#4ade80")
        elif r["inst"]: badges += self._badge("Installed", "#a3a3a3")
        else: badges += self._badge("Not installed", "#93c5fd")
        if r["rec"]: badges += self._badge("★ Recommended", "#fde68a")
        badges += self._badge(a["label"] + " on this PC", LEVEL_COLORS[a["level"]])
        self.p_badges.setText(badges)
        self.p_reason.setText(a["reason"] + f"   (needs ≈ {a['need_gb']:.1f} GB · usable here ≈ {a['budget_gb']:.1f} GB)")
        speed = "fast (GPU)" if a["where"] == "gpu" else (f"~{a['tps']:.0f} tokens/s" if a["tps"] else ("CPU + GPU" if a["where"] == "hybrid" else "—"))
        if r["inst"]:
            d = r["inst"].get("details", {}) or {}; cached = self.show_cache.get(r["key"], {})
            info = cached.get("model_info", {}) if cached and "error" not in cached else {}
            ctx = next((v for k, v in info.items() if k.endswith(".context_length")), None)
            caps = [CAP_LABEL.get(c, c.title()) for c in (cached.get("capabilities") or []) if c != "completion"] if cached else []
            mod = r["inst"].get("modified_at", "")[:10]
            mem = f"{fmt_gb(r['run'].get('size', 0) / 1e9)} (GPU share {fmt_gb(r['run'].get('size_vram', 0) / 1e9)})" if r["run"] else "Not loaded"
            self._stats([("Size on disk", fmt_gb(r["inst"].get("size", 0) / 1e9)), ("Parameters", d.get("parameter_size") or "—"),
                         ("Quantisation", d.get("quantization_level") or "—"), ("Family", d.get("family") or "—"),
                         ("Context length", f"{ctx:,} tokens" if ctx else ("loading…" if not cached else "—")),
                         ("Capabilities", ", ".join(caps) if caps else ("loading…" if not cached else "Text")),
                         ("Memory in use", mem), ("Estimated speed here", speed), ("Last modified", mod or "—"),
                         ("Best for", ", ".join(cm.CATEGORY_LABEL[c] for c in e["cats"] if c in cm.CATEGORY_LABEL) or "—")])
            if r["key"] not in self.show_cache: self._fetch_show(e["tag"], r["key"])
            (self.b_unload if r["run"] else self.b_load).show(); self.b_use.show(); self.b_del.show()
        else:
            self._stats([("Download size", fmt_gb(e["size_gb"])), ("Memory needed", f"≈ {a['need_gb']:.1f} GB"),
                         ("Estimated speed here", speed), ("Quantisation", e.get("quant") or "—"),
                         ("Best for", ", ".join(cm.CATEGORY_LABEL[c] for c in e["cats"] if c in cm.CATEGORY_LABEL) or "—"),
                         ("Quality rank", f"{e.get('quality', 0):g} / 10")])
            self.b_dl.setText(f"⬇   Download  ·  {fmt_gb(e['size_gb'])}"); self.b_dl.show()
        self._paint_progress(r)

    def _paint_progress(self, r):
        tag = r["e"]["tag"]; st = self.dl.state(tag)
        active = bool(st and st["status"] in ("queued", "downloading"))
        self.b_dl.setEnabled(not active); self.b_cancel.setVisible(active)
        if active: self.b_dl.show(); self.b_dl.setText("Downloading…" if st["status"] == "downloading" else "Queued")
        elif not r["inst"]: self.b_dl.setText(f"⬇   Download  ·  {fmt_gb(r['e']['size_gb'])}")
        if st and st["status"] == "downloading" and st["total"]:
            self.p_bar.show(); self.p_bar.setValue(int(1000 * st["done"] / st["total"]))
            eta = (st["total"] - st["done"]) / st["speed"] if st["speed"] > 0 else 0
            from downloads import fmt_eta
            self.p_prog.setText(f"{100 * st['done'] / st['total']:.1f}%  ·  {st['done'] / 1e9:.2f} / {st['total'] / 1e9:.2f} GB  ·  {st['speed'] / 1e6:.0f} MB/s  ·  ETA {fmt_eta(eta)}")
        else:
            self.p_bar.hide(); self.p_prog.setText(st["error"] if st and st["status"] == "failed" else "")

    def _fetch_show(self, tag, key):
        w = ShowWorker(self.ollama, tag); self._workers.append(w)
        w.done.connect(lambda t, data, key=key: self._show_done(key, data)); w.finished.connect(lambda w=w: self._workers.remove(w) if w in self._workers else None); w.start()

    def _show_done(self, key, data):
        self.show_cache[key] = data
        r = self.cur()
        if r and r["key"] == key:
            if r["e"].get("note", "").startswith("Installed on your PC"): self.refresh()      # custom model: recompute speed from its metadata
            else: self.on_select(self.list.currentRow())

    # ---------- actions ----------
    def do_download(self):
        r = self.cur()
        if not r or r["inst"]: return
        if r["a"]["level"] == "toobig" and QMessageBox.question(self, "Probably too big", f"{r['e']['name']} likely won't run well on this PC.\n{r['a']['reason']}\n\nDownload anyway?") != QMessageBox.Yes: return
        free = self.hw.get("disk_free_gb"); size = r["e"]["size_gb"]
        if free is not None and free < size * 1.15 + 3 and QMessageBox.question(self, "Low disk space", f"About {size:g} GB needed, {free:g} GB free. Try anyway?") != QMessageBox.Yes: return
        self.dl.enqueue(r["e"]["tag"], size)

    def do_cancel(self):
        r = self.cur()
        if r: self.dl.cancel(r["e"]["tag"])

    def download_tag(self):
        tag, ok = QInputDialog.getText(self, "Download by tag", "Any Ollama tag, e.g. llama3.2:3b or hf.co/user/repo:Q4_K_M")
        if ok and tag.strip(): self.dl.enqueue(tag.strip(), 0.0)

    def use_menu(self):
        r = self.cur()
        if not r: return
        m = QMenu(self)
        for label, cat in (("General", "general"), ("Coding", "coding"), ("Reasoning", "reasoning"), ("Vision", "vision")):
            m.addAction(label, lambda c=cat: self.default_requested.emit(c, r["e"]["tag"]))
        m.exec(self.b_use.mapToGlobal(self.b_use.rect().bottomLeft()))

    def do_delete(self):
        r = self.cur()
        if not r or not r["inst"]: return
        tag = r["e"]["tag"]
        if QMessageBox.question(self, "Delete model", f"Delete {tag} from this PC?\nThis frees about {fmt_gb(r['e']['size_gb'])}. You can download it again later.") != QMessageBox.Yes: return
        try: self.ollama.delete_model(tag)
        except Exception as e: QMessageBox.warning(self, "Delete failed", str(e)); return
        self.show_cache.pop(r["key"], None); self.models_changed.emit()
