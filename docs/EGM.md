# docs

## Overview
Material for the README: the demo animation and the script that records it. `record_demo.py` runs a real Hubert window against three made-up chats, clicks Allow on a held permission prompt, captures each frame and writes `demo.gif`.

## Interface
- `python docs/record_demo.py [output.gif]`: the output path defaults to `docs/demo.gif` [docs/record_demo.py:out_path].
- Uses `hubert_app.app`, `config`, `theme` and `transcripts` from the repository root (added to `sys.path`), plus `tkinter` and Pillow (`Image`, `ImageDraw`, `ImageGrab`) [docs/record_demo.py:imports].
- Replaces `hub.compute` with `rows()` (three fixed chats, `s1`–`s3`) and `hub.decide` with a stand-in that marks the prompt allowed [docs/record_demo.py:rows, hub.compute, hub.decide].
- Steps run as Tk callbacks: `start` → `settled` → `at_rest` → `done` → `build` [docs/record_demo.py:start, settled, at_rest, done, build].

## Invariants
- Never reads or writes your Hubert settings: `config.CONFIG_DIR` points at a fresh temporary folder and `Hub.save_cfg` does nothing [docs/record_demo.py:config.CONFIG_DIR, app.Hub.save_cfg].
- The window is forced to floating, muted, expanded, dark, at (120, 120) [docs/record_demo.py:hub.cfg.update].
- The GIF is 440 px wide, 128 colours without dithering, looping forever [docs/record_demo.py:build].
- `at_rest` expects a label reading "Allow" in the window and does not check for its absence [docs/record_demo.py:at_rest].

## Side Effects
- Opens a real Tk window and captures that part of the screen [docs/record_demo.py:hub.build_ui, grab].
- Sends synthetic `<Enter>` and `<Button-1>` events to the Allow button [docs/record_demo.py:at_rest].
- Writes or overwrites the GIF and prints its frame count and size [docs/record_demo.py:build].
- Leaves its temporary folder behind and exits with `os._exit(0)` [docs/record_demo.py:config.CONFIG_DIR, done].

## Verification
- Run: `python docs/record_demo.py %TEMP%\demo-check.gif` and look at the result (no automated check).
