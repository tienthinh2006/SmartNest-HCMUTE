"""Small, offline Vietnamese assistant grounded in live simulation and forecast data."""

import re
from datetime import datetime
from services import NAMES, DAYS, VN, normalize, vector, model
from art import POWER

HELP = "Mình có thể xem thời tiết TP.HCM trong 3 ngày và kiểm tra thiết bị. Bạn thử “Chiều mai mấy giờ mưa?” hoặc “Thiết bị nào đang bật?”"
DEVICES = {
    "fan": r"quat",
    "ac": r"may lanh|dieu hoa|may dieu hoa|ac",
    "light": r"den|bong den",
    "tv": r"tivi|ti vi|tv",
}
SLOTS = {
    "sang": (6, 12, "buổi sáng"),
    "trua": (11, 14, "buổi trưa"),
    "chieu": (12, 18, "buổi chiều"),
    "toi": (18, 24, "buổi tối"),
    "dem": (20, 24, "ban đêm"),
}


def has(q, rx):
    return bool(re.search(r"\b(?:" + rx + r")\b", q))


def describe_day(q):
    if has(q, "ngay kia|ngay mot|mai kia|mot ngay nua sau mai"):
        return 2
    if has(q, "mai|tomorrow"):
        return 1
    if has(q, "hom nay|nay|bay gio|hien tai|luc nay"):
        return 0
    return None


def parse_period(q):
    match = re.search(r"\b(\d{1,2})\s*(?:h|gio)(?:\s*(\d{1,2}))?\b", q)
    if match:
        hour = int(match[1])
        if has(q, "chieu|toi|dem|pm|trua") and 0 < hour < 12:
            hour += 12
        if hour > 23:
            return "invalid"
        return (hour, hour + 1, f"lúc {hour:02d}:00")
    if has(q, "bay gio|hien tai|luc nay|ngay luc nay"):
        hour = datetime.now(VN).hour
        return (hour, hour + 1, f"lúc {hour:02d}:00")
    if has(q, "may gio|gio nao|khi nao") and not has(q, "sang|trua|chieu|toi|dem"):
        return None
    if has(q, "toi nay|buoi toi|toi mai|toi ngay|dem nay") or q in ["toi", "con toi thi sao"]:
        return SLOTS["toi"]
    for slot in ["sang", "trua", "chieu", "dem"]:
        if has(q, slot):
            return SLOTS[slot]
    return None


def advice(key, q, room, state):
    on = state[key]
    temp = room.temp
    status = f"{NAMES[key]} đang {'bật' if on else 'tắt'}"
    if has(q, "cong suat|watt|bao nhieu w|ton dien|tieu thu|bao nhieu dien"):
        return (
            f"{status}, công suất mô phỏng là {POWER[key]} W."
            if on
            else f"{status}, công suất hiện tại là 0 W. Khi bật, thiết bị dùng {POWER[key]} W."
        )
    if has(q, "dang|bat chua|trang thai|co bat khong") and not has(q, "nen|can"):
        return status + "."
    if re.match(r"^(hay |giup toi |lam on )?(bat|mo|tat) ", q) and not has(
        q, "khong|ko|co nen|duoc khong"
    ):
        return f"{status}. Mình chỉ tư vấn. Bạn có thể bấm thẻ {NAMES[key]} để đổi trạng thái."
    if key == "fan":
        if on:
            tip = (
                "Bạn có thể để quạt chạy cho thoáng."
                if temp >= 27
                else "Nếu đã thấy mát, bạn có thể tắt quạt để tiết kiệm 55 W."
            )
        else:
            tip = (
                "Bạn nên thử bật quạt để dễ chịu hơn."
                if temp >= 27
                else "Chưa cần bật nếu bạn đã thấy mát."
            )
        return f"{status}. Phòng đang {temp:.1f}°C. {tip}"
    if key == "ac":
        if on:
            tip = (
                "Có thể giữ máy chạy đến khi thấy mát."
                if temp >= 27
                else "Nếu đã đủ mát, bạn có thể tắt để giảm 900 W."
            )
        else:
            tip = (
                "Bạn có thể bật để làm mát phòng."
                if temp >= 29
                else "Bạn có thể để máy tắt nếu đang thấy dễ chịu."
            )
        return f"{status}. Phòng đang {temp:.1f}°C. {tip}"
    if key == "light":
        lux = 45 + 350 * on + 18 * state["tv"]
        return f"{status}. Độ sáng mô phỏng là {lux} lx. " + (
            "Tắt đèn sẽ giảm 350 lx." if on else "Bật đèn sẽ tăng thêm 350 lx."
        )
    return status + ". Tivi dùng 100 W khi bật và làm độ sáng mô phỏng tăng 18 lx."


class Assistant:
    def __init__(self):
        self.reset()

    def reset(self):
        self.topic = None
        self.day = 0
        self.period = None
        self.device = None

    def reply(self, question, data, room, state):
        q = normalize(question)
        if q in ("chao", "alo", "xin chao", "hi", "hello", "chao ban"):
            return "Chào bạn! " + HELP
        if q in ("cam on", "cam on ban", "thanks", "thank you"):
            return "Rất vui được giúp bạn!"
        if has(
            q,
            "ha noi|da nang|nha trang|can tho|da lat|hue|hai phong|vung tau|binh duong|dong nai|phu quoc|hom qua|tuan sau|tuan toi|thang sau|7 ngay",
        ):
            return "Mình chỉ có dự báo cho TP.HCM từ hôm nay đến ngày kia."
        # Preserve meaning of “đến” in time expressions; “đèn” shares its unaccented form.
        device_text = normalize(question.lower().replace("đến", "moc"))
        if has(q, "tu") and has(q, "mua|do|troi|du bao"):
            device_text = re.sub(r"\bden\b", "moc", device_text)
        keys = [k for k, rx in DEVICES.items() if has(device_text, rx)]
        if (
            not keys
            and self.device
            and has(
                q, "no|vay co nen tat|vay co nen bat|ton bao nhieu dien|tat di|cong suat cua no"
            )
        ):
            keys = [self.device]
        if len(keys) > 1:
            self.device = None
            self.topic = None
            if set(keys) == {"fan", "ac"} and has(q, "hay|nen|hon|so sanh"):
                return f"Phòng đang {room.temp:.1f}°C. Quạt dùng 55 W, máy lạnh dùng 900 W. " + (
                    "Chọn máy lạnh nếu cần giảm nhiệt độ nhanh."
                    if room.temp >= 29
                    else "Ưu tiên quạt nếu chỉ cần lưu thông không khí."
                )
            return " · ".join(
                f"{NAMES[k]} {'bật' if state[k] else 'tắt'} ({POWER[k] if state[k] else 0} W)"
                for k in keys
            )
        if keys:
            self.device = keys[0]
            self.topic = None
            return advice(keys[0], q, room, state)
        active = [k for k in NAMES if state[k]]
        watts = sum(POWER[k] for k in active)
        if has(
            q,
            "cong suat|tieu thu|ton dien|bao nhieu w|watt|thiet bi|dang bat|dang mo|dang tat|may cai dang chay|tong dien|tiet kiem dien",
        ):
            self.topic = None
            if has(q, "nen bat|goi y"):
                return advice("ac" if room.temp >= 29 else "fan", q, room, state)
            if has(q, "dang tat|chua bat"):
                off = [NAMES[k] for k in NAMES if not state[k]]
                return (
                    "Đang tắt: " + ", ".join(off) + "." if off else "Cả bốn thiết bị đều đang bật."
                )
            if not active:
                return "Cả bốn thiết bị đang tắt. Tổng công suất là 0 W."
            highest = max(active, key=POWER.get)
            if has(q, "nhat|tiet kiem"):
                return f"{NAMES[highest]} đang dùng nhiều điện nhất ({POWER[highest]} W). Tắt thiết bị này nếu không dùng sẽ giảm tổng công suất xuống {watts-POWER[highest]} W."
            return (
                f"{len(active)}/4 thiết bị đang bật: "
                + ", ".join(f"{NAMES[k]} ({POWER[k]} W)" for k in active)
                + f". Tổng {watts} W."
            )
        day = describe_day(q)
        if has(
            q,
            "trong phong|trong nha|phong minh|phong toi|phong dang|nhiet do phong|do sang|lux|anh sang|cam bien|do am phong",
        ) or (has(q, "do am") and day is None and not has(q, "ngoai troi")):
            self.topic = None
            lux = 45 + 350 * state["light"] + 18 * state["tv"]
            return f"Trong phòng hiện {room.temp:.1f}°C, độ ẩm {room.rh:.1f}%, ánh sáng {lux} lx. Tổng công suất {watts} W."
        if has(
            q,
            "do am|gio manh|toc do gio|chi so uv|o nhiem|bao nhieu phan tram|xac suat|phan tram mua",
        ):
            return "Dự báo ngoài trời hiện chỉ có nhiệt độ và lượng mưa theo giờ (mm). Mình chưa có chỉ số đó."
        time_text = re.sub(r"(\d{1,2}):(\d{2})", r"\1h\2", question.lower().replace("tôi", "minh"))
        period = parse_period(normalize(time_text))
        if period == "invalid":
            return "Bạn chọn giờ từ 0 đến 23 nhé."
        intent = None
        if has(
            q,
            "mua|mang o|mang du|ao mua|mang theo o|mang theo du|mang theo ao|uoc|ra duong|di choi|phoi do",
        ):
            intent = "rain"
        if has(q, "nong|lanh|mat|nhiet do|nhieu do|bao do|may do|nhiet|nhieu do c|nang|do c"):
            intent = "day" if intent else "heat"
        if not intent and has(
            q, "thoi tiet|du bao|troi the nao|troi sao|thoi tiet ra sao|ngoai troi"
        ):
            intent = "day"
        follow = (
            day is not None
            or period
            or has(q, "con|the con|the nao|luc nao|may gio|gio nao|bao gio|hom nao")
        )
        if not intent and follow and self.topic:
            intent = self.topic
        if not intent and has(q, "mai|kia|hom nay|bay gio|ngoai troi"):
            intent = "day"
        if not intent and (day is not None or period):
            intent = "day"
        if not intent:
            x = vector.transform([q])
            if model.kneighbors(x)[0][0, 0] > 0.52:
                return HELP
            intent = model.predict(x)[0]
            if intent == "device":
                return "Bạn muốn hỏi về quạt, máy lạnh, đèn hay tivi?"
        if has(q, "tu") and len(re.findall(r"\b\d{1,2}\s*(?:h|gio)\b", q)) >= 2:
            a, b = [int(x) for x in re.findall(r"\b(\d{1,2})\s*(?:h|gio)\b", q)[:2]]
            if has(normalize(time_text), "chieu|toi|dem") and a < 12 and b < 12:
                a, b = a + 12, b + 12
            if not 0 <= a < b <= 23:
                return "Hãy chọn hai mốc giờ tăng dần trong cùng ngày, ví dụ từ 14h đến 17h."
            period = (a, b + 1, f"từ {a:02d}h đến {b:02d}h")
        if not data or data[0].date() != datetime.now(VN).date():
            return "Chưa có dự báo mới. Bấm Cập nhật ở khung TP. Hồ Chí Minh. Bạn vẫn có thể hỏi về thiết bị trong phòng."
        if day is None:
            day = (
                self.day
                if self.topic
                and (
                    period
                    or has(
                        q,
                        "con|the|may gio|gio nao|bao gio|luc nao|hom do|ngay do|khi nao|mang o|mang ao mua",
                    )
                )
                else 0
            )
        if (
            not period
            and self.topic
            and has(q, "con|the con|thi sao|gio nao|may gio")
            and not has(q, "ca ngay")
            and self.period
            and self.period[1] - self.period[0] > 1
        ):
            period = self.period
        self.topic, self.day, self.period, self.device = intent, day, period, None
        days = data[2]
        if has(
            q, "3 ngay|ba ngay|hom nao|ngay nao|so sanh|hon hom nay|hon ngay mai|hon mai|hon nay"
        ):
            indices = (
                [0, 1]
                if has(q, "hon hom nay|hon ngay mai|hon mai|hon nay|hom nay va ngay mai")
                else [0, 1, 2]
            )
            if intent == "rain":
                return (
                    "Mưa dự báo ở TP.HCM: "
                    + ", ".join(f"{DAYS[i].lower()} {days[i][2]:.1f} mm" for i in indices)
                    + "."
                )
            j = 1 if not has(q, "lanh nhat|mat nhat|thap nhat") else 0
            return (
                ("Nhiệt độ cao nhất" if j else "Nhiệt độ thấp nhất")
                + " ở TP.HCM: "
                + ", ".join(f"{DAYS[i].lower()} {days[i][j]:.1f}°C" for i in indices)
                + "."
            )
        lo, hi, rain = days[day]
        label = DAYS[day]
        temp, prec = [], []
        start, end = 0, 24
        if period:
            start, end, part = period
            if part.startswith("buổi "):
                label = part[5:].capitalize() + " " + ["nay", "mai", "ngày kia"][day]
            else:
                label += " " + part
        if len(data) >= 5:
            interval = slice(24 * day + start, 24 * day + end)
            temp, prec = data[3][interval], data[4][interval]
            lo, hi, rain = min(temp), max(temp), sum(prec)
        elif period:
            return "Chưa có dự báo theo giờ. Bạn bấm Cập nhật để lấy dữ liệu mới nhé."
        heat = f"{lo:.1f}°C" if lo == hi else f"{lo:.1f}–{hi:.1f}°C"
        wet = f"{rain:.1f} mm" if rain >= 0.1 else "dưới 0,1 mm"
        if intent == "rain":
            if has(q, "may gio|gio nao|luc nao|bao gio|khi nao|mua luc|mua tu") and prec:
                hours = [(start + i, mm) for i, mm in enumerate(prec) if mm >= 0.1]
                if not hours:
                    return f"{label} không có mốc giờ nào dự báo mưa từ 0,1 mm trở lên."
                return (
                    f"{label}, mốc giờ dự báo có mưa: "
                    + ", ".join(f"{h:02d}h" for h, _ in hours)
                    + "."
                )
            tip = (
                " Nên mang theo ô."
                if rain >= 1
                else (" Có thể có mưa nhẹ." if rain >= 0.1 else " Ít dấu hiệu mưa.")
            )
            return f"{label} ở TP.HCM, lượng mưa dự báo {wet}." + tip
        if intent == "heat":
            if has(q, "nong nhat|cao nhat|lanh nhat|thap nhat|mat nhat") and temp:
                high = has(q, "nong nhat|cao nhat")
                val = hi if high else lo
                return f"{label} ở TP.HCM, nhiệt độ {'cao' if high else 'thấp'} nhất {val:.1f}°C vào khoảng {start+temp.index(val):02d}h."
            return f"{label} ở TP.HCM, nhiệt độ dự báo {heat}."
        return f"{label} ở TP.HCM, nhiệt độ {heat}, lượng mưa dự báo {wet}."
