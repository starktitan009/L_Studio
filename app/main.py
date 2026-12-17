import sys, os, json, html, base64, mimetypes, re, threading
from functools import partial
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psutil, markdown
from PySide6.QtCore import Qt, QTimer, QThread, Signal, QBuffer, QIODevice, QUrl, QObject, QSize, QVariantAnimation, QEvent, QPoint, QEasingCurve, QEventLoop
from datetime import datetime
from urllib.parse import unquote, urlparse
from PySide6.QtGui import QAction, QFont, QTextCursor, QColor, QTextCharFormat, QDesktopServices, QImage, QIcon, QCursor, QPixmap, QPainter, QKeySequence
from PySide6.QtWidgets import *
from config import APP_DIR, UPLOAD_DIR, ASSETS_DIR, APP_NAME, APP_VERSION, DEFAULTS, load_settings, save_settings
from storage import Store
from ollama_client import Ollama
from intelligence import route_model, extract_document
from worker import ChatWorker, PrepWorker, IndexWorker, SwitchWorker
import hardware as hwm
import websearch as ws
from chatview import ChatView, export_pdf
from store_tab import HardwareScanWorker, HardwareDialog
import themes, icons, providers
from downloads import DownloadManager, DownloadDock
from models_page import ModelsPage
from settings_dialog import SettingsDialog
from splash import IntroOverlay, WelcomeDialog, CinematicIntro
import winstyle
from audio import IntroMusic, resolve_track
from settings_dialog import round_pixmap

SIDE_W = 272

IMG_EXT={".png",".jpg",".jpeg",".webp",".bmp",".gif"}


class ComposerEdit(QTextEdit):
    """Message box that accepts pasted images/files and dropped files."""
    files_pasted=Signal(list)
    def canInsertFromMimeData(self,src): return src.hasUrls() or src.hasImage() or super().canInsertFromMimeData(src)
    def insertFromMimeData(self,src):
        urls=[u.toLocalFile() for u in src.urls() if u.isLocalFile()] if src.hasUrls() else []
        if urls: self.files_pasted.emit(urls); return
        if src.hasImage():
            img=src.imageData()
            if isinstance(img,QImage) and not img.isNull():
                path=UPLOAD_DIR/f"pasted-{datetime.now():%Y%m%d-%H%M%S}.png"; img.save(str(path),"PNG"); self.files_pasted.emit([str(path)]); return
        super().insertFromMimeData(src)
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
        else: super().dragEnterEvent(e)
    def dragMoveEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
        else: super().dragMoveEvent(e)
    def dropEvent(self,e):
        urls=[u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls: self.files_pasted.emit(urls); e.acceptProposedAction()
        else: super().dropEvent(e)


class MetricsBus(QObject):
    data = Signal(object)


class HoverEdge(QWidget):
    """Thin invisible strip on the left edge; touching it brings back an auto-hidden sidebar."""
    entered = Signal()
    def __init__(self, parent):
        super().__init__(parent); self.setFixedWidth(7); self.setMouseTracking(True); self.hide()
    def enterEvent(self, e): self.entered.emit()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle(APP_NAME); self.resize(1500,940); self.setAcceptDrops(True)
        self.setWindowIcon(QIcon(str(ASSETS_DIR/"icon.png")))
        self.store=Store(); self.ollama=Ollama(); self.settings=load_settings()
        self.models=[]; self.running=[]; self.chat_id=None; self.jobs={}; self.zombies=[]; self.index_workers=[]; self.indexing=set()
        self.attachments=[]; self.hw=hwm.load_cached() or {}; self.hw_worker=None; self.pal=themes.get(self.settings.get("theme"),True)
        self.switch_worker=None; self.pending_switch=None; self.side_open=True; self.idle=0; self.nav_buttons=[]; self._metrics_busy=False; self._run_sig=None
        self.bus=MetricsBus(); self.bus.data.connect(self.on_metrics)
        self.downloads=DownloadManager(self.ollama,self); self.downloads.finished.connect(self.on_download_done)
        self.build_ui(); self.apply_theme(self.settings.get("theme"))
        ok,msg=self.ollama.start(self.ollama_env()); self.status.setText(msg)
        self.refresh_models(); self.refresh_chats(); self.refresh_docs(); self.reindex_missing(); self.apply_user_name()
        self.timer=QTimer(self); self.timer.timeout.connect(self.request_metrics); self.timer.start(3000); self.request_metrics()
        self.hide_timer=QTimer(self); self.hide_timer.timeout.connect(self.autohide_tick); self.hide_timer.start(500)
        if self.settings.get("sidebar_collapsed"): self.set_sidebar(False,animate=False,persist=False)

    # ---------------- layout ----------------
    def nav_button(self,icon_name,text,fn):
        b=QPushButton("  "+text); b.setObjectName("nav"); b.setIconSize(QSize(18,18)); b.setProperty("ic",icon_name); b.setCheckable(True); b.clicked.connect(lambda _=False,f=fn:(f(),self.update_nav()))
        self.sl.addWidget(b); self.nav_buttons.append(b); return b

    def build_ui(self):
        central=QWidget(); self.setCentralWidget(central); outer=QHBoxLayout(central); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        # ----- sidebar -----
        self.side_w=int(self.settings.get("sidebar_width",236))
        self.side=QFrame(); self.side.setObjectName("side"); self.side.setFixedWidth(self.side_w)
        sv=QVBoxLayout(self.side); sv.setContentsMargins(0,0,0,0)
        self.side_inner=QWidget(); self.side_inner.setObjectName("clear"); self.side_inner.setFixedWidth(self.side_w); sv.addWidget(self.side_inner,1,Qt.AlignLeft)
        self.sl=sl=QVBoxLayout(self.side_inner); sl.setContentsMargins(10,14,10,8); sl.setSpacing(1)
        head=QHBoxLayout(); head.setSpacing(8)
        self.logo_lbl=QLabel(); self.logo_lbl.setFixedSize(30,30); head.addWidget(self.logo_lbl)
        brand=QLabel(APP_NAME); brand.setObjectName("h2"); head.addWidget(brand); head.addStretch(1)
        self.collapse_btn=QPushButton(); self.collapse_btn.setObjectName("ghost"); self.collapse_btn.setToolTip("Hide sidebar (Ctrl+B)"); self.collapse_btn.clicked.connect(self.toggle_sidebar); head.addWidget(self.collapse_btn)
        sl.addLayout(head); sl.addSpacing(12)
        self.new_btn=self.nav_button("new","New chat",self.new_chat)
        self.search_btn=self.nav_button("search","Search chats",self.focus_search)
        self.models_btn=self.nav_button("models","Models",lambda:self.go_page(1))
        self.compare_nav=self.nav_button("compare","Compare models",lambda:self.go_page(2))
        self.kb_btn=self.nav_button("library","Knowledge base",lambda:self.go_page(3))
        self.search_chats=QLineEdit(); self.search_chats.setPlaceholderText("Search chats…"); self.search_chats.textChanged.connect(self.refresh_chats); self.search_chats.hide(); sl.addWidget(self.search_chats)
        ph=QHBoxLayout(); pl=QLabel("PROJECTS"); pl.setObjectName("section"); ph.addWidget(pl); ph.addStretch(1)
        self.proj_add=QPushButton(); self.proj_add.setObjectName("ghost"); self.proj_add.setToolTip("New project"); self.proj_add.clicked.connect(self.create_project); ph.addWidget(self.proj_add); sl.addLayout(ph)
        self.proj_list=QListWidget(); self.proj_list.setObjectName("projects"); self.proj_list.setMaximumHeight(118); self.proj_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.proj_list.setContextMenuPolicy(Qt.CustomContextMenu); self.proj_list.customContextMenuRequested.connect(self.project_menu); self.proj_list.currentRowChanged.connect(self.on_project_row); sl.addWidget(self.proj_list)
        self.project_box=QComboBox(); self.project_box.hide()
        rec=QLabel("RECENTS"); rec.setObjectName("section"); sl.addWidget(rec)
        self.chat_list=QListWidget(); self.chat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.chat_list.setTextElideMode(Qt.ElideRight)
        self.chat_list.setContextMenuPolicy(Qt.CustomContextMenu); self.chat_list.customContextMenuRequested.connect(self.chat_menu)
        self.chat_list.currentItemChanged.connect(self.select_chat); sl.addWidget(self.chat_list,1)
        self.mode_box=QComboBox(); self.mode_box.addItems(["General","Coding","Research","Study","Creative"]); self.mode_box.setToolTip("Mode: how the assistant approaches this chat"); sl.addWidget(self.mode_box)
        self.docs_label=QLabel(""); self.docs_label.hide()
        sl.addSpacing(6)
        self.profile_btn=QPushButton("  You"); self.profile_btn.setObjectName("profile"); self.profile_btn.setIconSize(QSize(30,30)); self.profile_btn.clicked.connect(self.profile_menu); sl.addWidget(self.profile_btn)
        outer.addWidget(self.side)
        self.side_anim=QVariantAnimation(self); self.side_anim.setEasingCurve(QEasingCurve.OutCubic); self.side_anim.valueChanged.connect(lambda v:self.side.setFixedWidth(max(int(v),0)))
        self.side_anim.finished.connect(lambda:(self.side.hide() if not self.side_open else None))
        # ----- main column -----
        main=QWidget(); ml=QVBoxLayout(main); ml.setContentsMargins(18,12,18,8); ml.setSpacing(8)
        top=QHBoxLayout(); top.setSpacing(8)
        self.open_btn=QPushButton(); self.open_btn.setObjectName("ghost"); self.open_btn.setToolTip("Show sidebar (Ctrl+B)"); self.open_btn.clicked.connect(self.toggle_sidebar); self.open_btn.hide(); top.addWidget(self.open_btn)
        self.model_box=QComboBox(); self.model_box.setMinimumWidth(270); self.model_box.setMaxVisibleItems(18)
        self.model_box.currentIndexChanged.connect(self.model_changed); self.model_box.activated.connect(self.on_model_picked); top.addWidget(self.model_box)
        self.load_pill=QLabel(""); self.load_pill.hide(); top.addWidget(self.load_pill)
        top.addStretch(1)
        self.page_title=QLabel("New chat"); self.page_title.setObjectName("muted"); top.addWidget(self.page_title)
        top.addStretch(1)
        self.route_label=QLabel(""); self.route_label.setObjectName("muted"); self.route_label.setStyleSheet("font-size:8.5pt"); top.addWidget(self.route_label)
        self.pdf_btn=QPushButton("  Export PDF"); self.pdf_btn.setObjectName("ghost"); self.pdf_btn.setToolTip("Save this whole chat as a PDF"); self.pdf_btn.clicked.connect(self.export_chat_pdf); top.addWidget(self.pdf_btn)
        ml.addLayout(top)
        self.tabs=QTabWidget(); self.tabs.tabBar().hide(); self.tabs.setDocumentMode(True)
        chatpage=QWidget(); cl=QVBoxLayout(chatpage); cl.setContentsMargins(0,0,0,0)
        self.transcript=ChatView(); self.transcript.action.connect(self.on_chat_action); self.transcript.files_dropped.connect(self.attach_paths); cl.addWidget(self.transcript,1)
        self.progress=QProgressBar(); self.progress.setRange(0,0); self.progress.setMaximumHeight(3); self.progress.hide(); cl.addWidget(self.progress)
        composer=QFrame(); composer.setObjectName("composer"); self.composer=composer; composer.setMaximumWidth(820)
        comp=QVBoxLayout(composer); comp.setContentsMargins(16,10,12,10); comp.setSpacing(6)
        self.chips_widget=QWidget(); self.chips_layout=QHBoxLayout(self.chips_widget); self.chips_layout.setContentsMargins(0,0,0,0); self.chips_layout.setSpacing(6); self.chips_widget.hide(); comp.addWidget(self.chips_widget)
        self.input=ComposerEdit(); self.input.setPlaceholderText("Message Lawlite…   (drop PDFs or images anywhere · Enter to send · Shift+Enter for a new line)"); self.input.setFixedHeight(46)
        self.input.installEventFilter(self); self.input.files_pasted.connect(self.attach_paths); self.input.document().documentLayout().documentSizeChanged.connect(self.fit_input); comp.addWidget(self.input)
        tools=QHBoxLayout(); tools.setSpacing(8)
        self.attach_btn=QPushButton(); self.attach_btn.setObjectName("tog"); self.attach_btn.setToolTip("Attach files (or drag and drop / paste)"); self.attach_btn.clicked.connect(self.attach_files); tools.addWidget(self.attach_btn)
        self.web_mode=QComboBox(); self.web_mode.setObjectName("webmode"); self.web_mode.addItems(["Web: Auto","Web: On","Web: Off"])
        self.web_mode.setToolTip("Auto: search when the question needs current information. On: always search. Off: never.")
        self.web_mode.setCurrentIndex({"auto":0,"on":1,"off":2}.get(self.settings.get("web_mode","auto"),0))
        self.web_mode.currentIndexChanged.connect(lambda i:self.save_flag("web_mode",["auto","on","off"][i])); tools.addWidget(self.web_mode)
        self.kb_check=self.make_toggle(" Knowledge","Search your added documents",self.settings.get("use_kb",True),lambda v:self.save_flag("use_kb",v)); tools.addWidget(self.kb_check)
        self.agent_check=self.make_toggle(" Agent","Use knowledge retrieval together with the web",self.settings.get("agent_mode",False),None); tools.addWidget(self.agent_check)
        self.think_check=self.make_toggle(" Thinking","Let reasoning models think before answering",self.settings.get("thinking",True),lambda v:self.save_flag("thinking",v)); tools.addWidget(self.think_check)
        tools.addStretch()
        self.stop_btn=QPushButton(); self.stop_btn.setObjectName("send"); self.stop_btn.setToolTip("Stop generating"); self.stop_btn.clicked.connect(self.stop_generation); self.stop_btn.hide(); tools.addWidget(self.stop_btn)
        self.send=QPushButton(); self.send.setObjectName("send"); self.send.setToolTip("Send"); self.send.clicked.connect(self.send_message); tools.addWidget(self.send)
        comp.addLayout(tools)
        wrap=QHBoxLayout(); wrap.addStretch(1); wrap.addWidget(composer,10); wrap.addStretch(1); cl.addLayout(wrap)
        self.tabs.addTab(chatpage,"Chat")
        self.models_page=ModelsPage(self.ollama,self.downloads,lambda:self.settings,lambda:self.models,lambda:self.running,self)
        self.models_page.models_changed.connect(self.refresh_models); self.models_page.rescan_requested.connect(lambda:self.run_hw_scan(True))
        self.models_page.load_requested.connect(self.force_load); self.models_page.unload_requested.connect(self.unload_model); self.models_page.default_requested.connect(self.set_default_model)
        self.models_page.set_hardware(self.hw); self.tabs.addTab(self.models_page,"Models")
        comparepage=QWidget(); ql=QVBoxLayout(comparepage)
        h=QLabel("Compare models"); h.setObjectName("h1"); ql.addWidget(h); ql.addWidget(QLabel("Send one prompt to two local models and compare their responses."))
        self.compare_prompt=QTextEdit(); self.compare_prompt.setPlaceholderText("Enter a prompt to compare…"); self.compare_prompt.setFixedHeight(90); ql.addWidget(self.compare_prompt)
        cr=QHBoxLayout(); self.compare_a=QComboBox(); self.compare_b=QComboBox(); cr.addWidget(self.compare_a); cr.addWidget(self.compare_b)
        self.compare_btn=QPushButton("Compare models"); self.compare_btn.setObjectName("primary"); self.compare_btn.clicked.connect(self.compare_models); cr.addWidget(self.compare_btn); ql.addLayout(cr)
        self.compare_output=QTextBrowser(); ql.addWidget(self.compare_output,1); self.tabs.addTab(comparepage,"Compare")
        docs_page=QWidget(); dl=QVBoxLayout(docs_page); h2=QLabel("Knowledge base"); h2.setObjectName("h1"); dl.addWidget(h2); dl.addWidget(QLabel("Documents stored locally and used as context when relevant."))
        self.doc_list=QListWidget(); dl.addWidget(self.doc_list,1)
        dr=QHBoxLayout(); add=QPushButton("Add documents"); add.setObjectName("primary"); add.clicked.connect(self.add_documents); dr.addWidget(add)
        rem=QPushButton("Remove selected"); rem.clicked.connect(self.remove_document); dr.addWidget(rem)
        rx=QPushButton("Re-index / retry embeddings"); rx.clicked.connect(self.reindex_missing); dr.addWidget(rx); dr.addStretch(1); dl.addLayout(dr)
        self.tabs.addTab(docs_page,"Knowledge")
        self.tabs.currentChanged.connect(lambda i:(self.update_title(),self.update_nav()))
        ml.addWidget(self.tabs,1)
        foot=QHBoxLayout(); self.status=QLabel("Connecting to Ollama…"); self.status.setObjectName("muted"); self.status.setStyleSheet("font-size:8.5pt"); foot.addWidget(self.status,1)
        self.metrics=QLabel("CPU — · RAM —"); self.metrics.setObjectName("muted"); self.metrics.setStyleSheet("font-size:8.5pt"); foot.addWidget(self.metrics)
        self.loaded=QLabel(""); self.loaded.setObjectName("muted"); self.loaded.setStyleSheet("font-size:8.5pt"); foot.addWidget(self.loaded); ml.addLayout(foot)
        outer.addWidget(main,1)
        self.edge=HoverEdge(central); self.edge.entered.connect(lambda:(self.set_sidebar(True,persist=False)))
        self.dock=DownloadDock(self.downloads,central)
        self.create_menus(); self.refresh_projects(); self.update_nav()

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,"edge"):
            self.edge.setGeometry(0,0,7,self.centralWidget().height()); self.edge.raise_(); self.dock.reposition()

    # ---------------- theme & icons ----------------
    def system_dark(self):
        try: return QApplication.styleHints().colorScheme()!=Qt.ColorScheme.Light
        except Exception: return True

    def apply_theme(self,name):
        self.pal=p=themes.get(name,self.system_dark())
        cache=APP_DIR/"cache"; cache.mkdir(exist_ok=True); chk=cache/f"check_{p['accent_fg'][1:]}.png"
        if not chk.exists(): icons.pixmap("check",p["accent_fg"],16,3.2).save(str(chk))
        QApplication.instance().setStyleSheet(themes.qss({**p,"check":chk.as_posix()}))
        colw={"narrow":680,"normal":780,"wide":960,"full":1500}.get(self.settings.get("chat_width","normal"),780)
        self.transcript.apply_theme(p,themes.chat_vars(p),self.settings.get("chat_font_px",16),colw); self.composer.setMaximumWidth(colw+60)
        if self.isVisible(): winstyle.apply(self,p)
        self.models_page.apply_theme(p); self.dock.apply_theme(p)
        self.load_pill.setStyleSheet(f"background:{p['panel']};border-radius:11px;padding:3px 12px;color:{p['fg']};font-size:9pt")
        self.refresh_icons()

    def refresh_icons(self):
        p=self.pal; fg=p["fg"]; mu=p["muted"]
        self.logo_lbl.setPixmap(QPixmap(str(ASSETS_DIR/("logo_white.png" if p["dark"] else "logo_black.png"))).scaled(28,28,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        for b in self.nav_buttons: b.setIcon(icons.icon(b.property("ic"),fg,18))
        self.proj_add.setIcon(icons.icon("plus",mu,16)); self.collapse_btn.setIcon(icons.icon("panel",mu,18)); self.open_btn.setIcon(icons.icon("panel",mu,18)); self.pdf_btn.setIcon(icons.icon("file",mu,16))
        self.attach_btn.setIcon(icons.icon("clip",mu,16)); self.send.setIcon(icons.icon("up",p["accent_fg"],18)); self.stop_btn.setIcon(icons.icon("stop",p["accent_fg"],18))
        for b,ic in ((self.kb_check,"library"),(self.agent_check,"bolt"),(self.think_check,"brain")): b.setIcon(icons.icon(ic,mu,15))
        self.refresh_profile()

    def showEvent(self,e):
        super().showEvent(e); winstyle.apply(self,self.pal)

    def refresh_profile(self):
        name=self.settings.get("user_name") or "You"; p=self.pal
        av=self.settings.get("avatar_path","")
        if av and Path(av).exists():
            pm=round_pixmap(av,60)
            if not pm.isNull(): self.profile_btn.setIcon(QIcon(pm)); self.profile_btn.setText("  "+name); return
        px=QPixmap(60,60); px.fill(Qt.transparent); pt=QPainter(px); pt.setRenderHint(QPainter.Antialiasing); pt.setBrush(QColor(p["accent"])); pt.setPen(Qt.NoPen); pt.drawEllipse(0,0,60,60)
        pt.setPen(QColor(p["accent_fg"])); f=QFont("Segoe UI",22); f.setBold(True); pt.setFont(f); pt.drawText(px.rect(),Qt.AlignCenter,name[:1].upper()); pt.end()
        self.profile_btn.setIcon(QIcon(px)); self.profile_btn.setText("  "+name)

    def apply_user_name(self):
        self.transcript.set_user_name(self.settings.get("user_name","")); self.refresh_profile()
        if self.chat_id and not self.store.messages(self.chat_id): self.transcript.show_chat([])

    # ---------------- sidebar behaviour ----------------
    def toggle_sidebar(self): self.set_sidebar(not self.side_open)

    def set_sidebar(self,open_,animate=True,persist=True):
        if open_==self.side_open and (self.side.isVisible()==open_): return
        self.side_open=open_; self.idle=0
        if open_: self.side.show()
        self.side_anim.stop(); self.side_anim.setStartValue(self.side.width()); self.side_anim.setEndValue(self.side_w if open_ else 0)
        self.side_anim.setDuration(240 if (animate and not self.settings.get('reduce_motion')) else 1); self.side_anim.start()
        self.open_btn.setVisible(not open_); self.edge.setVisible(not open_ and bool(self.settings.get("sidebar_autohide")))
        if persist: self.settings["sidebar_collapsed"]=not open_; save_settings(self.settings)

    def autohide_tick(self):
        if not self.settings.get("sidebar_autohide") or not self.side_open: self.idle=0; return
        over=self.side.rect().contains(self.side.mapFromGlobal(QCursor.pos()))
        if over or self.search_chats.hasFocus() or QApplication.activePopupWidget() is not None or not self.isActiveWindow(): self.idle=0; return
        self.idle+=500
        if self.idle>=3500: self.set_sidebar(False,persist=False)

    def go_page(self,i):
        self.tabs.setCurrentIndex(i)
        if i==1: self.models_page.refresh()

    def update_nav(self):
        i=self.tabs.currentIndex() if hasattr(self,"tabs") else 0
        for b,idx in ((self.models_btn,1),(self.compare_nav,2),(self.kb_btn,3)): b.setChecked(i==idx)
        self.new_btn.setChecked(False); self.search_btn.setChecked(False)

    def focus_search(self):
        self.go_page(0); vis=not self.search_chats.isVisible(); self.search_chats.setVisible(vis)
        if vis: self.search_chats.setFocus()
        else: self.search_chats.clear()

    def chat_menu(self,pos):
        it=self.chat_list.itemAt(pos)
        if not it: return
        self.chat_list.setCurrentItem(it); menu=QMenu(self)
        menu.addAction(icons.icon("edit",self.pal["fg"],16),"Rename",self.rename_chat)
        menu.addAction(icons.icon("file",self.pal["fg"],16),"Export as PDF…",self.export_chat_pdf)
        menu.addSeparator(); menu.addAction(icons.icon("trash",self.pal["fg"],16),"Delete",self.delete_chat)
        menu.exec(self.chat_list.mapToGlobal(pos))

    def profile_menu(self):
        menu=QMenu(self); fg=self.pal["fg"]
        menu.addAction(icons.icon("gear",fg,16),"Settings",lambda:self.open_settings("General")); menu.addAction(icons.icon("palette",fg,16),"Themes",lambda:self.open_settings("Appearance"))
        menu.addAction(icons.icon("key",fg,16),"Cloud models & API keys",lambda:self.open_settings("Cloud & API keys")); menu.addSeparator()
        menu.addAction(icons.icon("plus",fg,16),"New project…",self.create_project); menu.addAction(icons.icon("minus",fg,16),"Remove current project",self.remove_project); menu.addSeparator()
        menu.addAction(icons.icon("cpu",fg,16),"Hardware check…",lambda:self.run_hw_scan(True)); menu.addAction(icons.icon("download",fg,16),"Export backup…",self.export_backup)
        menu.addAction(icons.icon("refresh",fg,16),"Import backup…",self.import_backup); menu.addAction(icons.icon("folder",fg,16),"Open data folder",self.open_data_folder); menu.addSeparator()
        menu.addAction(icons.icon("info",fg,16),"About "+APP_NAME,lambda:self.open_settings("About"))
        g=self.profile_btn.mapToGlobal(QPoint(0,0)); menu.exec(QPoint(g.x(),g.y()-menu.sizeHint().height()-6))

    def create_menus(self):
        def act(text,key,fn):
            a=QAction(text,self); a.setShortcut(QKeySequence(key)); a.triggered.connect(fn); self.addAction(a); return a
        act("New chat","Ctrl+N",self.new_chat); act("Toggle sidebar","Ctrl+B",self.toggle_sidebar); act("Search chats","Ctrl+K",self.focus_search)
        act("Settings","Ctrl+,",lambda:self.open_settings("Profile")); act("Export chat as PDF","Ctrl+Shift+E",self.export_chat_pdf)
        self.menuBar().setVisible(False)

    def eventFilter(self,obj,event):
        if obj is self.input and event.type()==QEvent.Type.KeyPress and event.key() in (Qt.Key_Return,Qt.Key_Enter):
            mods=event.modifiers(); ctrl=bool(mods&Qt.ControlModifier); shift=bool(mods&Qt.ShiftModifier)
            if self.settings.get("enter_to_send",True):
                if not shift: self.send_message(); return True
            elif ctrl: self.send_message(); return True
        return super().eventFilter(obj,event)

    def cur_model(self):
        return self.model_box.currentData() or ""

    def set_model_box(self,mid):
        if not mid: return
        self.model_box.blockSignals(True)
        i=self.model_box.findData(mid)
        if i<0: self.model_box.insertItem(0,f"{mid}  (not available)",mid); i=0
        self.model_box.setCurrentIndex(i); self.model_box.blockSignals(False)

    def refresh_models(self):
        err=""
        try: self.models=self.ollama.models()
        except Exception as e: self.models=[]; err=str(e)
        names=[m["name"] for m in self.models]; old=self.cur_model()
        self.model_box.blockSignals(True); self.model_box.clear()
        for n in names: self.model_box.addItem(n,n)
        cloud=providers.cloud_models()
        if cloud:
            if names: self.model_box.insertSeparator(self.model_box.count())
            for mid,disp,pname in cloud: self.model_box.addItem(f"☁  {disp}   ·   {pname}",mid)
        self.model_box.blockSignals(False)
        if old and self.model_box.findData(old)>=0: self.set_model_box(old)
        elif self.model_box.count(): self.model_box.setCurrentIndex(0)
        for box in (self.compare_a,self.compare_b):
            box.blockSignals(True); box.clear(); box.addItems(names); box.blockSignals(False)
        if err: self.status.setText(f"Ollama unavailable · {err}")
        elif names or cloud:
            self.status.setText(f"Ready · {len(names)} local model{'s' if len(names)!=1 else ''}"+(f" · {len(cloud)} cloud" if cloud else ""))
            if not self.chat_id: self.new_chat()
        else: self.status.setText("Ollama is running but no models are installed. Open Models to download one.")
        if hasattr(self,"models_page"): self.models_page.refresh()

    def refresh_chats(self):
        keep=self.chat_id; self.chat_list.blockSignals(True); self.chat_list.clear()
        for c in self.store.chats(self.search_chats.text(),self.project_box.currentData()):
            it=QListWidgetItem(("● " if c["id"] in self.jobs else "")+c["title"]); it.setData(Qt.UserRole,c["id"]); self.chat_list.addItem(it)
            if c["id"]==keep: self.chat_list.setCurrentItem(it)
        self.chat_list.blockSignals(False); self.update_title()

    def refresh_projects(self):
        keep=self.project_box.currentData()
        self.project_box.blockSignals(True); self.project_box.clear(); self.project_box.addItem("All chats",None)
        for p in self.store.projects(): self.project_box.addItem(p["name"],p["id"])
        i=self.project_box.findData(keep); self.project_box.setCurrentIndex(max(i,0)); self.project_box.blockSignals(False)
        self.proj_list.blockSignals(True); self.proj_list.clear()
        for i in range(self.project_box.count()):
            it=QListWidgetItem(("▸ " if i else "")+self.project_box.itemText(i)); it.setData(Qt.UserRole,self.project_box.itemData(i)); self.proj_list.addItem(it)
        self.proj_list.setCurrentRow(self.project_box.currentIndex()); self.proj_list.blockSignals(False)

    def on_project_row(self,row):
        if row<0: return
        self.project_box.setCurrentIndex(row); self.go_page(0); self.refresh_chats()

    def project_menu(self,pos):
        it=self.proj_list.itemAt(pos)
        if not it or it.data(Qt.UserRole) is None: return
        self.proj_list.setCurrentItem(it); menu=QMenu(self)
        menu.addAction(icons.icon("edit",self.pal["fg"],16),"Rename project",self.rename_project)
        menu.addAction(icons.icon("trash",self.pal["fg"],16),"Delete project",self.remove_project)
        menu.exec(self.proj_list.mapToGlobal(pos))

    def rename_project(self):
        pid=self.project_box.currentData()
        if pid is None: return
        name,ok=QInputDialog.getText(self,"Rename project","Project name:",text=self.project_box.currentText())
        if ok and name.strip(): self.store.rename_project(pid,name.strip()); self.refresh_projects()

    def refresh_docs(self):
        self.doc_list.clear()
        for d in self.store.documents():
            mode="semantic" if d["chunks"] and d["vecs"]==d["chunks"] else "keyword only"
            it=QListWidgetItem(f'{d["name"]}  ·  {d["added"][:10]}  ·  {d["chunks"]} chunks · {mode}'); it.setData(Qt.UserRole,d["id"]); self.doc_list.addItem(it)
        self.docs_label.setText(f"{self.doc_list.count()} indexed documents")

    def new_chat(self):
        model=self.cur_model()
        if not model: return
        self.go_page(0)
        self.chat_id=self.store.create_chat(model,self.mode_box.currentText(),self.project_box.currentData())
        self.transcript.show_chat([]); self.update_title()
        self.refresh_chats()

    def select_chat(self,item,previous=None):
        if not item: return
        self.chat_id=item.data(Qt.UserRole); c=self.store.get_chat(self.chat_id)
        if c:
            self.mode_box.setCurrentText(c["mode"] or "General")
            idx=self.project_box.findData(c["project_id"]); self.project_box.setCurrentIndex(max(idx,0))
            self.set_model_box(c["model"] or "")
        self.go_page(0); self.render_chat()

    def render_message(self,role,body,thinking="",mid=None):
        self.transcript.add_message(role,body,thinking)

    def render_chat(self):
        self.transcript.show_chat(self.store.messages(self.chat_id) if self.chat_id else [])
        if self.chat_id in self.jobs: self.render_live(self.chat_id)
        self.update_busy(); self.update_title()

    def render_live(self,cid):
        job=self.jobs.get(cid)
        if job: self.transcript.live_update(job["label"],job["thinking"],job["content"],job.get("status",""))

    def update_title(self):
        if not hasattr(self,"tabs"): return
        i=self.tabs.currentIndex()
        if i==0:
            c=self.store.get_chat(self.chat_id) if self.chat_id else None
            self.page_title.setText(c["title"] if c else "New chat")
        else: self.page_title.setText(self.tabs.tabText(i))

    def on_chat_action(self,url):
        if url.startswith("app://prompt/"):
            self.input.setPlainText(unquote(url[len("app://prompt/"):])); self.input.setFocus()
            self.input.moveCursor(QTextCursor.MoveOperation.End)

    def make_toggle(self,text,tip,state,cb):
        b=QPushButton(text); b.setObjectName("tog"); b.setCheckable(True); b.setChecked(bool(state)); b.setToolTip(tip)
        if cb: b.toggled.connect(cb)
        return b

    def fit_input(self,size):
        self.input.setFixedHeight(max(46,min(int(size.height())+18,180)))

    def save_flag(self,key,value):
        self.settings[key]=value; save_settings(self.settings)

    def update_busy(self):
        busy=self.chat_id in self.jobs
        self.send.setEnabled(not busy); self.stop_btn.setVisible(busy); self.progress.setVisible(bool(self.jobs))

    def model_changed(self,idx):
        model=self.cur_model()
        if model and self.chat_id: self.store.update_chat(self.chat_id,model=model)

    def on_model_picked(self,idx):
        """User chose a model in the picker: free the old one and load the new one in the background."""
        model=self.cur_model()
        if not model: return
        if providers.is_cloud(model):
            if self.settings.get("unload_on_switch",True): self.request_switch("")      # cloud chat: release local memory
            self.status.setText(f"Using cloud model {providers.split(model)[1]}")
        else: self.request_switch(model)

    def request_switch(self,target,force=False):
        if not force and not (self.settings.get("unload_on_switch",True) or self.settings.get("preload_on_select",True)): return
        self.pending_switch=(target,force)
        if self.switch_worker and self.switch_worker.isRunning(): return
        self.run_switch()

    def run_switch(self):
        if not self.pending_switch: return
        target,force=self.pending_switch; self.pending_switch=None
        w=SwitchWorker(self.ollama,target,self.settings.get("unload_on_switch",True),force or (self.settings.get("preload_on_select",True) and bool(target)),self.settings.get("keep_alive","10m"))
        w.status.connect(self.on_switch_status); w.done.connect(self.on_switch_done); self.switch_worker=w; w.start()

    def on_switch_status(self,text):
        self.load_pill.setText("  "+text); self.load_pill.show(); self.status.setText(text)

    def on_switch_done(self,target,ok,err):
        w=self.switch_worker; self.switch_worker=None
        if w: w.wait(300)
        if self.pending_switch: self.run_switch(); return
        self.load_pill.hide()
        self.status.setText((f"{target} is ready" if target else "Local memory freed") if ok else f"Could not load {target}: {err}")
        self.request_metrics()

    def force_load(self,tag):
        self.set_model_box(tag); self.go_page(0); self.request_switch(tag,force=True)

    def unload_model(self,tag):
        threading.Thread(target=lambda:(self.ollama.unload(tag),),daemon=True).start()
        self.status.setText(f"Unloading {tag}…"); QTimer.singleShot(1500,self.request_metrics)

    def set_default_model(self,cat,tag):
        self.settings["preferred_"+cat]=tag; save_settings(self.settings); self.status.setText(f"{tag} is now your preferred {cat} model")

    def on_download_done(self,tag):
        self.status.setText(f"Downloaded {tag}"); self.refresh_models()

    # ---------------- background metrics (never blocks the UI) ----------------
    def request_metrics(self):
        if self._metrics_busy: return
        self._metrics_busy=True
        def job():
            try: r=self.ollama.running()
            except Exception: r=None
            self.bus.data.emit(r)
        threading.Thread(target=job,daemon=True).start()

    def on_metrics(self,running):
        self._metrics_busy=False
        vm=psutil.virtual_memory(); self.metrics.setText(f"CPU {psutil.cpu_percent():.0f}%  ·  RAM {vm.percent:.0f}% ({vm.used/1024**3:.1f}/{vm.total/1024**3:.1f} GB)")
        if running is None: return
        self.running=running; names=sorted(x.get("name","") for x in running)
        self.loaded.setText("Loaded: "+", ".join(names) if names else "")
        sig=tuple(names)
        if sig!=self._run_sig:
            self._run_sig=sig
            if self.tabs.currentIndex()==1: self.models_page.refresh()

    def memory_ok(self,model):
        if providers.is_cloud(model): return True
        try:
            sizes={x["name"]:x.get("size",0) for x in self.models}; running=self.running
            loaded={x.get("name") for x in running}
            if model in loaded: return True
            used=0 if self.settings.get("unload_on_switch",True) else sum(x.get("size",0) for x in running); need=sizes.get(model,0)
            budget=psutil.virtual_memory().total-6*1024**3
            if used+need>budget:
                return QMessageBox.question(self,"Memory warning",
                    f"{model} needs ~{need/1024**3:.1f} GB but only ~{max(budget-used,0)/1024**3:.1f} GB is available for models on this PC. "
                    f"It may be very slow or fail to load. Continue?")==QMessageBox.Yes
        except Exception: pass
        return True

    def full_system_prompt(self):
        now=datetime.now().astimezone(); s=self.settings
        parts=[(s.get("system_prompt") or DEFAULTS["system_prompt"]).strip(),
               "Your name is Lawlite AI. You run inside the desktop app Lawlite Studio on the user's own PC. If earlier messages call you by a different name, that name is outdated.",
               f"The current date and time on the user's PC is {now:%A, %d %B %Y, %H:%M} ({now.tzname() or 'local time'}). Use it whenever the user asks for today's date, the time or the day, and for relative dates. Never say you cannot know the date."]
        if s.get("user_name"): parts.append(f"The user's name is {s['user_name']}.")
        if s.get("about_me"): parts.append("About the user: "+s["about_me"])
        if s.get("reply_style"): parts.append("How the user wants you to respond: "+s["reply_style"])
        return "\n\n".join(parts)

    def clean_text(self,text):
        text=re.split(r"\n+---\n\*\*Sources\*\*",text)[0]
        text=re.sub(r"(?m)^> ⚠ Web search.*\n*","",text)
        return re.sub(r"(?i)lohith( ai)?","Lawlite AI",text).strip()

    def build_messages(self,cid,prompt,hits,attachments):
        c=self.store.get_chat(cid); mode=(c["mode"] if c else "General") or "General"
        system=self.full_system_prompt()
        if mode=="Coding": system+=" Prioritise correct, runnable code, explain assumptions, and show complete files when requested."
        elif mode=="Research": system+=" Separate established facts from uncertainty. Cite URLs when web search results are supplied."
        elif mode=="Study": system+=" Teach step by step, define terms, then give examples and a short recap."
        if hits:
            system+="\n\nKnowledge base excerpts (numbered). Use them when relevant and cite them like [1]:\n"+"\n\n".join(
                f"[{i}] ({h['name']}, part {h['idx']+1})\n{h['text']}" for i,h in enumerate(hits,1))
        messages=[{"role":"system","content":system}]
        for m in self.store.messages(cid): messages.append({"role":m["role"],"content":self.clean_text(m["content"])})
        if attachments:
            images=[a["base64"] for a in attachments if a["kind"]=="image"]; texts=[a["text"] for a in attachments if a["kind"]!="image"]
            current=messages[-1]
            if texts: current["content"]+="\n\nAttached file excerpts:\n"+"\n\n".join(texts)
            if images: current["images"]=images
        return messages

    def send_message(self):
        if self.chat_id in self.jobs: return
        prompt=self.input.toPlainText().strip()
        if not prompt and not self.attachments: return
        if not self.chat_id: self.new_chat()
        if not prompt: prompt="Please analyse the attached file(s)."
        cid=self.chat_id; model=self.cur_model()
        if self.settings.get("auto_route",True) and model and not providers.is_cloud(model):
            routed=route_model(prompt,self.models,self.settings,self.mode_box.currentText(),any(a["kind"]=="image" for a in self.attachments))
            if routed and routed!=model:
                model=routed; self.set_model_box(model)
                if self.settings.get("unload_on_switch",True): self.request_switch(model)
        if not model: QMessageBox.warning(self,"No model","Install or select a model first. Open Models to download one."); return
        client,bare=self.get_client(model)
        if providers.is_cloud(model) and providers.needs_key(providers.split(model)[0]) and not providers.get_key(providers.split(model)[0]):
            QMessageBox.warning(self,"API key needed","Add your API key in Settings > Cloud & API keys."); self.open_settings("Cloud & API keys"); return
        if not self.memory_ok(model): return
        attachments=self.attachments; self.attachments=[]; self.refresh_attachment_chips()
        self.store.update_chat(cid,model=model,mode=self.mode_box.currentText(),project_id=self.project_box.currentData())
        history=[{"role":x["role"],"content":self.clean_text(x["content"])} for x in self.store.messages(cid)]
        self.store.add_message(cid,"user",prompt); self.transcript.add_message("user",prompt); self.update_title()
        self.input.clear(); self.route_label.setText(f"Using {bare}")
        job={"model":model,"label":bare,"client":client,"bare":bare,"prompt":prompt,"attachments":attachments,"content":"","thinking":"","last_kind":"","hits":[],"worker":None,"stopped":False,"status":"","web_sources":[],"web_requested":False,"warn":""}
        self.jobs[cid]=job; self.refresh_chats(); self.render_live(cid); self.update_busy()
        web_mode=["auto","on","off"][self.web_mode.currentIndex()]
        use_web=bool(self.settings.get("web_search",True)) and ws.needs_search(prompt,web_mode)
        job["web_requested"]=use_web
        use_kb=self.kb_check.isChecked() or self.agent_check.isChecked() or self.settings.get("agent_mode")
        prep=PrepWorker(self.ollama,prompt,use_web,use_kb,{"model":bare,"client":client,"history":history,"settings":dict(self.settings)}); job["prep"]=prep
        prep.status.connect(partial(self.on_prep_status,cid)); prep.done.connect(partial(self.start_generation,cid)); prep.start()
        self.status.setText(f"Preparing {bare}…")

    def get_client(self,model):
        if providers.is_cloud(model):
            pid,bare=providers.split(model); return providers.CloudClient(pid),bare
        return self.ollama,model

    def looks_like_search(self,p):
        p=p.lower()
        return any(x in p for x in ["latest","today","current","news","recent","search the web","look up","price now","2026"])

    def on_prep_status(self,cid,text):
        job=self.jobs.get(cid)
        if not job: return
        job["status"]=text; self.status.setText(text)
        if cid==self.chat_id: self.render_live(cid)

    def start_generation(self,cid,ctx):
        job=self.jobs.get(cid)
        if not job: return
        if job["stopped"]:
            self.jobs.pop(cid,None); self.refresh_chats(); self.status.setText("Stopped")
            if cid==self.chat_id: self.render_chat()
            return
        job["hits"]=ctx.get("hits",[]); job["web_sources"]=ctx.get("web_sources",[]); job["status"]=""
        messages=self.build_messages(cid,job["prompt"],job["hits"],job["attachments"])
        if ctx.get("web"): messages[-1]["content"]=ctx["web"].strip()+"\n\nUSER QUESTION:\n"+messages[-1]["content"]
        job["warn"]=ctx.get("warn",""); job["web_error"]=ctx.get("web_error","")
        opts={"temperature":self.settings.get("temperature",.7),"num_ctx":self.settings.get("num_ctx",8192)}
        if self.settings.get("cpu_threads"): opts["num_thread"]=int(self.settings["cpu_threads"])
        w=ChatWorker(job["client"],job["bare"],messages,opts,self.settings.get("keep_alive","10m"),self.think_check.isChecked())
        job["worker"]=w
        w.chunk.connect(partial(self.on_chunk,cid)); w.failed.connect(partial(self.on_error,cid)); w.finished_text.connect(partial(self.on_finished,cid))
        w.start()
        self.status.setText(ctx.get("warn") or f"Generating with {job['label']}…")

    def stop_generation(self):
        job=self.jobs.get(self.chat_id)
        if not job: return
        job["stopped"]=True
        if job["worker"]: job["worker"].stop()

    def on_chunk(self,cid,kind,part):
        job=self.jobs.get(cid)
        if not job: return
        job[kind]+=part
        if cid!=self.chat_id: return
        self.transcript.live_update(job["label"],job["thinking"],job["content"],"")

    def on_finished(self,cid,content,thinking):
        job=self.jobs.pop(cid,None)
        if job is None: return
        cites=getattr(job.get("client"),"citations",None)
        if cites and not job.get("web_sources"):
            job["web_sources"]=[{"n":i,"title":urlparse(u).netloc,"url":u,"domain":urlparse(u).netloc} for i,u in enumerate(cites,1)]
        lines=[]
        if job.get("hits"): lines+=[f"[{i}] {h['name']} · part {h['idx']+1}" for i,h in enumerate(job["hits"],1)]
        if job.get("web_sources"): lines+=ws.source_lines(job["web_sources"])
        if content.strip() and job.get("web_requested") and not job.get("web_sources"):
            content="> ⚠ Web search returned nothing ("+(job.get("web_error") or "no results")[:140].replace("\n"," ")+"). This answer comes from the local model only.\n\n"+content
        if content.strip() and lines: content+="\n\n---\n**Sources**\n\n"+"\n".join(lines)
        if content.strip() or thinking.strip():
            self.store.add_message(cid,"assistant",content.strip() or "*(no answer produced)*",thinking)
        self.refresh_chats()
        if cid==self.chat_id: self.render_chat()
        self.update_busy(); self.route_label.setText(""); self.status.setText(f"Ready · {job['label']} finished · saved locally")

    def on_error(self,cid,error):
        job=self.jobs.pop(cid,None)
        self.refresh_chats(); self.update_busy()
        if job is None: return
        self.status.setText("Generation failed")
        if cid==self.chat_id: self.transcript.live_end(); self.transcript.show_error(f"Generation error: {error}")

    def start_index(self,name,path,body,doc_id=None):
        if doc_id is not None:
            if doc_id in self.indexing: return
            self.indexing.add(doc_id)
        w=IndexWorker(self.ollama,name,path,body,doc_id); self.index_workers.append(w)
        w.done.connect(self.on_indexed); w.finished.connect(partial(self._index_done,w)); w.start()
        self.status.setText(f"Indexing {name}…")
    def _index_done(self,w):
        if w in self.index_workers: self.index_workers.remove(w)
    def on_indexed(self,res):
        doc_id=res["doc_id"]; self.indexing.discard(doc_id)
        if doc_id is None: doc_id=self.store.add_document(res["name"],res["path"],res["body"])
        self.store.set_chunks(doc_id,res["chunks"],res["vecs"]); self.refresh_docs()
        if res["vecs"] is None: self.status.setText("Embedding model unavailable — keyword search only. Run: ollama pull nomic-embed-text")
        else: self.status.setText(f"Indexed {res['name']} · {len(res['chunks'])} chunks (semantic)")
    def reindex_missing(self):
        try: rows=self.store.docs_needing_index()
        except Exception: return
        for r in rows: self.start_index(r["name"],"",r["content"],r["id"])

    def ollama_env(self):
        env={"OLLAMA_MAX_LOADED_MODELS":str(int(self.settings.get("max_loaded_models",3)))}
        if self.settings.get("kv_cache_q8"): env.update({"OLLAMA_FLASH_ATTENTION":"1","OLLAMA_KV_CACHE_TYPE":"q8_0"})
        return env

    def startup_hw_check(self):
        if not self.hw: self.run_hw_scan(True)           # first launch: scan and show the report
        elif hwm.is_stale(self.hw): self.run_hw_scan(False)

    def run_hw_scan(self,show):
        if self.hw_worker and self.hw_worker.isRunning(): return
        self.status.setText("Scanning hardware…")
        self.hw_worker=HardwareScanWorker(); self.hw_worker.done.connect(partial(self.on_hw_done,show)); self.hw_worker.start()

    def on_hw_done(self,show,res):
        if "error" in res: self.status.setText(f"Hardware scan failed: {res['error']}"); return
        self.hw=res; self.models_page.set_hardware(res); self.status.setText("Hardware scan complete")
        if not self.settings.get("hw_prompted") or show:
            self.settings["hw_prompted"]=True; save_settings(self.settings)
            dlg=HardwareDialog(res,self.settings,self); dlg.exec()
            if dlg.open_store: self.go_page(1)

    def closeEvent(self,e):
        try: self.downloads.shutdown()
        except Exception: pass
        try:
            if self.settings.get('auto_backup',True): self.store.backup()
        except Exception: pass
        if self.switch_worker: self.switch_worker.wait(1500)
        for j in list(self.jobs.values()):
            for w in (j.get("worker"),j.get("prep")):
                if w:
                    if hasattr(w,"stop"): w.stop()
                    w.wait(1500)
        super().closeEvent(e)

    def attach_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Attach files",str(Path.home()),
            "Supported files (*.pdf *.docx *.txt *.md *.csv *.xlsx *.py *.js *.jsx *.json *.html *.css *.ino *.png *.jpg *.jpeg *.webp *.bmp *.gif);;All files (*.*)")
        self.attach_paths(paths)

    def image_b64(self,p):
        img=QImage(str(p))
        if img.isNull(): raise ValueError("could not read this image")
        if max(img.width(),img.height())>1568: img=img.scaled(1568,1568,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        buf=QBuffer(); buf.open(QIODevice.WriteOnly); img.save(buf,"PNG" if p.suffix.lower()==".png" else "JPEG",90)
        return base64.b64encode(bytes(buf.data())).decode("ascii")

    def attach_paths(self,paths):
        added=0
        for path in paths:
            p=Path(path)
            if p.is_dir(): continue
            ext=p.suffix.lower()
            try:
                if ext in IMG_EXT:
                    if p.stat().st_size>25*1024*1024: raise ValueError("image is larger than 25 MB")
                    self.attachments.append({"kind":"image","name":p.name,"base64":self.image_b64(p)})
                else:
                    body=extract_document(p)
                    if not body.strip(): raise ValueError("no readable text found (a scanned PDF needs OCR)")
                    self.attachments.append({"kind":"text","name":p.name,"text":body[:30000]})
                    if len(body)>30000: self.status.setText(f"{p.name}: first 30,000 characters attached. Add it to the Knowledge base to search the whole file.")
                added+=1
            except Exception as e: QMessageBox.warning(self,"Attachment error",f"{p.name}: {e}")
        self.refresh_attachment_chips()
        if added:
            self.tabs.setCurrentIndex(0); self.input.setFocus()

    def refresh_attachment_chips(self):
        while self.chips_layout.count():
            it=self.chips_layout.takeAt(0); wd=it.widget()
            if wd: wd.hide(); wd.setParent(None); wd.deleteLater()
        for i,a in enumerate(self.attachments):
            b=QPushButton(("🖼 " if a["kind"]=="image" else "📄 ")+(a["name"] if len(a["name"])<30 else a["name"][:27]+"…")+"   ✕")
            b.setObjectName("chip"); b.setToolTip("Remove "+a["name"]); b.clicked.connect(partial(self.remove_attachment,i)); self.chips_layout.addWidget(b)
        self.chips_layout.addStretch(); self.chips_widget.setVisible(bool(self.attachments))

    def remove_attachment(self,i):
        if 0<=i<len(self.attachments): self.attachments.pop(i)
        self.refresh_attachment_chips()

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dropEvent(self,e):
        paths=[u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths: self.attach_paths(paths); e.acceptProposedAction()

    def export_chat_pdf(self):
        if not self.chat_id or not self.store.messages(self.chat_id):
            QMessageBox.information(self,"Export PDF","This chat has no messages yet."); return
        c=self.store.get_chat(self.chat_id); msgs=self.store.messages(self.chat_id)
        include=False
        if any((x["thinking"] or "").strip() for x in msgs):
            include=QMessageBox.question(self,"Export PDF","Include the model's reasoning text in the PDF?")==QMessageBox.Yes
        safe=re.sub(r'[\\/:*?"<>|]+',"",c["title"]).strip()[:60] or "chat"
        docs=Path.home()/"Documents"; start=(docs if docs.exists() else Path.home())/f"{safe}.pdf"
        path,_=QFileDialog.getSaveFileName(self,"Export chat as PDF",str(start),"PDF (*.pdf)")
        if not path: return
        if not path.lower().endswith(".pdf"): path+=".pdf"
        meta=f"Exported from Lawlite Studio · {c['model'] or 'local model'} · {datetime.now():%d %b %Y, %H:%M}"
        self.status.setText("Creating PDF…")
        self._pdf_page=export_pdf(self,path,c["title"],meta,msgs,include,self.on_pdf_done)

    def on_pdf_done(self,ok,path):
        if ok:
            self.status.setText(f"Saved PDF · {path}"); QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            self.status.setText("PDF export failed"); QMessageBox.warning(self,"Export PDF","Could not create the PDF. Is the file open in another program?")

    def add_documents(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Add to local knowledge base",str(Path.home()),
            "Documents (*.pdf *.docx *.txt *.md *.csv *.xlsx *.py *.js *.json *.html *.css *.ino)")
        for path in paths:
            try:
                p=Path(path); body=extract_document(p)
                if not body.strip(): raise ValueError("No extractable text found (scanned PDF may need OCR).")
                self.start_index(p.name,str(p),body)
            except Exception as e: QMessageBox.warning(self,"Indexing error",f"{path}\n{e}")

    def remove_document(self):
        item=self.doc_list.currentItem()
        if item: self.store.delete_document(item.data(Qt.UserRole)); self.refresh_docs()

    def create_project(self):
        name,ok=QInputDialog.getText(self,"New project","Project name:")
        if ok and name.strip():
            pid=self.store.create_project(name.strip()); self.refresh_projects()
            i=self.project_box.findData(pid)
            if i>=0: self.proj_list.setCurrentRow(i)
    def remove_project(self):
        pid=self.project_box.currentData()
        if pid is not None and self.confirm_delete("Delete project","Delete this project? Its chats are kept."):
            self.store.delete_project(pid); self.refresh_projects(); self.refresh_chats()

    def rename_chat(self):
        if not self.chat_id: return
        c=self.store.get_chat(self.chat_id)
        title,ok=QInputDialog.getText(self,"Rename chat","Name:",text=c["title"] if c else "")
        if ok: self.store.update_chat(self.chat_id,title=title.strip() or "Untitled"); self.refresh_chats()
    def confirm_delete(self,title,text):
        """Asks before deleting unless the user ticked "Don't ask me again" (re-enable in Settings > Data & privacy)."""
        if not self.settings.get("confirm_delete",True): return True
        box=QMessageBox(self); box.setWindowTitle(title); box.setText(text); box.setIcon(QMessageBox.Question)
        box.setStandardButtons(QMessageBox.Yes|QMessageBox.No); box.setDefaultButton(QMessageBox.No)
        cb=QCheckBox("Don't ask me again"); box.setCheckBox(cb)
        if box.exec()!=QMessageBox.Yes: return False
        if cb.isChecked(): self.settings["confirm_delete"]=False; save_settings(self.settings)
        return True

    def delete_chat(self):
        cid=self.chat_id
        if not cid: return
        if not self.confirm_delete("Delete conversation","Delete this chat and its messages?"): return
        job=self.jobs.pop(cid,None)
        if job:
            for w in (job.get("worker"),job.get("prep")):
                if w:
                    if hasattr(w,"stop"): w.stop()
                    self.zombies.append(w)
        self.store.delete_chat(cid); self.chat_id=None; self.refresh_chats()
        first=self.chat_list.item(0)
        if first: self.chat_list.setCurrentItem(first)          # opens the next chat
        else: self.new_chat()
        self.update_busy(); self.status.setText("Chat deleted")

    def compare_models(self):
        prompt=self.compare_prompt.toPlainText().strip()
        a=self.compare_a.currentText(); b=self.compare_b.currentText()
        if not prompt or not a or not b: return
        self.compare_btn.setEnabled(False); self.compare_output.setPlainText("Running both models simultaneously…")
        self.compare_worker=CompareRunner(self.ollama,a,b,prompt,self.settings); self.compare_worker.done.connect(self.compare_done); self.compare_worker.start()
    def compare_done(self,result):
        self.compare_btn.setEnabled(True)
        self.compare_output.setMarkdown(result)

    def open_settings(self,page="Profile"):
        names=[m["name"] for m in self.models]; old=self.settings.get("theme","Lawlite Dark")
        dlg=SettingsDialog(self.settings,names,self,self.pal["muted"]); dlg.open_page(page)
        dlg.theme_preview.connect(self.apply_theme)
        if dlg.exec():
            self.settings=dlg.values(); save_settings(self.settings); self.apply_theme(self.settings["theme"])
            self.agent_check.setChecked(self.settings["agent_mode"]); self.think_check.setChecked(self.settings["thinking"])
            self.side_w=int(self.settings.get("sidebar_width",236)); self.side_inner.setFixedWidth(self.side_w)
            if self.side_open: self.side.setFixedWidth(self.side_w)
            self.apply_user_name(); self.refresh_models()
            self.edge.setVisible(not self.side_open and bool(self.settings.get("sidebar_autohide")))
            self.status.setText("Settings saved on this PC")
        else: self.apply_theme(old)

    def export_backup(self):
        path,_=QFileDialog.getSaveFileName(self,"Export complete backup",str(APP_DIR/"lawlite-studio-backup.json"),"JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(self.store.export_data(),ensure_ascii=False,indent=2),encoding="utf-8")
            self.status.setText("Backup exported")
    def import_backup(self):
        path,_=QFileDialog.getOpenFileName(self,"Import backup","","JSON (*.json)")
        if path:
            try: self.store.import_data(path); self.refresh_chats(); self.refresh_projects(); self.refresh_docs(); self.reindex_missing(); self.status.setText("Backup imported")
            except Exception as e: QMessageBox.critical(self,"Import failed",str(e))
    def open_data_folder(self):
        try: os.startfile(str(APP_DIR))
        except AttributeError: QDesktopServices.openUrl(QUrl.fromLocalFile(str(APP_DIR)))
    # ---------------- intro and first-run welcome ----------------
    def play_music(self):
        if not self.settings.get("intro_music",True): return
        if not hasattr(self,"music"): self.music=IntroMusic(self)
        self.music.play(resolve_track(self.settings),self.settings.get("intro_volume",70)/100.0)

    def start_intro(self):
        """Fast (V9-style) or no intro. The cinematic intro is driven from main()."""
        style=self.settings.get("startup_style","cinematic")
        if style=="fast":
            self.play_music(); self.intro=IntroOverlay(self); self.intro.finished.connect(self.after_intro)
            self.intro.finished.connect(lambda:getattr(self,"music",None) and self.music.fade_out(1200)); self.intro.start()
        else: self.after_intro()

    def after_intro(self):
        if not self.settings.get("welcomed") and not self.settings.get("user_name"): self.ask_name()
        QTimer.singleShot(500,self.startup_hw_check); QTimer.singleShot(1200,self.check_ollama)

    def check_ollama(self):
        if self.ollama.online(): return
        ok,msg=self.ollama.start(self.ollama_env())
        if ok: return
        box=QMessageBox(self); box.setIcon(QMessageBox.Information); box.setWindowTitle("Ollama not found")
        box.setText("Lawlite Studio runs local models through Ollama, which doesn't seem to be installed or running."); box.setInformativeText("Install it (free), then reopen Lawlite Studio. You can still use cloud models without it.")
        get=box.addButton("Download Ollama",QMessageBox.AcceptRole); box.addButton("Continue without",QMessageBox.RejectRole); box.exec()
        if box.clickedButton() is get: QDesktopServices.openUrl(QUrl("https://ollama.com/download"))

    def ask_name(self):
        dlg=WelcomeDialog(self,self.pal); dlg.move(self.geometry().center()-dlg.rect().center())
        if dlg.exec() and dlg.name: self.settings["user_name"]=dlg.name
        self.settings["welcomed"]=True; save_settings(self.settings); self.apply_user_name()


class CompareRunner(QThread):
    done=Signal(str)
    def __init__(self,ollama,a,b,prompt,settings):
        super().__init__(); self.ollama=ollama; self.a=a; self.b=b; self.prompt=prompt; self.settings=settings
    def one(self,model):
        try:
            msgs=[{"role":"system","content":self.settings.get("system_prompt","")},{"role":"user","content":self.prompt}]
            opts={"temperature":self.settings.get("temperature",.7),"num_ctx":self.settings.get("num_ctx",8192)}
            text="".join(p for k,p in self.ollama.chat_stream(model,msgs,opts,self.settings.get("keep_alive","10m")) if k=="content")
            return f"## {model}\n\n{text}"
        except Exception as e: return f"## {model}\n\nError: {e}"
    def run(self):
        with ThreadPoolExecutor(2) as ex: outputs=list(ex.map(self.one,[self.a,self.b]))
        self.done.emit("\n\n---\n\n".join(outputs))

def main():
    if sys.platform=="win32":
        try:
            import ctypes; ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lawlite.Studio")
        except Exception: pass
    app=QApplication(sys.argv); app.setApplicationName(APP_NAME); app.setWindowIcon(QIcon(str(ASSETS_DIR/"icon.png")))
    style=load_settings().get("startup_style","cinematic")
    if style=="cinematic":
        intro=CinematicIntro(app.primaryScreen()); intro.prepare(); app.processEvents()      # black window with the pulsing logo appears at once
        w=MainWindow(); w.setWindowOpacity(0.0)
        w.showMaximized()                                                                   # realised invisibly NOW, so the animation itself never stalls
        loop=QEventLoop(); QTimer.singleShot(900,loop.quit); loop.exec()                    # let the chat view finish loading while the logo pulses
        intro.reveal_started.connect(lambda:(w.setWindowOpacity(1.0),getattr(w,"music",None) and w.music.fade_out(1900)))
        intro.finished.connect(w.after_intro)
        w.play_music(); QTimer.singleShot(60,intro.begin)
    else:
        w=MainWindow(); w.show(); w.start_intro()
    sys.exit(app.exec())
if __name__=="__main__": main()
