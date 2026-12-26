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


def test_history_and_chat():
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from history_store import History, RangeDialog
    from assistant_local import Assistant
    from services import Room
    from datetime import timedelta
    import time

    app = W.QApplication.instance() or W.QApplication([])
    now = int(time.time())
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "history.sqlite3"
        original = History(path)
        for dt in [0, 1, 2, 80, 81, 83]:
            original.append(now - 3600 + dt, [28 + dt / 50, 60, 45, 0])
        original.db.close()
        win = Dashboard(False, path)
        win.show()
        win.resize(1240, 730)
        app.processEvents()
        assert "Cơ sở và ứng dụng IoT" == win.sub.text()
        assert win.top.itemAt(0).widget() is win.logo
        d = RangeDialog(win)
        d.start.setDateTime(d.end.dateTime())
        d.accept()
        assert not d.error.isHidden() and not d.result()
        a = datetime.fromtimestamp(now - 3600, VN)
        d.set_range(a, a + timedelta(seconds=81))
        d.accept()
        assert d.bounds == (now - 3600, now - 3519)
        win.show_period(*d.bounds)
        assert len(win.view_times) == 5 and win.view_values[0] == 28
        app.processEvents()
        win.grab()
        win.tick()
        assert len(win.view_times) == 5
        win.metric1.click()
        assert win.view_values[-1] == 60
        win.show_period(now - 80000, now - 1)
        assert win.bucket > 1 and win.recorded
        win.show_period(now - 7200, now - 4000)
        assert win.no_data.isVisible()
        win.goLive.click()
        assert win.bounds is None and win.chart.isVisible()
        win.log.db.close()
        win.close()
    room = Room()
    state = dict.fromkeys(NAMES, False)
    bot = Assistant()
    rain = [0.0] * 72
    rain[24 + 15] = 1.5
    data = (
        datetime.now(VN),
        30,
        [(21.0, 29.0, 0.0), (23.0, 33.0, 1.5), (22.0, 30.0, 0.0)],
        [30.0] * 72,
        rain,
    )

    def ask(q):
        r = bot.reply(q, data, room, state)
        print(q, r)
        return r

    assert "bật quạt" in ask("Nên bật quạt không?")
    state["fan"] = True
    assert "Quạt đang bật" in ask("nen bat quat khong")
    assert "55 W" in ask("Nó tốn bao nhiêu điện?")
    assert "55 W" in ask("Tổng công suất là bao nhiêu?")
    assert "dưới 0,1" in ask("Hôm nay có mưa không?")
    assert "1.5 mm" in ask("Còn chiều mai?")
    assert "15h" in ask("Mấy giờ?")
    assert "1.5 mm" in ask("Ngày mai từ 14h đến 17h có mưa không?")
    assert "30.0°C" in ask("Mai 15h bao nhiêu độ?")
    assert "1.5 mm" in ask("3 giờ chiều mai mưa không?")
    assert "70.0%" in ask("Độ ẩm phòng hiện tại?")
    assert "Quạt đang bật" in bot.reply("Quạt đang bật không?", None, room, state)
    bot.reset()
    assert bot.topic is None
    print("OK - persistence, range selection, assistant and context")


if __name__ == "__main__":
    application = W.QApplication.instance() or W.QApplication([])
    test_dashboard()
    test_history_and_chat()
