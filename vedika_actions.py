"""
VEDIKA PC CONTROL
-----------------
Voice commands that control your Windows PC. Only the things listed in this
file are allowed - Vedika cannot do anything that is not written here.

Needs no extra installs (uses only what Python and Windows already have).

TO ADD A NEW WEBSITE OR APP LATER: add one line to WEBSITES or APPS below.
"""

import os
import re
import sys
import time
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

# ---------------------------------------------------------------------------
# PERMISSIONS - which actions must ask "Say yes or no" first.
#   automatic : opening things, volume, screenshot, copy/paste...
#   asks first: the kinds listed below
# Remove a word from this list if you do not want Vedika to ask for it.
# ---------------------------------------------------------------------------
CONFIRM_FOR = {"lock", "type", "close_window"}
CONFIRM_SECONDS = 30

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
    "ctrl": 0x11, "alt": 0x12, "shift": 0x10,
    "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20,
    "backspace": 0x08, "f4": 0x73, "f5": 0x74, "f11": 0x7A,
    "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28,
    "pgup": 0x21, "pgdn": 0x22, "home": 0x24, "end": 0x23,
    "plus": 0xBB, "minus": 0xBD,
    "a": 0x41, "c": 0x43, "f": 0x46, "s": 0x53, "t": 0x54,
    "v": 0x56, "w": 0x57, "x": 0x58, "y": 0x59, "z": 0x5A,
}

# Spoken phrase -> (keys pressed together, what Vedika says)
# Little words (the, this, that, a, it, please...) are ignored before matching.
SHORTCUTS = {
    "copy": (("ctrl", "c"), "Copied."),
    "cut": (("ctrl", "x"), "Cut."),
    "paste": (("ctrl", "v"), "Pasted."),
    "select all": (("ctrl", "a"), "Selected all."),
    "select everything": (("ctrl", "a"), "Selected all."),
    "undo": (("ctrl", "z"), "Undone."),
    "redo": (("ctrl", "y"), "Redone."),
    "save": (("ctrl", "s"), "Saved."),
    "save file": (("ctrl", "s"), "Saved."),
    "save document": (("ctrl", "s"), "Saved."),
    "new tab": (("ctrl", "t"), "New tab."),
    "open new tab": (("ctrl", "t"), "New tab."),
    "close tab": (("ctrl", "w"), "Tab closed."),
    "next tab": (("ctrl", "tab"), "Next tab."),
    "previous tab": (("ctrl", "shift", "tab"), "Previous tab."),
    "switch window": (("alt", "tab"), "Switched."),
    "next window": (("alt", "tab"), "Switched."),
    "switch app": (("alt", "tab"), "Switched."),
    "refresh": (("f5",), "Refreshing."),
    "refresh page": (("f5",), "Refreshing."),
    "reload": (("f5",), "Refreshing."),
    "reload page": (("f5",), "Refreshing."),
    "scroll down": (("pgdn",), "Scrolling down."),
    "scroll up": (("pgup",), "Scrolling up."),
    "page down": (("pgdn",), "Page down."),
    "page up": (("pgup",), "Page up."),
    "scroll to top": (("ctrl", "home"), "Top."),
    "scroll to bottom": (("ctrl", "end"), "Bottom."),
    "go back": (("alt", "left"), "Going back."),
    "go forward": (("alt", "right"), "Going forward."),
    "zoom in": (("ctrl", "plus"), "Zooming in."),
    "zoom out": (("ctrl", "minus"), "Zooming out."),
    "full screen": (("f11",), "Done."),
    "maximize": (("lwin", "up"), "Maximized."),
    "maximise": (("lwin", "up"), "Maximized."),
    "maximize window": (("lwin", "up"), "Maximized."),
    "minimize": (("lwin", "down"), "Minimized."),
    "minimise": (("lwin", "down"), "Minimized."),
    "minimize window": (("lwin", "down"), "Minimized."),
    "press enter": (("enter",), "Done."),
    "hit enter": (("enter",), "Done."),
    "press enter key": (("enter",), "Done."),
    "press tab": (("tab",), "Done."),
    "press escape": (("esc",), "Done."),
    "press space": (("space",), "Done."),
    "press backspace": (("backspace",), "Done."),
    # these ask "yes or no" first (see CONFIRM_FOR)
    "close window": (("alt", "f4"), "Window closed."),
}
SHORTCUT_CONFIRM = {"close window": "close_window"}


def _press(*keys):
    """Press keys together (for example Windows + PrintScreen)."""
    import ctypes
    user32 = ctypes.windll.user32
    codes = [VK[k] for k in keys]
    for code in codes:
        user32.keybd_event(code, 0, 0, 0)
    for code in reversed(codes):
        user32.keybd_event(code, 0, 2, 0)


def _foreground_title():
    """Title of the window that currently has the keyboard."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _type_text(text):
    """
    Type text into whatever window is active (works for any language).
    Returns (window title, events accepted by Windows, events tried).
    """
    import ctypes
    import time
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                    ("wParamH", wintypes.WORD)]

    class _UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT),
                    ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    counts = {"ok": 0, "tried": 0, "error": 0}

    def send(code, flags):
        item = INPUT(type=1)
        item.u.ki = KEYBDINPUT(0, code, flags, 0, 0)
        counts["tried"] += 1
        accepted = user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT))
        if accepted:
            counts["ok"] += 1
        else:
            counts["error"] = ctypes.get_last_error()

    time.sleep(0.6)   # let the right window be ready
    title = _foreground_title()

    for char in text:
        if char == "\n":
            _press("enter")
            continue
        # characters above 65535 need two 16-bit pieces
        data = char.encode("utf-16-le")
        for i in range(0, len(data), 2):
            code = int.from_bytes(data[i:i + 2], "little")
            send(code, 0x0004)            # key down (unicode)
            send(code, 0x0004 | 0x0002)   # key up
        time.sleep(0.005)

    if counts["error"]:
        print("VEDIKA: Windows error code while typing:", counts["error"], flush=True)

    return title, counts["ok"], counts["tried"]


def _focus_window(name):
    """Bring the window whose title contains `name` to the front."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    found = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                title = buffer.value
                low = title.lower()
                if name.lower() in low and "vedika" not in low:
                    found.append(hwnd)
        return True

    user32.EnumWindows(enum_proc(callback), 0)

    if not found:
        return False

    hwnd = found[0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)          # restore a minimized window
    user32.keybd_event(0x12, 0, 0, 0)       # tap Alt so Windows allows the switch
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    return True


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

    # ---- type text into the active window ---------------------------------
    if re.match(r"^(type|dictate)\b", t):
        raw = re.search(
            r"\b(?:type|dictate)(?:\s+out)?(?:\s+(?:here|this|in|the following))?[\s,:]+(.+)$",
            text.strip(), re.I
        )
        if raw:
            content = re.sub(r"[\s,.!?]*(thank you|thanks)[\s.!?]*$", "",
                             raw.group(1).strip(), flags=re.I).strip()
            if content:
                return ("type", content, "Typing.")

    # ---- keyboard shortcuts (whole sentence must match) ------------------
    little = {"the", "this", "that", "a", "an", "current", "please", "now",
              "it", "here", "my", "for", "me"}
    key_words = " ".join(w for w in t.split() if w not in little)
    if key_words in SHORTCUTS:
        keys, say = SHORTCUTS[key_words]
        kind = SHORTCUT_CONFIRM.get(key_words, "shortcut")
        return (kind, keys, say)

    # ---- switch to a window: "switch to WhatsApp" -------------------------
    m = re.match(r"^(?:switch to|focus on|focus|activate)\s+(.+)$", t)
    if m:
        target = re.sub(r"\b(the|my|app|window|screen|tab)\b", " ", m.group(1))
        target = " ".join(target.split())
        if target:
            return ("focus", target, "Switching to " + target + ".")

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


_pending = None   # a question waiting for "yes" or "no"

YES_WORDS = r"(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|confirm|confirmed|proceed|yes do it)"
NO_WORDS = r"(no|nope|nah|cancel|stop|don't|dont|do not|never mind|nevermind)"


def confirmation_pending():
    """True while Vedika is waiting for the person to say yes or no."""
    return _pending is not None and time.time() < _pending[3]


def _question_for(kind, value):
    if kind == "lock":
        return "Do you want me to lock the PC? Say yes or no."
    if kind == "close_window":
        return "Close the current window? Say yes or no."
    if kind == "type":
        shown = value.rstrip("?.!, ")
        shown = shown if len(shown) <= 60 else shown[:57] + "..."
        return "Shall I type " + chr(34) + shown + chr(34) + "? Say yes or no."
    return "Are you sure? Say yes or no."


def run_command(text):
    """
    Try to run a PC command from spoken text.
    Returns the sentence Vedika should say, or None if it was not a command.
    Dangerous actions first ask "Say yes or no".
    """
    global _pending

    if confirmation_pending():
        kind, value, reply, _expires = _pending
        _pending = None
        answer = _clean(text)

        if re.fullmatch(YES_WORDS, answer):
            return _execute(kind, value, reply)

        if re.fullmatch(NO_WORDS, answer):
            return "Okay, cancelled."
        # Anything else: forget the old question and treat it as new.

    parsed = parse_command(text)
    if parsed is None:
        return None

    kind, value, reply = parsed

    if kind == "unknown":
        return reply

    if kind in CONFIRM_FOR:
        _pending = (kind, value, reply, time.time() + CONFIRM_SECONDS)
        return _question_for(kind, value)

    return _execute(kind, value, reply)


def _execute(kind, value, reply):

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
        elif kind == "focus":
            if not _focus_window(value):
                return "I could not find a window called " + value + "."
        elif kind == "type":
            title = _foreground_title()
            if "vedika" in title.lower():
                print("VEDIKA: Not typing - the active window is:", repr(title), flush=True)
                return ("The active window is Vedika itself. Click the window "
                        "where you want the text, then say type again.")
            where, ok, tried = _type_text(value)
            print("VEDIKA: Typed into window", repr(where), "-", ok, "of", tried,
                  "key events accepted", flush=True)
            if tried and ok == 0:
                return "Windows would not let me type in that window."
        elif kind in ("shortcut", "close_window"):
            _press(*value)
            if value == ("lwin", "down"):
                _press(*value)      # first press only un-maximizes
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
