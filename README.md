# ccvoice

```
     .---.
    |:::::|      ___    ___  __   __   ___   (_)   ___    ___
    |:::::|     / __|  / __| \ \ / /  / _ \  | |  / __|  / _ \
  | |:::::| |  | (__  | (__   \ V /  | (_) | | | | (__  |  __/
  |  '---'  |   \___|  \___|   \_/    \___/  |_|  \___|  \___|
   '-._ _.-'
       |         talk to Claude Code, and hear it talk back
     __|__
```

English | [简体中文](README.zh-CN.md)

**Talk to Claude Code by voice: hold a hotkey to dictate (transcribed locally), and hear Claude's replies read aloud. Works in Chinese, Japanese, Spanish and English, with English tech terms mixed in.**

![ccvoice demo: /speak on, hold right Option and ask a question, the transcript is pasted into Claude Code, and the reply is read aloud](docs/demo.gif)

## What it does

ccvoice is a small macOS voice tool that adds speaking and listening to [Claude Code](https://claude.com/claude-code):

- **Speak (voice input)**: Hold a hotkey (right Option by default) anywhere and talk. When you release it, a Whisper model transcribes your speech on your Mac and pastes the text into the focused window. It isn't limited to Claude Code: it works in terminals, browsers and chat apps too. Think of it as a local dictation tool.
- **Listen (spoken replies)**: Type `/speak on` in a Claude Code session. After every reply, ccvoice turns the answer into listenable text and reads it aloud in a natural voice for your language. It stops the moment you start talking or send a new message.

It's for people who would rather talk than type, want to hear Claude's answer while looking at code, or simply speak faster than they type.

## Features

- **Your language, with English mixed in**: Use any language Whisper supports (`en`, `zh`, `ja`, `es`, `fr`, `de`, `ko`, …). Recognition is fixed to that language, with a prompt telling the model to expect English tech terms (commit, deploy, function…), the way developers actually talk. Chinese, Japanese and Spanish are hand-tuned. For any other language, ccvoice asks your Claude Code once to translate its messages and picks a native voice, then caches the result. Chinese is the most tested; the other languages have so far only been tried with synthesized speech.
- **Cleaned-up transcripts**: After transcription, ccvoice applies a correction table, drops phrases Whisper tends to invent on silence and noise (such as "Thanks for watching"), fixes punctuation (full-width next to Chinese and Japanese text), and adds a final period.
- **Natural mixed-language speech**: Replies are read with Microsoft's neural voices through edge-tts. The Chinese voices pronounce English words inside Chinese sentences clearly. We compared it with the local Kokoro model, and edge-tts was clearly better at mixed speech.
- **Fully local transcription**: On Apple Silicon it uses mlx-whisper and takes about 0.6 s per sentence. Your audio never leaves your Mac, and no API key is needed.
- **Speech-friendly cleanup**: Code blocks, tables, links and Markdown symbols are skipped. File paths are read as just the file name (`ccvoice/stt.py:20` becomes "stt.py"). Long replies are cut off with a note to read the rest on screen.
- **Streaming playback you can interrupt**: Text is split into sentences. The first one plays as soon as it's synthesized while the rest are generated in the background. Pressing the hotkey, pressing Esc or sending a new message stops playback at once.
- **Per-session switch**: `/speak on` and `/speak off` affect only the current session. Many Claude Code windows share one background process, so they never talk over each other. The setting carries over after `/clear`.
- **Always know what it's doing**: Short sounds mark the start and end of recording. A microphone icon in the menu bar turns red while recording, orange while transcribing, and back to normal when idle.
- **Free**: No sign-up, no API key, no usage fees.

## Requirements

- **macOS**. Apple Silicon (M-series) is recommended for transcription.
  - Intel Macs: switch the engine to faster-whisper (see [Configuration](#configuration)). It's slower.
  - Windows and Linux aren't supported yet: pasting and the background messaging only have macOS implementations.
- [uv](https://docs.astral.sh/uv/) for the Python environment. It installs Python 3.11 for you.
- [ffmpeg](https://ffmpeg.org/) to decode audio for playback.
- [Claude Code](https://claude.com/claude-code). Not needed if you only want dictation.
- Internet access for spoken replies. Transcription works offline, but the first run downloads a ~1.6 GB model from Hugging Face.

## Installation

There are three ways to install. Whichever you pick, you still need to grant the [macOS permissions](#macos-permissions) yourself afterwards: macOS doesn't let any script or AI do that for you.

### Option 1: let Claude Code install it

Paste this into Claude Code:

```
Clone https://github.com/fantastxu/Claude-code-voice into a folder of my choice and run its install.sh. Set its language to the one I'm writing in (create config.local.toml with language = "<code>", e.g. "zh", "ja", "fr"). Then tell me which macOS permissions I still need to grant by hand.
```

### Option 2: install script

Requires [Homebrew](https://brew.sh).

```bash
git clone https://github.com/fantastxu/Claude-code-voice.git
cd Claude-code-voice
./install.sh
```

The script installs uv and ffmpeg if they're missing, installs the Python dependencies (with faster-whisper on Intel Macs), adds the Claude Code hooks, and prints the remaining manual steps.

### Option 3: step by step

```bash
# 1. Install the tools (skip if you already have them)
brew install uv ffmpeg

# 2. Get the project; any directory works
git clone https://github.com/fantastxu/Claude-code-voice.git
cd Claude-code-voice

# 3. Install Python dependencies
uv sync

# 4. Add the hooks and the /speak commands to Claude Code
uv run python -m ccvoice --install-hooks
```

Step 4 edits `~/.claude/settings.json`. It first backs up the file as `settings.json.bak` and leaves your other hooks alone. It also adds the `/speak` and `/speak-quit` commands under `~/.claude/skills/`.

> The installed hooks point to the project's current location. If you move the folder later, run step 4 again from the new place.

## macOS permissions

Grant all three to **the terminal app that runs Claude Code** (Terminal, iTerm2, Ghostty, …):

1. **Microphone**: macOS asks the first time you record. Click Allow.
2. **Input Monitoring**: needed to listen for the global hotkey. Go to System Settings → Privacy & Security → Input Monitoring and turn on your terminal app.
3. **Accessibility** (called Device Control and Data Access on newer macOS): needed to simulate Cmd+V. Hotkey listening checks this permission too, so Input Monitoring alone isn't enough. Go to System Settings → Privacy & Security → Accessibility and turn on the same terminal app.

After changing permissions, **quit the terminal completely with Cmd+Q** and reopen it. Without Accessibility, macOS silently drops the simulated keys, so it looks like nothing was pasted.

## Quick start

1. Pick your language. The default is English; for another language, create `config.local.toml` in the project folder:
   ```toml
   language = "ja"   # any Whisper language code: zh, ja, es, fr, de, ko, ...
   ```
2. Restart Claude Code and type in a session:
   ```
   /speak on
   ```
   The first time, this starts ccvoice in the background and downloads and warms up the model, which can take a while.
3. Focus Claude Code's input box, **hold right Option, speak, and release**. The transcribed text is pasted in. Check it and press Enter to send.
4. When Claude finishes replying, you'll hear it. To interrupt, press Esc, or just hold the hotkey and start your next sentence.

## Commands in Claude Code

| Command | What it does |
|---|---|
| `/speak on` | Turn on spoken replies for this session. Starts the background process if needed, and restarts it automatically if the code or your settings have changed |
| `/speak off` | Turn off spoken replies for this session. Dictation still works |
| `/speak` | Toggle spoken replies for this session |
| `/speak restart` | Restart the background process and turn on spoken replies for this session |
| `/speak-quit` | Stop the background process. Each session's setting is kept and takes effect again next time it starts |

The setting is tracked per session. It's removed when a session exits normally, carries over after `/clear`, and is cleaned up after 7 days without use if a session crashed.

## Configuration

The defaults live in [`config.toml`](config.toml) at the project root, and each setting is commented there. Put your own changes in `config.local.toml` next to it, using the same format: it's ignored by git, so updating with `git pull` never conflicts with your settings, and only the keys you write there override the defaults. After editing, run `/speak on` in Claude Code and the background process restarts with the new settings.

```toml
# config.local.toml
language = "ja"

[hotkey]
key = "f15"
```

| Setting | Description |
|---|---|
| `language` | Main language: any language code Whisper supports, e.g. `en`, `zh`, `ja`, `es`, `fr`, `de`, `ko`. Every language except `en` expects English tech terms mixed in. Each one comes with its own default prompt, voice and filters (see `ccvoice/languages.py`); the language-specific settings below fall back to these defaults when left empty. Program messages (terminal output, menu bar, `/speak` replies) also use this language. `zh`, `ja` and `es` are hand-tuned; for other languages, the first `/speak on` asks your Claude Code to translate the messages in the background (once, about 15 seconds, a small amount of your Claude usage) and picks a native edge-tts voice. Until it finishes, or if Claude isn't available, messages stay in English |
| `hotkey.key` | Trigger key, e.g. `alt_r` (right Option), `f15`, `ctrl+alt+space`. Run `uv run python -m ccvoice --detect-key` and press a key to see its name |
| `hotkey.mode` | `hold`: hold to talk, release to stop. `toggle`: press once to start, again to stop |
| `output.mode` | `paste`: paste into the focused window. `print`: only print in the terminal |
| `output.auto_enter` | Press Enter after pasting. Off by default so you can check the text first |
| `output.restore_clipboard` | Restore the previous clipboard contents after pasting |
| `feedback.start_sound` / `stop_sound` / `sound_volume` | Sounds for the start and end of recording (names from `/System/Library/Sounds`; leave empty for none) and their volume |
| `feedback.menubar` | Show the menu bar icon |
| `stt.engine` | Transcription engine: `auto` (default: mlx on Apple Silicon, faster-whisper elsewhere), `mlx`, or `faster-whisper`. Run `uv sync --extra faster` once before using faster-whisper |
| `stt.model` | Transcription model. Leave empty for the engine's default |
| `stt.initial_prompt` | Prompt for the model. Leave empty for the language's default. A value replaces the default, so keep a mention of English terms in it; adding project and command names you often say improves accuracy |
| `audio.silence_rms` | Silence threshold. Every transcription prints the measured loudness to help you tune it |
| `filter.hallucination_phrases` | Results containing any of these phrases are discarded. Each language already has its own list; these are added to it |
| `corrections` | Correction table: `"wrong" = "right"` |
| `tts.voice` / `rate` / `pitch` | Voice, speed and pitch. Leave empty for the language's default. List the voices for a language with `uv run edge-tts --list-voices \| grep ja-JP` (or `zh-CN`, `es-`, `en-US`) |
| `tts.max_chars` | Maximum characters to read; the rest is left for the screen. 0 means no limit. The default depends on the language (200 for Chinese, 250 for Japanese, 500 for Spanish and English) |

## Other commands

```bash
uv run python -m ccvoice                    # Run in the foreground (for debugging; logs go to the terminal)
uv run python -m ccvoice --file a.wav       # Transcribe an audio file instead of the microphone
uv run python -m ccvoice --say "Hello"       # Preview the voice and speed
uv run python -m ccvoice --uninstall-hooks  # Remove the hooks and /speak commands from Claude Code
```

Don't run the foreground version while the background one is running, or every utterance gets pasted twice. The background log is at `~/.cache/ccvoice/ccvoice.log`.

## How it works

```
Hold hotkey → record (sounddevice) → transcribe locally (mlx-whisper / faster-whisper) → clean up → paste

Claude finishes → Stop hook → background process (local Unix socket) → convert to listenable text
               → edge-tts streams sentence by sentence → ffmpeg decodes → playback
```

- The hook script (`ccvoice/hook.py`) uses only the Python standard library. It hands the message to the background process and exits immediately, so Claude Code never waits on it.
- `/speak on` starts the background process automatically, without a terminal window. It uses your terminal app's microphone and keyboard permissions.

## Privacy

- **Dictation is fully local**: recording and transcription happen on your Mac, and no audio is uploaded.
- **Spoken replies use Microsoft's online service**: the text of Claude's reply (with code and similar content removed) is sent to Microsoft's servers for synthesis. If that's a concern, leave spoken replies off and use dictation only.
- **One-time translation for other languages**: for languages other than `zh`, `ja`, `es` and `en`, ccvoice's own program messages (not your speech or Claude's replies) are sent once to Claude through your Claude Code to be translated, then cached.

## Known limitations

- **macOS only**, and transcription works best on Apple Silicon.
- **edge-tts is an unofficial API**: it uses the service behind Microsoft Edge's Read Aloud. It's free but could be throttled or stop working, and it isn't meant for commercial use. Nothing is read aloud without an internet connection.
- **No summaries for long replies**: only the beginning is read; the rest is on screen.
- **The menu bar icon may be hidden**: on MacBooks with a notch, a crowded menu bar can hide it behind the notch. With an external display, look in that display's menu bar.
- **Japanese writes English terms in katakana**: Whisper usually writes commit as コミット when the language is `ja`. Add entries like `"コミット" = "commit"` to `corrections` if you want English spelling.
- **Noise can cause misrecognition**: an accidental press that only records background noise occasionally produces garbage text. Raise `audio.silence_rms` if this happens.

## Troubleshooting

- **Nothing happens when I press the hotkey**: check Input Monitoring and Accessibility, then quit the terminal with Cmd+Q and reopen it. The log at `~/.cache/ccvoice/ccvoice.log` shows a hint when permission is missing.
- **Text is recognized but not pasted**: usually the Accessibility permission is missing.
- **No spoken replies**: make sure you ran `/speak on` in that session and that you're online. Right after installing the hooks, restart any Claude Code sessions that were already open.

## License

[MIT](LICENSE)
