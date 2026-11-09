# MS Rewards Auto Farmer

Tiện ích mở rộng (Manifest V3) chuẩn Microsoft Edge và Chromium giúp tự động tìm kiếm Bing cày điểm Microsoft Rewards cả **PC (90 điểm)** và **Mobile (60 điểm)**, kiểm tra tăng điểm chính xác và tự động dừng khi đạt giới hạn ngày.

## Tính năng nổi bật

- 💻 **PC Search (90đ):** Tự động tìm kiếm từ khóa với Form Submit thật sinh mã `cvid` và `form=QBLH`.
- 📱 **Mobile Search (60đ):** Tự động giả lập thiết bị Android (Pixel 8) với `declarativeNetRequestWithHostAccess`, `form=LWS001` và Client Hints `sec-ch-ua-mobile: ?1` để cày trọn 60 điểm Mobile ngay trên máy tính mà không cần chạm vào điện thoại.
- ⚡ **Chế độ kết hợp (150đ):** Tự động cày 90 điểm PC xong sẽ tự chuyển sang cày 60 điểm Mobile.
- 🔄 **Tự động F5 (Reload):** Làm mới trang sau mỗi lượt tìm kiếm để Bing cập nhật số điểm mới nhất từ máy chủ.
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
