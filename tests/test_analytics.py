import datetime as dt
import json
from pathlib import Path
import tempfile
import sqlite3
import unittest
import traffic as t
import activity as a
import integrations as hb
import analysis_tools as tools

class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        t.configure("example",self.root)
        with t.connect() as db:
            a.schema(db)
            for rid,private in ((1,0),(2,1)):
                db.execute("INSERT INTO repos VALUES (?,?,?,?,?,?,?,?)",(rid,f"repo{rid}",f"example/repo{rid}",3,1,0,private,"2026-12-06"))
                db.execute("INSERT INTO health VALUES (?,?,?,?,?,?,?,?,?,?,?)",(rid,"2026-12-06",3,1,0,1,1,"Python",0,private,None))
            for i in range(14):
                day=(dt.date(2026,11,23)+dt.timedelta(days=i)).isoformat()
                for kind in ("views","clones"):
                    db.execute("INSERT INTO daily VALUES (?,?,?,?,?,?)",(1,day,kind,10 if i<7 else 20,1,day))
            db.execute("INSERT INTO releases VALUES (?,?,?,?,?)",(1,42,"2026-11-29","v1",0))
    def test_connection_closes_and_commits(self):
        with t.connect() as db:
            db.execute("UPDATE repos SET stars=9 WHERE id=1")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with t.connect() as reopened:
            self.assertEqual(reopened.execute("SELECT stars FROM repos WHERE id=1").fetchone()[0],9)

    def test_connection_closes_and_rolls_back(self):
        with self.assertRaises(ValueError):
            with t.connect() as db:
                db.execute("UPDATE repos SET stars=9 WHERE id=1")
                raise ValueError("rollback")
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
        with t.connect() as reopened:
            self.assertEqual(reopened.execute("SELECT stars FROM repos WHERE id=1").fetchone()[0],3)

    def test_growth(self):
        row=tools.report(7,1,dt.date(2026,12,7))[0]
        self.assertEqual(row["clones"]["change"],70)
        self.assertEqual(row["clones"]["percent"],100)
        self.assertIsNone(tools.report(7,2,dt.date(2026,12,7))[0]["views"]["change"])
    def test_release_incomplete(self):
        self.assertIsNone(tools.release_context(1,7,dt.date(2026,12,7))[0]["clones"])
    def test_private_excluded(self):
        self.assertEqual(len(hb.snapshot()["repositories"]),1)
        self.assertEqual(len(hb.snapshot(True)["repositories"]),2)
        path=self.root/"snapshot.jsonl"
        hb.export(path,"continuum")
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(rows),2)
        self.assertNotIn("repo2",path.read_text())
        with self.assertRaises(FileExistsError): hb.export(path,"continuum")
    def test_link_manifest(self):
        import hashlib
        path=self.root/"manifest.json"
        hb.export(path,"link")
        data=json.loads(path.read_text())
        payload=json.dumps(data["snapshot"],sort_keys=True,ensure_ascii=False,separators=(",",":"))
        self.assertEqual(hashlib.sha256(payload.encode()).hexdigest(),data["sha256"])

if __name__=="__main__": unittest.main()
