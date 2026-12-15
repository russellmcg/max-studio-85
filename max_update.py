"""Studio 85 Windows updater. No network in the speech loop or during boot."""
import base64
import contextlib
import hashlib
import io
import json
import msvcrt
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".max-updates"
EDITION = "Full" if (ROOT / "companion/desktop.py").is_file() else "Lite"
BASE = "https://github.com/russellmcg/max-studio-85/releases"
BUILD = 4
KEY = "<RSAKeyValue><Modulus>vYZWCjTytAGGfDsCQ6suFaRGWNZljfuETPIzgvlUdWeP3btQyvUlypW4eSeu4rauRd1D3aEOO36mOlmN86VoOhJqVWMK/ydOqDVE8qik+Ocb/or627oChi/e0uXtSyMbYFCV2eqC1rODkjwE5vC9kK/XZpzZ+1GpHOPtYkz06yNoZqt+zxNMxBJYsv9wtUnADLx8g/Zigg853ysqdKARQnXfWmd1sNYwNw2v/8T/qu85a5gqJaOLInViiNBD3kXN7Wpra3hVmNhzGyxf8XzZ5qpKeT2E3T//HXv99aubBy/UShOnEkaHzde7N4fGftrzAhqDw28OnULM9puQXXbzSx355pjRuMWxrG5iG9EcAzAyuz1AS5CSf3dJPh9Zpff6nx7MKnA6Zr6xrp5gPIoMzDwc/bnOAqcnXWk9wDHhFbV03gXpHKP/7YV5Cp/cnOFKS3UspAbUcatcBooKKOfWX3kLpK/pmeZuX33LInthqlP7T1OLKAgHrlB/P21bPllt</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>"
FILES = frozenset("""brain/__init__.py
brain/body.py
brain/characters.py
brain/computer.py
brain/config.py
brain/dance.py
brain/dashboard.html
brain/decisions.py
brain/diagnostic_bench.py
brain/diagnostic_cold.py
brain/diagnostics.py
brain/drawing.py
brain/ears.py
brain/echo.py
brain/eyes.py
brain/faces.py
brain/focus.py
brain/main.py
brain/mouth.py
brain/movie_quotes.py
brain/pcm_output.py
brain/perception.py
brain/performance.py
brain/personality.py
brain/pictionary.py
brain/presenter.py
brain/request_clock.py
brain/settings.py
brain/thinking.py
brain/tracker.py
brain/turn.py
brain/watch.py
brain/whisper_features.py
companion/__init__.py
companion/articulation.py
companion/desktop.py
companion/engine.py
companion/head_beats.py
companion/pose.py
companion/tv_cabinet.py
companion/window_drag.py
controls.py
espn_sports.py
fx_assets/max_headroom_panel.js
fx_dashboard.py
gpu_counters.py
launcher.py
live_information.py
local_clock.py
local_conversation.py
max_headroom.py
max_style.py
online_research.py
public_feeds.py
public_reference.py
studio_engine.py
voice_characteristics.py
web_lookup.py
webcam.py
wikipedia_reader.py""".splitlines())
STATUS = "Waiting to check GitHub"


def installed():
    try:
        return max(BUILD, int((CACHE / "installed").read_text("ascii")))
    except (OSError, ValueError):
        return BUILD


def status():
    return f"Max {EDITION} Â· build {installed()} Â· {STATUS}"


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextlib.contextmanager
def lock():
    CACHE.mkdir(exist_ok=True)
    if CACHE.is_symlink() or CACHE.is_junction():
        raise ValueError("Unexpected update directory")
    with (CACHE / "lock").open("a+b") as f:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        yield  # Closing the handle releases the lock, even after a crash.


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "MaxStudio85-Updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Expected HTTPS")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversized update")
    return data


def authenticate(entry):
    number, digest = entry["build"], entry["sha256"]
    if type(number) is not int or not 0 < number < 100000000 or entry["edition"] != EDITION:
        raise ValueError("Invalid edition or version")
    if len(digest) != 64 or bytes.fromhex(digest).hex() != digest:
        raise ValueError("Bad digest")
    # Only fixed verification code runs. Remote bytes are base64 data on stdin.
    message = f"MaxStudio85|1|{EDITION}|{number}|{digest}".encode("ascii")
    signature = base64.b64decode(entry["signature"], validate=True)
    if len(signature) != 384:
        raise ValueError("Bad signature length")
    verify = """
$ErrorActionPreference='Stop'
$key = New-Object System.Security.Cryptography.RSACryptoServiceProvider
$key.PersistKeyInCsp=$false
$key.FromXmlString('PUBLICKEY')
$msg=[Convert]::FromBase64String([Console]::ReadLine())
$sig=[Convert]::FromBase64String([Console]::ReadLine())
if (!$key.VerifyData($msg,'SHA256',$sig)) {exit 1}
""".replace("PUBLICKEY", KEY)
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", verify],
                   input=base64.b64encode(message)+b"\n"+base64.b64encode(signature)+b"\n",
                   creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=15, capture_output=True)


def unpack(data):
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if not z.filelist or sum(f.file_size for f in z.filelist) > 12 * 1024**2:
            raise ValueError("Unexpected archive size")
        for item in z.filelist:
            name = item.filename
            path = ROOT / name
            if name not in FILES or name in files or not path.is_file() or path.resolve() != path:
                raise ValueError("Unsupported update path")
            content = z.read(item)
            if name.endswith(".py"):
                compile(content, name, "exec")
            files[name] = content
    return files


def check():
    global STATUS
    if (ROOT / "disable-updates.txt").exists():
        STATUS = "Automatic updates disabled"
        return
    try:
        manifest = json.loads(fetch(BASE + "/latest/download/Max-Updates.json", 16384))
        entry = manifest[EDITION]
        build = entry["build"]
        if build <= installed():
            STATUS = "Up to date"
            return
        authenticate(entry)
        url = f"{BASE}/download/v0.1.0-beta.{build}/Max-{EDITION}-Update.zip"
        data = fetch(url, 4 * 1024**2)
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("Digest mismatch")
        unpack(data)
        with lock():
            if build <= installed():
                return
            replace(CACHE / "pending.zip", data)
            replace(CACHE / "pending.json", json.dumps(entry).encode())
        STATUS = f"Build {build} verified. Exit Max completely and reopen to install."
    except Exception as exc:
        STATUS = f"Update check unavailable ({type(exc).__name__}). Will retry later."


def monitor():
    def worker():
        while True:
            check()
            time.sleep(6 * 3600)
    threading.Thread(target=worker, name="Max update check", daemon=True).start()


def restore():
    journal = CACHE / "applying"
    if journal.exists():
        prior = int(journal.read_text("ascii"))
        for name, raw in unpack((CACHE / "previous.zip").read_bytes()).items():
            replace(ROOT / name, raw)
        replace(CACHE / "installed", str(prior).encode())
        journal.unlink()


def apply():
    pending = CACHE / "pending.json"
    if not pending.is_file() or (ROOT / "disable-updates.txt").exists():
        return
    entry = json.loads(pending.read_bytes())
    if entry["build"] <= installed():
        pending.unlink()
        return
    authenticate(entry)
    data = (CACHE / "pending.zip").read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Changed pending download")
    files = unpack(data)
    backup = io.BytesIO()
    with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(ROOT / name, name)
    unpack(backup.getvalue())
    replace(CACHE / "previous.zip", backup.getvalue())
    replace(CACHE / "applying", str(installed()).encode())
    try:
        for name, raw in files.items():
            if raw != (ROOT / name).read_bytes():
                replace(ROOT / name, raw)
        replace(CACHE / "installed", str(entry["build"]).encode())
        (CACHE / "applying").unlink()
    except Exception:
        restore()
        raise
    pending.unlink(missing_ok=True)
    (CACHE / "pending.zip").unlink(missing_ok=True)
    print("Installed", EDITION, "build", installed())


def boot():
    if not CACHE.exists():
        return
    with socket.socket() as s:
        s.settimeout(.3)
        if s.connect_ex(("127.0.0.1", 8866)) == 0:
            return
    try:
        with lock():
            restore()
            apply()
    except Exception as exc:
        if (CACHE / "applying").exists():
            raise RuntimeError("Close other copies of Max and reopen to finish recovery.") from exc
        print("Keeping this version of Max. Update skipped:", type(exc).__name__)
