# hubert_app

## Overview
The Hubert desktop app: a Tk window (floating or a pop-up from the taskbar corner) that lists the open Claude Code chats, shows what each is doing, holds their permission prompts and questions, reads replies aloud, sends replies, and relays messages between chats. One class, `Hub`, is assembled from mixins; three kinds of thread share its state:

- the **Tk thread**: drawing, the 500 ms tick, keystrokes and clicks;
- **HTTP threads**: a `ThreadingHTTPServer` on `127.0.0.1:47821` that the hooks and `hubert_send.py` post to;
- the **poll thread**: reads `~/.claude/sessions/*.json` every second.

## Interface
- **Entry point**: `server.main()` [server.py:main] builds `app.Hub()`, binds the HTTP server, starts the poll and server daemon threads, builds the UI and runs `root.mainloop()`. If the port is taken it posts `/show` to the running copy and returns.
- **HTTP routes** (POST only, JSON in and out, always 200) [server.py:make_handler, H.do_POST]:
  - `/permission` → `{"decision": hub.on_hold(d, "perm")}`; `/question` → `{"decision": hub.on_hold(d, "ask")}`. A decision is `"allow"`, `"deny"`, `{"answers": {...}}` or `"pass"` [state.py:on_hold, decide, send_answers].
  - `/event` → `hub.on_event(d)`: `{"block": text}` for a Stop that must carry on with a message, `{"context": text}` for UserPromptSubmit, or `{"ok": true}` [state.py:on_event, mail.py:mail_event].
  - `/send` → `hub.on_send(d, hung_up)`: input `{from, to, text, timeout, oneway}`, output `{"reply": str}` or `{"error": str}`; blocks until the reply, delivery (one-way), or the timeout [mail.py:on_send].
  - `/show` → brings Hubert forward [server.py:H.do_POST].
- **`Hub`** [app.py:Hub] = `StateMixin, MailMixin, WindowMixin, ToastMixin, LayoutMixin, ViewsMixin, VoiceMixin, ActionsMixin`. All shared state is created in `Hub.__init__`.
  - `StateMixin` [state.py]: `poll_loop`, `poll_once`, `read_session`, `on_event`, `on_hold`, `host_in_front`, `decide`, `send_answers`, `pick`, `color_for`, `compute` (rows with `state` in `needs`/`done`/`working`/`idle`).
  - `MailMixin` [mail.py]: handles and tags (`make_handle`, `assign_handles`, `tagged`, `_match`), sending (`on_send`, `context_for`, `wrapped`), hook settling (`mail_event`), the Tk-side `mail_tick`, `leave_note`, `load_failed`. Constants `MAX_HOPS=3`, `MAX_EXCHANGES=10`, `WAIT=480`, `PASTE_WAIT=20`.
  - `ActionsMixin` [actions.py]: `select`, `open_session` (with attachments), `attach`, `pick_attachments`, `paste_attachment`, `remove_attachment`, `give_back`, `paste_mail`, `paste_when_showing`, `paste_into`, `press_enter`, `end_session`; module functions `copy_text`, `desktop_records`, `desktop_showing`.
  - `LayoutMixin` [layout.py]: `tick`/`tick_inner` (every 500 ms), `dirty`, `render`, `layout`, `fit_message`.
  - `ViewsMixin` [views.py]: `render_card`, `render_needs`, `render_detail` (returns the reply `Entry`; + Attach and the attached files above it, Ctrl+V attaches images and files), reply-box undo (`draft_changed`, `undo_draft`) and `@` suggestions (`suggest_tags`, `move_tag`, `pick_tag`, `close_tags`).
  - `WindowMixin` [window.py]: `build_ui`, tray pop-up (`tray_mode`, `show_popup`, `hide_popup`), menus, `save_cfg`, `quit`, `really_quit`.
  - `VoiceMixin` [voice.py]: read aloud (`toggle_speak`, `start_speaking`, `pause_speaking`, `resume_speaking`, `stop_speaking`, `follow_voice`).
  - `ToastMixin` [toast.py]: `show_toast`, `close_toast`, `warm_toast`.
- **Helper modules**: `attachments` (`with_attachments`, `from_clipboard`, `dib_to_png`, `save_png`, `PICK_TYPES`) [attachments.py]; `config` (paths, `PORT`, `PLACES`, `SENDABLE`, `VOICES`, `log_error`, `log_line`, `log_path`) [config.py]; `transcripts` (`read_transcript`, `transcript_path`, `tool_summary`, `workspace_base`) [transcripts.py]; `win32` (processes, windows, keystrokes, `read_clipboard`: `find_window`, `activate`, `take_focus`, `tap`, `end_process`, `kill_tree`, `is_claude_process`) [win32.py]; `speech`, `theme`, `mascot`, `widgets`, `tray.Tray` [speech.py, theme.py, mascot.py, widgets.py, tray.py].

## Invariants
- Mixins keep no state of their own; every attribute is set up in `Hub.__init__` [app.py:Hub].
- Shared state (`sessions`, `pending`, `mail`, `handles`, `hook`, ...) is read and written under `self.lock`; `MailMixin` methods marked "call with self.lock held" assume it [mail.py, state.py:poll_once]. HTTP threads only change data; widgets are touched only on the Tk thread (`mail_tick` runs from the tick and calls `paste_mail` outside the lock) [mail.py:mail_tick, layout.py:tick_inner].
- The server binds only `127.0.0.1`, and any request with an `Origin` header gets 403 [server.py:main, H.do_POST].
- A chat is listed only if its session file has an entrypoint in `config.PLACES`, a sessionId and pid, and the process is still the `claude.exe` started at `procStart` [state.py:read_session, win32.py:is_claude_process]. `end_session` re-checks the same before killing [actions.py:end_session].
- A held prompt is answered `pass` when you are already looking at that chat, when the chat stops or ends, after 3500 s, or when Hubert quits [state.py:on_hold, on_event, window.py:really_quit].
- Messages [mail.py:on_send, mail_event, mail_tick, _finish]:
  - refused for an unknown sender or target, the sender itself, a pair with a message already in flight, a target already in the chain or waiting on the sender (except messaging back the sender of a delivered one-way message), a chain longer than `MAX_HOPS`, or `MAX_EXCHANGES` per pair since the sender's last typed prompt;
  - the first message of a pair waits for Allow; Allow lasts until Hubert quits;
  - a busy chat gets it as a Stop `block`; an idle chat in `config.SENDABLE` (VS Code, Claude app) gets it pasted and sent; otherwise a "needs you" note;
  - a reply is accepted only from a Stop with `stop_hook_active` or after a paste; a one-way message returns on delivery but stays listed until that chat's turn ends;
  - the ids of messages that failed before delivery go to `failed.txt`, and a later prompt carrying one gets a context telling that chat to ignore it.
- Attachments are sent as quoted absolute paths after the reply text, never uploaded; only a pasted image is written, as a PNG under `~/.hubert/pasted`. Ctrl+V attaches only when the clipboard has files or an image and no text. A send that is not confirmed gives back both the draft and its attachments [attachments.py:with_attachments, from_clipboard, actions.py:give_back].
- In taskbar mode the pop-up hides once another window is in front, except while the + Attach file picker is open (`picking`); after the picker it takes the keyboard back [layout.py:tick_inner, actions.py:pick_attachments].
- Keystrokes are sent only to the window in front and only with no modifier held; Enter only when the target chat is plainly the one showing (for the Claude app, its own record says so) [actions.py:paste_into, press_enter, paste_when_showing]. `activate` taps Alt only when the window is not already in front [win32.py:activate].
- A user-set chat name beats a generated title; a `custom-title` beats later `ai-title`s [state.py:read_session, transcripts.py:_Reader.feed].
- Theme colors are read as `theme.X`, never imported by name, because `apply_theme` replaces them [theme.py].

## Side Effects
- **Files**: reads `~/.claude/sessions/*.json`, transcripts under `~/.claude/projects`, `~/.claude/ide/*.lock`, and the Claude app's `local_*.json` records [state.py, transcripts.py, actions.py:desktop_records]. Writes `~/.hubert/config.json`, pasted images in `~/.hubert/pasted` (deleting ones older than 14 days), `hubert.log`, `failed.txt`, `speak.txt` and tray `.ico` files [window.py:save_cfg, config.py:log_line, mail.py:_finish, voice.py:start_speaking, window.py:build_ui].
- **Network**: a listener on `127.0.0.1:47821` [server.py:main].
- **Desktop**: clipboard reads (Ctrl+V in the reply box) and writes, synthetic Ctrl+V/Enter/Alt, window activation, `vscode://` and `claude://` links opened with `os.startfile` [actions.py, win32.py:tap, activate, take_focus]. Tray icon, toasts, beeps [tray.py, toast.py, window.py:beep].
- **Processes**: ends Claude processes on request (`TerminateProcess`, `taskkill /T /F`) [win32.py:end_process, kill_tree]; starts `hubert_speak.py` for read aloud and `install.py --tidy` at start [voice.py:start_speaking, server.py:main]; PowerShell for the Startup shortcut [window.py:set_startup].
- **Logging**: under `pythonw`, uncaught errors on any thread, Tk callback errors and native crashes go to `hubert.log`; start and deliberate stops are logged [server.py:keep_a_record, main, window.py:really_quit].
- **Registry**: reads `AppsUseLightTheme` [theme.py:windows_theme].

## Verification
- Run: `python tests/run.py` (Windows desktop integration checks; see `tests/run.py` for the ones that need open chats or the network)
