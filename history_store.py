"""Local telemetry for SmartNest, stored separately from source and Firebase."""

from datetime import datetime, timedelta
import sqlite3
from pathlib import Path
from PyQt5 import QtCore as C, QtWidgets as W
from services import VN


class History:
    def __init__(self, file=None):
        if file is None:
            folder = (
                Path(C.QStandardPaths.writableLocation(C.QStandardPaths.GenericDataLocation))
                / "SmartNest-HCMUTE"
            )
            folder.mkdir(parents=True, exist_ok=True)
            file = folder / "history.sqlite3"
        self.file = str(file)
        self.db = sqlite3.connect(self.file, timeout=0.25, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS readings(t INTEGER PRIMARY KEY, temp REAL,rh REAL,lux REAL,watts REAL)"
        )

    def append(self, t, values):
        self.db.execute(
            "INSERT OR REPLACE INTO readings VALUES (?,?,?,?,?)", (int(t * 1000), *values)
        )

    def read(self, lo, hi):
        """Return real samples, downsampled without bridging measurement gaps.

        Retain both endpoints and each metric's extrema per time bucket and
        per uninterrupted segment. The break flags mark the start of segments.
        lo and hi are the inclusive whole-second bounds.
        """
        width = max(1, (hi - lo + 1) // 1200)
        cursor = self.db.execute(
            "SELECT t/1000.,temp,rh,lux,watts FROM readings WHERE t>=? AND t<? ORDER BY t",
            (lo * 1000, (hi + 1) * 1000),
        )
        rows, breaks, chunk = [], [], []
        previous = None
        key = None
        new_segment = True

        def flush():
            if not chunk:
                return
            chosen = {0, len(chunk) - 1}
            if len(chunk) > 2:
                for metric in range(1, 5):
                    chosen.add(min(range(len(chunk)), key=lambda j: chunk[j][metric]))
                    chosen.add(max(range(len(chunk)), key=lambda j: chunk[j][metric]))
            for n, j in enumerate(sorted(chosen)):
                rows.append(chunk[j])
                breaks.append(new_segment and n == 0)

        for row in cursor:
            bucket = int((row[0] - lo) // width)
            gap = previous is not None and row[0] - previous > 3
            if chunk and (gap or bucket != key):
                flush()
                chunk.clear()
                new_segment = gap
            chunk.append(row)
            key, previous = bucket, row[0]
        flush()
        return rows, breaks, width

    def nearest(self, t, lo, hi):
        """Find the actual reading closest to a cursor, without averaging."""
        target = t * 1000
        lower, upper = lo * 1000, (hi + 1) * 1000
        base = "SELECT t/1000.,temp,rh,lux,watts FROM readings WHERE t>=? AND t<? "
        before = self.db.execute(base + "AND t<=? ORDER BY t DESC LIMIT 1", (lower, upper, target)).fetchone()
        after = self.db.execute(base + "AND t>=? ORDER BY t LIMIT 1", (lower, upper, target)).fetchone()
        candidates = [r for r in (before, after) if r is not None]
        return min(candidates, key=lambda r: abs(r[0] - t)) if candidates else None


class RangeDialog(W.QDialog):
    def __init__(self, parent, previous=None):
        super().__init__(parent)
        self.setWindowTitle("Lịch sử đo")
        self.setMinimumWidth(392)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        title = W.QLabel("Chọn ngày và giờ")
        title.setStyleSheet("font-size:19px;font-weight:bold;color:#f0f6ff")
        layout.addWidget(title)
        layout.addWidget(W.QLabel("Giờ Việt Nam (UTC+7)  ·  Lịch sử trên máy này"))
        form = W.QFormLayout()
        self.start, self.end = W.QDateTimeEdit(), W.QDateTimeEdit()
        for label, control in zip(["Từ", "Đến"], [self.start, self.end]):
            control.setLocale(C.QLocale(C.QLocale.Vietnamese, C.QLocale.Vietnam))
            control.setDisplayFormat("dd/MM/yyyy    HH:mm:ss")
            control.setCalendarPopup(True)
            control.setKeyboardTracking(False)
            form.addRow(label, control)
        layout.addLayout(form)
        quick = W.QHBoxLayout()
        for label, minutes in [("1 giờ", 60), ("24 giờ", 1440), ("Hôm nay", 0), ("Hôm qua", -1)]:
            button = W.QPushButton(label)
            button.clicked.connect(lambda _, m=minutes: self.preset(m))
            button.setAutoDefault(False)
            quick.addWidget(button)
        layout.addLayout(quick)
        entire_day = W.QPushButton("Xem cả ngày đã chọn ở ô Từ")
        entire_day.setAutoDefault(False)
        entire_day.clicked.connect(self.entire_day)
        layout.addWidget(entire_day)
        self.error = W.QLabel()
        self.error.setStyleSheet("color:#ffbc78")
        self.error.hide()
        layout.addWidget(self.error)
        actions = W.QHBoxLayout()
        actions.addStretch()
        cancel = W.QPushButton("Hủy")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        apply = W.QPushButton("Xem biểu đồ")
        apply.setDefault(True)
        apply.setObjectName("send")
        apply.clicked.connect(self.accept)
        actions.addWidget(apply)
        layout.addLayout(actions)
        if previous:
            self.set_range(*(datetime.fromtimestamp(t, VN) for t in previous))
        else:
            self.preset(60)

    def set_range(self, start, end):
        for edit, stamp in [(self.start, start), (self.end, end)]:
            edit.setDate(C.QDate(stamp.year, stamp.month, stamp.day))
            edit.setTime(C.QTime(stamp.hour, stamp.minute, stamp.second))

    def preset(self, minutes):
        now = datetime.now(VN)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if minutes < 0:
            self.set_range(midnight - timedelta(days=1), midnight - timedelta(seconds=1))
        else:
            if minutes:
                self.set_range(now - timedelta(minutes=minutes), now)
            else:
                self.set_range(midnight, midnight + timedelta(days=1, seconds=-1))
        self.error.hide()

    def entire_day(self):
        date = self.start.date()
        midnight = datetime(date.year(), date.month(), date.day(), tzinfo=VN)
        self.set_range(midnight, midnight + timedelta(days=1, seconds=-1))
        self.error.hide()

    def accept(self):
        self.bounds = tuple(
            int(e.dateTime().toPyDateTime().replace(tzinfo=VN).timestamp())
            for e in (self.start, self.end)
        )
        if self.bounds[0] >= self.bounds[1]:
            self.error.setText("Giờ kết thúc phải sau giờ bắt đầu.")
            self.error.show()
            return
        super().accept()
