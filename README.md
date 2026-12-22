# Project Vedika

A personal, mostly offline AI voice assistant for Windows, made by Abinash Kashyap.

Say **"Hey Vedika"** (or **"Hey Jarvis"**, **"Hey Computer"**, or clap twice) and talk to it.

## What it does now
- Wake word, then listens to your command until you stop talking.
- Hears you with Whisper (offline, through FFmpeg).
- Thinks with a local AI model (Ollama, `llama3.2:3b`; falls back to `llama3.2:1b`).
- Speaks with an offline Indian English voice.
- Looks up current facts on the internet (who is the PM, weather, news).
- Answers date and time from the PC clock.
- Controls the PC: open websites, programs and folders, volume, screenshot, lock, music keys.
- Types for you ("type hello world") and presses keyboard shortcuts (copy, paste, undo, save,
  new tab, close tab, switch window, scroll, refresh, zoom, enter...).
- Asks "Say yes or no" before risky actions (lock the PC, close a window, typing text).
  Change the list `CONFIRM_FOR` at the top of `vedika_actions.py` to adjust this.
- Goes back to sleep after 30 quiet seconds, or when you say "Goodbye Vedika".

## Files
| File | What it is |
|---|---|
| `start_vedika.py` | Start here. Starts Ollama if needed, then opens the dashboard. |
| `vedika_ui.py` | The dashboard, wake word, hearing, AI and speaking. |
| `vedika_actions.py` | PC control commands. Add new websites/programs in the lists at the top. |

## How to run
```
cd C:\VEDIKA
python start_vedika.py
```
Needs: Python, Ollama with `llama3.2:3b`, FFmpeg (with Whisper support), and the Whisper models
`ggml-base.en.bin` and `ggml-small.en.bin` in `C:\VEDIKA\models`.

## Private files (never in this repository)
`vedika_privacy.json`, `vedika_chat_history.json`, `vedika_memory.json` and the `models/` folder
stay on the PC only. They are listed in `.gitignore`.

## Roadmap (next)
1. Memory ("remember that my mother's birthday is 5 May")
2. Reminders
4. Start automatically with Windows
5. Optional: Google speech recognition for commands (online)

## Known limits
- 8 GB RAM PC: the AI is small, so it can be wrong about facts. Online lookup helps.
- This Windows PC blocks `faster-whisper` (Application Control), so the FFmpeg Whisper method is used.

## Credits and licence notes
- Some ideas (a fixed list of safe PC commands, a simple memory design) were inspired by the
  ULTRON project (Mark 56) by FatihMakes, licensed CC BY-NC 4.0 (attribution, non-commercial).
  No ULTRON code is copied into this repository.
- Vedika is a personal, non-commercial project.
