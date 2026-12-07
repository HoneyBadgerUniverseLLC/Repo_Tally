import unittest
import sqlite3
import downloads

class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.db.row_factory=sqlite3.Row
        downloads.schema(self.db)
    def store(self,day,assets):
        downloads.store(self.db,1,day,[{"draft":False,"published_at":day,"tag_name":"v1","assets":[{"id":k,"name":str(k),"download_count":v} for k,v in assets.items()]}])
    def test_baseline_and_new_assets(self):
        self.store("2026-12-01",{1:100})
        self.store("2026-12-02",{1:110,2:900})
        self.assertEqual(downloads.series(self.db,"2026-12-01","2026-12-02"),{"2026-12-02":10})
    def test_missing_date_and_counter_reset(self):
        self.store("2026-12-01",{1:100,2:10})
        self.store("2026-12-03",{1:110,2:11})
        self.store("2026-12-04",{1:1,2:15})
        self.assertEqual(downloads.series(self.db,"2026-12-01","2026-12-04"),{"2026-12-04":4})
    def test_same_day_replacement(self):
        self.store("2026-12-01",{1:100,2:10})
        self.store("2026-12-02",{1:105,2:11})
        self.store("2026-12-02",{1:108})
        self.assertEqual(downloads.series(self.db,"2026-12-01","2026-12-02"),{"2026-12-02":8})
