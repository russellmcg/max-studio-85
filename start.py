"""Interactive Windows bootstrap. Leave Ollama under the user's control."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8866/"
MODEL = "qwen3:4b-instruct"

def models():
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags",timeout=3) as response:
            return {item["name"] for item in json.load(response)["models"]}
    except OSError:
        return None

def prepare():
    installed = models()
    if installed is not None and MODEL in installed:
        return
    exe = shutil.which("ollama") or Path(os.environ["LOCALAPPDATA"])/"Programs/Ollama/ollama.exe"
    if not Path(exe).is_file():
        print("Installing Ollama through Windows Package Manager...",flush=True)
        subprocess.run(["winget","install","--id","Ollama.Ollama","--exact","--source","winget"],check=True)
        if not Path(exe).exists():
            raise RuntimeError("Start Ollama from the Start menu and reopen Start Max.cmd.")
    if installed is None:
        subprocess.Popen([str(exe),"serve"],creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(40):
            time.sleep(.5)
            installed = models()
            if installed is not None:
                break
        if installed is None:
            raise RuntimeError("Open Ollama and check localhost port 11434.")
    if MODEL not in installed:
        print("Downloading the local conversation model (several GB)...",flush=True)
        subprocess.run([str(exe),"pull",MODEL],check=True)

def main():
    os.chdir(ROOT)
    try:
        with urllib.request.urlopen(URL+"launcher/state",timeout=1) as response:
            if "running" in json.load(response):
                webbrowser.open(URL)
                return
    except OSError:
        pass
    prepare()
    print("Preparing local speech model (about 3.3 GB on first launch)...", flush=True)
    from brain.presenter import assets
    assets()
    os.environ["ROCKY_START_BRAIN"]="1"
    os.environ["ROCKY_DASHBOARD_PORT"]="8866"
    import launcher
    print("Keep this window open. Press Ctrl+C here to close Studio.",flush=True)
    import threading
    threading.Timer(1,webbrowser.open,args=(URL,)).start()
    launcher.main()

if __name__ == "__main__":
    import max_update
    max_update.boot()
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
