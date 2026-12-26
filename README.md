# SmartNest · HCMUTE

Mini project môn Cơ sở lý thuyết và ứng dụng IoT. Ứng dụng desktop điều khiển bốn thiết bị mô phỏng, theo dõi phòng và tra cứu dự báo TP.HCM.

![Giao diện PyQt5](preview.png)

## Chạy trên Windows

1. Cài Python 3.11 hoặc 3.12 bản 64 bit và chọn Add Python to PATH. Giải nén toàn bộ thư mục.
2. Nhấp đúp run.bat. Lần đầu cần Internet để tạo môi trường .venv và tải thư viện. Nếu có lỗi, xem thông báo trong cửa sổ lệnh.
3. Bật từng thiết bị. Dùng danh sách phía trên biểu đồ để đổi đại lượng. Nút Tắt tất cả đưa công suất về 0 W. Ứng dụng vẫn điều khiển được khi mất mạng.

Cách chạy thủ công trong PowerShell tại thư mục dự án

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Trên Linux dùng python3 -m venv .venv, sau đó dùng .venv/bin/python thay cho đường dẫn Windows. Có thể chạy test_app.py thay main.py để kiểm thử với API giả lập.

## Chỉnh sửa và thuyết trình

Mở dashboard.ui bằng Qt Designer 5. Giữ nguyên objectName khi sửa, lưu rồi chạy lại main.py. PyQt5 uic.loadUi đọc trực tiếp file XML. main.py gắn tín hiệu clicked, tạo biểu đồ PyQtGraph bên trong plot và vẽ biểu tượng động. style.qss quản lý màu sắc. Hình trong Designer chỉ thể hiện bố cục tĩnh.

- services.py mô phỏng phòng theo bước 1 giây. Biểu đồ giữ 120 mẫu gần nhất. Đèn 12 W, quạt 55 W, máy lạnh 900 W và tivi 100 W. Công suất cố định khi bật, không phải số đo điện thực tế. Đèn và TV tăng độ sáng, quạt tăng tốc độ trao đổi nhiệt, máy lạnh kéo nhiệt độ và độ ẩm về gần 24°C và 52%. Thời gian mô phỏng được rút ngắn.
- Dữ liệu ngoài trời từ [Open-Meteo](https://open-meteo.com/en/docs/ecmwf-api) và ECMWF AIFS, cập nhật mỗi 30 phút hoặc khi nhấn Cập nhật. Dự báo cả ngày theo giờ Việt Nam, mưa tính bằng mm, không phải xác suất. Không cần khóa AI. Khi chưa có mạng, mô phỏng dùng 31°C.
- Trợ lý dùng TF-IDF và phân loại láng giềng gần nhất KNN với câu mẫu tiếng Việt. Mô hình nhận biết ý định, Python chọn số liệu dự báo và tạo câu trả lời theo mẫu. Phạm vi gồm hôm nay, mai và ngày kia ở TP.HCM. Câu ngoài phạm vi có thể bị phân loại nhầm. Thử “Mai có mưa không?”, “Hôm nay bao nhiêu độ?”, “Nên bật quạt không?”. Gợi ý dựa trên nhiệt độ phòng hiện tại và nhiệt độ cao nhất dự báo, không tự bật thiết bị.

## Firebase tùy chọn

1. Vào [Firebase Console](https://console.firebase.google.com/), tạo project riêng và đăng ký Web App trong Project settings. Sao chép apiKey từ firebaseConfig.
2. Trong Authentication → Sign-in method, bật Email/Password. Vào Users → Add user và tạo tài khoản cho buổi demo.
3. Tạo Realtime Database ở chế độ khóa. Trong tab Rules của database mới, dán nội dung database.rules.json và chọn Publish. Quyền đọc ghi giới hạn theo UID. Không ghi đè rules của một dự án đang sử dụng.
4. Sao chép URL gốc ở tab Data, gồm https và tên miền, không thêm đường dẫn hoặc .json. Chạy run.bat để tạo .env từ .env.example nếu chưa có. Mở .env cạnh main.py và điền FIREBASE_DATABASE_URL, FIREBASE_API_KEY, FIREBASE_EMAIL, FIREBASE_PASSWORD. Đặt giá trị trong dấu nháy nếu chứa dấu # hoặc khoảng trắng. Lưu và mở lại ứng dụng để kết nối tự động. Để trống cả bốn dòng khi chạy cục bộ. Nút Firebase cho phép nhập thủ công trong phiên hiện tại. File .env chứa mật khẩu dạng văn bản, chỉ giữ trên máy riêng, không chia sẻ hay nén cùng mã nguồn.
5. Chờ trạng thái Đã kết nối. Kiểm tra homes/<UID>/devices với bốn giá trị boolean light, fan, ac, tv. Thay đổi light từ false sang true trên Console và quan sát đèn trong ứng dụng. Thử chiều ngược lại. latest chứa temperature, humidity, lux, watts và timestamp, được ghi đè mỗi chu kỳ khoảng 4 giây. Số đo có thể trễ một chu kỳ sau lệnh từ xa.
6. Lần kết nối đầu ưu tiên trạng thái đã có trên Firebase, khởi tạo các trường thiếu từ máy. Khi mất mạng, thay đổi đang chờ được thử lại trong phiên hiện tại. Ngắt kết nối sẽ bỏ hàng đợi. Lỗi 400 thường liên quan đăng nhập hoặc API key, 401/403 cần kiểm tra quyền và URL. Bấm Ngắt kết nối để nhập lại.
