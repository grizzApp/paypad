"""Serialized SQLite repository. Call exclusively from the database executor."""
import difflib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlsplit

MASK = "[redacted]"
SCHEMA = """
CREATE TABLE request_history(id INTEGER PRIMARY KEY,title TEXT,method TEXT NOT NULL,url_template TEXT NOT NULL,request_headers TEXT,request_body TEXT,auth_type TEXT,response_status INTEGER,response_headers TEXT,response_body TEXT,duration_ms INTEGER,response_size INTEGER,execution_status TEXT,error_message TEXT,is_truncated INTEGER DEFAULT 0 CHECK(is_truncated IN(0,1)),is_pinned INTEGER DEFAULT 0 CHECK(is_pinned IN(0,1)),created_at INTEGER NOT NULL);
CREATE INDEX recent ON request_history(created_at);
CREATE INDEX favorites ON request_history(is_pinned,created_at);
CREATE TABLE pinned_payloads(id INTEGER PRIMARY KEY,title TEXT,payload_type TEXT,content TEXT,description TEXT,created_at INTEGER,updated_at INTEGER);
CREATE TABLE environments(id INTEGER PRIMARY KEY,name TEXT UNIQUE,created_at INTEGER,updated_at INTEGER);
CREATE TABLE environment_variables(id INTEGER PRIMARY KEY,environment_id INTEGER REFERENCES environments(id),key TEXT,value TEXT,is_secret INTEGER DEFAULT 0 CHECK(is_secret IN(0,1)),updated_at INTEGER,UNIQUE(environment_id,key),CHECK(is_secret=0 OR value IS NULL));
INSERT INTO environments VALUES(1,'Local',unixepoch(),unixepoch());
"""


def safe_url(url, secrets):
    base = url.split("?",1)[0].split("#",1)[0]
    if any(secret and secret in base for secret in secrets):
        return MASK
    if not base.startswith("{{BASE_URL}}"):
        p = urlsplit(base)
        if p.username is not None or p.scheme not in ("http","https"):
            return MASK
    return base + ("?REDACTED" if "?" in url else "")


def safe_body(text):
    if not text:
        return None
    try:
        obj = json.loads(text)
        def scrub(x):
            if isinstance(x,dict):
                return {k:MASK if re.search("pass|token|secret|auth|cookie|key",k,re.I) else scrub(v) for k,v in x.items()}
            if isinstance(x,list):
                return [scrub(v) for v in x]
            if isinstance(x,str):
                return x if re.fullmatch(r"\{\{\w+\}\}",x) else MASK
            return x
        data = json.dumps(scrub(obj),ensure_ascii=True)
        return data if len(data)<=262144 else MASK
    except (ValueError,RecursionError):
        return MASK


def record(draft,result,mode,secrets):
    if mode=="Private":
        return None
    protected=set(secrets)
    if draft.basic_auth:
        protected.update(draft.basic_auth)
    for key,value in draft.headers:
        if re.search("auth|cookie|token|secret|key",key,re.I):
            protected.add(value)
            if key.lower()=="authorization":
                protected.add(value.partition(" ")[2])
    secrets=tuple(sorted((v for v in protected if v),key=len,reverse=True))
    def clean(value):
        for secret in secrets:
            if secret:
                value=value.replace(secret,MASK)
        return value
    headers = [(clean(k), v if re.fullmatch(r"\{\{\w+\}\}",v) else MASK) for k,v in draft.headers]
    full = mode=="Redacted"
    response_headers=json.dumps([(clean(h.partition(":")[0]),MASK) for h in result.headers.splitlines()[:100]]) if full else None
    if response_headers and len(response_headers)>65536:
        response_headers=None
    response_body=safe_body(clean(result.body)) if full and result.json_body else None
    if len(response_body or "")+len(response_headers or "")>262144:
        response_body=MASK
    return (draft.method,safe_url(draft.url,secrets),json.dumps(headers) if full else None,
            safe_body(clean(draft.body)) if full and draft.body else None,
            "Basic" if draft.basic_auth else "Bearer" if any(k.lower()=="authorization" for k,_ in headers) else "None",
            result.status,response_headers,response_body,
            result.elapsed_ms,result.observed,result.state,result.state if result.state=="Failed" else None,int(result.truncated),int(time.time()))


class Database:
    def __init__(self,path):
        self.path=Path(path)
        self.db=None
        self.days=30
        self.maximum=1000

    def open(self):
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.path.parent.is_symlink() or self.path.is_symlink():
            raise ValueError("Unsafe database path")
        self.path.parent.chmod(0o700)
        fd=os.open(self.path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        os.fchmod(fd,0o600)
        os.close(fd)
        self.db=sqlite3.connect(self.path)
        self.db.row_factory=sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        version=self.db.execute("PRAGMA user_version").fetchone()[0]
        if version==0:
            try:
                self.db.executescript("BEGIN IMMEDIATE;"+SCHEMA+"PRAGMA user_version=1;COMMIT;")
            except sqlite3.Error:
                self.db.rollback()
                self.db.close()
                self.db=None
                raise
        elif version!=1:
            self.db.close()
            self.db=None
            raise ValueError("Unsupported database version")
        self.prune()

    def retention(self,days,maximum):
        self.days=max(1,min(30,int(days)))
        self.maximum=max(1,min(1000,int(maximum)))
        self.prune()

    def prune(self):
        with self.db:
            self.db.execute("DELETE FROM request_history WHERE is_pinned=0 AND (created_at < unixepoch()-? OR id IN (SELECT id FROM request_history WHERE is_pinned=0 ORDER BY created_at DESC,id DESC LIMIT -1 OFFSET ?))",(self.days*86400,self.maximum))

    def save(self,row):
        if row:
            with self.db:
                self.db.execute("INSERT INTO request_history(method,url_template,request_headers,request_body,auth_type,response_status,response_headers,response_body,duration_ms,response_size,execution_status,error_message,is_truncated,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",row)
            self.prune()

    def snippet(self,title,kind,content):
        with self.db:
            self.db.execute("INSERT INTO pinned_payloads(title,payload_type,content,created_at,updated_at) VALUES(?,?,?,unixepoch(),unixepoch())",(title,kind,content))

    def search(self,query="",pinned=False,offset=0):
        rows=self.db.execute("""SELECT id,'request' kind,method||' '||url_template title,is_pinned,created_at,response_status FROM request_history WHERE is_pinned>=?
            UNION ALL SELECT id,'snippet',title,1,created_at,NULL FROM pinned_payloads ORDER BY created_at DESC,id DESC""",(int(pinned),))
        hits=[]
        query=query.casefold()[:128]
        for row in rows:
            title=row["title"].casefold()
            score=1 if query in title else difflib.SequenceMatcher(None,query,title[:256]).ratio()
            if score>=0.5:
                hits.append((score,dict(row)))
        hits.sort(key=lambda x:-x[0])
        return [r for _,r in hits[offset:offset+100]]

    def detail(self,kind,key):
        table="request_history" if kind=="request" else "pinned_payloads"
        row=self.db.execute(f"SELECT * FROM {table} WHERE id=?",(key,)).fetchone()
        return dict(row) if row else {}

    def change(self,kind,key,delete):
        with self.db:
            if delete:
                table="request_history" if kind=="request" else "pinned_payloads"
                self.db.execute(f"DELETE FROM {table} WHERE id=?",(key,))
            elif kind=="request":
                self.db.execute("UPDATE request_history SET is_pinned=1-is_pinned WHERE id=?",(key,))
        self.prune()

    def urls(self):
        out=[]
        for (url,) in self.db.execute("SELECT DISTINCT url_template FROM request_history ORDER BY created_at DESC"):
            if urlsplit(url).hostname in ("localhost","127.0.0.1","::1") and "REDACTED" not in url:
                out.append(url)
            if len(out)>=100: break
        return out

    def variable(self,key,value,secret=True):
        with self.db:
            self.db.execute("""INSERT INTO environment_variables(environment_id,key,value,is_secret,updated_at) VALUES(1,?,?,?,unixepoch())
                ON CONFLICT(environment_id,key) DO UPDATE SET value=excluded.value,is_secret=excluded.is_secret,updated_at=excluded.updated_at""",(key,None if secret else value,int(secret)))

    def variables(self):
        return dict(self.db.execute("SELECT key,value FROM environment_variables WHERE is_secret=0 AND value IS NOT NULL"))

    def close(self):
        if self.db: self.db.close()
