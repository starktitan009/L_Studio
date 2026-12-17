import os, re, json
from pathlib import Path

APP_NAME = "Lawlite Studio"
APP_VERSION = "9.2.1"
_BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
APP_DIR = _BASE / "LawliteStudio"
_LEGACY_DIRS = [_BASE / "LawlietStudio", _BASE / "LohithAIStudioV6"]     # earlier names of this app's data folder
if not APP_DIR.exists():                                  # one-time migration: copy chats, documents, settings and keys from the newest earlier folder
    import shutil
    for _old in _LEGACY_DIRS:
        if _old.exists():
            try: shutil.copytree(_old, APP_DIR)           # copy, not move: the old folder is left untouched as a backup
            except Exception: pass
            break
BACKUP_DIR = APP_DIR / "Backups"
UPLOAD_DIR = APP_DIR / "Attachments"
ASSETS_DIR = Path(__file__).parent / "assets"
for folder in (APP_DIR, BACKUP_DIR, UPLOAD_DIR):
    folder.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "studio.sqlite3"
HW_PATH = APP_DIR / "hardware.json"
CATALOG_USER_PATH = APP_DIR / "catalog.json"
SETTINGS_PATH = APP_DIR / "settings.json"
OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
SECRET_KEYS = ("tavily_key", "brave_key")

DEFAULTS = {
    "system_prompt": "You are Lawlite AI, a precise, helpful assistant. Structure answers clearly with headings, lists, tables, and readable code when useful. Be honest about uncertainty.",
    "temperature": 0.7,
    "num_ctx": 8192,
    "keep_alive": "10m",
    "web_search": True,
    "auto_route": True,
    "agent_mode": False,
    "use_kb": True,
    "thinking": True,
    "auto_backup": True,
    "unload_on_switch": True,
    "preload_on_select": True,
    "user_name": "",
    "theme": "Lawlite Dark",
    "intro": True,
    "sidebar_collapsed": False,
    "sidebar_autohide": False,
    "chat_font_px": 16,
    "preferred_general": "",
    "preferred_coding": "",
    "preferred_reasoning": "",
    "preferred_vision": "qwen2.5vl:7b",
    "kv_cache_q8": False,
    "hw_prompted": False,
    "sidebar_width": 236,
    "startup_style": "cinematic",
    "intro_music": True,
    "intro_volume": 70,
    "intro_music_path": "",
    "enter_to_send": True,
    "about_me": "",
    "reply_style": "",
    "avatar_path": "",
    "cpu_threads": 0,
    "max_loaded_models": 3,
    "chat_width": "normal",
    "web_region": "us-en",
    "confirm_delete": True,
}
def load_settings():
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        out = {**DEFAULTS, **data}
        try:
            import vault
            migrated = False
            for k in SECRET_KEYS:                                    # move any old plain-text keys into the encrypted vault
                if data.get(k): vault.set(k, data[k]); migrated = True
                out[k] = vault.get(k)
            if migrated:
                SETTINGS_PATH.write_text(json.dumps({k: v for k, v in data.items() if k not in SECRET_KEYS}, indent=2), encoding="utf-8")
        except Exception:
            pass
        if out.get("theme") == "Lawliet Dark": out["theme"] = "Lawlite Dark"      # theme was renamed with the app
        sp = out.get("system_prompt", "")
        if "Lawliet AI" in sp: out["system_prompt"] = sp = sp.replace("Lawliet AI", "Lawlite AI")
        if "lohith" in sp.lower():                                   # carried over from earlier builds
            out["system_prompt"] = re.sub(r"(?i)lohith( ai)?", "Lawlite AI", sp)
        if "startup_style" not in data and data.get("intro") is False:
            out["startup_style"] = "none"
        return out
    except Exception:
        return DEFAULTS.copy()
def save_settings(data):
    data = dict(data)
    try:
        import vault
        for k in SECRET_KEYS:
            if k in data: vault.set(k, data.pop(k))
    except Exception:
        for k in SECRET_KEYS: data.pop(k, None)               # never fall back to writing secrets in plain text
    SETTINGS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
