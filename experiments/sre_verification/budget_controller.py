"""Local persistent reservation ledger; not yet wired to any provider.
Amounts are integer microdollars. Reservations are never automatically refunded.
"""
import sqlite3
from contextlib import closing
from pathlib import Path

class Budget:
    HARD_CAP=30_000_000
    OPERATING_CAP=27_000_000
    def __init__(self,path):
        self.path=Path(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS reservations (id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>0))")
    def reserve(self,request_id,maximum_cost):
        if not isinstance(request_id,str) or not request_id or type(maximum_cost) is not int or maximum_cost<=0:
            raise ValueError("Invalid reservation")
        with closing(sqlite3.connect(self.path,timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            total=db.execute("SELECT COALESCE(SUM(amount),0) FROM reservations").fetchone()[0]
            existing=db.execute("SELECT amount FROM reservations WHERE id=?",(request_id,)).fetchone()
            if existing is not None:
                raise PermissionError("Request already reserved; do not resend")
            if total+maximum_cost>min(self.HARD_CAP,self.OPERATING_CAP):
                raise PermissionError("Pilot budget exhausted")
            db.execute("INSERT INTO reservations VALUES (?,?)",(request_id,maximum_cost))
            return total+maximum_cost
    def reserved(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("SELECT COALESCE(SUM(amount),0) FROM reservations").fetchone()[0]
