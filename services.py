import re
import time
import unicodedata
from datetime import datetime, timezone, timedelta
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import KNeighborsClassifier

VN = timezone(timedelta(hours=7))
NAMES = dict(light="Đèn", fan="Quạt", ac="Máy lạnh", tv="Tivi")
DAYS = ["Hôm nay", "Ngày mai", "Ngày kia"]


def forecast():
    response = requests.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": 10.7769, "longitude": 106.7009, "timezone": "Asia/Ho_Chi_Minh",
        "models": "ecmwf_aifs025_single", "forecast_days": 3,
        "hourly": "temperature_2m,precipitation"}, timeout=10)
    response.raise_for_status()
    h = response.json()["hourly"]
    temp = list(map(float, h["temperature_2m"]))
    rain = list(map(float, h["precipitation"]))
    stamp = datetime.now(VN)
    if len(temp) < 72 or len(rain) < 72 or h["time"][0][:10] != str(stamp.date()):
        raise ValueError("Incomplete forecast")
    days = [(min(temp[i:i+24]), max(temp[i:i+24]), sum(rain[i:i+24]))
            for i in (0, 24, 48)]
    return stamp, temp[stamp.hour], days


def normalize(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c))))


samples = {
    "rain": ["co mua khong", "mua", "luong mua", "mang o", "can ao mua khong", "troi mua"],
    "heat": ["nhiet do", "bao nhieu do", "nong khong", "troi lanh khong", "nong nhat", "mat khong"],
    "device": ["nen bat quat khong", "may lanh", "dieu hoa", "goi y thiet bi", "dung quat hay may lanh"],
    "day": ["du bao", "thoi tiet", "troi the nao", "thoi tiet ra sao", "du bao thoi tiet"],
}
texts, labels = zip(*[(x, k) for k, values in samples.items() for x in values])
vector = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
model = KNeighborsClassifier(n_neighbors=1, metric="cosine").fit(vector.fit_transform(texts), labels)


def answer(question, data, indoor):
    q = normalize(question)
    if q in ("chao", "xin chao", "hi", "hello"):
        return "Chào bạn! Mình có thể trả lời về nhiệt độ, mưa và gợi ý dùng quạt hoặc máy lạnh."
    if re.search(r'\b(tuan|hom qua|gio nao|may gio|buoi|sang|chieu|toi nay|do am|gio manh|ha noi|da nang)\b', q):
        return "Mình chỉ có dự báo tổng hợp theo ngày cho TP.HCM trong 3 ngày."
    i = 2 if re.search(r'\b(mot|kia)\b', q) else int("mai" in q)
    x = vector.transform([re.sub(r'\b(hom nay|ngay mai|mai|ngay kia|ngay mot|bay gio|hien tai)\b', '', q)])
    if model.kneighbors(x)[0][0, 0] > .73:
        return "Bạn thử hỏi “Mai có mưa không?”, “Hôm nay bao nhiêu độ?” hoặc “Nên bật quạt không?”"
    intent = model.predict(x)[0]
    if not data or data[0].date() != datetime.now(VN).date():
        return "Chưa có dự báo mới. Hãy kiểm tra mạng và bấm Cập nhật."
    low, high, rain = data[2][i]
    result = f"{DAYS[i]} ở TP.HCM"
    if intent == "device":
        tip = "cân nhắc bật máy lạnh" if high >= 32 and indoor >= 29 else (
            "thử bật quạt" if indoor >= 26 else "có thể tắt bớt thiết bị làm mát")
        return f"{result} dự báo cao nhất {high:.1f}°C. Phòng hiện {indoor:.1f}°C, bạn {tip}."
    if intent == "heat" and not i and ("bay gio" in q or "hien tai" in q):
        return f"TP.HCM lúc {data[0]:%H}h dự báo {data[1]:.1f}°C."
    wet = f"lượng mưa dự báo {rain:.1f} mm" if rain >= .1 else "dự báo dưới 0,1 mm mưa"
    if intent == "rain":
        return f"{result}, {wet}." + (" Bạn nên mang theo ô." if rain >= 1 else "")
    return f"{result}, nhiệt độ từ {low:.1f} đến {high:.1f}°C, {wet}."


class Room:
    def __init__(self):
        self.temp, self.rh = 29., 70.

    def step(self, state, outside=31):
        lamp, fan, ac, tv = [state[k] for k in NAMES]
        watts = 12*lamp + 55*fan + 900*ac + 100*tv
        target = (24 if ac else outside*.65 + 10) + .2*lamp + .6*tv + .1*fan
        self.temp += (target-self.temp)*(.035 + .015*fan)
        self.rh += ((52 if ac else 70)-self.rh)*.04
        return [self.temp, self.rh, 45+350*lamp+18*tv, watts]


class Firebase:
    def __init__(self, url, key, email, password):
        self.url = url.rstrip("/")
        if not re.fullmatch(r'https://[a-z0-9-]+(?:\.[a-z0-9-]+)?\.(?:firebaseio\.com|firebasedatabase\.app)', self.url):
            raise ValueError("URL Firebase không hợp lệ")
        self.key, self.email, self.password = key, email, password
        self.expiry = 0

    def sync(self, changes, readings, defaults):
        if time.monotonic() >= self.expiry:
            r = requests.post("https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword",
                              params={"key": self.key}, json={"email": self.email,
                              "password": self.password, "returnSecureToken": True}, timeout=8)
            r.raise_for_status()
            user = r.json()
            self.path = self.url + "/homes/" + user["localId"]
            self.token = user["idToken"]
            self.expiry = time.monotonic() + 3300
        opts = dict(params={"auth": self.token}, timeout=8)
        url = self.path + "/devices.json"
        if changes:
            requests.patch(url, json=changes, **opts).raise_for_status()
        r = requests.get(url, **opts)
        r.raise_for_status()
        state = r.json() or {}
        missing = {k: v for k, v in defaults.items() if k not in state}
        if missing:
            requests.patch(url, json=missing, **opts).raise_for_status()
        payload = dict(zip(["temperature", "humidity", "lux", "watts"], readings))
        payload["timestamp"] = {".sv": "timestamp"}
        requests.put(self.path+"/latest.json", json=payload, **opts).raise_for_status()
        return {k: state[k] for k in NAMES if type(state.get(k)) is bool}
