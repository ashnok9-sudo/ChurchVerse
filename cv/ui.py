"""Operator dashboard."""
import math
import time

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QProgressBar, QPushButton,
                               QSplitter, QVBoxLayout, QWidget)

from . import audio, stt, web
from .detect import Detector
from .freeshow import FreeShow
from .refs import Ref, find_refs

STYLE = """
QWidget{background:#111827;color:#e5e7eb;font-size:13px}
QComboBox,QLineEdit,QListWidget{background:#1f2937;border:1px solid #374151;border-radius:5px;padding:4px}
QLineEdit:focus{border-color:#60a5fa}
QPushButton{background:#374151;border:0;border-radius:5px;padding:7px 13px}
QPushButton:hover{background:#4b5563}
QPushButton#ai{background:#15803d;font-weight:600}QPushButton#ai[on="true"]{background:#b45309}
QPushButton#black{background:#b91c1c;font-weight:700}
QListWidget::item{padding:5px}QListWidget::item:selected{background:#1d4ed8}
QGroupBox{border:1px solid #374151;border-radius:6px;margin-top:9px;padding-top:7px}
QGroupBox::title{left:8px;subcontrol-origin:margin;color:#9ca3af}
QProgressBar{background:#1f2937;border:1px solid #374151;border-radius:4px}
QProgressBar::chunk{background:#22c55e}
QLabel#monitor{background:#000;border:2px solid #374151;border-radius:8px;padding:18px;font-size:20px}
QLabel#heard{background:#0b1220;border-radius:5px;padding:8px;color:#93c5fd}
"""


def _row(*widgets):
    box = QHBoxLayout()
    for w in widgets:
        if isinstance(w, str):
            box.addWidget(QLabel(w))
        elif w is None:
            box.addStretch(1)
        else:
            box.addWidget(w)
    return box


def _group(title, widget):
    g = QGroupBox(title)
    lay = QVBoxLayout(g)
    lay.addWidget(widget)
    return g


class Window(QMainWindow):
    # Signals carry results from background threads to the UI thread.
    fs_status = Signal(str, str)
    fs_send = Signal(bool, str)
    ai_state = Signal(int, str, str)
    ai_text = Signal(int, str, float, float)

    def __init__(self, root, bible, settings, start_services=True):
        super().__init__()
        self.root, self.bible, self.s = root, bible, settings
        self.detector = Detector(bible)
        self.capture = audio.Capture()
        self.devices = []
        self.recognizer, self.session = None, 0
        self.context = None   # Ref of the chapter in the queue
        self.live = None      # Ref on screen
        self.last = None      # last Ref shown (so ← → resume after Blackout)
        self.blackout_at = 0.0
        self.setWindowTitle("ChurchVerse")
        self.resize(1240, 780)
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

    def _check(self, text, key, slot=None):
        c = QCheckBox(text)
        c.setChecked(self.s[key])
        c.toggled.connect(lambda v: (self.s.set(**{key: v}), slot and slot(v)))
        return c

    def _button(self, text, slot, name=None):
        b = QPushButton(text)
        if name:
            b.setObjectName(name)
        b.clicked.connect(lambda _=False: slot())
        b.setFocusPolicy(Qt.NoFocus)
        return b

    def _build(self):
        body = QWidget()
        self.setCentralWidget(body)
        v = QVBoxLayout(body)

        self.model_box = self._combo(stt.MODELS, self.s["model"], self._model_changed)
        self.device_box = QComboBox()
        self.device_box.setMinimumWidth(300)
        self.device_box.activated.connect(lambda _: self._open_device(channel=0, save=True))
        self.channel_box = QComboBox()
        self.channel_box.activated.connect(lambda i: self._open_device(channel=i, save=True))
        self.meter = QProgressBar(maximum=100, textVisible=False)
        self.meter.setFixedSize(170, 18)
        self.audio_note = QLabel("")
        self.ai_button = self._button("▶ Activate AI", self.toggle_ai, "ai")
        v.addLayout(_row("AI model", self.model_box, "Audio input", self.device_box, self.channel_box, self.meter,
                         self._button("⟳", lambda: self._load_devices(rescan=True)), None, self.ai_button,
                         self._button("■ Blackout  (Backspace)", self.blackout, "black")))
        v.addLayout(_row(self.audio_note, None))

        trans = self.bible.translations
        self.primary = self._combo(trans, self.s["primary"], self._translation_changed)
        self.secondary = self._combo(["(none)"] + trans, self.s["secondary"] or "(none)", self._translation_changed)
        self.search = QLineEdit(placeholderText="Search  ( / )   e.g.  John 3 16   or   the Lord is my shepherd")
        self.search.returnPressed.connect(self.do_search)
        v.addLayout(_row("Primary", self.primary, "Secondary", self.secondary, self.search,
                         self._check("Auto-References", "auto_refs"), self._check("Auto-Quotes", "auto_quotes")))
        self.fs_label = QLabel("FreeShow: not checked yet")
        self.fs_result = QLabel("")
        v.addLayout(_row(self._check("FreeShow Auto-Find + Sync", "sync", self._sync_changed),
                         self._button("Find now", lambda: self.freeshow and self.freeshow.find()),
                         self._button("Set manually…", self.set_manual), self.fs_label, None, self.fs_result))

        self.announce = QLineEdit(placeholderText="Public announcement (Main TV only) — Enter to show")
        self.alert = QLineEdit(placeholderText="Stage alert (pastor / team only) — Enter to show")
        for edit, key in ((self.announce, "announcement"), (self.alert, "alert")):
            edit.returnPressed.connect(lambda e=edit, k=key: self._publish(**{k: e.text().strip()}))
        v.addLayout(_row(self.announce, self._button("Clear", lambda: self._clear_bar(self.announce, "announcement")),
                         self.alert, self._button("Clear", lambda: self._clear_bar(self.alert, "alert"))))

        split = QSplitter()
        left, right = QWidget(), QWidget()
        lv, rv = QVBoxLayout(left), QVBoxLayout(right)
        self.queue = QListWidget(wordWrap=True)
        self.queue.itemClicked.connect(self._clicked)
        self.queue.itemActivated.connect(self._clicked)
        self.suggestions = QListWidget(wordWrap=True)
        self.suggestions.itemClicked.connect(self._clicked)
        self.history = QListWidget()
        self.history.itemClicked.connect(self._clicked)
        for lst in (self.queue, self.suggestions, self.history):
            lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lst.setResizeMode(QListWidget.Adjust)
        self.queue_group = _group("Chapter verse queue", self.queue)
        lv.addWidget(self.queue_group, 5)
        lv.addLayout(_row(self._button("← Previous", lambda: self.step(-1)),
                          self._button("Next →", lambda: self.step(1))))
        lv.addWidget(_group("Suggestions and search results (click to show)", self.suggestions), 3)
        lv.addWidget(_group("History", self.history), 2)
        self.monitor = QLabel("— blank —", objectName="monitor", alignment=Qt.AlignCenter, wordWrap=True)
        self.monitor.setTextFormat(Qt.PlainText)
        self.heard = QLabel("AI Heard: —", objectName="heard", wordWrap=True)
        self.heard.setTextFormat(Qt.PlainText)
        self.urls = QLabel("")
        self.urls.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rv.addWidget(_group("Live monitor", self.monitor), 1)
        rv.addWidget(self.heard)
        rv.addWidget(self.urls)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([560, 660])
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
            self.audio_note.setText(f"Input open: {self.capture.open(dev, channel)}. Watch the green bar for sound.")
        except Exception as e:
            self.audio_note.setText(f"⚠ {e}")
        if save:
            self.s.set(audio_device=dev["key"], audio_channel=channel)

    def _tick_meter(self):
        level = self.capture.level
        db = 20 * math.log10(level) if level > 1e-4 else -80
        self.meter.setValue(int(max(0, min(100, (db + 60) / 60 * 100))))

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
        self.recognizer = stt.Recognizer(self.root, self.s["model"],
                                         lambda a, b: self.ai_state.emit(sid, a, b),
                                         lambda t, at, lag: self.ai_text.emit(sid, t, at, lag))
        self.capture.sink = self.recognizer.feed
        self._ai_button(True)

    def _stop_ai(self):
        self.capture.sink = None
        if self.recognizer:
            self.recognizer.stop()
        self.recognizer = None
        self.session += 1
        self._ai_button(False)
        self.heard.setText("AI Heard: — (stopped)")

    def _ai_button(self, on):
        self.ai_button.setText("■ Stop AI" if on else "▶ Activate AI")
        self.ai_button.setProperty("on", "true" if on else "false")
        self.ai_button.style().unpolish(self.ai_button)
        self.ai_button.style().polish(self.ai_button)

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

    def _on_ai_text(self, sid, text, started, lag):
        if sid != self.session:
            return
        slow = f"   ⚠ {lag:.0f}s behind — try tiny.en" if lag > 6 else ""
        self.heard.setText(f"AI Heard: {text}{slow}")
        self.handle_speech(text, started)

    def handle_speech(self, text, started):
        for d in self.detector.feed(text, current=self.context):
            auto = d.sure and self.s["auto_refs" if d.kind == "reference" else "auto_quotes"]
            if started <= self.blackout_at:   # spoken before the operator pressed Blackout
                auto = False
            if auto and d.ref.verse:
                self.project(d.ref)
            elif auto:
                self.open_chapter(d.ref)
            else:
                self._add(self.suggestions, d.ref, f"{d.kind}: {self._line(d.ref)}", top=True)
                while self.suggestions.count() > 30:
                    self.suggestions.takeItem(30)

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
        self.queue_group.setTitle(f"Chapter verse queue — {self.context.label()}")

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
            self.fs_label.setText("FreeShow sync is off")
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
        color = {"ok": "#4ade80", "searching": "#facc15"}.get(state, "#f87171")
        self.fs_label.setText(f"● {message}")
        self.fs_label.setStyleSheet(f"color:{color}")
        if state == "ok":
            self.s.set(host=self.s["host"], port=self.s["port"])

    def _on_fs_send(self, ok, message):
        self.fs_result.setText(message)
        self.fs_result.setStyleSheet(f"color:{'#4ade80' if ok else '#f87171'}")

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
