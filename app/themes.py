"""Theme palettes and the Qt stylesheet / chat-view variables generated from them."""
from string import Template

def _p(name, dark, bg, side, panel, panel2, line, fg, muted, accent, accent_fg, link, bubble, hover, select,
       danger="#5a2c34", danger_fg="#ffffff", on_bg=None, on_border=None, on_fg=None):
    return dict(name=name, dark=dark, bg=bg, side=side, panel=panel, panel2=panel2, line=line, fg=fg, muted=muted,
                accent=accent, accent_fg=accent_fg, link=link, bubble=bubble, hover=hover, select=select,
                danger=danger, danger_fg=danger_fg, on_bg=on_bg or accent, on_border=on_border or accent, on_fg=on_fg or accent_fg)

THEMES = [
    _p("Lawlite Dark", True, "#212121", "#171717", "#2f2f2f", "#2a2a2a", "#3a3a3a", "#ececec", "#a4a4a4", "#ececec", "#171717", "#7ab7ff", "#303030", "#343434", "#2c2c2c", on_bg="#2d3a52", on_border="#4a6a9c", on_fg="#d3e3ff"),
    _p("OLED Black", True, "#000000", "#000000", "#121212", "#0a0a0a", "#262626", "#f2f2f2", "#8f8f8f", "#ffffff", "#000000", "#6cb2ff", "#161616", "#1c1c1c", "#151515", on_bg="#14233b", on_border="#2f5b99", on_fg="#cfe2ff"),
    _p("Light", False, "#ffffff", "#f7f7f8", "#f4f4f5", "#ffffff", "#e3e3e6", "#1f2328", "#6b7280", "#1f2328", "#ffffff", "#0b61c4", "#f0f0f2", "#ececef", "#e9e9ee", danger="#d6455b", on_bg="#dce8ff", on_border="#7aa7ee", on_fg="#123a7a"),
    _p("Paper", False, "#faf8f4", "#f1ede5", "#ebe6db", "#f6f2ea", "#ddd6c8", "#2b2a27", "#7b766b", "#3b3a36", "#faf8f4", "#0b61c4", "#ebe6db", "#e6e0d2", "#e6e0d2", danger="#c9503f", on_bg="#e4dcc6", on_border="#b5a67e", on_fg="#3a331f"),
    _p("Sky", False, "#f6f9ff", "#eaf1fd", "#e1ebfb", "#f0f5fe", "#cddbf2", "#14233c", "#5f7394", "#2563eb", "#ffffff", "#1d4ed8", "#e1ebfb", "#d8e5fa", "#dbe7fb", danger="#d6455b"),
    _p("Solarized Light", False, "#fdf6e3", "#f5eed8", "#eee8d5", "#f8f1dc", "#ddd6bf", "#4a5c63", "#7a8a8f", "#268bd2", "#fdf6e3", "#268bd2", "#eee8d5", "#e8e1cb", "#e8e1cb", danger="#dc322f"),
    _p("Midnight", True, "#0f1626", "#0b1120", "#18233b", "#131c30", "#26324d", "#e6ecff", "#8b99bd", "#6ea8ff", "#0b1120", "#8ab8ff", "#1b2740", "#1d2b49", "#172138"),
    _p("Nord", True, "#2e3440", "#272c36", "#3b4252", "#353b49", "#4c566a", "#eceff4", "#a3adc2", "#88c0d0", "#2e3440", "#81a1c1", "#3b4252", "#434c5e", "#3b4252"),
    _p("Dracula", True, "#282a36", "#21222c", "#343746", "#2f3140", "#44475a", "#f8f8f2", "#9aa0bd", "#bd93f9", "#282a36", "#8be9fd", "#343746", "#3c4056", "#313445"),
    _p("Solarized Dark", True, "#002b36", "#00212b", "#073642", "#04303b", "#0f4a59", "#eee8d5", "#93a1a1", "#2aa198", "#002b36", "#268bd2", "#073642", "#0b4452", "#06343f"),
    _p("Gruvbox", True, "#282828", "#1d2021", "#3c3836", "#32302f", "#504945", "#ebdbb2", "#a89984", "#fabd2f", "#282828", "#83a598", "#3c3836", "#45403d", "#3a3735"),
    _p("Catppuccin Mocha", True, "#1e1e2e", "#181825", "#313244", "#2a2b3c", "#45475a", "#cdd6f4", "#9399b2", "#cba6f7", "#1e1e2e", "#89b4fa", "#313244", "#3a3b52", "#2b2c3f"),
    _p("Rosé Pine", True, "#191724", "#14121f", "#26233a", "#1f1d2e", "#393552", "#e0def4", "#908caa", "#ebbcba", "#191724", "#9ccfd8", "#26233a", "#2d2a45", "#221f34"),
    _p("Forest", True, "#14201a", "#0f1914", "#1f3027", "#192a21", "#2c4437", "#e3f1e8", "#8fb09b", "#6fd39b", "#0f1914", "#7fd4b0", "#1f3027", "#25392e", "#1b2c23"),
    _p("Sunset", True, "#221a1a", "#1a1313", "#35262a", "#2c2024", "#4a3437", "#f6e9e4", "#c19c96", "#ff8a5c", "#1a1313", "#ffb36b", "#35262a", "#402c31", "#2e2125"),
    _p("Crimson", True, "#0b0b0c", "#050505", "#17171a", "#101012", "#2a2a2e", "#f1f1f1", "#9a9a9f", "#e5173f", "#ffffff", "#ff6b81", "#1c1c20", "#1e1e22", "#141417", danger="#7a1226"),
]
SYSTEM = "System (auto)"
NAMES = [SYSTEM] + [t["name"] for t in THEMES]
_BY = {t["name"]: t for t in THEMES}


def get(name, system_dark=True):
    if name == SYSTEM:
        return _BY["Lawlite Dark" if system_dark else "Light"]
    return _BY.get(name) or _BY["Lawlite Dark"]


QSS = Template("""
QMainWindow,QDialog,QWidget{background:$bg;color:$fg;font-family:'Segoe UI';font-size:10pt}
QFrame#side{background:$side}
QFrame#card{background:$panel2;border:1px solid $line;border-radius:14px}
QFrame#popup{background:$panel;border:1px solid $line;border-radius:14px}
QLabel{background:transparent}
QWidget#clear{background:transparent}
QSpinBox::up-button,QSpinBox::down-button,QDoubleSpinBox::up-button,QDoubleSpinBox::down-button{width:0;border:0}
QListWidget#projects::item{padding:7px 10px}
QLabel#section{color:$muted;font-size:8pt;font-weight:700;padding:10px 6px 3px}
QLabel#muted{color:$muted}
QLabel#h1{font-size:17pt;font-weight:650}
QLabel#h2{font-size:12pt;font-weight:650}
QLineEdit,QTextEdit,QComboBox,QSpinBox,QDoubleSpinBox{background:$panel2;color:$fg;border:1px solid $line;border-radius:10px;padding:8px;selection-background-color:$select}
QLineEdit:focus,QTextEdit:focus,QComboBox:focus{border:1px solid $muted}
QComboBox::drop-down{border:0;width:22px}
QComboBox QAbstractItemView{background:$panel2;color:$fg;selection-background-color:$hover;border:1px solid $line;outline:0}
QPushButton{background:$panel;color:$fg;border:1px solid $line;border-radius:10px;padding:8px 12px}
QPushButton:hover{background:$hover}
QPushButton:disabled{background:$panel2;color:$muted;border:1px solid $line}
QPushButton#nav{background:transparent;border:0;text-align:left;padding:9px 12px;font-size:10.5pt;border-radius:10px}
QPushButton#nav:hover{background:$hover}
QPushButton#nav:checked{background:$select}
QPushButton#ghost{background:transparent;border:0;padding:6px 8px;border-radius:8px}
QPushButton#ghost:hover{background:$hover}
QPushButton#primary{background:$accent;color:$accent_fg;border:0;font-weight:650}
QPushButton#primary:hover{background:$accent}
QPushButton#primary:disabled{background:$line;color:$muted}
QPushButton#danger{background:$danger;color:$danger_fg;border:0}
QPushButton#send{background:$accent;color:$accent_fg;border:0;border-radius:18px;min-width:36px;max-width:36px;min-height:36px;max-height:36px;padding:0}
QPushButton#send:disabled{background:$line}
QPushButton#tog{background:transparent;border:1px solid $line;border-radius:16px;padding:5px 12px;color:$muted}
QPushButton#tog:hover{background:$hover}
QPushButton#tog:checked{background:$on_bg;border-color:$on_border;color:$on_fg}
QPushButton#chip{background:$hover;border:0;border-radius:12px;padding:4px 10px;font-size:9pt}
QPushButton#profile{background:transparent;border:0;text-align:left;padding:8px 10px;border-radius:12px}
QPushButton#profile:hover{background:$hover}
QComboBox#webmode{background:transparent;border:1px solid $line;border-radius:16px;padding:5px 10px;color:$muted}
QFrame#composer{background:$panel;border:1px solid $line;border-radius:26px}
QFrame#composer QTextEdit{background:transparent;border:0;padding:6px 4px;font-size:11pt}
QListWidget{background:transparent;border:0;outline:0}
QListWidget::item{padding:9px 10px;border-radius:10px;color:$fg}
QListWidget::item:hover{background:$hover}
QListWidget::item:selected{background:$select;color:$fg}
QListWidget#nav2{background:transparent}
QListWidget#nav2::item{padding:10px 12px;border-radius:10px;margin:1px 0}
QProgressBar{background:$line;border:0;border-radius:3px;height:6px;text-align:center}
QProgressBar::chunk{background:$accent;border-radius:3px}
QTabWidget::pane{border:0}
QTabBar::tab{background:transparent;color:$muted;padding:8px 14px;border-radius:8px;margin-right:4px}
QTabBar::tab:selected{background:$panel;color:$fg}
QTableWidget{background:$panel2;gridline-color:$line;border:1px solid $line;border-radius:8px;selection-background-color:$select;selection-color:$fg}
QHeaderView::section{background:$panel;color:$muted;border:0;border-bottom:1px solid $line;padding:7px}
QTextBrowser,QPlainTextEdit{background:$panel2;color:$fg;border:1px solid $line;border-radius:8px;padding:8px}
QCheckBox{spacing:8px;background:transparent}
QCheckBox::indicator{width:16px;height:16px;border-radius:5px;border:1px solid $muted;background:transparent}
QCheckBox::indicator:checked{background:$accent;border-color:$accent;image:url($check)}
QMenuBar{background:$side}
QMenuBar::item:selected{background:$hover}
QMenu{background:$panel;border:1px solid $line;border-radius:10px;padding:6px}
QMenu::item{padding:8px 22px 8px 14px;border-radius:7px}
QMenu::item:selected{background:$hover}
QMenu::separator{height:1px;background:$line;margin:5px 8px}
QToolTip{background:$panel;color:$fg;border:1px solid $line;padding:4px}
QScrollBar:vertical{background:transparent;width:10px;margin:0}
QScrollBar::handle:vertical{background:$line;border-radius:5px;min-height:30px}
QScrollBar::handle:vertical:hover{background:$muted}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QScrollBar:horizontal{background:transparent;height:10px}
QScrollBar::handle:horizontal{background:$line;border-radius:5px}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal{width:0}
QSlider::groove:horizontal{height:4px;background:$line;border-radius:2px}
QSlider::handle:horizontal{background:$accent;width:16px;margin:-6px 0;border-radius:8px}
QSplitter::handle{background:$side}
""")


def qss(p):
    return QSS.substitute(p)


def chat_vars(p):
    """CSS custom properties for the chat web view."""
    return {"--bg": p["bg"], "--fg": p["fg"], "--muted": p["muted"], "--line": p["line"], "--hdr": p["panel2"],
            "--hover": p["hover"], "--codebg": p["panel"], "--preBg": p["side"] if p["dark"] else p["panel2"],
            "--link": p["link"], "--bubble": p["bubble"], "--accent": p["accent"], "--accentFg": p["accent_fg"]}
