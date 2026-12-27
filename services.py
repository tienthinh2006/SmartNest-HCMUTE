import re
import os
import json
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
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
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": 10.7769,
            "longitude": 106.7009,
            "timezone": "Asia/Ho_Chi_Minh",
            "models": "ecmwf_aifs025_single",
            "forecast_days": 3,
            "hourly": "temperature_2m,precipitation",
        },
        timeout=10,
    )
    response.raise_for_status()
    h = response.json()["hourly"]
    temp = list(map(float, h["temperature_2m"]))
    rain = list(map(float, h["precipitation"]))
    stamp = datetime.now(VN)
    if len(temp) < 72 or len(rain) < 72 or h["time"][0][:10] != str(stamp.date()):
        raise ValueError("Incomplete forecast")
    days = [
        (min(temp[i : i + 24]), max(temp[i : i + 24]), sum(rain[i : i + 24])) for i in (0, 24, 48)
    ]
    return stamp, temp[stamp.hour], days, temp, rain


def normalize(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c))))


samples = {
    "rain": ["co mua khong", "mua", "luong mua", "mang o", "can ao mua khong", "troi mua"],
    "heat": ["nhiet do", "bao nhieu do", "nong khong", "troi lanh khong", "nong nhat", "mat khong"],
    "device": [
        "nen bat quat khong",
        "may lanh",
        "dieu hoa",
        "goi y thiet bi",
        "dung quat hay may lanh",
    ],
    "day": ["du bao", "thoi tiet", "troi the nao", "thoi tiet ra sao", "du bao thoi tiet"],
}
texts, labels = zip(*[(x, k) for k, values in samples.items() for x in values])
vector = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
model = KNeighborsClassifier(n_neighbors=1, metric="cosine").fit(
    vector.fit_transform(texts), labels
)


class Room:
    def __init__(self):
        self.temp, self.rh = 29.0, 70.0

    def step(self, state, outside=31):
        lamp, fan, ac, tv = [state[k] for k in NAMES]
        watts = 12 * lamp + 55 * fan + 900 * ac + 100 * tv
        target = (24 if ac else outside * 0.65 + 10) + 0.2 * lamp + 0.6 * tv + 0.1 * fan
        self.temp += (target - self.temp) * (0.035 + 0.015 * fan)
        self.rh += ((52 if ac else 70) - self.rh) * 0.04
        return [self.temp, self.rh, 45 + 350 * lamp + 18 * tv, watts]


class FirebaseError(Exception):
    """Only display messages we control. HTTP errors may contain tokens and API keys."""

    def __init__(self, title, hint, retryable=False):
        super().__init__(title)
        self.hint = hint
        self.retryable = retryable


class Firebase:
    AUTH_URL = "https://identitytoolkit.googleapis.com/v1/accounts:signUp"
    REFRESH_URL = "https://securetoken.googleapis.com/v1/token"

    def __init__(self, url, key, session_dir):
        self.url = url.strip().rstrip("/")
        self.key = key.strip()
        if not all((self.url, self.key)):
            raise ValueError("Nhập đủ Database URL và Web API Key.")
        if not re.fullmatch(
            r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)?\.(?:firebaseio\.com|firebasedatabase\.app)",
            self.url,
        ):
            raise ValueError(
                "Dùng URL gốc ở thẻ Data của Realtime Database, không thêm /homes hay .json."
            )
        self.expiry = 0
        namespace = hashlib.sha256(self.url.encode("utf-8")).hexdigest()
        self.session_file = Path(session_dir) / (namespace + ".json")
        self.uid = None

    @staticmethod
    def _request(method, url, *, login=False, **kwargs):
        try:
            response = method(url, timeout=8, **kwargs)
            response.raise_for_status()
        except requests.HTTPError as exc:
            status = exc.response.status_code
            if status >= 500:
                raise FirebaseError(
                    "Lỗi máy chủ", "Ứng dụng sẽ thử lại khi đồng bộ.", True
                ) from None
            if login:
                try:
                    error = exc.response.json()["error"]["message"].split(" : ")[0]
                except (ValueError, KeyError, AttributeError, TypeError):
                    error = ""
                if error in {
                    "TOKEN_EXPIRED",
                    "INVALID_REFRESH_TOKEN",
                    "USER_NOT_FOUND",
                    "PROJECT_NUMBER_MISMATCH",
                }:
                    raise FirebaseError(
                        "Phiên Firebase không còn hợp lệ",
                        "Kiểm tra project, API Key và UID đã tạo trong Authentication. Ứng dụng giữ phiên cũ để tránh mất quyền vào dữ liệu.",
                    ) from None
                if error in {
                    "OPERATION_NOT_ALLOWED",
                    "CONFIGURATION_NOT_FOUND",
                    "ADMIN_ONLY_OPERATION",
                }:
                    raise FirebaseError(
                        "Chưa bật xác thực ẩn danh",
                        "Bật Anonymous trong Authentication → Sign-in method.",
                    ) from None
                if error == "USER_DISABLED":
                    raise FirebaseError(
                        "Tài khoản bị khóa",
                        "Kiểm tra trạng thái người dùng trong Authentication → Users.",
                    ) from None
                if error == "TOO_MANY_ATTEMPTS_TRY_LATER" or status == 429:
                    raise FirebaseError("Quá nhiều lần thử", "Chờ một lúc rồi thử lại.") from None
                raise FirebaseError(
                    "Lỗi đăng nhập", "Kiểm tra Web API Key, project và phương thức Anonymous."
                ) from None
            if status in (401, 403):
                raise FirebaseError(
                    "Bị từ chối truy cập",
                    "Kiểm tra Rules theo UID và đảm bảo URL cùng project với Web API Key.",
                ) from None
            if status == 404:
                raise FirebaseError(
                    "Không tìm thấy database", "Kiểm tra URL gốc ở thẻ Data của Realtime Database."
                ) from None
            raise FirebaseError(
                f"Lỗi database {status}",
                "Kiểm tra URL và cấu trúc dữ liệu trong Realtime Database.",
            ) from None
        except requests.RequestException:
            raise FirebaseError(
                "Lỗi mạng", "Kiểm tra kết nối Internet rồi thử lại.", True
            ) from None
        return response

    def _load_session(self):
        try:
            data = json.loads(self.session_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise FirebaseError(
                "Không đọc được phiên Firebase",
                "Giữ lại tệp phiên và kiểm tra quyền truy cập dữ liệu ứng dụng.",
            ) from None
        if (
            not isinstance(data, dict)
            or not self._valid_uid(data.get("uid"))
            or not isinstance(data.get("refresh_token"), str)
            or not data["refresh_token"]
        ):
            raise FirebaseError(
                "Phiên Firebase bị lỗi",
                "Giữ lại tệp phiên. Không tự tạo UID mới để tránh mất quyền vào dữ liệu.",
            )
        return data

    @staticmethod
    def _valid_uid(uid):
        return isinstance(uid, str) and bool(uid) and not any(c in uid for c in "/.#$[]?")

    def _save_session(self, uid, refresh_token):
        # mkstemp/NamedTemporaryFile creates restrictive permissions on POSIX.
        # On Windows this file lives under the current user's local app data.
        tmp = None
        try:
            self.session_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.session_file.parent, delete=False
            ) as f:
                tmp = Path(f.name)
                json.dump({"uid": uid, "refresh_token": refresh_token}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.session_file)
        except OSError:
            raise FirebaseError(
                "Không lưu được phiên Firebase",
                "Kiểm tra quyền ghi trong thư mục dữ liệu ứng dụng. Không tiếp tục đồng bộ nếu chưa lưu được UID.",
            ) from None
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def _login(self):
        if time.monotonic() < self.expiry:
            return
        session = self._load_session()
        # First sign-in creates an anonymous Firebase account. Restart and token
        # renewal exchange the stored refresh token for the same UID.
        if session is None:
            response = self._request(
                requests.post,
                self.AUTH_URL,
                login=True,
                params={"key": self.key},
                json={"returnSecureToken": True},
            )
            names = ("localId", "idToken", "refreshToken", "expiresIn")
        else:
            response = self._request(
                requests.post,
                self.REFRESH_URL,
                login=True,
                params={"key": self.key},
                data={"grant_type": "refresh_token", "refresh_token": session["refresh_token"]},
            )
            names = ("user_id", "id_token", "refresh_token", "expires_in")
        try:
            uid, token, refresh, expires = (response.json()[k] for k in names)
            expires = int(expires)
            if (
                not self._valid_uid(uid)
                or not isinstance(token, str)
                or not token
                or not isinstance(refresh, str)
                or not refresh
                or expires <= 0
            ):
                raise ValueError
            if session is not None and uid != session["uid"]:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            raise FirebaseError(
                "Lỗi xác thực Firebase",
                "Máy chủ không trả về phiên hoặc UID hợp lệ. Kiểm tra cấu hình project.",
            ) from None
        self._save_session(uid, refresh)
        self.uid = uid
        self.path = self.url + "/homes/" + uid
        self.token = token
        self.expiry = time.monotonic() + max(1, expires - min(300, expires / 2))

    def _database(self, method, node, **kwargs):
        return self._request(
            method, f"{self.path}/{node}.json", params={"auth": self.token}, **kwargs
        )

    def _devices(self):
        response = self._database(requests.get, "devices")
        try:
            state = response.json()
        except ValueError:
            raise FirebaseError("Lỗi dữ liệu", "Database trả về dữ liệu không hợp lệ.") from None
        if state is None:
            return {}
        if not isinstance(state, dict) or any(
            type(state[k]) is not bool for k in NAMES if k in state
        ):
            raise FirebaseError(
                "Sai kiểu dữ liệu",
                "Các giá trị trong devices phải là boolean true hoặc false, không đặt trong dấu nháy.",
            )
        return {k: state[k] for k in NAMES if k in state}

    def check_connection(self):
        """Sign in and check read access without creating devices or publishing telemetry."""
        self._login()
        return self._devices()

    def sync(self, changes, readings, defaults):
        self._login()
        if changes:
            self._database(requests.patch, "devices", json=changes)
        state = self._devices()
        missing = {k: v for k, v in defaults.items() if k not in state}
        if missing:
            self._database(requests.patch, "devices", json=missing)
        payload = dict(zip(["temperature", "humidity", "lux", "watts"], readings))
        payload["timestamp"] = {".sv": "timestamp"}
        self._database(requests.put, "latest", json=payload)
        return state
