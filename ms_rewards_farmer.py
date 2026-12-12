#!/usr/bin/env python3
"""
Microsoft Rewards Bing Search Automation Script
Tự động tìm kiếm trên Bing bằng Microsoft Edge, kiểm tra tăng điểm +3 trước khi tiếp tục.
"""

import html
import json
import os
import sys
import time
import random
import argparse
import re
import urllib.request
import urllib.parse
from datetime import datetime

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


def _extract_daily_set_items(daily_promos):
    if not isinstance(daily_promos, dict) or not daily_promos:
        return []
    now = datetime.now()
    candidates = [
        now.strftime("%m/%d/%Y"),
        f"{now.month}/{now.day}/{now.year}",
        now.strftime("%Y-%m-%d"),
    ]
    chosen_list = None
    for key in candidates:
        if isinstance(daily_promos.get(key), list):
            chosen_list = daily_promos[key]
            break
    if chosen_list is None:
        dated_keys = []
        for k, val in daily_promos.items():
            if not isinstance(val, list):
                continue
            date_part = str(k).strip().split(" ")[0]
            for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
                try:
                    dt = datetime.strptime(date_part, fmt)
                    dated_keys.append((dt, val))
                    break
                except ValueError:
                    pass
        if dated_keys:
            dated_keys.sort(key=lambda pair: pair[0])
            past_or_today = [pair for pair in dated_keys if pair[0].date() <= now.date()]
            chosen_list = (past_or_today[-1] if past_or_today else dated_keys[-1])[1]
    if not isinstance(chosen_list, list):
        return []

    items = []
    for raw in chosen_list:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()
        url = str(raw.get("destinationUrl") or raw.get("url") or "").strip()
        pts_max = raw.get("pointProgressMax")
        pts_prog = raw.get("pointProgress")
        pts = int(pts_max) if isinstance(pts_max, (int, float)) else 0
        prog = int(pts_prog) if isinstance(pts_prog, (int, float)) else 0
        raw_complete = raw.get("complete")
        is_complete = raw_complete is True or (isinstance(raw_complete, str) and raw_complete.strip().lower() == "true")
        complete = is_complete or (pts > 0 and prog >= pts)
        if title or url:
            items.append({
                "title": title or "Daily Set",
                "url": url,
                "points": pts,
                "progress": prog,
                "complete": complete,
            })
    return items


def _pick_non_empty_dict(candidates, preferred_key=None):
    dicts = [c for c in candidates if isinstance(c, dict) and c]
    if preferred_key:
        for d in dicts:
            if preferred_key in d and d[preferred_key] is not None:
                return d
    return dicts[0] if dicts else {}


def parse_dashboard_userinfo(data):
    if not isinstance(data, dict):
        return None
    dashboard = data.get("dashboard") if isinstance(data.get("dashboard"), dict) else {}
    user_status = _pick_non_empty_dict([data.get("userStatus"), dashboard.get("userStatus")], preferred_key="counters")
    counters = user_status.get("counters") if isinstance(user_status.get("counters"), dict) else {}

    pc_pts, pc_max = _extract_counter_pair(counters.get("pcSearch"))
    mob_pts, mob_max = _extract_counter_pair(counters.get("mobileSearch"))
    daily_promos = _pick_non_empty_dict([dashboard.get("dailySetPromotions"), data.get("dailySetPromotions")])
    daily_items = _extract_daily_set_items(daily_promos)
    if pc_max is None and mob_max is None and not daily_items:
        return None

    user_info = _pick_non_empty_dict([data.get("userInfo"), dashboard.get("userInfo")], preferred_key="isRewardsUser")
    if user_info.get("isRewardsUser") is False:
        return None

    balance = user_status.get("availablePoints")
    daily_completed = sum(1 for item in daily_items if item["complete"]) if daily_items else None
    daily_total = len(daily_items) if daily_items else None
    daily_earned = sum(item["points"] for item in daily_items if item["complete"]) if daily_items else None
    daily_max = sum(item["points"] for item in daily_items) if daily_items else None

    return {
        "pc_points": pc_pts,
        "pc_limit": pc_max,
        "mobile_points": mob_pts,
        "mobile_limit": mob_max,
        "daily_items": daily_items,
        "daily_completed": daily_completed,
        "daily_total": daily_total,
        "daily_earned": daily_earned,
        "daily_max": daily_max,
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


def _scan_flyout_with_retry(driver, stop_file=None, attempts=3):
    scan = scan_flyout_daily_set_cards(driver)
    for _ in range(max(0, attempts - 1)):
        if scan and scan.get("totalCards", 0) > 0:
            break
        if scan is None:
            break
        interruptible_sleep(1.0, stop_file)
        scan = scan_flyout_daily_set_cards(driver)
    return scan


def get_flyout_counters(driver, search_tab=None, flyout_tab=None, stop_file=None, include_daily=False):
    """Đọc bộ đếm PC (X/90), Mobile (Y/60) và tuỳ chọn Daily Set từ https://www.bing.com/rewardsapp/flyout."""
    try:
        if flyout_tab is not None:
            driver.switch_to.window(flyout_tab)
        driver.get("https://www.bing.com/rewardsapp/flyout")
        interruptible_sleep(2.5, stop_file)
        text = driver.execute_script("return document.body ? document.body.innerText : ''")
        counters = parse_flyout_counters(text)
        if include_daily:
            scan = _scan_flyout_with_retry(driver, stop_file=stop_file)
            if scan and scan.get("totalCards", 0) > 0:
                base = dict(counters) if counters else {"isRewardsUser": True, "source": "flyout"}
                base["daily_completed"] = scan.get("completedCards", 0)
                base["daily_total"] = scan["totalCards"]
                return base
        return counters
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


def _merge_dashboard_results(primary, secondary):
    if not primary:
        return secondary
    if not secondary:
        return primary
    merged = dict(primary)
    if not merged.get("daily_items") and secondary.get("daily_items"):
        for k in ("daily_items", "daily_completed", "daily_total", "daily_earned", "daily_max"):
            merged[k] = secondary.get(k)
    for k in ("pc_points", "pc_limit", "mobile_points", "mobile_limit", "balance"):
        if merged.get(k) is None and secondary.get(k) is not None:
            merged[k] = secondary.get(k)
    return merged


def fetch_dashboard_quota(driver, rewards_tab=None, return_tab=None, stop_file=None, allow_dom_fallback=True):
    """Đọc dữ liệu PC, Mobile và Daily Set từ https://rewards.bing.com/earn và trang chủ Rewards."""
    fetch_script = """
        return (async () => {
            try {
                const res = await fetch('/api/getuserinfo?type=1&_t=' + Date.now(), {
                    credentials: 'include',
                    cache: 'no-store',
                    headers: {
                        Accept: 'application/json, text/plain, */*',
                        'X-Requested-With': 'XMLHttpRequest'
                    }
                });
                if (res.ok) return await res.json();
            } catch (e) {}
            if (window.dashboard && typeof window.dashboard === 'object') {
                return window.dashboard;
            }
            return null;
        })();
    """
    try:
        if rewards_tab is not None:
            driver.switch_to.window(rewards_tab)
        parsed = None
        dom_earn = None

        for idx, url in enumerate(("https://rewards.bing.com/earn", "https://rewards.bing.com/")):
            driver.get(url)
            interruptible_sleep(2.5, stop_file)
            api_data = driver.execute_script(fetch_script)
            parsed = _merge_dashboard_results(parsed, parse_dashboard_userinfo(api_data))
            if parsed and parsed.get("daily_items"):
                return parsed

            if idx == 0 and allow_dom_fallback and not parsed:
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
                dom_earn = parse_earn_breakdown_text(body_text)

        return _merge_dashboard_results(parsed, dom_earn)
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


def get_rewards_quota(driver, rewards_tab=None, return_tab=None, stop_file=None, try_flyout=True, include_daily=False):
    """Đọc hạn mức PC (X/90), Mobile (Y/60) và Daily Set."""
    flyout_data = None
    if try_flyout:
        flyout_data = get_flyout_counters(
            driver,
            search_tab=return_tab,
            flyout_tab=rewards_tab,
            stop_file=stop_file,
            include_daily=include_daily,
        )
        if flyout_data and (not include_daily or flyout_data.get("daily_total")):
            return flyout_data

    dashboard = fetch_dashboard_quota(driver, rewards_tab=rewards_tab, return_tab=return_tab, stop_file=stop_file)
    return _merge_dashboard_results(flyout_data, dashboard)


def scan_flyout_daily_set_cards(driver):
    js_code = """
    function scanPromoCard(card) {
        const titleEl = card.querySelector('.promo-title');
        let title = titleEl ? (titleEl.innerText || titleEl.getAttribute('title') || '').trim() : '';
        const ptEl = card.querySelector('.point_cont');
        const hasCorrectIcon = !!card.querySelector('svg.correctCircle, svg.rw-si.correctCircle');
        const hasAddIcon = !!card.querySelector('svg.add, svg.rw-si.add');
        const ptClass = ptEl && typeof ptEl.className === 'string' ? ptEl.className : '';
        const isComplete = (ptEl && ptEl.classList.contains('complete')) || /\\bcomplete\\b/i.test(ptClass) || hasCorrectIcon;

        let pts = null;
        if (!isComplete && ptEl) {
            const ptText = (ptEl.innerText || ptEl.textContent || '').trim();
            const m = ptText.match(/^\\+?\\s*(\\d{1,3})(?:\\s*(?:points?|pts|điểm))?$/i);
            if (m) {
                const n = parseInt(m[1], 10);
                if (n > 0 && n <= 100) pts = n;
            }
        }
        if (!title) {
            const rawText = (card.innerText || '').trim();
            const lines = rawText.split(/\\r?\\n/).map((s) => s.trim()).filter((s) => s && !/^\\+?\\s*\\d{1,3}(?:\\s*(?:points?|pts|điểm))?$/i.test(s) && !/^[✓✔✅]$/.test(s));
            title = lines[0] || '';
        }
        return { title, isComplete, hasAddIcon, pts };
    }

    function extractFallbackBadgePoints(card) {
        const badgeRe = /^\\+\\s*(\\d{1,3})(?:\\s*(?:points?|pts|điểm))?$/i;
        const ptEl = card.querySelector('.point_cont');
        if (ptEl && !ptEl.classList.contains('complete') && !card.querySelector('svg.correctCircle')) {
            const ptText = (ptEl.innerText || ptEl.textContent || '').trim();
            const m = ptText.match(/^\\+?\\s*(\\d{1,3})/);
            if (m) {
                const n = parseInt(m[1], 10);
                if (n > 0 && n <= 100) return n;
            }
        }
        const addIcon = card.querySelector('svg.add, svg.rw-si.add');
        if (addIcon && addIcon.parentElement) {
            const m = (addIcon.parentElement.innerText || addIcon.parentElement.textContent || '').trim().match(/(\\d{1,3})/);
            if (m) {
                const n = parseInt(m[1], 10);
                if (n > 0 && n <= 100) return n;
            }
        }
        const rawText = (card.innerText || '').trim();
        const lines = rawText.split(/\\r?\\n/).map((s) => s.trim()).filter(Boolean);
        for (const line of lines) {
            const m = line.match(badgeRe);
            if (m) {
                const n = parseInt(m[1], 10);
                if (n > 0 && n <= 100) return n;
            }
        }
        return null;
    }

    function hasStrictCheckmark(card) {
        if (card.querySelector('.point_cont.complete, svg.correctCircle, svg.rw-si.correctCircle')) return true;
        const rawText = (card.innerText || '').trim();
        if (/[✓✔✅]/.test(rawText)) return true;
        return false;
    }

    function scanDoc(doc) {
        if (!doc || !doc.body) return { hasContent: false, totalCards: 0, completedCards: 0, pending: [] };
        const textAll = (doc.body.innerText || '').trim();
        const dsCards = Array.from(doc.querySelectorAll('.mfo_c_ds .promo_cont'));
        if (dsCards.length > 0) {
            const pending = [];
            let completedCards = 0;
            const seenTitles = new Set();
            for (const card of dsCards) {
                const info = scanPromoCard(card);
                if (!info.title || seenTitles.has(info.title)) continue;
                seenTitles.add(info.title);
                if (info.isComplete) {
                    completedCards += 1;
                } else if (info.pts !== null) {
                    pending.push({ title: info.title, points: info.pts });
                } else if (info.hasAddIcon) {
                    pending.push({ title: info.title, points: 10 });
                }
                if (completedCards + pending.length >= 3) break;
            }
            return {
                hasContent: textAll.length > 0,
                totalCards: completedCards + pending.length,
                completedCards,
                pending,
            };
        }

        const dsWrap = doc.querySelector('.mfo_c_ds');
        const dsText = dsWrap ? (dsWrap.innerText || '').trim() : '';
        const streakEl = dsWrap ? dsWrap.querySelector('.streak_cont, .check-cont') : null;
        const streakChecks = dsWrap ? dsWrap.querySelectorAll('.check-cont svg.correctCircle, .streak_cont svg.correctCircle').length : 0;
        if (
            dsCards.length === 0 &&
            dsWrap &&
            (
                streakChecks >= 3 ||
                !!streakEl ||
                /(awesome|nice work|great job|way to go|come back tomorrow|more days? to go|unlocking your|all set for today|completed.*daily set|quay lại vào ngày mai|hoàn thành)/i.test(dsText)
            )
        ) {
            const doneCount = streakChecks >= 1 ? streakChecks : 3;
            return {
                hasContent: textAll.length > 0,
                totalCards: doneCount,
                completedCards: doneCount,
                pending: [],
                allCompleted: true,
            };
        }

        const allEls = Array.from(doc.querySelectorAll('*'));
        let dailyTop = -Infinity;
        let moreTop = Infinity;
        for (const el of allEls) {
            const t = (el.innerText || '').trim();
            if (el.children.length > 3 || !t) continue;
            const rect = el.getBoundingClientRect();
            if (rect.height <= 0) continue;
            if (/^(DAILY SET|BỘ HOẠT ĐỘNG HÀNG NGÀY)$/i.test(t) && rect.bottom > dailyTop) {
                dailyTop = rect.bottom - 2;
            }
            if (/^(MORE ACTIVITIES|MORE WAYS TO EARN|HOẠT ĐỘNG KHÁC)$/i.test(t) && rect.top > 40 && rect.top < moreTop) {
                moreTop = rect.top;
            }
        }
        if (dailyTop >= moreTop) dailyTop = -Infinity;

        const candidates = Array.from(doc.querySelectorAll('.promo_cont, .offer_card, [data-bi-id], [data-url], a[href], [role="link"], [role="button"], [onclick]'));
        const seenTitles = new Set();
        const pending = [];
        let completedCards = 0;

        for (const card of candidates) {
            const rect = card.getBoundingClientRect();
            if (rect.width < 120 || rect.height < 36 || rect.top < dailyTop || rect.top >= moreTop) continue;
            const rawText = (card.innerText || '').trim();
            if (!rawText) continue;
            if (/^(EARNINGS|SIGN IN|POINTS BREAKDOWN|DASHBOARD|REDEEM|VIEW ALL|SHOW MORE|DAILY SET)$/i.test(rawText)) continue;
            if (/EARNINGS|SIGN IN|REWARDS/i.test(rawText) && /\\d+\\s*\\/\\s*\\d+/.test(rawText)) continue;

            const badgeRe = /^\\+?\\s*\\d{1,3}(?:\\s*(?:points?|pts|điểm))?$/i;
            const lines = rawText.split(/\\r?\\n/).map((s) => s.trim()).filter(Boolean);
            const titleLines = lines.filter((s) => !badgeRe.test(s) && !/^[✓✔✅]$/.test(s));
            if (!titleLines.length) continue;
            const title = titleLines[0];
            if (seenTitles.has(title)) continue;

            const pts = extractFallbackBadgePoints(card);
            const doneMark = pts === null && hasStrictCheckmark(card);
            if (pts === null && !doneMark) continue;

            seenTitles.add(title);
            if (pts !== null) {
                pending.push({ title, points: pts });
            } else {
                completedCards += 1;
            }
            if (completedCards + pending.length >= 3) break;
        }
        return {
            hasContent: textAll.length > 0,
            totalCards: completedCards + pending.length,
            completedCards,
            pending,
        };
    }

    const mainRes = scanDoc(document);
    if (mainRes.pending.length > 0 || mainRes.completedCards > 0) return mainRes;

    const frames = Array.from(document.querySelectorAll('iframe'));
    for (const frame of frames) {
        try {
            const fRes = scanDoc(frame.contentDocument);
            if (fRes.pending.length > 0 || fRes.completedCards > 0) return fRes;
        } catch (e) {}
    }
    return mainRes;
    """
    try:
        res = driver.execute_script(js_code)
        if isinstance(res, dict) and isinstance(res.get("pending"), list):
            return res
    except Exception:
        pass
    return None


def click_flyout_card_by_title(driver, title):
    js_code = """
    const targetTitle = arguments[0];
    function tryClick(doc) {
        if (!doc) return false;
        const dsCards = Array.from(doc.querySelectorAll('.mfo_c_ds .promo_cont'));
        for (const card of dsCards) {
            const tEl = card.querySelector('.promo-title');
            const tText = tEl ? (tEl.innerText || tEl.getAttribute('title') || '').trim() : '';
            if (tText === targetTitle) {
                const target = card.querySelector('a[href]') || card;
                target.scrollIntoView({ block: 'center' });
                target.click();
                return true;
            }
        }
        const badgeRe = /^\\+?\\s*\\d{1,3}(?:\\s*(?:points?|pts|điểm))?$/i;
        const candidates = Array.from(doc.querySelectorAll('.promo_cont, .offer_card, a[href], [role="link"], [role="button"], [data-bi-id], [data-url], [onclick]'));
        for (const card of candidates) {
            const rect = card.getBoundingClientRect();
            if (rect.width < 120 || rect.height < 36) continue;
            const rawText = (card.innerText || '').trim();
            const lines = rawText.split(/\\r?\\n/).map((s) => s.trim()).filter((s) => s && !badgeRe.test(s) && !/^[✓✔✅]$/.test(s));
            if (!lines.length || (lines[0] !== targetTitle && !lines.includes(targetTitle))) continue;
            const target = card.querySelector('a[href]') || card;
            target.scrollIntoView({ block: 'center' });
            target.click();
            return true;
        }
        return false;
    }
    if (tryClick(document)) return true;
    for (const frame of Array.from(document.querySelectorAll('iframe'))) {
        try {
            if (tryClick(frame.contentDocument)) return true;
        } catch (e) {}
    }
    return false;
    """
    try:
        return bool(driver.execute_script(js_code, title))
    except Exception:
        return False


def handle_daily_set_opened_tab(driver, stop_file=None):
    interruptible_sleep(3.0, stop_file)
    try:
        poll_clicked = driver.execute_script("""
            const opt = document.getElementById('btoption0') || document.querySelector('.bt_poll .b_cards, [id^="btoption"]');
            if (opt) {
                opt.click();
                return true;
            }
            return false;
        """)
        if poll_clicked:
            interruptible_sleep(2.0, stop_file)
            return "poll"
        has_quiz = driver.execute_script("return !!document.getElementById('rqStartQuiz');")
        if has_quiz:
            return "quiz"
    except Exception:
        pass
    return "link"


def complete_flyout_daily_set(driver, search_tab=None, flyout_tab=None, stop_file=None):
    """Kiểm tra Daily Set trên flyout (fallback Rewards API), mở từng thẻ chưa xong và xác nhận tick xanh."""
    opened_tabs = []
    try:
        if flyout_tab is not None:
            driver.switch_to.window(flyout_tab)
        driver.get("https://www.bing.com/rewardsapp/flyout")
        interruptible_sleep(2.5, stop_file)

        scan = _scan_flyout_with_retry(driver, stop_file=stop_file)
        if scan and scan.get("hasContent") and scan.get("totalCards", 0) > 0:
            pending = scan["pending"]
            completed_count = scan.get("completedCards", scan.get("totalCards", 0))
            if not pending:
                print(f"✅ [Daily Set] Đã hoàn thành sẵn ({completed_count}/{completed_count} thẻ đã tick xanh)!")
                return {
                    "completed": 0,
                    "attempted": 0,
                    "remaining": 0,
                    "done_count": completed_count,
                    "total": completed_count,
                    "earned": 0,
                    "already_done": True,
                    "details": [],
                }

            print(f"\n🎁 [Daily Set] Hiện đã xong {completed_count}/{scan['totalCards']}, còn {len(pending)} thẻ chưa tick xanh trên flyout...")
            completed = 0
            earned = 0
            details = []

            for idx, card in enumerate(pending, start=1):
                check_stop_requested(stop_file)
                title = card.get("title", f"Daily Set #{idx}")
                pts = int(card.get("points", 0) or 0)
                before_handles = list(driver.window_handles)

                clicked = click_flyout_card_by_title(driver, title)
                if not clicked:
                    print(f"   ⚠️ [Daily Set {idx}/{len(pending)}] Không bấm được thẻ: '{title}'")
                    details.append({"title": title, "points": pts, "done": False, "kind": "unclickable"})
                    continue

                interruptible_sleep(1.5, stop_file)
                new_handles = [h for h in driver.window_handles if h not in before_handles]
                opened_tabs.extend(new_handles)
                kind = "link"

                if new_handles:
                    driver.switch_to.window(new_handles[-1])
                    kind = handle_daily_set_opened_tab(driver, stop_file=stop_file)
                    for h in reversed(new_handles):
                        try:
                            driver.switch_to.window(h)
                            driver.close()
                        except Exception:
                            pass
                    opened_tabs = [h for h in opened_tabs if h not in new_handles]
                else:
                    kind = handle_daily_set_opened_tab(driver, stop_file=stop_file)

                if flyout_tab is not None:
                    driver.switch_to.window(flyout_tab)
                elif before_handles:
                    driver.switch_to.window(before_handles[0])

                driver.get("https://www.bing.com/rewardsapp/flyout")
                interruptible_sleep(2.5, stop_file)
                after_scan = _scan_flyout_with_retry(driver, stop_file=stop_file)
                still_pending = {c["title"] for c in (after_scan or {}).get("pending", [])}

                if after_scan and (after_scan.get("allCompleted") or (after_scan.get("totalCards", 0) > 0 and title not in still_pending)):
                    completed += 1
                    earned += pts
                    details.append({"title": title, "points": pts, "done": True, "kind": kind})
                    print(f"   ✅ [Daily Set {idx}/{len(pending)}] '{title}' (+{pts}) -> Đã tick xanh!")
                else:
                    details.append({"title": title, "points": pts, "done": False, "kind": kind})
                    note = " (Quiz cần tương tác thêm)" if kind == "quiz" else ""
                    print(f"   ⚠️ [Daily Set {idx}/{len(pending)}] '{title}' (+{pts}) -> Chưa tick xanh{note}.")

            if after_scan and after_scan.get("totalCards", 0) > 0:
                remaining = len(after_scan.get("pending", []))
            else:
                remaining = max(0, len(pending) - completed)
            total_cards = max(len(pending), scan.get("totalCards", len(pending)))
            return {
                "completed": completed,
                "attempted": len(pending),
                "remaining": remaining,
                "done_count": max(0, total_cards - remaining),
                "total": total_cards,
                "earned": earned,
                "already_done": False,
                "details": details,
            }

        dashboard = fetch_dashboard_quota(driver, rewards_tab=flyout_tab, return_tab=None, stop_file=stop_file, allow_dom_fallback=False)
        daily_items = (dashboard or {}).get("daily_items") or []

        if daily_items:
            pending = [item for item in daily_items if not item.get("complete")]
            done_before = len(daily_items) - len(pending)
            earned_before = sum(int(item.get("points", 0) or 0) for item in daily_items if item.get("complete"))
            if not pending:
                print(f"✅ [Daily Set] Đã hoàn thành sẵn ({done_before}/{len(daily_items)}, +{earned_before}đ)!")
                return {
                    "completed": 0,
                    "attempted": 0,
                    "remaining": 0,
                    "done_count": done_before,
                    "total": len(daily_items),
                    "earned": 0,
                    "already_done": True,
                    "details": [],
                }

            print(f"\n🎁 [Daily Set] Hiện mới xong {done_before}/{len(daily_items)}, còn {len(pending)} thẻ chưa tick xanh...")
            completed = 0
            earned = 0
            details = []
            refreshed_items = []

            for idx, card in enumerate(pending, start=1):
                check_stop_requested(stop_file)
                title = card.get("title", f"Daily Set #{idx}")
                pts = int(card.get("points", 0) or 0)
                url = card.get("url", "")
                before_handles = list(driver.window_handles)

                clicked = click_flyout_card_by_title(driver, title)
                if not clicked and url:
                    driver.switch_to.new_window("tab")
                    driver.get(url)
                    clicked = True

                if not clicked:
                    print(f"   ⚠️ [Daily Set {idx}/{len(pending)}] Không mở được thẻ: '{title}'")
                    details.append({"title": title, "points": pts, "done": False, "kind": "unclickable"})
                    continue

                interruptible_sleep(1.5, stop_file)
                new_handles = [h for h in driver.window_handles if h not in before_handles]
                opened_tabs.extend(new_handles)
                kind = "link"

                if new_handles:
                    driver.switch_to.window(new_handles[-1])
                    kind = handle_daily_set_opened_tab(driver, stop_file=stop_file)
                    for h in reversed(new_handles):
                        try:
                            driver.switch_to.window(h)
                            driver.close()
                        except Exception:
                            pass
                    opened_tabs = [h for h in opened_tabs if h not in new_handles]
                else:
                    kind = handle_daily_set_opened_tab(driver, stop_file=stop_file)

                refreshed = fetch_dashboard_quota(driver, rewards_tab=flyout_tab, return_tab=None, stop_file=stop_file, allow_dom_fallback=False)
                refreshed_items = (refreshed or {}).get("daily_items") or []
                matched = next((it for it in refreshed_items if it.get("title") == title), None)
                is_done = bool(matched and matched.get("complete"))

                if is_done:
                    completed += 1
                    earned += pts
                    details.append({"title": title, "points": pts, "done": True, "kind": kind})
                    print(f"   ✅ [Daily Set {idx}/{len(pending)}] '{title}' (+{pts}) -> Đã tick xanh!")
                else:
                    details.append({"title": title, "points": pts, "done": False, "kind": kind})
                    note = " (Quiz cần tương tác thêm)" if kind == "quiz" else ""
                    print(f"   ⚠️ [Daily Set {idx}/{len(pending)}] '{title}' (+{pts}) -> Chưa tick xanh{note}.")

            final_items = refreshed_items if refreshed_items else daily_items
            done_after = sum(1 for it in final_items if it.get("complete"))
            remaining = len(final_items) - done_after
            return {
                "completed": completed,
                "attempted": len(pending),
                "remaining": remaining,
                "done_count": done_after,
                "total": len(final_items),
                "earned": earned,
                "already_done": False,
                "details": details,
            }

        print("⚠️ [Daily Set] Không đọc được danh sách thẻ Daily Set trên flyout (không thấy điểm hoặc tick xanh).")
        return None
    except (NoSuchWindowException, InvalidSessionIdException, StopRequested):
        raise
    except Exception:
        return None
    finally:
        for h in reversed(opened_tabs):
            try:
                driver.switch_to.window(h)
                driver.close()
            except Exception:
                pass
        if search_tab is not None:
            try:
                driver.switch_to.window(search_tab)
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
DEFAULT_REPORTS_DIR = os.path.normpath(os.path.expanduser("~/.ms_rewards_reports"))
DAILY_CACHE_FILENAME = "rewards_daily_cache.json"


def _today_cache_key():
    return datetime.now().strftime("%Y-%m-%d")


def load_daily_profile_cache(profile_path):
    if not profile_path:
        return None
    cache_path = os.path.join(profile_path, DAILY_CACHE_FILENAME)
    if not os.path.isfile(cache_path):
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or data.get("date") != _today_cache_key():
            return None
        return data
    except Exception:
        return None


def update_daily_profile_cache(profile_path, known_quota=None, daily_set=None, extra=None):
    if not profile_path:
        return None
    os.makedirs(profile_path, exist_ok=True)
    existing = load_daily_profile_cache(profile_path) or {}
    merged = {**existing}

    if isinstance(known_quota, dict):
        for key in (
            "pc_points", "pc_limit",
            "mobile_points", "mobile_limit",
            "daily_completed", "daily_total", "daily_earned", "daily_max",
            "balance",
        ):
            if known_quota.get(key) is not None:
                merged[key] = known_quota[key]

    if isinstance(daily_set, dict):
        if daily_set.get("total"):
            merged["daily_total"] = daily_set["total"]
        if daily_set.get("done_count") is not None:
            merged["daily_completed"] = daily_set["done_count"]
        elif daily_set.get("already_done") and merged.get("daily_total"):
            merged["daily_completed"] = merged["daily_total"]

    if isinstance(extra, dict):
        for k, v in extra.items():
            if v is not None:
                merged[k] = v

    merged["date"] = _today_cache_key()
    merged["updated_at"] = datetime.now().strftime("%H:%M:%S")
    cache_path = os.path.join(profile_path, DAILY_CACHE_FILENAME)
    try:
        with open(cache_path, "w", encoding="utf-8") as fh:
            json.dump(merged, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return merged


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
    if args.mobile and args.mode in {"pc", "daily"}:
        parser.error(f"Không thể dùng --mobile cùng lúc với --mode {args.mode}.")
    if args.mobile or args.mode == "mobile":
        return [True]
    if args.mode in {"pc", "daily"}:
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


def aggregate_profile_reports(results):
    grouped = {}
    order = []
    for res in results:
        name = res.get("profile") or "default"
        if name not in grouped:
            order.append(name)
            grouped[name] = {
                "profile": name,
                "pc": None,
                "mobile": None,
                "daily_set": None,
                "quota": None,
                "balance": None,
                "ok": True,
            }
        row = grouped[name]
        if res.get("exit_code", 1) != 0:
            row["ok"] = False
        if res.get("known_quota"):
            row["quota"] = res["known_quota"]
            if res["known_quota"].get("balance") is not None:
                row["balance"] = res["known_quota"]["balance"]
        if res.get("daily_set"):
            row["daily_set"] = res["daily_set"]

        mode = res.get("mode", "")
        if mode.startswith("PC"):
            row["pc"] = res
        elif mode.startswith("Mobile"):
            row["mobile"] = res
        elif mode == "Daily":
            row["daily_set"] = res.get("daily_set") or row["daily_set"]
        elif mode == "Quota" and res.get("points") is not None:
            row["balance"] = res["points"]

        if res.get("points") is not None and not res.get("limit") and mode != "PC":
            row["balance"] = res["points"]

    return [grouped[name] for name in order]


def _format_phase_cell(res, quota, kind):
    if res is None:
        if quota and quota.get(f"{kind}_limit") and quota.get(f"{kind}_points") is not None:
            return f"{quota[f'{kind}_points']}/{quota[f'{kind}_limit']}"
        return "—"

    mode = res.get("mode", "")
    pts = res.get("points")
    lim = res.get("limit")
    if quota and quota.get(f"{kind}_limit") and quota.get(f"{kind}_points") is not None:
        pts_str = f"{quota[f'{kind}_points']}/{quota[f'{kind}_limit']}"
    elif pts is not None and lim:
        pts_str = f"{pts}/{lim}"
    elif pts is not None:
        pts_str = f"{pts}"
    else:
        pts_str = "?"

    if res.get("exit_code", 1) != 0:
        return f"Lỗi ({pts_str})"
    if "Skip" in mode or res.get("skipped"):
        return f"{pts_str} (Đã đủ sẵn)"
    return f"{pts_str} (+{res.get('success_count', 0)} lượt)"


def _format_quota_daily_text(quota):
    if not quota or not quota.get("daily_total"):
        return None
    base = f"{quota.get('daily_completed', 0)}/{quota['daily_total']}"
    if quota.get("daily_earned") is not None and quota.get("daily_max"):
        return f"{base} ({quota['daily_earned']}/{quota['daily_max']}đ)"
    return base


def _format_daily_cell(daily_set, quota=None):
    if daily_set:
        if daily_set.get("already_done"):
            if daily_set.get("total"):
                return f"Đã xong sẵn ({daily_set.get('done_count', daily_set['total'])}/{daily_set['total']})"
            return "Đã xong sẵn"
        comp = daily_set.get("completed", 0)
        att = daily_set.get("attempted", 0)
        earned = daily_set.get("earned", 0)
        rem = daily_set.get("remaining", 0)
        suffix = f", còn {rem} chưa xong" if rem else ""
        return f"{comp}/{att} (+{earned}đ{suffix})"
    daily_text = _format_quota_daily_text(quota)
    if daily_text:
        return daily_text
    return "—"


def format_profile_report(report_rows):
    lines = [
        "",
        "=" * 60,
        "📋 BÁO CÁO TỔNG HỢP THEO TỪNG PROFILE",
        "=" * 60,
    ]
    for row in report_rows:
        icon = "✅" if row["ok"] else "❌"
        quota = row.get("quota")
        pc_str = _format_phase_cell(row["pc"], quota, "pc")
        mob_str = _format_phase_cell(row["mobile"], quota, "mobile")
        daily_str = _format_daily_cell(row["daily_set"], quota)
        bal_str = f"{row['balance']:,} pts" if row.get("balance") is not None else "—"
        lines.append(f"{icon} Profile [{row['profile']}]:")
        lines.append(f"   • PC:        {pc_str}")
        lines.append(f"   • Mobile:    {mob_str}")
        if row["daily_set"] is not None or (quota and quota.get("daily_total")):
            lines.append(f"   • Daily Set: {daily_str}")
        if row.get("balance") is not None:
            lines.append(f"   • Tổng điểm: {bal_str}")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_html_report(report_rows, output_dir=None):
    target_dir = output_dir or DEFAULT_REPORTS_DIR
    os.makedirs(target_dir, exist_ok=True)
    now = datetime.now()
    timestamp_display = now.strftime("%d/%m/%Y %H:%M:%S")
    file_stamp = now.strftime("%Y%m%d_%H%M%S")

    rows_html = []
    for row in report_rows:
        quota = row.get("quota")
        pc_str = html.escape(_format_phase_cell(row["pc"], quota, "pc"))
        mob_str = html.escape(_format_phase_cell(row["mobile"], quota, "mobile"))
        daily_str = html.escape(_format_daily_cell(row["daily_set"], quota))
        bal_str = html.escape(f"{row['balance']:,} pts" if row.get("balance") is not None else "—")
        status_badge = '<span class="ok">Hoàn tất</span>' if row["ok"] else '<span class="err">Có lỗi</span>'
        rows_html.append(
            f"<tr><td><strong>{html.escape(str(row['profile']))}</strong></td>"
            f"<td>{pc_str}</td><td>{mob_str}</td><td>{daily_str}</td>"
            f"<td>{bal_str}</td><td>{status_badge}</td></tr>"
        )

    content = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>MS Rewards Report - {html.escape(timestamp_display)}</title>
<style>
  body {{ font-family: Segoe UI, system-ui, sans-serif; background: #f4f6f9; color: #1f2937; margin: 32px; }}
  .card {{ max-width: 960px; margin: 0 auto; background: #fff; border-radius: 12px; padding: 24px; box-shadow: 0 2px 12px rgba(0,0,0,.08); }}
  h1 {{ margin: 0 0 6px; font-size: 22px; }}
  .meta {{ color: #6b7280; margin-bottom: 20px; font-size: 14px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 12px 10px; border-bottom: 1px solid #e5e7eb; font-size: 14px; }}
  th {{ background: #f9fafb; font-weight: 600; }}
  .ok {{ background: #dcfce7; color: #166534; padding: 3px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
  .err {{ background: #fee2e2; color: #991b1b; padding: 3px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
</style>
</head>
<body>
  <div class="card">
    <h1>Báo cáo Microsoft Rewards theo Profile</h1>
    <div class="meta">Thời gian chạy: {html.escape(timestamp_display)} | Số profile: {len(report_rows)}</div>
    <table>
      <thead>
        <tr><th>Profile</th><th>PC Search</th><th>Mobile Search</th><th>Daily Set</th><th>Tổng điểm</th><th>Trạng thái</th></tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>
  </div>
</body>
</html>
"""
    last_path = os.path.join(target_dir, "last_report.html")
    history_path = os.path.join(target_dir, f"report_{file_stamp}.html")
    for path in (last_path, history_path):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    return last_path


def format_quota_summary(profile_name, quota):
    pc_str = f"{quota['pc_points']}/{quota['pc_limit']}" if quota.get("pc_limit") else "?/?"
    mob_str = f"{quota['mobile_points']}/{quota['mobile_limit']}" if quota.get("mobile_limit") else "?/?"
    daily_text = _format_quota_daily_text(quota)
    ds_str = f" | Daily Set: {daily_text}" if daily_text else ""
    bal_str = f" | Tổng: {quota['balance']:,} pts" if quota.get("balance") is not None else ""
    return f"📊 [{profile_name}] Hạn mức hôm nay: PC {pc_str} | Mobile {mob_str}{ds_str}{bal_str}"


def run_single_phase(args, is_mobile, profile_name, profile_path, profile_directory):
    is_daily_only = (getattr(args, "mode", None) == "daily")
    mode_str = "Mobile (Android Edge / Pixel 8)" if is_mobile else "PC Desktop"
    mode_short = "Mobile" if is_mobile else "PC"
    if is_daily_only:
        mode_str = "Daily Set (Flyout)"
        mode_short = "Daily"
    if getattr(args, "check_quota", False):
        mode_str = "Kiểm tra hạn mức (Rewards Dashboard)"
        mode_short = "Quota"
    print("\n" + "=" * 60)
    print(f"🌟 MICROSOFT REWARDS AUTO SEARCH [{profile_name}] - {mode_short} 🌟")
    print("=" * 60)
    if not getattr(args, "check_quota", False) and not getattr(args, "login_only", False) and not is_daily_only:
        print(f"⚙️ Chế độ: {mode_str} | {args.searches} lượt tìm kiếm | Giãn cách: {args.interval}s | Cần tăng +3 điểm")

    driver = None
    success_count = 0
    current_points = None
    mobile_limit = None
    known_quota = None
    daily_set_result = None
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
                "daily_set": None,
            }

        if getattr(args, "check_quota", False):
            known_quota = get_rewards_quota(driver, stop_file=args.stop_file, include_daily=True)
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
                    "daily_set": None,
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
                "daily_set": None,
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

            if is_daily_only:
                daily_set_result = complete_flyout_daily_set(
                    driver,
                    search_tab=search_tab,
                    flyout_tab=rewards_tab,
                    stop_file=args.stop_file,
                )
                known_quota = get_rewards_quota(driver, rewards_tab, search_tab, stop_file=args.stop_file)
                return {
                    "exit_code": 0,
                    "profile": profile_name,
                    "mode": mode_short,
                    "success_count": daily_set_result.get("completed", 0) if daily_set_result else 0,
                    "points": current_points,
                    "limit": None,
                    "known_quota": known_quota,
                    "daily_set": daily_set_result,
                }

            if not getattr(args, "no_daily_set", False):
                daily_set_result = complete_flyout_daily_set(
                    driver,
                    search_tab=search_tab,
                    flyout_tab=rewards_tab,
                    stop_file=args.stop_file,
                )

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
                            "daily_set": daily_set_result,
                            "skipped": True,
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
                "daily_set": daily_set_result,
                "skipped": True,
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

        final_points = pc_current_points if (not is_mobile and pc_current_points is not None) else current_points
        final_limit = pc_limit if (not is_mobile and pc_limit) else mobile_limit
        if not is_mobile and known_quota and pc_current_points is not None:
            known_quota = {**known_quota, "pc_points": pc_current_points, "pc_limit": pc_limit or known_quota.get("pc_limit")}

        print("\n" + "=" * 60)
        print(f"🏁 Hoàn thành phiên [{profile_name} - {mode_short}]! Số lần cộng điểm thành công: {success_count}")
        print(f"🏆 Tổng điểm hiện tại: {current_points}")
        print("=" * 60)
        return {
            "exit_code": 0,
            "profile": profile_name,
            "mode": mode_short,
            "success_count": success_count,
            "points": final_points,
            "limit": final_limit,
            "known_quota": known_quota,
            "daily_set": daily_set_result,
        }

    except (KeyboardInterrupt, StopRequested):
        print("\n👋 Đã huỷ bởi người dùng.")
        return {"exit_code": 130, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota, "daily_set": daily_set_result}
    except (NoSuchWindowException, InvalidSessionIdException):
        print("\n🛑 Tab tìm kiếm, tab Rewards hoặc phiên Edge đã đóng. Chạy lại script và giữ cả hai tab mở.")
        return {"exit_code": 1, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota, "daily_set": daily_set_result}
    except Exception as e:
        print(f"\n❌ Có lỗi xảy ra: {e}")
        return {"exit_code": 1, "profile": profile_name, "mode": mode_short, "success_count": success_count, "points": current_points, "limit": mobile_limit, "known_quota": known_quota, "daily_set": daily_set_result}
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
    parser.add_argument("--no-daily-set", action="store_true", help="Bỏ qua bước tự bấm Daily Set trên flyout")
    parser.add_argument("--no-cache", action="store_true", help="Bỏ qua cache hạn mức trong ngày, luôn kiểm tra trực tiếp")
    parser.add_argument("--mode", choices=["both", "pc", "mobile", "daily"], default=None, help="Chế độ chạy: both (PC rồi Mobile, mặc định), pc, mobile, hoặc daily")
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
    if not args.login_only and not args.check_quota and not args.no_cache:
        for target in targets:
            disk_cache = load_daily_profile_cache(target["profile_path"])
            if disk_cache:
                known_quota_by_profile[target["name"]] = disk_cache

    ran_browser_phase = False
    for target in targets:
        for is_mobile in phases:
            cached = known_quota_by_profile.get(target["name"])
            if not args.login_only and not args.check_quota and not args.no_cache and cached:
                if args.mode == "daily":
                    if cached.get("daily_total") and (cached.get("daily_completed") or 0) >= cached["daily_total"]:
                        print(
                            f"\n⏭️ [{target['name']}] Cache hôm nay đã xong Daily Set "
                            f"({cached['daily_completed']}/{cached['daily_total']}), bỏ qua!"
                        )
                        results.append({
                            "exit_code": 0,
                            "profile": target["name"],
                            "mode": "Daily (Skip)",
                            "success_count": 0,
                            "points": cached.get("balance"),
                            "limit": None,
                            "known_quota": cached,
                            "daily_set": {"already_done": True, "done_count": cached["daily_completed"], "total": cached["daily_total"]},
                            "skipped": True,
                        })
                        continue
                elif not is_mobile:
                    pc_done = bool(cached.get("pc_limit") and cached.get("pc_points") is not None and cached["pc_points"] >= cached["pc_limit"])
                    daily_done = args.no_daily_set or bool(
                        cached.get("daily_total") and (cached.get("daily_completed") or 0) >= cached["daily_total"]
                    )
                    if pc_done and daily_done:
                        print(
                            f"\n⏭️ [{target['name']}] Cache hôm nay đã đủ PC "
                            f"({cached['pc_points']}/{cached['pc_limit']}) và Daily Set, bỏ qua pha PC!"
                        )
                        results.append({
                            "exit_code": 0,
                            "profile": target["name"],
                            "mode": "PC (Skip)",
                            "success_count": 0,
                            "points": cached["pc_points"],
                            "limit": cached["pc_limit"],
                            "known_quota": cached,
                            "daily_set": {"already_done": True, "done_count": cached.get("daily_completed"), "total": cached.get("daily_total")} if not args.no_daily_set else None,
                            "skipped": True,
                        })
                        continue
                else:
                    if cached.get("mobile_limit") and cached.get("mobile_points") is not None:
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
                                "skipped": True,
                            })
                            continue

            if ran_browser_phase:
                try:
                    interruptible_sleep(2, args.stop_file)
                except StopRequested:
                    return 130
            ran_browser_phase = True
            res = run_single_phase(
                args=args,
                is_mobile=is_mobile,
                profile_name=target["name"],
                profile_path=target["profile_path"],
                profile_directory=target["profile_directory"]
            )
            if not args.login_only and target["profile_path"] and res.get("exit_code") == 0:
                extra_patch = {}
                if res.get("mode") == "PC" and res.get("limit") and res.get("points") is not None:
                    extra_patch["pc_points"] = res["points"]
                    extra_patch["pc_limit"] = res["limit"]
                elif res.get("mode") == "Mobile" and res.get("limit") and res.get("points") is not None:
                    extra_patch["mobile_points"] = res["points"]
                    extra_patch["mobile_limit"] = res["limit"]
                updated_cache = update_daily_profile_cache(
                    target["profile_path"],
                    known_quota=res.get("known_quota"),
                    daily_set=res.get("daily_set"),
                    extra=extra_patch,
                )
                if updated_cache:
                    known_quota_by_profile[target["name"]] = updated_cache
            elif res.get("known_quota"):
                known_quota_by_profile[target["name"]] = res["known_quota"]
            results.append(res)
            if res["exit_code"] == 130:
                return 130

    if results and not args.login_only:
        report_rows = aggregate_profile_reports(results)
        print(format_profile_report(report_rows))
        try:
            report_path = save_html_report(report_rows)
            print(f"📄 Đã lưu báo cáo HTML: {report_path}")
        except Exception as exc:
            print(f"⚠️ Không lưu được báo cáo HTML: {exc}")

    return 0 if all(res["exit_code"] == 0 for res in results) else 1

if __name__ == "__main__":
    sys.exit(main())
