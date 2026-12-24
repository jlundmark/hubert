"""The Hub: Hubert's one window, put together from a mixin per concern."""
import json
import os
import threading

from . import actions, config, layout, mail, state, toast, views, voice, window


class Hub(state.StateMixin, mail.MailMixin, window.WindowMixin, toast.ToastMixin, layout.LayoutMixin,
          views.ViewsMixin, voice.VoiceMixin, actions.ActionsMixin):
    """All of Hubert's state. Each mixin adds the methods for one concern and keeps no
    state of its own; everything they share is set up here."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}      # sid -> dict from the poller
        self.host_cache = {}    # (pid, start) -> programs a terminal chat runs inside
        self.hook = {}          # sid -> {"kind","msg","at"}
        self.pending = []       # permission requests / questions held for an answer
        self.handles = {}       # sid -> @handle, kept while Hubert runs
        self.seen = {}          # sid -> when the poller last saw that chat
        self.aliases = {}       # an earlier handle of a renamed chat -> sid
        self.mail = []          # messages between chats on their way (see mail.py)
        self.allowed = set()    # (from sid, to sid) pairs you allowed to message
        self.exchanges = {}     # (from sid, to sid) -> messages sent since your last prompt in "from"
        self.notes = {}         # sid -> a message waiting for you to pass on to a chat Hubert can't wake
        self.undos = {}         # sid -> [earlier drafts, undone drafts, when the last step began]
        self.undoing = False
        self.tag_reopen = False
        self.tag_pop = None     # the @ suggestions under the reply box: (window, list, handles)
        self.failed = mail.load_failed()    # ids of messages whose sender was told they did not arrive
        self.prev_status = {}
        self.unseen = set()     # finished, not looked at yet
        self.prev_state = {}
        self.colors = {}
        self.selected = None  # sid shown in the detail view
        self.confirm_end = None
        self.speaker = None     # (sid, process) while a message is read aloud
        self.speak_loading, self.speak_marker = False, ""
        self.speak_marks, self.hl_done, self.speak_stamp, self.speak_ui = [], None, 0, None
        self.foot, self.foot_h = None, 0   # the reply bar pinned under the chat view
        self.sending = None     # a reply on its way: {"sid", "text", "files", "at", "state"}
        self.refocus = False    # put the cursor back in the reply box on the next redraw
        self.speak_paused = None    # when the reading was paused
        self.speak_pausable = True  # False for the built-in Windows voice
        self.speak_from = 0         # where in the shown message the reading began
        self.speak_cue = None       # (message key, spoken offset, shown offset) picked by a click
        self.pause_file = os.path.join(config.CONFIG_DIR, "speak.txt.pause")
        self.msg_box = None     # (key, Text widget) of the message being shown
        self.msg_pos = (None, 0.0)
        self.drafts = {}
        self.attached = {}      # sid -> paths of files attached to the reply
        self.picking = False    # the + file picker is open: the tray pop-up stays meanwhile
        self.sig = None
        self.first = True
        self.show_req = False
        self.show_sid = None    # the chat a new card (permission, question, message) is on, to open it
        self.cfg = {"x": 60, "y": 60, "collapsed": False, "muted": False, "voice": 0, "theme": "auto",
                "tray": False, "anchor": "top"}
        try:
            with open(config.CONFIG_PATH, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
