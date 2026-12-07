"""Daily repository health snapshots and observed development activity."""
import datetime as dt
import json
import sqlite3
import downloads

METRICS = {
    "stars": "Stars (snapshot)", "forks": "Forks (snapshot)",
    "open_work": "Open issues + pull requests (snapshot)",
    "size_kb": "Repository size (KiB, snapshot)",
    "repos": "Repositories tracked (snapshot)",
    "commits": "Default-branch commits (committer date)",
    "releases": "Published releases",
    "pushes": "Account push events observed",
    "issues": "Account issue events observed",
    "pulls": "Account pull-request events observed",
    "downloads": "Release downloads (matched asset changes)",
    "watchers": "Subscribers / watchers (snapshot)"
}

def schema(db):
    downloads.schema(db)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS health(repo INTEGER, day TEXT, stars INTEGER,
      forks INTEGER, open_work INTEGER, size_kb INTEGER, watchers INTEGER,
      language TEXT, archived INTEGER, private INTEGER, pushed_at TEXT,
      PRIMARY KEY(repo,day));
    CREATE TABLE IF NOT EXISTS commits(repo INTEGER,sha TEXT,day TEXT,
      PRIMARY KEY(repo,sha));
    CREATE TABLE IF NOT EXISTS releases(repo INTEGER,id INTEGER,day TEXT,tag TEXT,
      prerelease INTEGER, PRIMARY KEY(repo,id));
    CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,repo INTEGER,day TEXT,type TEXT);
    CREATE TABLE IF NOT EXISTS activity_coverage(repo INTEGER,day TEXT,kind TEXT,
      PRIMARY KEY(repo,day,kind));
    """)

def collect():
    import traffic as t
    from locking import exclusive
    t.ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    with exclusive(t.ROOT/"activity.lock") as acquired:
        if not acquired:
            print("Activity collection already running",flush=True); return 0
        db=t.connect(); schema(db)
        stamp=t.now(); day=stamp[:10]
        run=db.execute("INSERT INTO runs(started,note) VALUES (?,?)",(stamp,"Activity collecting")).lastrowid
        db.commit()
        errors=0; total=0
        def fail(repo,endpoint,exc):
            nonlocal errors
            errors+=1
            db.execute("INSERT INTO failures VALUES (?,?,?,?)",(run,repo,endpoint,str(exc)[:600]))
        try:
            t.verify_account(t.OWNER)
            pages=t.api("/user/repos?affiliation=owner&visibility=all&per_page=100",True)
            repos=[r for p in pages for r in p if r["owner"]["login"].lower()==t.OWNER.lower()]
            total=len(repos)
            db.execute("UPDATE runs SET total=? WHERE id=?",(total,run)); db.commit()
            if not total: raise RuntimeError("No repositories returned")
            since=(dt.date.fromisoformat(day)-dt.timedelta(days=14)).isoformat()
            for i,r in enumerate(repos,1):
                rid=r["id"]; full=r["full_name"]
                db.execute("INSERT INTO repos VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,full_name=excluded.full_name,stars=excluded.stars,forks=excluded.forks,archived=excluded.archived,private=excluded.private,seen=excluded.seen",(rid,r["name"],full,r["stargazers_count"],r["forks_count"],int(r["archived"]),int(r["private"]),stamp))
                watchers=None
                try:
                    watchers=t.api(f"/repos/{full}").get("subscribers_count")
                except Exception as exc: fail(full,"subscribers",exc)
                db.execute("INSERT OR REPLACE INTO health VALUES (?,?,?,?,?,?,?,?,?,?,?)",(rid,day,r["stargazers_count"],r["forks_count"],r["open_issues_count"],r["size"],watchers,r["language"],int(r["archived"]),int(r["private"]),r["pushed_at"]))
                try:
                    pages=t.api(f"/repos/{full}/commits?since={since}T00:00:00Z&per_page=100",True)
                    db.executemany("INSERT OR REPLACE INTO commits VALUES (?,?,?)",[(rid,c["sha"],c["commit"]["committer"]["date"][:10]) for p in pages for c in p])
                    db.executemany("INSERT OR IGNORE INTO activity_coverage VALUES (?,?,?)",[(rid,(dt.date.fromisoformat(since)+dt.timedelta(days=j)).isoformat(),"commits") for j in range(15)])
                except Exception as exc:
                    if "Git Repository is empty" not in str(exc): fail(full,"commits",exc)
                try:
                    pages=t.api(f"/repos/{full}/releases?per_page=100",True)
                    releases=[x for page in pages for x in page]
                    # Explicit asset pagination ensures no silent truncation.
                    for rel in releases:
                        if not rel["draft"] and rel["published_at"] and rel.get("assets"):
                            rel["assets"]=[asset for page in t.api(f"/repos/{full}/releases/{rel['id']}/assets?per_page=100",True) for asset in page]
                    downloads.store(db,rid,day,releases)
                    db.executemany("INSERT OR REPLACE INTO releases VALUES (?,?,?,?,?)",[(rid,x["id"],x["published_at"][:10],x["tag_name"],int(x["prerelease"])) for p in pages for x in p if not x["draft"] and x["published_at"]])
                    db.executemany("INSERT OR IGNORE INTO activity_coverage VALUES (?,?,?)",[(rid,(dt.date.fromisoformat(since)+dt.timedelta(days=j)).isoformat(),"releases") for j in range(15)])
                except Exception as exc: fail(full,"releases",exc)
                db.commit()
                print(f"Activity {i}/{total} {full}",flush=True)
            try:
                pages=t.api(f"/users/{t.OWNER}/events?per_page=100",True)
                ids={r["id"] for r in repos}
                db.executemany("INSERT OR IGNORE INTO events VALUES (?,?,?,?)",[(e["id"],e["repo"]["id"],e["created_at"][:10],e["type"]) for p in pages for e in p if e["repo"]["id"] in ids])
            except Exception as exc: fail(t.OWNER,"account events",exc)
        except Exception as exc: fail(t.OWNER,"activity collection",exc)
        note="Activity complete" if not errors else "Activity partial"
        db.execute("UPDATE runs SET finished=?,total=?,errors=?,note=? WHERE id=?",(t.now(),total,errors,note,run))
        db.commit(); db.close()
        print(f"{note}: {total} repositories; {errors} errors",flush=True)
        return int(bool(errors))

def series(db,key,start,end,rid=None):
    schema(db)
    args=[start,end]
    scope=""
    if rid is not None: scope=" AND repo=?"; args.append(rid)
    if key=="downloads": return downloads.series(db,start,end,rid)
    if key in ("stars","forks","open_work","size_kb","watchers","repos"):
        expr="COUNT(*)" if key=="repos" else f"SUM({key})"
        sql=f"SELECT day,{expr} n FROM health WHERE day BETWEEN ? AND ?{scope} GROUP BY day"
    elif key in ("commits","releases"):
        sql=f"SELECT day,COUNT(*) n FROM {key} WHERE day BETWEEN ? AND ?{scope} GROUP BY day"
        values={r["day"]:r["n"] for r in db.execute(sql,args)}
        coverage=f"SELECT day FROM activity_coverage WHERE day BETWEEN ? AND ?{scope} AND kind=? GROUP BY day"
        if rid is None: coverage+=" HAVING COUNT(DISTINCT repo)=(SELECT COUNT(*) FROM repos)"
        for r in db.execute(coverage,args+[key]):
            values.setdefault(r["day"],0)
        return values
    else:
        typ={"pushes":"PushEvent","issues":"IssuesEvent","pulls":"PullRequestEvent"}[key]
        sql=f"SELECT day,COUNT(*) n FROM events WHERE day BETWEEN ? AND ?{scope} AND type=? GROUP BY day"
        args.append(typ)
    return {r["day"]:r["n"] for r in db.execute(sql,args) if r["n"] is not None}
