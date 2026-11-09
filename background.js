// MS Rewards Auto Farmer - Service Worker
let isRunning = false;
let searchTabId = null;
let currentPoints = 0;
let startPoints = 0;
let earnedPoints = 0;
let totalSearches = 0;
let stagnantCount = 0;
let statusMessage = "Sẵn sàng";
let delaySeconds = 5;
let currentMode = "mobile"; // Mặc định chuyển sang mobile để cày 60 điểm còn thiếu

let sessionStartTime = null;
let currentSessionLogs = [];
let reportOpened = false;

// Cấu hình Mobile Search chuẩn quốc tế cho Microsoft Rewards
const MOBILE_UA_RULE_ID = 1001;
const MOBILE_URL_MARKER = "form=LWS001";
const MOBILE_USER_AGENT = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36";

const baseKeywords = [
  "thời tiết hôm nay", "tin tức mới nhất", "công nghệ trí tuệ nhân tạo", "lập trình python cơ bản",
  "món ngon hà nội", "du lịch đà lạt 2026", "giá vàng thế giới hôm nay", "thị trường chứng khoán việt nam",
  "bóng đá ngoại hạng anh", "khám phá vũ trụ nasa", "xe điện thông minh vinfast", "nhạc lofi chill thư giãn",
  "công thức làm bánh mì", "mẹo vặt cuộc sống hàng ngày", "sách hay nên đọc mỗi ngày", "lịch sử văn minh nhân loại",
  "học máy machine learning", "thiết kế đồ họa figma", "ngôn ngữ lập trình rust", "du lịch tây bắc việt nam",
  "cách pha cà phê ngon", "bài tập gym tăng cơ", "phim điện ảnh chiếu rạp hot", "tin học văn phòng excel",
  "latest technology news", "artificial intelligence trends", "healthy lifestyle tips", "best programming languages",
  "world economy forecast", "space exploration missions", "electric vehicles future", "simple breakfast recipes"
];

function getRandomQuery() {
  const word = baseKeywords[Math.floor(Math.random() * baseKeywords.length)];
  const salt = Math.floor(Math.random() * 9000 + 1000);
  return `${word} ${salt}`;
}

const sleep = (ms) => new Promise(resolve => setTimeout(resolve, ms));

function saveState() {
  chrome.storage.local.set({
    isRunning,
    currentPoints,
    earnedPoints,
    totalSearches,
    statusMessage,
    delaySeconds,
    currentMode
  });
}

function updateBadge() {
  if (isRunning) {
    chrome.action.setBadgeText({ text: earnedPoints > 0 ? `+${earnedPoints}` : "..." });
    chrome.action.setBadgeBackgroundColor({ color: "#107c41" });
  } else if (statusMessage.includes("GIỚI HẠN")) {
    chrome.action.setBadgeText({ text: "MAX" });
    chrome.action.setBadgeBackgroundColor({ color: "#d83b01" });
  } else {
    chrome.action.setBadgeText({ text: "" });
  }
}

// Bật giả lập Mobile bằng session rule chuẩn của declarativeNetRequest
async function setMobileUaRule() {
  try {
    await chrome.declarativeNetRequest.updateSessionRules({
      removeRuleIds: [MOBILE_UA_RULE_ID],
      addRules: [{
        id: MOBILE_UA_RULE_ID,
        priority: 1,
        action: {
          type: "modifyHeaders",
          requestHeaders: [
            { header: "User-Agent", operation: "set", value: MOBILE_USER_AGENT },
            { header: "sec-ch-ua-mobile", operation: "set", value: "?1" },
            { header: "sec-ch-ua-platform", operation: "set", value: "\"Android\"" }
          ]
        },
        condition: {
          urlFilter: MOBILE_URL_MARKER,
          resourceTypes: ["main_frame", "sub_frame"]
        }
      }]
    });
  } catch (err) {
    console.error("Lỗi setMobileUaRule:", err);
  }
}

async function clearMobileUaRule() {
  try {
    await chrome.declarativeNetRequest.updateSessionRules({
      removeRuleIds: [MOBILE_UA_RULE_ID]
    });
  } catch (err) {
    console.error("Lỗi clearMobileUaRule:", err);
  }
}

// Lưu lịch sử từng lượt tìm kiếm vào storage
async function addLogEntry(query, before, after, diff, status, modeLabel) {
  try {
    const now = new Date();
    const timeStr = now.toLocaleTimeString('vi-VN', { hour12: false });
    const dateStr = now.toLocaleDateString('vi-VN');

    const entry = {
      id: Date.now() + Math.random(),
      time: timeStr,
      date: dateStr,
      query: (modeLabel ? `[${modeLabel}] ` : "") + query,
      before: before,
      after: after,
      diff: diff,
      status: status
    };

    currentSessionLogs.unshift(entry);

    const data = await chrome.storage.local.get(['farmingLogs', 'dailySummary']);
    let logs = data.farmingLogs || [];
    logs.unshift(entry);
    if (logs.length > 100) logs = logs.slice(0, 100);

    let summary = data.dailySummary || {};
    if (!summary[dateStr]) {
      summary[dateStr] = { earned: 0, searches: 0, date: dateStr };
    }
    if (diff > 0) {
      summary[dateStr].earned += diff;
    }
    summary[dateStr].searches += 1;
    summary[dateStr].lastUpdated = timeStr;

    await chrome.storage.local.set({
      farmingLogs: logs,
      dailySummary: summary
    });
  } catch (err) {
    console.error("Lỗi khi lưu log:", err);
  }
}

// Lưu báo cáo tổng kết phiên và tự động mở trang HTML Report
async function finishAndOpenReport(isLimitReached) {
  if (reportOpened) return;
  reportOpened = true;

  try {
    const endTime = Date.now();
    const duration = sessionStartTime ? Math.round((endTime - sessionStartTime) / 1000) : 0;

    const report = {
      startTime: sessionStartTime ? new Date(sessionStartTime).toLocaleTimeString('vi-VN') : '',
      endTime: new Date(endTime).toLocaleTimeString('vi-VN'),
      endDate: new Date(endTime).toLocaleDateString('vi-VN'),
      durationSeconds: duration,
      startPoints: startPoints,
      endPoints: currentPoints,
      earnedPoints: earnedPoints,
      totalSearches: totalSearches,
      isLimit: isLimitReached,
      logs: currentSessionLogs
    };

    await chrome.storage.local.set({ lastSessionReport: report });

    await clearMobileUaRule();

    // Đóng tab tìm kiếm Bing
    if (searchTabId) {
      try {
        await chrome.tabs.remove(searchTabId);
      } catch (e) {}
      searchTabId = null;
    }

    // Tự động mở trang HTML Report
    await chrome.tabs.create({
      url: chrome.runtime.getURL("report.html"),
      active: true
    });
  } catch (err) {
    console.error("Lỗi khi mở trang báo cáo:", err);
  }
}

// Điền từ khóa vào ô tìm kiếm và bấm nút Search thật trên trang Bing
async function triggerRealSearch(tabId, queryText, isMobileMode) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tabId },
      args: [queryText, isMobileMode],
      func: (text, isMobile) => {
        const input = document.getElementById('sb_form_q') || 
                      document.querySelector('textarea[name="q"]') || 
                      document.querySelector('input[name="q"]') ||
                      document.querySelector('input[type="search"]');
        const form = document.getElementById('sb_form') || (input ? input.closest('form') : null);

        if (input && form) {
          // Thêm marker form=LWS001 nếu là mobile
          if (isMobile) {
            let formInput = form.querySelector('input[name="form"]');
            if (!formInput) {
              formInput = document.createElement('input');
              formInput.type = 'hidden';
              formInput.name = 'form';
              form.appendChild(formInput);
            }
            formInput.value = 'LWS001';
          }

          input.focus();
          input.value = text;
          input.dispatchEvent(new Event('focus', { bubbles: true }));
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.dispatchEvent(new Event('change', { bubbles: true }));

          const btn = document.getElementById('search_icon') || 
                      document.getElementById('sb_form_go') || 
                      form.querySelector('label[for="sb_form_go"]') ||
                      form.querySelector('input[type="submit"]') ||
                      form.querySelector('button[type="submit"]');

          if (btn) {
            btn.click();
          } else {
            form.submit();
          }
          return true;
        }
        return false;
      }
    });
    return results && results[0] && results[0].result === true;
  } catch (err) {
    return false;
  }
}

// Đọc điểm tài khoản
async function getTabPoints(tabId) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tabId },
      func: async () => {
        // 1. Quét DOM
        const selectors = [
          '#id_rc',
          '#fly_id_rc',
          '#id_rh #id_rc',
          '#id_rh',
          '#rh_meter',
          '.rh_meter',
          'a.id_button#id_rh',
          '[data-rewardspoints]'
        ];

        for (const sel of selectors) {
          const el = document.querySelector(sel);
          if (el) {
            const text = (el.innerText || el.textContent || el.getAttribute('aria-label') || el.title || '').trim();
            const match = text.match(/\d[\d,.]*/);
            if (match) {
              const num = parseInt(match[0].replace(/[,.]/g, ''), 10);
              if (!isNaN(num) && num > 0) return num;
            }
          }
        }

        // 2. Fetch API nội bộ của Bing chống cache
        try {
          const res = await fetch('/rewards/panelflyout/getuserinfo?_t=' + Date.now(), {
            credentials: 'include',
            cache: 'no-store',
            headers: { 'Accept': 'application/json, text/plain, */*' }
          });
          if (res.ok) {
            const data = await res.json();
            if (data && data.userInfo && typeof data.userInfo.balance === 'number') {
              return data.userInfo.balance;
            }
            if (data && data.userStatus && typeof data.userStatus.availablePoints === 'number') {
              return data.userStatus.availablePoints;
            }
            if (data && typeof data.balance === 'number') {
              return data.balance;
            }
          }
        } catch (e) {}

        return null;
      }
    });

    if (results && results[0] && results[0].result !== null) {
      return results[0].result;
    }
  } catch (err) {}
  return null;
}

// Cuộn nhẹ mô phỏng người dùng
async function simulateEngagement(tabId) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tabId },
      func: () => {
        try {
          window.scrollBy({ top: 180, behavior: 'smooth' });
          setTimeout(() => {
            window.scrollBy({ top: -90, behavior: 'smooth' });
          }, 350);
        } catch (e) {}
      }
    });
  } catch (e) {}
}

function waitForTabComplete(tabId, timeoutMs = 15000) {
  return new Promise((resolve) => {
    let timeoutId;
    const listener = (updatedTabId, changeInfo) => {
      if (updatedTabId === tabId && changeInfo.status === 'complete') {
        chrome.tabs.onUpdated.removeListener(listener);
        clearTimeout(timeoutId);
        resolve(true);
      }
    };
    chrome.tabs.onUpdated.addListener(listener);
    timeoutId = setTimeout(() => {
      chrome.tabs.onUpdated.removeListener(listener);
      resolve(false);
    }, timeoutMs);
  });
}

// Chạy 1 vòng cày điểm cho 1 chế độ cụ thể (PC hoặc Mobile)
async function runSearchPhase(modeName, modeLabel, isMobileMode) {
  if (isMobileMode) {
    await setMobileUaRule();
  } else {
    await clearMobileUaRule();
  }

  // Mở tab Bing với marker tương ứng
  const startUrl = isMobileMode
    ? `https://www.bing.com/search?q=microsoft+rewards&${MOBILE_URL_MARKER}`
    : `https://www.bing.com/search?q=microsoft+rewards&form=QBLH`;

  const tab = await chrome.tabs.create({
    url: startUrl,
    active: true
  });
  searchTabId = tab.id;

  await waitForTabComplete(searchTabId);
  await sleep(1000);

  statusMessage = `[${modeLabel}] Đang đọc số điểm...`;
  saveState();

  let initialPoints = null;
  for (let i = 0; i < 20; i++) {
    await sleep(500);
    initialPoints = await getTabPoints(searchTabId);
    if (initialPoints !== null) break;
  }

  if (initialPoints === null) {
    statusMessage = "Không đọc được điểm. Hãy chắc chắn bạn đã đăng nhập Bing!";
    return false;
  }

  if (startPoints === 0) startPoints = initialPoints;
  currentPoints = initialPoints;
  stagnantCount = 0;
  saveState();

  const MAX_STAGNANT = 5;

  while (isRunning) {
    const query = getRandomQuery();
    statusMessage = `[${modeLabel}] Tìm: "${query}"...`;
    saveState();

    const searchUrl = isMobileMode
      ? `https://www.bing.com/search?q=${encodeURIComponent(query)}&${MOBILE_URL_MARKER}`
      : `https://www.bing.com/search?q=${encodeURIComponent(query)}&form=QBLH`;

    const loadPromise = waitForTabComplete(searchTabId);
    const searchTriggered = await triggerRealSearch(searchTabId, query, isMobileMode);

    if (!searchTriggered) {
      await chrome.tabs.update(searchTabId, { url: searchUrl });
    }

    await loadPromise;
    if (!isRunning) break;

    totalSearches++;
    saveState();

    await sleep(600);
    if (!isRunning) break;
    await simulateEngagement(searchTabId);

    statusMessage = `[${modeLabel}] Chờ máy chủ cộng điểm...`;
    saveState();
    await sleep(2000);
    if (!isRunning) break;

    statusMessage = `[${modeLabel}] Đang F5 làm mới...`;
    saveState();
    const reloadPromise = waitForTabComplete(searchTabId);
    await chrome.tabs.reload(searchTabId, { bypassCache: true });
    await reloadPromise;
    if (!isRunning) break;

    let newPoints = null;
    for (let step = 0; step < 12; step++) {
      await sleep(400);
      if (!isRunning) break;
      const pts = await getTabPoints(searchTabId);
      if (pts !== null) {
        newPoints = pts;
        if (newPoints > currentPoints) break;
      }
    }

    if (!isRunning) break;

    if (newPoints !== null && newPoints > currentPoints) {
      const diff = newPoints - currentPoints;
      earnedPoints += diff;

      await addLogEntry(query, currentPoints, newPoints, diff, 'success', modeLabel);

      currentPoints = newPoints;
      stagnantCount = 0;

      statusMessage = `[${modeLabel}] 🎉 +${diff} điểm! Chờ ${delaySeconds}s...`;
      saveState();
      updateBadge();

      await sleep(delaySeconds * 1000);
    } else {
      stagnantCount++;
      const isLimit = stagnantCount >= MAX_STAGNANT;

      await addLogEntry(query, currentPoints, newPoints || currentPoints, 0, isLimit ? 'limit' : 'no_increase', modeLabel);

      statusMessage = `[${modeLabel}] Chưa tăng điểm (${stagnantCount}/${MAX_STAGNANT})...`;
      saveState();

      if (isLimit) {
        statusMessage = `[${modeLabel}] 🎉 Đã đạt giới hạn ${modeLabel}!`;
        saveState();
        updateBadge();
        break;
      }
      await sleep(4000);
    }
  }

  // Đóng tab của giai đoạn này
  if (searchTabId) {
    try {
      await chrome.tabs.remove(searchTabId);
    } catch (e) {}
    searchTabId = null;
  }

  return true;
}

async function startFarmingLoop() {
  if (isRunning) return;
  isRunning = true;
  reportOpened = false;
  sessionStartTime = Date.now();
  currentSessionLogs = [];
  startPoints = 0;
  statusMessage = "Khởi động phiên tìm kiếm...";
  saveState();
  updateBadge();

  try {
    if (currentMode === "pc") {
      await runSearchPhase("pc", "PC Search", false);
    } else if (currentMode === "mobile") {
      await runSearchPhase("mobile", "Mobile Search", true);
    } else if (currentMode === "both") {
      // Chạy PC trước
      statusMessage = "Bắt đầu cày điểm PC Search (90đ)...";
      saveState();
      await runSearchPhase("pc", "PC Search", false);

      if (isRunning) {
        // Sau đó tự động chuyển sang cày Mobile
        statusMessage = "Tự động chuyển sang cày điểm Mobile (60đ)...";
        saveState();
        await sleep(3000);
        await runSearchPhase("mobile", "Mobile Search", true);
      }
    }
  } catch (err) {
    console.error("Farming error:", err);
    statusMessage = "Có lỗi xảy ra: " + (err.message || err);
  } finally {
    isRunning = false;
    await clearMobileUaRule();
    saveState();
    updateBadge();

    // Mở trang báo cáo HTML tổng kết
    if (totalSearches > 0) {
      await finishAndOpenReport(true);
    }
  }
}

async function stopFarming() {
  if (!isRunning && totalSearches === 0) return;
  isRunning = false;
  statusMessage = "Đã dừng bởi người dùng.";
  await clearMobileUaRule();
  saveState();
  updateBadge();

  if (totalSearches > 0) {
    await finishAndOpenReport(false);
  }
}

// Lắng nghe thông điệp từ popup
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.action === "GET_STATE") {
    sendResponse({
      isRunning,
      currentPoints,
      earnedPoints,
      totalSearches,
      statusMessage,
      delaySeconds,
      currentMode
    });
  } else if (message.action === "START") {
    if (typeof message.delaySeconds === 'number') {
      delaySeconds = message.delaySeconds;
    }
    if (message.mode) {
      currentMode = message.mode;
    }
    startFarmingLoop();
    sendResponse({ success: true });
  } else if (message.action === "STOP") {
    stopFarming();
    sendResponse({ success: true });
  } else if (message.action === "RESET_STATS") {
    earnedPoints = 0;
    totalSearches = 0;
    statusMessage = "Sẵn sàng";
    saveState();
    updateBadge();
    sendResponse({ success: true });
  } else if (message.action === "CLEAR_LOGS") {
    chrome.storage.local.set({ farmingLogs: [], dailySummary: {}, lastSessionReport: null }, () => {
      sendResponse({ success: true });
    });
    return true;
  }
  return true;
});
