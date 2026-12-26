import os
import re
import sys
import time
from pathlib import Path
from collections import deque
from threading import Thread
from datetime import datetime
from dotenv import dotenv_values
from PyQt5 import QtWidgets as W, QtCore as C, QtGui as G, uic
from PyQt5.QtCore import Qt
import pyqtgraph as pg
import art
from art import COLORS, METRICS, POWER, UNITS, MINT
from services import Room, Firebase, forecast, answer, NAMES, VN

ROOT = Path(__file__).resolve().parent


class ClockAxis(pg.AxisItem):
    def tickStrings(self, values, scale, spacing):
        return [datetime.fromtimestamp(v, VN).strftime("%H:%M:%S") for v in values]


class Dashboard(W.QWidget):
    completed = C.pyqtSignal(object, object, object)

    def __init__(self, online=True):
        super().__init__()
        uic.loadUi(str(ROOT / "dashboard.ui"), self)
        self.setWindowIcon(G.QIcon(str(ROOT / "hcmute.png")))
        self.logo.setPixmap(G.QPixmap(str(ROOT / "hcmute.png")))
        self.brand.setText('Smart<span style="color:#4ce5cc">Nest</span>')
        self.theme = (ROOT / "style.qss").read_text(encoding="utf8")
        self.uiScale = None
        self.course = self.sub.text()
        self.db, self.pending, self.busy = None, {}, False
        self.room, self.data, self.error = Room(), None, ""
        self.state = dict.fromkeys(NAMES, False)
        self.motion = dict.fromkeys(NAMES, 0.0)
        self.phase = 0.0
        self.samples = deque(maxlen=120)
        self.times = deque(maxlen=120)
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
        for t in (30, 60, 120):
            b = getattr(self, "range" + str(t))
            self.interval.addButton(b, t)
        self.metric0.setChecked(True)
        self.range120.setChecked(True)
        self.metric.buttonClicked.connect(self.draw)
        self.interval.buttonClicked.connect(self.draw)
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
        self.set_status("Chạy cục bộ")
        self.setMinimumSize(930, 580)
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
                    self.db = Firebase(*values)
                except ValueError:
                    self.set_status("Kiểm tra URL trong .env")
                else:
                    self.connectBtn.setText("Ngắt kết nối")
                    self.set_status("Đang kết nối…")
                    self.sync()
            elif any(values):
                self.set_status("Thiếu cấu hình .env")

    @staticmethod
    def credentials():
        config = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
        return [
            config.get("FIREBASE_" + key) or ""
            for key in ("DATABASE_URL", "API_KEY", "EMAIL", "PASSWORD")
        ]

    @C.pyqtSlot(object, object, object)
    def finish_job(self, callback, result, err):
        callback(result, err)

    def run(self, job, callback):
        def worker():
            try:
                result = job()
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", "")
                self.completed.emit(callback, None, f"{type(exc).__name__} {status}")
            else:
                self.completed.emit(callback, result, "")

        Thread(target=worker, daemon=True).start()

    def set_status(self, status):
        ok = status == "Firebase • Đã kết nối"
        err = "Error" in status or ".env" in status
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
        self.sub.setText(self.course if width >= 1230 else "")
        self.sub.setStyleSheet("" if width >= 1230 else "border:none; padding:0;")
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
        self.house.setPixmap(art.icon("house", u(42), MINT))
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
        self.curve = self.chart.plot(antialias=True)
        self.tip = self.chart.plot()
        self.chart.scene().sigMouseMoved.connect(self.inspect_sample)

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
        for b in self.metric.buttons():
            b.update()
        self.draw()

    def draw(self):
        if not self.samples:
            return
        i = self.metric.checkedId()
        span = self.interval.checkedId()
        color = COLORS[i]
        x = list(self.times)[-span:]
        y = [r[i] for r in list(self.samples)[-span:]]
        lo, hi = min(y), max(y)
        pad = max(0.6, (hi - lo) * 0.17)
        base = max(0, lo - pad) if i else lo - pad
        gradient = G.QLinearGradient(0, hi + pad, 0, base)
        gradient.setColorAt(0, art.alpha(color, 96))
        gradient.setColorAt(1, art.alpha(color, 2))
        self.curve.setData(
            x,
            y,
            pen=pg.mkPen(color, width=2.6 * self.uiScale),
            fillLevel=base,
            fillBrush=G.QBrush(gradient),
        )
        self.tip.setData(
            [x[-1]],
            [y[-1]],
            symbol="o",
            symbolSize=9 * self.uiScale,
            symbolBrush=color,
            symbolPen=pg.mkPen("#122133", width=1.4),
        )
        left = min(x[-1] - 10, x[0])
        dx = (x[-1] - left) * 0.017
        self.chart.setXRange(left - dx, x[-1] + dx, padding=0)
        self.chart.setYRange(base, hi + pad, padding=0)

    def inspect_sample(self, pos):
        if not self.times:
            return
        index = self.metric.checkedId()
        x = self.chart.getViewBox().mapSceneToView(pos).x()
        idx = min(
            range(max(0, len(self.times) - self.interval.checkedId()), len(self.times)),
            key=lambda i: abs(self.times[i] - x),
        )
        stamp = datetime.fromtimestamp(self.times[idx], VN)
        value = self.samples[idx][index]
        W.QToolTip.showText(
            G.QCursor.pos(),
            f"{stamp:%H:%M:%S}    {METRICS[index]}  {value:.1f} {UNITS[index]}",
            self.chart,
        )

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
        self.bubble(answer(q, self.data, self.room.temp), True)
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
            self.db = None
            self.pending.clear()
            self.busy = False
            self.set_status("Chạy cục bộ")
            self.connectBtn.setText("Firebase")
            return
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Firebase Realtime Database")
        form = W.QFormLayout(dialog)
        values = self.credentials()
        fields = []
        for label in ["Database URL", "Web API Key", "Email", "Mật khẩu"]:
            field = W.QLineEdit()
            field.setMinimumWidth(350)
            if label == "Mật khẩu":
                field.setEchoMode(W.QLineEdit.Password)
            field.setText(values[len(fields)])
            fields.append(field)
            form.addRow(label, field)
        ok = W.QPushButton("Kết nối và lấy trạng thái từ Firebase")
        form.addRow(ok)
        ok.clicked.connect(dialog.accept)
        if dialog.exec_():
            try:
                self.db = Firebase(*(f.text().strip() for f in fields[:3]), fields[3].text())
            except ValueError as e:
                W.QMessageBox.warning(self, "Firebase", str(e))
                return
            self.connectBtn.setText("Ngắt kết nối")
            self.set_status("Đang kết nối…")
            self.sync()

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
                self.set_status("Firebase • " + err)
                return
            for k, v in changes.items():
                if self.pending.get(k) == v:
                    del self.pending[k]
            for k, v in state.items():
                if k not in self.pending and self.state[k] != v:
                    self.change(k, v, False)
            self.set_status("Chờ đồng bộ" if self.pending else "Firebase • Đã kết nối")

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
