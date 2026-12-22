"""
VEDIKA PC CONTROL
-----------------
Voice commands that control your Windows PC. Only the things listed in this
file are allowed - Vedika cannot do anything that is not written here.

Needs no extra installs (uses only what Python and Windows already have).

The idea of a fixed list of app and website names was inspired by the
ULTRON project (Mark 56) by FatihMakes, which is licensed CC BY-NC 4.0.
No ULTRON code is copied here; this file is written separately for Vedika.

TO ADD A NEW WEBSITE OR APP LATER: add one line to WEBSITES or APPS below.
"""

import os
import re
import sys
import subprocess
import webbrowser
from urllib.parse import quote_plus
from pathlib import Path

IS_WINDOWS = sys.platform.startswith("win")

# ---------------------------------------------------------------------------
# Websites:  spoken name  ->  address
# ---------------------------------------------------------------------------
WEBSITES = {
    "facebook": "https://www.facebook.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "whatsapp": "https://web.whatsapp.com",
    "whatsapp web": "https://web.whatsapp.com",
    "linkedin": "https://www.linkedin.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.in",
    "flipkart": "https://www.flipkart.com",
    "spotify": "https://open.spotify.com",
    "wikipedia": "https://www.wikipedia.org",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google photos": "https://photos.google.com",
    "telegram": "https://web.telegram.org",
    "reddit": "https://www.reddit.com",
    "pinterest": "https://www.pinterest.com",
    # How Whisper often writes these words
    "cloud": "https://claude.ai",
    "claud": "https://claude.ai",
    "clawed": "https://claude.ai",
    "clod": "https://claude.ai",
    "chat gpt": "https://chatgpt.com",
    "insta": "https://www.instagram.com",
    "face book": "https://www.facebook.com",
    "you tube": "https://www.youtube.com",
    "g mail": "https://mail.google.com",
    "whats app": "https://web.whatsapp.com",
    "what's app": "https://web.whatsapp.com",
}

# ---------------------------------------------------------------------------
# Programs on your PC:  spoken name  ->  Windows program name
# ---------------------------------------------------------------------------
APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "task manager": "taskmgr.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "settings": "ms-settings:",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "control panel": "control.exe",
    "snipping tool": "snippingtool.exe",
    "camera": "microsoft.windows.camera:",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "firefox": "firefox",
    "brave": "brave",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "vlc": "vlc",
    "spotify app": "spotify",
    "telegram app": "telegram",
    "discord": "discord",
    "zoom": "zoom",
    "steam": "steam",
    "obs": "obs64",
}

# Folders: spoken name -> folder inside your user folder
FOLDERS = {
    "downloads": "Downloads",
    "documents": "Documents",
    "desktop": "Desktop",
    "pictures": "Pictures",
    "music": "Music",
    "videos": "Videos",
}

# ---------------------------------------------------------------------------
# Windows keyboard keys (used for volume, screenshot, music keys)
# ---------------------------------------------------------------------------
VK = {
    "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "media_next": 0xB0, "media_prev": 0xB1, "media_play_pause": 0xB3,
    "lwin": 0x5B, "snapshot": 0x2C, "d": 0x44,
}


def _press(*keys):
    """Press keys together (for example Windows + PrintScreen)."""
    import ctypes
    user32 = ctypes.windll.user32
    codes = [VK[k] for k in keys]
    for code in codes:
        user32.keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        user32.keybd_event(code, 0, 2, 0)


def _press_many(key, times):
    import time
    for _ in range(times):
        _press(key)
        time.sleep(0.01)


# ---------------------------------------------------------------------------
# The actions
# ---------------------------------------------------------------------------
def _open_website(name):
    webbrowser.open(WEBSITES[name])


def _open_app(name):
    target = APPS[name]

    if target.endswith(":"):
        os.startfile(target)          # Windows settings-style link
        return True

    result = subprocess.run(
        ["cmd", "/c", "start", "", target],
        capture_output=True
    )
    return result.returncode == 0


def _open_folder(name):
    os.startfile(str(Path.home() / FOLDERS[name]))


def _set_volume(percent):
    # Each key press changes the volume by 2 percent.
    _press_many("volume_down", 50)
    _press_many("volume_up", max(0, min(100, percent)) // 2)


ACTIONS = {
    "website": _open_website,
    "app": _open_app,
    "folder": _open_folder,
    "volume": _set_volume,
}


# ---------------------------------------------------------------------------
# Understanding the spoken sentence
# ---------------------------------------------------------------------------
def _clean(text):
    t = text.lower()
    t = re.sub(r"[^a-z0-9\s']", " ", t)
    t = re.sub(r"\b(please|vedika|vidika|hey|kindly|can you|could you|will you)\b", " ", t)
    t = " ".join(t.split())
    # "open facebook in my pc" -> "open facebook"
    t = re.sub(r"\s+(in|on|from|at)\s+(my|the|this)\s+(pc|computer|laptop|system|desktop|machine)$", "", t)
    t = re.sub(r"\s+(in|on)\s+(pc|computer|laptop)$", "", t)
    return t


def _site_name(key):
    """Nice name to say out loud: 'cloud' -> 'Claude', 'you tube' -> 'YouTube'."""
    host = WEBSITES[key].split("//")[-1].split("/")[0]
    host = host.replace("www.", "").replace("mail.", "").replace("web.", "")
    name = host.split(".")[0]
    names = {"youtube": "YouTube", "claude": "Claude", "chatgpt": "ChatGPT",
             "github": "GitHub", "linkedin": "LinkedIn", "whatsapp": "WhatsApp",
             "google": "Gmail" if key in ("gmail", "g mail") else "Google"}
    return names.get(name, name.capitalize())


def _tidy(words):
    """Remove little filler words around a name: 'a cloud now' -> 'cloud'."""
    words = re.sub(r"^(?:(?:a|an|up|my|the|app|application)\s+)+", "", words)
    words = re.sub(r"(?:\s+(?:now|again|for me|right now|quickly|there|here))+$", "", words)
    return words.strip()


def _find(table, words):
    """Find the best matching name in a table (longest name first)."""
    for key in sorted(table, key=len, reverse=True):
        if words == key or words.startswith(key + " ") or words.endswith(" " + key):
            return key
    return None


def parse_command(text):
    """
    Work out what the person wants. Returns (kind, value, reply) or None.
    kind is one of: website, app, folder, volume, search, youtube, key, lock
    """
    t = _clean(text)
    if not t:
        return None

    # ---- search / play ---------------------------------------------------
    m = re.match(r"^(?:search|google|look up)(?: on| in)?(?: google)?(?: for)?\s+(.+)$", t)
    if m:
        q = m.group(1).strip()
        return ("search", q, "Searching Google for " + q + ".")

    m = re.match(r"^play\s+(.+?)(\s+on youtube)?$", t)
    if m and "pause" not in t:
        q = m.group(1).strip()
        said_youtube = bool(m.group(2))
        first = q.split()[0] if q.split() else ""
        chatter = (
            "that", "this", "it", "you", "i", "me", "my", "we", "the", "a",
            "an", "what", "how", "can", "so", "and", "if", "is", "are", "do",
            "your", "there", "here"
        )
        plain_ok = len(q.split()) <= 5 and first not in chatter

        if q not in ("music", "song", "it", "the music", "the song") and (
            said_youtube or plain_ok
        ):
            return ("youtube", q, "Playing " + q + " on YouTube.")

    # ---- volume ----------------------------------------------------------
    m = re.search(r"\bvolume\b.*?\b(\d{1,3})\b", t) or re.search(
        r"\bset (?:the )?volume (?:to )?(\d{1,3})\b", t)
    if m and "volume" in t:
        pct = min(100, int(m.group(1)))
        return ("volume", pct, "Volume set to " + str(pct) + " percent.")

    if re.search(r"\b(unmute|mute)\b", t):
        return ("key", ("volume_mute", 1), "Done.")
    if re.search(r"\bvolume (up|increase)\b|\b(increase|raise|turn up) (the )?volume\b|\blouder\b", t):
        return ("key", ("volume_up", 10), "Volume up.")
    if re.search(r"\bvolume (down|decrease)\b|\b(decrease|lower|reduce|turn down) (the )?volume\b|\b(quieter|softer)\b", t):
        return ("key", ("volume_down", 10), "Volume down.")

    # ---- music keys ------------------------------------------------------
    if re.search(r"^(pause|resume)( the)?( music| song| video)?$|^play pause$|^(play|stop) the (music|song)$", t):
        return ("key", ("media_play_pause", 1), "Done.")
    if re.search(r"\bnext (song|track)\b|^skip( this)?( song| track)?$", t):
        return ("key", ("media_next", 1), "Next track.")
    if re.search(r"\b(previous|last) (song|track)\b", t):
        return ("key", ("media_prev", 1), "Previous track.")

    # ---- screen / pc -----------------------------------------------------
    if re.search(r"\bscreenshot\b|\bscreen shot\b|\bscreen capture\b", t):
        return ("key", ("screenshot", 1),
                "Screenshot taken. It is in your Pictures, Screenshots folder.")
    if re.search(r"\block\b.*\b(pc|computer|laptop|screen|system)\b", t):
        return ("lock", None, "Locking the PC.")
    if re.search(r"\b(show|go to) (the )?desktop\b|\bminimi[sz]e (all|everything)\b", t):
        return ("key", ("desktop", 1), "Showing the desktop.")

    # ---- Whisper sometimes hears "open" as "on" / "upon" ------------------
    m = re.match(r"^(?:on|upon|opened|opening|of|hope|oh pen)\s+(.+)$", t)
    if m:
        rest = m.group(1).strip()
        if _find(WEBSITES, rest) or _find(APPS, rest):
            t = "open " + rest

    # ---- "so you can open, open Instagram" / "opening my app cloud" ------
    if re.search(r"\b(open|opening|launch)\b", t) and not re.match(
        r"^(open|launch|start|go to|run)\b", t
    ) and len(t.split()) <= 12:
        tail = re.split(r"\b(?:open|opening|launch)\b", t)[-1].strip()
        tail = _tidy(tail)
        if tail and (_find(WEBSITES, tail) or _find(APPS, tail)):
            t = "open " + tail

    # ---- open ------------------------------------------------------------
    m = re.match(r"^(open|launch|start|go to|run)\s+(?:the\s+|my\s+)?(.+)$", t)
    if m:
        verb = m.group(1)
        what = _tidy(m.group(2).strip())
        plain = re.sub(r"\b(app|website|site|application|folder|program)$", "", what).strip()

        folder_key = plain if plain in FOLDERS else (plain + "s" if plain + "s" in FOLDERS else None)
        if folder_key:
            return ("folder", folder_key, "Opening your " + folder_key + " folder.")

        # Try the exact words first (so "spotify app" works), then without "app".
        for words in (what, plain):
            site = _find(WEBSITES, words)
            app = _find(APPS, words)

            # "open chrome" -> program ; "open youtube" -> website
            if app and (not site or len(app) >= len(site)):
                return ("app", app, "Opening " + app + ".")
            if site:
                return ("website", site, "Opening " + _site_name(site) + ".")

        # Only say "I don't know" when the person clearly said "open ...".
        # For "start the engine..." etc. let the normal AI answer instead.
        if verb in ("open", "launch") and len(plain.split()) <= 3:
            return ("unknown", plain, "I do not know how to open " + plain + " yet.")
        return None

    return None


def run_command(text):
    """
    Try to run a PC command from spoken text.
    Returns the sentence Vedika should say, or None if it was not a command.
    """
    parsed = parse_command(text)
    if parsed is None:
        return None

    kind, value, reply = parsed

    if kind == "unknown":
        return reply

    if not IS_WINDOWS:
        return "PC control only works on Windows."

    try:
        if kind == "website":
            _open_website(value)
        elif kind == "app":
            if not _open_app(value):
                # Program not installed: use the website if there is one.
                site = value.replace(" app", "")
                if site in WEBSITES:
                    _open_website(site)
                    return "That program is not installed, so I opened the website."
                return "I could not find " + value + " on this PC."
        elif kind == "folder":
            _open_folder(value)
        elif kind == "search":
            webbrowser.open("https://www.google.com/search?q=" + quote_plus(value))
        elif kind == "youtube":
            webbrowser.open(
                "https://www.youtube.com/results?search_query=" + quote_plus(value))
        elif kind == "volume":
            _set_volume(value)
        elif kind == "key":
            name, times = value
            if name == "screenshot":
                _press("lwin", "snapshot")
            elif name == "desktop":
                _press("lwin", "d")
            else:
                _press_many(name, times)
        elif kind == "lock":
            import ctypes
            ctypes.windll.user32.LockWorkStation()
    except Exception as error:
        print("VEDIKA: PC control error:", error)
        return "Sorry, I could not do that."

    return reply
