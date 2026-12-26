"""Run with python test_app.py. No credentials, network or real equipment needed."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from unittest.mock import patch
from PyQt5 import QtWidgets as W
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from main import Dashboard
from services import forecast, Firebase, datetime, VN, NAMES


def test_dashboard():
    app = W.QApplication.instance() or W.QApplication([])
    win = Dashboard(False)
    win.show()
    app.processEvents()
    assert not win.db
    win.received(None, "Timeout")
    assert "31°C" in win.source.text()
    for k in NAMES:
        QTest.mouseClick(getattr(win, k), Qt.LeftButton)
    for _ in range(30):
        win.tick()
    assert win.samples[-1][3] == 1067 and win.room.temp < 27
    with patch("services.requests.get") as get:
        get.return_value.json.return_value = {
            "hourly": {
                "temperature_2m": [30] * 72,
                "precipitation": [0.1] * 72,
                "time": [str(datetime.now(VN).date())],
            }
        }
        win.received(forecast(), "")
    for t in (30, 60, 120):
        getattr(win, "range" + str(t)).click()
        assert win.interval.checkedId() == t
        for i in range(4):
            getattr(win, "metric" + str(i)).click()
            assert win.metric.checkedId() == i and win.curve.yData[-1] == win.samples[-1][i]
    win.tv.click()
    win.tick()
    assert win.samples[-1][3] == 967
    win.quick0.click()
    assert "Ngày mai" in win.messages.itemAt(1).widget().text()
    win.quick1.click()
    win.quick2.click()
    win.question.setText("Ngày mai có mưa không?")
    QTest.keyClick(win.question, Qt.Key_Return)
    assert win.messages.count() == 8
    for w, h in [(1920, 1000), (1366, 680), (1024, 615)]:
        win.resize(w, h)
        for _ in range(3):
            app.processEvents()
        win.grab()
        for k in range(win.messages.count()):
            b = win.messages.itemAt(k).widget()
            assert b.height() >= b.heightForWidth(b.width())
        assert win.emptyState.isHidden()
    win.clear.click()
    assert win.messages.count() == 0 and win.emptyState.isVisible()
    win.off.click()
    win.tick()
    assert win.samples[-1][3] == 0
    with patch("services.requests") as http:
        http.post.return_value.json.return_value = {"idToken": "mock", "localId": "demo"}
        http.get.return_value.json.return_value = {"light": True}
        db = Firebase("https://demo.firebaseio.com", "mock", "mock", "mock")
        assert db.sync({"light": True}, win.samples[-1], win.state)["light"]
        assert http.patch.call_count == 2 and http.put.called
        win.db = db
        win.run = lambda job, cb: cb(job(), "")
        win.sync()
        assert win.state["light"]
        win.light.click()
        http.get.return_value.json.return_value = {"light": False}
        win.sync()
        assert not win.pending and not win.state["light"]
    win.close()
    print("OK - devices, charts, weather, assistant, layout and mocked Firebase")


if __name__ == "__main__":
    test_dashboard()
