"""Verify launcher and scheduler configuration without installing on the host."""
from pathlib import Path
import os
import plistlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import install_macos

class InstallMacOSTests(unittest.TestCase):
    def test_daily_launcher_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            with patch.object(install_macos.sys, "platform", "darwin"), patch.object(sys, "argv", ["install_macos.py", "--daily", "--hour", "8", "--minute", "15"]), patch.object(install_macos.Path, "home", return_value=home), patch.object(install_macos.os, "getuid", return_value=501, create=True), patch.object(install_macos.app, "settings", return_value={"account":"example"}), patch.object(install_macos.app, "configure"), patch.object(install_macos.app.traffic, "verify_account"), patch.object(install_macos.app.traffic, "ROOT", home/"data"), patch.object(install_macos.subprocess, "run") as run:
                install_macos.main()
            bundle = home/"Applications/Repo_Tally.app"
            info = plistlib.loads((bundle/"Contents/Info.plist").read_bytes())
            self.assertEqual(info["CFBundleShortVersionString"], "0.1.0")
            launcher = bundle/"Contents/MacOS/Repo_Tally"
            self.assertTrue(launcher.is_file())
            if os.name == "posix":
                self.assertTrue(launcher.stat().st_mode & 0o111)
            agent = home/"Library/LaunchAgents/org.honeybadgeruniverse.repo-tally.plist"
            data = plistlib.loads(agent.read_bytes())
            self.assertEqual(data["StartCalendarInterval"], {"Hour":8,"Minute":15})
            self.assertEqual(data["ProgramArguments"][-3:], ["collect","--account","example"])
            self.assertEqual(run.call_args.args[0], ["launchctl","bootstrap","gui/501",str(agent)])

if __name__ == "__main__":
    unittest.main()
