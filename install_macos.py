"""Install the app launcher and optionally a daily LaunchAgent."""
import argparse
from pathlib import Path
import plistlib
import subprocess
import sys
import os
import shlex
import app

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--daily",action="store_true",help="Enable daily collection for the configured account")
    p.add_argument("--hour",type=int,default=7,choices=range(24))
    p.add_argument("--minute",type=int,default=0,choices=range(60))
    p.add_argument("--disable-daily",action="store_true")
    a=p.parse_args()
    if sys.platform!="darwin": p.error("macOS only")
    project=Path(__file__).resolve().parent
    home=Path.home()
    bundle=home/"Applications/Repo_Tally.app"
    exe=bundle/"Contents/MacOS/Repo_Tally"
    exe.parent.mkdir(parents=True,exist_ok=True)
    exe.write_text("#!/bin/sh\nexport PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin\nexec "+shlex.quote(sys.executable)+" "+shlex.quote(str(project/"app.py"))+" gui\n")
    exe.chmod(0o755)
    with (bundle/"Contents/Info.plist").open("wb") as f:
        plistlib.dump({"CFBundleName":"Repo_Tally","CFBundleDisplayName":"Repo_Tally","CFBundleIdentifier":"org.honeybadgeruniverse.repo-tally","CFBundleExecutable":"Repo_Tally","CFBundlePackageType":"APPL","CFBundleVersion":"0.1.0","CFBundleShortVersionString":"0.1.0","NSHighResolutionCapable":True},f)
    label="org.honeybadgeruniverse.repo-tally"
    agent=home/"Library/LaunchAgents"/(label+".plist")
    domain="gui/"+str(os.getuid())
    if a.disable_daily:
        subprocess.run(["launchctl","bootout",domain+"/"+label],capture_output=True)
        agent.unlink(missing_ok=True)
    if a.daily:
        name=app.settings().get("account")
        if not name: p.error("Open Repo_Tally and verify your account first")
        app.configure(name)
        app.traffic.verify_account(name)
        data=app.traffic.ROOT; data.mkdir(parents=True,exist_ok=True,mode=0o700)
        agent.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(["launchctl","bootout",domain+"/"+label],capture_output=True)
        with agent.open("wb") as f:
            plistlib.dump({"Label":label,"ProgramArguments":[sys.executable,str(project/"app.py"),"collect","--account",name],"StartCalendarInterval":{"Hour":a.hour,"Minute":a.minute},"EnvironmentVariables":{"PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},"StandardOutPath":str(data/"daily.log"),"StandardErrorPath":str(data/"daily-error.log")},f)
        subprocess.run(["launchctl","bootstrap",domain,str(agent)],check=True)
        print(f"Daily collection configured for {name} at {a.hour:02d}:{a.minute:02d}. Reconfigure after switching accounts.")
    print(bundle)
if __name__=="__main__": main()
