"""Local workshop project archive, content-addressed immutable copies."""
import hashlib,json,os,sqlite3,uuid
from datetime import datetime,timezone
from pathlib import Path
from contextlib import closing
LIMIT=100*1024*1024
KINDS=("Original BIN","Modified BIN","Datalog","Audit","Map CSV","Dyno CSV","Other")
class Vault:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.assets=self.root/"objects";self.assets.mkdir(exist_ok=True)
        self.db=self.root/"projects.sqlite3"
        with closing(self.connect()) as c,c:
            c.executescript("""CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,vehicle TEXT,ecu TEXT,notes TEXT,created TEXT);
            CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,project TEXT NOT NULL REFERENCES projects(id),kind TEXT NOT NULL,name TEXT NOT NULL,sha TEXT NOT NULL,size INTEGER NOT NULL,note TEXT,created TEXT);""")
    def connect(self):
        c=sqlite3.connect(self.db);c.row_factory=sqlite3.Row;c.execute("PRAGMA foreign_keys=ON");return c
    def create(self,name,vehicle="",ecu="",notes=""):
        name=name.strip()
        if not name or len(name)>150:raise ValueError("Project name required (max 150 characters)")
        id=uuid.uuid4().hex
        with closing(self.connect()) as c,c:c.execute("INSERT INTO projects VALUES(?,?,?,?,?,?)",(id,name,vehicle,ecu,notes,datetime.now(timezone.utc).isoformat()))
        return id
    def projects(self):
        with closing(self.connect()) as c:return [dict(r) for r in c.execute("SELECT * FROM projects ORDER BY created DESC")]
    def versions(self,project):
        with closing(self.connect()) as c:return [dict(r) for r in c.execute("SELECT * FROM files WHERE project=? ORDER BY created DESC",(project,))]
    def import_file(self,project,kind,path,note=""):
        p=Path(path)
        if kind not in KINDS or not 0<p.stat().st_size<=LIMIT:raise ValueError("Invalid file category or size (1–100 MB)")
        return self.import_bytes(project,kind,p.name,p.read_bytes(),note)
    def original_version(self,sha,size):
        with closing(self.connect()) as c:
            row=c.execute("SELECT id FROM files WHERE kind='Original BIN' AND sha=? AND size=? LIMIT 1",(sha,size)).fetchone()
        return row["id"] if row else None
    def import_bytes(self,project,kind,name,data,note=""):
        if kind not in KINDS:raise ValueError("Invalid file category")
        if not 0<len(data)<=LIMIT:raise ValueError("File changed or too large")
        sha=hashlib.sha256(data).hexdigest();obj=self.assets/sha
        with closing(self.connect()) as c,c:
            if not c.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():raise ValueError("Project not found")
            if not obj.exists():
                temporary=self.assets/(sha+"."+uuid.uuid4().hex+".tmp")
                try:
                    with temporary.open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
                    # Never overwrite an existing archived object.
                    try:os.link(temporary,obj)
                    except FileExistsError:pass
                finally:temporary.unlink(missing_ok=True)
            if hashlib.sha256(obj.read_bytes()).hexdigest()!=sha:raise OSError("Archive object corrupted")
            id=uuid.uuid4().hex
            c.execute("INSERT INTO files VALUES(?,?,?,?,?,?,?,?)",(id,project,kind,name,sha,len(data),note,datetime.now(timezone.utc).isoformat()))
        return id
    def open_verified(self,id):
        with closing(self.connect()) as c:row=c.execute("SELECT * FROM files WHERE id=?",(id,)).fetchone()
        if row is None:raise ValueError("Version not found")
        data=(self.assets/row["sha"]).read_bytes()
        if len(data)!=row["size"] or hashlib.sha256(data).hexdigest()!=row["sha"]:raise OSError("Stored copy failed hash verification")
        return dict(row),data
    def export(self,id,path):
        row,data=self.open_verified(id)
        with Path(path).open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        return row
