"""Evidence-aware repository comparisons using completed UTC days."""
import datetime as dt
import traffic as t
import activity as a

def report(days=7, repo_id=None, today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    cutoff=today.isoformat()
    mid=(today-dt.timedelta(days=days)).isoformat()
    start=(today-dt.timedelta(days=2*days)).isoformat()
    with t.connect() as db:
        a.schema(db)
        repos=db.execute("SELECT id,name FROM repos ORDER BY name").fetchall()
        out=[]
        for r in repos:
            if repo_id is not None and r["id"]!=repo_id: continue
            result={"name":r["name"],"id":r["id"]}
            for kind in ("clones","views"):
                row=db.execute("""SELECT
                    SUM(CASE WHEN day>=? THEN count END) recent,
                    SUM(CASE WHEN day<? THEN count END) prior,
                    SUM(CASE WHEN day>=? THEN 1 ELSE 0 END) recent_days,
                    SUM(CASE WHEN day<? THEN 1 ELSE 0 END) prior_days
                    FROM daily WHERE repo=? AND kind=? AND day>=? AND day<?""",
                    (mid,mid,mid,mid,r["id"],kind,start,cutoff)).fetchone()
                complete=row["recent_days"]==days and row["prior_days"]==days
                result[kind]={"recent":row["recent"],"prior":row["prior"],
                    "recent_days":row["recent_days"] or 0,"prior_days":row["prior_days"] or 0,
                    "change":row["recent"]-row["prior"] if complete else None,
                    "percent":100*(row["recent"]-row["prior"])/row["prior"] if complete and row["prior"] else None}
            result["releases"]=db.execute("SELECT COUNT(*) FROM releases WHERE repo=? AND day>=? AND day<?",(r["id"],mid,cutoff)).fetchone()[0]
            result["open_work"]=db.execute("SELECT open_work FROM health WHERE repo=? ORDER BY day DESC LIMIT 1",(r["id"],)).fetchone()
            result["open_work"]=result["open_work"][0] if result["open_work"] else None
            out.append(result)
        return out

def release_context(repo_id,days=7,today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    with t.connect() as db:
        a.schema(db)
        out=[]
        for rel in db.execute("SELECT day,tag FROM releases WHERE repo=? ORDER BY day DESC LIMIT 20",(repo_id,)):
            date=dt.date.fromisoformat(rel["day"])
            before=(date-dt.timedelta(days=days)).isoformat()
            after=(date+dt.timedelta(days=days+1)).isoformat()
            result={"tag":rel["tag"],"day":rel["day"]}
            for kind in ("clones","views"):
                b=db.execute("SELECT COUNT(*),SUM(count) FROM daily WHERE repo=? AND kind=? AND day>=? AND day<?",(repo_id,kind,before,rel["day"])).fetchone()
                f=db.execute("SELECT COUNT(*),SUM(count) FROM daily WHERE repo=? AND kind=? AND day>? AND day<? AND day<?",(repo_id,kind,rel["day"],after,today.isoformat())).fetchone()
                result[kind]=(b[1],f[1]) if b[0]==days and f[0]==days else None
            out.append(result)
        return out
