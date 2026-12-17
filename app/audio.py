"""Intro music: plays a short track with fade in/out. Fails silently if audio is unavailable."""
from pathlib import Path
from PySide6.QtCore import QObject, QUrl, QVariantAnimation, QEasingCurve
try:
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
except Exception:                                   # pragma: no cover
    QMediaPlayer = QAudioOutput = None

DEFAULT_TRACK = Path(__file__).parent.parent / "personal_audio" / "L_theme.mp3"


def resolve_track(settings):
    p = (settings.get("intro_music_path") or "").strip()
    if p and Path(p).exists(): return p
    return str(DEFAULT_TRACK) if DEFAULT_TRACK.exists() else ""


class IntroMusic(QObject):
    def __init__(self, parent=None):
        super().__init__(parent); self.player = None; self.out = None; self.anim = None; self.ok = False
        if QMediaPlayer is None: return
        try:
            self.out = QAudioOutput(self); self.player = QMediaPlayer(self); self.player.setAudioOutput(self.out); self.ok = True
        except Exception:
            self.ok = False

    def play(self, path, volume=0.7, fade_ms=500):
        if not (self.ok and path and Path(path).exists()): return False
        try:
            self.out.setVolume(0.0); self.player.setSource(QUrl.fromLocalFile(str(path))); self.player.play()
            self._ramp(0.0, max(0.0, min(volume, 1.0)), fade_ms); return True
        except Exception:
            return False

    def _ramp(self, a, b, ms, then=None):
        if self.anim: self.anim.stop()
        self.anim = QVariantAnimation(self); self.anim.setStartValue(float(a)); self.anim.setEndValue(float(b)); self.anim.setDuration(max(ms, 1))
        self.anim.setEasingCurve(QEasingCurve.InOutSine); self.anim.valueChanged.connect(lambda v: self.out.setVolume(float(v)))
        if then: self.anim.finished.connect(then)
        self.anim.start()

    def fade_out(self, ms=1500):
        if self.ok and self.player and self.player.playbackState() == QMediaPlayer.PlayingState:
            self._ramp(self.out.volume(), 0.0, ms, self.stop)

    def stop(self):
        try:
            if self.player: self.player.stop()
        except Exception: pass
