document.addEventListener("DOMContentLoaded", () => {
  // Tabs elements
  const tabDashboard = document.getElementById("tabDashboard");
  const tabHistory = document.getElementById("tabHistory");
  const viewDashboard = document.getElementById("viewDashboard");
  const viewHistory = document.getElementById("viewHistory");

  // Dashboard elements
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const currentPointsEl = document.getElementById("currentPoints");
  const earnedPointsEl = document.getElementById("earnedPoints");
  const totalSearchesEl = document.getElementById("totalSearches");
  const delayInput = document.getElementById("delayInput");
  const startBtn = document.getElementById("startBtn");
  const stopBtn = document.getElementById("stopBtn");
  const openReportBtn = document.getElementById("openReportBtn");
  const modeButtons = document.querySelectorAll(".mode-btn");

  let selectedMode = "both";

  // History elements
  const summaryDate = document.getElementById("summaryDate");
  const summaryEarned = document.getElementById("summaryEarned");
  const summarySearches = document.getElementById("summarySearches");
  const logsList = document.getElementById("logsList");
  const clearLogsBtn = document.getElementById("clearLogsBtn");
  const openReportBtn2 = document.getElementById("openReportBtn2");

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function applySelectedMode(mode) {
    if (!["both", "mobile", "pc"].includes(mode)) return;
    selectedMode = mode;
    modeButtons.forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-mode") === selectedMode);
    });
  }

  modeButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      applySelectedMode(btn.getAttribute("data-mode"));
      chrome.storage.local.set({ selectedMode });
    });
  });

  chrome.storage.local.get(["selectedMode"], (data) => {
    if (data.selectedMode) {
      applySelectedMode(data.selectedMode);
    }
  });

  // Mở trang báo cáo HTML trực tiếp trên tab mới
  function openReportPage() {
    chrome.tabs.create({
      url: chrome.runtime.getURL("report.html"),
      active: true
    });
  }

  if (openReportBtn) {
    openReportBtn.onclick = (e) => {
      e.preventDefault();
      openReportPage();
    };
  }

  if (openReportBtn2) {
    openReportBtn2.onclick = (e) => {
      e.preventDefault();
      openReportPage();
    };
  }

  // Tab switching
  tabDashboard.addEventListener("click", () => {
    tabDashboard.classList.add("active");
    tabHistory.classList.remove("active");
    viewDashboard.classList.add("active");
    viewHistory.classList.remove("active");
  });

  tabHistory.addEventListener("click", () => {
    tabHistory.classList.add("active");
    tabDashboard.classList.remove("active");
    viewHistory.classList.add("active");
    viewDashboard.classList.remove("active");
    loadHistory();
  });

  function renderState(state) {
    if (!state) return;

    if (state.currentPoints > 0) {
      currentPointsEl.innerText = state.currentPoints.toLocaleString();
    } else {
      currentPointsEl.innerText = "-";
    }

    earnedPointsEl.innerText = state.earnedPoints > 0 ? `+${state.earnedPoints}` : "+0";
    totalSearchesEl.innerText = state.totalSearches || 0;
    statusText.innerText = state.statusMessage || "Sẵn sàng";

    if (state.isRunning) {
      statusDot.className = "status-dot active";
      startBtn.disabled = true;
      stopBtn.disabled = false;
      delayInput.disabled = true;
      modeButtons.forEach((b) => (b.disabled = true));
      if (state.currentMode) applySelectedMode(state.currentMode);
    } else {
      delayInput.disabled = false;
      startBtn.disabled = false;
      stopBtn.disabled = true;
      modeButtons.forEach((b) => (b.disabled = false));

      if (state.statusMessage && state.statusMessage.includes("GIỚI HẠN")) {
        statusDot.className = "status-dot active";
      } else if (state.statusMessage && (state.statusMessage.includes("Lỗi") || state.statusMessage.includes("Không đọc được"))) {
        statusDot.className = "status-dot error";
      } else {
        statusDot.className = "status-dot";
      }
    }
  }

  function fetchState() {
    chrome.runtime.sendMessage({ action: "GET_STATE" }, (response) => {
      if (chrome.runtime.lastError) return;
      if (response) {
        renderState(response);
      }
    });

    if (viewHistory.classList.contains("active")) {
      loadHistory();
    }
  }

  function loadHistory() {
    chrome.storage.local.get(["farmingLogs", "dailySummary"], (data) => {
      const todayStr = new Date().toLocaleDateString('vi-VN');
      summaryDate.innerText = todayStr;

      const summary = data.dailySummary || {};
      const todayData = summary[todayStr] || { earned: 0, searches: 0 };
      summaryEarned.innerText = `+${todayData.earned}`;
      summarySearches.innerText = todayData.searches;

      const logs = data.farmingLogs || [];
      if (logs.length === 0) {
        logsList.innerHTML = `<div class="empty-logs">Chưa có lịch sử tìm kiếm nào được lưu.</div>`;
        return;
      }

      let html = "";
      for (const log of logs) {
        let badgeClass = "success";
        let badgeText = `+${log.diff} điểm`;

        if (log.status === "limit") {
          badgeClass = "limit";
          badgeText = "Đạt giới hạn";
        } else if (log.status === "no_increase" || log.diff === 0) {
          badgeClass = "no_increase";
          badgeText = "Chưa tăng";
        }

        const modeBadge = log.mode
          ? `<span class="log-mode-badge">${escapeHtml(log.mode)}</span>`
          : "";
        const safeQuery = escapeHtml(log.query);

        html += `
          <div class="log-item">
            <div class="log-item-top">
              <span class="log-time">${modeBadge}${escapeHtml(log.time)} - ${escapeHtml(log.date)}</span>
              <span class="log-badge ${badgeClass}">${badgeText}</span>
            </div>
            <div class="log-query" title="${safeQuery}">🔍 ${safeQuery}</div>
            <div class="log-points">Điểm: ${log.before.toLocaleString()} ➔ ${log.after.toLocaleString()}</div>
          </div>
        `;
      }
      logsList.innerHTML = html;
    });
  }

  // Load delay setting đã lưu
  chrome.storage.local.get(["delaySeconds"], (data) => {
    if (data.delaySeconds) {
      delayInput.value = data.delaySeconds;
    }
  });

  // Bấm Bắt đầu
  startBtn.addEventListener("click", () => {
    let delay = parseFloat(delayInput.value) || 5;
    if (delay < 2) delay = 2;
    if (delay > 30) delay = 30;
    delayInput.value = delay;

    chrome.storage.local.set({ delaySeconds: delay });

    startBtn.disabled = true;
    stopBtn.disabled = false;
    statusText.innerText = "Đang khởi động...";
    statusDot.className = "status-dot active";

    chrome.runtime.sendMessage({ action: "START", delaySeconds: delay, mode: selectedMode }, () => {
      fetchState();
    });
  });

  // Bấm Dừng
  stopBtn.addEventListener("click", () => {
    stopBtn.disabled = true;
    chrome.runtime.sendMessage({ action: "STOP" }, () => {
      fetchState();
    });
  });

  // Xóa toàn bộ lịch sử
  clearLogsBtn.addEventListener("click", () => {
    if (confirm("Bạn có chắc chắn muốn xóa toàn bộ lịch sử tìm kiếm đã lưu?")) {
      chrome.runtime.sendMessage({ action: "CLEAR_LOGS" }, () => {
        loadHistory();
      });
    }
  });

  fetchState();
  const pollInterval = setInterval(fetchState, 800);

  window.addEventListener("unload", () => {
    clearInterval(pollInterval);
  });
});
