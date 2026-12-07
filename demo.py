"""Self-contained synthetic demo; no real credentials or network requests."""
import datetime as dt
import tempfile
from pathlib import Path
import math
import traffic as t
import activity as a
import downloads

def launch():
    with tempfile.TemporaryDirectory(prefix="repo-tally-demo-") as directory:
        t.configure("demo",Path(directory))
        today=dt.datetime.now(dt.timezone.utc).date()
        with t.connect() as db:
            a.schema(db)
            for rid,name,language in [(1,"pixel-editor","Rust"),(2,"tiny-shell","C"),(3,"garden-notes","Python"),(4,"retro-toolkit","C++")]:
                db.execute("INSERT INTO repos VALUES (?,?,?,?,?,?,?,?)",(rid,name,"demo/"+name,25*rid,3*rid,0,0,today.isoformat()))
                for i in range(60):
                    day=(today-dt.timedelta(days=60-i)).isoformat()
                    db.execute("INSERT INTO health VALUES (?,?,?,?,?,?,?,?,?,?,?)",(rid,day,10*rid+i//(5+rid),rid+i//25,3+rid,320*rid,2,language,0,0,day))
                    for kind,m in [("clones",3),("views",1)]:
                        count=int(m*(rid*7+8+9*math.sin(i/4+rid)+ (30 if rid==1 and 43<=i<=47 else 0)))
                        db.execute("INSERT INTO daily VALUES (?,?,?,?,?,?)",(rid,day,kind,count,max(1,count//3),day))
                    downloads.store(db,rid,day,[{"draft":False,"published_at":day,"tag_name":"v1.0","assets":[{"id":rid,"name":name+".zip","download_count":(i+1)*rid}]}])
                for offset in (17,42):
                    day=(today-dt.timedelta(days=60-offset)).isoformat()
                    db.execute("INSERT INTO releases VALUES (?,?,?,?,?)",(rid,rid*100+offset,day,"v1."+str(offset),0))
        import gui
        gui.launch(demo=True)
