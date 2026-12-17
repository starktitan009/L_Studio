"""Intro animation (logo appears, expands, goes black, reveals the app) and the first-run welcome card."""
import time, math
from PySide6.QtCore import Qt, Signal, QVariantAnimation, QEasingCurve, QRectF, QEvent, QObject, QTimer
from PySide6.QtGui import QPainter, QPixmap, QColor, QFont, QPainterPath
from PySide6.QtWidgets import *
from config import ASSETS_DIR, APP_NAME


def _ease_out(x): return 1 - (1 - x) ** 3
def _ease_in(x): return x ** 3
def _smoother(x): x = max(0.0, min(1.0, x)); return x * x * x * (x * (x * 6 - 15) + 10)     # quintic ease-in-out, no visible start/stop jolt


class IntroOverlay(QWidget):
    finished = Signal()
    DURATION = 3900

    def __init__(self, parent):
        super().__init__(parent)
        self.pix = QPixmap(str(ASSETS_DIR / "logo_white.png")); self.t = 0.0; self.setFocusPolicy(Qt.StrongFocus)
        self.anim = QVariantAnimation(self); self.anim.setDuration(self.DURATION); self.anim.setStartValue(0.0); self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._tick); self.anim.finished.connect(self._end)
        parent.installEventFilter(self); self.setGeometry(parent.rect())

    def eventFilter(self, obj, ev):
        if obj is self.parent() and ev.type() == QEvent.Resize: self.setGeometry(self.parent().rect())
        return False

    def start(self):
        self.setGeometry(self.parent().rect()); self.raise_(); self.show(); self.setFocus(); self.anim.start()

    def skip(self):
        if self.anim.currentTime() < self.DURATION * 0.78: self.anim.setCurrentTime(int(self.DURATION * 0.78))

    def mousePressEvent(self, e): self.skip()
    def keyPressEvent(self, e): self.skip()
    def _tick(self, v): self.t = float(v); self.update()
    def _end(self): self.hide(); self.finished.emit(); self.deleteLater()

    def paintEvent(self, e):
        t = self.t; p = QPainter(self); p.setRenderHint(QPainter.SmoothPixmapTransform); p.setRenderHint(QPainter.Antialiasing)
        veil = 1.0 if t < 0.80 else max(0.0, 1.0 - (t - 0.80) / 0.20)      # black cover fades away at the end to reveal the app
        p.fillRect(self.rect(), QColor(0, 0, 0, int(255 * veil)))
        if t < 0.24: k = _ease_out(t / 0.24); op, sc = k, 0.86 + 0.14 * k
        elif t < 0.40: op, sc = 1.0, 1.0 + 0.012 * ((t - 0.24) / 0.16)
        elif t < 0.70:
            s = (t - 0.40) / 0.30; sc = 1.012 + _ease_in(s) * 11.0; op = 1.0 if t < 0.60 else max(0.0, 1.0 - (t - 0.60) / 0.10)
        else: op, sc = 0.0, 1.0
        if op > 0:
            base = min(self.width(), self.height()) * 0.26 * sc
            p.setOpacity(op); r = QRectF((self.width() - base) / 2, (self.height() - base) / 2, base, base)
            p.drawPixmap(r, self.pix, QRectF(self.pix.rect()))


class WelcomeDialog(QDialog):
    """Asks for a name on first run."""
    def __init__(self, parent, palette):
        super().__init__(parent); self.name = ""
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint); self.setModal(True); self.setFixedSize(480, 400)
        self.setStyleSheet(f"QDialog{{background:{palette['panel2']};border:1px solid {palette['line']};border-radius:20px}}")
        v = QVBoxLayout(self); v.setContentsMargins(40, 34, 40, 32); v.setSpacing(10); v.setAlignment(Qt.AlignHCenter)
        logo = QLabel(); logo.setAlignment(Qt.AlignCenter)
        pm = QPixmap(str(ASSETS_DIR / ("logo_white.png" if palette["dark"] else "logo_black.png"))).scaled(84, 84, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        logo.setPixmap(pm); v.addWidget(logo)
        t = QLabel(f"Welcome to {APP_NAME}"); t.setAlignment(Qt.AlignCenter); t.setObjectName("h1"); v.addWidget(t)
        s = QLabel("Your private AI workspace. Models run on this PC, and your chats stay here.\nWhat should I call you?"); s.setAlignment(Qt.AlignCenter); s.setObjectName("muted"); s.setWordWrap(True); v.addWidget(s)
        v.addSpacing(8)
        self.edit = QLineEdit(); self.edit.setPlaceholderText("Your name"); self.edit.setAlignment(Qt.AlignCenter); self.edit.setMinimumHeight(44); self.edit.returnPressed.connect(self.go); v.addWidget(self.edit)
        self.btn = QPushButton("Continue"); self.btn.setObjectName("primary"); self.btn.setMinimumHeight(44); self.btn.clicked.connect(self.go); v.addWidget(self.btn)
        skip = QPushButton("Skip for now"); skip.setObjectName("ghost"); skip.clicked.connect(self.reject); v.addWidget(skip)

    def go(self):
        n = self.edit.text().strip()
        if n: self.name = n[:40]; self.accept()
        else: self.edit.setFocus()


class CinematicIntro(QWidget):
    """~9.6 s startup: a small black window with the logo, which then maximises to full screen, the logo expands to black,
    and the app is revealed. Timed to the 9.6 s music clip. Click, Esc or Space skips ahead."""
    maximize_now = Signal()      # time to show the (still invisible) main window underneath
    reveal_started = Signal()    # time to fade the music out
    finished = Signal()
    TOTAL = 9600

    def __init__(self, screen):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFocusPolicy(Qt.StrongFocus); self.setAttribute(Qt.WA_TranslucentBackground)      # transparent corners -> real rounded card
        self.pix = QPixmap(str(ASSETS_DIR / "logo_white.png")); self.screen_geo = screen.geometry(); self.t = 0.0
        self.small = QRectF(0, 0, 560, 360); self.small.moveCenter(QRectF(self.screen_geo).center())
        self.fired_max = False; self.fired_rev = False; self.begun = False
        self.setGeometry(self.small.toRect()); self.t0 = time.monotonic()
        self.pulse = QTimer(self); self.pulse.setInterval(16); self.pulse.timeout.connect(self.update)
        self.anim = QVariantAnimation(self); self.anim.setDuration(self.TOTAL); self.anim.setStartValue(0.0); self.anim.setEndValue(1.0)
        self.anim.valueChanged.connect(self._tick); self.anim.finished.connect(self._end)
        self.setWindowOpacity(0.0); self.fade_in = QVariantAnimation(self); self.fade_in.setDuration(420); self.fade_in.setStartValue(0.0); self.fade_in.setEndValue(1.0)
        self.fade_in.setEasingCurve(QEasingCurve.OutCubic); self.fade_in.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))

    def prepare(self):
        """Show a dim static frame immediately (while the main window is still being built)."""
        self.show(); self.t = 0.0; self.pulse.start(); self.fade_in.start(); self.update()      # card fades in softly

    def begin(self):
        self.pulse.stop(); self.begun = True; self.anim.start()

    def skip(self):
        if self.begun and self.anim.currentTime() < self.TOTAL * 0.84: self.anim.setCurrentTime(int(self.TOTAL * 0.84))

    def mousePressEvent(self, e): self.skip()
    def keyPressEvent(self, e): self.skip()

    def _end(self):
        self.hide(); self.finished.emit(); self.deleteLater()

    def _tick(self, v):
        self.t = float(v); t = self.t
        # window geometry: small -> full screen between 36% and 62%
        if t <= 0.34: rect = self.small
        elif t >= 0.66: rect = QRectF(self.screen_geo)
        else:
            k = _smoother((t - 0.34) / 0.32)
            full = QRectF(self.screen_geo)
            rect = QRectF(self.small.x() + (full.x() - self.small.x()) * k, self.small.y() + (full.y() - self.small.y()) * k,
                          self.small.width() + (full.width() - self.small.width()) * k, self.small.height() + (full.height() - self.small.height()) * k)
        self.setGeometry(rect.toRect())
        if not self.fired_max and t >= 0.32: self.fired_max = True; self.maximize_now.emit()
        if not self.fired_rev and t >= 0.80: self.fired_rev = True; self.reveal_started.emit()
        # the window stays fully opaque; it only fades at the very end to reveal the app (one cheap compositor operation)
        if t > 0.84: self.setWindowOpacity(1.0 - _smoother((t - 0.84) / 0.16))
        self.update()

    def paintEvent(self, e):
        t = self.t; w, h = self.width(), self.height(); p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        grow = _smoother((t - 0.34) / 0.32) if self.begun else 0.0
        radius = 30.0 * (1.0 - grow)                      # rounded card, corners straighten as it becomes full screen
        path = QPainterPath(); path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), radius, radius)
        p.fillPath(path, QColor(0, 0, 0))
        if t < 0.62:
            p.setPen(QColor(255, 255, 255, int(34 * (1.0 - grow)))); p.setBrush(Qt.NoBrush); p.drawPath(path)
        # logo: dim breathing while loading, solid hold, then big expand + fade after the maximise
        if not self.begun: op, sc = 0.40 + 0.25 * (0.5 + 0.5 * math.sin((time.monotonic() - self.t0) * 3.2)), 1.0
        elif t < 0.07: k = _ease_out(t / 0.07); op, sc = k, 0.90 + 0.10 * k
        elif t < 0.66: op, sc = 1.0, 1.0 + 0.03 * ((t - 0.07) / 0.59)
        elif t < 0.82:
            s = (t - 0.66) / 0.16; sc = 1.03 + _ease_in(s) * 10.0; op = 1.0 if t < 0.75 else max(0.0, 1.0 - (t - 0.75) / 0.07)
        else: op, sc = 0.0, 1.0
        if op > 0:
            size = min(w, h) * 0.50 * sc
            p.setOpacity(op); p.drawPixmap(QRectF((w - size) / 2, (h - size) / 2 - (min(w, h) * 0.06 if t < 0.75 else 0), size, size), self.pix, QRectF(self.pix.rect()))
        # wordmark under the logo (fades in during the hold, out as the logo expands)
        tx = 0.0 if t < 0.12 else (min(1.0, (t - 0.12) / 0.10) if t < 0.66 else max(0.0, 1.0 - (t - 0.66) / 0.05))
        if tx > 0 and t < 0.72:
            p.setOpacity(tx * 0.85); f = QFont("Segoe UI", max(8, int(min(w, h) * 0.045))); f.setLetterSpacing(QFont.AbsoluteSpacing, min(w, h) * 0.012); f.setWeight(QFont.Light)
            p.setFont(f); p.setPen(QColor(235, 235, 235)); p.drawText(QRectF(0, h * 0.72, w, h * 0.12), Qt.AlignCenter, "LAWLITE STUDIO")
