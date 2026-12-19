"""Create an isolated runtime on first start, then work offline."""

import sys, os, subprocess, hashlib, venv
from pathlib import Path

base = Path(__file__).resolve().parent
os.chdir(base)
if sys.version_info[:2] not in [(3, 11), (3, 12), (3, 13)]:
    sys.exit("Use Python 3.12 with Tk support.")
import tkinter

folder = base / ".venv"
python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if not python.exists():
    venv.create(folder, with_pip=True)
stamp = folder / "aegis-build"
fingerprint = hashlib.sha256(Path("requirements.txt").read_bytes()).hexdigest()
if not stamp.exists() or stamp.read_text() != fingerprint:
    subprocess.check_call(
        [str(python), "-m", "pip", "install", "-r", "requirements.txt"]
    )
    stamp.write_text(fingerprint)
sys.exit(subprocess.call([str(python), "app.py"]))
