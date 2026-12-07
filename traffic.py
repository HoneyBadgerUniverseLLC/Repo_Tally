"""Repo_Tally — local GitHub traffic archive."""
import argparse
import csv
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

OWNER = None
ROOT = None
DB = None
GH = shutil.which("gh") or ("/opt/homebrew/bin/gh" if Path("/opt/homebrew/bin/gh").exists() else "gh")

def configure(owner, root):
    global OWNER, ROOT, DB
    OWNER = owner
    ROOT = Path(root)
    DB = ROOT / "traffic.sqlite3"

def verify_account(owner):
    actual = api("/user")["login"]
    if actual.casefold() != owner.casefold():
        raise RuntimeError(f"GitHub CLI is signed in as {actual}, not {owner}. Switch accounts with gh auth switch, or sign in with gh auth login.")
    return actual

class ManagedConnection(sqlite3.Connection):
    """Commit or roll back on context exit, then release the database handle."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30, factory=ManagedConnection)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS repos(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
      full_name TEXT NOT NULL, stars INTEGER, forks INTEGER, archived INTEGER,
      private INTEGER, seen TEXT);
    CREATE TABLE IF NOT EXISTS daily(repo INTEGER, day TEXT, kind TEXT,
      count INTEGER NOT NULL, uniques INTEGER NOT NULL, collected TEXT NOT NULL,
      PRIMARY KEY(repo,day,kind));
    CREATE TABLE IF NOT EXISTS windows(repo INTEGER, day TEXT, kind TEXT,
      payload TEXT NOT NULL, collected TEXT NOT NULL, PRIMARY KEY(repo,day,kind));
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started TEXT,
      finished TEXT, total INTEGER DEFAULT 0, errors INTEGER DEFAULT 0, note TEXT);
    CREATE TABLE IF NOT EXISTS failures(run INTEGER, repo TEXT, endpoint TEXT, message TEXT);
    CREATE TABLE IF NOT EXISTS metadata(repo INTEGER, day TEXT, stars INTEGER, forks INTEGER,
      PRIMARY KEY(repo,day));
    """)
    return db

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def api(endpoint, paginate=False):
    args = [GH, "api", "--hostname", "github.com", "--method", "GET", endpoint]
    if paginate:
        args += ["--paginate", "--slurp"]
    env = dict(os.environ, GH_PROMPT_DISABLED="1")
    proc = subprocess.run(args, capture_output=True, text=True, timeout=90, env=env)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[:600] or "GitHub API failed")
    return json.loads(proc.stdout)

def collect():
    from locking import exclusive
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with exclusive(ROOT / "collect.lock") as acquired:
        if not acquired:
            print("Collection already running", flush=True)
            return 0
        return collect_locked()

def collect_locked():
    db = connect()
    stamp = now()
    day = stamp[:10]
    run = db.execute("INSERT INTO runs(started,note) VALUES (?,?)", (stamp,"Collecting")).lastrowid
    db.commit()
    errors = 0
    total = 0
    try:
        verify_account(OWNER)
        pages = api("/user/repos?affiliation=owner&visibility=all&per_page=100", True)
        repos = [r for p in pages for r in p if r["owner"]["login"].lower() == OWNER.lower()]
        total = len(repos)
        if not total:
            raise RuntimeError("No owned repositories returned; check GitHub authentication")
        db.execute("UPDATE runs SET total=? WHERE id=?", (total,run))
        db.commit()
        for i,r in enumerate(sorted(repos,key=lambda x:x["name"].lower()),1):
            rid = r["id"]
            full = r["full_name"]
            db.execute("INSERT INTO repos VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,full_name=excluded.full_name,stars=excluded.stars,forks=excluded.forks,archived=excluded.archived,private=excluded.private,seen=excluded.seen",
                (rid,r["name"],full,r["stargazers_count"],r["forks_count"],int(r["archived"]),int(r["private"]),stamp))
            db.execute("INSERT OR REPLACE INTO metadata VALUES (?,?,?,?)",(rid,day,r["stargazers_count"],r["forks_count"]))
            for kind,path in [("clones","clones?per=day"),("views","views?per=day"),("referrers","popular/referrers"),("paths","popular/paths")]:
                try:
                    data = api(f"/repos/{full}/traffic/{path}")
                    fetched = now()
                    if kind in ("clones","views"):
                        rows = [(rid, x["timestamp"][:10], kind, int(x["count"]), int(x["uniques"]), fetched) for x in data[kind]]
                        db.executemany("INSERT INTO daily VALUES (?,?,?,?,?,?) ON CONFLICT(repo,day,kind) DO UPDATE SET count=excluded.count,uniques=excluded.uniques,collected=excluded.collected",rows)
                    db.execute("INSERT OR REPLACE INTO windows VALUES (?,?,?,?,?)",(rid,fetched[:10],kind,json.dumps(data),fetched))
                except Exception as exc:
                    errors += 1
                    db.execute("INSERT INTO failures VALUES (?,?,?,?)",(run,full,kind,str(exc)[:600]))
                    if "rate limit" in str(exc).lower():
                        raise RuntimeError("GitHub rate limit reached; retained completed results")
                db.commit()
            print(f"{i}/{total} {full}", flush=True)
        note = "Complete" if not errors else "Partial — endpoint errors"
    except Exception as exc:
        errors += 1
        note = str(exc)[:600]
        db.execute("INSERT INTO failures VALUES (?,?,?,?)",(run,OWNER,"collection",note))
    db.execute("UPDATE runs SET finished=?,total=?,errors=?,note=? WHERE id=?",(now(),total,errors,note,run))
    db.commit()
    print(f"{note}: {total} repositories discovered, {errors} errors",flush=True)
    db.close()
    return int(bool(errors))

def bounds(days):
    end = dt.datetime.now(dt.timezone.utc).date()
    return (end-dt.timedelta(days=days-1)).isoformat(), end.isoformat()

def summary(db,days):
    start,end = bounds(days)
    return db.execute("""SELECT r.id,r.name,r.stars,r.forks,r.archived,
      SUM(CASE WHEN d.kind='clones' THEN d.count END) clones,
      SUM(CASE WHEN d.kind='clones' THEN d.uniques END) clone_uniques,
      SUM(CASE WHEN d.kind='views' THEN d.count END) views,
      SUM(CASE WHEN d.kind='views' THEN d.uniques END) view_uniques,
      COUNT(CASE WHEN d.kind='clones' THEN 1 END) clone_days,
      COUNT(CASE WHEN d.kind='views' THEN 1 END) view_days
      FROM repos r LEFT JOIN daily d ON d.repo=r.id AND d.day BETWEEN ? AND ?
      GROUP BY r.id ORDER BY clones DESC NULLS LAST,r.name COLLATE NOCASE""",(start,end)).fetchall()

def export_csv(path):
    with connect() as db, open(path,"w",newline="",encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repository","day_utc","metric","count","daily_uniques","collected_utc"])
        writer.writerows(db.execute("SELECT r.full_name,d.day,d.kind,d.count,d.uniques,d.collected FROM daily d JOIN repos r ON r.id=d.repo ORDER BY d.day,r.full_name,d.kind"))
