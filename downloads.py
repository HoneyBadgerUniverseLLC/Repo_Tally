"""Release asset counters. Never treat a baseline or missed interval as daily downloads."""
import datetime as dt

def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS asset_counts(repo INTEGER, asset INTEGER, day TEXT,
      release_tag TEXT, name TEXT, count INTEGER NOT NULL,
      PRIMARY KEY(repo,asset,day));
    CREATE TABLE IF NOT EXISTS asset_coverage(repo INTEGER, day TEXT,
      PRIMARY KEY(repo,day));
    """)

def store(db,rid,day,releases):
    rows=[]
    for rel in releases:
        if rel["draft"] or not rel["published_at"]: continue
        for asset in rel["assets"]:
            rows.append((rid,asset["id"],day,rel["tag_name"],asset["name"],int(asset["download_count"])))
    db.execute("DELETE FROM asset_counts WHERE repo=? AND day=?",(rid,day))
    db.executemany("INSERT INTO asset_counts VALUES (?,?,?,?,?,?)",rows)
    db.execute("INSERT OR REPLACE INTO asset_coverage VALUES (?,?)",(rid,day))

def series(db,start,end,rid=None):
    # Only adjacent complete collection dates; new, removed or reset assets
    # do not produce fictitious deltas. Return matched-asset increments.
    scope=" AND c.repo=?" if rid is not None else ""
    args=[start,end]+([rid] if rid is not None else [])
    rows=db.execute("""SELECT c.day,SUM(c.count-p.count) n
      FROM asset_counts c JOIN asset_counts p ON p.repo=c.repo AND p.asset=c.asset
      AND p.day=date(c.day,'-1 day')
      JOIN asset_coverage cc ON cc.repo=c.repo AND cc.day=c.day
      JOIN asset_coverage pc ON pc.repo=p.repo AND pc.day=p.day
      WHERE c.day BETWEEN ? AND ? AND c.count>=p.count"""+scope+" GROUP BY c.day",args)
    return {r["day"]:r["n"] for r in rows}

def latest(db,rid=None):
    args=[] if rid is None else [rid]
    scope="" if rid is None else " AND c.repo=?"
    return db.execute("""SELECT r.name repo,c.release_tag,c.name,c.count,c.day
      FROM asset_counts c JOIN repos r ON r.id=c.repo
      JOIN (SELECT repo,MAX(day) day FROM asset_coverage GROUP BY repo) x
      ON x.repo=c.repo AND x.day=c.day
      WHERE 1=1"""+scope+" ORDER BY c.count DESC,c.name",args).fetchall()
