import os
import re
import sys
import time
from pathlib import Path
from collections import deque
from bisect import bisect_left
from threading import Thread
from datetime import datetime
from dotenv import dotenv_values, set_key
from PyQt5 import QtWidgets as W, QtCore as C, QtGui as G, uic
from PyQt5.QtCore import Qt
import pyqtgraph as pg
import art
from art import COLORS, METRICS, POWER, UNITS, MINT
from services import Room, Firebase, FirebaseError, forecast, NAMES, VN
from assistant_local import Assistant
from history_store import History, RangeDialog, sqlite3
import numpy as np

ROOT = Path(__file__).resolve().parent


class ClockAxis(pg.AxisItem):
    def tickValues(self, minVal, maxVal, size):
        # Use natural Vietnamese clock boundaries instead of arbitrary epoch intervals.
        target = (maxVal - minVal) / max(2, int(size / 110))
        steps = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800,
                 3600, 7200, 10800, 14400, 21600, 43200, 86400, 172800, 604800)
        step = next((v for v in steps if v >= target), max(604800, int(target / 86400 + 1) * 86400))
        offset = 7 * 3600
        first = int(np.ceil((minVal + offset) / step)) * step - offset
        return [(step, list(range(first, int(maxVal) + 1, step)))]

    def tickStrings(self, values, scale, spacing):
        fmt = "%d/%m %H:%M" if spacing >= 1800 else "%H:%M" if spacing >= 60 else "%H:%M:%S"
        if spacing >= 86400:
            fmt = "%d/%m/%Y"
        return [datetime.fromtimestamp(v, VN).strftime(fmt) for v in values]


class Dashboard(W.QWidget):
    completed = C.pyqtSignal(object, object, object)

    def __init__(self, online=True, history_file=None):
        super().__init__()
        uic.loadUi(str(ROOT / "dashboard.ui"), self)
        self.setWindowIcon(G.QIcon(str(ROOT / "hcmute.png")))
        self.logo.setPixmap(G.QPixmap(str(ROOT / "hcmute.png")))
        self.theme = (ROOT / "style.qss").read_text(encoding="utf8")
        self.uiScale = None
        self.course = self.sub.text()
        self.db, self.pending, self.busy = None, {}, False
        self.remember_firebase = None
        self.room, self.data, self.error = Room(), None, ""
        self.state = dict.fromkeys(NAMES, False)
        self.motion = dict.fromkeys(NAMES, 0.0)
        self.phase = 0.0
        self.samples = deque(maxlen=120)
        self.times = deque(maxlen=120)
        self.bot = Assistant()
        self.bounds = None
        self.view_times = []
        self.recorded = []
        self.breaks = []
        self.bucket = 1
        self.data_bounds = None
        self.last_preset = 3600
        self.loaded_range = None
        self.loaded_at = 0
        self.chooseRange.setCheckable(True)
        self.goLive.hide()
        self.timeInfo.hide()
        self.chooseRange.setToolTip("Xem dữ liệu phòng theo ngày và giờ")
        self.chooseRange.clicked.connect(self.select_dates)
        self.goLive.clicked.connect(self.live)
        self.log = None
        try:
            self.log = History(history_file if online or history_file is not None else ":memory:")
        except (OSError, sqlite3.Error):
            pass
        self.completed.connect(self.finish_job, Qt.QueuedConnection)
        self.off.clicked.connect(self.all_off)
        self.connectBtn.clicked.connect(self.configure)
        self.reload.clicked.connect(self.refresh)
        self.metric = W.QButtonGroup(self)
        self.interval = W.QButtonGroup(self)
        self.painted = [self.emptyState, self.forecastView]
        for key in NAMES:
            b = getattr(self, key)
            self.painted.append(b)
            b.setAccessibleName(NAMES[key])
            b.clicked.connect(lambda on, k=key: self.change(k, on))
            self.change(key, False, False)
        for i in range(4):
            b = getattr(self, "metric" + str(i))
            self.painted.append(b)
            self.metric.addButton(b, i)
            b.setToolTip("Xem biểu đồ " + METRICS[i].lower())
        old_day_button = getattr(self, "rangeDay", None)
        if old_day_button is not None:
            old_day_button.hide()
        for b, period, description in [
            (self.range3600, 3600, "60 phút gần nhất"),
            (self.range86400, 86400, "24 giờ gần nhất"),
            (self.rangeTwoDays, 172800, "48 giờ gần nhất"),
        ]:
            self.interval.addButton(b, period)
            b.setProperty("period", True)
            b.setToolTip(description)
        self.metric0.setChecked(True)
        self.range3600.setChecked(True)
        self.metric.buttonClicked.connect(self.metric_changed)
        self.interval.buttonClicked.connect(self.choose_interval)
        for b in self.painted:
            b.installEventFilter(self)
        for b in self.findChildren(W.QPushButton):
            b.setCursor(Qt.PointingHandCursor)
            b.setAutoDefault(False)
        self.actuators.setColumnStretch(0, 1)
        self.actuators.setColumnStretch(1, 1)
        self.panels.setColumnStretch(0, 1)
        self.panels.setColumnStretch(1, 1)
        self.panels.setRowStretch(0, 53)
        self.panels.setRowStretch(1, 47)
        self.graphHeading.setSpacing(3)
        self.timeInfo.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.timeInfo.setWordWrap(True)
        self.plot.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
        self.init_chart()
        self.question.setMaxLength(240)
        palette = self.question.palette()
        palette.setColor(G.QPalette.PlaceholderText, G.QColor("#869dbb"))
        self.question.setPalette(palette)
        self.send.clicked.connect(self.ask)
        self.question.returnPressed.connect(self.ask)
        self.clear.clicked.connect(self.clear_chat)
        for i, q in enumerate(
            ["Ngày mai có mưa không?", "Hôm nay bao nhiêu độ?", "Nên bật quạt không?"]
        ):
            getattr(self, "quick" + str(i)).clicked.connect(lambda _, s=q: self.quick(s))
        self.messages.setContentsMargins(1, 2, 8, 2)
        self.messages.setSpacing(9)
        self.messages.setAlignment(Qt.AlignTop)
        self.messages.setSizeConstraint(W.QLayout.SetMinimumSize)
        self.history.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.history.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
        self.history.setMinimumHeight(65)
        self.history.verticalScrollBar().rangeChanged.connect(
            lambda a, b: self.history.verticalScrollBar().setValue(b)
        )
        self.clear_chat()
        self.source.setText("Đang tải dữ liệu…")
        self.foot.setText("Mô phỏng thiết bị   •   Cập nhật mỗi giây")
        self.log_status()
        self.set_status("Chạy cục bộ")
        self.setMinimumSize(940, 590)
        self.resize(1020, 620)
        self.rescale()
        self.tick()
        for delay, fn in [
            (40, self.animate),
            (1000, self.tick),
            (4000, self.sync),
            (1800000, self.refresh),
        ]:
            timer = C.QTimer(self)
            timer.timeout.connect(fn)
            timer.start(delay)
        if online:
            self.refresh()
            values = self.credentials()
            if all(values):
                try:
                    self.db = self.make_firebase(*values)
                except ValueError:
                    self.set_status("Kiểm tra cấu hình .env")
                else:
                    self.connectBtn.setText("Ngắt kết nối")
                    self.set_status("Đang kết nối…")
                    self.sync()
            elif any(values):
                self.set_status("Thiếu cấu hình .env")

    @staticmethod
    def credentials():
        config = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
        return [config.get("FIREBASE_" + key) or "" for key in ("DATABASE_URL", "API_KEY")]

    @staticmethod
    def make_firebase(url, key):
        base = Path(C.QStandardPaths.writableLocation(C.QStandardPaths.GenericDataLocation))
        return Firebase(url, key, base / "SmartNest-HCMUTE" / "firebase-sessions")

    @staticmethod
    def save_firebase_config(url, key):
        # python-dotenv preserves other entries; this writes only the two public settings.
        for name, value in [("FIREBASE_DATABASE_URL", url), ("FIREBASE_API_KEY", key)]:
            result = set_key(str(ROOT / ".env"), name, value, quote_mode="always", encoding="utf-8")
            if not result[0]:
                raise OSError("Không lưu được cấu hình")

    @C.pyqtSlot(object, object, object)
    def finish_job(self, callback, result, err):
        callback(result, err)

    def run(self, job, callback):
        def worker():
            try:
                result = job()
            except FirebaseError as exc:
                self.completed.emit(callback, None, exc)
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", "")
                self.completed.emit(callback, None, f"{type(exc).__name__} {status}")
            else:
                self.completed.emit(callback, result, "")

        Thread(target=worker, daemon=True).start()

    def set_status(self, status):
        ok = status == "Firebase • Đã kết nối"
        err = (status.startswith("Firebase") and not ok) or ".env" in status
        color = MINT if ok else "#ffbc78" if err else "#88a3c6"
        self.cloud.setText(f'<span style="color:{color}">●</span>  {status}')
        self.cloud.setToolTip(status)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "chart"):
            self.rescale()

    def rescale(self):
        width, height = self.width(), self.height()
        # Limit the number of layout changes while dragging to resize.
        scale = round(min(1.32, max(0.79, min(width / 1360, height / 802))) * 20) / 20
        self.sub.setText(self.course)
        self.update_chart_title()

        self.clock.setVisible(width >= 1040)
        if self.uiScale == scale:
            self.resize_bubbles()
            return
        self.uiScale = scale

        def u(v):
            return round(v * scale)

        self.setStyleSheet(re.sub(r"(\d+)px", lambda m: str(u(int(m[1]))) + "px", self.theme))
        self.rootLayout.setContentsMargins(u(28), u(13), u(28), u(10))
        self.rootLayout.setSpacing(u(10))
        self.panels.setSpacing(u(17))
        self.actuators.setSpacing(u(12))
        self.top.setSpacing(u(14))
        self.readings.setSpacing(u(8))
        self.suggestions.setSpacing(u(8))
        self.composerLayout.setContentsMargins(u(5), u(5), u(5), u(5))
        for layout in (self.graphLayout, self.devicesLayout, self.weatherLayout, self.chatLayout):
            layout.setContentsMargins(u(19), u(15), u(19), u(16))
            layout.setSpacing(u(10))
        self.logo.setFixedSize(u(43), u(54))

        for b in self.metric.buttons():
            b.setFixedHeight(u(74))
        for b, k, c in [
            (self.connectBtn, "cloud", MINT),
            (self.off, "power", "#ff9894"),
            (self.reload, "reload", "#aacbe9"),
            (self.clear, "clear", "#abc5e1"),
            (self.send, "send", "#082338"),
            (self.quick0, "rain", COLORS[1]),
            (self.quick1, "0", COLORS[2]),
            (self.quick2, "fan", MINT),
        ]:
            b.setIcon(G.QIcon(art.icon(k, u(16), c)))
            b.setIconSize(C.QSize(u(16), u(16)))
        for b in (self.light, self.fan, self.tv, self.ac):
            b.setMinimumSize(u(180), u(93))
        for pos in ["left", "bottom"]:
            a = self.chart.getAxis(pos)
            a.setStyle(tickFont=art.font(max(10, u(11.5))), tickLength=0)
        self.chart.getAxis("left").setWidth(u(44))
        self.chart.getAxis("bottom").setHeight(u(25))
        self.resize_bubbles()

    def eventFilter(self, obj, event):
        if hasattr(self, "chart") and obj is self.chart.viewport():
            if event.type() == C.QEvent.Leave:
                self.hide_inspection()
            return super().eventFilter(obj, event)
        if event.type() == C.QEvent.Paint:
            p = art.begin(obj)
            key = obj.objectName()
            if key in NAMES:
                art.device(p, obj, self.phase, self.motion[key], self.state[key])
            elif obj is self.forecastView:
                art.weather(p, obj, self.data, self.error)
            elif obj is self.emptyState:
                art.welcome(p, obj, self.phase)
            else:
                i = self.metric.id(obj)
                art.metric(p, obj, self.samples[-1][i] if self.samples else 0, obj.isChecked())
            p.end()
            return True
        return super().eventFilter(obj, event)

    def animate(self):
        if self.isMinimized():
            return
        self.phase = time.monotonic()
        for key, on in self.state.items():
            if on or self.motion[key] > 0:
                self.motion[key] = (
                    min(1.0, self.motion[key] + 0.24) if on else max(0.0, self.motion[key] - 0.24)
                )
                getattr(self, key).update()
        if self.emptyState.isVisible():
            self.emptyState.update()

    def change(self, key, on, local=True):
        self.state[key] = on
        if local and self.db:
            self.pending[key] = on
            self.set_status("Chờ đồng bộ")
        b = getattr(self, key)
        b.setChecked(on)
        b.setToolTip(f"{NAMES[key]}  •  Công suất khi bật {POWER[key]} W")
        b.update()
        self.off.setEnabled(any(self.state.values()))
        count = sum(self.state.values())
        watts = sum(POWER[k] for k in NAMES if self.state[k])
        self.total.setText(f"{count}/4 đang bật   ·   {watts} W")

    def all_off(self):
        for k in NAMES:
            self.change(k, False)

    def init_chart(self):
        self.chart = pg.PlotWidget(
            background="#101b2d", axisItems={"bottom": ClockAxis(orientation="bottom")}
        )
        self.chart.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
        self.chart.setMinimumSize(40, 40)
        W.QVBoxLayout(self.plot).setContentsMargins(0, 0, 0, 0)
        self.plot.layout().addWidget(self.chart)
        self.chart.setMouseEnabled(x=False, y=False)
        self.chart.setMenuEnabled(False)
        self.chart.hideButtons()
        self.chart.showGrid(y=True, alpha=0.13)
        for pos in ["left", "bottom"]:
            a = self.chart.getAxis(pos)
            a.setPen(pg.mkPen("#314159"))
            a.setTextPen(pg.mkPen("#95a9c5"))
            a.enableAutoSIPrefix(False)
        self.no_data = W.QLabel(
            "Không có dữ liệu trong khoảng đã chọn.\nChỉ ghi số đo khi ứng dụng đang chạy."
        )
        self.no_data.setAlignment(Qt.AlignCenter)
        self.plot.layout().addWidget(self.no_data)
        self.no_data.hide()
        self.curve = self.chart.plot(antialias=True)
        self.tip = self.chart.plot(pen=None)
        self.cursor_line = pg.InfiniteLine(angle=90, pen=pg.mkPen("#8eacbd", width=1, style=Qt.DashLine))
        self.cursor_dot = pg.ScatterPlotItem(size=11, pen=pg.mkPen("#e4f4ff"), brush="#4ce5cc")
        self.chart.addItem(self.cursor_line, ignoreBounds=True)
        self.chart.addItem(self.cursor_dot, ignoreBounds=True)
        self.cursor_line.hide()
        self.cursor_dot.hide()
        self.chart.scene().sigMouseMoved.connect(self.inspect_sample)
        self.chart.scene().sigMouseClicked.connect(lambda e: self.inspect_sample(e.scenePos()))
        self.chart.viewport().installEventFilter(self)

    def tick(self):
        stamp = datetime.now(VN)
        self.clock.setText(stamp.strftime("%H:%M:%S"))
        weekday = ["Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật"][
            stamp.weekday()
        ]
        self.footerRight.setText(weekday + stamp.strftime(", %d/%m/%Y"))
        if self.data and self.data[0].date() != stamp.date():
            self.data = None
            self.refresh()
        self.samples.append(self.room.step(self.state, self.data[1] if self.data else 31))
        self.times.append(stamp.timestamp())
        if self.log:
            try:
                self.log.append(self.times[-1], self.samples[-1])
            except sqlite3.Error:
                self.log.db.close()
                self.log = None
                self.log_status()
        for b in self.metric.buttons():
            b.update()
        if self.bounds is None or self.bounds[0] <= self.times[-1] < self.bounds[1] + 1:
            self.draw()

    def log_status(self):
        if not self.log:
            self.foot.setText("Không ghi được lịch sử trên máy. Đang chạy trực tiếp.")
            self.chooseRange.setEnabled(False)
        else:
            self.foot.setToolTip(self.log.file)

    def update_chart_title(self):
        self.titleGraph.setText(
            "Môi trường trong phòng" if self.width() >= 1450 and self.bounds is None else "Trong phòng"
        )

    def period_bounds(self, stamp):
        now = int(stamp)
        return now - self.last_preset + 1, now

    def select_dates(self):
        dialog = RangeDialog(self, self.bounds or self.data_bounds)
        if dialog.exec_():
            self.show_period(*dialog.bounds)
        self.chooseRange.setChecked(self.bounds is not None)
        dialog.deleteLater()

    def metric_changed(self):
        self.hide_inspection()
        self.draw()

    def choose_interval(self, button):
        self.last_preset = self.interval.id(button)
        self.live()

    def show_period(self, start, end):
        self.bounds = (start, end)
        self.interval.setExclusive(False)
        for button in self.interval.buttons():
            button.setChecked(False)
        self.interval.setExclusive(True)
        self.chooseRange.setChecked(True)
        self.goLive.show()
        self.update_chart_title()
        self.loaded_range = None
        self.hide_inspection()
        self.draw()

    def live(self):
        self.bounds = None
        self.interval.button(self.last_preset).setChecked(True)
        self.chooseRange.setChecked(False)
        self.goLive.hide()
        self.update_chart_title()
        self.loaded_range = None
        self.hide_inspection()
        self.draw()

    def hide_inspection(self):
        self.cursor_line.hide()
        self.cursor_dot.hide()
        W.QToolTip.hideText()

    def read_plot(self, left, right):
        # Longer ranges are periodically resampled, while new samples appear
        # immediately from the short live cache. Fixed historical views are reused.
        key = (left, right)
        fresh = self.loaded_range is None
        if self.loaded_range:
            a, b = self.loaded_range
            fresh = abs(a - left) > 10 or abs(b - right) > 10
            if self.bounds and key != self.loaded_range:
                fresh = True
        fresh |= time.monotonic() - self.loaded_at >= (1 if right - left <= 3600 else 5)
        if self.log and fresh:
            try:
                self.recorded, self.breaks, self.bucket = self.log.read(left, right)
                self.loaded_range = key
                self.loaded_at = time.monotonic()
            except sqlite3.Error:
                self.recorded, self.breaks, self.bucket = [], [], 1
                self.loaded_range = None
        rows = [(row, gap) for row, gap in zip(self.recorded, self.breaks) if left <= row[0] < right + 1] if self.log else []
        last = rows[-1][0][0] if rows else float("-inf")
        for t, values in zip(self.times, self.samples):
            # When a stored last reading is rounded to milliseconds, do not duplicate it.
            if left <= t < right + 1 and t - last >= 0.002:
                rows.append(((t, *values), t - last > 3))
                last = t
        return rows

    def boundary_anchor(self, stamp, before):
        """Find a saved sample outside the displayed window, including previous days."""
        if not self.times:
            return None
        now = self.times[-1]
        row = None
        if self.log:
            try:
                lo, hi = (0, int(stamp) - 1) if before else (int(stamp), int(now))
                if lo <= hi:
                    row = self.log.nearest(stamp, lo, hi)
            except sqlite3.Error:
                pass
        candidates = [
            (t, *values) for t, values in zip(self.times, self.samples)
            if (t < stamp if before else t >= stamp)
        ]
        if row is not None:
            candidates.append(row)
        return min(candidates, key=lambda r: abs(r[0] - stamp)) if candidates else None

    @staticmethod
    def estimate_at(stamp, before, after):
        """Interpolate between known anchors; hold the nearest value if only one exists."""
        if before is not None and after is not None and after[0] > before[0]:
            ratio = max(0.0, min(1.0, (stamp - before[0]) / (after[0] - before[0])))
            return (stamp, *(a + (b - a) * ratio for a, b in zip(before[1:], after[1:])))
        anchor = before if before is not None else after
        return (stamp, *anchor[1:]) if anchor is not None else None

    def complete_plot(self, series, left, right):
        """Add display-only boundary points for elapsed gaps; never extend into the future."""
        end = min(float(right + 1), self.times[-1])
        if end <= left:
            return series, [False] * len(series)
        completed = list(series)
        estimated = [False] * len(completed)
        if not completed:
            before = self.boundary_anchor(left, True)
            after = self.boundary_anchor(end, False)
            start_row = self.estimate_at(left, before, after)
            end_row = self.estimate_at(end, before, after)
            if start_row is not None and end_row is not None:
                return [(start_row, True), (end_row, True)], [True, True]
            return completed, estimated

        first = completed[0][0]
        if first[0] - left > 1:
            start_row = self.estimate_at(left, self.boundary_anchor(left, True), first)
            completed[0] = (first, True)
            completed.insert(0, (start_row, True))
            estimated.insert(0, True)
        last = completed[-1][0]
        if end - last[0] > 1:
            end_row = self.estimate_at(end, last, self.boundary_anchor(end, False))
            completed.append((end_row, True))
            estimated.append(True)
        return completed, estimated

    def draw(self):
        if not self.samples:
            return
        i = self.metric.checkedId()
        color = COLORS[i]
        left, right = self.bounds or self.period_bounds(self.times[-1])
        self.data_bounds = (left, right)
        series, self.view_estimated = self.complete_plot(self.read_plot(left, right), left, right)
        x = [row[0] for row, _ in series]
        y = [row[i + 1] for row, _ in series]
        self.view_times, self.view_values = x, y
        self.view_gaps = [gap for _, gap in series]
        self.view_rows = [row for row, _ in series]
        start, end = (datetime.fromtimestamp(t, VN) for t in (left, right))
        note = "  ·  Có ước tính" if any(self.view_gaps[1:]) or any(self.view_estimated) else ""
        self.timeInfo.setText(f"{start:%d/%m %H:%M} → {end:%d/%m %H:%M}  ·  UTC+7{note}")
        self.timeInfo.setToolTip(
            f"{start:%d/%m/%Y %H:%M:%S} → {end:%d/%m/%Y %H:%M:%S} (UTC+7)\n"
            "Khoảng thiếu được ước tính bằng nội suy giữa các mốc đã ghi, hoặc giữ giá trị gần nhất nếu chỉ có một mốc. Không ước tính thời gian tương lai và không ghi vào lịch sử hoặc Firebase."
        )
        self.timeInfo.show()
        self.chart.setVisible(bool(x))
        self.no_data.setVisible(not x)
        if not x:
            self.curve.clear()
            self.tip.clear()
            self.hide_inspection()
            return
        lo, hi = min(y), max(y)
        pad = max(0.6, (hi - lo) * 0.17)
        base = max(0, lo - pad) if i else lo - pad
        gradient = G.QLinearGradient(0, hi + pad, 0, base)
        gradient.setColorAt(0, art.alpha(color, 96))
        gradient.setColorAt(1, art.alpha(color, 2))
        # Connect measured endpoints for visual continuity, without inserting synthetic samples.
        self.curve.setData(
            x, y, pen=pg.mkPen(color, width=2.6 * self.uiScale),
            connect="all", fillLevel=base, fillBrush=G.QBrush(gradient),
        )
        marks = [len(x) - 1] if not self.view_estimated[-1] else []
        self.tip.setData(
            [x[j] for j in marks], [y[j] for j in marks],
            pen=None, symbol="o", symbolSize=6 * self.uiScale, symbolBrush=color,
            symbolPen=pg.mkPen("#122133", width=1.2),
        )
        self.chart.setXRange(left, right + 1, padding=0)
        self.chart.setYRange(base, hi + pad, padding=0)

    def inspect_sample(self, pos):
        view = self.chart.getViewBox()
        if not self.view_times or not view.sceneBoundingRect().contains(pos):
            self.hide_inspection()
            return
        t = view.mapSceneToView(pos).x()
        left, right = self.data_bounds
        if t > self.times[-1]:
            self.hide_inspection()
            return
        t = max(float(left), t)
        row = None
        if self.log:
            try:
                row = self.log.nearest(t, left, right)
            except sqlite3.Error:
                pass
        if row is None:
            candidates = [(stamp, *values) for stamp, values in zip(self.times, self.samples) if left <= stamp < right + 1]
            if candidates:
                row = min(candidates, key=lambda r: abs(r[0] - t))
        # Snap within a few screen pixels (or 2 seconds on a zoomed-in view).
        tolerance = max(2, 5 * (right - left + 1) / max(1, view.width()))
        j = bisect_left(self.view_times, t)
        estimated = False
        if j < len(self.view_times) and self.view_estimated[j] and abs(self.view_times[j] - t) < 0.002:
            row = self.view_rows[j]
            estimated = True
        elif (0 < j < len(self.view_times) and self.view_gaps[j]
                and (row is None or abs(row[0] - t) > 2)):
            row = self.estimate_at(t, self.view_rows[j - 1], self.view_rows[j])
            estimated = True
        if row is None or abs(row[0] - t) > tolerance:
            self.hide_inspection()
            return
        i = self.metric.checkedId()
        color = COLORS[i]
        self.cursor_line.setValue(row[0])
        self.cursor_dot.setData([row[0]], [row[i + 1]], brush=color)
        self.cursor_line.show()
        self.cursor_dot.show()
        stamp = datetime.fromtimestamp(row[0], VN)
        lines = [f"{stamp:%d/%m/%Y %H:%M:%S}  (UTC+7)"]
        if estimated:
            lines.append("Ước tính (dữ liệu thiếu)")
        prefix = "≈ " if estimated else ""
        lines.extend(
            f"{name}: {prefix}{value:.1f} {unit}" for name, value, unit in zip(METRICS, row[1:], UNITS)
        )
        W.QToolTip.showText(G.QCursor.pos() + C.QPoint(12, 14), "\n".join(lines), self.chart)

    def resize_bubbles(self):
        for b in self.timeline.findChildren(W.QLabel):
            self.fit_bubble(b)

    def fit_bubble(self, b):
        b.ensurePolished()
        width = min(
            max(180, int((self.width() / 2 - 90) * 0.8)),
            b.fontMetrics().horizontalAdvance(b.text()) + round(32 * self.uiScale),
        )
        b.setFixedWidth(width)
        b.setFixedHeight(b.heightForWidth(width) + 2)

    def clear_chat(self):
        self.bot.reset()
        while self.messages.count():
            b = self.messages.takeAt(0).widget()
            b.deleteLater()
        self.history.hide()
        self.emptyState.show()
        self.clear.setEnabled(False)

    def bubble(self, s, bot):
        b = W.QLabel(s)
        b.setTextFormat(Qt.PlainText)
        b.setWordWrap(True)
        b.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b.setProperty("fromBot", bot)
        b.setAccessibleName("Trợ lý" if bot else "Bạn")

        self.messages.addWidget(b, 0, Qt.AlignLeft if bot else Qt.AlignRight)
        self.fit_bubble(b)
        while self.messages.count() > 40:
            self.messages.takeAt(0).widget().deleteLater()

    def ask(self):
        q = self.question.text().strip()
        if not q:
            return
        self.emptyState.hide()
        self.history.show()
        self.clear.setEnabled(True)
        self.bubble(q, False)
        self.bubble(self.bot.reply(q, self.data, self.room, self.state), True)
        self.question.clear()
        self.question.setFocus()

    def quick(self, q):
        self.question.setText(q)
        self.ask()

    def refresh(self):
        if self.reload.isEnabled():
            self.reload.setEnabled(False)
            self.source.setText("Đang cập nhật…")
            self.run(forecast, self.received)

    def received(self, data, err):
        self.reload.setEnabled(True)
        self.error = err
        if err:
            message = (
                "Dữ liệu cũ lúc " + self.data[0].strftime("%H:%M")
                if self.data
                else "Mô phỏng ngoài trời 31°C"
            )
            self.source.setText("Lỗi tải dự báo  ·  " + message)
            self.source.setToolTip(err)
        else:
            self.data = data
            self.source.setText(f"Open-Meteo  /  ECMWF AIFS     •     Cập nhật lúc {data[0]:%H:%M}")
            self.source.setToolTip("Dự báo trong 3 ngày theo giờ Việt Nam")
        self.forecastView.update()

    def configure(self):
        if self.db:
            self.disconnect_firebase()
            return
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Kết nối Firebase")
        dialog.setMinimumWidth(470)
        layout = W.QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(13)
        title = W.QLabel("Firebase Realtime Database")
        title.setStyleSheet("color:#68efd4;font-size:19px;font-weight:bold;")
        layout.addWidget(title)
        info = W.QLabel(
            "Bật Anonymous trong Firebase Authentication. Không cần email hoặc mật khẩu."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        setup = W.QHBoxLayout()
        console = W.QPushButton("Mở Firebase Console")
        copy_rules = W.QPushButton("Sao chép Rules")
        for button in (console, copy_rules):
            button.setAutoDefault(False)
            setup.addWidget(button)
        setup.addStretch()
        layout.addLayout(setup)
        form = W.QFormLayout()
        form.setVerticalSpacing(9)
        fields = []
        for value, (label, hint) in zip(
            self.credentials(),
            [
                ("Database URL", "https://…asia-southeast1.firebasedatabase.app"),
                ("Web API Key", "apiKey trong cấu hình ứng dụng Web"),
            ],
        ):
            field = W.QLineEdit()
            field.setMinimumWidth(345)
            field.setPlaceholderText(hint)
            field.setText(value)
            fields.append(field)
            form.addRow(label, field)
        layout.addLayout(form)
        remember = W.QCheckBox("Tự kết nối khi mở ứng dụng lần sau")
        remember.setChecked(True)
        layout.addWidget(remember)
        result = W.QLabel()
        result.setObjectName("connectionResult")
        result.setWordWrap(True)
        result.setMinimumHeight(48)
        result.setTextFormat(Qt.PlainText)
        layout.addWidget(result)

        actions = W.QHBoxLayout()
        cancel = W.QPushButton("Hủy")
        check = W.QPushButton("Kiểm tra kết nối")
        connect = W.QPushButton("Đồng bộ")
        connect.setObjectName("send")
        connect.setStyleSheet("QPushButton:disabled{background:#23344b;color:#89a0bb;}")
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)
        actions.addStretch()
        actions.addWidget(check)
        actions.addWidget(connect)
        layout.addLayout(actions)
        check.setDefault(True)
        connect.setAutoDefault(False)
        cancel.setAutoDefault(False)
        connect.setToolTip("Đọc trạng thái, tạo thiết bị còn thiếu và ghi số đo mới nhất.")
        check.setToolTip("Đăng nhập và đọc thiết bị. Không ghi vào Realtime Database.")
        client = None
        closed = False

        def message(text, color):
            result.setStyleSheet(f"color:{color}")
            result.setText(text)

        def copy_database_rules():
            try:
                rules = (ROOT / "database.rules.json").read_text(encoding="utf-8")
            except OSError:
                message("Không đọc được database.rules.json trong thư mục dự án.", "#ffbc78")
                return
            W.QApplication.clipboard().setText(rules)
            message(
                "Đã sao chép. Dán vào Realtime Database → Rules của database mới rồi bấm Publish.",
                MINT,
            )

        console.clicked.connect(
            lambda: G.QDesktopServices.openUrl(C.QUrl("https://console.firebase.google.com/"))
        )
        copy_rules.clicked.connect(copy_database_rules)
        copy_rules.setToolTip("Sao chép nội dung database.rules.json để dùng cho database mới.")

        def reset():
            nonlocal client
            client = None
            connect.setEnabled(False)
            message(
                "Bước kiểm tra chỉ đọc dữ liệu. Bấm Đồng bộ để ghi số đo và tạo các thiết bị còn thiếu.",
                "#a3b4cf",
            )

        def checked(state, error):
            if closed:
                return
            for widget in [*fields, check, copy_rules]:
                widget.setEnabled(True)
            if error:
                message(
                    getattr(error, "hint", "Không thể kiểm tra kết nối. Vui lòng thử lại."),
                    "#ffbc78",
                )
                return
            connect.setEnabled(True)
            message(
                (
                    f"Đã xác thực ẩn danh và đọc được {len(state)}/4 thiết bị. Bấm Đồng bộ để ghi dữ liệu."
                    if state
                    else "Đã xác thực ẩn danh. Bấm Đồng bộ để tạo 4 thiết bị đầu tiên."
                ),
                MINT,
            )

        def probe():
            nonlocal client
            reset()
            try:
                client = self.make_firebase(*(f.text() for f in fields))
            except ValueError as exc:
                message(str(exc), "#ffbc78")
                return
            for widget in [*fields, check, copy_rules]:
                widget.setEnabled(False)
            message("Đang xác thực và kiểm tra quyền đọc…", "#a3b4cf")
            self.run(client.check_connection, checked)

        for field in fields:
            field.textChanged.connect(reset)
        reset()
        check.clicked.connect(probe)
        connect.clicked.connect(dialog.accept)
        accepted = dialog.exec_()
        closed = True
        auto_connect = remember.isChecked()
        dialog.deleteLater()
        if accepted and client is not None:
            self.db = client
            self.remember_firebase = (client.url, client.key) if auto_connect else None
            if not auto_connect:
                try:
                    self.save_firebase_config("", "")
                except OSError:
                    W.QMessageBox.warning(
                        self, "Firebase", "Không thể cập nhật tùy chọn tự kết nối trong .env."
                    )
            self.connectBtn.setText("Ngắt kết nối")
            self.set_status("Đang kết nối…")
            self.sync()

    def disconnect_firebase(self):
        self.db = None
        self.remember_firebase = None
        self.pending.clear()
        self.busy = False
        self.set_status("Chạy cục bộ")
        self.connectBtn.setText("Firebase")

    def sync(self):
        if not self.db or self.busy:
            return
        self.busy = True
        db, changes, defaults, row = (
            self.db,
            self.pending.copy(),
            self.state.copy(),
            self.samples[-1],
        )

        def done(state, err):
            if db is not self.db:
                return
            self.busy = False
            if err:
                if isinstance(err, FirebaseError) and not err.retryable:
                    # Stop automatic login attempts for invalid credentials or rules.
                    self.disconnect_firebase()
                self.set_status("Firebase • " + str(err))
                if isinstance(err, FirebaseError):
                    self.cloud.setToolTip(err.hint)
                    if not err.retryable:
                        W.QMessageBox.warning(self, "Firebase", err.hint)
                return
            for k, v in changes.items():
                if self.pending.get(k) == v:
                    del self.pending[k]
            for k, v in state.items():
                if k not in self.pending and self.state[k] != v:
                    self.change(k, v, False)
            self.set_status("Chờ đồng bộ" if self.pending else "Firebase • Đã kết nối")
            if self.remember_firebase:
                settings = self.remember_firebase
                self.remember_firebase = None
                try:
                    self.save_firebase_config(*settings)
                except OSError:
                    W.QMessageBox.warning(
                        self,
                        "Firebase",
                        "Không lưu được cấu hình tự kết nối. Phiên UID vẫn được lưu riêng.",
                    )
            if db.uid:
                self.cloud.setToolTip("Firebase UID: " + db.uid)

        self.run(lambda: db.sync(changes, row, defaults), done)


if __name__ == "__main__":
    os.chdir(ROOT)
    W.QApplication.setAttribute(C.Qt.AA_EnableHighDpiScaling)
    app = W.QApplication(sys.argv)
    app.setFont(art.font(14))
    win = Dashboard()
    win.resize(
        min(1480, app.primaryScreen().availableGeometry().width() - 40),
        min(890, app.primaryScreen().availableGeometry().height() - 70),
    )
    win.show()
    sys.exit(app.exec_())
