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
    CREATE TABLE IF NOT EXISTS inventory(repo INTEGER PRIMARY KEY, accessible INTEGER NOT NULL,
      checked TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS traffic_status(repo INTEGER, kind TEXT, checked TEXT NOT NULL,
      state TEXT NOT NULL, PRIMARY KEY(repo,kind));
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

def discover_repositories():
    """List repositories granted to the authenticated account, not arbitrary public repos."""
    verify_account(OWNER)
    pages = api("/user/repos?affiliation=owner,collaborator,organization_member&visibility=all&per_page=100", True)
    by_id = {r["id"]: r for page in pages for r in page}
    return sorted(by_id.values(), key=lambda r: r["full_name"].casefold())


def record_inventory(db, repos, stamp):
    # Only mark absent repositories after a complete successful discovery.
    # Historic traffic and activity remain keyed by the immutable repository ID.
    db.execute("INSERT OR IGNORE INTO inventory SELECT id,0,? FROM repos", (stamp,))
    db.execute("UPDATE inventory SET accessible=0,checked=?", (stamp,))
    for r in repos:
        rid = r["id"]
        db.execute("""INSERT INTO repos VALUES (?,?,?,?,?,?,?,?)
          ON CONFLICT(id) DO UPDATE SET name=excluded.name,full_name=excluded.full_name,
          stars=excluded.stars,forks=excluded.forks,archived=excluded.archived,
          private=excluded.private,seen=excluded.seen""",
          (rid,r["name"],r["full_name"],r["stargazers_count"],r["forks_count"],
           int(r["archived"]),int(r["private"]),stamp))
        db.execute("INSERT OR REPLACE INTO inventory VALUES (?,1,?)", (rid,stamp))
        db.execute("INSERT OR REPLACE INTO metadata VALUES (?,?,?,?)",
                   (rid,stamp[:10],r["stargazers_count"],r["forks_count"]))


def discover():
    repos = discover_repositories()
    with connect() as db:
        record_inventory(db,repos,now())
    return repos


def repo_filter(column, scope):
    """SQL scope for a single repository or a collection of integer IDs."""
    if scope is None:
        return ""
    ids = [scope] if isinstance(scope,int) else scope
    values = ",".join(str(int(rid)) for rid in ids)
    return f" AND {column} IN ({values})" if values else " AND 0"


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
        repos = discover_repositories()
        record_inventory(db,repos,stamp)
        total = len(repos)
        db.execute("UPDATE runs SET total=? WHERE id=?", (total,run))
        db.commit()
        for i,r in enumerate(sorted(repos,key=lambda x:x["name"].lower()),1):
            rid = r["id"]
            full = r["full_name"]
            for kind,path in [("clones","clones?per=day"),("views","views?per=day"),("referrers","popular/referrers"),("paths","popular/paths")]:
                try:
                    data = api(f"/repos/{full}/traffic/{path}")
                    fetched = now()
                    if kind in ("clones","views"):
                        rows = [(rid, x["timestamp"][:10], kind, int(x["count"]), int(x["uniques"]), fetched) for x in data[kind]]
                        db.executemany("INSERT INTO daily VALUES (?,?,?,?,?,?) ON CONFLICT(repo,day,kind) DO UPDATE SET count=excluded.count,uniques=excluded.uniques,collected=excluded.collected",rows)
                    db.execute("INSERT OR REPLACE INTO windows VALUES (?,?,?,?,?)",(rid,fetched[:10],kind,json.dumps(data),fetched))
                    db.execute("INSERT OR REPLACE INTO traffic_status VALUES (?,?,?,?)",(rid,kind,fetched,"reported"))
                except Exception as exc:
                    errors += 1
                    db.execute("INSERT OR REPLACE INTO traffic_status VALUES (?,?,?,?)",(rid,kind,now(),"unavailable"))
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
    return db.execute("""SELECT r.id,r.full_name AS name,r.full_name,r.stars,r.forks,r.archived,r.private,
      COALESCE(i.accessible,1) accessible,
      substr(r.full_name,1,instr(r.full_name,'/')-1) owner,
      (SELECT state FROM traffic_status WHERE repo=r.id AND kind='clones') clone_status,
      (SELECT state FROM traffic_status WHERE repo=r.id AND kind='views') view_status,
      SUM(CASE WHEN d.kind='clones' THEN d.count END) clones,
      SUM(CASE WHEN d.kind='clones' THEN d.uniques END) clone_uniques,
      SUM(CASE WHEN d.kind='views' THEN d.count END) views,
      SUM(CASE WHEN d.kind='views' THEN d.uniques END) view_uniques,
      COUNT(CASE WHEN d.kind='clones' THEN 1 END) clone_days,
      COUNT(CASE WHEN d.kind='views' THEN 1 END) view_days
      FROM repos r LEFT JOIN inventory i ON i.repo=r.id LEFT JOIN daily d ON d.repo=r.id AND d.day BETWEEN ? AND ?
      GROUP BY r.id ORDER BY clones DESC NULLS LAST,r.name COLLATE NOCASE""",(start,end)).fetchall()

def export_csv(path):
    with connect() as db, open(path,"w",newline="",encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repository","day_utc","metric","count","daily_uniques","collected_utc"])
        writer.writerows(db.execute("SELECT r.full_name,d.day,d.kind,d.count,d.uniques,d.collected FROM daily d JOIN repos r ON r.id=d.repo ORDER BY d.day,r.full_name,d.kind"))
