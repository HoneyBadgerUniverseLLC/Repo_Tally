"""Repo_Tally: local GitHub analytics."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import traffic
import activity

def base_dir():
    if sys.platform=="darwin":
        return Path.home()/"Library/Application Support/Repo_Tally"
    if os.name=="nt":
        return Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"Repo_Tally"
    return Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"Repo_Tally"

def valid(name):
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?",name):
        raise ValueError("Enter a valid GitHub username.")
    return name

def settings():
    try: return json.loads((base_dir()/"settings.json").read_text())
    except FileNotFoundError: return {}

def save(name):
    base=base_dir()
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp=tempfile.mkstemp(dir=base)
    with os.fdopen(fd,"w") as f: json.dump({"account":name},f)
    os.replace(tmp,base/"settings.json")

def configure(name):
    name=valid(name)
    traffic.configure(name,base_dir()/"accounts"/name.lower())

def setup():
    import tkinter as tk
    from tkinter import ttk,messagebox
    import threading
    root=tk.Tk(); root.title("Repo_Tally — Account setup")
    root.geometry("650x470"); root.minsize(550,450)
    frame=ttk.Frame(root,padding=25); frame.pack(fill="both",expand=True)
    ttk.Label(frame,text="Repo_Tally",font=("Helvetica",26,"bold")).pack(anchor="w")
    ttk.Label(frame,text="Your GitHub activity, kept locally.",font=("Helvetica",14)).pack(anchor="w",pady=(0,18))
    ttk.Label(frame,text="GitHub username").pack(anchor="w")
    name=tk.StringVar(value=settings().get("account",""))
    entry=ttk.Entry(frame,textvariable=name,width=42); entry.pack(anchor="w",pady=(4,10))
    ttk.Label(frame,text="Sign in using GitHub CLI (gh). For repository traffic, you need sufficient repository permissions. Repo_Tally never asks for or stores a token.",wraplength=570).pack(anchor="w",pady=5)
    ttk.Label(frame,text="In a terminal:  gh auth login   |   gh auth switch",wraplength=570).pack(anchor="w",pady=4)
    status=tk.StringVar(value=""); ttk.Label(frame,textvariable=status,wraplength=570).pack(anchor="w",pady=10)
    result=[]
    def check(use_active=False):
        try:
            entered="" if use_active else valid(name.get().strip())
        except ValueError as exc: status.set(str(exc)); return
        go.configure(state="disabled"); detect.configure(state="disabled")
        status.set("Checking GitHub CLI credentials…")
        def task():
            try:
                actual=traffic.api("/user")["login"]
                if entered and entered.casefold()!=actual.casefold():
                    raise RuntimeError(f"Currently signed in as {actual}. Switch to {entered} with gh auth switch.")
                result.append(actual)
            except Exception as exc: result.append(exc)
        worker=threading.Thread(target=task,daemon=True); worker.start()
        def poll():
            if worker.is_alive(): root.after(100,poll); return
            item=result.pop()
            if isinstance(item,Exception):
                status.set(str(item)); go.configure(state="normal"); detect.configure(state="normal"); return
            save(item); configure(item); root.destroy()
            from gui import launch
            launch()
        root.after(100,poll)
    actions=ttk.Frame(frame); actions.pack(anchor="w",pady=6)
    go=ttk.Button(actions,text="Verify and open",command=check); go.pack(side="left",padx=(0,8))
    detect=ttk.Button(actions,text="Use current gh account",command=lambda:check(True)); detect.pack(side="left")
    def explore():
        root.destroy()
        import demo
        demo.launch()
    ttk.Button(frame,text="Explore demo — no GitHub account needed",command=explore).pack(anchor="w",pady=8)
    entry.focus_set(); root.mainloop()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",nargs="?",default="gui",choices=["gui","setup","discover","collect","status","export","demo"])
    parser.add_argument("--version",action="version",version="Repo Tally 0.1.0")
    parser.add_argument("--account")
    parser.add_argument("--output")
    args=parser.parse_args()
    if args.action=="demo":
        import demo
        demo.launch(); return 0
    name=args.account or settings().get("account")
    if args.action=="setup" or (args.action=="gui" and not name):
        setup(); return 0
    if not name: parser.error("Run setup or specify --account USERNAME")
    configure(name)
    if args.action=="gui":
        from gui import launch
        launch()
    elif args.action=="discover":
        repos=traffic.discover()
        from collections import Counter
        print(json.dumps(dict(Counter(r["owner"]["login"] for r in repos)),indent=2))
    elif args.action=="collect":
        traffic.verify_account(name)
        first=traffic.collect()
        second=activity.collect()
        return int(bool(first or second))
    elif args.action=="status":
        with traffic.connect() as db:
            print(json.dumps([dict(r) for r in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 5")],indent=2))
    elif args.action=="export":
        traffic.export_csv(args.output or str(Path.cwd()/"Repo_Tally.csv"))
    return 0

if __name__=="__main__":
    sys.exit(main())
