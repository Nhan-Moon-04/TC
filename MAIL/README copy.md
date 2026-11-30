# HiepLoi Mail Sync & Android Notifier

Hệ thống đồng bộ email doanh nghiệp từ máy chủ nội bộ và thông báo đẩy thời gian thực tới điện thoại Android qua mạng Wi-Fi/LAN.

---

## 📁 Thư mục xuất bản (Binaries)

Cả 2 file cài đặt hoàn chỉnh đều nằm trong thư mục `D:\CODE\MAIL\dist\`:
- 💻 **`HiepLoiMail.exe`** (~56 MB): Ứng dụng Windows chạy độc lập, không cần cài đặt thêm Python hay bất kỳ phần mềm nào khác.
- 📱 **`HiepLoiMail.apk`** (~1.3 MB): Ứng dụng Android siêu nhẹ, tiết kiệm pin, thông báo tức thì.

---

## 🚀 Hướng dẫn Sử Dụng

### 1. Trên Máy Tính (Windows EXE)
1. Mở file `D:\CODE\MAIL\dist\HiepLoiMail.exe`.
2. Màn hình đăng nhập sẽ tự động điền sẵn thông số:
   - **Máy chủ IMAP**: `imap.hieploivn.com`
   - **Cổng (Port)**: `143`
   - **Bảo mật**: `None`
   - **Tài khoản**: `hieploiwu@hieploivn.com`
3. Nhập mật khẩu email của bạn, tích chọn **"Ghi nhớ đăng nhập"** và nhấn **"Đăng nhập & Bắt đầu đồng bộ"**.
4. Ứng dụng sẽ:
   - Tải toàn bộ danh sách email từ máy chủ về hiển thị trên giao diện Dark-mode hiện đại.
   - Nhấn vào email bất kỳ để đọc nội dung HTML/văn bản đầy đủ.
   - Nếu có tệp đính kèm, nhấn nút **"Tải về"** để lưu trực tiếp vào thư mục `Downloads/HiepLoiMail/`.
   - **Chạy nền tự động**: Cứ mỗi 20 giây sẽ kiểm tra mail mới từ server và phát tín hiệu báo cho điện thoại.

---

### 2. Trên Điện Thoại Android (APK)
1. Chép file `D:\CODE\MAIL\dist\HiepLoiMail.apk` sang điện thoại và cài đặt (hoặc chạy lệnh `adb install D:\CODE\MAIL\dist\HiepLoiMail.apk`).
2. Kết nối điện thoại vào **cùng mạng Wi-Fi** với máy tính.
3. Mở ứng dụng **HiepLoi Mail** trên điện thoại:
   - **Cơ chế Tự động Tìm kiếm (UDP Beacon)**: Máy tính liên tục phát gói tin tìm kiếm trên cổng `45454`. Điện thoại sẽ **tự động phát hiện IP của máy tính và kết nối ngay lập tức** (thấy chữ **"ĐÃ KẾT NỐI"** màu xanh).
   - **Khi máy tính tắt hoặc khởi động lại**:
     - Router có thể cấp IP mới cho máy tính. Điện thoại sẽ báo *"Mất kết nối PC. Đang dò tìm lại..."*.
     - Ngay khi máy tính bật lại và chạy `HiepLoiMail.exe`, điện thoại sẽ tự động bắt lại IP mới và kết nối lại hoàn toàn tự động, bạn không cần thao tác gì!
   - **Kết nối thủ công**: Nếu mạng Wi-Fi công ty bật tính năng cách ly mạng (AP Isolation) chặn gói broadcast, bạn chỉ cần nhập địa chỉ IP hiển thị trên màn hình máy tính vào ô trên điện thoại rồi nhấn **"Kết Nối"**.

---

## 🔔 Kiểm Tra Thông Báo
- Trên ứng dụng máy tính: Bấm vào biểu tượng điện thoại ở góc dưới sidebar -> Bấm **"Bắn Thử Thông Báo Sang Điện Thoại"**.
- Hoặc trên điện thoại: Bấm nút **"Thử Chuông Thông Báo"** để nghe chuông và rung.
- Khi có email công ty mới gửi đến: Cả máy tính và điện thoại đều sẽ phát chuông thông báo và hiển thị tiêu đề, người gửi ngay tức thì!
