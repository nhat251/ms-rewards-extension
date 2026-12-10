# MS Rewards Auto Farmer

Tiện ích mở rộng (Manifest V3) chuẩn Microsoft Edge và Chromium giúp tự động tìm kiếm Bing cày điểm Microsoft Rewards cả **PC (90 điểm + 12 điểm Edge bonus)** và **Mobile (60 điểm)**, kiểm tra tăng điểm chính xác và tự động dừng khi đạt giới hạn ngày.

## Tính năng nổi bật

- 💻 **PC Search (90đ + 12đ):** Tự động nhập từ khóa vào ô tìm kiếm và submit form thật để sinh mã phiên `cvid` và `form=QBLH`.
- 📱 **Mobile Search (60đ):** Mở tab ngay trong cửa sổ profile đang dùng và gắn `chrome.debugger` (CDP `Emulation.setDeviceMetricsOverride`, `setTouchEmulationEnabled`, `setUserAgentOverride`) để giả lập Edge Android (`EdgA/131.0.2903.87`, `412x915`, `touch`) chuẩn như DevTools/Selenium. *(Lưu ý: Edge sẽ hiển thị thanh thông báo đang debug ở phía trên trong lúc chạy Mobile và tự tắt khi xong).*
- ⚡ **Chế độ kết hợp (150đ):** Chọn chạy riêng **PC**, riêng **Mobile**, hoặc **Cả hai** (xong PC tự chuyển sang Mobile).
- 🔄 **Tự động F5 (Reload):** Làm mới tab sau mỗi lượt tìm kiếm để Bing cập nhật số điểm mới nhất từ máy chủ.
- ⏱ **Kiểm tra tăng điểm:** Gọi API nội bộ Bing `/rewards/panelflyout/getuserinfo` kết hợp quét DOM/widget, xác nhận điểm đã tăng mới tiếp tục tìm từ tiếp theo.
- 🛑 **Tự dừng khi chạm trần:** Nhận diện khi điểm số không còn tăng (chạm giới hạn ngày của Microsoft) để dừng an toàn.
- 📜 **Lưu trữ lịch sử:** Lưu toàn bộ lượt tìm kiếm kèm nhãn `PC` / `Mobile` vào `chrome.storage.local` vĩnh viễn trên máy tính.
- 📄 **Trang báo cáo HTML:** Tự động mở trang tổng kết kết quả toàn màn hình (`report.html`) khi hoàn thành phiên tìm kiếm, hỗ trợ in / xuất file PDF.

## Hướng dẫn cài đặt

1. Truy cập `edge://extensions` (hoặc `chrome://extensions`).
2. Bật công tắc **Developer mode** (Chế độ dành cho nhà phát triển).
3. Nhấp vào nút **Load unpacked** (Tải phần mở rộng chưa được giải nén).
4. Chọn thư mục dự án này.
5. Mở popup tiện ích trên thanh công cụ, chọn chế độ (**Cả hai / Mobile / PC**) và bấm **Bắt đầu cày điểm**.
