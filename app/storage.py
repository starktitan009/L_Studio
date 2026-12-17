import sqlite3, json, shutil
from datetime import datetime
from pathlib import Path
from config import DB_PATH, BACKUP_DIR, load_settings

class Store:
    def __init__(self):
        self.db = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chats(
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, model TEXT, mode TEXT DEFAULT 'General',
          project_id INTEGER, created TEXT NOT NULL, updated TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL);
        CREATE TABLE IF NOT EXISTS messages(
          id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
          created TEXT NOT NULL, FOREIGN KEY(chat_id) REFERENCES chats(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS documents(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, path TEXT, content TEXT NOT NULL,
          added TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chunks(
          id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL, idx INTEGER NOT NULL, text TEXT NOT NULL, vec BLOB,
          FOREIGN KEY(doc_id) REFERENCES documents(id) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks(doc_id);
        """)
        try: self.db.execute("ALTER TABLE messages ADD COLUMN thinking TEXT DEFAULT ''")
        except sqlite3.OperationalError: pass
        self.db.commit()

    def now(self): return datetime.now().isoformat(timespec="seconds")
    def chats(self, q="", project=None):
        sql, args = "SELECT * FROM chats", []
        where = []
        if q: where.append("title LIKE ?"); args.append(f"%{q}%")
        if project is not None: where.append("project_id=?"); args.append(project)
        if where: sql += " WHERE " + " AND ".join(where)
        return self.db.execute(sql + " ORDER BY updated DESC", args).fetchall()
    def create_chat(self, model="", mode="General", project_id=None):
        n=self.now()
        c=self.db.execute("INSERT INTO chats(title,model,mode,project_id,created,updated) VALUES(?,?,?,?,?,?)",
                          ("New chat",model,mode,project_id,n,n))
        self.db.commit(); self.backup(); return c.lastrowid
    def get_chat(self, cid):
        return self.db.execute("SELECT * FROM chats WHERE id=?", (cid,)).fetchone()
    def messages(self,cid):
        return self.db.execute("SELECT * FROM messages WHERE chat_id=? ORDER BY id",(cid,)).fetchall()
    def add_message(self,cid,role,text,thinking=""):
        n=self.now()
        self.db.execute("INSERT INTO messages(chat_id,role,content,created,thinking) VALUES(?,?,?,?,?)",(cid,role,text,n,thinking))
        c=self.get_chat(cid)
        if c and c["title"]=="New chat" and role=="user":
            title=" ".join(text.split())[:56] or "New chat"
            self.db.execute("UPDATE chats SET title=?,updated=? WHERE id=?",(title,n,cid))
        else: self.db.execute("UPDATE chats SET updated=? WHERE id=?",(n,cid))
        self.db.commit(); self.backup()
    def update_chat(self,cid,**kwargs):
        allowed={"title","model","mode","project_id"}
        fields={k:v for k,v in kwargs.items() if k in allowed}
        if not fields: return
        sql=", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE chats SET {sql},updated=? WHERE id=?",(*fields.values(),self.now(),cid))
        self.db.commit(); self.backup()
    def delete_chat(self,cid):
        self.db.execute("DELETE FROM messages WHERE chat_id=?",(cid,))
        self.db.execute("DELETE FROM chats WHERE id=?",(cid,)); self.db.commit()
    def projects(self): return self.db.execute("SELECT * FROM projects ORDER BY name").fetchall()
    def create_project(self,name):
        c=self.db.execute("INSERT INTO projects(name,created) VALUES(?,?)",(name,self.now()))
        self.db.commit(); return c.lastrowid
    def rename_project(self,pid,name):
        self.db.execute("UPDATE projects SET name=? WHERE id=?",(name,pid)); self.db.commit()
    def delete_all_chats(self):
        self.db.execute("DELETE FROM messages"); self.db.execute("DELETE FROM chats"); self.db.commit()
    def delete_project(self,pid):
        self.db.execute("DELETE FROM projects WHERE id=?",(pid,)); self.db.commit()
    def add_document(self,name,path,body):
        c=self.db.execute("INSERT INTO documents(name,path,content,added) VALUES(?,?,?,?)",
                        (name,str(path),body,self.now())); self.db.commit(); self.backup()
        return c.lastrowid
    def documents(self):
        return self.db.execute("""SELECT d.id,d.name,d.path,d.added,
          (SELECT COUNT(*) FROM chunks c WHERE c.doc_id=d.id) AS chunks,
          (SELECT COUNT(*) FROM chunks c WHERE c.doc_id=d.id AND c.vec IS NOT NULL) AS vecs
          FROM documents d ORDER BY d.added DESC""").fetchall()
    def docs_needing_index(self):
        return self.db.execute("""SELECT d.id,d.name,d.content FROM documents d WHERE length(d.content)>0 AND (
          NOT EXISTS(SELECT 1 FROM chunks c WHERE c.doc_id=d.id) OR
          EXISTS(SELECT 1 FROM chunks c WHERE c.doc_id=d.id AND c.vec IS NULL))""").fetchall()
    def set_chunks(self,doc_id,chunks,vecs):
        self.db.execute("DELETE FROM chunks WHERE doc_id=?",(doc_id,))
        for i,t in enumerate(chunks):
            v=vecs[i].astype("float32").tobytes() if vecs is not None else None
            self.db.execute("INSERT INTO chunks(doc_id,idx,text,vec) VALUES(?,?,?,?)",(doc_id,i,t,v))
        self.db.commit()
    def delete_document(self,did):
        self.db.execute("DELETE FROM documents WHERE id=?",(did,)); self.db.commit(); self.backup()
    def retrieve(self,query,limit=4):
        docs=self.db.execute("SELECT id,name,content FROM documents").fetchall()
        terms=[t.lower() for t in query.split() if len(t)>3]
        scored=[]
        for d in docs:
            text=d["content"].lower()
            score=sum(text.count(t) for t in terms)
            if score: scored.append((score,d))
        scored.sort(key=lambda x:x[0],reverse=True)
        return [{"name":d["name"],"content":d["content"][:12000]} for _,d in scored[:limit]]
    def export_data(self):
        chats=[]
        for c in self.chats():
            chats.append({**dict(c),"messages":[dict(m) for m in self.messages(c["id"])]})
        docs=[dict(d) for d in self.db.execute("SELECT * FROM documents").fetchall()]
        return {"app":"Lawlite Studio 9","version":7,"exported":self.now(),"chats":chats,
                "projects":[dict(p) for p in self.projects()],"documents":docs}
    def backup(self):
        if not load_settings().get("auto_backup",True): return
        try:
            target=BACKUP_DIR/f"studio-{datetime.now():%Y%m%d}.json"
            target.write_text(json.dumps(self.export_data(),ensure_ascii=False,indent=2),encoding="utf-8")
            backups=sorted(BACKUP_DIR.glob("studio-*.json"))
            for old in backups[:-14]: old.unlink(missing_ok=True)
        except Exception: pass
    def import_data(self,path):
        data=json.loads(Path(path).read_text(encoding="utf-8"))
        for p in data.get("projects",[]): self.create_project(p.get("name","Imported project"))
        for c in data.get("chats",[]):
            cid=self.create_chat(c.get("model",""),c.get("mode","General"))
            self.update_chat(cid,title=c.get("title","Imported chat"))
            for m in c.get("messages",[]): self.add_message(cid,m.get("role","assistant"),m.get("content",""),m.get("thinking") or "")
        for d in data.get("documents",[]):
            self.add_document(d.get("name","Imported document"),d.get("path",""),d.get("content",""))
