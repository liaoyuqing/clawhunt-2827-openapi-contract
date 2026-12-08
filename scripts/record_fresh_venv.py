"""Record the from-scratch install: fresh venv + requirements-dev.txt + pytest."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "evidence" / "logs"
VENV = ROOT.parent / "2827-venv"
BACKSLASH = chr(92)
NL = chr(10)


def sanitize(text: str) -> str:
    text = text.replace(str(VENV), "<venv>")
    text = text.replace(str(ROOT) + os.sep, "")
    text = text.replace(str(ROOT), ".")
    drive = "[A-Za-z]:" + re.escape(BACKSLASH) + r"[^\s" + BACKSLASH + r"n]*"
    return re.sub(drive, "<path>", text)


def main() -> int:
    if VENV.exists():
        shutil.rmtree(VENV)
    created = subprocess.run([sys.executable, "-m", "venv", str(VENV)],
                             capture_output=True, text=True, encoding="utf-8")
    if created.returncode != 0:
        print("venv creation failed", created.stderr)
        return 1
    py = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    parts = ["$ python -m venv <venv>   # empty environment, no inherited site-packages",
             "$ <venv>/python -m pip install -r requirements-dev.txt", ""]
    install = subprocess.run([str(py), "-m", "pip", "install", "-r",
                              str(ROOT / "requirements-dev.txt")],
                             capture_output=True, text=True, encoding="utf-8", env=env)
    keep = [ln for ln in (install.stdout or "").splitlines()
            if ln.startswith("Successfully installed") or "Collecting httpx" in ln]
    parts += sanitize(NL.join(keep)).splitlines()
    parts += ["PIP EXIT=" + str(install.returncode), ""]
    parts += ["$ <venv>/python -m pytest -q"]
    env["OASDIFF_BIN"] = os.environ.get("OASDIFF_BIN", "")
    test = subprocess.run([str(py), "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", env=env)
    tail = [ln for ln in sanitize(test.stdout or "").splitlines() if ln.strip()][-1:]
    parts += tail + ["PYTEST EXIT=" + str(test.returncode)]
    (LOGS / "fresh-venv.txt").write_text(NL.join(parts) + NL, encoding="utf-8")
    print("wrote evidence/logs/fresh-venv.txt")
    print(NL.join(parts))
    return 0 if (install.returncode == 0 and test.returncode == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
