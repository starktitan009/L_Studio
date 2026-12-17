"""Model Store page, hardware report dialog and background hardware scan (V8)."""
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QColor, QGuiApplication, QFont
from PySide6.QtWidgets import *
import catalog as cm
import hardware as hwm
from worker import PullWorker

LEVEL_COLORS = {"great": "#6fe3a8", "ok": "#f0d36b", "slow": "#f2a35e", "toobig": "#ff8f8f"}
FILTERS = ["Recommended for my PC", "All models", "Installed", "General study", "Reasoning / maths",
           "Coding", "Images / diagrams", "Fast & light"]
FILTER_CAT = {"General study": "general", "Reasoning / maths": "reasoning", "Coding": "coding",
              "Images / diagrams": "vision", "Fast & light": "light"}
KV_TIP = ("Optional memory saver (needs an Ollama restart): in Command Prompt run\n"
          "    setx OLLAMA_FLASH_ATTENTION 1\n"
          "    setx OLLAMA_KV_CACHE_TYPE q8_0\n"
          "then quit Ollama from the tray icon and reopen it. This roughly halves the memory the\n"
          "conversation context uses, with a small quality cost. Useful for long documents.")


def fmt_gb(x):
    return f"{x:.1f} GB" if x >= 1 else f"{x * 1000:.0f} MB"


def fmt_eta(seconds):
    if seconds <= 0 or seconds > 86400:
        return "—"
    m, s = divmod(int(seconds), 60); h, m = divmod(m, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


class HardwareScanWorker(QThread):
    done = Signal(object)

    def run(self):
        try:
            self.done.emit(hwm.detect())
        except Exception as e:
            self.done.emit({"error": str(e)})


class HardwareDialog(QDialog):
    """Shown after the first scan (and from Tools > Hardware check)."""
    def __init__(self, hw, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Hardware check"); self.resize(760, 560); self.open_store = False
        layout = QVBoxLayout(self)
        head = QLabel("<b style='font-size:13pt'>Your PC</b>"); layout.addWidget(head)
        catalog = cm.load_catalog(); recs = cm.recommend(catalog, hw, settings)
        text = hwm.describe(hw)
        text += f"\n\nUsable for models: about {cm.ram_budget(hw):.0f} GB (the rest is kept free for Windows and other apps)."
        if hw.get("gpu_class") == "integrated":
            text += "\nIntegrated GPU: models run from shared system memory. Ollama decides whether the GPU helps."
        elif hw.get("gpu_class") == "dedicated":
            text += f"\nDedicated GPU memory: {hw.get('dedicated_vram_gb'):g} GB. Models that fit in it run much faster."
        text += "\n\nRecommended for this PC\n" + "\n".join("  " + l for l in cm.describe_recs(recs, catalog))
        text += "\n\nSpeed figures are estimates. Open the Models page to download any of these.\n\n" + KV_TIP
        box = QPlainTextEdit(); box.setReadOnly(True); box.setPlainText(text)
        f = QFont("Consolas", 10); f.setStyleHint(QFont.Monospace); box.setFont(f); layout.addWidget(box, 1)
        row = QHBoxLayout()
        copy = QPushButton("Copy memory-saver commands"); copy.clicked.connect(self.copy_cmds); row.addWidget(copy)
        row.addStretch()
        store = QPushButton("Open Models page"); store.setObjectName("primary"); store.clicked.connect(self.go_store); row.addWidget(store)
        close = QPushButton("Close"); close.clicked.connect(self.accept); row.addWidget(close)
        layout.addLayout(row)

    def copy_cmds(self):
        QGuiApplication.clipboard().setText("setx OLLAMA_FLASH_ATTENTION 1\nsetx OLLAMA_KV_CACHE_TYPE q8_0")

    def go_store(self):
        self.open_store = True; self.accept()
