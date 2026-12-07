"""Opt-in local interchange with Honey Badger Universe applications."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import traffic as t
import activity as a

def snapshot(include_private=False):
    with t.connect() as db:
        a.schema(db)
        day=db.execute("SELECT MAX(day) FROM health").fetchone()[0]
        if not day: raise ValueError("Collect statistics first.")
        rows=db.execute("""SELECT r.full_name,h.day,h.stars,h.forks,h.watchers,
          h.open_work,h.size_kb,h.language,h.private,
          (SELECT count FROM daily WHERE repo=r.id AND day=h.day AND kind='clones') clones,
          (SELECT count FROM daily WHERE repo=r.id AND day=h.day AND kind='views') views
          FROM health h JOIN repos r ON r.id=h.repo WHERE h.day=?
          AND (? OR (h.private=0 AND r.private=0)) ORDER BY r.full_name""",
          (day,int(include_private))).fetchall()
        if not rows: raise ValueError("No matching repository snapshots.")
        return {"schema":"org.honeybadgeruniverse.repo-tally.snapshot.v1",
                "day_utc":day,"scope":"including-private" if include_private else "public-only",
                "repositories":[dict(r) for r in rows],
                "note":"Current UTC day may be incomplete; null means unavailable."}

def headline(r):
    return (f"{r['full_name']}: {r['clones']} clones, {r['views']} views; "
            f"{r['stars']} stars, {r['forks']} forks; {r['open_work']} open issues and PRs. "
            "Daily snapshot; None means unavailable.")

def export(path,kind,include_private=False):
    data=snapshot(include_private)
    if kind=="continuum":
        fields=("timestamp","text","title","actor","kind","tags")
        records=[{"_mapping":{k:k for k in fields}}]
        for r in data["repositories"]:
            records.append(dict(timestamp=data["day_utc"]+"T00:00:00+00:00",
                text=headline(r),title="Repo_Tally daily snapshot: "+r["full_name"],
                actor=r["full_name"],kind="repository-statistics",
                tags="repo-tally,github,repository-metadata"))
        body="".join(json.dumps(r,ensure_ascii=False)+"\n" for r in records)
    elif kind=="sentinel":
        body="\n".join(data["day_utc"]+" UTC — "+headline(r) for r in data["repositories"])+"\n"
    elif kind=="link":
        payload=json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"))
        body=json.dumps({"manifest_version":1,"sha256":hashlib.sha256(payload.encode()).hexdigest(),"snapshot":data},indent=2,ensure_ascii=False)+"\n"
    else: raise ValueError("Unsupported export")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as f: f.write(body)

def continuum(source,checkout,archive,apply=False):
    checkout=Path(checkout).expanduser().resolve(strict=True)
    archive=Path(archive).expanduser().resolve(strict=True)
    source=Path(source).expanduser().resolve(strict=True)
    cli=checkout/"dispatch.py"
    if not cli.is_file() or not archive.is_dir() or source.suffix!=".jsonl":
        raise ValueError("Select a Continuum checkout, existing archive and JSONL file.")
    py=checkout/".venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    cmd=[str(py if py.is_file() else sys.executable),str(cli),"--archive",str(archive),"import-auto",str(source),"--only","log"]
    if not apply: cmd.append("--preview")
    p=subprocess.run(cmd,cwd=checkout,capture_output=True,text=True,timeout=120)
    if p.returncode: raise RuntimeError(p.stderr[-2000:] or p.stdout[-2000:])
    return p.stdout
