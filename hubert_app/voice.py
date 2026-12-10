"""Read aloud: start, pause, resume, stop, and the sentence highlight."""
import json
import os
import re
import subprocess
import sys
import time
import tkinter as tk

from . import config, speech, theme, win32


class VoiceMixin:
    def follow_voice(self):
        self.load_voice_marks()
        self.update_speak_ui()
        self.paint_voice()
        self.root.after(200, self.follow_voice)

    def paint_voice(self):
        """Highlight the sentence being read aloud and keep it in view."""
        try:
            box = self.msg_box
            if box is not None:
                key, body = box
                idx = None
                if (self.speaker and not self.speak_loading and self.speak_marks
                        and self.speaker[0] == key[0]):
                    now = self.speak_paused or time.time()
                    idx = max((i for i, m in enumerate(self.speak_marks) if m[0] <= now + 0.15),
                              default=None)
                if (id(body), idx) != self.hl_done:
                    self.hl_done = (id(body), idx)
                    body.tag_remove("spoken", "1.0", "end")
                    span = idx is not None and speech.sentence_span(body, self.speak_marks, idx,
                                                             self.speak_from)
                    if span:
                        body.tag_add("spoken", "1.0+%dc" % span[0], "1.0+%dc" % span[1])
                        body.see("1.0+%dc" % span[1])
                        body.see("1.0+%dc" % span[0])
        except Exception:
            pass

    def stop_speaking(self):
        if self.speaker:
            try:  # the reader may have a child process, so end the whole tree
                win32.kill_tree(self.speaker[1].pid)
            except OSError:
                pass
        self.speaker, self.speak_paused = None, None
        try:
            os.remove(self.pause_file)
        except OSError:
            pass
        self.update_speak_ui()

    def end_speaking(self):
        """The Stop button: stop, and forget any place picked to read from."""
        self.speak_cue = None
        self.stop_speaking()
        self.show_cue()

    def pause_speaking(self):
        try:
            with open(self.pause_file, "w") as f:
                f.write("")
        except OSError:
            return
        self.speak_paused = time.time()
        self.update_speak_ui()

    def resume_speaking(self):
        try:
            os.remove(self.pause_file)
        except OSError:
            if os.path.exists(self.pause_file):
                return
        if self.speak_paused:       # the sentences still to come are that much later now
            held = time.time() - self.speak_paused
            for m in self.speak_marks:
                m[0] += held
        self.speak_paused = None
        self.update_speak_ui()

    def click_message(self, r, body, e):
        """A click in the message picks the sentence to read from."""
        try:
            if body.tag_ranges("sel"):
                return                  # that was a selection being dragged, not a click
            click = len(body.get("1.0", body.index("@%d,%d" % (e.x, e.y))))
            shown = body.get("1.0", "end-1c")
        except tk.TclError:
            return
        at = speech.spoken_start(shown, speech.speakable(r["tx"]["text"]), click)
        if at is None or not self.msg_box:
            return
        self.speak_cue = (self.msg_box[0], at[0], at[1])
        if self.speaker and self.speaker[0] == r["sid"] and self.speak_paused is None:
            self.start_speaking(r)      # already reading: carry on from there straight away
        else:
            self.show_cue()
            self.update_speak_ui()

    def show_cue(self):
        """Underline the sentence the next reading will start from."""
        try:
            key, body = self.msg_box
            body.tag_remove("cue", "1.0", "end")
            if self.speak_cue and self.speak_cue[0] == key:
                text = body.get("1.0", "end-1c")
                a = self.speak_cue[2]
                m = re.search(r"[.!?:;](\s|$)|\n", text[a:])
                b = a + (m.start() + 1 if m else len(text) - a)
                body.tag_add("cue", "1.0+%dc" % a, "1.0+%dc" % b)
        except (TypeError, tk.TclError):
            pass

    def update_speak_ui(self):
        """Show Read aloud / Preparing voice... / Pause / Resume on the button, without a redraw."""
        try:
            sid, btn, halt = self.speak_ui
            glyph, label = btn.parts[-2], btn.parts[-1]
            speaking = bool(self.speaker) and self.speaker[0] == sid
            cue = bool(self.speak_cue) and self.speak_cue[0][0] == sid
            stop = False
            if speaking and self.speak_loading:
                text, g, fg = "Preparing voice" + "." * (int(time.time() * 2.5) % 4), "stop", theme.COLORS["needs"]
            elif speaking and not self.speak_pausable:
                text, g, fg = "Stop", "stop", theme.ACCENT
            elif speaking and self.speak_paused is None:
                text, g, fg, stop = "Pause", "pause", theme.ACCENT, True
            elif speaking:
                text, g, fg, stop = "Read from here" if cue else "Resume", "play", theme.ACCENT, True
            else:
                text, g, fg = "Read from here" if cue else "Read aloud", "play", theme.ACCENT
            if label.cget("text") != text:
                label.config(text=text, fg=fg)
                glyph.config(text=self.G(g), fg=fg)
            if stop != bool(halt.winfo_manager()):
                if stop:
                    halt.pack(side="right", padx=(0, self.px(12)), after=btn)
                else:
                    halt.pack_forget()
        except (AttributeError, TypeError, ValueError, IndexError, tk.TclError):
            pass

    def load_voice_marks(self):
        """Pick up the reader's progress file: when each sentence is spoken."""
        if not self.speaker:
            return
        try:
            stamp = os.stat(self.speak_marker).st_mtime_ns
            if stamp == self.speak_stamp:
                return
            with open(self.speak_marker, encoding="utf-8") as f:
                info = json.load(f)
            self.speak_marks = [[seg["start"] + m[0], m[1]] for seg in info["segments"] for m in seg["marks"]]
            self.speak_pausable = info.get("pausable", True) is not False
            self.speak_stamp = stamp
            self.speak_loading = False      # sound has started
            self.update_speak_ui()
        except (OSError, ValueError, KeyError, TypeError):
            pass                            # not there yet, or still being written

    def next_voice(self):
        self.stop_speaking()
        self.cfg["voice"] = (self.cfg.get("voice", 0) + 1) % len(config.VOICES)
        self.save_cfg()
        self.dirty()

    def toggle_speak(self, r):
        """The main read-aloud button: start, pause, resume, or start from the picked place."""
        mine = bool(self.speaker) and self.speaker[0] == r["sid"]
        cue = bool(self.speak_cue) and self.speak_cue[0][0] == r["sid"]
        if mine and (self.speak_loading or not self.speak_pausable):
            self.stop_speaking()
        elif mine and self.speak_paused is None:
            self.pause_speaking()
        elif mine and not cue:
            self.resume_speaking()
        else:
            self.start_speaking(r)

    def start_speaking(self, r):
        """Read the message aloud, from the place picked by a click if there is one."""
        self.stop_speaking()
        text = speech.speakable(r["tx"]["text"])
        cue, self.speak_cue = self.speak_cue, None
        self.speak_from = 0
        if cue and cue[0] == (r["sid"], hash(r["tx"]["text"])) and text[cue[1]:].strip():
            text, self.speak_from = text[cue[1]:], cue[2]
        self.show_cue()
        if not text:
            return
        path = os.path.join(config.CONFIG_DIR, "speak.txt")
        try:
            os.makedirs(config.CONFIG_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            voice = config.VOICES[self.cfg.get("voice", 0) % len(config.VOICES)][1]
            self.speak_marker = path + ".playing"
            if os.path.exists(self.speak_marker):
                os.remove(self.speak_marker)
            self.speak_loading, self.speak_marks, self.hl_done, self.speak_stamp = True, [], None, 0
            self.speak_pausable = True
            self.speaker = (r["sid"], subprocess.Popen(
                [sys.executable, config.SPEAK_SCRIPT, path, voice], creationflags=win32.CREATE_NO_WINDOW))
        except OSError:
            self.speaker = None
        self.update_speak_ui()
