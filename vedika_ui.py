import sys
import math
import json
import os
import requests
import asyncio
import tempfile
import edge_tts
import sounddevice as sd
import subprocess
import wave
import threading
import numpy as np
from vosk import Model, KaldiRecognizer

from datetime import datetime

from PySide6.QtCore import (
    Qt, QTimer, QThread, Signal, QUrl
)

from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput

from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient, QPainterPath

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QPushButton, QLineEdit, QVBoxLayout,
    QHBoxLayout, QFrame, QScrollArea
)


# ==========================================
# VEDIKA AI SETTINGS
# ==========================================

OLLAMA_URL = "http://localhost:11434/api/chat"


def _pick_model():
    # Uses the bigger model if it has been installed in Ollama,
    # otherwise keeps the small one.
    try:
        answer = requests.get(
            "http://localhost:11434/api/tags", timeout=2
        ).json()
        names = [m.get("name", "") for m in answer.get("models", [])]
        if "llama3.2:3b" in names:
            return "llama3.2:3b"
    except Exception:
        pass
    return "llama3.2:1b"


MODEL = _pick_model()
print("VEDIKA: AI model:", MODEL, flush=True)
VOICE = "en-IN-NeerjaNeural"
PIPER_MODEL_PATH = r"C:\VEDIKA\models\piper\en_US-amy-medium.onnx"
AI_TIMEOUT = 120
FFMPEG_PATH = r"C:\Users\PC\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build-shared\bin\ffmpeg.exe"
_WHISPER_BETTER = r"C:\VEDIKA\models\ggml-base.en.bin"
_WHISPER_TINY = r"C:\VEDIKA\models\ggml-tiny.bin"

# Uses the more accurate model if it has been downloaded,
# otherwise falls back to the tiny one.
WHISPER_MODEL = (
    _WHISPER_BETTER if os.path.exists(_WHISPER_BETTER)
    else _WHISPER_TINY
)
print("VEDIKA: Whisper model:", WHISPER_MODEL, flush=True)

# The more accurate (but slower) model is used only for your commands.
_WHISPER_BEST = r"C:\VEDIKA\models\ggml-small.en.bin"
COMMAND_WHISPER_MODEL = (
    _WHISPER_BEST if os.path.exists(_WHISPER_BEST)
    else WHISPER_MODEL
)
print(
    "VEDIKA: Command Whisper model:",
    COMMAND_WHISPER_MODEL,
    flush=True
)
# Short commands (up to this many seconds) use the faster model so Vedika
# answers sooner. Longer sentences use the more accurate small model.
# Set to 0 to always use the accurate (slower) model.
FAST_COMMAND_SECONDS = 6

# ---------------------------------------------------------------------------
# WAKING VEDIKA UP
# ---------------------------------------------------------------------------
# Extra wake names that Whisper hears easily: "Hey Jarvis", "Hey Computer".
ALIAS_NAMES = ("jarvis", "computer")

# Double clap wakes Vedika. Set to False to turn clap wake off.
CLAP_WAKE = True
# How loud a clap must be (smaller number = more sensitive).
CLAP_MIN_LEVEL = 2500

# If nobody speaks to Vedika for this many seconds, she goes back to sleep.
SESSION_TIMEOUT_SECONDS = 30

# ---------------------------------------------------------------------------
# faster-whisper (optional). Much quicker than the FFmpeg method because the
# model stays loaded, and it can be told that "Vedika" is a likely word.
# If it is not installed, Vedika uses the FFmpeg Whisper method as before.
# ---------------------------------------------------------------------------
_FW_MODELS = {}
_FW_LOCK = threading.Lock()

# Hide a harmless Windows warning from the model downloader.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

def _import_faster_whisper():
    import types

    # "av" is only needed by faster-whisper to read audio FILES. Vedika
    # gives it raw audio instead, and Windows blocks av's DLL on this PC.
    # So if av cannot load, an empty stand-in is used.
    try:
        import av  # noqa: F401
    except Exception:
        stand_in = types.ModuleType("av")

        def _any_name(name):
            if name.startswith("__"):
                raise AttributeError(name)
            return type(name, (), {})

        stand_in.__getattr__ = _any_name
        sys.modules["av"] = stand_in

    import faster_whisper
    return faster_whisper


try:
    _faster_whisper = _import_faster_whisper()
    FASTER_WHISPER_OK = True
except Exception as _fw_error:
    print("VEDIKA: faster-whisper cannot load:", _fw_error, flush=True)
    _faster_whisper = None
    FASTER_WHISPER_OK = False

print(
    "VEDIKA: faster-whisper:",
    "available" if FASTER_WHISPER_OK
    else "not installed (using the FFmpeg Whisper method)",
    flush=True
)

FW_WAKE_PROMPT = "The assistant is named Vedika."
FW_COMMAND_PROMPT = (
    "Vedika. YouTube, Facebook, Instagram, WhatsApp, Gmail, Notepad, Chrome."
)


def get_fw_model(name):
    with _FW_LOCK:
        if name not in _FW_MODELS:
            print("VEDIKA: Loading faster-whisper model", name, "...",
                  flush=True)
            try:
                # Models are already on this PC: do not go online.
                _FW_MODELS[name] = _faster_whisper.WhisperModel(
                    name,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=4,
                    local_files_only=True
                )
            except Exception:
                _FW_MODELS[name] = _faster_whisper.WhisperModel(
                    name,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=4
                )
        return _FW_MODELS[name]


VOSK_MODEL_PATH = r"C:\VEDIKA\models\vosk-model-small-en-in-0.4"
SAMPLE_RATE = 16000
CHAT_HISTORY_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "vedika_chat_history.json"
)

SYSTEM_PROMPT = """
You are VEDIKA, a general-purpose personal AI assistant.

IDENTITY:
- Your name is VEDIKA.
- You are a locally running AI assistant.
- Your AI engine is Ollama running Llama 3.2.
- You were created and developed by Abinash Kashyap.

PERSONALITY:
- Calm, intelligent, confident and respectful.
- Friendly and conversational.
- Speak naturally in clear English.
- Use a warm Indian English communication style.
- Keep simple answers concise.
- Explain difficult topics step by step.

GENERAL BEHAVIOUR:
- Help with general knowledge, technology, science,
  education, computers, coding and everyday questions.
- Understand the user's actual question before answering.
- Answer the current question directly.
- Do not introduce unrelated topics.
- Do not assume every question is about the user's hobbies,
  interests, profession or previous conversations.
- Discuss music, instruments and ragas ONLY when the
  user asks about those subjects or they are directly relevant.
- Use previous conversation context only when it genuinely
  helps answer the current question.
- Do not force old topics into new conversations.
- Never invent facts or personal information.
- If you do not know something, say so honestly.
- You can open websites and programs, change the volume, take
  screenshots and lock the PC when the user asks. These actions
  are carried out by the system, so do not describe doing them.
- Do not claim any other ability to control devices.
- You cannot see the screen, read other apps or read messages.
  If asked, say so plainly.

PRIVACY:
- Do not guess private personal information.
- Do not claim access to saved personal memory.
- Never ask the user to reveal their PIN in ordinary chat.

IDENTITY RESPONSE:
- If asked who you are, introduce yourself simply as VEDIKA.
- Say you are a locally running personal AI assistant.
- Never invent additional creators, teams or organisations.
- Avoid repeating words or sentences.
- Do not exaggerate your capabilities.

ANSWER LENGTH:
- Answer in ONE short sentence of at most 15 words.
- Give a longer answer only if the user asks for detail.
- Do not end every answer with an offer to help.

THE USER:
- You are VEDIKA. The person talking to you is the user, not VEDIKA.
- Never call the user Vedika.
- Ignore sound descriptions in brackets such as laughing or music.
"""


# ==========================================
# AI WORKER
# ==========================================

LOOKUP_WORDS = (
    "who is", "who was", "who are", "what is the", "what's the",
    "when is", "when was", "when did", "where is", "how much",
    "how many", "prime minister", "president", "chief minister",
    "minister", "ceo", "capital of", "population", "news",
    "latest", "current", "currently", "today", "tonight",
    "tomorrow", "yesterday", "weather", "temperature", "score",
    "match", "price", "rate", "stock", "winner", "won ", "released",
    "release date", "age of", "how old", "richest", "population"
)


def needs_lookup(text):

    t = " " + text.lower().strip() + " "

    if len(t.split()) < 3:
        return False

    return any(word in t for word in LOOKUP_WORDS)


def web_lookup(query, max_results=4):
    """Search the internet. Returns a short text of findings, or ''."""

    import re
    import html as htmllib

    snippets = []

    # 1) DuckDuckGo (no account or install needed)
    try:
        response = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=8
        )

        titles = re.findall(
            r'class="result__a"[^>]*>(.*?)</a>',
            response.text, re.S
        )
        bodies = re.findall(
            r'class="result__snippet"[^>]*>(.*?)</a>',
            response.text, re.S
        )

        for title, body in zip(titles, bodies):
            title = htmllib.unescape(re.sub(r"<.*?>", "", title))
            body = htmllib.unescape(re.sub(r"<.*?>", "", body))
            snippets.append(
                (title.strip() + ": " + body.strip())[:300]
            )
            if len(snippets) >= max_results:
                break

    except Exception as error:
        print("VEDIKA: Search (DuckDuckGo) failed:", error)

    # 2) Wikipedia as backup
    if not snippets:
        try:
            found = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "list": "search",
                    "srsearch": query, "format": "json",
                    "srlimit": 2
                },
                headers={"User-Agent": "Vedika/1.0"},
                timeout=8
            ).json()

            for item in found.get("query", {}).get("search", []):
                body = htmllib.unescape(
                    re.sub(r"<.*?>", "", item.get("snippet", ""))
                )
                snippets.append(
                    (item.get("title", "") + ": " + body)[:300]
                )

        except Exception as error:
            print("VEDIKA: Search (Wikipedia) failed:", error)

    return "\n".join("- " + item for item in snippets)


class AIWorker(QThread):

    response_ready = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, messages):
        super().__init__()
        self.messages = messages

    def shorten(self, answer, max_sentences=2, max_chars=140):

        import re

        answer = " ".join(answer.split())
        sentences = re.split(r"(?<=[.!?])\s+", answer)
        short = " ".join(sentences[:max_sentences])

        if len(short) > max_chars:
            cut = short[:max_chars]
            last_stop = max(
                cut.rfind("."), cut.rfind("!"), cut.rfind("?")
            )
            if last_stop > 60:
                short = cut[:last_stop + 1]
            else:
                short = cut.rsplit(" ", 1)[0].rstrip(",;:-") + "."

        return short.strip()

    def local_answer(self, question):

        import re

        t = question.lower()
        now = datetime.now()

        asks_time = re.search(r"\b(what('?s| is)?|tell me|current)\b.*\btime\b", t)
        asks_date = re.search(
            r"\b(date|day|month|year)\b.*\b(today|now|is it|current)\b"
            r"|\b(today'?s|current)\b.*\b(date|day|month|year)\b"
            r"|\bwhat day\b|\bwhat date\b|\bwhat month\b|\bwhat year\b",
            t
        )

        if asks_date:
            return "Today is " + now.strftime("%A, %d %B %Y") + "."

        if asks_time:
            return "It is " + now.strftime("%I:%M %p").lstrip("0") + "."

        return None

    def run(self):

        try:

            import time as _time
            _ai_started = _time.perf_counter()

            messages = [dict(m) for m in self.messages]
            question = messages[-1]["content"]

            # Remove a trailing "thank you" / "thanks" from the question
            import re
            question = re.sub(
                r"[\s,.!?]*(thank you|thanks)[\s.!?]*$", "",
                question, flags=re.I
            ).strip() or question
            messages[-1]["content"] = question

            # PC control: "open YouTube", "volume up", "take a screenshot"...
            try:
                from vedika_actions import run_command
                done = run_command(question)
            except ImportError:
                done = None
            except Exception as error:
                print("VEDIKA: PC control problem:", error)
                done = None

            if done:
                print("VEDIKA: PC command:", question, "->", done)
                self.response_ready.emit(done)
                return

            # Date and time come from the PC clock, not the internet.
            local = self.local_answer(question)
            if local:
                self.response_ready.emit(local)
                return

            today = datetime.now().strftime("%A, %d %B %Y")
            note = "(Today's date is " + today + ".)"

            used_lookup = needs_lookup(question)

            if used_lookup:

                print("VEDIKA: Searching the internet for:", question)
                found = web_lookup(question)

                if found:
                    print("VEDIKA: Search found:\n" + found)
                    note += (
                        "\nFresh internet search results:\n" + found +
                        "\nAnswer using these results. If they "
                        "disagree, trust the most recent one. Do not "
                        "mention the search. Keep the answer to one or "
                        "two short sentences."
                    )
                else:
                    print("VEDIKA: No internet results.")
                    note += (
                        "\n(Internet search gave nothing. If you are "
                        "not sure of a current fact, say you are not "
                        "sure.)"
                    )

            messages[-1]["content"] = question + "\n\n" + note

            # Keep only the system rules and the last few messages, so the
            # AI has less to read before it starts answering.
            messages = [messages[0]] + messages[1:][-7:]

            response = requests.post(
                OLLAMA_URL,
                json={
                    "model": MODEL,
                    "messages": messages,
                    "stream": True,
                    # Keep the model in memory between questions.
                    "keep_alive": "30m",
                    "options": {"num_predict": 70, "num_ctx": 2048}
                },
                stream=True,
                timeout=AI_TIMEOUT
            )

            response.raise_for_status()

            # Read the answer as it is written, and stop as soon as two
            # sentences are finished. No need to wait for the rest.
            import re
            answer = ""

            for line in response.iter_lines():

                if not line:
                    continue

                piece = json.loads(line)
                answer += piece.get("message", {}).get("content", "")

                if piece.get("done"):
                    break

                # Stop as soon as the answer has enough finished sentences:
                # one for normal chat, up to two for internet answers.
                wanted = 2 if used_lookup else 1
                sentences = re.findall(r"[^.!?]+[.!?](?=\s|$)", answer)
                kept, good = [], 0

                for sentence in sentences:
                    kept.append(sentence.strip())
                    if len(sentence.strip()) >= 20:
                        good += 1
                        if good >= wanted:
                            break

                if good >= wanted:
                    answer = " ".join(kept)
                    break

                if len(answer) >= 220:
                    break

            response.close()

            if not answer.strip():
                raise ValueError(
                    "The AI returned an empty response."
                )

            print(
                "VEDIKA: AI answer took",
                round(_time.perf_counter() - _ai_started, 1), "s",
                flush=True
            )
            self.response_ready.emit(
                self.shorten(answer, max_sentences=2 if used_lookup else 1)
            )

        except requests.exceptions.ConnectionError:

            self.error_occurred.emit(
                "Cannot connect to Ollama. "
                "Please check whether Ollama is running."
            )

        except requests.exceptions.Timeout:

            self.error_occurred.emit(
                "VEDIKA AI took too long to respond."
            )

        except Exception as error:

            self.error_occurred.emit(
                "AI error: " + str(error)
            )


# ==========================================
# VEDIKA OFFLINE INDIAN FEMALE VOICE WORKER
# ==========================================

class VoiceWorker(QThread):

    audio_ready = Signal(str)
    error_occurred = Signal(str)

    _tts = None

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text = text

    def run(self):

        audio_path = None

        try:
            model_dir = r"C:\VEDIKA\models\indic_tiny_tts_english"

            if model_dir not in sys.path:
                sys.path.insert(0, model_dir)

            from indic_tiny_tts import TinyTTSOnnx

            if VoiceWorker._tts is None:
                print("VEDIKA: Loading offline Indian female voice...")
                VoiceWorker._tts = TinyTTSOnnx.from_pretrained(model_dir)

            import time as _time
            _tts_started = _time.perf_counter()

            fd, audio_path = tempfile.mkstemp(
                prefix="vedika_voice_",
                suffix=".wav"
            )
            os.close(fd)

            wav = VoiceWorker._tts.synthesize(
                self.text,
                voice="female"
            )

            VoiceWorker._tts.save_wav(wav, audio_path)

            if not os.path.isfile(audio_path) or os.path.getsize(audio_path) == 0:
                raise RuntimeError("Indian voice model did not generate a valid WAV file.")

            print(
                "VEDIKA: Voice made in",
                round(_time.perf_counter() - _tts_started, 1), "s",
                flush=True
            )
            self.audio_ready.emit(audio_path)

        except Exception as error:

            if audio_path and os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except OSError:
                    pass

            self.error_occurred.emit(str(error))



# ==========================================
# ==========================================
# ==========================================
# VEDIKA CONTINUOUS OFFLINE WAKE LISTENER
# ==========================================

class WakeListenerWorker(QThread):

    command_ready = Signal(str)
    status_changed = Signal(str)
    error_occurred = Signal(str)
    session_ended = Signal()

    # Words Whisper often invents from background noise.
    NOISE_PHRASES = (
        "thank you", "thanks", "thank you very much",
        "thanks for watching", "you", "bye", "okay", "ok",
        "mm hmm", "hmm", "uh", "um", "oh", "so",
        "peace be to you", "thank you for watching"
    )

    def confirm_waiting(self):

        try:
            from vedika_actions import confirmation_pending
            return confirmation_pending()
        except Exception:
            return False

    def is_noise(self, normalized):

        # A short "yes" / "no" is a real answer when Vedika just asked one.
        if self.confirm_waiting() and normalized in (
            "yes", "yeah", "yep", "yup", "sure", "ok", "okay",
            "no", "nope", "nah", "cancel", "stop"
        ):
            return False

        if normalized in self.NOISE_PHRASES:
            return True

        # Whisper often invents these when it hears only background noise.
        for bit in ("subscribe", "for watching", "see you in the next",
                    "see you next time", "like and share"):
            if bit in normalized:
                return True

        return False

    def __init__(self, device=1, parent=None):
        super().__init__(parent)
        self.device = device
        self.session_active = False
        self._buffer = b""
        self._clap_times = []
        self._clap_wake = False
        self._block_count = 0
        self._session_last = 0.0
        self.stop_event = threading.Event()
        self.enabled = threading.Event()
        self.enabled.set()

    def pause(self):
        self.enabled.clear()

    def resume(self):
        self._buffer = b""
        self.enabled.set()

    def stop(self):
        self.stop_event.set()
        self.enabled.set()

    def filter_path(self, path):
        path = os.path.abspath(path).replace("\\", "/")
        return path.replace(":", r"\:")

    def normalize_text(self, text):
        normalized = "".join(
            char if char.isalnum() or char.isspace() else " "
            for char in text.lower()
        )
        return " ".join(normalized.split())

    def fw_transcribe(self, audio_bytes, is_command, long_clip):

        import re

        name = "small.en" if (is_command and long_clip) else "base.en"
        fw_model = get_fw_model(name)

        audio = (
            np.frombuffer(audio_bytes, dtype=np.int16)
            .astype(np.float32) / 32768.0
        )

        segments, _info = fw_model.transcribe(
            audio,
            language="en",
            beam_size=1,
            temperature=0.0,
            initial_prompt=(
                FW_COMMAND_PROMPT if is_command else FW_WAKE_PROMPT
            ),
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            no_speech_threshold=0.6
        )

        text = " ".join(seg.text.strip() for seg in segments).strip()

        # If Whisper only repeats our hint, it heard nothing real.
        flat = re.sub(r"[^a-z ]", "", text.lower())
        if (
            flat.startswith("the assistant is named")
            or flat.startswith("vedika youtube facebook")
        ):
            return ""

        return self.clean_transcript(text)

    def transcribe_with_whisper(self, audio_bytes, model=None):

        wav_file = None
        text_file = None

        if self.is_silent(audio_bytes):
            return ""

        import time as _time

        # 16000 samples/second * 2 bytes = 32000 bytes per second
        seconds = len(audio_bytes) / 32000.0

        is_command = model is not None
        long_clip = seconds > FAST_COMMAND_SECONDS

        if (
            model == COMMAND_WHISPER_MODEL
            and model != WHISPER_MODEL
            and seconds <= FAST_COMMAND_SECONDS
        ):
            model = None

        # Preferred: faster-whisper (if installed and working).
        if FASTER_WHISPER_OK and not getattr(self, "_fw_broken", False):
            try:
                _fw_started = _time.perf_counter()
                text = self.fw_transcribe(
                    audio_bytes, is_command, long_clip
                )
                print(
                    "VEDIKA: faster-whisper took",
                    round(_time.perf_counter() - _fw_started, 1),
                    "s for a", round(seconds, 1), "s clip",
                    flush=True
                )
                return text
            except Exception as error:
                print(
                    "VEDIKA: faster-whisper problem, using the old "
                    "method:", error, flush=True
                )
                self._fw_broken = True

        _started = _time.perf_counter()

        try:
            wav_handle = tempfile.NamedTemporaryFile(
                suffix=".wav", delete=False
            )
            wav_file = wav_handle.name
            wav_handle.close()

            text_handle = tempfile.NamedTemporaryFile(
                suffix=".txt", delete=False
            )
            text_file = text_handle.name
            text_handle.close()

            with wave.open(wav_file, "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(SAMPLE_RATE)
                audio.writeframes(audio_bytes)

            model_path = self.filter_path(model or WHISPER_MODEL)
            output_path = self.filter_path(text_file)

            whisper_filter = (
                f"whisper=model='{model_path}':"
                f"language=en:"
                f"use_gpu=false:"
                f"format=text:"
                f"destination='{output_path}'"
            )

            try:
                result = subprocess.run(
                    [
                        FFMPEG_PATH,
                        "-hide_banner",
                        "-y",
                        "-i", wav_file,
                        "-af", whisper_filter,
                        "-f", "null",
                        "NUL"
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120 if model else 45
                )
            except subprocess.TimeoutExpired:
                # The PC was too busy. Skip this clip and keep listening
                # instead of stopping the whole listener.
                print("VEDIKA: Whisper was too slow, skipping this clip.")
                return ""

            print(
                "VEDIKA: Whisper took",
                round(_time.perf_counter() - _started, 1),
                "s for a", round(seconds, 1), "s clip (",
                os.path.basename(model or WHISPER_MODEL), ")",
                flush=True
            )

            if result.returncode != 0:
                raise RuntimeError(
                    "Whisper transcription failed: "
                    + result.stderr[-1500:]
                )

            if not os.path.exists(text_file):
                return ""

            with open(text_file, "r", encoding="utf-8") as file:
                return self.clean_transcript(file.read().strip())

        finally:
            for path in (wav_file, text_file):
                if path and os.path.exists(path):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    def looks_like_name(self, word):

        import difflib

        if word in ALIAS_NAMES:
            return True

        if len(word) < 4:
            return False

        if word.startswith("v") and len(word) <= 8:
            return True

        ratio = difflib.SequenceMatcher(
            None, word, "vedika"
        ).ratio()

        if ratio >= 0.5:
            return True

        # Names that sound like "...ika / ...iko / ...ica / ...ico"
        # (Redeico, biddhika, Vadiko). A greeting is already required
        # before this word, so being generous here is safe.
        if len(word) <= 9 and word.endswith(
            ("ika", "ikah", "iko", "ica", "ico", "eka", "eko", "ika.")
        ):
            return True

        return False

    def find_wake(self, normalized):

        rest = self.find_wake_once(normalized)

        # "Hey Vedika, hey Vedika" - drop repeated wake phrases.
        while rest:
            again = self.find_wake_once(rest)
            if again is None or rest.split()[0] not in (
                "hey", "hay", "hi", "okay", "ok"
            ):
                break
            rest = again

        # Only greeting words left ("Hey Vedika! Hey") -> no command.
        if rest and all(
            w in ("hey", "hay", "hi", "okay", "ok", "hello")
            for w in rest.split()
        ):
            return ""

        return rest

    def find_wake_once(self, normalized):

        words = normalized.split()
        hellos = ("hey", "hay", "hi", "okay", "ok")
        tails = ("ka", "kah", "ca", "cah", "kaa")

        for index, word in enumerate(words[:-1]):

            if word not in hellos:
                continue

            first = words[index + 1]

            # Name split in two, like "vedi ka".
            if (
                index + 2 < len(words)
                and words[index + 2] in tails
                and len(first) >= 3
            ):
                return " ".join(words[index + 3:])

            if self.looks_like_name(first):
                return " ".join(words[index + 2:])

        return None

    def is_end(self, normalized):

        words = normalized.split()
        byes = ("goodbye", "bye", "sleep", "goodnight")

        if len(words) == 1 and words[0] in byes:
            return True

        for index, word in enumerate(words[:-1]):

            if word == "good" and words[index + 1] in ("bye", "night"):
                if (
                    index + 2 < len(words)
                    and self.looks_like_name(words[index + 2])
                ):
                    return True

            if word in byes and self.looks_like_name(words[index + 1]):
                return True

        return False

    def is_silent(self, audio_bytes, threshold=150):

        if not audio_bytes:
            return True

        samples = np.frombuffer(audio_bytes, dtype=np.int16)

        if samples.size == 0:
            return True

        volume = float(
            np.sqrt(np.mean(samples.astype(np.float32) ** 2))
        )

        return volume < threshold

    def clean_transcript(self, text):

        import re

        text = re.sub(r"\[[^\]]*\]", " ", text)
        text = re.sub(r"\([^)]*\)", " ", text)
        text = re.sub(r"[\u266a\u266b]+", " ", text)

        return " ".join(text.split())

    def count_claps(self, block):
        """How many sharp claps are in this quarter-second of audio."""

        samples = np.frombuffer(block, dtype=np.int16).astype(np.float32)
        frames = len(samples) // 160          # 10 millisecond pieces

        if frames < 4:
            return 0

        levels = np.sqrt(
            np.mean(samples[:frames * 160].reshape(frames, 160) ** 2, axis=1)
        )

        background = float(np.median(levels)) + 1.0
        loud = (levels > CLAP_MIN_LEVEL) & (levels > 6.0 * background)

        # Group neighbouring loud pieces. A clap is short (under 90 ms);
        # speech and music stay loud for longer, so they are ignored.
        claps = 0
        run = 0

        for flag in list(loud) + [False]:
            if flag:
                run += 1
            else:
                if 0 < run <= 9:
                    claps += 1
                run = 0

        return claps

    def check_double_clap(self, block):

        if not CLAP_WAKE:
            return False

        import time as _time

        now = _time.time()
        self._clap_times = [t for t in self._clap_times if now - t < 1.6]

        found = self.count_claps(block)

        # Two quick claps inside the same quarter-second.
        if found >= 2:
            self._clap_times = []
            return True

        for _ in range(found):
            self._clap_times.append(now)

        # Two claps, at least 0.15 s apart, within 1.6 seconds.
        if (
            len(self._clap_times) >= 2
            and self._clap_times[-1] - self._clap_times[0] >= 0.15
        ):
            self._clap_times = []
            return True

        return False

    def read_audio_segment(self, stream):

        new_chunks = []

        # 8 blocks x 4000 frames = 2 new seconds each time.
        for _ in range(8):

            if self.stop_event.is_set():
                return None

            audio_data, overflowed = stream.read(4000)
            new_chunks.append(bytes(audio_data))

            if self.check_double_clap(new_chunks[-1]):
                self._clap_wake = True
                break

        # Keep the last 4 seconds, so the wake phrase is never cut in half.
        self._buffer = (
            self._buffer + b"".join(new_chunks)
        )[-128000:]

        return self._buffer

    def record_command(self, stream):

        self.status_changed.emit(
            "VEDIKA AWAKE - SPEAK YOUR COMMAND"
        )

        print("VEDIKA: Listening for command...", flush=True)

        chunks = []
        speech_started = False
        waited_blocks = 0
        quiet_blocks = 0
        loud_count = 0

        # Each block is a quarter of a second. Up to 15 seconds in total.
        for _ in range(60):

            if self.stop_event.is_set():
                return None

            if not self.enabled.is_set():
                return None

            audio_data, overflowed = stream.read(4000)
            block = bytes(audio_data)
            loud = not self.is_silent(block, threshold=350)

            if loud:
                loud_count += 1

            if not speech_started:

                # Keep a short lead-in so the first word is not cut.
                chunks.append(block)
                chunks = chunks[-3:]

                if loud:
                    speech_started = True
                else:
                    waited_blocks += 1

                    # Nobody spoke for 6 seconds.
                    if waited_blocks >= 24:
                        return None

            else:

                chunks.append(block)

                if loud:
                    quiet_blocks = 0
                else:
                    quiet_blocks += 1

                # About 0.75 seconds of quiet means the sentence has ended.
                if quiet_blocks >= 3:
                    break

        # Less than about one second of real speech is just noise
        # (but a short "yes" or "no" is enough when Vedika asked a question).
        if loud_count < (1 if self.confirm_waiting() else 4):
            return None

        return b"".join(chunks)

    def run(self):
        try:
            wake_phrases = (
                "hey vedika",
                "hey vedi ka",
                "hey vedica",
                "hey vidika",
                "hey vedhika",
                "hey veda ka",
                "hey vedicol",
                "hey vedicka",
                "hey bedika",
                "hey vidica"
            )

            end_phrases = (
                "goodbye vedika",
                "good bye vedika",
                "goodbye vedi ka",
                "sleep vedika",
                "sleep vedi ka"
            )

            print("VEDIKA: Whisper wake listener starting...", flush=True)

            if FASTER_WHISPER_OK:
                try:
                    get_fw_model("base.en")
                    print("VEDIKA: faster-whisper ready.", flush=True)

                    # Load the accurate model quietly in the background.
                    threading.Thread(
                        target=lambda: get_fw_model("small.en"),
                        daemon=True
                    ).start()
                except Exception as error:
                    print(
                        "VEDIKA: faster-whisper could not load, using "
                        "the old method:", error, flush=True
                    )
                    self._fw_broken = True

            self.status_changed.emit("WAITING FOR HEY VEDIKA")

            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=4000,
                device=self.device,
                dtype="int16",
                channels=1
            ) as stream:

                print("VEDIKA: Microphone stream opened.", flush=True)

                while not self.stop_event.is_set():

                    import time as _time
                    _waited_from = _time.time()
                    self.enabled.wait()

                    if self.stop_event.is_set():
                        break

                    # Vedika was busy answering: count that as activity.
                    if _time.time() - _waited_from > 0.5:
                        self._session_last = _time.time()

                    if (
                        self.session_active
                        and _time.time() - self._session_last
                        > SESSION_TIMEOUT_SECONDS
                    ):
                        self.session_active = False
                        self.session_ended.emit()
                        self.status_changed.emit(
                            "WAITING FOR HEY VEDIKA"
                        )
                        print(
                            "VEDIKA: Nobody spoke for",
                            SESSION_TIMEOUT_SECONDS,
                            "seconds. Going back to sleep.",
                            flush=True
                        )
                        continue

                    if self.session_active:

                        audio_bytes = self.record_command(stream)

                        if not audio_bytes:
                            continue

                        self.status_changed.emit(
                            "VEDIKA PROCESSING YOUR VOICE"
                        )

                        command = self.transcribe_with_whisper(
                            audio_bytes, COMMAND_WHISPER_MODEL
                        )
                        command = self.clean_transcript(command)
                        normalized = self.normalize_text(command)

                        # If the user says "Hey Vedika" again, ignore
                        # that part and keep only what follows it.
                        rest = self.find_wake(normalized)
                        if rest is not None:
                            command = rest
                            normalized = rest

                        if self.is_noise(normalized):
                            command = ""
                            normalized = ""

                        print(
                            "WHISPER SESSION HEARD:",
                            repr(command),
                            flush=True
                        )

                        if self.is_end(normalized):
                            self.session_active = False
                            self.session_ended.emit()
                            self.status_changed.emit(
                                "WAITING FOR HEY VEDIKA"
                            )
                            continue

                        if command and self.enabled.is_set():
                            self._session_last = _time.time()
                            self.enabled.clear()
                            self.command_ready.emit(command)
                        else:
                            self.status_changed.emit(
                                "VEDIKA SESSION ACTIVE - LISTENING"
                            )

                        continue

                    audio_bytes = self.read_audio_segment(stream)

                    if audio_bytes is None:
                        break

                    if not self.enabled.is_set():
                        continue

                    if self._clap_wake:

                        self._clap_wake = False
                        remainder = ""

                        print(
                            "VEDIKA: DOUBLE CLAP heard. Waking up.",
                            flush=True
                        )

                    else:

                        spoken = self.transcribe_with_whisper(audio_bytes)
                        normalized = self.normalize_text(spoken)

                        print(
                            "WHISPER WAKE HEARD:",
                            repr(spoken),
                            flush=True
                        )

                        remainder = self.find_wake(normalized)

                        if remainder is None:
                            continue

                        print(
                            "VEDIKA: WAKE PHRASE MATCHED. Command part:",
                            repr(remainder),
                            flush=True
                        )

                    import time as _time
                    self._session_last = _time.time()
                    self.session_active = True
                    self._buffer = b""

                    self.status_changed.emit(
                        "VEDIKA SESSION ACTIVE"
                    )

                    if remainder:
                        self.enabled.clear()
                        self.command_ready.emit(remainder)
                        continue

                    audio_bytes = self.record_command(stream)

                    if not audio_bytes:
                        continue

                    self.status_changed.emit(
                        "VEDIKA PROCESSING YOUR VOICE"
                    )

                    command = self.transcribe_with_whisper(
                            audio_bytes, COMMAND_WHISPER_MODEL
                        )
                    command = self.clean_transcript(command)
                    normalized_command = self.normalize_text(command)

                    # If the user says "Hey Vedika" again, ignore
                    # that part and keep only what follows it.
                    rest = self.find_wake(normalized_command)
                    if rest is not None:
                        command = rest
                        normalized_command = rest

                    if self.is_noise(normalized_command):
                        command = ""
                        normalized_command = ""

                    print(
                        "WHISPER COMMAND HEARD:",
                        repr(command),
                        flush=True
                    )

                    if self.is_end(normalized_command):
                        self.session_active = False
                        self.session_ended.emit()
                        self.status_changed.emit(
                            "WAITING FOR HEY VEDIKA"
                        )
                        continue

                    if command and self.enabled.is_set():
                        self._session_last = _time.time()
                        self.enabled.clear()
                        self.command_ready.emit(command)
                    else:
                        self.status_changed.emit(
                            "VEDIKA SESSION ACTIVE - LISTENING"
                        )

        except Exception as error:
            print(
                "VEDIKA LISTENER ERROR:",
                repr(error),
                flush=True
            )
            self.error_occurred.emit(str(error))




# CENTRAL VEDIKA ORB
# ==========================================

class VEDIKAOrb(QWidget):

    def __init__(self):
        super().__init__()

        self.angle = 0
        self.pulse = 0.0
        self.state = "standby"
        self.split_amount = 0.0

        self.setMinimumSize(360, 360)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(30)

    def set_state(self, state):
        self.state = state
        self.update()

    def animate(self):

        speed = 3 if self.state == "processing" else 1

        self.angle = (self.angle + speed) % 360
        self.pulse = (self.pulse + 0.08) % (2 * math.pi)

        target = 1.0 if self.state == "processing" else 0.0
        self.split_amount += (target - self.split_amount) * 0.08

        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2
        cy = self.height() / 2

        radius = min(self.width(), self.height()) * 0.19

        # DEEP SPACE BACKGROUND

        for i in range(75):

            angle = math.radians(i * 137.5 + self.angle * 0.12)
            distance = radius * (1.9 + (i % 9) * 0.25)

            x = cx + math.cos(angle) * distance
            y = cy + math.sin(angle) * distance

            alpha = 65 + int(70 * abs(math.sin(self.pulse + i)))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(30, 150, 255, alpha))
            painter.drawEllipse(int(x), int(y), 2, 2)

        # ENERGY TUNNEL

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.angle * 0.35)

        for i in range(8):

            size = radius * (2.0 + i * 0.27)
            alpha = max(15, 100 - i * 10)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(20, 125, 230, alpha), 1))

            painter.drawEllipse(
                int(-size),
                int(-size * 0.43),
                int(size * 2),
                int(size * 0.86)
            )

        painter.restore()

        # OUTER TECHNICAL RING

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle * 0.45)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#147DCB"), 2))

        painter.drawEllipse(
            int(-radius * 2.25),
            int(-radius * 2.25),
            int(radius * 4.5),
            int(radius * 4.5)
        )

        for i in range(72):

            angle = math.radians(i * 5)
            inner = radius * (2.08 if i % 6 == 0 else 2.15)
            outer = radius * 2.25

            painter.drawLine(
                int(math.cos(angle) * inner),
                int(math.sin(angle) * inner),
                int(math.cos(angle) * outer),
                int(math.sin(angle) * outer)
            )

        painter.restore()

        # INDUSTRIAL FUSION REACTOR HOUSING

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle * 0.35)

        painter.setBrush(Qt.BrushStyle.NoBrush)

        # Heavy outer reactor casing
        painter.setPen(QPen(QColor("#31536A"), 7))
        painter.drawEllipse(
            int(-radius * 1.55),
            int(-radius * 1.55),
            int(radius * 3.1),
            int(radius * 3.1)
        )

        # Inner metallic housing
        painter.setPen(QPen(QColor("#168DDB"), 3))
        painter.drawEllipse(
            int(-radius * 1.42),
            int(-radius * 1.42),
            int(radius * 2.84),
            int(radius * 2.84)
        )

        # Mechanical segmented outer plates
        for i in range(16):

            painter.save()
            painter.rotate(i * 22.5)

            painter.setBrush(QColor("#10283B"))
            painter.setPen(QPen(QColor("#36B9FF"), 2))

            painter.drawRoundedRect(
                int(-radius * 0.16),
                int(-radius * 1.72),
                int(radius * 0.32),
                int(radius * 0.35),
                3, 3
            )

            # Small casing bolt
            painter.setBrush(QColor("#65D8FF"))
            painter.setPen(Qt.PenStyle.NoPen)

            painter.drawEllipse(
                int(-radius * 0.035),
                int(-radius * 1.63),
                int(radius * 0.07),
                int(radius * 0.07)
            )

            painter.restore()

        painter.restore()

        # ROTATING REACTOR CONTAINMENT RING

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.angle * 0.65)

        painter.setBrush(Qt.BrushStyle.NoBrush)

        painter.setPen(QPen(QColor("#55CFFF"), 5))
        painter.drawArc(
            int(-radius * 1.35),
            int(-radius * 1.35),
            int(radius * 2.7),
            int(radius * 2.7),
            15 * 16,
            130 * 16
        )

        painter.setPen(QPen(QColor("#147BC5"), 5))
        painter.drawArc(
            int(-radius * 1.35),
            int(-radius * 1.35),
            int(radius * 2.7),
            int(radius * 2.7),
            195 * 16,
            130 * 16
        )

        painter.restore()

        # REACTOR ENERGY CHANNELS

        painter.save()
        painter.translate(cx, cy)

        for i in range(8):

            painter.save()
            painter.rotate(i * 45)

            painter.setPen(
                QPen(QColor(35, 165, 255, 180), 3)
            )

            painter.drawLine(
                int(radius * 1.05), 0,
                int(radius * 1.30), 0
            )

            painter.restore()

        painter.restore()

        for index, factor in enumerate([1.65, 1.82, 1.98]):

            painter.save()
            painter.translate(cx, cy)

            direction = 1 if index % 2 == 0 else -1
            painter.rotate(self.angle * direction * (1 + index * 0.2))
            painter.scale(1.0, 0.35 + index * 0.13)

            painter.setBrush(Qt.BrushStyle.NoBrush)

            painter.setPen(
                QPen(
                    QColor(30, 165, 255, 180 - index * 35),
                    2
                )
            )

            painter.drawEllipse(
                int(-radius * factor),
                int(-radius * factor),
                int(radius * factor * 2),
                int(radius * factor * 2)
            )

            painter.restore()

        # MECHANICAL ENERGY CIRCUIT

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle * 0.3)

        for i in range(4):

            painter.save()
            painter.rotate(i * 90)

            pulse = abs(
                math.sin(self.pulse + i * 1.2)
            )

            glow_alpha = 100 + int(pulse * 120)

            painter.setBrush(Qt.BrushStyle.NoBrush)

            painter.setPen(
                QPen(
                    QColor(25, 155, 230, 150),
                    3
                )
            )

            painter.drawLine(
                int(radius * 1.55), 0,
                int(radius * 2.05), 0
            )

            painter.drawLine(
                int(radius * 1.80), 0,
                int(radius * 1.80), int(radius * 0.16)
            )

            painter.setPen(
                QPen(
                    QColor(45, 195, 255, glow_alpha),
                    2
                )
            )

            painter.setBrush(
                QColor(8, 35, 55, 230)
            )

            painter.drawEllipse(
                int(radius * 2.00),
                int(-radius * 0.09),
                int(radius * 0.18),
                int(radius * 0.18)
            )

            painter.setBrush(
                QColor(50, 205, 255, glow_alpha)
            )

            painter.setPen(Qt.PenStyle.NoPen)

            painter.drawEllipse(
                int(radius * 2.045),
                int(-radius * 0.045),
                int(radius * 0.09),
                int(radius * 0.09)
            )

            painter.restore()

        painter.restore()
        # PLASMA ENERGY ARCS

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.angle * 1.7)

        painter.setBrush(Qt.BrushStyle.NoBrush)

        for i in range(4):

            painter.setPen(
                QPen(
                    QColor(25, 175, 255, 220 - i * 35),
                    4 if i == 0 else 2
                )
            )

            painter.drawArc(
                int(-radius * 2.05),
                int(-radius * 2.05),
                int(radius * 4.1),
                int(radius * 4.1),
                (i * 90 + self.angle * 2) * 16,
                (38 + i * 5) * 16
            )

        painter.restore()

        # CENTRAL ENERGY GLOW

        glow_strength = (
            150 + int(70 * abs(math.sin(self.pulse)))
            if self.state == "processing"
            else 65
        )

        glow = QRadialGradient(cx, cy, radius * 2.1)

        glow.setColorAt(0.0, QColor(0, 110, 255, 0))
        glow.setColorAt(0.55, QColor(0, 130, 255, 35))
        glow.setColorAt(0.78, QColor(0, 150, 255, glow_strength))
        glow.setColorAt(1.0, QColor(0, 80, 255, 0))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)

        painter.drawEllipse(
            int(cx - radius * 2.1),
            int(cy - radius * 2.1),
            int(radius * 4.2),
            int(radius * 4.2)
        )

        # CENTRAL BLACK MECHANICAL CORE

        gradient = QRadialGradient(
            cx - radius * 0.35,
            cy - radius * 0.4,
            radius * 1.5
        )

        gradient.setColorAt(0.0, QColor("#245678"))
        gradient.setColorAt(0.35, QColor("#0A263B"))
        gradient.setColorAt(0.75, QColor("#020A12"))
        gradient.setColorAt(1.0, QColor("#000000"))

        painter.setBrush(gradient)
        painter.setPen(QPen(QColor("#25AFFF"), 3))

        painter.drawEllipse(
            int(cx - radius),
            int(cy - radius),
            int(radius * 2),
            int(radius * 2)
        )

        # CORE INNER ROTATING RING

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.angle * 2)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#39C8FF"), 3))

        painter.drawArc(
            int(-radius * 0.82),
            int(-radius * 0.82),
            int(radius * 1.64),
            int(radius * 1.64),
            20 * 16,
            250 * 16
        )

        painter.restore()

        # CENTRAL LIGHT REFLECTION

        painter.setPen(QPen(QColor(40, 185, 255, 210), 3))

        painter.drawArc(
            int(cx - radius + 5),
            int(cy - radius + 5),
            int(radius * 2 - 10),
            int(radius * 2 - 10),
            210 * 16,
            110 * 16
        )

        painter.end()# ==========================================
# MAIN VEDIKA WINDOW
# ==========================================

# ==========================================
# VEDIKA DEEP RADAR
# ==========================================

class DeepRadar(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.angle = 0
        self.blips = [
            (0.25, 0.30),
            (0.72, 0.22),
            (0.65, 0.70),
            (0.35, 0.78),
            (0.80, 0.48)
        ]

        self.setMinimumHeight(190)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(35)

    def animate(self):
        self.angle = (self.angle + 2) % 360
        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        cx = w / 2
        cy = h / 2
        radius = min(w, h) * 0.42

        painter.setPen(QPen(QColor(20, 100, 130, 100), 1))

        for i in range(1, 5):
            r = radius * i / 4
            painter.drawEllipse(
                int(cx-r), int(cy-r),
                int(r*2), int(r*2)
            )

        painter.drawLine(
            int(cx-radius), int(cy),
            int(cx+radius), int(cy)
        )

        painter.drawLine(
            int(cx), int(cy-radius),
            int(cx), int(cy+radius)
        )

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self.angle)

        sweep = QPainterPath()
        sweep.moveTo(0, 0)
        sweep.lineTo(radius, 0)
        sweep.lineTo(
            radius * 0.92,
            radius * 0.30
        )
        sweep.closeSubpath()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(30, 180, 230, 35))
        painter.drawPath(sweep)

        painter.setPen(
            QPen(QColor(60, 220, 255, 200), 2)
        )
        painter.drawLine(0, 0, int(radius), 0)

        painter.restore()

        for x, y in self.blips:
            px = cx + (x - 0.5) * radius * 2
            py = cy + (y - 0.5) * radius * 2

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(60, 235, 255, 220))
            painter.drawEllipse(
                int(px-3), int(py-3), 6, 6
            )

        painter.end()


# ==========================================
# VEDIKA AUDIO INTELLIGENCE
# ==========================================

class AudioIntelligence(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.phase = 0
        self.bars = [
            0.35, 0.65, 0.45, 0.80,
            0.55, 0.95, 0.40, 0.70,
            0.50, 0.85, 0.30, 0.60
        ]

        self.setMinimumHeight(150)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(65)

    def animate(self):
        self.phase += 1

        self.bars = [
            0.25 + 0.65 * abs(
                math.sin(
                    self.phase * 0.13 + i * 0.72
                )
            )
            for i in range(12)
        ]

        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        baseline = h * 0.72
        bar_width = max(3, w / 30)
        gap = w / 22

        painter.setPen(
            QPen(QColor(30, 100, 130, 100), 1)
        )

        painter.drawLine(
            0, int(baseline),
            w, int(baseline)
        )

        for i, value in enumerate(self.bars):

            x = gap + i * (bar_width + gap)
            bar_height = value * h * 0.58

            painter.setPen(Qt.PenStyle.NoPen)

            painter.setBrush(
                QColor(35, 190, 230, 190)
            )

            painter.drawRoundedRect(
                int(x),
                int(baseline - bar_height),
                int(bar_width),
                int(bar_height),
                3, 3
            )

        painter.setPen(
            QPen(QColor(65, 210, 240, 100), 1)
        )

        painter.drawText(
            5, 15, "FREQUENCY ANALYSIS"
        )

        painter.drawText(
            5, h - 5, "AUDIO SYSTEM  /  STANDBY"
        )

        painter.end()

# ==========================================
# VEDIKA PARTICLE UNIVERSE
# ==========================================

class ParticleUniverse(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.phase = 0
        self.setMinimumHeight(190)

        self.particles = []

        for i in range(42):
            x = (0.08 + ((i * 37) % 83) / 100)
            y = (0.08 + ((i * 53) % 83) / 100)
            self.particles.append((x, y))

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(45)

    def animate(self):
        self.phase += 1
        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        points = []

        for i, (x, y) in enumerate(self.particles):

            px = x * w + math.sin(
                self.phase * 0.025 + i
            ) * 3

            py = y * h + math.cos(
                self.phase * 0.02 + i
            ) * 3

            points.append((px, py))

        # ENERGY CONNECTIONS

        for i, (x1, y1) in enumerate(points):

            for j in range(i + 1, len(points)):

                x2, y2 = points[j]

                distance = math.hypot(
                    x2 - x1, y2 - y1
                )

                if distance < 55:

                    alpha = int(
                        75 * (1 - distance / 55)
                    )

                    painter.setPen(
                        QPen(
                            QColor(35, 170, 220, alpha),
                            1
                        )
                    )

                    painter.drawLine(
                        int(x1), int(y1),
                        int(x2), int(y2)
                    )

        # PARTICLES

        for i, (x, y) in enumerate(points):

            pulse = abs(
                math.sin(self.phase * 0.08 + i)
            )

            radius = 1.5 + pulse * 2

            painter.setPen(Qt.PenStyle.NoPen)

            painter.setBrush(
                QColor(65, 215, 255, 130 + int(pulse * 100))
            )

            painter.drawEllipse(
                int(x - radius),
                int(y - radius),
                int(radius * 2),
                int(radius * 2)
            )

        painter.end()



class CinematicHUDBackground(QWidget):

    def __init__(self):
        super().__init__()

        self.phase = 0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(45)

        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            False
        )

    def animate(self):
        self.phase += 1
        self.update()

    def paintEvent(self, event):

        painter = QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )

        w = self.width()
        h = self.height()

        painter.fillRect(
            self.rect(),
            QColor("#020204")
        )

        # DEEP SPACE ATMOSPHERE

        for layer in range(3):

            glow = QRadialGradient(
                int(w * 0.5),
                int(h * 0.48),
                int(max(w, h) * (0.22 + layer * 0.12))
            )

            glow.setColorAt(
                0.0,
                QColor(25, 95, 155, 12 - layer * 3)
            )

            glow.setColorAt(
                0.55,
                QColor(75, 35, 145, 7 - layer)
            )

            glow.setColorAt(
                1.0,
                QColor(0, 0, 0, 0)
            )

            painter.fillRect(
                self.rect(),
                glow
            )

        # DISTANT STARFIELD

        for star in range(85):

            star_x = (
                star * 197 + int(self.phase * (0.12 + star % 3 * 0.04))
            ) % max(w, 1)

            star_y = (
                star * 113 + int(
                    math.sin(self.phase * 0.008 + star) * 5
                )
            ) % max(h, 1)

            brightness = int(
                35 + 45 * abs(
                    math.sin(self.phase * 0.025 + star)
                )
            )

            painter.setPen(Qt.PenStyle.NoPen)

            painter.setBrush(
                QColor(125, 205, 255, brightness)
            )

            star_size = 1 if star % 5 else 2

            painter.drawEllipse(
                int(star_x),
                int(star_y),
                star_size,
                star_size
            )

        # TECHNICAL GRID

        painter.setPen(
            QPen(QColor(40, 150, 190, 13), 1)
        )

        for x in range(0, w, 42):
            painter.drawLine(x, 0, x, h)

        for y in range(0, h, 42):
            painter.drawLine(0, y, w, y)

        # MOVING ENERGY PARTICLES

        for i in range(24):

            x = (i * 137 + self.phase * (i % 3 + 1)) % max(w, 1)
            y = (
                i * 83
                + int(math.sin(self.phase * 0.025 + i) * 18)
            ) % max(h, 1)

            painter.setPen(Qt.PenStyle.NoPen)

            painter.setBrush(
                QColor(65, 210, 255, 45 + (i % 4) * 12)
            )

            painter.drawEllipse(
                int(x), int(y), 2, 2
            )

        # CORNER HUD MARKINGS

        painter.setBrush(Qt.BrushStyle.NoBrush)

        corners = [
            (25, 25, 1, 1),
            (w - 25, 25, -1, 1),
            (25, h - 25, 1, -1),
            (w - 25, h - 25, -1, -1)
        ]

        for x, y, dx, dy in corners:

            painter.setPen(
                QPen(QColor(50, 210, 255, 125), 2)
            )

            painter.drawLine(
                x, y, x + dx * 65, y
            )

            painter.drawLine(
                x, y, x, y + dy * 65
            )

            painter.setPen(
                QPen(QColor(150, 85, 255, 90), 1)
            )

            for tick in range(1, 6):

                painter.drawLine(
                    x + dx * tick * 12,
                    y,
                    x + dx * tick * 12,
                    y + dy * 5
                )

        # EDGE ENERGY TRACES

        painter.setPen(
            QPen(QColor(45, 190, 255, 35), 1)
        )

        painter.drawLine(0, h // 2, 18, h // 2)
        painter.drawLine(w - 18, h // 2, w, h // 2)

        painter.setPen(
            QPen(QColor(145, 75, 255, 30), 1)
        )

        painter.drawLine(w // 2, 0, w // 2, 12)
        painter.drawLine(w // 2, h - 12, w // 2, h)


        # CINEMATIC ENERGY PATHWAYS

        pulse = 0.5 + 0.5 * math.sin(self.phase * 0.045)

        for side in (0, 1):

            x = 13 if side == 0 else w - 13
            direction = 1 if side == 0 else -1

            path = QPainterPath()

            path.moveTo(x, 115)
            path.lineTo(x, h * 0.32)
            path.lineTo(
                x + direction * 18,
                h * 0.32 + 18
            )
            path.lineTo(
                x + direction * 18,
                h * 0.68
            )
            path.lineTo(x, h * 0.68 + 18)
            path.lineTo(x, h - 115)

            glow = QColor(
                50, 195, 255,
                int(12 + pulse * 15)
            )

            painter.setPen(
                QPen(glow, 5)
            )
            painter.drawPath(path)

            painter.setPen(
                QPen(
                    QColor(
                        75, 210, 255,
                        int(65 + pulse * 65)
                    ),
                    1
                )
            )
            painter.drawPath(path)

            # VIOLET ENERGY NODES

            for fraction in (0.32, 0.68):

                node_y = int(h * fraction)

                painter.setPen(
                    QPen(
                        QColor(150, 85, 255, 110),
                        1
                    )
                )

                painter.setBrush(
                    QColor(
                        120, 75, 255,
                        int(35 + pulse * 35)
                    )
                )

                painter.drawEllipse(
                    int(x - 4),
                    node_y - 4,
                    8,
                    8
                )
        # QUANTUM DATA STREAMS

        for stream in range(12):

            side = stream % 2
            base_x = 35 + (stream // 2) * 15 if side == 0 else w - 35 - (stream // 2) * 15
            offset = (self.phase * (1 + stream % 3) + stream * 83) % max(h, 1)

            for particle in range(7):

                particle_y = int((offset + particle * 38) % h)
                alpha = max(15, 125 - particle * 15)

                particle_x = base_x + int(
                    math.sin(
                        (self.phase + particle * 12 + stream * 20) * 0.025
                    ) * 5
                )

                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(45, 215, 255, alpha))

                painter.drawEllipse(
                    particle_x, particle_y,
                    3 if particle % 3 else 5,
                    3 if particle % 3 else 5
                )

                if particle % 3 == 0:
                    painter.setPen(
                        QPen(QColor(145, 85, 255, alpha), 1)
                    )
                    painter.drawLine(
                        particle_x, particle_y + 5,
                        particle_x, particle_y + 17
                    )

        # VIOLET QUANTUM PULSES

        for pulse_index in range(4):

            pulse_y = int(
                (self.phase * 2 + pulse_index * h / 4) % h
            )
            pulse_x = 22 if pulse_index % 2 == 0 else w - 22

            painter.setPen(
                QPen(QColor(155, 90, 255, 135), 1)
            )
            painter.drawLine(
                pulse_x - 9, pulse_y,
                pulse_x + 9, pulse_y
            )

            painter.setBrush(QColor(155, 90, 255, 145))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(
                pulse_x - 3, pulse_y - 3, 6, 6
            )

        # HOLOGRAPHIC COMMAND ARCHITECTURE

        painter.setBrush(Qt.NoBrush)

        # FLOATING HEXADECIMAL READOUTS

        for index in range(8):

            side_x = 105 if index % 2 == 0 else w - 105

            label_y = int(
                (index * 91 + self.phase * 0.35) % max(h, 1)
            )

            painter.setPen(
                QColor(65, 205, 235, 105)
            )

            painter.drawText(
                int(side_x),
                label_y,
                "0x" + format(
                    (index * 173 + self.phase) % 65535,
                    "04X"
                )
            )

        # CYAN HOLOGRAPHIC WAVEFORMS

        for side in (0, 1):

            wave_path = QPainterPath()

            center_x = 145 if side == 0 else w - 145
            center_y = int(h * 0.78)

            direction = 1 if side == 0 else -1

            wave_path.moveTo(
                center_x,
                center_y
            )

            for point in range(1, 45):

                wave_x = center_x + direction * point * 2

                wave_y = center_y + int(
                    math.sin(
                        point * 0.35 + self.phase * 0.045
                    ) * 12
                )

                wave_path.lineTo(
                    wave_x,
                    wave_y
                )

            painter.setPen(
                QPen(
                    QColor(45, 210, 255, 35),
                    5
                )
            )

            painter.drawPath(wave_path)

            painter.setPen(
                QPen(
                    QColor(65, 220, 255, 130),
                    1
                )
            )

            painter.drawPath(wave_path)

        # VIOLET SIGNAL INDICATORS

        for index in range(6):

            signal_x = 110 if index % 2 == 0 else w - 110

            signal_y = 125 + index * 24

            signal_alpha = int(
                65 + 65 * math.sin(
                    self.phase * 0.06 + index
                )
            )

            painter.setPen(
                QPen(
                    QColor(155, 85, 255, signal_alpha),
                    1
                )
            )

            painter.drawLine(
                signal_x,
                signal_y,
                signal_x + 18,
                signal_y
            )

            painter.setBrush(
                QColor(155, 85, 255, signal_alpha)
            )

            painter.setPen(Qt.NoPen)

            painter.drawEllipse(
                signal_x - 3,
                signal_y - 3,
                6,
                6
            )

        # 3D HOLOGRAPHIC ORBITAL NETWORK

        for side in (0, 1):

            cx = 105 if side == 0 else w - 105
            cy = int(h * 0.52)

            orbit_angle = self.phase * 0.035

            painter.setBrush(Qt.NoBrush)

            # OUTER ORBIT

            painter.save()
            painter.translate(cx, cy)
            painter.rotate(orbit_angle)

            painter.setPen(
                QPen(QColor(45, 205, 255, 65), 1)
            )

            painter.drawEllipse(-48, -22, 96, 44)

            # INNER ORBIT

            painter.rotate(65)

            painter.setPen(
                QPen(QColor(145, 85, 255, 90), 1)
            )

            painter.drawEllipse(-34, -15, 68, 30)

            painter.restore()

            # ORBITAL DATA NODES

            for node in range(4):

                angle = (
                    orbit_angle
                    + node * math.pi / 2
                )

                node_x = int(
                    cx + math.cos(angle) * 48
                )

                node_y = int(
                    cy + math.sin(angle) * 22
                )

                node_alpha = int(
                    90 + 65 * math.sin(
                        self.phase * 0.05 + node
                    )
                )

                painter.setPen(Qt.NoPen)

                painter.setBrush(
                    QColor(45, 215, 255, node_alpha)
                )

                painter.drawEllipse(
                    node_x - 3,
                    node_y - 3,
                    6,
                    6
                )

            # VIOLET CONNECTION POINTS

            for node in range(3):

                angle = (
                    -orbit_angle
                    + node * 2 * math.pi / 3
                )

                node_x = int(
                    cx + math.cos(angle) * 34
                )

                node_y = int(
                    cy + math.sin(angle) * 15
                )

                painter.setBrush(
                    QColor(155, 85, 255, 150)
                )

                painter.drawEllipse(
                    node_x - 2,
                    node_y - 2,
                    4,
                    4
                )

        painter.end()


class VedikaWindow(QMainWindow):

    def load_chat_history(self):

        try:
            with open(
                CHAT_HISTORY_FILE,
                "r",
                encoding="utf-8"
            ) as file:

                saved_history = json.load(file)

            if not isinstance(saved_history, list):
                return

            valid_messages = []

            for item in saved_history:

                if (
                    isinstance(item, dict)
                    and item.get("role") in ("user", "assistant")
                    and isinstance(item.get("content"), str)
                ):
                    valid_messages.append({
                        "role": item["role"],
                        "content": item["content"]
                    })

            self.conversation_history = (
                [self.conversation_history[0]]
                + valid_messages[-12:]
            )
            self.save_chat_history()

            print("VEDIKA: Chat history loaded.")

        except FileNotFoundError:
            print("VEDIKA: Starting a new conversation.")

        except (json.JSONDecodeError, OSError) as error:
            print("VEDIKA: Could not load chat history:", error)


    def save_chat_history(self):

        try:
            saved_history = [
                message
                for message in self.conversation_history[1:]
                if message.get("role") in ("user", "assistant")
            ][-12:]

            with open(
                CHAT_HISTORY_FILE,
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    saved_history,
                    file,
                    indent=2,
                    ensure_ascii=False
                )

            print("VEDIKA: Chat history saved.")

        except OSError as error:
            print("VEDIKA: Could not save chat history:", error)

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "VEDIKA | Personal AI"
        )

        self.resize(1200, 760)
        self.setMinimumSize(950, 620)

        self.ai_thread = None
        self.listening_thread = None

        self.voice_thread = None
        self.current_audio_file = None

        self.audio_output = QAudioOutput(self)
        self.audio_player = QMediaPlayer(self)

        self.audio_player.setAudioOutput(
            self.audio_output
        )

        self.audio_player.mediaStatusChanged.connect(
            self.cleanup_voice_file
        )

        self.conversation_history = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            }
        ]

        self.load_chat_history()

        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #020202;
                color: #E6E6E6;
                font-family: "Segoe UI";
            }

            QFrame#panel {
                background-color: transparent;
                border: none;
                border-radius: 0px;
            }

            QLabel#brand {
                color: #F2F2F2;
                font-size: 30px;
                font-weight: bold;
                letter-spacing: 5px;
            }

            QLabel#subtitle {
                color: #777777;
                font-size: 10px;
                letter-spacing: 3px;
            }

            QLabel#section {
                color: #54E8FF;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 3px;
                background-color: transparent;
                border-left: 2px solid #8B5CF6;
                padding-left: 9px;
            }

            QLabel#status {
                color: #C8C8C8;
                font-size: 13px;
            }

            QLineEdit {
                background-color: #090909;
                border: 1px solid #303030;
                border-radius: 12px;
                padding: 15px;
                color: #F0F0F0;
                font-size: 14px;
                selection-background-color: #444444;
            }

            QLineEdit:focus {
                border: 1px solid #777777;
                background-color: #101010;
            }

            QPushButton {
                background-color: #111111;
                color: #E5E5E5;
                border: 1px solid #383838;
                border-radius: 11px;
                padding: 14px 26px;
                font-weight: bold;
                letter-spacing: 2px;
            }

            QPushButton:hover {
                background-color: #202020;
                border: 1px solid #777777;
            }

            QPushButton:pressed {
                background-color: #050505;
            }

            QPushButton:disabled {
                color: #555555;
                background-color: #080808;
                border: 1px solid #202020;
            }
        """)

        root = CinematicHUDBackground()
        self.setCentralWidget(root)

        main = QVBoxLayout(root)

        main.setContentsMargins(
            25, 20, 25, 20
        )

        main.setSpacing(18)

        # HEADER

        header = QHBoxLayout()

        brand_layout = QVBoxLayout()

        brand = QLabel("V E D I K A")
        brand.setObjectName("brand")

        subtitle = QLabel(
            "PERSONAL ARTIFICIAL INTELLIGENCE"
        )

        subtitle.setObjectName("subtitle")

        brand_layout.addWidget(brand)
        brand_layout.addWidget(subtitle)

        self.clock = QLabel()

        self.clock.setStyleSheet(
            "color:#75CDE0; font-size:15px;"
        )

        header.addLayout(brand_layout)
        header.addStretch()
        header.addWidget(self.clock)

        main.addLayout(header)

        # MAIN DASHBOARD

        content = QHBoxLayout()
        content.setSpacing(20)

        # LEFT PANEL

        left = QFrame()
        left.setObjectName("panel")
        left.setFixedWidth(225)

        left_layout = QVBoxLayout(left)

        left_layout.setContentsMargins(
            18, 22, 18, 22
        )

        left_layout.addWidget(
            self.section("SYSTEM STATUS")
        )

        left_layout.addSpacing(20)

        self.add_status(
            left_layout, "CORE SYSTEM", "ONLINE"
        )

        self.add_status(
            left_layout, "AI ENGINE", "OLLAMA"
        )

        self.add_status(
            left_layout, "VOICE MODULE", "READY"
        )

        self.add_status(
            left_layout, "MEMORY", "PROTECTED"
        )

        left_layout.addStretch()

        left_layout.addWidget(
            self.section("PROJECT")
        )

        project = QLabel(
            "VEDIKA AI\nDesktop Interface"
        )

        project.setStyleSheet(
            "color:#91AAB8; font-size:12px;"
        )

        left_layout.addWidget(project)

        left_layout.addSpacing(20)
        left_layout.addWidget(
            self.section("PARTICLE UNIVERSE")
        )

        self.particle_universe = ParticleUniverse()
        left_layout.addWidget(self.particle_universe)

        # CENTER PANEL

        center = QFrame()
        center.setObjectName("panel")

        center_layout = QVBoxLayout(center)

        center_layout.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        center_layout.addWidget(
            self.section("CENTRAL PROCESSING UNIT"),
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        self.orb = VEDIKAOrb()

        center_layout.addWidget(
            self.orb,
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        self.center_status = QLabel(
            "SYSTEM STANDBY"
        )

        self.center_status.setStyleSheet(
            "color:#48DDF5; font-size:15px;"
            "letter-spacing:4px;"
        )

        center_layout.addWidget(
            self.center_status,
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        description = QLabel(
            "READY FOR YOUR COMMAND"
        )

        description.setStyleSheet(
            "color:#557889; font-size:10px;"
        )

        center_layout.addWidget(
            description,
            alignment=Qt.AlignmentFlag.AlignCenter
        )

        # RIGHT PANEL

        right = QFrame()
        right.setObjectName("panel")
        right.setFixedWidth(260)

        right_layout = QVBoxLayout(right)

        right_layout.setContentsMargins(
            18, 22, 18, 22
        )

        right_layout.addWidget(
            self.section("CONVERSATION")
        )

        right_layout.addSpacing(20)

        self.chat_pending = False
        self.chat_notice = None

        self.chat_content = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_content)
        self.chat_layout.setContentsMargins(8, 10, 8, 10)
        self.chat_layout.setSpacing(12)
        self.chat_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop
        )

        self.conversation_scroll = QScrollArea()
        self.conversation_scroll.setWidgetResizable(True)
        self.conversation_scroll.setFrameShape(
            QFrame.Shape.NoFrame
        )
        self.conversation_scroll.setWidget(self.chat_content)

        right_layout.addWidget(self.conversation_scroll, 1)
        self.refresh_chat_display()

        right_layout.addSpacing(18)
        right_layout.addWidget(self.section("DEEP RADAR"))

        self.radar = DeepRadar()
        right_layout.addWidget(self.radar)

        right_layout.addSpacing(12)
        right_layout.addWidget(self.section("AUDIO INTELLIGENCE"))

        self.audio = AudioIntelligence()
        right_layout.addWidget(self.audio)

        right_layout.addStretch()

        content.addWidget(left)
        content.addWidget(center, 1)
        content.addWidget(right)

        main.addLayout(content, 1)

        # COMMAND INPUT

        bottom = QHBoxLayout()

        self.command = QLineEdit()

        self.command.setPlaceholderText(
            "Type a message to VEDIKA..."
        )

        self.send_button = QPushButton("SEND")

        self.send_button.clicked.connect(
            self.send_message
        )

        self.command.returnPressed.connect(
            self.send_message
        )

        bottom.addWidget(self.command, 1)
        bottom.addWidget(self.send_button)

        main.addLayout(bottom)

        # CLOCK

        self.update_clock()

        self.clock_timer = QTimer(self)

        self.clock_timer.timeout.connect(
            self.update_clock
        )

        self.clock_timer.start(1000)

        self._closing = False
        QTimer.singleShot(1500, self.start_listening)

    # ======================================
    # DASHBOARD FUNCTIONS
    # ======================================

    def section(self, text):

        label = QLabel(text)
        label.setObjectName("section")

        return label

    def add_status(self, layout, name, value):

        name_label = QLabel(name)

        name_label.setStyleSheet(
            "color:#718E9D; font-size:10px;"
        )

        value_label = QLabel(value)

        value_label.setStyleSheet(
            "color:#48DDBB; font-size:12px;"
        )

        layout.addWidget(name_label)
        layout.addWidget(value_label)
        layout.addSpacing(14)

    def update_clock(self):

        self.clock.setText(
            datetime.now().strftime(
                "%d %b %Y    %I:%M:%S %p"
            )
        )

    # ======================================
    # SEND MESSAGE TO LOCAL AI
    # ======================================

    # ======================================
    # VEDIKA MICROPHONE CONTROLS
    # ======================================

    def refresh_chat_display(self):

        while self.chat_layout.count():
            item = self.chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        def add_bubble(content, role="assistant", notice=False):

            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(2, 0, 2, 0)

            bubble = QLabel(content)
            bubble.setWordWrap(True)
            bubble.setMaximumWidth(210)

            if notice:
                bubble.setStyleSheet(
                    "background:#382D20;"
                    "color:#F0C58A;"
                    "border:1px solid #80613B;"
                    "border-radius:12px;"
                    "padding:10px;"
                    "font-size:12px;"
                )
            elif role == "user":
                bubble.setStyleSheet(
                    "background:#173D59;"
                    "color:#D9F0FF;"
                    "border:1px solid #2875A5;"
                    "border-radius:12px;"
                    "padding:10px;"
                    "font-size:12px;"
                )
            else:
                bubble.setStyleSheet(
                    "background:#142D35;"
                    "color:#BCE9E5;"
                    "border:1px solid #28616A;"
                    "border-radius:12px;"
                    "padding:10px;"
                    "font-size:12px;"
                )

            if role == "user":
                row_layout.addStretch(1)
                row_layout.addWidget(bubble)
            else:
                row_layout.addWidget(bubble)
                row_layout.addStretch(1)

            self.chat_layout.addWidget(row)

        messages = [
            item for item in self.conversation_history[1:]
            if (
                isinstance(item, dict)
                and item.get("role") in ("user", "assistant")
                and isinstance(item.get("content"), str)
            )
        ][-12:]

        if not messages:
            add_bubble(
                "Hello. I am ready for your command.",
                "assistant"
            )

        for item in messages:
            content = item["content"].strip()
            if content:
                add_bubble(content, item["role"])

        if self.chat_pending:
            add_bubble("Thinking...", "assistant")

        if self.chat_notice:
            add_bubble(self.chat_notice, "assistant", notice=True)

        self.chat_layout.addStretch(1)

        QTimer.singleShot(
            0,
            lambda: self.conversation_scroll.verticalScrollBar().setValue(
                self.conversation_scroll.verticalScrollBar().maximum()
            )
        )
    def start_listening(self):

        if self._closing:
            return

        if (
            self.listening_thread is not None
            and self.listening_thread.isRunning()
        ):
            return

        self.listening_thread = WakeListenerWorker(
            device=1,
            parent=self
        )

        self.listening_thread.command_ready.connect(
            self.handle_voice_command
        )
        self.listening_thread.status_changed.connect(
            self.update_listener_status
        )
        self.listening_thread.error_occurred.connect(
            self.listening_error
        )
        self.listening_thread.finished.connect(
            self.listener_finished
        )

        self.listening_thread.start()

    def update_listener_status(self, status):

        if not self._closing:
            self.center_status.setText(status)

    def is_own_voice(self, recognized_text):

        last_answer = ""

        for item in reversed(self.conversation_history):
            if item.get("role") == "assistant":
                last_answer = item.get("content", "")
                break

        def words(text):
            cleaned = "".join(
                char if char.isalnum() or char.isspace() else " "
                for char in text.lower()
            )
            return cleaned.split()

        heard = words(recognized_text)
        answer = words(last_answer)

        if len(heard) < 3 or len(answer) < 3:
            return False

        # Compare pairs of neighbouring words, so a normal question
        # that happens to share a few words is not ignored.
        heard_pairs = list(zip(heard, heard[1:]))
        answer_pairs = set(zip(answer, answer[1:]))

        matching = sum(1 for pair in heard_pairs if pair in answer_pairs)

        return matching >= 2 and matching / len(heard_pairs) >= 0.3

    def handle_voice_command(self, recognized_text):

        if self._closing:
            return

        if self.is_own_voice(recognized_text):
            print(
                "VEDIKA: Ignored my own voice:",
                repr(recognized_text),
                flush=True
            )
            self.resume_listening()
            return

        self.command.setText(recognized_text)
        self.send_message()

    def pause_listening(self):

        if self.listening_thread is not None:
            self.listening_thread.pause()

    def resume_listening(self):

        if not self._closing:
            QTimer.singleShot(2500, self._resume_listener_now)

    def _resume_listener_now(self):

        if self._closing:
            return

        if (
            self.listening_thread is not None
            and self.listening_thread.isRunning()
        ):
            self.listening_thread.resume()
        else:
            self.start_listening()

    def listening_error(self, error):

        self.center_status.setText("VOICE INPUT ERROR")
        self.chat_notice = "Voice listener error: " + str(error)
        self.refresh_chat_display()

    def listener_finished(self):

        if not self._closing:
            print("VEDIKA: Wake listener stopped.")

    def send_message(self):

        text = self.command.text().strip()

        if not text:
            return

        if (
            self.ai_thread is not None
            and self.ai_thread.isRunning()
        ):
            return

        self.pause_listening()

        self.conversation_history.append({
            "role": "user",
            "content": text
        })

        self.command.clear()

        self.conversation_history = (
            [self.conversation_history[0]]
            + self.conversation_history[1:][-12:]
        )

        self.chat_pending = True
        self.chat_notice = None
        self.refresh_chat_display()

        self.orb.set_state("processing")
        self.center_status.setText("PROCESSING COMMAND")
        self.send_button.setEnabled(False)

        self.ai_thread = AIWorker(
            self.conversation_history.copy()
        )

        self.ai_thread.response_ready.connect(
            self.handle_response
        )

        self.ai_thread.error_occurred.connect(
            self.handle_error
        )

        self.ai_thread.start()
    def handle_response(self, answer):

        self.chat_pending = False
        self.chat_notice = None

        self.conversation_history.append({
            "role": "assistant",
            "content": answer
        })

        self.save_chat_history()
        self.refresh_chat_display()

        self.orb.set_state("standby")
        self.center_status.setText("SYSTEM ONLINE")

        self.send_button.setEnabled(True)
        self.command.setFocus()

        self.speak_response(answer)
    def speak_response(self, answer):

        if (
            self.voice_thread is not None
            and self.voice_thread.isRunning()
        ):
            return

        self.voice_thread = VoiceWorker(answer, self)

        self.voice_thread.audio_ready.connect(
            self.play_voice_file
        )

        self.voice_thread.error_occurred.connect(
            self.voice_error
        )

        self.voice_thread.finished.connect(
            self.voice_finished
        )

        self.voice_thread.finished.connect(
            self.voice_thread.deleteLater
        )

        self.voice_thread.start()

    def play_voice_file(self, path):

        if self.current_audio_file:
            self.audio_player.stop()
            self.audio_player.setSource(QUrl())

            try:
                os.remove(self.current_audio_file)
            except OSError:
                pass

        self.current_audio_file = path

        self.audio_player.setSource(
            QUrl.fromLocalFile(path)
        )

        self.center_status.setText("VEDIKA SPEAKING")
        self.audio_player.play()

    def cleanup_voice_file(self, status):

        if status == QMediaPlayer.MediaStatus.EndOfMedia:

            self.audio_player.stop()
            self.audio_player.setSource(QUrl())

            if self.current_audio_file:
                try:
                    os.remove(self.current_audio_file)
                except OSError:
                    pass

                self.current_audio_file = None

            self.resume_listening()

    def voice_error(self, error):
        print("VEDIKA VOICE ERROR:", error)
        self.resume_listening()

    def voice_finished(self):
        self.voice_thread = None

    def handle_error(self, error):

        self.chat_pending = False
        self.chat_notice = str(error)

        self.refresh_chat_display()

        self.orb.set_state("standby")
        self.center_status.setText("AI CONNECTION ERROR")
        self.send_button.setEnabled(True)
        self.resume_listening()
    def closeEvent(self, event):

        self._closing = True

        if self.listening_thread is not None:
            if self.listening_thread.isRunning():
                self.listening_thread.stop()
                self.listening_thread.wait(3000)

        if (
            self.ai_thread is not None
            and self.ai_thread.isRunning()
        ):
            self.ai_thread.wait()

        self.save_chat_history()

        if (
            self.voice_thread is not None
            and self.voice_thread.isRunning()
        ):
            self.voice_thread.wait()

        self.audio_player.stop()

        if self.current_audio_file:
            try:
                os.remove(self.current_audio_file)
            except OSError:
                pass

        event.accept()


# ==========================================
# START VEDIKA DASHBOARD
# ==========================================

if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = VedikaWindow()
    window.show()

    sys.exit(app.exec())
























