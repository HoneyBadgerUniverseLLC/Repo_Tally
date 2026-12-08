"""Tk desktop interface. All charts read the local database."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
import traffic as t
import activity as a
import analysis_tools as insights
import integrations as hb
import downloads

def launch(demo=False):
    root=tk.Tk()
    root.title("Repo_Tally • " + ("Synthetic demo" if demo else t.OWNER))
    root.geometry("1120x780")
    root.minsize(900,650)
    root.configure(padx=18,pady=14)
    style=ttk.Style(root)
    style.configure("Treeview",rowheight=26)
    style.configure("Heading.TLabel",font=("Helvetica",22,"bold"))
    style.configure("Metric.TLabel",font=("Helvetica",16,"bold"))
    toolbar=ttk.Frame(root); toolbar.pack(fill="x")
    ttk.Label(toolbar,text="Repo_Tally",style="Heading.TLabel").pack(side="left")
    ttk.Label(toolbar,text="Synthetic demo" if demo else t.OWNER).pack(side="left",padx=12)
    period=tk.StringVar(value="14")
    ttk.Label(toolbar,text="Days (UTC):").pack(side="left",padx=(25,4))
    cb=ttk.Combobox(toolbar,textvariable=period,values=("7","14","30","90","365"),width=5,state="readonly")
    cb.pack(side="left")
    status=tk.StringVar(value="Opening archive…")
    metric=tk.StringVar(value="")
    selection=tk.StringVar(value="Select a repository")
    buttons=ttk.Frame(toolbar); buttons.pack(side="right")
    proc=None
    def sync():
        nonlocal proc
        if proc and proc.poll() is None: return
        log=open(t.ROOT/"manual.log","a")
        proc=subprocess.Popen([sys.executable,str(Path(t.__file__).parent/"app.py"),"collect","--account",t.OWNER],stdout=log,stderr=log)
        log.close()
        status.set("Collecting traffic…")
        refresh_button.configure(state="disabled")
    def export():
        f=filedialog.asksaveasfilename(defaultextension=".csv",initialfile="Repo_Tally.csv",filetypes=[("CSV","*.csv")])
        if f:
            try: t.export_csv(f); messagebox.showinfo("Export","Archive exported.")
            except Exception as exc: messagebox.showerror("Export",str(exc))
    def export_activity():
        import csv
        import zipfile
        import io
        f=filedialog.asksaveasfilename(defaultextension=".zip",initialfile="Repo_Tally_Archive.zip",filetypes=[("ZIP archive","*.zip")])
        if not f: return
        try:
            with t.connect() as db, zipfile.ZipFile(f,"w",zipfile.ZIP_DEFLATED) as z:
                a.schema(db)
                for table in ("repos","inventory","traffic_status","daily","windows","health","commits","releases","events","activity_coverage","asset_counts","asset_coverage","runs","failures"):
                    cursor=db.execute(f"SELECT * FROM {table}")
                    out=io.StringIO()
                    writer=csv.writer(out)
                    writer.writerow([col[0] for col in cursor.description])
                    writer.writerows(cursor)
                    z.writestr(table+".csv",out.getvalue())
            messagebox.showinfo("Export","Complete archive exported. May contain private repository names.")
        except Exception as exc: messagebox.showerror("Export",str(exc))
    def switch_account():
        if proc and proc.poll() is None:
            messagebox.showinfo("Collection running","Wait for the current collection to finish before switching profiles.")
            return
        root.destroy()
        subprocess.Popen([sys.executable,str(Path(t.__file__).parent/"app.py"),"setup"])
    def hb_export(kind):
        suffix={"continuum":".jsonl","sentinel":".txt","link":".json"}[kind]
        dest=filedialog.asksaveasfilename(defaultextension=suffix,initialfile="Repo_Tally_"+kind+suffix)
        if not dest: return
        try:
            hb.export(dest,kind)
            messagebox.showinfo("Export complete","Public repository metadata exported locally. Private repositories excluded.")
        except Exception as exc: messagebox.showerror("Integration",str(exc))
    def continuum_import():
        source=filedialog.askopenfilename(filetypes=[("JSONL","*.jsonl")])
        if not source: return
        checkout=filedialog.askdirectory(title="Select HB Continuum checkout")
        if not checkout: return
        archive=filedialog.askdirectory(title="Select target Continuum archive")
        if not archive: return
        try:
            preview=hb.continuum(source,checkout,archive)
            if messagebox.askyesno("Continuum import preview",preview[-1800:]+"\n\nApply this import to the chosen archive?"):
                messagebox.showinfo("Import result",hb.continuum(source,checkout,archive,True)[-1800:])
        except Exception as exc: messagebox.showerror("Continuum",str(exc))
    refresh_button=ttk.Button(buttons,text="Collect now",command=sync); refresh_button.pack(side="left",padx=4)
    more=ttk.Menubutton(buttons,text="Options")
    menu=tk.Menu(more,tearoff=False); more.configure(menu=menu); more.pack(side="left")
    menu.add_command(label="Switch account",command=switch_account)
    menu.add_separator()
    menu.add_command(label="Export traffic CSV",command=export)
    menu.add_command(label="Export complete archive",command=export_activity)
    hbmenu=tk.Menu(menu,tearoff=False); menu.add_cascade(label="Honey Badger Universe",menu=hbmenu)
    hbmenu.add_command(label="Export for HB Continuum",command=lambda:hb_export("continuum"))
    hbmenu.add_command(label="Preview / import into Continuum",command=continuum_import)
    hbmenu.add_command(label="Export Sentinel headline digest",command=lambda:hb_export("sentinel"))
    hbmenu.add_command(label="Export local interchange manifest",command=lambda:hb_export("link"))
    if demo:
        refresh_button.configure(state="disabled")
        menu.entryconfigure("Honey Badger Universe",state="disabled")
        menu.entryconfigure("Export traffic CSV",state="disabled")
        menu.entryconfigure("Export complete archive",state="disabled")
    searchbar=ttk.Frame(root); searchbar.pack(fill="x",pady=(8,0))
    ttk.Label(searchbar,text="Find repository:").pack(side="left")
    search=tk.StringVar()
    ttk.Entry(searchbar,textvariable=search,width=30).pack(side="left",padx=6)
    owner=tk.StringVar(value="All owners")
    ttk.Label(searchbar,text="Owner:").pack(side="left",padx=(10,3))
    owner_picker=ttk.Combobox(searchbar,textvariable=owner,state="readonly",width=24)
    owner_picker.pack(side="left")
    visibility=tk.StringVar(value="All")
    ttk.Combobox(searchbar,textvariable=visibility,values=("All","Public","Private"),state="readonly",width=8).pack(side="left",padx=5)
    history=tk.BooleanVar(value=False)
    ttk.Checkbutton(searchbar,text="Include historical",variable=history).pack(side="left")
    ttk.Button(searchbar,text="Reset",command=lambda:(owner.set("All owners"),visibility.set("All"),history.set(False),search.set(""),tree.selection_remove(*tree.selection()),refresh())).pack(side="right")
    ttk.Label(root,textvariable=metric,style="Metric.TLabel").pack(anchor="w",pady=(12,2))
    ttk.Label(root,text="Reported counts only; missing traffic is unavailable, not zero. Daily unique counts are sums, not distinct people.").pack(anchor="w")
    area=ttk.Panedwindow(root,orient="vertical"); area.pack(fill="both",expand=True,pady=10)
    upper=ttk.Frame(area); area.add(upper,weight=3)
    cols=("name","clones","clone_uniques","views","view_uniques","coverage","traffic_state","stars","forks")
    tree=ttk.Treeview(upper,columns=cols,show="headings",selectmode="browse")
    sort_key="clones"; sort_reverse=True
    def resort(key):
        nonlocal sort_key,sort_reverse
        sort_reverse=not sort_reverse if key==sort_key else key!="name"
        sort_key=key; refresh()
    for key,label,width in zip(cols,("Repository","Clones","Σ unique clones","Views","Σ unique views","Days C/V","Traffic","Stars","Forks"),(300,75,100,75,100,65,110,55,55)):
        tree.heading(key,text=label,command=lambda k=key:resort(k))
        tree.column(key,width=width,minwidth=55,anchor="w" if key in ("name","traffic_state") else "e")
    bar=ttk.Scrollbar(upper,command=tree.yview); tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left",fill="both",expand=True); bar.pack(side="right",fill="y")
    lower=ttk.Frame(area); area.add(lower,weight=2)
    ttk.Label(lower,textvariable=selection,style="Metric.TLabel").pack(anchor="w")
    notebook=ttk.Notebook(lower); notebook.pack(fill="both",expand=True)
    graph=ttk.Frame(notebook); notebook.add(graph,text="Daily trends")
    chart_choice=tk.StringVar(value="Traffic: clones and views")
    selector=ttk.Frame(graph); selector.pack(fill="x",pady=4)
    ttk.Label(selector,text="Chart:").pack(side="left")
    chart_names=["Traffic: clones and views"]+list(a.METRICS.values())
    chart_picker=ttk.Combobox(selector,textvariable=chart_choice,values=chart_names,state="readonly",width=48)
    chart_picker.pack(side="left",padx=6)
    chart_note=tk.StringVar()
    ttk.Label(selector,textvariable=chart_note).pack(side="left",padx=8)
    canvas=tk.Canvas(graph,height=225,background="#faf9f6",highlightthickness=0); canvas.pack(fill="both",expand=True)
    details={}
    for k,label in (("referrers","Referrers (14-day window)"),("paths","Popular pages (14-day window)"),("portfolio","Portfolio"),("insights","Analysis"),("downloads","Downloads"),("errors","Collection log")):
        pane=ttk.Frame(notebook); notebook.add(pane,text=label)
        text=tk.Text(pane,wrap="word",height=8,font=("Menlo",11))
        sb=ttk.Scrollbar(pane,command=text.yview); text.configure(yscrollcommand=sb.set)
        text.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y"); details[k]=text
    ttk.Label(root,textvariable=status).pack(anchor="w")
    def write(widget,content):
        widget.configure(state="normal"); widget.delete("1.0","end"); widget.insert("1.0",content); widget.configure(state="disabled")
    def scope():
        pick=tree.selection()
        return int(pick[0]) if pick else tuple(int(i) for i in tree.get_children())
    def draw():
        canvas.delete("all")
        w=max(canvas.winfo_width(),400); h=max(canvas.winfo_height(),150)
        s,e=t.bounds(int(period.get())); days=int(period.get())
        rid=scope()
        with t.connect() as db:
            query="SELECT day,kind,SUM(count) n FROM daily WHERE day BETWEEN ? AND ?"
            args=[s,e]
            query+=t.repo_filter("repo",rid)
            rows=db.execute(query+" GROUP BY day,kind",args).fetchall()
        chart=chart_choice.get()
        if chart!="Traffic: clones and views":
            key=next(k for k,v in a.METRICS.items() if v==chart)
            with t.connect() as db: vals=a.series(db,key,s,e,rid)
            rows=[{"day":day,"kind":key,"n":n} for day,n in vals.items()]
            tracks=[(key,"#2d647b")]
            if key=="downloads":
                chart_note.set("Matched assets; adjacent snapshots only.")
            elif key in ("pushes","issues","pulls"):
                chart_note.set("Observed events only; gaps are unknown.")
            elif key in ("commits","releases"):
                chart_note.set("Archived records; coverage may vary.")
            else: chart_note.set("Daily snapshots; no invented history.")
        else:
            tracks=[("clones","#2d647b"),("views","#b77434")]
            chart_note.set("Reported counts; coverage may vary.")
        if not rows:
            canvas.create_text(w/2,h/2,text="No traffic available for this selection",fill="#6b7280"); return
        data={(r["day"],r["kind"]):r["n"] for r in rows}
        dates=[(dt.date.fromisoformat(s)+dt.timedelta(days=i)).isoformat() for i in range(days)]
        high=max(1,max(data.values())); x0,y0=57,26; x1,y1=w-20,h-33
        for i in range(5):
            y=y1-(y1-y0)*i/4
            canvas.create_line(x0,y,x1,y,fill="#e1e0dc")
            canvas.create_text(x0-7,y,text=f"{high*i/4:,.0f}",anchor="e",fill="#4b5563")
        for j,(kind,color) in enumerate(tracks):
            canvas.create_text(x0+10+j*115,12,text=(kind.title() if chart=="Traffic: clones and views" else chart),fill=color,anchor="w")
            previous=None
            for i,date in enumerate(dates):
                val=data.get((date,kind))
                if val is None: previous=None; continue
                x=x0+(x1-x0)*i/max(1,days-1); y=y1-(y1-y0)*val/high
                if previous: canvas.create_line(*previous,x,y,fill=color,width=2)
                if days<=30 or previous is None: canvas.create_oval(x-2,y-2,x+2,y+2,fill=color,outline="")
                previous=(x,y)
        for i in sorted(set([0,days//2,days-1])):
            x=x0+(x1-x0)*i/max(1,days-1)
            canvas.create_text(x,y1+14,text=dates[i][5:],fill="#4b5563")
    def detail(event=None):
        pick=tree.selection()
        selection.set(tree.item(pick[0],"values")[0] if pick else owner.get()+" — filtered portfolio")
        with t.connect() as db:
            for kind in ("referrers","paths"):
                if not pick: content="Select a repository to see its most recent GitHub window."
                else:
                    row=db.execute("SELECT day,payload FROM windows WHERE repo=? AND kind=? ORDER BY day DESC LIMIT 1",(int(pick[0]),kind)).fetchone()
                    if not row: content="No window available."
                    else:
                        content=f"Snapshot: {row['day']} UTC (rolling 14 days)\n\n"
                        content+="\n".join(f"{x.get('count',0):>7,} views   {x.get('uniques',0):>7,} unique   {x.get('referrer') or x.get('path','')}" for x in json.loads(row["payload"])) or "No entries reported."
                write(details[kind],content)
        picked=tree.selection()
        rid=scope()
        with t.connect() as db:
            a.schema(db)
            assets=downloads.latest(db,rid)
        lines_download=["Latest observed cumulative release asset counters","Not unique users or installations. Source archives are not counted.",""]
        for r in assets[:100]:
            lines_download.append(f"{r['count']:>9,}  {r['repo']} / {r['release_tag']} / {r['name']}  ({r['day']})")
        if not assets: lines_download.append("No release assets recorded. Collect statistics first.")
        write(details["downloads"],"\n".join(lines_download))
        report=insights.report(7,rid)
        lines=["Last 7 completed UTC days vs preceding 7 days","Comparable changes require all 14 daily buckets.",""]
        def change(v):
            if v["change"] is None: return "insufficient history"
            pct=f" ({v['percent']:+.1f}%)" if v["percent"] is not None else ""
            return f"{v['prior']:,} → {v['recent']:,}; {v['change']:+,}"+pct
        report.sort(key=lambda r:r["clones"]["change"] if r["clones"]["change"] is not None else float("-inf"),reverse=True)
        for r in report:
            lines.extend([r["name"],"  Clones: "+change(r["clones"]),"  Views:  "+change(r["views"]),f"  Observed releases: {r['releases']} | Open work: {r['open_work']}",""])
        if isinstance(rid,int):
            lines.extend(["Release context — 7 days before vs 7 days after (release day excluded)","Association only; not evidence of causation.",""])
            for r in insights.release_context(rid):
                lines.append(f"{r['tag']} ({r['day']}): clones {r['clones'] or 'insufficient history'}; views {r['views'] or 'insufficient history'}")
        write(details["insights"],"\n".join(lines))
        draw()
    def refresh():
        picked=tree.selection()
        with t.connect() as db:
            rows=t.summary(db,int(period.get()))
            owners=sorted({r["owner"] for r in rows},key=str.casefold)
            owner_picker.configure(values=("All owners",*owners))
            rows=[r for r in rows if (r["accessible"] or history.get())
                  and (owner.get()=="All owners" or owner.get()==r["owner"])
                  and (visibility.get()=="All" or bool(r["private"])==(visibility.get()=="Private"))
                  and search.get().strip().casefold() in r["name"].casefold()]
            ids=tuple(r["id"] for r in rows)
            inventory=db.execute("SELECT MAX(checked) FROM inventory").fetchone()[0]
            def traffic_state(r):
                if not r["accessible"]: return "Historical"
                states=(r["clone_status"],r["view_status"])
                if states==("reported","reported"): return "Reported"
                if states==("unavailable","unavailable"): return "Unavailable"
                if "unavailable" in states: return "Partial"
                return "Not checked" if states==(None,None) else "Partial"
            rows=[dict(r,traffic_state=traffic_state(r)) for r in rows]
            run=db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
            a.schema(db)
            recent=db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 2").fetchall()
            failures=db.execute("SELECT repo,endpoint,message FROM failures WHERE run IN (SELECT id FROM runs ORDER BY id DESC LIMIT 2) ORDER BY rowid").fetchall()
            snapshots=db.execute("SELECT DISTINCT day FROM health WHERE 1=1"+t.repo_filter("repo",ids)+" ORDER BY day DESC LIMIT 2").fetchall()
            portfolio=[]
            if snapshots:
                latest=snapshots[0]["day"]
                portfolio.append("Latest repository snapshot: "+latest+" UTC")
                for r in db.execute("SELECT COALESCE(language,'Unspecified') language,COUNT(*) n FROM health WHERE day=?"+t.repo_filter("repo",ids)+" GROUP BY language ORDER BY n DESC,language",(latest,)):
                    portfolio.append(f"{r['language']:22} {r['n']:>4} repositories")
                portfolio.append("")
                for r in db.execute("SELECT SUM(stars) stars,SUM(forks) forks,SUM(watchers) watchers,SUM(open_work) open_work,SUM(size_kb) size, SUM(archived) archived,SUM(private) private FROM health WHERE day=?"+t.repo_filter("repo",ids),(latest,)):
                    for k in r.keys(): portfolio.append(f"{k.replace('_',' ').title():22} {r[k]:,}" if r[k] is not None else k+": unavailable")
                if len(snapshots)>1:
                    portfolio.append("\nChanges since previous snapshot (same repositories only):")
                    previous=snapshots[1]["day"]
                    for r in db.execute("SELECT r.full_name AS name,h.stars-p.stars stars,h.forks-p.forks forks FROM health h JOIN health p ON p.repo=h.repo JOIN repos r ON r.id=h.repo WHERE h.day=? AND p.day=? AND (h.stars<>p.stars OR h.forks<>p.forks)"+t.repo_filter("h.repo",ids)+" ORDER BY ABS(h.stars-p.stars)+ABS(h.forks-p.forks) DESC",(latest,previous)):
                        portfolio.append(f"{r['name']:35} stars {r['stars']:+d}   forks {r['forks']:+d}")
            write(details["portfolio"],"\n".join(portfolio) or "No activity snapshot yet.")
        def key(r):
            if sort_key in ("name","traffic_state"): return r[sort_key].lower()
            if sort_key=="coverage": return r["clone_days"]+r["view_days"]
            return r[sort_key] if r[sort_key] is not None else -1
        rows=sorted(rows,key=key,reverse=sort_reverse)
        tree.delete(*tree.get_children())
        fmt=lambda x: "—" if x is None else f"{x:,}"
        for r in rows:
            tree.insert("","end",iid=str(r["id"]),values=(r["name"],fmt(r["clones"]),fmt(r["clone_uniques"]),fmt(r["views"]),fmt(r["view_uniques"]),f"{r['clone_days']}/{r['view_days']}",r["traffic_state"],fmt(r["stars"]),fmt(r["forks"])))
        if picked and tree.exists(picked[0]): tree.selection_set(picked[0])
        totals=lambda k: fmt(sum(r[k] for r in rows if r[k] is not None)) if any(r[k] is not None for r in rows) else "—"
        metric.set(f"{len(rows)} repositories  •  {totals('clones')} reported clones  •  {totals('views')} reported views")
        metric_coverage=f" | Inventory: {inventory[:16]} UTC" if inventory else ""
        if run:
            status.set("  |  ".join(f"{r['started'][:16]} UTC: {r['note']} ({r['errors']} errors)" for r in recent)+metric_coverage)
            write(details["errors"],"\n".join(f"{r['repo']} / {r['endpoint']}: {r['message']}" for r in failures) or "No errors recorded in latest run.")
        else: status.set("Synthetic example data — no network connection." if demo else "No collection yet. Choose Collect now."+metric_coverage)
        detail()
    def tick():
        if not demo and (proc is None or proc.poll() is not None): refresh_button.configure(state="normal")
        refresh()
        root.after(15000,tick)
    chart_picker.bind("<<ComboboxSelected>>",lambda e:draw())
    for var in (search,owner,visibility,history): var.trace_add("write",lambda *_:refresh())
    cb.bind("<<ComboboxSelected>>",lambda e:refresh())
    tree.bind("<<TreeviewSelect>>",detail)
    canvas.bind("<Configure>",lambda e:draw())
    refresh()
    root.after(15000,tick)
    root.mainloop()
