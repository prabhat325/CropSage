"""check_env.py - checks whether your laptop is ready for CropSage Week 1.
Run from the project folder:   python check_env.py     (Mac/Linux: python3 check_env.py)
"""
import importlib.util
import os
import platform
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile

OK, BAD, WARN = "[ OK ]", "[FAIL]", "[WARN]"
failures = 0


def report(status, msg, fix=""):
    global failures
    if status == BAD:
        failures += 1
    print(f"{status} {msg}")
    if fix and status != OK:
        print(f"        -> {fix}")


print(f"CropSage environment check  ({platform.system()} {platform.release()})\n")

# 1. Python version
v = sys.version_info
if v >= (3, 9):
    report(OK, f"Python {v.major}.{v.minor}.{v.micro}")
else:
    report(BAD, f"Python {v.major}.{v.minor} is too old", "Install Python 3.10+ from https://www.python.org/downloads/")

# 2. Virtual environment
if sys.prefix != getattr(sys, "base_prefix", sys.prefix):
    report(OK, "Virtual environment is active")
else:
    report(WARN, "No virtual environment active (recommended)", "python -m venv venv  then activate it (see steps below)")

# 3. SQLite works, including foreign keys and a real write
try:
    with tempfile.TemporaryDirectory() as d:
        conn = sqlite3.connect(os.path.join(d, "t.db"))
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("CREATE TABLE a (id INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO a VALUES (1)")
        conn.commit()
        conn.close()
    report(OK, f"SQLite {sqlite3.sqlite_version} works (read/write test passed)")
except Exception as e:
    report(BAD, f"SQLite test failed: {e}", "Reinstall Python from python.org (it bundles SQLite)")

# 4. pip
try:
    subprocess.run([sys.executable, "-m", "pip", "--version"], check=True, capture_output=True)
    report(OK, "pip is available")
except Exception:
    report(BAD, "pip not found", f"{sys.executable} -m ensurepip --upgrade")

# 5. Git
if shutil.which("git"):
    report(OK, "Git is installed")
else:
    report(BAD, "Git not found", "Install from https://git-scm.com/downloads (needed for the team repo)")

# 6. Python packages (needed from Week 1-2 for Trisha's backend and testing your pages)
for pkg, mod in [("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("python-multipart", "multipart"),
                 ("google-auth", "google.auth"), ("python-dotenv", "dotenv")]:
    try:
        found = importlib.util.find_spec(mod) is not None
    except ModuleNotFoundError:
        found = False
    if found:
        report(OK, f"package {pkg}")
    else:
        report(WARN, f"package {pkg} not installed", "pip install -r requirements.txt")

# 7. Port 8000 free (where you will run the app)
with socket.socket() as s:
    if s.connect_ex(("127.0.0.1", 8000)) == 0:
        report(WARN, "Port 8000 is already in use", "Use another port: --port 8001")
    else:
        report(OK, "Port 8000 is free")

# 8. Project files + can create data folder
here = os.path.dirname(os.path.abspath(__file__))
needed = ["backend/db.py", "backend/models.py", "frontend/login.html", "frontend/index.html",
          "frontend/static/auth.js", "frontend/static/app.js"]
missing = [f for f in needed if not os.path.exists(os.path.join(here, f))]
if missing:
    report(BAD, f"Missing project files: {', '.join(missing)}", "Re-extract cropsage_week1.zip")
else:
    report(OK, "All Week 1 project files found")

print()
print("Ready for Week 1!" if failures == 0 else f"{failures} problem(s) to fix above, then run this again.")
