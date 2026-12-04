"""Read a text file aloud.   pythonw hubert_speak.py <text file> <voice> [--check]

Uses Microsoft's natural online voices (edge-tts). If that is not installed or there
is no internet, falls back to the built-in Windows voice. Kill the process to stop.
While a file named <text file>.pause exists, the natural voice is paused.
"""
import asyncio
import ctypes
import json
import queue
import re
import threading
import os
import subprocess
import sys
import tempfile
import time


# the installer puts the voice library in a "lib" folder next to this script
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))


def synthesize(text, voice, out):
    """Save the speech as an mp3. Returns [seconds, sentence] marks for highlighting."""
    import edge_tts
    marks = []

    async def run():
        with open(out, "wb") as f:
            async for chunk in edge_tts.Communicate(text, voice).stream():
                if chunk["type"] == "audio":
                    f.write(chunk["data"])
                elif chunk["type"] == "SentenceBoundary":
                    marks.append([chunk["offset"] / 1e7, chunk["text"]])

    asyncio.run(run())
    if os.path.getsize(out) < 500:
        raise OSError("no audio")
    return marks


PAUSE_LIMIT = 4 * 3600      # a pause nobody comes back to ends the reader


def play(path, silent=False, pause_file=None, on_resume=None):
    """Play one mp3 to the end. While pause_file exists the sound is held; when it goes
    away again on_resume(seconds held) is called and the sound carries on."""
    mci = ctypes.windll.winmm.mciSendStringW

    def cmd(c):
        if mci(c, None, 0, None):
            raise OSError(c)

    def mode():
        buf = ctypes.create_unicode_buffer(64)
        if mci("status hubvoice mode", buf, 64, None):
            return ""
        return buf.value

    cmd('open "%s" type mpegvideo alias hubvoice' % path)
    try:
        if silent:
            cmd("setaudio hubvoice volume to 0")
        started = paused = False
        since = odd = 0
        while True:
            want = bool(pause_file) and os.path.exists(pause_file)
            if want and not paused:
                if started:
                    mci("pause hubvoice", None, 0, None)
                paused, since = True, time.time()
            elif paused and not want:
                paused = False
                if on_resume:
                    on_resume(time.time() - since)
                if started and mci("resume hubvoice", None, 0, None):
                    cmd("play hubvoice")
            if paused:
                if time.time() - since > PAUSE_LIMIT:
                    raise SystemExit(0)
            elif not started:
                cmd("play hubvoice")
                started = True
            else:
                m = mode()
                if m in ("stopped", ""):
                    break
                odd = 0 if m == "playing" else odd + 1
                if odd > 150:       # stuck in some other state for seconds
                    break
            time.sleep(0.04)
    finally:
        mci("close hubvoice", None, 0, None)


def builtin_voice(path):
    ps = ("Add-Type -AssemblyName System.Speech; "
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.Speak((Get-Content -Raw -Encoding UTF8 -LiteralPath '%s'))" % path.replace("'", "''"))
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                   creationflags=0x08000000)


def pieces(text):
    """Split into speakable pieces: a short first one so sound starts fast, then bigger ones."""
    sentences = [x for x in re.split(r"(?<=[.!?:;])\s+|\n+", text) if x.strip()]
    out, cur, limit = [], "", 160
    for sentence in sentences:
        if cur and len(cur) + len(sentence) > limit:
            out.append(cur)
            cur, limit = "", 700
        cur = (cur + " " + sentence).strip()
    if cur:
        out.append(cur)
    return out


def report(path, segments, pausable=True):
    """Tell the hub what is being spoken: one entry per piece, with its start time."""
    try:
        tmp = path + ".playing.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"segments": segments, "pausable": pausable}, f)
        os.replace(tmp, path + ".playing")
    except OSError:
        pass


def log_error():
    try:  # leave a trace so a silent failure can be diagnosed
        import traceback
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "speak.log"), "a",
                  encoding="utf-8") as log:
            log.write(traceback.format_exc() + chr(10))
    except OSError:
        pass


def main():
    path, voice = sys.argv[1], sys.argv[2]
    check = "--check" in sys.argv
    with open(path, encoding="utf-8") as f:
        text = f.read()
    parts = pieces(text)[:1] if check else pieces(text)
    ready = queue.Queue()

    def produce():      # prepares the next pieces while the current one is playing
        for i, part in enumerate(parts):
            out = os.path.join(tempfile.gettempdir(), "hubert-voice-%d-%d.mp3" % (os.getpid(), i))
            try:
                ready.put((out, synthesize(part, voice, out)))
            except Exception:
                log_error()
                ready.put(("error", i))
                return
        ready.put(None)

    threading.Thread(target=produce, daemon=True).start()
    segments, t0 = [], time.time()
    while True:
        item = ready.get()
        if item is None:
            return 0
        if item[0] == "error":
            if check:
                print("natural voice failed, see speak.log")
                return 1
            if not segments:            # nothing spoken yet: use the built-in Windows voice
                report(path, [{"start": time.time(), "marks": []}], pausable=False)
                builtin_voice(path)
            return 0
        out, marks = item
        segments.append({"start": time.time(), "marks": marks})
        report(path, segments)
        if check:
            print("first sound after %.1fs" % (time.time() - t0))
        def held(seconds):      # a pause moves this piece's sentences later
            segments[-1]["start"] += seconds
            report(path, segments)

        try:
            play(out, silent=check, pause_file=None if check else path + ".pause", on_resume=held)
        finally:
            try:
                os.remove(out)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
