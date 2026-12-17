"""Model catalog + "will it run on this PC?" logic.

All numbers are ESTIMATES (memory need = file size + context cache + overhead; speed from RAM
bandwidth). They are meant to rank and warn, not to promise exact speed.
"""
import json
from pathlib import Path
import psutil
from config import CATALOG_USER_PATH

BUNDLED = Path(__file__).with_name("catalog.json")
CATEGORIES = ["general", "reasoning", "coding", "vision", "light", "embed"]
CATEGORY_LABEL = {"general": "General study", "reasoning": "Reasoning / maths", "coding": "Coding",
                  "vision": "Images / diagrams", "light": "Fast & light", "embed": "Knowledge base"}
LEVEL_ORDER = {"great": 0, "ok": 1, "slow": 2, "toobig": 3}
LEVEL_LABEL = {"great": "Runs great", "ok": "Runs OK", "slow": "Slow", "toobig": "Too big"}
EFFICIENCY = 0.55            # fraction of theoretical RAM bandwidth a CPU run really reaches
DEFAULT_BW_GBPS = 40.0       # used when RAM speed could not be read


def norm(tag):
    t = (tag or "").strip().lower()
    return t if ":" in t else t + ":latest"


def _valid(e):
    return isinstance(e, dict) and e.get("tag") and e.get("name") and isinstance(e.get("size_gb"), (int, float))


def load_catalog():
    for path in (CATALOG_USER_PATH, BUNDLED):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            models = data.get("models") if isinstance(data, dict) else data
            out = [e for e in (models or []) if _valid(e)]
            for e in out:
                e.setdefault("cats", []); e.setdefault("quality", 5); e.setdefault("note", "")
                e.setdefault("params_b", None); e.setdefault("active_b", None); e.setdefault("quant", "")
            if out:
                return out
        except Exception:
            continue
    return []


def reserve_gb(total):
    """RAM kept free for Windows and other apps."""
    return 3.0 if total < 12 else (4.5 if total < 24 else 6.0)


def ram_budget(hw):
    total = (hw or {}).get("ram_total_gb") or round(psutil.virtual_memory().total / 1024 ** 3, 1)
    return max(total - reserve_gb(total), 1.0)


def need_gb(e, ctx=8192, kv_q8=False):
    """Approx. memory to run: weights + context (KV) cache + runtime overhead."""
    if e.get("tag", "").startswith("nomic-embed"):
        return e["size_gb"] + 0.3
    params = e.get("params_b") or max(e["size_gb"] * 1.6, 1.0)
    kv = e.get("kv_gb_8k") or min(max(params * 0.09, 0.15), 1.6)
    kv = kv * (ctx / 8192) * (0.5 if kv_q8 else 1.0)
    return e["size_gb"] * 1.05 + kv + 0.3


def est_tps(e, hw):
    bw = (hw or {}).get("ram_bw_gbps") or DEFAULT_BW_GBPS
    size = e["size_gb"]
    if e.get("active_b") and e.get("params_b"):
        size = size * (e["active_b"] / e["params_b"])
    return bw * EFFICIENCY / max(size, 0.05)


def assess(e, hw, settings=None):
    """Returns dict(level, label, need_gb, budget_gb, tps, where, reason)."""
    settings = settings or {}
    ctx = int(settings.get("num_ctx", 8192)); kv_q8 = bool(settings.get("kv_cache_q8", False))
    need = need_gb(e, ctx, kv_q8); budget = ram_budget(hw)
    vram = float((hw or {}).get("dedicated_vram_gb") or 0.0)
    gpu_budget = vram * 0.9
    out = {"need_gb": need, "budget_gb": budget, "tps": None, "where": "cpu"}
    if "embed" in e.get("cats", []):
        out.update(level="great", label=LEVEL_LABEL["great"], reason="Tiny; runs anywhere.")
        return out
    if vram > 0 and need <= gpu_budget:
        out.update(where="gpu", level="great", label=LEVEL_LABEL["great"],
                   reason=f"Fits fully in GPU memory ({vram:g} GB), so it should be fast.")
        return out
    if need > budget:
        out.update(level="toobig", label=LEVEL_LABEL["toobig"],
                   reason=f"Needs about {need:.1f} GB but only about {budget:.1f} GB of this PC's RAM is usable for models.")
        return out
    if vram > 0:
        out.update(where="hybrid", level="ok", label=LEVEL_LABEL["ok"],
                   reason="Too large for GPU memory alone, so it runs split between GPU and CPU (slower than a full GPU fit).")
        return out
    tps = est_tps(e, hw); headroom = (budget - need) / budget
    out["tps"] = tps
    if tps >= 12 and headroom >= 0.15:
        level = "great"; why = f"Runs from system RAM, roughly {tps:.0f} tokens/s (estimate)."
    elif tps >= 5 and headroom >= 0.05:
        level = "ok"; why = f"Runs from system RAM, roughly {tps:.0f} tokens/s (estimate)."
    else:
        level = "slow"
        why = (f"Fits in RAM but expect about {tps:.0f} tokens/s" if tps < 5 else "Fits in RAM but leaves little spare memory") + " (estimate)."
    out.update(level=level, label=LEVEL_LABEL[level], reason=why)
    return out


def quality_for(e, cat):
    return float((e.get("cat_quality") or {}).get(cat, e.get("quality", 5)))


def _penalty(a):
    """Prefer models that run comfortably: a slightly better model must beat a comfortable one by more than this."""
    if a["level"] == "great":
        return 0.0
    return 1.5 if a["where"] == "hybrid" else 0.8


def recommend(catalog, hw, settings=None):
    """Best model per category that this PC can run comfortably. Returns {category: tag}."""
    scored = [(e, assess(e, hw, settings)) for e in catalog]
    usable = [(e, a) for e, a in scored if a["level"] in ("great", "ok")]
    out = {}
    for cat in ("general", "reasoning", "coding", "vision", "light", "embed"):
        cands = [(e, a) for e, a in usable if cat in e["cats"]]
        if not cands:
            continue
        cands.sort(key=lambda x: (-(quality_for(x[0], cat) - _penalty(x[1])), x[0]["size_gb"]))
        out[cat] = cands[0][0]["tag"]
    return out


def describe_recs(recs, catalog):
    by_tag = {e["tag"]: e for e in catalog}
    lines = []
    for cat in ("general", "reasoning", "coding", "vision", "light", "embed"):
        tag = recs.get(cat)
        if tag and tag in by_tag:
            e = by_tag[tag]
            lines.append(f"{CATEGORY_LABEL[cat]:<18} {e['name']}   ({tag}, {e['size_gb']:g} GB)")
    return lines
