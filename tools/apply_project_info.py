"""Regenerates the top-level legal/project files from app/docs using app/project_info.json.

1. Edit app/project_info.json (owner, email, github, repo, year).
2. Run:  python tools/apply_project_info.py
"""
import sys, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import info

(ROOT / "docs").mkdir(exist_ok=True)
shutil.copyfile(ROOT / "app" / "docs" / "LICENSE.txt", ROOT / "LICENSE")
(ROOT / "NOTICE").write_text(info.read_doc("NOTICE.txt"), encoding="utf-8")
for name, dest in (("SECURITY.md", "SECURITY.md"), ("CONTRIBUTING.md", "CONTRIBUTING.md"), ("PRIVACY.md", "docs/PRIVACY.md"),
                   ("THIRD_PARTY.md", "docs/THIRD_PARTY_NOTICES.md"), ("CONTACT.md", "docs/CONTACT.md")):
    (ROOT / dest).write_text(info.read_doc(name), encoding="utf-8")
print("Updated LICENSE, NOTICE, SECURITY.md, CONTRIBUTING.md and docs/ from app/project_info.json")
