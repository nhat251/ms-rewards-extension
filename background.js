let isRunning = false;
let searchTabId = null;
let searchWindowId = null;
let placeholderTabId = null;
let currentPoints = 0;
let startPoints = 0;
let earnedPoints = 0;
let totalSearches = 0;
let stagnantCount = 0;
let statusMessage = "Sẵn sàng";
let delaySeconds = 5;
let currentMode = "both";

let sessionStartTime = null;
let currentSessionLogs = [];
let reportOpened = false;

const MOBILE_UA_RULE_ID = 1001;
const MOBILE_SCRIPT_ID = "mobile-spoof";
const MOBILE_USER_AGENT =
  "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 EdgA/131.0.2903.87";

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

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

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

async function enableMobileEmulation(tabId) {
  await chrome.declarativeNetRequest.updateSessionRules({
    removeRuleIds: [MOBILE_UA_RULE_ID],
    addRules: [
      {
        id: MOBILE_UA_RULE_ID,
        priority: 1,
        action: {
          type: "modifyHeaders",
          requestHeaders: [
            { header: "User-Agent", operation: "set", value: MOBILE_USER_AGENT },
            {
              header: "sec-ch-ua",
              operation: "set",
              value: '"Microsoft Edge";v="131", "Chromium";v="131", "Not_A Brand";v="24"'
            },
            { header: "sec-ch-ua-mobile", operation: "set", value: "?1" },
            { header: "sec-ch-ua-platform", operation: "set", value: '"Android"' },
            { header: "sec-ch-ua-platform-version", operation: "set", value: '"14.0.0"' },
            { header: "sec-ch-ua-model", operation: "set", value: '"Pixel 8"' }
          ]
        },
        condition: {
          tabIds: [tabId],
          urlFilter: "||bing.com",
          resourceTypes: ["main_frame", "sub_frame", "xmlhttprequest", "script", "other"]
        }
      }
    ]
  });

  await chrome.scripting.unregisterContentScripts({ ids: [MOBILE_SCRIPT_ID] }).catch(() => {});
  await chrome.scripting.registerContentScripts([
    {
      id: MOBILE_SCRIPT_ID,
      matches: ["https://*.bing.com/*"],
      js: ["mobile-spoof.js"],
      runAt: "document_start",
      world: "MAIN"
    }
  ]);
}

async function clearMobileEmulation() {
  await chrome.declarativeNetRequest
    .updateSessionRules({ removeRuleIds: [MOBILE_UA_RULE_ID] })
    .catch(() => {});
  await chrome.scripting.unregisterContentScripts({ ids: [MOBILE_SCRIPT_ID] }).catch(() => {});
}

async function closeSearchTarget() {
  if (searchWindowId !== null) {
    try {
      const normalWins = await chrome.windows.getAll({ windowTypes: ["normal"] });
      if (normalWins.length > 0) {
        await chrome.windows.remove(searchWindowId);
        searchWindowId = null;
        searchTabId = null;
      }
    } catch {
      searchWindowId = null;
      searchTabId = null;
    }
    return;
  }

  if (searchTabId !== null) {
    try {
      const tab = await chrome.tabs.get(searchTabId);
      const tabsInWindow = await chrome.tabs.query({ windowId: tab.windowId });
      const normalWins = await chrome.windows.getAll({ windowTypes: ["normal"] });
      if (tabsInWindow.length <= 1 && normalWins.length <= 1) {
        await chrome.tabs.update(searchTabId, { url: "about:blank" });
        placeholderTabId = searchTabId;
      } else {
        await chrome.tabs.remove(searchTabId);
      }
    } catch {}
    searchTabId = null;
  }
}

async function openReportTab() {
  const reportUrl = chrome.runtime.getURL("report.html");

  if (placeholderTabId !== null) {
    const tabId = placeholderTabId;
    placeholderTabId = null;
    try {
      const updated = await chrome.tabs.update(tabId, { url: reportUrl, active: true });
      if (updated?.windowId !== undefined) {
        await chrome.windows.update(updated.windowId, { focused: true }).catch(() => {});
      }
      return;
    } catch {}
  }

  const normalWins = await chrome.windows.getAll({ windowTypes: ["normal"] });
  if (normalWins.length > 0) {
    const winId = normalWins[0].id;
    await chrome.tabs.create({ windowId: winId, url: reportUrl, active: true });
    await chrome.windows.update(winId, { focused: true }).catch(() => {});
    return;
  }

  await chrome.windows.create({ url: reportUrl, type: "normal", focused: true });
}

async function addLogEntry(query, before, after, diff, status, modeLabel) {
  try {
    const now = new Date();
    const timeStr = now.toLocaleTimeString("vi-VN", { hour12: false });
    const dateStr = now.toLocaleDateString("vi-VN");

    const entry = {
      id: Date.now() + Math.random(),
      time: timeStr,
      date: dateStr,
      mode: modeLabel,
      query,
      before,
      after,
      diff,
      status
    };

    currentSessionLogs.unshift(entry);

    const data = await chrome.storage.local.get(["farmingLogs", "dailySummary"]);
    const logs = data.farmingLogs || [];
    logs.unshift(entry);
    if (logs.length > 100) logs.length = 100;

    const summary = data.dailySummary || {};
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

async function finishAndOpenReport(isLimitReached) {
  if (reportOpened) return;
  reportOpened = true;

  try {
    const endTime = Date.now();
    const duration = sessionStartTime ? Math.round((endTime - sessionStartTime) / 1000) : 0;

    const report = {
      startTime: sessionStartTime ? new Date(sessionStartTime).toLocaleTimeString("vi-VN") : "",
      endTime: new Date(endTime).toLocaleTimeString("vi-VN"),
      endDate: new Date(endTime).toLocaleDateString("vi-VN"),
      durationSeconds: duration,
      startPoints,
      endPoints: currentPoints,
      earnedPoints,
      totalSearches,
      mode: currentMode,
      isLimit: isLimitReached,
      logs: currentSessionLogs
    };

    await chrome.storage.local.set({ lastSessionReport: report });
    await openReportTab();
    await closeSearchTarget();
  } catch (err) {
    console.error("Lỗi khi mở trang báo cáo:", err);
  }
}

async function triggerRealSearch(tabId, queryText) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      args: [queryText],
      func: (text) => {
        window.scrollTo(0, 0);

        const input =
          document.getElementById("sb_form_q") ||
          document.querySelector('textarea[name="q"]') ||
          document.querySelector('input[name="q"]') ||
          document.querySelector('input[type="search"]');
        const form = document.getElementById("sb_form") || (input ? input.closest("form") : null);

        if (!input || !form) return false;

        input.focus();
        input.value = text;
        input.dispatchEvent(new Event("focus", { bubbles: true }));
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));

        const btn =
          document.getElementById("search_icon") ||
          document.getElementById("sb_form_go") ||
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
    });
    return results && results[0] && results[0].result === true;
  } catch {
    return false;
  }
}

async function getTabPoints(tabId) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      func: async () => {
        try {
          const res = await fetch("/rewards/panelflyout/getuserinfo?_t=" + Date.now(), {
            credentials: "include",
            cache: "no-store",
            headers: { Accept: "application/json, text/plain, */*" }
          });
          if (res.ok) {
            const data = await res.json();
            if (data?.userInfo?.isRewardsUser === false) {
              return null;
            }
            if (data && data.userInfo && typeof data.userInfo.balance === "number") {
              return data.userInfo.balance;
            }
            if (data && data.userStatus && typeof data.userStatus.availablePoints === "number") {
              return data.userStatus.availablePoints;
            }
            if (data && typeof data.balance === "number") {
              return data.balance;
            }
          }
        } catch {}

        try {
          const widget = document.querySelector("#rh_rwm, [data-rewards-widget]");
          const dc = widget?.getAttribute("data-content");
          if (dc) {
            const parsed = JSON.parse(atob(dc));
            if (parsed && typeof parsed.balance === "number") {
              return parsed.balance;
            }
          }
        } catch {}

        const selectors = [
          "#id_rc",
          "#fly_id_rc",
          "#id_rh #id_rc",
          "#id_rh",
          "a.id_button#id_rh",
          "[data-rewardspoints]"
        ];

        for (const sel of selectors) {
          const el = document.querySelector(sel);
          if (el) {
            const text = (
              el.innerText ||
              el.textContent ||
              el.getAttribute("aria-label") ||
              el.title ||
              ""
            ).trim();
            const match = text.match(/\d[\d,.]*/);
            if (match) {
              const num = parseInt(match[0].replace(/[,.]/g, ""), 10);
              if (!isNaN(num) && num > 0) return num;
            }
          }
        }

        return null;
      }
    });

    if (results && results[0] && results[0].result !== null) {
      return results[0].result;
    }
  } catch {}
  return null;
}

async function simulateEngagement(tabId) {
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      func: () => {
        try {
          window.scrollBy({ top: 180, behavior: "smooth" });
          setTimeout(() => {
            window.scrollBy({ top: -90, behavior: "smooth" });
          }, 350);
        } catch {}
      }
    });
  } catch {}
}

function waitForTabComplete(tabId, timeoutMs = 15000) {
  return new Promise((resolve) => {
    let timeoutId;
    const cleanup = () => {
      chrome.tabs.onUpdated.removeListener(onUpdated);
      chrome.tabs.onRemoved.removeListener(onRemoved);
      clearTimeout(timeoutId);
    };
    const onUpdated = (updatedTabId, changeInfo) => {
      if (updatedTabId === tabId && changeInfo.status === "complete") {
        cleanup();
        resolve({ loaded: true, closed: false });
      }
    };
    const onRemoved = (removedTabId) => {
      if (removedTabId === tabId) {
        cleanup();
        resolve({ loaded: false, closed: true });
      }
    };
    chrome.tabs.onUpdated.addListener(onUpdated);
    chrome.tabs.onRemoved.addListener(onRemoved);
    timeoutId = setTimeout(() => {
      cleanup();
      resolve({ loaded: false, closed: false });
    }, timeoutMs);
  });
}

async function createSearchTarget(isMobileMode) {
  if (isMobileMode) {
    const win = await chrome.windows.create({
      url: "about:blank",
      type: "popup",
      width: 412,
      height: 915,
      focused: true
    });
    searchWindowId = win.id;
    searchTabId = win.tabs[0].id;
    await enableMobileEmulation(searchTabId);
    const loadPromise = waitForTabComplete(searchTabId);
    await chrome.tabs.update(searchTabId, {
      url: "https://www.bing.com/search?q=microsoft+rewards&form=QBLH"
    });
    await loadPromise;
    return;
  }

  await clearMobileEmulation();
  searchWindowId = null;

  if (placeholderTabId !== null) {
    const tabId = placeholderTabId;
    placeholderTabId = null;
    try {
      const loadPromise = waitForTabComplete(tabId);
      await chrome.tabs.update(tabId, { url: "https://www.bing.com", active: true });
      searchTabId = tabId;
      await loadPromise;
      return;
    } catch {}
  }

  const normalWins = await chrome.windows.getAll({ windowTypes: ["normal"] });
  const createOpts = { url: "https://www.bing.com", active: true };
  if (normalWins.length > 0) {
    createOpts.windowId = normalWins[0].id;
  }
  const tab = await chrome.tabs.create(createOpts);
  searchTabId = tab.id;
  await waitForTabComplete(searchTabId);
}

async function runSearchPhase(modeLabel, isMobileMode, startPointsRef) {
  let reachedLimit = false;
  let aborted = false;

  statusMessage = `[${modeLabel}] Đang mở trang Bing...`;
  saveState();

  try {
    await createSearchTarget(isMobileMode);
    await sleep(800);
    if (!isRunning) return { reachedLimit: false, aborted: true };

    statusMessage = `[${modeLabel}] Đang đọc số điểm ban đầu...`;
    saveState();

    let initialPoints = null;
    for (let i = 0; i < 20; i++) {
      if (!isRunning) return { reachedLimit: false, aborted: true };
      await sleep(500);
      initialPoints = await getTabPoints(searchTabId);
      if (initialPoints !== null) break;
    }

    if (initialPoints === null) {
      statusMessage = "Không đọc được điểm. Hãy chắc chắn bạn đã đăng nhập Bing!";
      isRunning = false;
      return { reachedLimit: false, aborted: true };
    }

    currentPoints = initialPoints;
    if (!startPointsRef.initialized) {
      startPoints = initialPoints;
      startPointsRef.initialized = true;
    }
    stagnantCount = 0;
    saveState();

    const MAX_STAGNANT = 5;

    while (isRunning) {
      const query = getRandomQuery();
      statusMessage = `[${modeLabel}] Đang gõ: "${query}"...`;
      saveState();

      const loadPromise = waitForTabComplete(searchTabId);
      const searchTriggered = await triggerRealSearch(searchTabId, query);

      if (!searchTriggered) {
        await chrome.tabs.update(searchTabId, {
          url: `https://www.bing.com/search?q=${encodeURIComponent(query)}&form=QBLH`
        });
      }

      const loadResult = await loadPromise;
      if (!isRunning || loadResult.closed) {
        if (loadResult.closed && isRunning) {
          statusMessage = `[${modeLabel}] Tab tìm kiếm đã bị đóng.`;
          aborted = true;
          isRunning = false;
        }
        break;
      }

      totalSearches++;
      saveState();

      await sleep(600);
      if (!isRunning) break;
      await simulateEngagement(searchTabId);

      statusMessage = `[${modeLabel}] Đang chờ server Microsoft cộng điểm...`;
      saveState();
      await sleep(2000);
      if (!isRunning) break;

      statusMessage = `[${modeLabel}] Đang làm mới điểm...`;
      saveState();
      const reloadPromise = waitForTabComplete(searchTabId);
      await chrome.tabs.reload(searchTabId, { bypassCache: true });
      const reloadResult = await reloadPromise;
      if (!isRunning || reloadResult.closed) {
        if (reloadResult.closed && isRunning) {
          statusMessage = `[${modeLabel}] Tab tìm kiếm đã bị đóng.`;
          aborted = true;
          isRunning = false;
        }
        break;
      }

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

        await addLogEntry(query, currentPoints, newPoints, diff, "success", modeLabel);

        currentPoints = newPoints;
        stagnantCount = 0;

        statusMessage = `[${modeLabel}] 🎉 Tăng +${diff} điểm! Chờ ${delaySeconds}s...`;
        saveState();
        updateBadge();

        await sleep(delaySeconds * 1000);
      } else {
        stagnantCount++;
        const isLimit = stagnantCount >= MAX_STAGNANT;

        await addLogEntry(
          query,
          currentPoints,
          newPoints ?? currentPoints,
          0,
          isLimit ? "limit" : "no_increase",
          modeLabel
        );

        statusMessage = `[${modeLabel}] Chưa tăng điểm (Thử lại ${stagnantCount}/${MAX_STAGNANT})...`;
        saveState();

        if (isLimit) {
          reachedLimit = true;
          statusMessage = `[${modeLabel}] 🎉 ĐÃ ĐẠT GIỚI HẠN ${modeLabel.toUpperCase()}!`;
          saveState();
          updateBadge();
          break;
        }
        await sleep(4000);
      }
    }
  } finally {
    await closeSearchTarget();
    if (isMobileMode) {
      await clearMobileEmulation();
    }
  }

  return { reachedLimit, aborted };
}

async function startFarmingLoop() {
  if (isRunning) return;
  isRunning = true;
  reportOpened = false;
  placeholderTabId = null;
  sessionStartTime = Date.now();
  currentSessionLogs = [];
  startPoints = 0;
  earnedPoints = 0;
  totalSearches = 0;
  statusMessage = "Đang khởi động phiên tìm kiếm...";
  saveState();
  updateBadge();

  let allReachedLimit = false;
  const startPointsRef = { initialized: false };

  try {
    if (currentMode === "pc") {
      const res = await runSearchPhase("PC", false, startPointsRef);
      allReachedLimit = res.reachedLimit;
    } else if (currentMode === "mobile") {
      const res = await runSearchPhase("Mobile", true, startPointsRef);
      allReachedLimit = res.reachedLimit;
    } else {
      const pcRes = await runSearchPhase("PC", false, startPointsRef);
      if (isRunning && !pcRes.aborted) {
        statusMessage = "Đã xong PC! Chuẩn bị chuyển sang Mobile...";
        saveState();
        await sleep(3000);
        if (isRunning) {
          const mobileRes = await runSearchPhase("Mobile", true, startPointsRef);
          allReachedLimit = pcRes.reachedLimit && mobileRes.reachedLimit;
        }
      }
    }

    if (allReachedLimit && isRunning) {
      statusMessage = `🎉 ĐÃ ĐẠT GIỚI HẠN ĐIỂM HÔM NAY! (+${earnedPoints} điểm)`;
    }
  } catch (err) {
    console.error("Farming error:", err);
    statusMessage = "Có lỗi xảy ra: " + (err.message || err);
  } finally {
    isRunning = false;
    await clearMobileEmulation();
    saveState();
    updateBadge();

    if (totalSearches > 0) {
      await finishAndOpenReport(allReachedLimit);
    } else {
      await closeSearchTarget();
    }
  }
}

async function stopFarming() {
  if (!isRunning && totalSearches === 0) return;
  isRunning = false;
  statusMessage = "Đã dừng bởi người dùng.";
  await clearMobileEmulation();
  saveState();
  updateBadge();

  if (totalSearches > 0) {
    await finishAndOpenReport(false);
  } else {
    await closeSearchTarget();
  }
}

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
    if (typeof message.delaySeconds === "number") {
      delaySeconds = message.delaySeconds;
    }
    if (["both", "mobile", "pc"].includes(message.mode)) {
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
