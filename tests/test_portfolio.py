import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import traffic as t
import activity as a
import analysis_tools as insights
import downloads


def repo(rid, owner, name="shared", private=False):
    return dict(id=rid,name=name,full_name=owner+"/"+name,owner={"login":owner},
                stargazers_count=2,forks_count=1,archived=False,private=private)


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t.configure("me",Path(self.tmp.name))

    def test_discovery_all_affiliations_and_pages(self):
        first=repo(1,"me")
        second=repo(2,"company",private=True)
        third=repo(3,"collaborator")
        with patch.object(t,"api",side_effect=[{"login":"me"},[[first,second],[second,third]]]) as api:
            self.assertEqual({r["id"] for r in t.discover_repositories()},{1,2,3})
            self.assertIn("affiliation=owner,collaborator,organization_member",api.call_args.args[0])
            self.assertTrue(api.call_args.args[1])
        with patch.object(t,"api",return_value={"login":"someone-else"}):
            with self.assertRaises(RuntimeError): t.discover_repositories()

    def test_transfer_history_and_scope(self):
        day=dt.datetime.now(dt.timezone.utc).date().isoformat()
        with t.connect() as db:
            a.schema(db)
            t.record_inventory(db,[repo(1,"me"),repo(2,"me","old")],day)
            db.execute("INSERT INTO daily VALUES (?,?,?,?,?,?)",(1,day,"clones",12,2,day))
            db.execute("INSERT INTO daily VALUES (?,?,?,?,?,?)",(2,day,"clones",4,1,day))
            t.record_inventory(db,[repo(1,"company"),repo(3,"me")],day)
            rows={r["id"]:r for r in t.summary(db,14)}
            self.assertEqual(rows[1]["full_name"],"company/shared")
            self.assertEqual(rows[1]["clones"],12)
            self.assertEqual(rows[2]["accessible"],0)
            self.assertEqual(rows[3]["accessible"],1)
            self.assertIsNone(rows[3]["clones"])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM daily").fetchone()[0],2)
            for rid in (1,2,3):
                db.execute("INSERT INTO health VALUES (?,?,?,?,?,?,?,?,?,?,?)",(rid,day,rid,1,0,1,1,"Python",0,0,None))
            self.assertEqual(a.series(db,"stars",day,day,(1,3)),{day:4})
            self.assertEqual(a.series(db,"stars",day,day,()),{})
            self.assertEqual(a.series(db,"stars",day,day,2),{day:2})
            for rid in (1,3):
                db.execute("INSERT INTO activity_coverage VALUES (?,?,?)",(rid,day,"commits"))
            self.assertEqual(a.series(db,"commits",day,day,(1,3)),{day:0})
        self.assertEqual([r["name"] for r in insights.report(7,(1,))],["company/shared"])
        self.assertEqual(insights.report(7,()),[])

    def test_failed_discovery_preserves_inventory(self):
        with t.connect() as db: t.record_inventory(db,[repo(1,"me")],"2026-12-01")
        with patch.object(t,"discover_repositories",side_effect=RuntimeError("offline")):
            with self.assertRaises(RuntimeError): t.discover()
        with t.connect() as db:
            self.assertEqual(db.execute("SELECT accessible FROM inventory").fetchone()[0],1)

    def test_unavailable_not_zero(self):
        r=repo(1,"company")
        with patch.object(t,"discover_repositories",return_value=[r]),patch.object(t,"api",side_effect=RuntimeError("HTTP 403")):
            self.assertEqual(t.collect(),1)
        with t.connect() as db:
            row=t.summary(db,14)[0]
            self.assertIsNone(row["clones"])
            self.assertIsNone(row["views"])
            self.assertEqual(row["clone_status"],"unavailable")
            self.assertEqual(row["view_status"],"unavailable")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM failures").fetchone()[0],4)


if __name__=="__main__":
    unittest.main()
