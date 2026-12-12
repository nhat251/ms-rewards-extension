# MS Rewards Auto Farmer

Công cụ Python/Selenium tự động tìm kiếm Bing bằng Google Chrome (hoặc Microsoft Edge với `--browser edge`) để nhận điểm Microsoft Rewards cho cả **PC (90 điểm)** và **Mobile (60 điểm)**, hỗ trợ chạy tuần tự nhiều profile và tự dừng khi đạt giới hạn ngày.

## Tính năng chính

- 💻 **PC Search:** Tự động gõ từng ký tự vào ô tìm kiếm Bing, xác nhận điểm tăng `+3` trên trang trước khi chuyển từ khóa tiếp theo.
- 📱 **Mobile Search:** Kích hoạt giả lập thiết bị di động (`mobileEmulation`: Edge Android / Pixel 8, kích thước `412×915`, DPR `2.625`, touch và Client Hints Android) và đọc trực tiếp bộ đếm `X/60` từ `/rewardsapp/flyout`.
- ⚡ **Chế độ gộp `--mode both` (mặc định):** Chạy xong phần **PC**, đóng trình duyệt rồi tự mở lại cùng profile ở chế độ **Mobile** (tự bỏ qua pha đã đủ điểm sẵn).
- 🎁 **Tự bấm Daily Set:** Kiểm tra và bấm các thẻ `+10/+30` chưa tick xanh trên `/rewardsapp/flyout`, đóng tab mở ra và kiểm tra lại tick xanh.
- 📋 **Báo cáo tổng hợp theo từng profile:** Luôn xuất tổng kết theo từng profile sau khi chạy (dù 1 hay nhiều profile) và lưu HTML tại `~/.ms_rewards_reports/last_report.html`.
- 👥 **Chạy tất cả profile mặc định:** Tự động quét và chạy tuần tự toàn bộ profile đã tạo trong `~/.chrome_rewards_profiles` (hoặc `~/.edge_rewards_profiles` khi dùng `--browser edge`); chỉ chạy riêng lẻ khi bạn truyền `--profiles ...`.
- 🛑 **Tự dừng an toàn:** Dừng ngay khi đạt 100% hạn mức Mobile hoặc sau 3 lượt liên tiếp không tăng điểm.

## Chạy trên Windows (Giao diện & CLI)

Cần **Python 3.10+**, **Google Chrome**, và kết nối Internet. Tại thư mục repo, bạn có thể double-click `MS Rewards Farmer.vbs` (khuyên dùng khi repo nằm trong WSL để không hiện cửa sổ CMD hay cảnh báo UNC) hoặc `run_windows.bat` để **mở giao diện đồ họa** (`ms_rewards_gui.py`):

```powershell
# Mở giao diện (chọn nhiều profile mặc định full, thêm/đổi tên/xoá/đăng nhập profile, chọn PC/Mobile/Cả hai)
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1"

# Nếu repo nằm trong WSL, có thể gọi trực tiếp theo đường dẫn UNC tương ứng:
# powershell -ExecutionPolicy Bypass -File "\\wsl.localhost\<TenDistro>\duong\dan\ms-rewards-extension\run_windows.ps1"

# Hoặc chạy thẳng CLI không qua giao diện (mặc định chạy tất cả profile đã có):
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1" --cli
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1" --profiles 1
powershell -ExecutionPolicy Bypass -File ".\run_windows.ps1" --mode mobile --profiles 1 2
```

Để đóng gói thành một file app `.exe` độc lập trên Desktop (`MS Rewards Farmer.exe`, double-click mở thẳng không cần mở file `.py`):

```powershell
powershell -ExecutionPolicy Bypass -File ".\build_windows_exe.ps1"
```

Các profile được lưu tách biệt tại `%USERPROFILE%\.chrome_rewards_profiles\profile_<tên>` nên không xung đột với trình duyệt bạn đang mở và không bị tự đăng nhập theo tài khoản Windows. Lần đầu tạo profile mới (ví dụ `--profiles 1`), chỉ cần đăng nhập tài khoản Microsoft trên trang `bing.com` 1 lần; những lần sau chỉ cần chạy không tham số để tự chạy hết tất cả profile đã tạo.

Nếu muốn trỏ trực tiếp vào một profile có sẵn trong `User Data` của Edge (bắt buộc đóng hoàn toàn mọi cửa sổ và tiến trình nền của Edge trước khi chạy):

```powershell
python ms_rewards_farmer.py --mode both --profile "$env:LOCALAPPDATA\Microsoft\Edge\User Data" --profile-directory "Profile 1"
```

## Chạy trên macOS / Linux

Cần **Python 3.10+**, **Microsoft Edge** và kết nối Internet. Tại thư mục repo:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

# Chạy mặc định (Chrome): cả PC và Mobile cho TẤT CẢ profile đã có trong ~/.chrome_rewards_profiles
python ms_rewards_farmer.py

# Hoặc dùng Edge trên macOS/Linux:
python ms_rewards_farmer.py --browser edge

# Hoặc tạo / chỉ chạy riêng lẻ các profile cụ thể
python ms_rewards_farmer.py --profiles 1 2 3

# Hoặc chỉ chạy Mobile cho tất cả profile đã có
python ms_rewards_farmer.py --mode mobile
```

## Cơ chế profile & lưu ý vận hành

- Khi không truyền `--profiles`, script tự quét toàn bộ thư mục con trong `~/.chrome_rewards_profiles` (hoặc `~/.edge_rewards_profiles` với `--browser edge`), sắp xếp tự nhiên `1, 2, 3, ..., 10` và chạy lần lượt từng profile; nếu chưa có thư mục nào thì fallback về profile mặc định.
- Khi truyền `--profiles <tên...>`, script chỉ chạy đúng các profile đó (và tự tạo thư mục `profile_<tên>` nếu chưa tồn tại).
- Có thể dùng `--profile /duong/dan/profile` để chọn profile riêng khi chạy 1 tài khoản. Selenium Manager tự tìm hoặc tải ChromeDriver/EdgeDriver ở lần chạy đầu.
- Giữ **cả tab tìm kiếm và tab Rewards** mở trong lúc script đang chạy. Nhấn **Ctrl+C** trong Terminal để dừng; script sẽ tự đóng phiên Edge của nó.
- `--port 0` (mặc định) luôn tạo phiên riêng để áp dụng `mobileEmulation`. Cổng CDP khác chỉ dùng khi kết nối một phiên **desktop** có sẵn (`--mode pc`).
- Bộ đọc flyout dùng bố cục tiếng Anh `EARNINGS`, bộ đếm PC rồi Mobile. `--headless` có sẵn nhưng khuyến nghị chạy có cửa sổ để ổn định hơn.

## Kiểm tra CLI

```bash
python -m unittest discover -s tests -v
python -m py_compile ms_rewards_farmer.py ms_rewards_gui.py
python ms_rewards_farmer.py --help
```

Tests dùng driver giả để kiểm tra cấu hình, đa profile, bộ đếm Mobile, quota, tab bị đóng và dọn phiên. Tests không tìm kiếm bằng tài khoản thật hoặc khẳng định Microsoft sẽ cộng điểm.
