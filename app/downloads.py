"""Download manager (sequential queue over Ollama pulls) and the small floating, minimisable progress popup."""
from PySide6.QtCore import Qt, QObject, Signal, QTimer, QPoint, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QFont
from PySide6.QtWidgets import *
from worker import PullWorker
import icons


def fmt_eta(seconds):
    if seconds <= 0 or seconds > 86400: return "—"
    m, s = divmod(int(seconds), 60); h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


class DownloadManager(QObject):
    changed = Signal()          # any state change (popup / pages refresh)
    finished = Signal(str)      # tag downloaded
    failed = Signal(str, str)

    def __init__(self, ollama, parent=None):
        super().__init__(parent); self.ollama = ollama; self.items = {}; self.order = []; self.worker = None

    def state(self, tag): return self.items.get(tag)
    def active_tag(self): return next((t for t in self.order if self.items[t]["status"] == "downloading"), None)
    def busy(self): return any(self.items[t]["status"] in ("queued", "downloading") for t in self.order)

    def enqueue(self, tag, size_gb=0.0):
        st = self.items.get(tag)
        if st and st["status"] in ("queued", "downloading"): return
        self.items[tag] = {"status": "queued", "done": 0.0, "total": 0.0, "speed": 0.0, "error": "", "size_gb": size_gb}
        if tag in self.order: self.order.remove(tag)
        self.order.append(tag); self.changed.emit(); self._next()

    def cancel(self, tag):
        st = self.items.get(tag)
        if not st: return
        if st["status"] == "queued": st["status"] = "cancelled"; self.changed.emit()
        elif st["status"] == "downloading" and self.worker: self.worker.stop()

    def dismiss(self, tag):
        if tag in self.items and self.items[tag]["status"] not in ("queued", "downloading"):
            self.items.pop(tag); self.order.remove(tag); self.changed.emit()

    def _next(self):
        if self.worker or self.active_tag(): return
        tag = next((t for t in self.order if self.items[t]["status"] == "queued"), None)
        if not tag: return
        ok, msg = self.ollama.start()
        if not ok:
            self.items[tag].update(status="failed", error=msg); self.changed.emit(); self.failed.emit(tag, msg); return self._next()
        self.items[tag]["status"] = "downloading"
        w = PullWorker(self.ollama, tag); self.worker = w
        w.progress.connect(lambda s, d, t, sp, tag=tag: self._progress(tag, s, d, t, sp))
        w.finished_ok.connect(self._done); w.failed.connect(self._fail); w.cancelled.connect(self._cancelled)
        w.start(); self.changed.emit()

    def _progress(self, tag, status, done, total, speed):
        st = self.items.get(tag)
        if st: st.update(done=done, total=total, speed=speed, phase=status); self.changed.emit()

    def _end(self):
        w = self.worker; self.worker = None
        if w: w.wait(2000)

    def _done(self, tag):
        self.items[tag]["status"] = "done"; self._end(); self.changed.emit(); self.finished.emit(tag); self._next()

    def _fail(self, tag, err):
        self.items[tag].update(status="failed", error=err); self._end(); self.changed.emit(); self.failed.emit(tag, err); self._next()

    def _cancelled(self, tag):
        self.items[tag]["status"] = "cancelled"; self._end(); self.changed.emit(); self._next()

    def shutdown(self):
        if self.worker: self.worker.stop(); self.worker.wait(3000)


class DownloadBadge(QWidget):
    """Small round download button with a progress ring and a count badge (like a messaging-app notification bubble)."""
    clicked = Signal()

    def __init__(self, parent):
        super().__init__(parent); self.setFixedSize(54, 54); self.setCursor(Qt.PointingHandCursor); self.count = 0; self.pct = 0.0; self.done = False; self.hover = False
        self.pal = {"panel": "#2f2f2f", "line": "#444", "fg": "#fff", "accent": "#fff", "accent_fg": "#000"}; self.setToolTip("Downloads"); self.hide()

    def set_state(self, count, pct, done):
        self.count, self.pct, self.done = count, pct, done; self.update()

    def enterEvent(self, e): self.hover = True; self.update()
    def leaveEvent(self, e): self.hover = False; self.update()
    def mousePressEvent(self, e): self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); pal = self.pal
        r = QRectF(5, 5, 44, 44)
        p.setPen(QPen(QColor(pal["line"]), 1.2)); p.setBrush(QColor(pal["panel"]).lighter(112 if self.hover else 100)); p.drawEllipse(r)
        if self.count and not self.done and self.pct > 0:                           # progress ring
            pen = QPen(QColor(pal["accent"]), 3.2); pen.setCapStyle(Qt.RoundCap); p.setPen(pen); p.setBrush(Qt.NoBrush)
            p.drawArc(r.adjusted(2.5, 2.5, -2.5, -2.5), 90 * 16, -int(360 * 16 * min(self.pct, 100) / 100))
        px = icons.pixmap("check" if self.done else "download", pal["fg"], 20, 2.2); p.drawPixmap(int(r.center().x() - 10), int(r.center().y() - 10), px)
        if self.count and not self.done:                                              # count bubble, top-right
            br = QRectF(self.width() - 23, 0, 22, 22); p.setPen(QPen(QColor(pal["panel"]), 2)); p.setBrush(QColor(pal["accent"])); p.drawEllipse(br)
            p.setPen(QColor(pal["accent_fg"])); f = QFont("Segoe UI", 9); f.setBold(True); p.setFont(f); p.drawText(br, Qt.AlignCenter, str(self.count))


class DownloadPopup(QFrame):
    """The detail panel (progress per download). Opened and closed from the badge."""
    def __init__(self, manager, parent):
        super().__init__(parent); self.mgr = manager; self.setObjectName("popup"); self.color = "#ffffff"; self.setFixedWidth(340)
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(14, 10, 12, 12); self.lay.setSpacing(8)
        head = QHBoxLayout(); self.title = QLabel("Downloads"); self.title.setObjectName("h2"); head.addWidget(self.title, 1)
        self.min_btn = QPushButton(); self.min_btn.setObjectName("ghost"); self.min_btn.setToolTip("Minimise"); self.min_btn.clicked.connect(self.hide); head.addWidget(self.min_btn)
        self.lay.addLayout(head)
        self.body = QWidget(); self.body.setObjectName("clear"); self.rows = QVBoxLayout(self.body); self.rows.setContentsMargins(0, 0, 0, 0); self.rows.setSpacing(10); self.lay.addWidget(self.body)
        self.hide()

    def apply_theme(self, color):
        self.color = color; self.min_btn.setIcon(icons.icon("chev_down", color, 16)); self.refresh()

    def refresh(self):
        while self.rows.count():
            it = self.rows.takeAt(0); w = it.widget()
            if w: w.hide(); w.setParent(None); w.deleteLater()
        items = [(t, self.mgr.items[t]) for t in self.mgr.order]
        if not items:
            e = QLabel("No downloads."); e.setObjectName("muted"); self.rows.addWidget(e)
        for tag, st in items[-6:]:
            box = QWidget(); box.setObjectName("clear"); v = QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(4)
            top = QHBoxLayout(); name = QLabel(tag); top.addWidget(name, 1)
            pct = 100 * st["done"] / st["total"] if st["total"] else 0
            label = {"queued": "Queued", "downloading": f"{pct:.0f}%", "done": "Done ✓", "failed": "Failed", "cancelled": "Cancelled"}[st["status"]]
            top.addWidget(QLabel(label))
            b = QPushButton(); b.setObjectName("ghost"); b.setIcon(icons.icon("x", self.color, 14))
            if st["status"] in ("queued", "downloading"): b.setToolTip("Cancel"); b.clicked.connect(lambda _=False, t=tag: self.mgr.cancel(t))
            else: b.setToolTip("Dismiss"); b.clicked.connect(lambda _=False, t=tag: self.mgr.dismiss(t))
            top.addWidget(b); v.addLayout(top)
            if st["status"] == "downloading":
                bar = QProgressBar(); bar.setRange(0, 1000); bar.setValue(int(10 * pct)); bar.setTextVisible(False); v.addWidget(bar)
                eta = fmt_eta((st["total"] - st["done"]) / st["speed"]) if st["speed"] > 0 else "—"
                d = QLabel(f"{st['done'] / 1e9:.2f} / {st['total'] / 1e9:.2f} GB · {st['speed'] / 1e6:.0f} MB/s · ETA {eta}"); d.setObjectName("muted"); v.addWidget(d)
            elif st["status"] == "failed":
                d = QLabel(st["error"][:120]); d.setObjectName("muted"); d.setWordWrap(True); v.addWidget(d)
            self.rows.addWidget(box)
        self.lay.activate(); self.setFixedHeight(self.lay.sizeHint().height())


class DownloadDock(QObject):
    """Owns the round badge and the panel it opens; keeps them in the bottom-right corner."""
    def __init__(self, manager, parent):
        super().__init__(parent); self.mgr = manager; self.host = parent
        self.badge = DownloadBadge(parent); self.panel = DownloadPopup(manager, parent)
        self.badge.clicked.connect(self.toggle); manager.changed.connect(self.refresh)
        self.hide_timer = QTimer(self); self.hide_timer.setSingleShot(True); self.hide_timer.timeout.connect(self._auto_hide)

    def apply_theme(self, pal):
        self.badge.pal = {k: pal[k] for k in ("panel", "line", "fg", "accent", "accent_fg")}; self.badge.update(); self.panel.apply_theme(pal["fg"])

    def live(self): return [s for s in self.mgr.items.values() if s["status"] in ("queued", "downloading")]

    def toggle(self):
        if self.panel.isVisible(): self.panel.hide()
        else: self.panel.refresh(); self.reposition(); self.panel.show(); self.panel.raise_()
        self.hide_timer.stop()

    def refresh(self):
        live = self.live(); act = next((s for s in live if s["status"] == "downloading" and s["total"]), None)
        pct = 100 * act["done"] / act["total"] if act else 0.0
        finished = bool(self.mgr.items) and not live
        if not self.mgr.items: self.badge.hide(); self.panel.hide(); return
        self.badge.set_state(len(live), pct, finished); self.badge.show(); self.badge.raise_()
        self.badge.setToolTip(f"{len(live)} download(s) in progress" if live else "Downloads finished")
        if self.panel.isVisible(): self.panel.refresh(); self.reposition()
        if finished: self.hide_timer.start(7000)
        else: self.hide_timer.stop()

    def _auto_hide(self):
        if not self.live() and not self.panel.isVisible(): self.badge.hide()

    def reposition(self):
        w, h = self.host.width(), self.host.height()
        self.badge.move(w - 18 - self.badge.width(), h - 34 - self.badge.height()); self.badge.raise_()
        self.panel.move(w - 18 - self.panel.width(), self.badge.y() - 10 - self.panel.height())
        if self.panel.isVisible(): self.panel.raise_()
