"""Offline reservation ledger. No automatic refunds or live provider access."""
import sqlite3
from contextlib import closing
from pathlib import Path
import os

class Budget:
    HARD_CAP=30_000_000
    OPERATING_CAP=27_000_000
    def __init__(self,path):
        self.path=Path(path).resolve()
        self._marker=self.path.with_name(self.path.name+".initialized")
        self._validate()

    @classmethod
    def initialize(cls,path):
        path=Path(path).resolve()
        marker=path.with_name(path.name+".initialized")
        # Exclusive marker prevents accidental reinitialization after database loss.
        if path.exists(): raise PermissionError("Ledger already exists")
        with marker.open("x",encoding="ascii") as f:
            f.write("readback-budget-v1")
            f.flush()
            os.fsync(f.fileno())
        with path.open("xb"): pass
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE reservations (id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>0))")
        return cls(path)

    def _connect(self):
        if not self._marker.is_file() or self._marker.read_text(encoding="ascii")!="readback-budget-v1":
            raise PermissionError("Ledger initialization missing")
        try:
            return sqlite3.connect(self.path.as_uri()+"?mode=rw",uri=True,timeout=30)
        except sqlite3.Error as exc:
            raise PermissionError("Ledger unavailable; spending blocked") from exc

    def _validate(self):
        try:
            with closing(self._connect()) as db:
                if db.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
                    raise PermissionError("Ledger integrity check failed")
                self._total(db)
        except sqlite3.Error as exc:
            raise PermissionError("Invalid ledger") from exc

    def _total(self,db):
        count=db.execute("SELECT COUNT(*) FROM reservations WHERE typeof(amount)!='integer' OR amount<=0 OR typeof(id)!='text' OR length(id)=0").fetchone()[0]
        total=db.execute("SELECT COALESCE(SUM(amount),0) FROM reservations").fetchone()[0]
        if count or type(total) is not int or not 0<=total<=self.HARD_CAP:
            raise PermissionError("Invalid ledger balances")
        return total

    def reserve(self,request_id,maximum_cost):
        if not isinstance(request_id,str) or not request_id.strip() or len(request_id)>256 or type(maximum_cost) is not int or maximum_cost<=0:
            raise ValueError("Invalid reservation")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            total=self._total(db)
            if db.execute("SELECT 1 FROM reservations WHERE id=?",(request_id,)).fetchone():
                raise PermissionError("Request already reserved; do not resend")
            if total+maximum_cost>min(self.HARD_CAP,self.OPERATING_CAP):
                raise PermissionError("Pilot budget exhausted")
            db.execute("INSERT INTO reservations VALUES (?,?)",(request_id,maximum_cost))
            return total+maximum_cost

    def reserved(self):
        with closing(self._connect()) as db:
            return self._total(db)
