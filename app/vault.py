"""Encrypted storage for secrets (API keys).

Windows: Data Protection API (DPAPI), so the file can only be decrypted by the same Windows user on this PC.
Fallback (other systems, or if DPAPI fails): Fernet with a random key kept next to the vault (user-only permissions).
Secrets are never written to settings.json, providers.json, backups or logs.
"""
import sys, os, json, base64, ctypes
from pathlib import Path

ENTROPY = b"LawlietStudio/vault/v1"      # DO NOT RENAME: part of the encryption key for saved API keys (changing it would lock existing users out of their keys)
_cache = None
_mode = ""


def _dir():
    import config
    return config.APP_DIR


def _dpapi(data, protect):
    from ctypes import wintypes
    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.c_void_p)]
    crypt32 = ctypes.windll.crypt32; kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data)); ent = ctypes.create_string_buffer(ENTROPY, len(ENTROPY))
    b_in = BLOB(len(data), ctypes.cast(buf, ctypes.c_void_p)); b_ent = BLOB(len(ENTROPY), ctypes.cast(ent, ctypes.c_void_p)); b_out = BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(BLOB), ctypes.c_void_p, ctypes.POINTER(BLOB), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(BLOB)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(b_in), None, ctypes.byref(b_ent), None, None, 0, ctypes.byref(b_out)):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(b_out.pbData, b_out.cbData)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]; kernel32.LocalFree(b_out.pbData)


def _fernet():
    from cryptography.fernet import Fernet
    kf = _dir() / "vault.key"
    if not kf.exists():
        kf.write_bytes(Fernet.generate_key())
        try: os.chmod(kf, 0o600)
        except OSError: pass
    return Fernet(kf.read_bytes())


def _protect(data):
    global _mode
    if sys.platform == "win32":
        try:
            out = b"D" + _dpapi(data, True); _mode = "Windows DPAPI"; return out
        except Exception:
            pass
    try:
        out = b"F" + _fernet().encrypt(data); _mode = _mode or "local key file (Fernet)"; return out
    except Exception as e:
        raise RuntimeError("No secure storage is available (install the 'cryptography' package).") from e


def _unprotect(blob):
    tag, body = blob[:1], blob[1:]
    if tag == b"D": return _dpapi(body, False)
    if tag == b"F": return _fernet().decrypt(body)
    raise ValueError("unknown vault entry")


def _load():
    global _cache
    if _cache is not None: return _cache
    _cache = {}
    p = _dir() / "vault.dat"
    try:
        items = json.loads(p.read_text(encoding="utf-8")).get("items", {})
        for k, v in items.items():
            try: _cache[k] = _unprotect(base64.b64decode(v)).decode("utf-8")
            except Exception: continue
    except Exception:
        pass
    return _cache


def _flush():
    items = {k: base64.b64encode(_protect(v.encode("utf-8"))).decode("ascii") for k, v in _cache.items() if v}
    p = _dir() / "vault.dat"; tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"v": 1, "items": items}), encoding="utf-8"); tmp.replace(p)
    try: os.chmod(p, 0o600)
    except OSError: pass


def get(name, default=""):
    return _load().get(name, default)


def set(name, value):
    _load()
    value = (value or "").strip()
    if value: _cache[name] = value
    else: _cache.pop(name, None)
    _flush()


def delete(name):
    set(name, "")


def describe():
    """Human-readable description of how secrets are protected on this machine."""
    if sys.platform == "win32":
        try:
            _dpapi(b"x", True); return "Encrypted with Windows DPAPI: only your Windows account on this PC can decrypt them."
        except Exception:
            pass
    return "Encrypted with a random local key file stored in your data folder (Fernet)."
