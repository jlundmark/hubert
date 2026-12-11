# Hubert Blueprint

## System Overview
Hubert is a Windows desktop companion for Claude Code. Claude Code runs Hubert's hook script on its events; the hook posts them to the Hubert app on `127.0.0.1:47821`, which shows every open chat, holds permission prompts and questions until you answer, reads replies aloud, and relays messages between chats.

```
Claude Code chat ──hook event──▶ hubert_hook.py ──POST /event, /permission, /question──▶ Hubert app (hubert_app)
                ◀─stdout JSON (decision, block, additionalContext)─┘
chat's Bash tool ─▶ hubert_send.py ──POST /send──▶ Hubert app ──Stop block or paste──▶ other chat
Hubert app ──spawns──▶ hubert_speak.py (read aloud)      install.py ──copies files, edits settings.json──▶ ~/.hubert, ~/.claude
```

## Local Interface & Invariants
- `hubert.py`: launcher; runs `hubert_app.server.main()`. Start with `pythonw hubert.py`, or `python hubert.py` to see errors [hubert.py:main].
- `hubert_hook.py`: the hook every Claude Code event runs [hubert_hook.py:main].
  - PermissionRequest → `/permission` and PreToolUse (only `AskUserQuestion`) → `/question`, each waiting up to 3550 s; every other event → `/event` with a 1.5 s read timeout. Connect timeout 0.2 s [hubert_hook.py:post, main].
  - Prints a decision only for `allow`/`deny`, answers only when there are any, `{"decision":"block","reason":...}` for a Stop that must carry on, and `additionalContext` for UserPromptSubmit [hubert_hook.py:main].
  - Prints nothing and exits 0 when Hubert is not running or anything fails, so a chat never breaks because of Hubert [hubert_hook.py:main].
- `hubert_send.py`: what a chat runs to message another [hubert_send.py:main].
  - `--from <session id> --to <@handle or name> [--timeout 480] [--no-reply] [message]`; the message comes from stdin when not given.
  - Posts `/send`; prints the reply and exits 0, or prints `Hubert: <error>` and exits 1. Connect timeout 0.5 s, so "Hubert is not running" comes back at once [hubert_send.py:main, fail].
- `hubert_speak.py <text file> <voice> [--check]`: reads a message aloud with an Edge neural voice (`edge_tts`), falling back to the built-in Windows voice only if nothing was spoken. Pauses while `<file>.pause` exists, reports progress in `<file>.playing`, and gives up after a 4 h pause [hubert_speak.py:main, synthesize, play, report, PAUSE_LIMIT].
- `install.py [--hooks | --uninstall | --tidy]` [install.py:main]:
  - copies `FILES` and `hubert_app` to `~/.hubert`, makes Start menu and Startup shortcuts, registers an uninstall entry, installs `edge-tts==7.4.2`, and restarts Hubert [install.py:copy_files, make_shortcut, register_app, download_voice, install];
  - with `--hooks`, rewrites `~/.claude/settings.json`: SessionStart, PostToolUse, Notification, SessionEnd async (10 s); UserPromptSubmit and Stop synchronous (5 s); PermissionRequest and PreToolUse (`AskUserQuestion`) up to 3600 s [install.py:edit_settings, EVENTS, QUICK];
  - removes its own hook entries before adding them, so they never duplicate; backs up `settings.json` and writes it atomically; leaves it untouched if its shape is unexpected [install.py:edit_settings];
  - while any chat is open, an old install folder is emptied but keeps a stand-in hook until those chats have ended [install.py:retire, tidy, chat_starts].
- `PORT = 47821` is written out in `hubert_hook.py` and `hubert_send.py` and taken from `hubert_app.config.PORT` elsewhere; `tests/test_port.py` checks they agree [hubert_hook.py:PORT, hubert_send.py:PORT, install.py:PORT].

## Subdirectories & System Boundaries
- hubert_app: [./hubert_app/EGM.md](./hubert_app/EGM.md) - the desktop app: HTTP listener, chat polling, window, held prompts, messaging between chats, read aloud.
- docs: [./docs/EGM.md](./docs/EGM.md) - the README demo GIF and the script that records it.

## Global Invariants
- Everything stays on this PC: the listener binds `127.0.0.1` only and refuses requests with an `Origin` header [hubert_app/server.py:main, H.do_POST].
- Hubert not running must cost a chat almost nothing: the hook gives up after a 0.2 s connect attempt and prints nothing [hubert_hook.py:post, main].
- A held prompt is never answered for you: Allow, Deny and answers come only from clicks; otherwise it passes back to Claude Code's own prompt [hubert_app/state.py:on_hold, decide].
- Messages between chats carry a header saying they come from another agent, and are bounded by 3 chats per chain, one in flight per pair, 10 per pair per typed prompt, and an Allow per pair [hubert_app/mail.py:on_send, wrapped].

## Global Side Effects
- `~/.claude/settings.json` (hooks, with backups) [install.py:edit_settings]; `~/.claude/sessions`, `projects`, `ide` (read) [hubert_app/state.py, transcripts.py].
- `~/.hubert`: installed copy, `config.json`, `hubert.log`, `failed.txt`, read-aloud files, voice library in `lib` [install.py, hubert_app].
- Windows: Startup and Start menu shortcuts, `HKCU\...\Uninstall\Hubert`, tray icon, clipboard, synthetic keystrokes and window focus, `vscode://` and `claude://` links [install.py, hubert_app/actions.py, win32.py].
- Network: localhost port 47821; Microsoft's speech service for read aloud; PyPI at install time [hubert_app/server.py, hubert_speak.py:synthesize, install.py:download_voice].

## System Verification
- Run: `python tests/run.py`
