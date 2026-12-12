# MS Rewards Auto Farmer

Tiện ích mở rộng (Manifest V3) chuẩn Microsoft Edge và Chromium giúp tự động tìm kiếm Bing cày điểm Microsoft Rewards cả **PC (90 điểm + 12 điểm Edge bonus)** và **Mobile (60 điểm)**, kiểm tra tăng điểm chính xác và tự động dừng khi đạt giới hạn ngày.

Nếu chế độ Mobile của extension không được Bing ghi nhận trên macOS, có thể chạy **Python/Selenium CLI** bên dưới. Người dùng đã xác nhận luồng CLI tăng bộ đếm Mobile `3/60 → 6/60 → 9/60` trên macOS với Edge `158.0.4370.61`; đây là phương án thay thế, chưa xác định nguyên nhân extension không được cộng điểm.

## Chạy trên Windows (PC 90đ + Mobile 60đ, nhiều profile)

Cần **Python 3.10+**, **Microsoft Edge** và kết nối Internet. Tại thư mục repo, bạn có thể double-click `run_windows.bat` hoặc chạy `run_windows.ps1` trong PowerShell (tự tạo venv Windows tại `%LOCALAPPDATA%\ms-rewards-venv` và cài `selenium`):

```powershell
# Chạy mặc định: cả PC và Mobile lần lượt cho 3 profile (1, 2, 3), nghỉ 3s mỗi lượt
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1"

# Nếu repo nằm trong WSL, có thể gọi trực tiếp theo đường dẫn UNC tương ứng:
# powershell -ExecutionPolicy Bypass -File "\\wsl.localhost\<TenDistro>\duong\dan\ms-rewards-extension\run_windows.ps1"

# Hoặc chạy riêng 1 profile / chỉ Mobile / chỉ PC
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1" --mode both --profiles 1
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1" --mode mobile --profiles 1 2 3
```

Mỗi profile trong `--profiles 1 2 3` được lưu tách biệt tại `%USERPROFILE%\.edge_rewards_profiles\profile_1`, `profile_2`, `profile_3` nên không xung đột với trình duyệt Edge bạn đang mở. Lần đầu chạy chỉ cần đăng nhập tài khoản Microsoft tương ứng 1 lần trên từng cửa sổ Edge mở ra.

Nếu muốn dùng trực tiếp profile có sẵn của Edge (bắt buộc đóng hoàn toàn mọi cửa sổ và tiến trình nền của Edge trước khi chạy):

```powershell
python ms_rewards_farmer.py --mode both --profile "$env:LOCALAPPDATA\Microsoft\Edge\User Data" --profile-directory "Profile 1"
```

## Chạy Mobile bằng Terminal trên macOS

Cần **Python 3.10+**, **Microsoft Edge** và kết nối Internet. Tại thư mục repo:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python ms_rewards_farmer.py --mobile --searches 35 --interval 5 --port 0
```

Tắt phiên extension đang chạy trước khi dùng CLI. Selenium mở Edge với profile riêng tại `~/.edge_rewards_profile`; đăng nhập Microsoft trong cửa sổ đó nếu cần. Có thể dùng `--profile /duong/dan/profile` để chọn profile khác. Selenium Manager tự tìm hoặc tải EdgeDriver khi khởi chạy lần đầu.

Luồng Mobile giữ cấu hình của script đã được người dùng kiểm chứng: Edge Android / Pixel 8, kích thước `412×915`, DPR `2.625`, touch và Client Hints Android. Script nhập từng ký tự, nhấn Enter, đọc bộ đếm Mobile từ tab `/rewardsapp/flyout` riêng và đợi khoảng 20 giây để xác nhận tăng ít nhất 3 điểm. Script dừng khi bộ đếm đạt hạn mức hoặc sau 3 lượt liên tiếp không tăng; không tăng điểm chưa chứng minh đã hết hạn mức.

Giữ **cả tab tìm kiếm và tab Rewards** mở. Nếu một tab hoặc phiên Edge đóng, script báo lỗi ngắn và dừng thay vì thử điều hướng tiếp trên tab đã đóng. Nhấn **Ctrl+C** trong Terminal để dừng; script sẽ đóng phiên Edge của nó.

`--port 0` (mặc định) luôn tạo phiên riêng để áp dụng giả lập Mobile. Cổng CDP khác chỉ dùng khi kết nối một phiên **desktop** có sẵn; Mobile không tự gắn vào phiên desktop vì cấu hình `mobileEmulation` sẽ bị bỏ qua. Không cần cài UserScript/Tampermonkey để chạy CLI này.

Bộ đọc flyout dùng bố cục tiếng Anh `EARNINGS`, bộ đếm PC rồi Mobile như script đã chạy thành công. Nếu Bing thay đổi giao diện/ngôn ngữ, script có thể không đọc được điểm và sẽ chờ đăng nhập hoặc dừng sau các lượt không tăng. `--headless` có sẵn nhưng chưa được người dùng xác nhận cộng điểm; lệnh trên chạy Edge có cửa sổ.

### Kiểm tra CLI

```bash
python -m unittest discover -s tests -v
python -m py_compile ms_rewards_farmer.py
python ms_rewards_farmer.py --help
```

Tests dùng driver giả để kiểm tra cấu hình, bộ đếm Mobile, quota, tab bị đóng và dọn phiên. Tests không tìm kiếm bằng tài khoản thật hoặc khẳng định Microsoft sẽ cộng điểm.

## Tính năng nổi bật

- 💻 **PC Search (90đ + 12đ):** Tự động nhập từ khóa vào ô tìm kiếm và submit form thật để sinh mã phiên `cvid` và `form=QBLH`.
- 📱 **Mobile Search (60đ):** Mở cửa sổ popup kích thước điện thoại (`412x915`), giả lập Edge Android (`EdgA/131.0.2903.87`) cả ở tầng HTTP header (`declarativeNetRequestWithHostAccess` giới hạn riêng cho tab tìm kiếm) lẫn `navigator` / `userAgentData` trong `MAIN` world.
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
