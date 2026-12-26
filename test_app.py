import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from main import *
from unittest.mock import patch, Mock
app = W.QApplication([])
win = Dashboard(False)
win.show()
app.processEvents()
print(win.minimumSizeHint())
for k in NAMES:
    getattr(win,k).click()
for _ in range(30):
    win.tick()
assert win.samples[-1][3]==1067 and win.room.temp<27
with patch("services.requests.get") as get:
    get.return_value.json.return_value = {"hourly":{"temperature_2m":[30]*72,"precipitation":[.1]*72,"time":[str(datetime.now(VN).date())]}}
    win.received(forecast(),"")
for q in ["Ngày mai có mưa không?", "Nên bật máy lạnh không?", "Hôm nay bao nhiêu độ?"]:
    win.question.setText(q)
    win.send.click()
print(win.history.toPlainText())
assert "Ngày mai" in win.history.toPlainText()
win.metric.setCurrentIndex(3)
win.tv.click()
for _ in range(15): win.tick()
win.resize(1080,680)
app.processEvents()
win.grab().save("/tmp/preview.png")
win.off.click()
win.tick()
assert win.samples[-1][3]==0
with patch("services.requests") as http:
    http.post.return_value.json.return_value={"idToken":"mock","localId":"demo"}
    http.get.return_value.json.return_value={"light":True}
    db=Firebase("https://demo.firebaseio.com","mock","mock","mock")
    assert db.sync({"light":True},win.samples[-1],win.state)["light"]
    assert http.patch.call_count==2 and http.put.called
print("OK")
