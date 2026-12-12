#!/usr/bin/env python3
"""
Microsoft Rewards Bing Search Automation Script
Tự động tìm kiếm trên Bing bằng Microsoft Edge, kiểm tra tăng điểm +3 trước khi tiếp tục.
"""

import os
import sys
import time
import random
import argparse
import re
import urllib.request
import urllib.parse

# Đảm bảo unbuffered stdout/stderr khi chạy nền để log realtime
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.edge.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import InvalidSessionIdException, NoSuchWindowException, WebDriverException

# Danh sách từ khoá tìm kiếm tự nhiên (kết hợp cả tiếng Việt và tiếng Anh)
KEYWORDS = [
    "thời tiết hôm nay", "tin tức công nghệ mới", "công thức nấu phở bò",
    "học lập trình python căn bản", "giá vàng thế giới hôm nay", "lịch thi đấu ngoại hạng anh",
    "địa điểm du lịch đà lạt đẹp", "mẹo tiết kiệm pin macbook", "xu hướng trí tuệ nhân tạo 2025",
    "cách làm bánh mì tại nhà", "nhạc lofi không lời thư giãn", "tập thể dục giảm cân tại nhà",
    "phim chiếu rạp hay nhất", "kinh nghiệm phỏng vấn lập trình", "lịch âm dương hôm nay",
    "các món ngon cuối tuần", "lịch sử văn minh nhân loại", "cách chăm sóc cây cảnh trong nhà",
    "bài tập cardio cho người mới", "sách hay nên đọc mỗi ngày", "top địa điểm check in sapa",
    "healthy breakfast recipe", "world weather forecast", "machine learning basics",
    "guitar chords for beginners", "minimalist desk setup", "space exploration updates",
    "best hiking trails", "history of artificial intelligence", "simple meditation techniques",
    "nature photography tips", "top science discoveries", "daily productivity habits",
    "famous art museums", "cybersecurity best practices", "ambient background music"
]

EXTRA_WORDS = [
    "mới nhất", "hướng dẫn", "tổng hợp", "đánh giá", "chi tiết", "2025", "top 10",
    "review", "tips", "guide", "tutorial", "ideas", "news", "updates"
]

def generate_random_keyword(used_keywords):
    for _ in range(50):
        kw = random.choice(KEYWORDS)
        if random.random() > 0.5:
            kw = f"{kw} {random.choice(EXTRA_WORDS)}"
        if kw not in used_keywords:
            used_keywords.add(kw)
            return kw
    kw = f"{random.choice(KEYWORDS)} {random.randint(100, 9999)}"
    used_keywords.add(kw)
    return kw

def check_cdp_available(port=9222):
    try:
        req = urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1)
        return req.getcode() == 200
    except Exception:
        return False


class StopRequested(Exception):
    pass


def check_stop_requested(stop_file):
    if stop_file and os.path.exists(stop_file):
        raise StopRequested()


def interruptible_sleep(seconds, stop_file=None, step=0.25):
    check_stop_requested(stop_file)
    if seconds <= 0:
        return
    if not stop_file:
        time.sleep(seconds)
        return
    remaining = seconds
    while remaining > 0:
        check_stop_requested(stop_file)
        chunk = min(step, remaining)
        time.sleep(chunk)
        remaining -= chunk
    check_stop_requested(stop_file)

def get_rewards_info(driver):
    js_code = """
    function getInfo() {
        // 1. Kiểm tra data-content của widget rewards
        try {
            let el = document.querySelector("#rh_rwm, [data-rewards-widget]");
            if (el) {
                let dc = el.getAttribute("data-content");
                if (dc) {
                    let parsed = JSON.parse(atob(dc));
                    if (parsed && typeof parsed.balance === "number") {
                        return {
                            points: parsed.balance,
                            isRewardsUser: !!parsed.isRewardsUser,
                            source: "data-content"
                        };
                    }
                }
            }
        } catch(e) {}

        // 2. Kiểm tra text trong #id_rc
        let idRc = document.getElementById("id_rc");
        if (idRc && idRc.innerText.trim()) {
            let n = parseInt(idRc.innerText.replace(/[^0-9]/g, ''));
            if (!isNaN(n)) return { points: n, isRewardsUser: true, source: "id_rc" };
        }

        // 3. Kiểm tra .points-container
        let pc = document.querySelector(".points-container");
        if (pc && pc.innerText.trim()) {
            let n = parseInt(pc.innerText.replace(/[^0-9]/g, ''));
            if (!isNaN(n)) return { points: n, isRewardsUser: true, source: "points-container" };
        }

        // 4. Kiểm tra nút rewards header
        let rh = document.querySelector("#id_rh_w, #id_rh");
        if (rh && rh.innerText) {
            let m = rh.innerText.match(/([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,})/);
            if (m) {
                let n = parseInt(m[1].replace(/,/g, ''));
                if (!isNaN(n)) return { points: n, isRewardsUser: true, source: "header_text" };
            }
        }
        return null;
    }
    return getInfo();
    """
    try:
        return driver.execute_script(js_code)
    except Exception:
        return None

def init_driver(port=0, profile_path=None, headless=False, mobile=False, profile_directory=None, browser="edge"):
    is_chrome = browser == "chrome"
    options = ChromeOptions() if is_chrome else Options()
    browser_label = "Chrome" if is_chrome else "Edge"

    # Kiểm tra xem có trình duyệt nào đang mở với remote debugging không
    if port and check_cdp_available(port):
        if mobile:
            raise ValueError(f"Chế độ Mobile cần {browser_label} riêng. Dùng --port 0 để áp dụng mobileEmulation.")
        print(f"🔗 Đang kết nối tới trình duyệt {browser_label} đã mở sẵn qua cổng CDP {port}...")
        options.debugger_address = f"127.0.0.1:{port}"
    else:
        if not profile_path:
            default_single = "~/.chrome_rewards_profile" if is_chrome else "~/.edge_rewards_profile"
            profile_path = os.path.expanduser(default_single)
        profile_path = os.path.normpath(profile_path)
        print(f"🚀 Khởi chạy {browser_label} với profile riêng biệt tại: {profile_path}")
        options.add_argument(f"--user-data-dir={profile_path}")
        if profile_directory:
            options.add_argument(f"--profile-directory={profile_directory}")
        elif not is_chrome:
            options.add_argument("--disable-sync")
            options.add_argument("--disable-features=msEdgeSignIn,msImplicitSignIn")
            options.add_experimental_option("prefs", {
                "signin.allowed": False,
                "signin.allowed_on_next_startup": False,
                "signin.signin_with_explicit_browser_signin_on": False,
                "edge.msa_sso_info.allow_for_non_msa_profile": False,
            })
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
        if headless:
            options.add_argument("--headless=new")
        if mobile:
            print("📱 Kích hoạt chế độ giả lập Mobile (Android Edge / EdgA)")
            mobile_emulation = {
                "userAgent": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 EdgA/131.0.2903.87",
                "deviceMetrics": {"width": 412, "height": 915, "pixelRatio": 2.625, "touch": True},
                "clientHints": {"platform": "Android", "mobile": True}
            }
            options.add_experimental_option("mobileEmulation", mobile_emulation)
        # Ẩn cờ WebDriver chống bot detection
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=options) if is_chrome else webdriver.Edge(options=options)
    return driver

def _extract_counter_pair(items):
    if not isinstance(items, list):
        return None, None
    valid = [
        item for item in items
        if isinstance(item, dict)
        and isinstance(item.get("pointProgress"), (int, float))
        and isinstance(item.get("pointProgressMax"), (int, float))
        and item["pointProgressMax"] > 0
    ]
    if not valid:
        return None, None
    non_edge = [
        item for item in valid
        if "edge" not in " ".join(
            str(item.get(field, "")) for field in ("title", "description", "name", "destinationUrl")
        ).lower()
    ]
    chosen = non_edge[0] if non_edge else valid[0]
    return int(chosen["pointProgress"]), int(chosen["pointProgressMax"])


def parse_dashboard_userinfo(data):
    if not isinstance(data, dict):
        return None
    root = data.get("dashboard") if isinstance(data.get("dashboard"), dict) else data
    user_status = root.get("userStatus") if isinstance(root.get("userStatus"), dict) else {}
    counters = user_status.get("counters") if isinstance(user_status.get("counters"), dict) else {}

    pc_pts, pc_max = _extract_counter_pair(counters.get("pcSearch"))
    mob_pts, mob_max = _extract_counter_pair(counters.get("mobileSearch"))
    if pc_max is None and mob_max is None:
        return None

    user_info = root.get("userInfo") if isinstance(root.get("userInfo"), dict) else {}
    is_user = user_info.get("isRewardsUser")
    if is_user is False:
        return None

    balance = user_status.get("availablePoints")
    return {
        "pc_points": pc_pts,
        "pc_limit": pc_max,
        "mobile_points": mob_pts,
        "mobile_limit": mob_max,
        "balance": int(balance) if isinstance(balance, (int, float)) else None,
        "isRewardsUser": True,
        "source": "rewards_api",
    }


def parse_earn_breakdown_text(text):
    if not isinstance(text, str) or not text.strip():
        return None
    pc_match = re.search(
        r"(?:Desktop(?:\s+Bing)?\s+search|Tìm\s+kiếm\s+trên\s+(?:PC|máy\s+tính))[\s:]*?(\d+)\s*/\s*(\d+)",
        text,
        re.IGNORECASE,
    )
    mob_match = re.search(
        r"(?:Mobile(?:\s+Bing)?\s+search|Tìm\s+kiếm\s+trên\s+(?:thiết\s+bị\s+di\s+động|điện\s+thoại))[\s:]*?(\d+)\s*/\s*(\d+)",
        text,
        re.IGNORECASE,
    )
    if not pc_match and not mob_match:
        return None

    pc_pts = pc_max = mob_pts = mob_max = None
    if pc_match:
        p, m = map(int, pc_match.groups())
        if 0 <= p <= m and m > 0:
            pc_pts, pc_max = p, m
    if mob_match:
        p, m = map(int, mob_match.groups())
        if 0 <= p <= m and m > 0:
            mob_pts, mob_max = p, m

    if pc_max is None and mob_max is None:
        return None

    return {
        "pc_points": pc_pts,
        "pc_limit": pc_max,
        "mobile_points": mob_pts,
        "mobile_limit": mob_max,
        "balance": None,
        "isRewardsUser": True,
        "source": "earn_dom",
    }


def parse_flyout_counters(text):
    if not isinstance(text, str):
        return None
    match = re.search(r"EARNINGS[\s\S]*?(\d+)\s*/\s*(\d+)[\s\S]*?(\d+)\s*/\s*(\d+)", text, re.IGNORECASE)
    if not match:
        return None
    pc_pts, pc_max, mob_pts, mob_max = map(int, match.groups())
    if not (0 <= pc_pts <= pc_max and pc_max > 0 and 0 <= mob_pts <= mob_max and mob_max > 0):
        return None
    return {
        "pc_points": pc_pts,
        "pc_limit": pc_max,
        "mobile_points": mob_pts,
        "mobile_limit": mob_max,
        "balance": None,
        "isRewardsUser": True,
        "source": "flyout",
    }


def get_flyout_counters(driver, search_tab=None, flyout_tab=None, stop_file=None):
    """Đọc cả bộ đếm PC (X/90) và Mobile (Y/60) từ https://www.bing.com/rewardsapp/flyout."""
    try:
        if flyout_tab is not None:
            driver.switch_to.window(flyout_tab)
        driver.get("https://www.bing.com/rewardsapp/flyout")
        interruptible_sleep(2.5, stop_file)
        text = driver.execute_script("return document.body ? document.body.innerText : ''")
        return parse_flyout_counters(text)
    except (NoSuchWindowException, InvalidSessionIdException, StopRequested):
        raise
    except Exception:
        return None
    finally:
        if search_tab is not None:
            try:
                driver.switch_to.window(search_tab)
            except (NoSuchWindowException, InvalidSessionIdException):
                raise
            except Exception:
                pass


def get_pc_flyout_points(driver, search_tab, flyout_tab, stop_file=None):
    """Đọc điểm PC Search (X/90) từ tab flyout rồi quay lại tab tìm kiếm."""
    counters = get_flyout_counters(driver, search_tab=search_tab, flyout_tab=flyout_tab, stop_file=stop_file)
    if counters and counters.get("pc_limit") and counters.get("pc_points") is not None:
        return {
            "points": counters["pc_points"],
            "limit": counters["pc_limit"],
            "isRewardsUser": True,
            "source": "flyout",
        }
    return None


def get_rewards_quota(driver, rewards_tab=None, return_tab=None, stop_file=None, try_flyout=True):
    """Đọc hạn mức PC (X/90) và Mobile (Y/60): ưu tiên flyout, fallback rewards.bing.com."""
    if try_flyout:
        flyout_counters = get_flyout_counters(driver, search_tab=return_tab, flyout_tab=rewards_tab, stop_file=stop_file)
        if flyout_counters:
            return flyout_counters

    try:
        if rewards_tab is not None:
            driver.switch_to.window(rewards_tab)
        driver.get("https://rewards.bing.com/earn")
        interruptible_sleep(2.5, stop_file)

        api_data = driver.execute_script("""
            return (async () => {
                try {
                    const res = await fetch('/api/getuserinfo?type=1&_t=' + Date.now(), {
                        credentials: 'include',
                        cache: 'no-store',
                        headers: { Accept: 'application/json, text/plain, */*' }
                    });
                    if (res.ok) return await res.json();
                } catch (e) {}
                if (window.dashboard && typeof window.dashboard === 'object') {
                    return window.dashboard;
                }
                return null;
            })();
        """)
        parsed = parse_dashboard_userinfo(api_data)
        if parsed:
            return parsed

        clicked = driver.execute_script("""
            const candidates = Array.from(document.querySelectorAll('a, button, [role="button"], span, div'));
            const target = candidates.find((el) => {
                const txt = (el.innerText || '').trim();
                return /Points breakdown|Chi tiết điểm/i.test(txt) && txt.length < 40;
            });
            if (target) {
                target.click();
                return true;
            }
            return false;
        """)
        if clicked:
            interruptible_sleep(1.2, stop_file)
        body_text = driver.execute_script("return document.body ? document.body.innerText : ''")
        return parse_earn_breakdown_text(body_text)
    except (NoSuchWindowException, InvalidSessionIdException, StopRequested):
        raise
    except Exception:
        return None
    finally:
        if return_tab is not None:
            try:
                driver.switch_to.window(return_tab)
            except (NoSuchWindowException, InvalidSessionIdException):
                raise
            except Exception:
                pass


def parse_mobile_flyout_points(text):
    match = re.search(r"EARNINGS[\s\S]*?\d+\s*/\s*\d+[\s\S]*?(\d+)\s*/\s*(\d+)", text, re.IGNORECASE)
    if match:
        points, limit = map(int, match.groups())
        if 0 <= points <= limit and limit > 0:
            return {"points": points, "limit": limit, "isRewardsUser": True, "source": "flyout"}
    return None


def get_mobile_flyout_points(driver, search_tab, flyout_tab, stop_file=None):
    """Đọc điểm Mobile Search (X/60) từ tab flyout rồi quay lại tab tìm kiếm."""
    try:
        driver.switch_to.window(flyout_tab)
        driver.get("https://www.bing.com/rewardsapp/flyout")
        interruptible_sleep(2.5, stop_file)
        text = driver.execute_script("return document.body ? document.body.innerText : ''")
        parsed = parse_mobile_flyout_points(text)
        if parsed:
            return parsed
        quota = get_rewards_quota(driver, stop_file=stop_file, try_flyout=False)
        if quota and quota.get("mobile_limit") and quota.get("mobile_points") is not None:
            return {
                "points": quota["mobile_points"],
                "limit": quota["mobile_limit"],
                "isRewardsUser": True,
                "source": quota["source"],
            }
        return None
    except (NoSuchWindowException, InvalidSessionIdException, StopRequested):
        raise
    except Exception:
        pass
    finally:
        try:
            driver.switch_to.window(search_tab)
        except (NoSuchWindowException, InvalidSessionIdException):
            raise
        except Exception:
            pass
    return None

def wait_for_user_login(driver, mobile=False, search_tab=None, flyout_tab=None, stop_file=None):
    driver.get("https://www.bing.com")
    interruptible_sleep(3, stop_file)

    print("\n🔍 Đang kiểm tra trạng thái đăng nhập Microsoft Rewards...")
    info = get_mobile_flyout_points(driver, search_tab, flyout_tab, stop_file=stop_file) if mobile else get_rewards_info(driver)

    prompted = False
    while not info or not info.get("isRewardsUser") or info.get("points") is None:
        check_stop_requested(stop_file)
        if not prompted:
            print("\n⚠️ Chưa nhận diện được tài khoản Microsoft Rewards hoặc điểm số!")
            print("👉 Vui lòng đăng nhập tài khoản Microsoft trên cửa sổ trình duyệt Edge đang mở.")
            print("👉 Script đang tự động theo dõi, ngay khi bạn đăng nhập xong và có điểm Rewards, script sẽ tự động chạy...")
            prompted = True
        interruptible_sleep(4, stop_file)
        info = get_mobile_flyout_points(driver, search_tab, flyout_tab, stop_file=stop_file) if mobile else get_rewards_info(driver)

    suffix = f"/{info['limit']}" if info.get("limit") else ""
    print(f"✅ Đã nhận diện tài khoản Rewards! Số điểm hiện tại: {info['points']}{suffix} pts (nguồn: {info['source']})")
    return info["points"], info.get("limit")

def search_query(driver, query):
    try:
        # Tìm input search box
        search_box = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "sb_form_q"))
        )
        search_box.clear()
        time.sleep(0.5)
        # Nhập từ khóa mô phỏng người dùng
        for ch in query:
            search_box.send_keys(ch)
            time.sleep(random.uniform(0.02, 0.08))
        time.sleep(0.5)
        search_box.send_keys(Keys.RETURN)
    except (NoSuchWindowException, InvalidSessionIdException):
        raise
    except Exception as e:
        print(f"⚠️ Không tìm thấy ô search hoặc lỗi nhập: {e}. Thử mở trực tiếp URL...")
        driver.get(f"https://www.bing.com/search?q={urllib.parse.quote(query)}")

DEFAULT_PROFILES_DIR = os.path.normpath(os.path.expanduser("~/.edge_rewards_profiles"))
DEFAULT_CHROME_PROFILES_DIR = os.path.normpath(os.path.expanduser("~/.chrome_rewards_profiles"))


def get_default_profiles_dir(browser="edge"):
    return DEFAULT_CHROME_PROFILES_DIR if browser == "chrome" else DEFAULT_PROFILES_DIR


def natural_sort_key(text):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def normalize_profile_folder_name(name):
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip()).strip("_") or "profile"
    return safe_name if safe_name.lower().startswith("profile") else f"profile_{safe_name}"


def discover_saved_profiles(base_dir):
    if not os.path.isdir(base_dir):
        return []
    targets = []
    entries = [
        entry for entry in os.scandir(base_dir)
        if entry.is_dir() and not entry.name.startswith(".")
    ]
    entries.sort(key=lambda entry: natural_sort_key(entry.name))
    for entry in entries:
        display_name = re.sub(r"^profile_", "", entry.name, flags=re.IGNORECASE) or entry.name
        targets.append({
            "name": display_name,
            "profile_path": entry.path,
            "profile_directory": None
        })
    return targets


def resolve_modes(args, parser):
    if args.mobile and args.mode == "pc":
        parser.error("Không thể dùng --mobile cùng lúc với --mode pc.")
    if args.mobile or args.mode == "mobile":
        return [True]
    if args.mode == "pc":
        return [False]
    return [False, True]


def resolve_profile_targets(args, parser):
    browser = getattr(args, "browser", "edge")
    default_profiles_dir = get_default_profiles_dir(browser)
    if not args.profiles:
        if args.profile or args.profile_directory:
            label = args.profile_directory or os.path.basename(os.path.normpath(args.profile))
            return [{
                "name": label,
                "profile_path": args.profile,
                "profile_directory": args.profile_directory
            }]
        discovered = discover_saved_profiles(default_profiles_dir)
        if discovered:
            return discovered
        return [{
            "name": "default",
            "profile_path": None,
            "profile_directory": None
        }]

    if args.profile_directory:
        parser.error("--profile-directory chỉ dùng khi chạy 1 profile, không dùng chung với --profiles.")

    names = []
    for raw in args.profiles:
        for item in raw.split(","):
            cleaned = item.strip()
            if cleaned and cleaned not in names:
                names.append(cleaned)

    if not names:
        parser.error("--profiles cần ít nhất một tên/số profile hợp lệ (VD: --profiles 1 2 3).")

    base_dir = args.profile or default_profiles_dir
    targets = []
    for name in names:
        folder_name = normalize_profile_folder_name(name)
        targets.append({
            "name": name,
            "profile_path": os.path.join(base_dir, folder_name),
            "profile_directory": None
        })
    return targets


def format_quota_summary(profile_name, quota):
    pc_str = f"{quota['pc_points']}/{quota['pc_limit']}" if quota.get("pc_limit") else "?/?"
    mob_str = f"{quota['mobile_points']}/{quota['mobile_limit']}" if quota.get("mobile_limit") else "?/?"
    bal_str = f" | Tổng: {quota['balance']:,} pts" if quota.get("balance") is not None else ""
    return f"📊 [{profile_name}] Hạn mức hôm nay: PC {pc_str} | Mobile {mob_str}{bal_str}"


def run_single_phase(args, is_mobile, profile_name, profile_path, profile_directory):
    mode_str = "Mobile (Android Edge / Pixel 8)" if is_mobile else "PC Desktop"
    mode_short = "Mobile" if is_mobile else "PC"
    if getattr(args, "check_quota", False):
        mode_str = "Kiểm tra hạn mức (Rewards Dashboard)"
        mode_short = "Quota"
    print("\n" + "=" * 60)
    print(f"🌟 MICROSOFT REWARDS AUTO SEARCH [{profile_name}] - {mode_short} 🌟")
    print("=" * 60)
    if not getattr(args, "check_quota", False) and not getattr(args, "login_only", False):
        print(f"⚙️ Chế độ: {mode_str} | {args.searches} lượt tìm kiếm | Giãn cách: {args.interval}s | Cần tăng +3 điểm")

    driver = None
    success_count = 0
    current_points = None
    mobile_limit = None
    known_quota = None
    try:
        check_stop_requested(args.stop_file)
        driver_kwargs = {
            "port": args.port,
            "profile_path": profile_path,
            "headless": args.headless,
            "mobile": is_mobile
        }
        if getattr(args, "browser", "edge") != "edge":
            driver_kwargs["browser"] = args.browser
        if profile_directory:
            driver_kwargs["profile_directory"] = profile_directory
        driver = init_driver(**driver_kwargs)
        check_stop_requested(args.stop_file)
        used_keywords = set()
        search_tab = driver.current_window_handle
        flyout_tab = None
        rewards_tab = None
        if is_mobile:
            driver.switch_to.new_window("tab")
            flyout_tab = driver.current_window_handle
            driver.switch_to.window(search_tab)

        if args.login_only:
            driver.get("https://www.bing.com")
            browser_label = "Chrome" if getattr(args, "browser", "edge") == "chrome" else "Edge"
            print(f"\n👉 Cửa sổ {browser_label} đã mở cho profile [{profile_name}].")
            print("👉 Hãy đăng nhập đúng tài khoản Microsoft bạn muốn dùng cho profile này trên Bing.")
            print(f"👉 Sau khi đăng nhập xong, hãy ĐÓNG cửa sổ {browser_label} (hoặc bấm Dừng) để lưu phiên.")
            try:
                while driver.window_handles:
                    interruptible_sleep(1, args.stop_file)
            except (NoSuchWindowException, InvalidSessionIdException, WebDriverException):
                pass
            print(f"\n✅ [{profile_name}] Đã lưu phiên đăng nhập!")
            return {
                "exit_code": 0,
                "profile": profile_name,
                "mode": mode_short,
                "success_count": 0,
                "points": None,
                "limit": None,
                "known_quota": None,
            }

        if getattr(args, "check_quota", False):
            known_quota = get_rewards_quota(driver, stop_file=args.stop_file)
            if not known_quota:
                print(f"⚠️ [{profile_name}] Chưa đọc được hạn mức trực tiếp (có thể chưa đăng nhập Bing/Rewards).")
                return {
                    "exit_code": 1,
                    "profile": profile_name,
                    "mode": mode_short,
                    "success_count": 0,
                    "points": None,
                    "limit": None,
                    "known_quota": None,
                }
            print(format_quota_summary(profile_name, known_quota))
            return {
                "exit_code": 0,
                "profile": profile_name,
                "mode": mode_short,
                "success_count": 0,
                "points": known_quota.get("balance"),
                "limit": None,
                "known_quota": known_quota,
            }

        login_kwargs = {
            "mobile": is_mobile,
            "search_tab": search_tab,
            "flyout_tab": flyout_tab,
        }
        if args.stop_file:
            login_kwargs["stop_file"] = args.stop_file
        current_points, mobile_limit = wait_for_user_login(driver, **login_kwargs)

        pc_points_start = None
        pc_current_points = None
        pc_limit = None
        pc_earned = 0

        if not is_mobile:
            driver.switch_to.new_window("tab")
            rewards_tab = driver.current_window_handle
            driver.switch_to.window(search_tab)
            known_quota = get_rewards_quota(driver, rewards_tab, search_tab, stop_file=args.stop_file)
            if known_quota:
                print(format_quota_summary(profile_name, known_quota))
                if known_quota.get("pc_limit") and known_quota.get("pc_points") is not None:
                    pc_points_start = known_quota["pc_points"]
                    pc_current_points = known_quota["pc_points"]
                    pc_limit = known_quota["pc_limit"]
                    if pc_points_start >= pc_limit:
                        print(f"\n🎉 [{profile_name}] Đã đạt 100% hạn ngạch PC ({pc_points_start}/{pc_limit}) hôm nay! Bỏ qua pha PC.")
                        return {
                            "exit_code": 0,
                            "profile": profile_name,
                            "mode": mode_short,
                            "success_count": 0,
                            "points": pc_points_start,
                            "limit": pc_limit,
                            "known_quota": known_quota,
                        }

        if is_mobile and mobile_limit and current_points >= mobile_limit:
            print(f"\n🎉 [{profile_name}] Đã đạt 100% hạn ngạch Mobile ({current_points}/{mobile_limit}) hôm nay!")
            return {
                "exit_code": 0,
                "profile": profile_name,
                "mode": mode_short,
                "success_count": 0,
                "points": current_points,
                "limit": mobile_limit,
                "known_quota": known_quota,
            }
        consecutive_no_increase = 0

        for search_idx in range(1, args.searches + 1):
            check_stop_requested(args.stop_file)
            driver.switch_to.window(search_tab)
            kw = generate_random_keyword(used_keywords)
            print(f"\n[{search_idx}/{args.searches}] 🔎 Tìm kiếm từ khoá: '{kw}'")
            if not is_mobile and pc_current_points is not None and pc_limit:
                print(f"   📊 Điểm PC trước khi search: {pc_current_points}/{pc_limit} (tổng: {current_points})")
            else:
                print(f"   📊 Điểm trước khi search: {current_points}")

            search_query(driver, kw)

            # Kiểm tra xem điểm có tăng ít nhất 3 points không
            print("   ⏳ Đang chờ Bing xử lý và xác nhận điểm tăng (+3 pts)...")
            increased = False
            start_check = time.time()
            new_points = current_points
            last_diff = 0
            pc_verified_by_flyout = False

            # Polling tối đa 20s để chờ Bing cập nhật điểm
            while time.time() - start_check < 20:
                interruptible_sleep(2, args.stop_file)
                flyout_kwargs = {"stop_file": args.stop_file} if args.stop_file else {}
                if is_mobile:
                    info = get_mobile_flyout_points(driver, search_tab, flyout_tab, **flyout_kwargs)
                    if info and info.get("points") is not None and (info["points"] - current_points >= 3):
                        new_points = info["points"]
                        last_diff = new_points - current_points
                        increased = True
                        print(f"   🎉 [THÀNH CÔNG] Điểm đã tăng +{last_diff} điểm! ({current_points} -> {new_points})")
                        current_points = new_points
                        consecutive_no_increase = 0
                        success_count += 1
                        break
                    continue

                if pc_current_points is not None:
                    pc_info = get_pc_flyout_points(driver, search_tab, rewards_tab, **flyout_kwargs)
                    if pc_info and pc_info.get("points") is not None:
                        if pc_info["points"] - pc_current_points >= 3:
                            last_diff = pc_info["points"] - pc_current_points
                            old_pc = pc_current_points
                            pc_current_points = pc_info["points"]
                            pc_limit = pc_info.get("limit") or pc_limit
                            current_points += last_diff
                            increased = True
                            pc_verified_by_flyout = True
                            print(f"   🎉 [THÀNH CÔNG] Điểm PC đã tăng +{last_diff} điểm! ({old_pc}/{pc_limit} -> {pc_current_points}/{pc_limit})")
                            consecutive_no_increase = 0
                            success_count += 1
                            break
                        continue

                info = get_rewards_info(driver)
                if info and info.get("points") is not None and (info["points"] - current_points >= 3):
                    new_points = info["points"]
                    last_diff = new_points - current_points
                    increased = True
                    print(f"   🎉 [THÀNH CÔNG] Điểm đã tăng +{last_diff} điểm! ({current_points} -> {new_points})")
                    current_points = new_points
                    consecutive_no_increase = 0
                    success_count += 1
                    break

                # Làm mới (refresh) trang để nhận điểm cập nhật mới nhất từ máy chủ Bing
                interruptible_sleep(1.5, args.stop_file)
                driver.refresh()
                interruptible_sleep(1.5, args.stop_file)
                info = get_rewards_info(driver)
                if info and info.get("points") is not None:
                    new_points = info["points"]
                    last_diff = new_points - current_points
                    if last_diff >= 3:
                        increased = True
                        print(f"   🎉 [THÀNH CÔNG] Điểm đã tăng +{last_diff} điểm! ({current_points} -> {new_points})")
                        current_points = new_points
                        consecutive_no_increase = 0
                        success_count += 1
                        break
                    elif last_diff > 0:
                        print(f"   ℹ️ Điểm tăng nhẹ: +{last_diff} điểm ({current_points} -> {new_points}). Tiếp tục kiểm tra...")

            if not is_mobile and increased and pc_limit:
                if pc_verified_by_flyout and pc_current_points is not None:
                    if pc_current_points >= pc_limit:
                        print(f"\n🎉 [{profile_name}] Đã đạt 100% hạn ngạch PC ({pc_current_points}/{pc_limit})!")
                        break
                elif pc_points_start is not None:
                    pc_earned += last_diff
                    if pc_points_start + pc_earned >= pc_limit:
                        refreshed = get_rewards_quota(driver, rewards_tab, search_tab, stop_file=args.stop_file)
                        if refreshed:
                            known_quota = refreshed
                            if refreshed.get("pc_limit") and refreshed.get("pc_points") is not None:
                                if refreshed["pc_points"] >= refreshed["pc_limit"]:
                                    print(f"\n🎉 [{profile_name}] Đã đạt 100% hạn ngạch PC ({refreshed['pc_points']}/{refreshed['pc_limit']})!")
                                    break
                                pc_points_start = refreshed["pc_points"]
                                pc_current_points = refreshed["pc_points"]
                                pc_limit = refreshed["pc_limit"]
                                pc_earned = 0

            if is_mobile and mobile_limit and current_points >= mobile_limit:
                print(f"\n🎉 [{profile_name}] Đã đạt 100% hạn ngạch Mobile ({current_points}/{mobile_limit})!")
                break

            if not increased:
                consecutive_no_increase += 1
                print(f"   ⚠️ [CHÚ Ý] Điểm không tăng sau 20 giây! (Vẫn là: {new_points})")
                print("   ❓ Chưa xác định nguyên nhân: có thể cooldown, cập nhật chậm hoặc hết hạn mức.")

                if consecutive_no_increase >= 3:
                    print("\n🛑 Đã thử 3 lần liên tiếp nhưng điểm không tăng. Dừng tiến trình để bảo vệ tài khoản.")
                    break

            # Nghỉ interval (5s) trước lần tìm kiếm tiếp theo
            print(f"   ⏱️ Đợi {args.interval}s trước khi tìm kiếm tiếp theo...")
            interruptible_sleep(args.interval, args.stop_file)

        print("\n" + "=" * 60)
        print(f"🏁 Hoàn thành phiên [{profile_name} - {mode_short}]! Số lần cộng điểm thành công: {success_count}")
        print(f"🏆 Tổng điểm hiện tại: {current_points}")
        print("=" * 60)
        return {
            "exit_code": 0,
            "profile": profile_name,
            "mode": mode_short,
            "success_count": success_count,
            "points": current_points,
            "limit": mobile_limit,
            "known_quota": known_quota,
        }

    except (KeyboardInterrupt, StopRequested):
        print("\n👋 Đã huỷ bởi người dùng.")
        return {"exit_code": 130, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota}
    except (NoSuchWindowException, InvalidSessionIdException):
        print("\n🛑 Tab tìm kiếm, tab Rewards hoặc phiên Edge đã đóng. Chạy lại script và giữ cả hai tab mở.")
        return {"exit_code": 1, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota}
    except Exception as e:
        print(f"\n❌ Có lỗi xảy ra: {e}")
        return {"exit_code": 1, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota}
    finally:
        print("🚪 Đóng trình duyệt...")
        try:
            if driver is not None:
                driver.quit()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Microsoft Rewards Bing Auto Search")
    parser.add_argument("--searches", type=int, default=40, help="Số lần tìm kiếm tối đa mỗi chế độ (mặc định: 40)")
    parser.add_argument("--interval", type=float, default=3.0, help="Thời gian nghỉ giữa các lần tìm kiếm (giây, mặc định: 3.0)")
    parser.add_argument("--port", type=int, default=0, help="0: mở Edge riêng (mặc định); cổng CDP khác: kết nối Edge desktop có sẵn")
    parser.add_argument("--profile", type=str, default=None, help="Đường dẫn thư mục profile Edge (hoặc thư mục gốc khi dùng --profiles)")
    parser.add_argument("--profiles", nargs="+", default=None, help="Chỉ định profile chạy riêng lẻ (VD: --profiles 1 2); mặc định tự chạy toàn bộ profile trong ~/.edge_rewards_profiles")
    parser.add_argument("--profile-directory", type=str, default=None, help="Tên thư mục con trong User Data (VD: 'Profile 1') khi dùng 1 profile")
    parser.add_argument("--headless", action="store_true", help="Chạy ẩn (Headless mode)")
    parser.add_argument("--login-only", action="store_true", help="Chỉ mở trình duyệt để đăng nhập và lưu phiên rồi thoát")
    parser.add_argument("--check-quota", action="store_true", help="Chỉ kiểm tra hạn mức PC/Mobile hôm nay rồi thoát")
    parser.add_argument("--browser", choices=["edge", "chrome"], default="chrome", help="Trình duyệt sử dụng: chrome (mặc định) hoặc edge")
    parser.add_argument("--stop-file", type=str, default=None, help="Đường dẫn file cờ báo dừng từ giao diện GUI")
    parser.add_argument("--mode", choices=["both", "pc", "mobile"], default=None, help="Chế độ chạy: both (PC rồi Mobile, mặc định), pc, hoặc mobile")
    parser.add_argument("--mobile", action="store_true", help="Chỉ chạy giả lập thiết bị di động (tương đương --mode mobile)")
    args = parser.parse_args()
    if args.searches <= 0 or not 0 < args.interval < float("inf") or not 0 <= args.port <= 65535:
        parser.error("--searches và --interval phải lớn hơn 0; --port phải trong khoảng 0–65535.")

    phases = [False] if (args.login_only or args.check_quota) else resolve_modes(args, parser)
    targets = resolve_profile_targets(args, parser)

    if args.port and any(phases):
        parser.error("Chế độ Mobile/Both cần mở Edge riêng với --port 0 để áp dụng mobileEmulation.")

    results = []
    known_quota_by_profile = {}
    for target_idx, target in enumerate(targets):
        for phase_idx, is_mobile in enumerate(phases):
            if is_mobile:
                cached = known_quota_by_profile.get(target["name"])
                if cached and cached.get("mobile_limit") and cached.get("mobile_points") is not None:
                    if cached["mobile_points"] >= cached["mobile_limit"]:
                        print(
                            f"\n⏭️ [{target['name']}] Đã đạt 100% hạn ngạch Mobile "
                            f"({cached['mobile_points']}/{cached['mobile_limit']}), bỏ qua pha Mobile!"
                        )
                        results.append({
                            "exit_code": 0,
                            "profile": target["name"],
                            "mode": "Mobile (Skip)",
                            "success_count": 0,
                            "points": cached["mobile_points"],
                            "limit": cached["mobile_limit"],
                            "known_quota": cached,
                        })
                        continue
            if target_idx > 0 or phase_idx > 0:
                try:
                    interruptible_sleep(2, args.stop_file)
                except StopRequested:
                    return 130
            res = run_single_phase(
                args=args,
                is_mobile=is_mobile,
                profile_name=target["name"],
                profile_path=target["profile_path"],
                profile_directory=target["profile_directory"]
            )
            if res.get("known_quota"):
                known_quota_by_profile[target["name"]] = res["known_quota"]
            results.append(res)
            if res["exit_code"] == 130:
                return 130

    if len(results) > 1:
        print("\n" + "=" * 60)
        print("📋 TỔNG KẾT TẤT CẢ PROFILE")
        print("=" * 60)
        for res in results:
            status = "✅" if res["exit_code"] == 0 else "❌"
            pts = f"{res['points']}/{res['limit']}" if res["limit"] else f"{res['points']}"
            print(f"{status} [{res['profile']}] {res['mode']}: +{res['success_count']} lượt thành công | Điểm: {pts}")
        print("=" * 60)

    return 0 if all(res["exit_code"] == 0 for res in results) else 1

if __name__ == "__main__":
    sys.exit(main())
