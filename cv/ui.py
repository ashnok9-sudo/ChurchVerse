"""Operator dashboard."""
import math
import os
import platform
import threading
import time

from PySide6.QtCore import QEvent, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGraphicsOpacityEffect, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
                               QProgressBar, QPushButton, QSplitter, QVBoxLayout, QWidget)

from . import __version__, audio, books, commands, stt, web
from .detect import Detector
from .follow import Follower
from .freeshow import FreeShow
from .log import Recorder
from .refs import Ref, find_refs
from .semantic import Semantic

STYLE = """
* { font-family: "Segoe UI", "Inter", "Ubuntu", sans-serif; font-size: 13px; }
QWidget { background: transparent; color: #e6ebf5; }
QMainWindow, QWidget#root { background: #0b1020; }
QLabel#brand { font-size: 18px; font-weight: 700; color: #ffffff; }
QLabel#note { color: #8d9ab5; font-size: 12px; }
QComboBox, QLineEdit { background: #121a2f; border: 1px solid #243049; border-radius: 8px; padding: 6px 10px; min-height: 18px; }
QComboBox:hover, QLineEdit:hover { border-color: #3a4766; }
QLineEdit:focus, QComboBox:focus { border-color: #6366f1; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView { background: #121a2f; border: 1px solid #243049; selection-background-color: #4f46e5; outline: 0; }
QPushButton { background: #1b2540; border: 1px solid #243049; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #243049; }
QPushButton:pressed { background: #2e3b5e; }
QPushButton#ai { background: #16a34a; border: 0; font-weight: 600; padding: 8px 18px; }
QPushButton#ai:hover { background: #22c55e; }
QPushButton#ai[on="true"] { background: #d97706; }
QPushButton#hold:checked { background: #b45309; border: 0; font-weight: 700; color: #ffffff; padding: 5px 14px; }
QPushButton#black { background: #dc2626; border: 0; font-weight: 700; padding: 8px 18px; }
QPushButton#black:hover { background: #ef4444; }
QListWidget { background: #0f1730; border: 1px solid #243049; border-radius: 8px; padding: 4px; outline: 0; }
QListWidget::item { padding: 7px 8px; border-radius: 6px; }
QListWidget::item:hover { background: #18223d; }
QListWidget::item:selected { background: #4f46e5; color: #ffffff; }
QGroupBox { background: #101831; border: 1px solid #243049; border-radius: 12px; margin-top: 16px; padding: 12px 8px 8px 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; color: #8d9ab5; font-size: 11px; font-weight: 600; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 5px; border: 1px solid #3a4766; background: #0f1730; }
QCheckBox::indicator:checked { background: #6366f1; border-color: #818cf8; }
QProgressBar { background: #0f1730; border: 1px solid #243049; border-radius: 7px; }
QProgressBar::chunk { background: #22c55e; border-radius: 6px; }
QProgressBar[hot="warm"]::chunk { background: #f59e0b; }
QProgressBar[hot="hot"]::chunk { background: #ef4444; }
QLabel#pill { background: #121a2f; border: 1px solid #243049; border-radius: 11px; padding: 3px 12px; color: #8d9ab5; }
QLabel#pill[state="ok"] { color: #4ade80; border-color: #166534; }
QLabel#pill[state="warn"] { color: #facc15; border-color: #854d0e; }
QLabel#pill[state="bad"] { color: #f87171; border-color: #991b1b; }
QLabel#monitor { background: #000000; border: 1px solid #243049; border-radius: 14px; padding: 22px; font-size: 22px; }
QLabel#badge { border-radius: 9px; padding: 2px 10px; font-weight: 700; font-size: 11px; background: #1b2540; color: #8d9ab5; }
QLabel#badge[on="true"] { background: #dc2626; color: #ffffff; }
QLabel#heard { background: #0f1730; border: 1px solid #243049; border-radius: 10px; padding: 10px 12px; color: #93c5fd; }
QSplitter::handle { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #2a3657; border-radius: 5px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #121a2f; color: #e6ebf5; border: 1px solid #3a4766; padding: 4px 8px; }
"""


def _row(*widgets, spacing=8):
    box = QHBoxLayout()
    box.setSpacing(spacing)
    for w in widgets:
        if isinstance(w, str):
            label = QLabel(w)
            label.setObjectName("note")
            box.addWidget(label)
        elif w is None:
            box.addStretch(1)
        else:
            box.addWidget(w)
    return box


def _room_mic(label):
    label = label.lower()
    return any(k in label for k in ("microphone array", "built-in", "internal mic", "smart sound", "webcam", "stereo mix"))


def _group(title, widget):
    g = QGroupBox(title)
    lay = QVBoxLayout(g)
    lay.addWidget(widget)
    return g


def _repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Window(QMainWindow):
    # Signals carry results from background threads to the UI thread.
    fs_status = Signal(str, str)
    fs_send = Signal(bool, str)
    ai_state = Signal(int, str, str)
    ai_text = Signal(int, str, float, float, int, bool)

    def __init__(self, root, bible, settings, start_services=True):
        super().__init__()
        self.root, self.bible, self.s = root, bible, settings
        self.rec = Recorder()
        for phrase, book in dict(self.s["aliases"]).items():
            if isinstance(book, int):
                books.add_alias(phrase, book)
        self.detector = Detector(bible)
        self.follower = Follower(bible)
        self._semantic = None
        self.capture = audio.Capture()
        self.devices = []
        self.recognizer, self.session = None, 0
        self.context = None   # Ref of the chapter in the queue
        self.live = None      # Ref on screen
        self.last = None      # last Ref shown (so ← → resume after Blackout)
        self.blackout_at = 0.0
        self._cmd_at = -1e9
        self._pseq, self._pprev = None, set()
        self._meter_state = ""
        self.setWindowTitle(f"ChurchVerse {__version__}")
        self.resize(1280, 820)
        self.setStyleSheet(STYLE)
        self._build()
        self.fs_status.connect(self._on_fs_status)
        self.fs_send.connect(self._on_fs_send)
        self.ai_state.connect(self._on_ai_state)
        self.ai_text.connect(self._on_ai_text)
        self.web = web.WebViews() if start_services else None
        self.freeshow = FreeShow(settings, self.fs_status.emit, self.fs_send.emit) if start_services else None
        if self.web:
            self.urls.setText(self.web.error or
                              f"OBS: http://localhost:{self.web.port}/obs    TV: http://{web.HOSTNAME}:{self.web.port}/tv"
                              f"    Stage: http://{web.HOSTNAME}:{self.web.port}/stage")
        if start_services:
            threading.Thread(target=self._load_semantic, daemon=True).start()
        self._load_devices()
        self.meter_timer = QTimer(self, interval=40, timeout=self._tick_meter)
        self.meter_timer.start()
        QApplication.instance().installEventFilter(self)

    # ---------- layout ----------
    def _combo(self, items, current, slot):
        c = QComboBox()
        c.addItems(items)
        if current in items:
            c.setCurrentText(current)
        c.currentTextChanged.connect(slot)
        return c

    def _check(self, text, key, slot=None, tip=""):
        c = QCheckBox(text)
        c.setChecked(self.s[key])
        c.setToolTip(tip)
        c.toggled.connect(lambda v: (self.s.set(**{key: v}), slot and slot(v)))
        return c

    def _button(self, text, slot, name=None, tip=""):
        b = QPushButton(text)
        if name:
            b.setObjectName(name)
        b.setToolTip(tip)
        b.clicked.connect(lambda _=False: slot())
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def _pill(self, text="", state="idle"):
        p = QLabel(text)
        p.setObjectName("pill")
        self._set_pill(p, text, state)
        return p

    def _set_pill(self, pill, text, state):
        pill.setText(text)
        pill.setProperty("state", state)
        _repolish(pill)

    def _build(self):
        body = QWidget(objectName="root")
        self.setCentralWidget(body)
        v = QVBoxLayout(body)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(10)

        self.model_box = self._combo(stt.MODELS, self.s["model"], self._model_changed)
        self.model_box.setToolTip("base.en is more accurate; tiny.en is faster on a slow PC")
        self.device_box = QComboBox()
        self.device_box.setMinimumWidth(280)
        self.device_box.activated.connect(lambda _: self._open_device(channel=0, save=True))
        self.channel_box = QComboBox()
        self.channel_box.activated.connect(lambda i: self._open_device(channel=i, save=True))
        self.meter = QProgressBar(maximum=100, textVisible=False)
        self.meter.setFixedSize(160, 16)
        self.audio_note = QLabel("")
        self.audio_note.setObjectName("note")
        self.hold_button = QPushButton()
        self.hold_button.setObjectName("hold")
        self.hold_button.setCheckable(True)
        self.hold_button.setFocusPolicy(Qt.NoFocus)
        self.hold_button.setChecked(bool(self.s["hold"]))
        self.hold_button.setToolTip(
            "ON: the AI listens and suggests, but nothing goes on screen by itself. Click a suggestion to show it.\n"
            "OFF: the AI can put verses on screen (as set by Auto-References, Auto-Quotes, Follow the reader and Voice commands).")
        self._hold_text()
        self.hold_button.toggled.connect(self._hold_changed)
        self.ai_pill = self._pill("● AI off")
        self.ai_button = self._button("▶  Activate AI", self.toggle_ai, "ai")
        brand = QLabel("ChurchVerse")
        brand.setObjectName("brand")
        v.addLayout(_row(brand, "AI model", self.model_box, "Audio input", self.device_box, self.channel_box,
                         self.meter, self._button("⟳", lambda: self._load_devices(rescan=True), tip="Rescan inputs"),
                         None, self.ai_pill, self.ai_button,
                         self._button("■  Blackout  (Backspace)", self.blackout, "black")))
        v.addLayout(_row(self.audio_note, None, self.hold_button))

        trans = self.bible.translations
        self.primary = self._combo(trans, self.s["primary"], self._translation_changed)
        self.secondary = self._combo(["(none)"] + trans, self.s["secondary"] or "(none)", self._translation_changed)
        self.search = QLineEdit(placeholderText="Search  ( / )   e.g.  John 3 16   or   the Lord is my shepherd")
        self.search.returnPressed.connect(self.do_search)
        v.addLayout(_row("Primary", self.primary, "Secondary", self.secondary, self.search,
                         self._check("Auto-References", "auto_refs", tip="Show clearly spoken references by themselves"),
                         self._check("Auto-Quotes", "auto_quotes", tip="Show strongly matching quotes by themselves")))

        self.fs_label = self._pill("● FreeShow: not checked yet")
        self.fs_result = QLabel("")
        self.fs_result.setObjectName("note")
        v.addLayout(_row(self._check("FreeShow Auto-Find + Sync", "sync", self._sync_changed),
                         self._button("Find now", lambda: self.freeshow and self.freeshow.find()),
                         self._button("Set manually…", self.set_manual), self.fs_label, None, self.fs_result))

        v.addLayout(_row(
            self._check("Follow the reader", "follow", tip="While the pastor reads a passage, move to the verse he is reading"),
            self._check("Voice commands", "voice_cmds", tip='Say "read the next verse", "previous verse" or "take it down"'),
            self._check("Fast streaming", "streaming", tip="Catch references within ~2 seconds. Uses more CPU while he talks"),
            self._check("Meaning search", "semantic", self._semantic_toggled,
                        tip="Suggest verses by meaning, even when he quotes a different Bible version"),
            None,
            self._button("Teach a word…", self.teach, tip="Fix a book the AI keeps mishearing"),
            self._button("Copy report", self.copy_report, tip="Copies a diagnostic report to paste to support")))

        self.announce = QLineEdit(placeholderText="Public announcement (Main TV only) — Enter to show")
        self.alert = QLineEdit(placeholderText="Stage alert (pastor / team only) — Enter to show")
        for edit, key in ((self.announce, "announcement"), (self.alert, "alert")):
            edit.returnPressed.connect(lambda e=edit, k=key: self._publish(**{k: e.text().strip()}))
        v.addLayout(_row(self.announce, self._button("Clear", lambda: self._clear_bar(self.announce, "announcement")),
                         self.alert, self._button("Clear", lambda: self._clear_bar(self.alert, "alert"))))

        split = QSplitter()
        left, right = QWidget(), QWidget()
        lv, rv = QVBoxLayout(left), QVBoxLayout(right)
        lv.setContentsMargins(0, 0, 6, 0)
        rv.setContentsMargins(6, 0, 0, 0)
        self.queue = QListWidget(wordWrap=True)
        self.queue.itemClicked.connect(self._clicked)
        self.queue.itemActivated.connect(self._clicked)
        self.suggestions = QListWidget(wordWrap=True)
        self.suggestions.itemClicked.connect(self._clicked)
        self.history = QListWidget()
        self.history.itemClicked.connect(self._clicked)
        self.transcript = QListWidget(wordWrap=True)
        for lst in (self.queue, self.suggestions, self.history, self.transcript):
            lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lst.setResizeMode(QListWidget.Adjust)
        self.queue_group = _group("CHAPTER VERSE QUEUE", self.queue)
        lv.addWidget(self.queue_group, 5)
        lv.addLayout(_row(self._button("←  Previous", lambda: self.step(-1)),
                          self._button("Next  →", lambda: self.step(1))))
        lv.addWidget(_group("SUGGESTIONS AND SEARCH RESULTS  (click to show)", self.suggestions), 3)
        lv.addWidget(_group("HISTORY", self.history), 2)

        self.badge = QLabel("○ BLANK")
        self.badge.setObjectName("badge")
        self.monitor = QLabel("— blank —", objectName="monitor", alignment=Qt.AlignCenter, wordWrap=True)
        self.monitor.setTextFormat(Qt.PlainText)
        self._fx = QGraphicsOpacityEffect(self.monitor)
        self.monitor.setGraphicsEffect(self._fx)
        self._fade = QPropertyAnimation(self._fx, b"opacity", self, duration=220, startValue=0.15, endValue=1.0)
        self.heard = QLabel("AI Heard: —", objectName="heard", wordWrap=True)
        self.heard.setTextFormat(Qt.PlainText)
        self.urls = QLabel("")
        self.urls.setObjectName("note")
        self.urls.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rv.addLayout(_row(self.badge, None))
        rv.addWidget(self.monitor, 3)
        rv.addWidget(self.heard)
        rv.addWidget(_group("TRANSCRIPT", self.transcript), 2)
        rv.addWidget(self.urls)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([560, 700])
        v.addWidget(split, 1)

    # ---------- audio ----------
    def _load_devices(self, rescan=False):
        if rescan:
            self.capture.close()
            audio.rescan()
        self.devices = audio.list_inputs()
        self.device_box.clear()
        self.device_box.addItems([d["label"] for d in self.devices])
        if not self.devices:
            self.audio_note.setText("No audio inputs found. Connect one and press ⟳.")
            return
        keys = [d["key"] for d in self.devices]
        if self.s["audio_device"] in keys:
            self.device_box.setCurrentIndex(keys.index(self.s["audio_device"]))
            self._open_device(channel=self.s["audio_channel"])
        else:
            # Keep the saved choice: a virtual driver may simply not be running yet.
            self._open_device(channel=0)
            if self.s["audio_device"]:
                name = self.s["audio_device"].split("|")[0]
                self.audio_note.setText(f"⚠ Saved input '{name}' is not available. Using another one for now.")

    def _open_device(self, channel=0, save=False):
        i = self.device_box.currentIndex()
        if not 0 <= i < len(self.devices):
            return
        dev = self.devices[i]
        count = min(dev["channels"], 64)
        self.channel_box.clear()
        self.channel_box.addItems(["Ch 1+2 mix"] + [f"Ch {n} only" for n in range(1, count + 1)])
        channel = channel if 0 <= channel <= count else 0
        self.channel_box.setCurrentIndex(channel)
        try:
            note = f"Input open: {self.capture.open(dev, channel)}. Watch the green bar for sound."
            if _room_mic(dev["label"]):
                note += ("   ⚠ This looks like a built-in / room microphone: in church it also hears the band and echo. "
                         "Use the soundboard feed with the pastor's mic only.")
            self.audio_note.setText(note)
        except Exception as e:
            self.audio_note.setText(f"⚠ {e}")
        if save:
            self.s.set(audio_device=dev["key"], audio_channel=channel)

    def _tick_meter(self):
        level = self.capture.level
        db = 20 * math.log10(level) if level > 1e-4 else -80
        pct = int(max(0, min(100, (db + 60) / 60 * 100)))
        self.meter.setValue(pct)
        state = "hot" if pct > 92 else "warm" if pct > 75 else ""
        if state != self._meter_state:
            self._meter_state = state
            self.meter.setProperty("hot", state)
            _repolish(self.meter)

    # ---------- AI ----------
    def toggle_ai(self):
        if self.recognizer:
            self._stop_ai()
            return
        if not self.capture.active:
            self.heard.setText("AI Heard: choose a working audio input first.")
            return
        self.session += 1
        sid = self.session
        self.detector.reset()
        self._pseq, self._pprev = None, set()
        self.recognizer = stt.Recognizer(
            self.root, self.s["model"],
            lambda a, b: self.ai_state.emit(sid, a, b),
            lambda t, at, lag, seq, partial: self.ai_text.emit(sid, t, at, lag, seq, partial),
            streaming=lambda: self.s["streaming"])
        self.capture.sink = self.recognizer.feed
        self._ai_button(True)
        self._set_pill(self.ai_pill, "● Starting…", "warn")
        self.rec.write("ai", f"started, model {self.s['model']}")

    def _stop_ai(self):
        self.capture.sink = None
        if self.recognizer:
            self.recognizer.stop()
            self.rec.write("ai", "stopped")
        self.recognizer = None
        self.session += 1
        self._ai_button(False)
        self._set_pill(self.ai_pill, "● AI off", "idle")
        self.heard.setText("AI Heard: — (stopped)")

    def _hold_text(self):
        on = self.hold_button.isChecked()
        self.hold_button.setText("🔒  HOLD ON: AI will not go live" if on else "🔓  Hold off: AI can go live")

    def _hold_changed(self, on):
        self.s.set(hold=bool(on))
        self._hold_text()
        self._event("🔒 HOLD is ON: the AI only suggests; nothing goes on screen by itself" if on
                    else "🔓 Hold is OFF: the AI can put verses on screen again", "event")
        if self.recognizer:
            self._set_pill(self.ai_pill, self._listening(), "ok")

    def _listening(self, lag=None):
        return "● Listening" + (f" · {lag:.1f}s" if lag is not None else "") + (" · HOLD" if self.s["hold"] else "")

    def _ai_button(self, on):
        self.ai_button.setText("■  Stop AI" if on else "▶  Activate AI")
        self.ai_button.setProperty("on", "true" if on else "false")
        _repolish(self.ai_button)

    def _model_changed(self, name):
        self.s.set(model=name)
        if self.recognizer:
            self._stop_ai()
            self.toggle_ai()

    def _on_ai_state(self, sid, state, message):
        if sid != self.session:
            return
        if state == "error":
            self._stop_ai()
            self.heard.setText(f"AI Heard: {message}")
            self._set_pill(self.ai_pill, "● AI error", "bad")
            self.rec.write("error", message)
        elif state == "ready":
            self._set_pill(self.ai_pill, self._listening(), "ok")
            self.heard.setText("AI Heard: listening…")
        else:
            self.rec.write("ai", message)
            self._set_pill(self.ai_pill, f"● {message}", "warn")

    def _on_ai_text(self, sid, text, started, lag, seq, partial):
        if sid != self.session:
            return
        if partial:
            self.heard.setText(f"AI Heard: {text} …")
            self.handle_partial(text, started, seq)
            return
        advice = "close other programs or untick Fast streaming" if self.s["model"] == "tiny.en" else "try tiny.en"
        slow = f"   ⚠ {lag:.0f}s behind: {advice}" if lag > 6 else ""
        self.heard.setText(f"AI Heard: {text}{slow}")
        self._set_pill(self.ai_pill, self._listening(lag), "warn" if lag > 6 else "ok")
        self._event(text, "heard")
        self.handle_speech(text, started)

    # ---------- what to do with speech ----------
    def _plan(self, text, commit, now):
        """-> [('cmd', name) | ('follow', Ref) | ('det', Detection)]. `commit` False = nothing is remembered."""
        cmd = commands.parse(text) if self.s["voice_cmds"] else None
        if cmd:
            if commit:
                self.detector.touch(text, now)
            return [("cmd", cmd)]
        follow = self.follower.check(text, self.live) if self.s["follow"] and self.live else None
        # While he reads along, quote matching must not jump elsewhere; explicit references still work.
        feed = self.detector.feed if commit else self.detector.peek
        dets = feed(text, current=self.context, now=now, quotes=follow is None, semantic=True)
        plan = [("det", d) for d in dets]
        if follow and follow[0] == "advance" and not any(d.kind == "reference" for d in dets):
            plan.append(("follow", follow[1]))
        return plan

    @staticmethod
    def _key(item):
        kind, payload = item
        return (kind, (payload.ref, payload.kind) if kind == "det" else payload)

    def handle_partial(self, text, started, seq):
        """Speech still in progress: act only on what two consecutive reads agree on."""
        if seq != self._pseq:
            self._pseq, self._pprev = seq, set()
        plan = self._plan(text, False, time.monotonic())
        keys = {self._key(i) for i in plan}
        stable = [i for i in plan if self._key(i) in self._pprev]
        self._pprev = keys
        if stable:
            self._execute(stable, started, mark=True)

    def handle_speech(self, text, started):
        """A finished phrase."""
        self._pseq, self._pprev = None, set()
        self._execute(self._plan(text, True, time.monotonic()), started, mark=False)

    def _execute(self, plan, started, mark):
        now = time.monotonic()
        for kind, payload in plan:
            if kind == "cmd":
                if now - self._cmd_at < 2.5:
                    continue
                self._cmd_at = now
                if self.s["hold"]:
                    self._event(f"🔒 Hold: heard “{commands.LABELS[payload]}” but did nothing", "event")
                    continue
                self._event(f"🎙 Voice command: {commands.LABELS[payload]}", "event")
                {"next": lambda: self.step(1), "prev": lambda: self.step(-1), "clear": self.blackout}[payload]()
            elif kind == "follow":
                if self.s["hold"]:
                    self._suggest(payload, f"🔒 reader is here: {self._line(payload)}")
                    continue
                self._event(f"📖 Following the reader → {payload.label()}", "event")
                self.project(payload, record=False)
            else:
                d = payload
                if mark:
                    self.detector.mark([d], now)
                hold = self.s["hold"]
                auto = d.sure and self.s["auto_refs" if d.kind == "reference" else "auto_quotes"]
                if started <= self.blackout_at:   # spoken before the operator pressed Blackout
                    auto = False
                self.rec.write(d.kind, d.ref.label() + (" (held)" if hold and auto else ""))
                if auto and not d.ref.verse:
                    self.open_chapter(d.ref)      # only fills the queue; nothing goes on screen
                elif auto and not hold:
                    self.project(d.ref)
                else:
                    self._suggest(d.ref, ("🔒 " if auto else "") + f"{d.kind}: {self._line(d.ref)}")

    def _suggest(self, ref, label):
        """Add to the Suggestions list (newest on top), skipping an exact repeat of the top entry."""
        top = self.suggestions.item(0)
        if top is not None and top.text() == label and top.data(Qt.UserRole) == (ref.book, ref.chapter, ref.verse, ref.end):
            return
        self._add(self.suggestions, ref, label, top=True)
        while self.suggestions.count() > 30:
            self.suggestions.takeItem(30)

    def _event(self, text, kind="heard"):
        if kind != "heard":
            self.rec.write("event", text)
        else:
            self.rec.write("heard", text)
        item = QListWidgetItem(f"{time.strftime('%H:%M:%S')}  {text}")
        if kind == "event":
            item.setForeground(QColor("#a5b4fc"))
        self.transcript.insertItem(0, item)
        while self.transcript.count() > 80:
            self.transcript.takeItem(80)

    # ---------- verses ----------
    def _line(self, ref):
        r = ref if ref.verse else Ref(ref.book, ref.chapter, 1)
        return f"{ref.label()} — {self.bible.text(self.primary.currentText(), r)}"

    def _add(self, widget, ref, label, top=False):
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, (ref.book, ref.chapter, ref.verse, ref.end))
        if top:
            widget.insertItem(0, item)
        else:
            widget.addItem(item)

    def _clicked(self, item):
        data = item.data(Qt.UserRole)
        if not data:
            return
        ref = Ref(*data)
        if ref.verse:
            self.project(ref)
        else:
            self.open_chapter(ref)

    def open_chapter(self, ref):
        """Load the chapter into the queue without putting anything on screen."""
        self.context = Ref(ref.book, ref.chapter)
        self.queue.clear()
        for verse, text in self.bible.chapter(self.primary.currentText(), ref.book, ref.chapter):
            self._add(self.queue, Ref(ref.book, ref.chapter, verse), f"{verse}.  {text}")
        self.queue_group.setTitle(f"CHAPTER VERSE QUEUE — {self.context.label().upper()}")

    def project(self, ref, record=True):
        if not self.context or (self.context.book, self.context.chapter) != (ref.book, ref.chapter) \
                or self.queue.count() == 0:
            self.open_chapter(ref)
        self.live = self.last = ref
        row = ref.verse - 1
        for i in range(self.queue.count()):
            if self.queue.item(i).data(Qt.UserRole)[2] == ref.verse:
                row = i
        self.queue.setCurrentRow(row)
        self.queue.scrollToItem(self.queue.currentItem(), QListWidget.PositionAtCenter)
        self._render()
        if record:
            self._add(self.history, ref, f"{time.strftime('%H:%M')}  {ref.label()}", top=True)
        if self.freeshow and self.s["sync"]:
            self.freeshow.show(ref)

    def _render(self):
        ref = self.live
        on = bool(ref)
        self.badge.setText("● ON SCREEN" if on else "○ BLANK")
        self.badge.setProperty("on", "true" if on else "false")
        _repolish(self.badge)
        if not ref:
            self.monitor.setText("— blank —")
            self._publish(ref="", text="", text2="", next="")
            return
        p, s = self.primary.currentText(), self.secondary.currentText()
        text = self.bible.text(p, ref)
        text2 = self.bible.text(s, ref) if s != "(none)" else ""
        after = max(ref.end, ref.verse) + 1
        nxt = ""
        if self.bible.verse_exists(ref.book, ref.chapter, after):
            nxt = f"Next: {after}. {self.bible.text(p, Ref(ref.book, ref.chapter, after))}"
        label = f"{ref.label()}  ({p}{' / ' + s if text2 else ''})"
        self.monitor.setText("\n\n".join(filter(None, [text, text2, label])))
        self._fade.stop()
        self._fade.start()
        self._publish(ref=label, text=text, text2=text2, next=nxt)

    def step(self, direction):
        ref = self.live
        if not ref and self.context:
            last = self.last
            same = last and (last.book, last.chapter) == (self.context.book, self.context.chapter)
            ref = last if same else self.context
        if not ref:
            return
        verse = (max(ref.end, ref.verse) + 1) if direction > 0 else ref.verse - 1
        if self.bible.verse_exists(ref.book, ref.chapter, verse):
            self.project(Ref(ref.book, ref.chapter, verse), record=False)

    def blackout(self):
        self.blackout_at = time.monotonic()
        self.live = None
        self.announce.clear()
        self.alert.clear()
        self._publish(announcement="", alert="")
        self._render()
        self.queue.clearSelection()
        if self.freeshow and self.s["sync"]:
            self.freeshow.clear()

    def do_search(self):
        query = self.search.text().strip()
        if not query:
            return
        self.suggestions.clear()
        refs = find_refs(query, self.bible, typed=True)
        if refs:
            self.open_chapter(refs[0])
            if refs[0].verse:
                self.project(refs[0])
        else:
            for ref in self.bible.search(query, self.primary.currentText()):
                self._add(self.suggestions, ref, self._line(ref))
            if not self.suggestions.count():
                self.suggestions.addItem("No match found.")
        self.search.selectAll()
        self.queue.setFocus()

    def _translation_changed(self, _):
        s = self.secondary.currentText()
        self.s.set(primary=self.primary.currentText(), secondary="" if s == "(none)" else s)
        if self.context:
            self.open_chapter(self.context)
        self._render()

    # ---------- smart helpers ----------
    def _load_semantic(self):
        try:
            sem = Semantic.load(self.root, self.bible)
        except Exception as e:
            self.rec.write("semantic", f"unavailable: {e}")
            return
        if not sem:
            self.rec.write("semantic", "not installed in this build")
            return
        sem.threshold = float(self.s["semantic_threshold"])
        sem.trace = lambda m: self.rec.write("semantic", m)
        self._semantic = sem
        self.detector.semantic = sem if self.s["semantic"] else None
        self.rec.write("semantic", "ready")

    def _semantic_toggled(self, on):
        self.detector.semantic = self._semantic if on else None

    def teach(self):
        """Fix a book the AI keeps writing wrongly (accents, fast speech)."""
        heard, ok = QInputDialog.getText(self, "Teach a word",
                                         "What did the AI write instead? Look in the Transcript, e.g.  exit us")
        if not ok or not heard.strip():
            return
        book, ok = QInputDialog.getItem(self, "Teach a word", "Which book did the pastor mean?", books.NAMES, 0, False)
        if not ok:
            return
        number = books.NAMES.index(book) + 1
        key = books.add_alias(heard, number)
        if not key:
            self.heard.setText("AI Heard: that text cannot be used (use 1–5 words with letters).")
            return
        self.s.set(aliases={**self.s["aliases"], key: number})
        self._event(f"✔ Learned: “{key}” = {book}", "event")

    def report(self):
        d = self.devices[self.device_box.currentIndex()] if 0 <= self.device_box.currentIndex() < len(self.devices) else None
        head = [f"ChurchVerse {__version__}", platform.platform(), f"CPU threads: {os.cpu_count()}",
                f"AI model: {self.s['model']}   streaming: {self.s['streaming']}   follow: {self.s['follow']}   "
                f"voice commands: {self.s['voice_cmds']}   hold: {self.s['hold']}",
                f"Meaning search: {'ready' if self._semantic else 'not available'}",
                f"Audio input: {d['label'] if d else 'none'}   level now: {self.meter.value()}%",
                f"FreeShow: {self.fs_label.text()}"]
        return "\n".join(head) + "\n\n--- recent activity ---\n" + self.rec.tail(150)

    def copy_report(self):
        QApplication.clipboard().setText(self.report())
        self._event("✔ Report copied. Paste it into your chat with Claude.", "event")

    # ---------- outputs and FreeShow ----------
    def _publish(self, **kw):
        if self.web:
            self.web.update(**kw)

    def _clear_bar(self, edit, key):
        edit.clear()
        self._publish(**{key: ""})

    def _sync_changed(self, on):
        if on and self.freeshow:
            self.freeshow.find()
        elif not on:
            self._set_pill(self.fs_label, "● FreeShow sync is off", "idle")
            self.fs_result.setText("")

    def set_manual(self):
        """Fallback for networks that block discovery, and for password / Bible ID."""
        for key, title in (("host", "FreeShow PC name or IP (leave empty for auto-find)"),
                           ("password", "FreeShow API password (empty if none)"),
                           ("scripture_id", "FreeShow Bible ID (empty = Bible currently selected in FreeShow)")):
            value, ok = QInputDialog.getText(self, "FreeShow", title, text=self.s[key])
            if not ok:
                return
            self.s.set(**{key: value.strip()})
        self.s.set(port=5506)
        if self.freeshow:
            self.freeshow.find()

    def _on_fs_status(self, state, message):
        self._set_pill(self.fs_label, f"● {message}", {"ok": "ok", "searching": "warn"}.get(state, "bad"))
        if state == "ok":
            self.s.set(host=self.s["host"], port=self.s["port"])

    def _on_fs_send(self, ok, message):
        self.fs_result.setText(message)
        self.fs_result.setStyleSheet(f"color:{'#4ade80' if ok else '#f87171'}")
        self.rec.write("freeshow", message)

    # ---------- keys / close ----------
    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and self.isActiveWindow() and not event.modifiers() & ~Qt.KeypadModifier:
            focus = QApplication.focusWidget()
            if isinstance(focus, QLineEdit):
                if event.key() == Qt.Key_Escape:
                    self.queue.setFocus()
                    return True
                return False
            key = event.key()
            if key == Qt.Key_Slash:
                self.search.setFocus()
                self.search.selectAll()
                return True
            if key == Qt.Key_Backspace:
                if not event.isAutoRepeat():
                    self.blackout()
                return True
            if key in (Qt.Key_Right, Qt.Key_Left):
                self.step(1 if key == Qt.Key_Right else -1)
                return True
        return False

    def closeEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self._stop_ai()
        self.capture.close()
        for service in (self.freeshow, self.web):
            if service:
                service.close()
        super().closeEvent(event)
