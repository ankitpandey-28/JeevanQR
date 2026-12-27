"""Copy the TEST settings from backend/.env to the Vercel previews of the branch neon-setup.

Sign in first: vercel login. Then: python scripts/set-preview-variables.py
Never touches Production, never prints a value, and never sends TOKEN_SECRET.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT, BRANCH, TEST_BRANCH_ID = "jeevan-qr-5tb1", "neon-setup", "br-shiny-fog-bslni5ya"
DATABASE = ["DATABASE_URL", "DATABASE_URL_UNPOOLED"]
CLOUDINARY = ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"]


def main() -> int:
    values = dict(re.findall(r'^(\w+)="?([^"\r\n]*)"?\s*$', (ROOT / "backend/.env").read_text(encoding="utf-8"), re.M))
    if values.get("NEON_BRANCH_ID") != TEST_BRANCH_ID or not all(values.get(n) for n in DATABASE):
        print("STOPPED: backend/.env is not on the Neon test branch. Nothing was sent.")
        return 1
    names = DATABASE + (CLOUDINARY if all(values.get(n) for n in CLOUDINARY) else [])
    vercel = shutil.which("vercel")
    if not vercel:
        print("STOPPED: the Vercel command line is not installed.")
        return 1

    def run(*arguments, value=None) -> bool:
        done = subprocess.run([vercel, *arguments], cwd=ROOT, input=value, text=True, encoding="utf-8", capture_output=True)
        return done.returncode == 0

    if not run("whoami", value=""):
        print("STOPPED: not signed in. Run: vercel login")
        return 1
    if not run("link", "--project", PROJECT, "--yes", value=""):
        print(f"STOPPED: this Vercel account cannot open the project {PROJECT}.")
        return 1
    failed = 0
    for name in names:
        ok = run("env", "add", name, "preview", BRANCH, "--sensitive", "--force", value=values[name])
        failed += not ok
        print("set   " if ok else "FAILED", name)
    if len(names) == len(DATABASE):
        print("Cloudinary: not in backend/.env, so protected photos stay off.")
    print("A new preview deployment is needed before they work.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
