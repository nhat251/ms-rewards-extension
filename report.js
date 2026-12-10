document.addEventListener("DOMContentLoaded", () => {
  const reportTime = document.getElementById("reportTime");
  const bannerTitle = document.getElementById("bannerTitle");
  const bannerDesc = document.getElementById("bannerDesc");
  const metricEarned = document.getElementById("metricEarned");
  const metricRange = document.getElementById("metricRange");
  const metricSearches = document.getElementById("metricSearches");
  const metricSearchesSub = document.getElementById("metricSearchesSub");
  const metricDuration = document.getElementById("metricDuration");
  const tableBody = document.getElementById("tableBody");
  const tableCount = document.getElementById("tableCount");
  const printBtn = document.getElementById("printBtn");
  const closeBtn = document.getElementById("closeBtn");

  printBtn.addEventListener("click", () => window.print());
  closeBtn.addEventListener("click", () => window.close());

  chrome.storage.local.get(["lastSessionReport", "farmingLogs", "dailySummary"], (data) => {
    const report = data.lastSessionReport;
    const logs = data.farmingLogs || [];

    if (!report && logs.length === 0) {
      tableBody.innerHTML = `<tr><td colspan="5" class="empty-cell">Chưa có dữ liệu phiên nào được ghi nhận.</td></tr>`;
      return;
    }

    // Lấy thông số từ report hoặc fallback
    const finishTime = report ? report.endTime : new Date().toLocaleTimeString('vi-VN');
    const finishDate = report ? report.endDate : new Date().toLocaleDateString('vi-VN');
    const earned = report ? report.earnedPoints : (logs.reduce((acc, l) => acc + (l.diff || 0), 0));
    const startPts = report ? report.startPoints : (logs[logs.length - 1]?.before || 0);
    const endPts = report ? report.endPoints : (logs[0]?.after || startPts + earned);
    const searches = report ? report.totalSearches : logs.length;
    const duration = report && report.durationSeconds ? formatDuration(report.durationSeconds) : "Vài phút";
    const isLimit = report ? report.isLimit : true;

    reportTime.innerText = `${finishTime} - ${finishDate}`;
    metricEarned.innerText = `+${earned}`;
    metricRange.innerText = `${startPts.toLocaleString()} ➔ ${endPts.toLocaleString()}`;
    metricSearches.innerText = searches;
    metricSearchesSub.innerText = `${searches} lượt tìm kiếm`;
    metricDuration.innerText = duration;

    if (isLimit) {
      bannerTitle.innerText = "🎉 ĐÃ ĐẠT GIỚI HẠN ĐIỂM HÔM NAY!";
      bannerDesc.innerText = `Hệ thống đã cày tối đa điểm cho phép của ngày hôm nay (+${earned} điểm). Máy chủ Microsoft sẽ reset vào ngày mai.`;
    } else {
      bannerTitle.innerText = "Phiên tìm kiếm hoàn tất!";
      bannerDesc.innerText = `Bạn đã kiếm thêm được +${earned} điểm Microsoft Rewards trong phiên này.`;
    }

    // Hiển thị danh sách bảng
    const sessionLogs = (report && report.logs && report.logs.length > 0) ? report.logs : logs;
    tableCount.innerText = `${sessionLogs.length} lượt tìm kiếm`;

    if (sessionLogs.length === 0) {
      tableBody.innerHTML = `<tr><td colspan="5" class="empty-cell">Không có bản ghi chi tiết nào.</td></tr>`;
      return;
    }

    let rowsHtml = "";
    const escapeHtml = (str) =>
      String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

    sessionLogs.forEach((log, index) => {
      let badgeHtml = "";
      if (log.status === "limit") {
        badgeHtml = `<span class="badge badge-danger">Đạt giới hạn</span>`;
      } else if (log.status === "no_increase" || log.diff === 0) {
        badgeHtml = `<span class="badge badge-warning">Chưa tăng</span>`;
      } else {
        badgeHtml = `<span class="badge badge-success">+${log.diff} điểm</span>`;
      }

      const modeTag = log.mode ? `<span class="badge badge-mode">${escapeHtml(log.mode)}</span> ` : "";

      rowsHtml += `
        <tr>
          <td style="color: #6c7086;">${index + 1}</td>
          <td style="color: #a6adc8; font-size: 12px;">${escapeHtml(log.time)}</td>
          <td>${modeTag}<span class="query-text">🔍 ${escapeHtml(log.query)}</span></td>
          <td><span class="points-change">${log.before.toLocaleString()} ➔ ${log.after.toLocaleString()}</span></td>
          <td style="text-align: right;">${badgeHtml}</td>
        </tr>
      `;
    });

    tableBody.innerHTML = rowsHtml;
  });

  function formatDuration(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    if (m === 0) return `${s}s`;
    return `${m}m ${s < 10 ? '0' : ''}${s}s`;
  }
});
