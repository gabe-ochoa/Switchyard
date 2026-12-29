#!/usr/bin/python3
"""Install a reviewed revision as the current user's LaunchAgent. Never changes Serve."""

import argparse
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

src = Path(__file__).resolve().parent
home = Path.home()
root = home / ".local/share/switchyard"
name = "com.gabeochoa.switchyard"
plist = home / "Library/LaunchAgents" / (name + ".plist")
domain = f"gui/{os.getuid()}"
parser = argparse.ArgumentParser()
parser.add_argument("--owner", required=True)
parser.add_argument("--authority", required=True)
parser.add_argument("--host", action="append", default=[])
args = parser.parse_args()
if (
    not re.fullmatch(r"[a-z0-9.-]+\.ts\.net:8443", args.authority)
    or not args.owner.strip()
):
    sys.exit("Expected an owner and private MagicDNS name on port 8443.")
os.umask(0o077)
if plist.exists() or plist.is_symlink():
    sys.exit("LaunchAgent already installed. Unload and archive the old plist first.")


def git(*args):
    return subprocess.check_output(["git", "-C", src, *args], text=True).strip()


if git("status", "--porcelain", "--", "*.py", "web"):
    sys.exit("Commit reviewed sources first.")
sha = git("rev-parse", "HEAD")
dest = root / sha
root.mkdir(mode=0o700, exist_ok=True, parents=True)
if root.is_symlink() or root.stat().st_mode & 0o077:
    sys.exit("Expected private directory")
dest.mkdir(mode=0o700)
for file in ("collector.py", "providers.py", "proxy.py", "switchyard.py"):
    shutil.copyfile(src / file, dest / file)
shutil.copytree(src / "web", dest / "web")
(dest / "REVISION").write_text(sha)
cmd = [
    "/usr/bin/python3",
    "-E",
    "-s",
    "-B",
    "-u",
    str(dest / "switchyard.py"),
    "start",
    "--owner",
    args.owner,
    "--authority",
    args.authority,
]
for h in args.host:
    cmd.extend(["--host", h])
with plist.open("xb") as f:
    plistlib.dump(
        {
            "Label": name,
            "ProgramArguments": cmd,
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 15,
            "WorkingDirectory": str(dest),
            "StandardErrorPath": str(root / "error.log"),
            "StandardOutPath": str(root / "service.log"),
        },
        f,
    )
subprocess.run(["/bin/launchctl", "bootstrap", domain, plist], check=True)
print("Started", sha)
