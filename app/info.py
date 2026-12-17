"""Project/author details shown in About and substituted into the bundled documents. Edit project_info.json."""
import json
from pathlib import Path
from config import APP_NAME, APP_VERSION

DOCS = Path(__file__).parent / "docs"
INFO_PATH = Path(__file__).parent / "project_info.json"


def load():
    d = {"owner": "", "email": "", "github": "", "repo": "", "year": 2026}
    try: d.update(json.loads(INFO_PATH.read_text(encoding="utf-8")))
    except Exception: pass
    return d


def repo_url():
    i = load(); r = i.get("repo", "").strip()
    if r.startswith("http"): return r
    if i.get("github") and r: return f"https://github.com/{i['github'].strip('/').split('/')[-1]}/{r}"
    return ""


def subst(text):
    i = load(); gh = i.get("github", "").strip()
    gh_url = gh if gh.startswith("http") else (f"https://github.com/{gh}" if gh else "")
    rep = {"OWNER": i.get("owner") or "the Lawlite Studio author", "EMAIL": i.get("email") or "(contact email not set yet)",
           "GITHUB": gh_url or "(GitHub profile not set yet)", "REPO": repo_url() or gh_url or "(repository not set yet)",
           "ISSUES": (repo_url() + "/issues") if repo_url() else "(issue tracker not set yet)", "YEAR": str(i.get("year", 2026)),
           "VERSION": APP_VERSION, "APP": APP_NAME}
    for k, v in rep.items(): text = text.replace("{{" + k + "}}", v)
    return text


def read_doc(name):
    return subst((DOCS / name).read_text(encoding="utf-8"))
