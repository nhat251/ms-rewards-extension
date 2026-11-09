# MS Rewards Auto Farmer (PC Edition)

Tiện ích mở rộng (Manifest V3) chuẩn Microsoft Edge và Chromium giúp tự động tìm kiếm Bing cày điểm Microsoft Rewards PC (90 điểm + 12 điểm Edge bonus), kiểm tra tăng điểm chính xác và tự động dừng khi đạt giới hạn ngày.

*(Điểm Mobile 60/60 được cày trực tiếp trên iPhone qua Apple Shortcuts để đảm bảo 100% phần cứng di động thật không bị Microsoft chặn).*

## Tính năng nổi bật

- 💻 **PC Search (90đ + 12đ):** Tự động nhập từ khóa vào ô tìm kiếm và submit form thật để sinh mã phiên `cvid` và `form=QBLH`.
- 🔄 **Tự động F5 (Reload):** Làm mới tab sau mỗi lượt tìm kiếm để Bing cập nhật số điểm mới nhất từ máy chủ.
- ⏱ **Kiểm tra tăng điểm:** Đọc trực tiếp phần tử điểm và API nội bộ Bing, xác nhận điểm đã tăng mới tiếp tục tìm từ tiếp theo.
- 🛑 **Tự dừng khi chạm trần:** Nhận diện khi điểm số không còn tăng (chạm giới hạn ngày của Microsoft) để dừng an toàn.
- 📜 **Lưu trữ lịch sử:** Lưu toàn bộ lượt tìm kiếm vào `chrome.storage.local` vĩnh viễn trên máy tính.
- 📄 **Trang báo cáo HTML:** Tự động mở trang tổng kết kết quả toàn màn hình (`report.html`) khi hoàn thành phiên tìm kiếm, hỗ trợ in / xuất file PDF.

## Hướng dẫn cài đặt

1. Truy cập `edge://extensions` (hoặc `chrome://extensions`).
2. Bật công tắc **Developer mode** (Chế độ dành cho nhà phát triển).
3. Nhấp vào nút **Load unpacked** (Tải phần mở rộng chưa được giải nén).
4. Chọn thư mục dự án này.
5. Mở popup tiện ích trên thanh công cụ và bấm **Bắt đầu cày điểm**.
