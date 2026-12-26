from dotenv import dotenv_values
import os
import sys
from pathlib import Path
from collections import deque
from html import escape
from threading import Thread
from datetime import datetime
from PyQt5 import QtWidgets as W, QtCore as C, QtGui as G, uic
import pyqtgraph as pg
from services import Room, Firebase, forecast, answer, DAYS, NAMES, VN

ROOT = Path(__file__).resolve().parent
METRICS = ["Nhiệt độ (°C)", "Độ ẩm (%)", "Ánh sáng (lx)", "Công suất (W)"]
COLORS = ["#52e9cd", "#68b7ff", "#ffcb69", "#ca9bff"]


def symbol(key, active, phase):
    pix = G.QPixmap(80, 80)
    pix.fill(C.Qt.transparent)
    p = G.QPainter(pix)
    p.setRenderHint(G.QPainter.Antialiasing)
    p.translate(40, 40)
    color = G.QColor("#64f5d9" if active else "#879db9")
    p.setPen(G.QPen(color, 4, C.Qt.SolidLine, C.Qt.RoundCap))
    if key == "fan":
        p.rotate(phase)
        p.setBrush(color)
        for _ in range(3):
            p.drawEllipse(-8, -30, 16, 22)
            p.rotate(120)
        p.drawEllipse(-4, -4, 8, 8)
    elif key == "light":
        p.drawEllipse(-17, -23, 34, 34)
        p.drawLine(-8, 18, 8, 18)
        p.drawLine(-5, 25, 5, 25)
        if active:
            for _ in range(5):
                p.drawLine(-25, -4, -30-phase%6, -4)
                p.rotate(45)
    else:
        if key == "ac":
            p.drawRoundedRect(-29, -23, 58, 29, 6, 6)
            p.drawLine(-21, -2, 21, -2)
            for x in (-15, 0, 15):
                p.drawLine(x, 13, x, 21+phase%9)
        else:
            p.drawRoundedRect(-29, -22, 58, 39, 5, 5)
            p.drawLine(-14, 24, 14, 24)
            if active:
                p.drawLine(-19, 8, -19+phase%39, 8)
    p.end()
    return G.QIcon(pix)


class Dashboard(W.QWidget):
    completed = C.pyqtSignal(object, object, object)

    def __init__(self, online=True):
        super().__init__()
        uic.loadUi(str(ROOT/"dashboard.ui"), self)
        self.logo.setPixmap(G.QPixmap(str(ROOT/"hcmute.png")))
        self.setWindowIcon(G.QIcon(str(ROOT/"hcmute.png")))
        self.setStyleSheet((ROOT/"style.qss").read_text(encoding="utf8"))
        self.layout().setContentsMargins(20, 10, 20, 10)
        self.layout().itemAt(1).layout().setSpacing(14)
        self.logo.setFixedSize(56, 70)
        self.room, self.data, self.phase = Room(), None, 0
        self.db, self.pending, self.busy = None, {}, False
        self.state = dict.fromkeys(NAMES, False)
        self.samples = deque(maxlen=120)
        self.completed.connect(lambda cb, result, err: cb(result, err))
        for k in NAMES:
            b = getattr(self, k)
            b.setIconSize(C.QSize(38, 38))
            b.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Expanding)
            b.clicked.connect(lambda on, key=k: self.change(key, on))
            self.change(k, False, False)
        self.off.clicked.connect(lambda: [self.change(k, False) for k in NAMES])
        self.metric.addItems(METRICS)
        self.chart = pg.PlotWidget(background="#111f33")
        self.chart.setMinimumSize(200, 120)
        self.chart.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)
        W.QVBoxLayout(self.plot).setContentsMargins(0, 0, 0, 0)
        self.plot.layout().addWidget(self.chart)
        self.chart.showGrid(x=True, y=True, alpha=.2)
        self.chart.setMouseEnabled(x=False, y=False)
        self.chart.setMenuEnabled(False)
        self.chart.setLabel("bottom", "Thời gian so với hiện tại (s)")
        self.curve = self.chart.plot()
        self.metric.currentIndexChanged.connect(self.draw)
        self.history.document().setMaximumBlockCount(60)
        self.question.setMaxLength(240)
        self.send.clicked.connect(self.ask)
        self.question.returnPressed.connect(self.ask)
        self.clear.clicked.connect(self.history.clear)
        self.history.setHtml("Chào bạn! Hãy hỏi mình về mưa, nhiệt độ hoặc cách dùng thiết bị ở TP.HCM.")
        self.connectBtn.clicked.connect(self.configure)
        self.reload.clicked.connect(self.refresh)
        self.animate()
        self.tick()
        for delay, fn in [(90, self.animate), (1000, self.tick), (4000, self.sync), (1800000, self.refresh)]:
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
                    self.cloud.setText("Kiểm tra URL trong .env")
                else:
                    self.connectBtn.setText("Ngắt kết nối")
                    self.cloud.setText("Đang kết nối…")
                    self.sync()
            elif any(values):
                self.cloud.setText("Thiếu cấu hình .env")

    @staticmethod
    def credentials():
        config = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
        return [config.get("FIREBASE_" + key) or "" for key in
                ("DATABASE_URL", "API_KEY", "EMAIL", "PASSWORD")]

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

    def change(self, key, on, local=True):
        self.state[key] = on
        if local and self.db:
            self.pending[key] = on
            self.cloud.setText("Chờ đồng bộ")
        b = getattr(self, key)
        b.setChecked(on)
        b.setText(NAMES[key] + ("   ON" if on else "   OFF"))
        b.setIcon(symbol(key, on, 0))
        self.total.setText(str(sum(w*self.state[k] for k, w in zip(NAMES, [12,55,900,100])))+" W")

    def animate(self):
        self.phase = (self.phase+13)%360
        for k, on in self.state.items():
            if on or not self.phase:
                getattr(self, k).setIcon(symbol(k, on, self.phase))

    def tick(self):
        if self.data and self.data[0].date() != datetime.now(VN).date():
            self.data = None
            self.refresh()
        row = self.room.step(self.state, self.data[1] if self.data else 31)
        self.samples.append(row)
        self.values.setText("{:.1f} °C     /     {:.1f} %     /     {} lx     /     {} W".format(*row))
        self.draw()

    def draw(self):
        i = self.metric.currentIndex()
        y = [row[i] for row in self.samples]
        self.curve.setData(list(range(1-len(y), 1)), y, pen=pg.mkPen(COLORS[i], width=2.5),
                           symbol="o" if len(y)<3 else None)
        self.chart.setXRange(min(-10,1-len(y)), 0, padding=.01)
        pad = max(.5, (max(y)-min(y))*.15)
        self.chart.setYRange(min(y)-pad, max(y)+pad, padding=0)

    def ask(self):
        q = self.question.text().strip()
        if q:
            self.history.append('<b style="color:#93c6ff">Bạn</b>　'+escape(q))
            self.history.append('<b style="color:#57eace">AI</b>　'+escape(answer(q, self.data, self.room.temp)))
            self.question.clear()

    def refresh(self):
        if self.reload.isEnabled():
            self.reload.setEnabled(False)
            self.run(forecast, self.received)

    def received(self, data, err):
        self.reload.setEnabled(True)
        if err:
            if not self.data:
                self.now.setText("Chưa có dự báo")
                self.days.setText("Kiểm tra kết nối rồi bấm Cập nhật. Phòng đang mô phỏng với nhiệt độ ngoài trời 31°C.")
            self.source.setText("Lỗi tải • "+err+(" • Dữ liệu cũ "+self.data[0].strftime("%H:%M") if self.data else ""))
            return
        self.data = data
        stamp, temp, days = data
        self.now.setText(f"{temp:.1f} °C   ·   Dự báo lúc {stamp:%H}h")
        self.days.setText("<table width='100%' cellspacing='6'><tr><td>Ngày</td><td>Thấp – Cao</td><td>Mưa</td></tr>"+
            "".join(f"<tr><td>{d}</td><td>{l:.1f} – {h:.1f} °C</td><td>{r:.1f} mm</td></tr>"
                    for d,(l,h,r) in zip(DAYS, days))+"</table>")
        self.source.setText(f"Open-Meteo / ECMWF AIFS   •   {stamp:%d/%m %H:%M}")

    def configure(self):
        if self.db:
            self.db = None
            self.pending.clear()
            self.busy = False
            self.cloud.setText("Chạy cục bộ")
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
            self.cloud.setText("Đang kết nối…")
            self.sync()

    def sync(self):
        if not self.db or self.busy:
            return
        self.busy = True
        db, changes, defaults, row = self.db, self.pending.copy(), self.state.copy(), self.samples[-1]
        def done(state, err):
            if db is not self.db:
                return
            self.busy = False
            if err:
                self.cloud.setText("Firebase • "+err)
                return
            for k,v in changes.items():
                if self.pending.get(k) == v:
                    del self.pending[k]
            for k,v in state.items():
                if k not in self.pending and self.state[k] != v:
                    self.change(k, v, False)
            self.cloud.setText("Chờ đồng bộ" if self.pending else "Firebase • Đã kết nối")
        self.run(lambda: db.sync(changes, row, defaults), done)


if __name__ == "__main__":
    os.chdir(ROOT)
    W.QApplication.setAttribute(C.Qt.AA_EnableHighDpiScaling)
    app = W.QApplication(sys.argv)
    win = Dashboard()
    win.resize(min(1120, app.primaryScreen().availableGeometry().width()-40),
               min(740, app.primaryScreen().availableGeometry().height()-70))
    win.show()
    sys.exit(app.exec_())
