# Hubert - the VS Code and Claude hub

A small always-on-top window for Windows that shows every Claude Code chat you have
open on this PC, in VS Code, in the Claude desktop app or in a terminal: which ones are
working, which are finished, and which are waiting on you. You can answer from Hubert
without hunting for the right window.

Chats in VS Code get everything. For chats in the Claude app or a terminal Hubert brings
the right window forward but cannot pick the chat inside it, so a reply is copied for you
to paste, not pasted for you.

![A chat in Hubert asks for permission, Allow is clicked, and it carries on (staged with made-up chats)](docs/demo.gif)

![Hubert's four faces: working, needs you, finished, idle](logo-preview.png)

> Hubert is an independent, unofficial project. It is not made, endorsed or supported
> by Anthropic or Microsoft. "Claude" and "Claude Code" are Anthropic's names, used
> here only to say what Hubert works with.

## What it does

- **One bot per chat**, each in its own color, named like the VS Code tab. The face
  shows the state: open eyes (working), a `!` badge (needs you), a smile (finished),
  closed eyes (idle).
- **Sorted by urgency**: needs you, finished, working, idle.
- **Alerts** when a chat starts needing you or finishes: a sound, a blink of the
  title, and in taskbar mode a small pop-up above the taskbar corner and a pulsing
  taskbar icon. The pop-up stays for about six seconds (longer while the mouse is over
  it); click it to open Hubert on that chat.
- **Permission prompts**: Allow or Deny from Hubert.
- **Questions**: pick an option and Send from Hubert.
- **Detail view**: click a chat to see its task list, recent commands and edits, and
  its last message, formatted and scrollable.
- **Read aloud**: plays the last message in a natural voice and highlights the
  sentence being spoken. Pause and Resume carry on from where it stopped. Click any
  sentence in the message to read from there: straight away while it is reading, or on
  the next start (the sentence is underlined) while it is paused or stopped.
- **Jump to the chat**: the arrow icon brings the right VS Code window forward and
  opens that exact chat.
- **End a session**: the X on a chat stops the Claude process behind it (it asks
  first; the conversation is kept).
- **Recent activity** in the chat view folds away when you click its heading.
- **Reply box**: always visible at the bottom of the chat view, whatever is scrolled
  above it. For a chat in VS Code or the Claude app, Send opens that chat, pastes your
  text, presses Enter and brings you back to Hubert, then shows "Sent" once Claude has
  taken the prompt. For a chat in a terminal it is Copy & open, and you paste it there.
  Enter is only pressed when that chat is plainly the one showing and the chat is
  not waiting on a prompt of its own; otherwise the text is pasted and you send it there.
  The text is also left on the clipboard.
  Type `@` there to pick another chat to tag from a list (arrow keys and Tab or Enter, or
  click), and Ctrl+Z / Ctrl+Y undo and redo.
- **Attachments**: paste a screenshot, a copied image or files copied in Explorer into
  the reply box with Ctrl+V, or click **+ Attach** above it to pick images (PNG, JPG,
  GIF, WebP) or `.md` and `.txt` notes. Each one is listed by name above the box, with × to drop it.
  Copied text still pastes as text. They go as each file's full path at the end of your
  reply, and the chat opens them from there, so this works in VS Code, the Claude app
  and a terminal alike. A pasted image is first saved as a PNG in
  `%USERPROFILE%\.hubert\pasted` (kept 14 days). A file outside the chat's project folder
  may make the chat ask permission to read it.
- **Prompts stay in Hubert** when you are in the same VS Code window but on another
  chat's tab; they are handed to VS Code only when you are looking at that chat.
- **Light and dark** themes, following Windows by default.
- **Two ways to show it**: a floating window you can drag anywhere and that is
  visible on every virtual desktop, or an icon by the clock that opens a popup.

## Install

Double-click **`Install Hubert.cmd`**.

Nothing else is needed. If the PC has no Python, the installer adds Python 3.12 for
the current user through `winget` (no admin rights), then:

1. copies Hubert to `%USERPROFILE%\.hubert`
2. downloads the read-aloud voice library into `%USERPROFILE%\.hubert\lib`
3. adds a "Hubert" shortcut to the Windows Startup folder and to the Start Menu (so it
   shows up in the app list and in search), and lists Hubert under Installed apps
4. adds its hooks to `%USERPROFILE%\.claude\settings.json`, saving a backup next to
   it first (`settings.json.hubert-backup-<date>`)
5. starts Hubert

Afterwards, **reload VS Code** so chats that were already open pick up the hooks.

The first time you use the arrow icon, VS Code asks "Allow 'Claude Code for VS Code'
extension to open this URI?". Tick "Do not ask me again for this extension".

Windows hides new taskbar-corner icons behind the `^` arrow. Drag the orange bot out
next to the clock if you want to see it pulse.

### Uninstall

Double-click **`Uninstall Hubert.cmd`**. It stops Hubert, removes the hooks from
`settings.json` (again with a backup), the Startup and Start Menu shortcuts, the
Installed apps entry and the `.hubert` folder.
The Uninstall button under Settings > Apps > Installed apps does the same.

If Claude is running at the time, one empty stand-in hook file is left in `.hubert`.
Chats that are already open keep calling the hook path they started with, and a missing
file would make their prompts fail. Close VS Code and the Claude app, then run the
uninstaller once more to remove it.

### Requirements

- Windows 10 or 11
- VS Code with the Claude Code extension
- Python 3 with tkinter (installed automatically if missing)
- Internet for the natural voice; without it Read aloud uses the built-in Windows
  voice

## Using it

| Control | What it does |
|---|---|
| Click a chat | Open its detail view |
| Arrow icon | Go to that chat in VS Code |
| X on a chat | End that session (asks first) |
| Gear icon | Sound alerts, theme, read-aloud voice, floating window or taskbar corner only, start with Windows, quit |
| Chevron | Collapse to just the header |
| X in the header | Quit (floating window) or hide the popup (taskbar mode) |
| Drag the header | Move it. In the lower half of the screen the list opens upward |
| Taskbar icon | Left-click opens Hubert, right-click for options |

When a permission prompt or question is waiting in Hubert and you switch to that VS
Code window yourself, Hubert hands the prompt back and it appears in VS Code as usual.
The same happens if Hubert is not running: Claude Code behaves exactly as it would
without Hubert.

## Messaging between chats

Every chat Hubert lists gets a short handle made from its title, such as
`@fix-the-invoice` (`-2`, `-3` when two clash). It is shown on the chat's card and follows
the chat's name; after a rename the old handle still works until Hubert quits.

Tag another chat in your prompt with its handle or its full name as Hubert shows it:
`@fix-the-invoice why does the export test fail?` or `@Fix the invoice export bug ...`.
When you type `@`, Claude Code opens its file list. Press Esc so it doesn't replace the tag.
The chat you typed in is told how to reach the tagged one, and it runs `hubert_send.py`,
which waits up to 8 minutes for the answer. The other chat works on the message, and its
reply comes back as the command's output. The first chat can send again after each reply,
so the two can work through a problem together. For a message that needs no answer, the
chat adds `--no-reply`: the command returns as soon as the message is delivered, and the
other chat is told nothing it says goes back.

- **Delivery.** A busy chat gets the message when it would otherwise stop: Hubert's Stop
  hook tells it to carry on with the message. An idle chat in VS Code or the Claude app
  gets it pasted in and sent, like a reply from Hubert, which briefly brings that window
  forward, opens the chat and uses the clipboard. Hubert can't pick a chat in a terminal,
  so an idle chat there, or one where the paste didn't go through, shows "needs you" with
  the message and a Copy & open button, while the sender keeps waiting. Paste the message into that chat, or give it anything else to do, and
  the message goes through and the reply comes back. If neither happens within 8
  minutes, the sender is told.
- **Approval.** The first message from one chat to another shows an Allow / Deny card on
  the receiving chat. Allow lasts until Hubert quits.
- **Limits.** Each message starts with a header saying it comes from another agent, not
  from you. A chain of messages stops at 3 chats (A to B to C to D), and a chat can't
  message one that is waiting on it. One message per pair is in flight at a time, and at
  most 10 per pair until you type a new prompt in the sending chat.
- **Errors.** The sender gets a one-line error for an unknown handle, a closed chat, a
  denied message, a timeout, or Hubert not running. It never hangs.

Chats opened before Hubert's hooks were installed or updated need a reload (in VS Code:
Developer: Reload Window) before they can receive messages.

## How it works

Hubert only reads files Claude Code already writes, plus events from hooks.

```
 VS Code chat (claude.exe)
   |  writes  ~/.claude/sessions/<pid>.json        name, folder, busy / idle
   |  writes  ~/.claude/projects/*/<session>.jsonl  transcript
   |  runs    hubert_hook.py on hook events  --->  http://127.0.0.1:47821
   v
 hubert.py + hubert_app  (the window)  --->  hubert_speak.py  (read aloud)
```

- **Which chats exist.** Every second Hubert reads `~/.claude/sessions/*.json`. It
  keeps interactive entries started by VS Code, the Claude app or a terminal
  (`entrypoint` is `claude-vscode`, `claude-desktop` or `cli`) whose process is still the
  same `claude.exe` (image name and start time are checked) and that have a transcript.
- **What a chat is doing.** From the end of the transcript Hubert takes the tab title,
  the last message, the task list, recent tool calls and any unanswered question.
- **Working / idle / finished.** `status` in the session file. A chat that goes from
  busy to idle is "finished" until you click it.
- **Needs you.** A held permission request or question from the hooks, an unanswered
  question in the transcript, or a `waitingFor` value in the session file.
- **Jumping to a chat.** Hubert finds the VS Code window whose title contains the
  workspace folder, brings it forward, then opens
  `vscode://anthropic.claude-code/open?session=<id>`. A reply is copied to the clipboard
  and pasted with Ctrl+V once that window is in front, because the extension does not fill
  `&prompt=` into a chat that is already open. In the Claude app it opens
  `claude://code/continue?session=<the app's own id>`, read from the app's record of the
  chat, and pastes once that record shows the app has switched to it.

### Hooks

The installer registers `hubert_hook.py` in `~/.claude/settings.json`:

| Event | Mode | Purpose |
|---|---|---|
| `SessionStart`, `PostToolUse`, `Notification`, `SessionEnd` | async | Status updates. Claude does not wait for them |
| `UserPromptSubmit`, `Stop` | quick, up to 5 seconds | Status updates, plus [messages between chats](#messaging-between-chats): telling a chat how to reach one it tagged, and handing a waiting message to a chat that would otherwise stop. They take about 0.2 seconds when Hubert is not running |
| `PermissionRequest` | blocking, up to 1 hour | Holds the prompt so Allow / Deny in Hubert can answer it |
| `PreToolUse` on `AskUserQuestion` | blocking, up to 1 hour | Holds the question so it can be answered in Hubert |

A blocking hook returns no decision, and the normal VS Code prompt appears, when:
Hubert is not running, the chat is not one Hubert lists, that VS Code window is
already in front, you switch to it while the prompt is held, or the turn ends.

With hooks installed, a short-lived Python process starts on every tool call in every
Claude Code session.

### Read aloud

`hubert_speak.py` splits the message into pieces (a short first one, so sound starts
after about a second and a half), turns each into speech with Microsoft's online
neural voices through the `edge-tts` library, and plays them in order. It reports when
each sentence is spoken so the window can highlight it.

**Each message you play is sent to Microsoft's speech service.** Nothing is sent
unless you press Read aloud. If the service or library is unavailable, the built-in
Windows voice is used instead and there is no highlighting.

## Files

| File | Purpose |
|---|---|
| `hubert.py` | Starts the app. Everything else is in `hubert_app\` |
| `hubert_app\` | The app itself, one module per concern (see [Code layout](#code-layout)) |
| `hubert_hook.py` | The Claude Code hook. Forwards events to the window |
| `hubert_send.py` | Sends a message to another chat and prints its reply (see [Messaging between chats](#messaging-between-chats)) |
| `hubert_speak.py` | Read aloud |
| `install.py` | Installer and uninstaller (`--hooks`, `--uninstall`) |
| `Install Hubert.cmd`, `Uninstall Hubert.cmd` | Double-click wrappers. The installer finds or installs Python |
| `README.txt` | Short instructions that travel with the installer |
| `docs
ecord_demo.py` | Records `docs\demo.gif` again after a visual change (needs Pillow) |

Installed copy and settings live in `%USERPROFILE%\.hubert`:

| File | Purpose |
|---|---|
| `config.json` | Window position, theme, voice, sound, floating or taskbar mode |
| `lib\` | The voice library (`edge-tts` and what it needs) |
| `tray_*.ico` | Taskbar icons, generated at start |
| `speak.txt`, `speak.txt.playing` | The message being read and its progress |
| `speak.log` | Written only if Read aloud hits an error |
| `hubert.log` | A line when Hubert starts and when it stops (Quit, its window closing, the installer), and any error (each different one once), including a crash. A start with no stop after it means something else ended it |

The folder is in the user profile rather than `AppData` on purpose: apps installed
from the Microsoft Store get a private copy of `AppData`, which would hide these files
from VS Code.

## Troubleshooting

- **A chat is missing.** Only chats open on this PC (VS Code, the Claude app or a
  terminal) are listed, and only once they have at least one message.
- **A permission prompt never shows in Hubert.** Reload VS Code after installing.
  Check that `~/.claude/settings.json` has a `hooks` section pointing at
  `.hubert\hubert_hook.py`.
- **A prompt seems stuck.** Click that VS Code window, or quit Hubert; the prompt
  appears in VS Code within a second or two.
- **Read aloud is silent or robotic.** Look at `%USERPROFILE%\.hubert\speak.log`.
  Re-run the installer to reinstall the voice library.
- **Hubert does not start with Windows.** Tick **Start with Windows** in the gear menu.
- **Only one copy runs.** Starting Hubert again just brings the running one forward.
  It listens on `127.0.0.1:47821`, reachable only from this PC.

## Development

Run from a checkout without installing:

```
pythonw hubert.py
```

The window works without the hooks; it then shows working, idle and finished states
only. Errors go into `%USERPROFILE%\.hubert\hubert.log`; set `HUBERT_DEBUG=1` and run
with `python` to print them to the console as well.

To test changes against the installed hooks, run `python install.py`, which copies the
files to `%USERPROFILE%\.hubert` and restarts Hubert. It leaves `settings.json` alone,
unless it finds hooks from an install made under the app's earlier name, which it
replaces. Add `--hooks` to (re)write the hooks.

Updating from an install made under the earlier name moves the settings over. While
Claude is running, the old folder is kept with a single stand-in hook file that
forwards to the new one, so chats that are already open keep working. Hubert removes
that folder on a later start, once those chats are gone.

### Code layout

Plain Python 3 and tkinter, with `ctypes` for the Windows calls. The app has no
third-party dependencies; only Read aloud uses one (`edge-tts`), which the installer
puts in its own folder.

| Module in `hubert_app` | What it holds |
|---|---|
| `config` | Paths, the port, the voice list, the debug switch |
| `theme` | Colors, icons, light and dark palettes |
| `win32` | Processes, top-level windows, key presses: every Windows call that is not the tray |
| `transcripts` | Reading a chat's transcript: title, last message, tasks, activity |
| `speech` | Turning a message into speakable text and mapping clicks to sentences |
| `widgets`, `mascot`, `tray` | The scroll area and Markdown view, the bot drawing, the taskbar icon |
| `server` | The local listener the hooks post to, and `main()` |
| `app` | The `Hub` class: all state, assembled from the mixins below |
| `state` | Polling the session files, hook events, held prompts |
| `window`, `layout`, `views`, `toast` | Building the window, the redraw loop and sizing, the list and chat views, the pop-up |
| `voice`, `actions` | Read aloud controls; opening, replying to and ending a chat |
| `mail` | Messages between chats: handles, tags, approval, delivery and replies |

`hubert_hook.py`, `hubert_speak.py`, `hubert_send.py` and `install.py` each run as their own
process. The hook, the reader and the sender stand alone on purpose: the hook starts on every tool call, so it
imports as little as possible. The installer borrows the shortcut and process helpers
from `hubert_app`, which always sits beside it.

### Checks

```
python tests/lint.py     undefined names, hidden modules, unused imports (about a second)
python tests/run.py      the integration checks (about three minutes)
python tests/run.py reply    only the checks whose file name contains "reply"
```

The integration checks are scripts, not unit tests for a CI server. They open real
windows on a spare port and send real key presses and clicks to stand-in windows, so
leave the mouse and keyboard alone while they run. Some need at least two Claude Code
chats open on the PC, and `test_reader_pause` needs the voice library (run the installer
once) and an internet connection.

Hubert relies on Claude Code details that are not a public contract: the layout of
`~/.claude/sessions/*.json`, the transcript record types, and the extension's
`vscode://` link. A Claude Code update can change them.

## Contributing

Issues and pull requests are welcome. Please run `python tests/lint.py` before sending
a change, and mention in the pull request which of the integration checks you ran.

## License

Hubert is released under the [MIT License](LICENSE).

Read aloud uses [`edge-tts`](https://github.com/rany2/edge-tts) (LGPLv3), which the
installer downloads from PyPI into `%USERPROFILE%\.hubert\lib`; it is not included in
this repository. `edge-tts` talks to Microsoft's online speech service, which has no
published terms for this use and may change or stop working; Hubert then falls back to
the built-in Windows voice.
