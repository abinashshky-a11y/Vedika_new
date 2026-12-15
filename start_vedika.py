import os
import shutil
import subprocess
import sys
import time

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UI_FILE = os.path.join(BASE_DIR, "vedika_ui.py")
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"


def ollama_is_running():
    try:
        requests.get(OLLAMA_TAGS_URL, timeout=2)
        return True
    except Exception:
        return False


def find_ollama():
    path = shutil.which("ollama")

    if path:
        return path

    local = os.environ.get("LOCALAPPDATA", "")
    candidate = os.path.join(
        local, "Programs", "Ollama", "ollama.exe"
    )

    if os.path.exists(candidate):
        return candidate

    return None


def start_ollama(wait_seconds=30):

    if ollama_is_running():
        print("VEDIKA: Ollama is already running.")
        return True

    exe = find_ollama()

    if not exe:
        print(
            "VEDIKA: Could not find Ollama. "
            "Please open the Ollama app yourself."
        )
        return False

    print("VEDIKA: Starting Ollama...")

    flags = 0
    if os.name == "nt":
        flags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )

    try:
        subprocess.Popen(
            [exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags
        )
    except Exception as error:
        print("VEDIKA: Could not start Ollama:", error)
        return False

    for _ in range(wait_seconds):
        if ollama_is_running():
            print("VEDIKA: Ollama is ready.")
            return True
        time.sleep(1)

    print("VEDIKA: Ollama did not start in time.")
    return False


if not os.path.exists(UI_FILE):
    print("VEDIKA UI file not found!")
    input("Press Enter to exit...")
    sys.exit(1)

print("Starting VEDIKA...")

start_ollama()

# Only the dashboard is started. It already has its own
# microphone listener, so a second program would fight over the mic.
# The dashboard runs in its own process group, so pressing Ctrl+C in this
# window stops it cleanly instead of interrupting it while it is drawing.
ui_flags = 0
if os.name == "nt":
    ui_flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

ui = subprocess.Popen(
    [sys.executable, UI_FILE],
    cwd=BASE_DIR,
    creationflags=ui_flags
)

try:
    ui.wait()
except KeyboardInterrupt:
    pass
finally:
    if ui.poll() is None:
        ui.terminate()

print("VEDIKA stopped.")
