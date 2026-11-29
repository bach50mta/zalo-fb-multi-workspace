# Zalo & FB Multi-Workspace (`zalo-fb-multi-workspace`)

Ứng dụng Desktop dành cho Windows giúp đăng nhập và quản lý **nhiều tài khoản Zalo, Facebook, Messenger, Telegram, Shopee, TikTok Shop hoặc bất kỳ nền tảng web nào** cùng lúc trên **1 cửa sổ duy nhất**, giữ nguyên phiên đăng nhập riêng biệt cho từng tài khoản.

## Tính năng nổi bật
- **1 cửa sổ thống nhất**: Thanh Sidebar bên trái chọn tài khoản, vùng bên phải hiển thị giao diện web trực tiếp (`PySide6` + `QtWebEngine`).
- **Tách biệt hoàn toàn phiên đăng nhập**: Mỗi tài khoản sử dụng một `QWebEngineProfile` độc lập, lưu cookies & lịch sử riêng — không cần quét lại mã QR khi tắt/mở app.
- **Đa nền tảng**: Hỗ trợ chọn nhanh Zalo Web, Facebook, Messenger, Tammi (`https://tammi.vn`), Telegram Web, Shopee, TikTok Shop hoặc tự nhập URL bất kỳ.
- **Thông báo Popup + Âm thanh**:
  - Tự động phát hiện tin nhắn mới (kể cả khi đang mở tab chat với người khác hoặc khi app đang ẩn).
  - Hiển thị popup nổi góc dưới-phải màn hình kèm âm thanh nhẹ (có nút **Bật/Tắt âm thanh** trên Sidebar).
  - Hiện số tin chưa đọc `(N)` ngay cạnh tên tài khoản (và cạnh tên viết tắt khi thu gọn Sidebar).
  - Bấm vào popup để mở ngay đúng tài khoản vừa có tin nhắn.
- **Quản lý tiện lợi**: Tự động sinh ID duy nhất, sửa tên hiển thị/ghi chú không làm tải lại trang, thu gọn Sidebar (`«` / `»`), mặc định tự khởi động cùng Windows (có nút bật/tắt), và ẩn xuống khay hệ thống (System Tray) khi bấm `X`.

---

## Cài đặt & Chạy từ mã nguồn (Python 3.11+)

```powershell
# 1. Clone repository
git clone https://github.com/bach50mta/zalo-fb-multi-workspace.git
cd zalo-fb-multi-workspace

# 2. Tạo và kích hoạt môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Cài đặt thư viện
pip install -r requirements.txt

# 4. Chạy ứng dụng
python workspace_app.py
```

---

## Chạy Kiểm thử (Unit Tests)
```powershell
python -m unittest discover -s . -v
```

---

## Đóng gói thành file `.exe` (Windows)
```powershell
pyinstaller --onedir --noconsole --clean --noconfirm --icon app_icon.ico --add-data "app_icon.ico;." --name MultiAccountWorkspace workspace_app.py
```
File thực thi sau khi đóng gói sẽ nằm tại `dist\MultiAccountWorkspace\MultiAccountWorkspace.exe`.
*(Dữ liệu tài khoản `data/` được lưu cục bộ trên máy người dùng và đã được loại trừ khỏi Git qua `.gitignore`).*
