import re
from pathlib import Path

def route_model(prompt, models, settings, mode="General", has_image=False):
    names=[m["name"] if isinstance(m,dict) else str(m) for m in models]
    if not names: return ""
    low=prompt.lower()
    category="general"
    if has_image: category="vision"
    elif mode=="Coding" or re.search(r"\b(code|debug|python|javascript|react|sql|compile|program)\b",low): category="coding"
    elif mode=="Research" or re.search(r"\b(prove|derive|reason|compare deeply|analyze|algorithm|math)\b",low): category="reasoning"
    pref=settings.get("preferred_"+category,"")
    if pref in names: return pref
    hints={
      "vision":["qwen2.5vl","llava","minicpm-v","moondream"],
      "coding":["coder","devstral","qwen3","deepseek"],
      "reasoning":["deepseek-r1","gpt-oss","qwen3","gemma"],
      "general":["qwen3.5","qwen3","gemma4","gemma3","llama3"]
    }[category]
    for hint in hints:
        for name in names:
            if hint in name.lower(): return name
    return names[0]

def extract_document(path):
    p=Path(path); suffix=p.suffix.lower()
    if suffix==".pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(p)).pages)
    if suffix==".docx":
        from docx import Document
        d=Document(str(p))
        return "\n".join(x.text for x in d.paragraphs)+"\n"+"\n".join(
            " | ".join(c.text for c in row.cells) for t in d.tables for row in t.rows)
    if suffix==".xlsx":
        from openpyxl import load_workbook
        wb=load_workbook(p,read_only=True,data_only=True); out=[]
        for ws in wb.worksheets:
            out.append(f"## {ws.title}")
            for row in ws.iter_rows(values_only=True):
                out.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(out)
    if suffix==".csv":
        import csv
        with p.open(encoding="utf-8-sig",newline="") as f: return "\n".join(" | ".join(r) for r in csv.reader(f))
    if suffix in {".txt",".md",".py",".js",".jsx",".ts",".tsx",".json",".html",".css",".ino",".c",".cpp",".h",".xml",".yaml",".yml",".log"}:
        return p.read_text(encoding="utf-8",errors="replace")
    raise ValueError(f"Unsupported file type: {suffix}")

def search_web(query,limit=5):
    from ddgs import DDGS
    results=[]
    with DDGS() as ddgs:
        for r in ddgs.text(query,max_results=limit):
            results.append({"title":r.get("title",""),"url":r.get("href",""),"body":r.get("body","")})
    return results
