# SmartNest · HCMUTE

Mini project môn Cơ sở và ứng dụng IoT. Ứng dụng desktop điều khiển bốn thiết bị mô phỏng, theo dõi phòng và tra cứu dự báo TP.HCM.

![Giao diện PyQt5](preview.png)

Ảnh minh họa được chụp trong ứng dụng với chuỗi thao tác mô phỏng tăng tốc. Các thiết bị khởi động ở trạng thái tắt nếu chưa có dữ liệu Firebase.

## Nâng cấp bản cũ

Đóng ứng dụng. Sao lưu mã nguồn nếu đã chỉnh sửa. Chép main.py, art.py, dashboard.ui, style.qss, services.py, assistant_local.py, history_store.py, test_app.py, preview.png và README.md vào thư mục chứa main.py cũ. Giữ nguyên .env, .venv và cấu hình Firebase. Không cần cài thêm thư viện nếu đã dùng bản hỗ trợ .env.

## Chạy trên Windows

1. Cài Python 3.11 hoặc 3.12 bản 64 bit và chọn Add Python to PATH. Giải nén toàn bộ thư mục.
2. Nhấp đúp run.bat. Lần đầu cần Internet để tạo môi trường .venv và tải thư viện. Nếu có lỗi, xem thông báo trong cửa sổ lệnh.
3. Bật từng thiết bị. Bấm vào từng chỉ số phía trên biểu đồ để đổi đại lượng. Chọn 30 giây, 1 phút hoặc 2 phút để đổi khoảng xem và rê chuột để xem số đo. Khi mới mở, biểu đồ bắt đầu từ mẫu đầu tiên. Nút Tắt tất cả đưa công suất về 0 W. Ứng dụng vẫn điều khiển được khi mất mạng.

Cách chạy thủ công trong PowerShell tại thư mục dự án

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Trên Linux dùng python3 -m venv .venv, sau đó dùng .venv/bin/python thay cho đường dẫn Windows. Có thể chạy test_app.py thay main.py để kiểm thử với API giả lập.

## Chỉnh sửa và thuyết trình

Mở dashboard.ui bằng Qt Designer 5. Giữ nguyên objectName khi sửa, lưu rồi chạy lại main.py. PyQt5 uic.loadUi đọc trực tiếp file XML. main.py gắn tín hiệu clicked, tạo biểu đồ PyQtGraph bên trong plot và quản lý các bộ hẹn giờ. art.py dùng QPainter để vẽ thiết bị, chuyển động, hình minh họa TP.HCM và robot. style.qss quản lý kiểu chữ và màu sắc. Hình trong Designer chỉ thể hiện bố cục tĩnh. Hình nền thành phố là minh họa, còn số liệu thời tiết lấy từ API. Biểu tượng mưa đánh dấu ngày có tổng mưa dự báo từ 0,1 mm trở lên.

- services.py mô phỏng phòng theo bước 1 giây. Biểu đồ giữ 120 mẫu gần nhất. Đèn 12 W, quạt 55 W, máy lạnh 900 W và tivi 100 W. Công suất cố định khi bật, không phải số đo điện thực tế. Đèn và TV tăng độ sáng, quạt tăng tốc độ trao đổi nhiệt, máy lạnh kéo nhiệt độ và độ ẩm về gần 24°C và 52%. Thời gian mô phỏng được rút ngắn.
- Dữ liệu ngoài trời từ [Open-Meteo](https://open-meteo.com/en/docs/ecmwf-api) và ECMWF AIFS, cập nhật mỗi 30 phút hoặc khi nhấn Cập nhật. Dự báo cả ngày theo giờ Việt Nam, mưa tính bằng mm, không phải xác suất. Không cần khóa AI. Khi chưa có mạng, mô phỏng dùng 31°C.
- Trợ lý SmartNest chạy cục bộ. assistant_local.py nhận biết ý định bằng từ khóa và TF-IDF/KNN, giữ ngữ cảnh ngắn, tra dự báo theo giờ và đọc trạng thái mô phỏng. Trợ lý chỉ tư vấn, không điều khiển thiết bị qua hội thoại. Có thể hiểu sai câu ngoài phạm vi, không phải mô hình ngôn ngữ đa năng. Bấm Xóa chat để xóa ngữ cảnh.

## Xem lịch sử

1. Chọn **Ngày giờ** ở góc trên biểu đồ. Chọn ngày trong lịch, chỉnh giờ, phút, giây ở hai ô Từ và Đến theo giờ Việt Nam. Có thể chọn nhanh 15 phút, 1 giờ, Hôm nay hoặc Hôm qua.
2. Bấm **Xem biểu đồ**. Bốn chỉ số phía trên vẫn cập nhật trực tiếp, chỉ đường biểu diễn bên dưới đổi theo khoảng thời gian đã chọn. Bấm từng chỉ số để đổi đại lượng. Rê chuột lên đường để xem giá trị. Nhãn TB cho biết số giây mỗi nhóm được tính trung bình khi xem khoảng dài.
3. Bấm **Trực tiếp** để theo dõi lại thời gian thực. Khi xem lịch sử ứng dụng vẫn ghi thêm mẫu.
4. history_store.py lưu SQLite trên máy theo tài khoản Windows tại %LOCALAPPDATA%\SmartNest-HCMUTE\history.sqlite3. Rê chuột lên dòng Mô phỏng thiết bị để xem đường dẫn thực tế. Lịch sử chung cho các lần chạy trên cùng hồ sơ Windows, không phân chia theo tài khoản Firebase. Không ghi dữ liệu khi ứng dụng tắt. Dữ liệu tích lũy cho đến khi người dùng chủ động xóa. Để đặt lại, đóng ứng dụng rồi di chuyển cả thư mục SmartNest-HCMUTE sang nơi sao lưu. Bản cũ chưa ghi lịch sử nên không có số đo trước khi nâng cấp.

## Câu hỏi demo
- Hỏi “Hôm nay có mưa không?” rồi hỏi tiếp “Còn chiều mai?” và “Mấy giờ?”.
- Hỏi “Ngày mai từ 14h đến 17h có mưa không?” hoặc “Ngày kia nóng nhất lúc nào?”. Mốc mưa tính theo dữ liệu từng giờ từ Open-Meteo, không phải xác suất mưa.
- Hỏi “Nên bật quạt không?” trước và sau khi bật quạt. Hỏi tiếp “Nó tốn bao nhiêu điện?”.
- Hỏi “Thiết bị nào đang bật?”, “Tổng công suất bao nhiêu?” hoặc “Độ ẩm trong phòng?” ngay cả khi mất mạng.

## Firebase tùy chọn

1. Vào [Firebase Console](https://console.firebase.google.com/), tạo project riêng và đăng ký Web App trong Project settings. Sao chép apiKey từ firebaseConfig.
2. Trong Authentication → Sign-in method, bật Email/Password. Vào Users → Add user và tạo tài khoản cho buổi demo.
3. Tạo Realtime Database ở chế độ khóa. Trong tab Rules của database mới, dán nội dung database.rules.json và chọn Publish. Quyền đọc ghi giới hạn theo UID. Không ghi đè rules của một dự án đang sử dụng.
4. Sao chép URL gốc ở tab Data, gồm https và tên miền, không thêm đường dẫn hoặc .json. Chạy run.bat để tạo .env từ .env.example nếu chưa có. Mở .env cạnh main.py và điền FIREBASE_DATABASE_URL, FIREBASE_API_KEY, FIREBASE_EMAIL, FIREBASE_PASSWORD. Đặt giá trị trong dấu nháy nếu chứa dấu # hoặc khoảng trắng. Lưu và mở lại ứng dụng để kết nối tự động. Để trống cả bốn dòng khi chạy cục bộ. Nút Firebase cho phép nhập thủ công trong phiên hiện tại. File .env chứa mật khẩu dạng văn bản, chỉ giữ trên máy riêng, không chia sẻ hay nén cùng mã nguồn.
5. Chờ trạng thái Đã kết nối. Kiểm tra homes/<UID>/devices với bốn giá trị boolean light, fan, ac, tv. Thay đổi light từ false sang true trên Console và quan sát đèn trong ứng dụng. Thử chiều ngược lại. latest chứa temperature, humidity, lux, watts và timestamp, được ghi đè mỗi chu kỳ khoảng 4 giây. Số đo có thể trễ một chu kỳ sau lệnh từ xa.
6. Lần kết nối đầu ưu tiên trạng thái đã có trên Firebase, khởi tạo các trường thiếu từ máy. Khi mất mạng, thay đổi đang chờ được thử lại trong phiên hiện tại. Ngắt kết nối sẽ bỏ hàng đợi. Lỗi 400 thường liên quan đăng nhập hoặc API key, 401/403 cần kiểm tra quyền và URL. Bấm Ngắt kết nối để nhập lại.

## Nộp GitHub

Cài Git và GitHub CLI, thiết lập tên và email Git. Chạy publish_github.bat một lần từ thư mục giải nén mới, đăng nhập khi được hỏi. Script khởi tạo Git, commit các file dự án và tạo repository riêng tư SmartNest-HCMUTE. Nếu đã tồn tại repo cùng tên, đổi tên trong script trước khi chạy. Mời giảng viên qua Settings → Collaborators hoặc đổi quyền hiển thị theo yêu cầu môn học. Không tải thư mục .venv lên GitHub.

Tài liệu tích hợp [Firebase REST](https://firebase.google.com/docs/database/rest/auth) và [Authentication](https://firebase.google.com/docs/reference/rest/auth).
