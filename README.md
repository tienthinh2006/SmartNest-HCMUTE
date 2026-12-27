# SmartNest HCMUTE

**Smart Home Simulation & IoT Dashboard**

Đồ án môn **Cơ sở và ứng dụng IoT** — Trường Đại học Công nghệ Kỹ thuật TP.HCM.

SmartNest là ứng dụng desktop mô phỏng hệ thống nhà thông minh, kết hợp điều khiển thiết bị, giám sát môi trường, trực quan hóa dữ liệu, đồng bộ đám mây và trợ lý tiếng Việt trong một giao diện thống nhất. Dự án minh họa luồng dữ liệu của một hệ thống IoT hoàn chỉnh ở cấp độ phần mềm, từ trạng thái thiết bị đến xử lý, lưu trữ và hiển thị dữ liệu.

![Giao diện SmartNest HCMUTE](preview.png)

*Giao diện ứng dụng với dữ liệu mô phỏng minh họa.*

## Tính năng

| Tính năng | Mô tả |
| --- | --- |
| Điều khiển thiết bị | Bật/tắt đèn, quạt, máy lạnh và tivi; hiển thị trạng thái, công suất và hiệu ứng trực quan |
| Giám sát môi trường | Mô phỏng nhiệt độ, độ ẩm, cường độ ánh sáng và tổng công suất theo trạng thái thiết bị và nhiệt độ ngoài trời |
| Biểu đồ và lịch sử | Cập nhật mỗi giây, tra cứu theo khoảng thời gian, hiển thị số đo tại con trỏ và lưu lịch sử cục bộ |
| Đồng bộ IoT | Đồng bộ trạng thái thiết bị hai chiều qua Firebase Realtime Database và gửi bộ số đo mới nhất |
| Dự báo thời tiết | Dự báo theo giờ và ba ngày tại TP.HCM qua Open-Meteo với mô hình ECMWF AIFS |
| Trợ lý IoT | Trả lời câu hỏi tiếng Việt về thiết bị, chỉ số trong phòng, thời tiết và gợi ý sử dụng thiết bị |

## Kiến trúc hệ thống

```mermaid
flowchart TD
    UI["Dashboard · PyQt5"] <-->|"Trạng thái thiết bị"| Cloud[("Firebase RTDB")]
    UI -->|"Điều khiển"| Room["Mô hình phòng"]
    API["Open-Meteo API"] -->|"Nhiệt độ ngoài trời"| Room
    Room -->|"Số đo mô phỏng"| Store[("SQLite")]
    Room -->|"Số đo mới nhất"| Cloud
    Store --> Chart["Biểu đồ · PyQtGraph"]
    Chart --> UI
    Room --> Bot["Trợ lý IoT"]
    API --> Bot
    Bot --> UI
```

- **Presentation layer:** Giao diện PyQt5, Qt Designer và QPainter; biểu đồ tương tác bằng PyQtGraph.
- **Simulation layer:** Mô hình trạng thái thiết bị và môi trường trong phòng theo thời gian.
- **Data layer:** SQLite lưu lịch sử; Firebase REST API đồng bộ trạng thái và số đo mới nhất.
- **Service layer:** Open-Meteo cung cấp dự báo; trợ lý xử lý câu hỏi bằng quy tắc, ngữ cảnh, TF-IDF và KNN.

### Mô hình thiết bị

| Thiết bị | Công suất mô phỏng |
| --- | ---: |
| Đèn | 12 W |
| Quạt | 55 W |
| Máy lạnh | 900 W |
| Tivi | 100 W |
| **Tổng công suất tối đa** | **1.067 W** |

Nhiệt độ và độ ẩm thay đổi dần theo thời gian thay vì chuyển tức thời. Máy lạnh tác động đến nhiệt độ và độ ẩm; quạt ảnh hưởng đến tốc độ thay đổi nhiệt độ; đèn và tivi tác động đến ánh sáng, nhiệt độ và công suất.

### Trực quan hóa dữ liệu

| Khoảng thời gian | Phạm vi |
| --- | --- |
| 1 giờ | 60 phút gần nhất |
| 24 giờ | 24 giờ gần nhất |
| 2 ngày | 48 giờ gần nhất |
| Ngày giờ | Khoảng tùy chỉnh hoặc toàn bộ một ngày được chọn |

Mốc thời gian được biểu diễn theo UTC+7. Lịch sử được thu thập khi ứng dụng đang chạy; tại các khoảng gián đoạn, biểu đồ hiển thị giá trị **ước tính** có nhãn phân biệt, nội suy từ các điểm đã ghi (kể cả ngày trước) hoặc giữ giá trị gần nhất khi chỉ có một mốc. Không điền giá trị cho thời gian tương lai; giá trị ước tính không được ghi vào SQLite hay Firebase.

## Công nghệ sử dụng

| Thành phần | Công nghệ |
| --- | --- |
| Ngôn ngữ | Python 3.11 / 3.12 |
| Giao diện desktop | PyQt5, Qt Designer, QPainter, Qt Style Sheets |
| Trực quan hóa | PyQtGraph, NumPy |
| Cơ sở dữ liệu cục bộ | SQLite |
| Đám mây IoT | Firebase Realtime Database, Firebase Authentication |
| Giao tiếp mạng | HTTP REST API, Requests |
| Xử lý ngôn ngữ | scikit-learn (TF-IDF, KNN) |
| Cấu hình | python-dotenv |

## Cấu trúc repository

```text
SmartNest-HCMUTE/
├── main.py                  # Entry point, dashboard và điều phối ứng dụng
├── dashboard.ui             # Bố cục giao diện Qt Designer
├── style.qss                # Chủ đề và định dạng giao diện
├── art.py                   # Đồ họa, biểu tượng và hiệu ứng thiết bị
├── services.py              # Mô phỏng, thời tiết và Firebase REST API
├── history_store.py         # Lưu trữ và truy vấn lịch sử
├── assistant_local.py       # Trợ lý IoT tiếng Việt
├── database.rules.json      # Firebase Realtime Database Security Rules
├── test_app.py              # Kiểm thử chức năng
├── requirements.txt         # Thư viện phụ thuộc
├── .env.example             # Mẫu cấu hình môi trường
├── run.bat                  # Trình khởi chạy Windows
├── hcmute.png                # Logo trường
├── preview.png              # Ảnh giao diện
└── docs/
    └── firebase.png         # Giao diện cấu hình Firebase
```

## Cài đặt và khởi chạy

Yêu cầu Python 3.11 hoặc 3.12, Git và môi trường desktop có hỗ trợ Qt5. Kết nối Internet cần thiết khi cài thư viện, sử dụng dự báo thời tiết hoặc đồng bộ Firebase.

```bash
git clone https://github.com/tienthinh2006/SmartNest-HCMUTE.git
cd SmartNest-HCMUTE
```

### Windows

```powershell
.\run.bat
```

Trình khởi chạy tự tạo môi trường ảo, cài đặt thư viện còn thiếu và khởi tạo cấu hình.

<details>
<summary>Cài đặt thủ công (Windows / Linux)</summary>

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

</details>

SmartNest có thể chạy độc lập ở chế độ mô phỏng cục bộ mà không cần tài khoản Firebase hoặc phần cứng IoT.

## Tích hợp Firebase

Firebase là thành phần tùy chọn dùng để mở rộng ứng dụng sang chế độ kết nối đám mây.

### Cấu hình

Một Firebase project riêng cần có:

- Realtime Database được khởi tạo ở chế độ bảo mật.
- Firebase Authentication với phương thức **Anonymous** được bật.
- Security Rules tại [database.rules.json](database.rules.json) được triển khai cho nhánh `homes`.
- Web API Key thuộc cùng Firebase project.

Kết nối được thiết lập qua hộp thoại Firebase trong ứng dụng hoặc tệp `.env` dựa trên [mẫu cấu hình](.env.example):

```dotenv
FIREBASE_DATABASE_URL=https://<database-name>.<region>.firebasedatabase.app
FIREBASE_API_KEY=<firebase-web-api-key>
```

![Hộp thoại cấu hình Firebase](docs/firebase.png)

Ứng dụng sử dụng Firebase Authentication REST API để tạo phiên ẩn danh và lưu phiên cục bộ. Không yêu cầu tạo tài khoản người dùng thủ công hoặc cấu hình service account.

### Mô hình dữ liệu

```text
homes/
└── <uid>/
    ├── devices/
    │   ├── light          boolean
    │   ├── fan            boolean
    │   ├── ac             boolean
    │   └── tv             boolean
    └── latest/
        ├── temperature    number (°C)
        ├── humidity       number (%)
        ├── lux            number (lx)
        ├── watts          number (W)
        └── timestamp      number (Unix milliseconds)
```

Trạng thái thiết bị được đồng bộ hai chiều thông qua REST API theo chu kỳ khoảng 4 giây. Firebase chỉ giữ bộ số đo mới nhất; lịch sử theo thời gian được lưu riêng bằng SQLite trên máy chạy ứng dụng.

### Bảo mật

- Quyền đọc và ghi được giới hạn theo UID của phiên xác thực.
- Security Rules kiểm tra kiểu và phạm vi dữ liệu tại các nhánh được cấu hình.
- Tệp `.env`, lịch sử SQLite và thông tin phiên xác thực không thuộc mã nguồn công khai.
- UID ẩn danh gắn với phiên lưu trên máy; các máy khác không mặc nhiên dùng chung nhánh dữ liệu.

## Kiểm thử

Bộ kiểm thử sử dụng cơ sở dữ liệu tạm và API giả lập, không yêu cầu Firebase thực tế.

```powershell
.\.venv\Scripts\python.exe test_app.py
```

Các nhóm kiểm thử bao gồm mô hình thiết bị, giao diện, truy vấn lịch sử, lựa chọn khoảng thời gian, trợ lý tiếng Việt, xác thực ẩn danh và luồng đồng bộ Firebase.

## Phạm vi và hướng phát triển

Phiên bản hiện tại tập trung vào mô phỏng phần mềm phục vụ học tập và minh họa kiến trúc IoT. Các số đo môi trường trong phòng và công suất là dữ liệu mô phỏng, chưa được thu từ cảm biến vật lý. Trợ lý hoạt động cục bộ trong phạm vi thiết bị và thời tiết, không phải mô hình ngôn ngữ tổng quát.

Các hướng mở rộng có thể triển khai:

- Tích hợp ESP32, cảm biến nhiệt độ, độ ẩm và ánh sáng.
- Điều khiển thiết bị thực thông qua relay và giao tiếp MQTT.
- Lưu lịch sử trên đám mây và hỗ trợ nhiều thiết bị hoặc nhiều người dùng.
- Xây dựng quy tắc tự động hóa, cảnh báo môi trường và thống kê điện năng.

## Tài liệu tham khảo

- [PyQt5](https://www.riverbankcomputing.com/software/pyqt/)
- [PyQtGraph](https://www.pyqtgraph.org/)
- [Firebase Realtime Database](https://firebase.google.com/docs/database)
- [Firebase Authentication REST API](https://firebase.google.com/docs/reference/rest/auth)
- [Open-Meteo Weather API](https://open-meteo.com/)
- [scikit-learn](https://scikit-learn.org/)

---

**SmartNest HCMUTE** · Đồ án IoT tại Trường Đại học Công nghệ Kỹ thuật TP.HCM.
