"""Host-owned offline ledger. Anchor is an authenticated snapshot, not a remote trust service."""
import hashlib
import hmac
import json
import os
import sqlite3
import secrets
from contextlib import closing
from pathlib import Path
from public_authorization import canonical

class AnchoredLedger:
    CAP=27_000_000
    def __init__(self,path,key,anchor=None):
        self.path=Path(path).resolve()
        if not isinstance(key,bytes) or len(key)<32: raise ValueError("Host key required")
        self.key=key
        self.anchor=Path(anchor).resolve() if anchor is not None else None
        with closing(self.connect()) as db: self.read(db)

    @classmethod
    def initialize(cls,path,key,anchor=None):
        path=Path(path).resolve()
        if not isinstance(key,bytes) or len(key)<32: raise ValueError("Host key required")
        with path.open("xb"): pass
        with closing(sqlite3.connect(path)) as db,db:
            db.execute("CREATE TABLE state (id INTEGER PRIMARY KEY CHECK(id=1), body BLOB NOT NULL, mac TEXT NOT NULL)")
            body=canonical({"version":0,"ledger_id":secrets.token_hex(32),"requests":{}})
            db.execute("INSERT INTO state VALUES(1,?,?)",(body,hmac.new(key,body,hashlib.sha256).hexdigest()))
        if anchor is not None:
            with Path(anchor).open("xb") as f:
                f.write(hashlib.sha256(body).hexdigest().encode())
                f.flush()
                os.fsync(f.fileno())
        return cls(path,key,anchor)

    def connect(self):
        try: return sqlite3.connect(self.path.as_uri()+"?mode=rw",uri=True,timeout=30)
        except sqlite3.Error as exc: raise PermissionError("Ledger unavailable") from exc

    def read(self,db):
        try:
            rows=db.execute("SELECT id,body,mac FROM state").fetchall()
            if len(rows)!=1 or rows[0][0]!=1: raise PermissionError("Missing ledger state")
            _,body,mac=rows[0]
            if not hmac.compare_digest(hmac.new(self.key,body,hashlib.sha256).hexdigest(),mac):
                raise PermissionError("Ledger authentication failed")
            if self.anchor is not None:
                try: expected=self.anchor.read_bytes()
                except OSError as exc: raise PermissionError("Independent anchor unavailable") from exc
                if not hmac.compare_digest(expected,hashlib.sha256(body).hexdigest().encode()):
                    raise PermissionError("Ledger rollback or interrupted update")
            return json.loads(body)
        except (sqlite3.Error,ValueError,TypeError) as exc: raise PermissionError("Invalid ledger") from exc

    def total(self,state):
        return sum(r["amount"] for r in state["requests"].values())

    def change(self,request_id,action,amount=None):
        if not isinstance(request_id,str) or not request_id or len(request_id)>256: raise ValueError("Invalid request id")
        with closing(self.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            state=self.read(db)
            rows=state["requests"]
            old=rows.get(request_id)
            if action=="reserve":
                if old is not None: raise PermissionError("Duplicate request")
                if type(amount) is not int or amount<=0 or self.total(state)+amount>self.CAP:
                    raise PermissionError("Invalid reservation or budget exhausted")
                rows[request_id]={"status":"reserved","amount":amount}
            elif action=="settle":
                if not old or old["status"]!="reserved" or type(amount) is not int or not 0<=amount<=old["amount"]:
                    raise PermissionError("Invalid settlement")
                rows[request_id]={"status":"settled","amount":amount}
            elif action=="void":
                if not old or old["status"]!="reserved": raise PermissionError("Invalid void")
                rows[request_id]={"status":"void","amount":0}
            else: raise ValueError("Unknown action")
            state["version"]+=1
            body=canonical(state)
            db.execute("UPDATE state SET body=?,mac=? WHERE id=1",(body,hmac.new(self.key,body,hashlib.sha256).hexdigest()))
            if self.anchor is not None:
                # Fail closed if a crash occurs between anchor replacement and DB commit.
                temp=self.anchor.with_name(self.anchor.name+"."+secrets.token_hex(8)+".tmp")
                with temp.open("xb") as f:
                    f.write(hashlib.sha256(body).hexdigest().encode())
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temp,self.anchor)
            return self.total(state)

    def reserve(self,request_id,maximum_cost): return self.change(request_id,"reserve",maximum_cost)
    def settle(self,request_id,actual): return self.change(request_id,"settle",actual)
    def void(self,request_id): return self.change(request_id,"void")
    def reserved(self):
        with closing(self.connect()) as db: return self.total(self.read(db))
    def recover(self):
        with closing(self.connect()) as db:
            return {k:v for k,v in self.read(db)["requests"].items() if v["status"]=="reserved"}
