(() => {
  const THEME_KEY = "vpn_dashboard_theme";

  const el = {
    subtitle: document.getElementById("subtitle"),
    monthSelect: document.getElementById("monthSelect"),
    refreshBtn: document.getElementById("refreshBtn"),
    themeBtn: document.getElementById("themeBtn"),
    themeLabel: document.getElementById("themeLabel"),
    errorBanner: document.getElementById("errorBanner"),
    overallStatusBadge: document.getElementById("overallStatusBadge"),
    overallStatusText: document.getElementById("overallStatusText"),
    totalGib: document.getElementById("totalGib"),
    totalQuotaText: document.getElementById("totalQuotaText"),
    totalBarTrack: document.getElementById("totalBarTrack"),
    nodeLegends: document.getElementById("nodeLegends"),
    totalRemaining: document.getElementById("totalRemaining"),
    nodeCards: document.getElementById("nodeCards"),
    daysElapsed: document.getElementById("daysElapsed"),
    daysTotal: document.getElementById("daysTotal"),
    cycleBar: document.getElementById("cycleBar"),
    dailyAvg: document.getElementById("dailyAvg"),
    projectedTotal: document.getElementById("projectedTotal"),
    projectedHint: document.getElementById("projectedHint"),
    lastSnapshot: document.getElementById("lastSnapshot"),
  };

  let state = {
    months: [],
    currentMonth: "",
  };

  function applyTheme(theme) {
    const target = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", target);
    el.themeLabel.textContent = target === "light" ? "深色" : "浅色";
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", target === "light" ? "#f4f6f9" : "#0b0d10");
    }
    try {
      localStorage.setItem(THEME_KEY, target);
    } catch (_) {
      // Ignore storage errors in restricted browsing contexts.
    }
  }

  function initTheme() {
    let saved = "dark";
    try {
      saved = localStorage.getItem(THEME_KEY) || "dark";
    } catch (_) {
      saved = "dark";
    }
    applyTheme(saved);
  }

  function getStatusMeta(pct) {
    if (pct >= 100) {
      return { cls: "status-crit", overall: "已触停服红线", node: "已超限" };
    }
    if (pct >= 90) {
      return { cls: "status-high", overall: "接近上限", node: "即将停服" };
    }
    if (pct >= 70) {
      return { cls: "status-warn", overall: "注意用量", node: "注意用量" };
    }
    return { cls: "status-ok", overall: "余量充足", node: "正常" };
  }

  function formatLocalTime(isoStr) {
    if (!isoStr) return "--";
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    const pad = (n) => String(n).padStart(2, "0");
    return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())} ${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
  }

  function showError(msg) {
    if (!msg) {
      el.errorBanner.textContent = "";
      el.errorBanner.classList.add("hidden");
      return;
    }
    el.errorBanner.textContent = msg;
    el.errorBanner.classList.remove("hidden");
  }

  async function fetchJson(path, cacheBust) {
    const url = cacheBust ? `${path}?t=${Date.now()}` : path;
    const resp = await fetch(url, { cache: "no-store" });
    if (!resp.ok) {
      throw new Error(`请求 ${path} 失败（HTTP ${resp.status}）`);
    }
    return resp.json();
  }

  function renderSnapshot(data) {
    const nodes = Array.isArray(data.nodes) ? data.nodes : [];
    const totalGib = Number(data.total_gib || 0);
    const totalLimit = Number(data.total_limit_gib || 100);
    const daysInMonth = Math.max(1, Number(data.days_in_month || 30));
    const daysElapsed = Math.max(0, Number(data.days_elapsed || 0));

    el.subtitle.textContent = `${data.month} 月周期 · 已采集 ${data.snapshot_count || 0} 次快照 · ${data.source || "官方出站计量"}`;

    // Determine overall health from the highest individual node percentage.
    let maxNodePct = 0;
    nodes.forEach((node) => {
      const lim = Math.max(1, Number(node.limit_gib || 50));
      const pct = (Number(node.gib || 0) / lim) * 100;
      if (pct > maxNodePct) maxNodePct = pct;
    });
    const overallMeta = getStatusMeta(maxNodePct);
    el.overallStatusBadge.className = `status-pill ${overallMeta.cls}`;
    el.overallStatusText.textContent = overallMeta.overall;

    el.totalGib.textContent = totalGib.toFixed(2);
    el.totalQuotaText.textContent = `/ ${totalLimit} GiB 总配额`;

    // Stacked segmented progress bar against total quota.
    el.totalBarTrack.innerHTML = "";
    const totalPctRaw = totalLimit > 0 ? (totalGib / totalLimit) * 100 : 0;
    const totalPctClamped = Math.min(100, Math.max(0, totalPctRaw));
    el.totalBarTrack.setAttribute("aria-valuenow", totalPctClamped.toFixed(1));

    nodes.forEach((node) => {
      const gib = Number(node.gib || 0);
      if (gib <= 0) return;
      const segPct = Math.min(100, (gib / totalLimit) * 100);
      const seg = document.createElement("div");
      seg.className = "progress-seg";
      seg.style.width = `${Math.max(segPct, 0.8)}%`;
      seg.style.background = node.color || "#38bdf8";
      seg.title = `${node.label}: ${gib.toFixed(2)} GiB`;
      el.totalBarTrack.appendChild(seg);
    });

    // Legends.
    el.nodeLegends.innerHTML = "";
    nodes.forEach((node) => {
      const item = document.createElement("div");
      item.className = "legend-item";
      const dot = document.createElement("span");
      dot.className = "legend-dot";
      dot.style.background = node.color || "#38bdf8";
      const text = document.createElement("span");
      text.innerHTML = `${node.label} <span class="mono">${Number(node.gib || 0).toFixed(2)} GiB</span>`;
      item.appendChild(dot);
      item.appendChild(text);
      el.nodeLegends.appendChild(item);
    });

    const remTotal = Math.max(0, totalLimit - totalGib);
    const remPct = Math.max(0, 100 - totalPctRaw);
    el.totalRemaining.textContent = `总配额余量 ${remTotal.toFixed(2)} GiB (${remPct.toFixed(1)}%)`;

    // Per-node 50 GiB redline cards.
    el.nodeCards.innerHTML = "";
    nodes.forEach((node) => {
      const gib = Number(node.gib || 0);
      const lim = Math.max(1, Number(node.limit_gib || 50));
      const pct = (gib / lim) * 100;
      const clamped = Math.min(100, Math.max(0, pct));
      const rem = Math.max(0, lim - gib);
      const meta = getStatusMeta(pct);

      const card = document.createElement("div");
      card.className = "subcard";
      card.innerHTML = `
        <div class="subcard-top">
          <div class="node-title-wrap">
            <span class="legend-dot" style="background:${node.color || "#38bdf8"}"></span>
            <span class="node-name">${node.label}</span>
            <span class="node-region mono">${node.region || ""}</span>
          </div>
          <span class="status-pill ${meta.cls}">
            <span class="dot"></span>
            <span>${meta.node}</span>
          </span>
        </div>
        <div class="subcard-value mono">
          ${gib.toFixed(2)} <span class="subcard-muted">/ ${lim} GiB</span>
        </div>
        <div class="mini-track">
          <div class="mini-fill" style="width:${clamped.toFixed(2)}%;background:${pct >= 90 ? "var(--accent-red)" : (node.color || "#38bdf8")}"></div>
        </div>
        <div class="subcard-hint">剩余 ${rem.toFixed(2)} GiB（已用 ${pct.toFixed(1)}%）</div>
      `;
      el.nodeCards.appendChild(card);
    });

    // Cycle & rate metrics.
    el.daysElapsed.textContent = String(daysElapsed);
    el.daysTotal.textContent = String(daysInMonth);
    const cyclePct = Math.min(100, (daysElapsed / daysInMonth) * 100);
    el.cycleBar.style.width = `${cyclePct.toFixed(1)}%`;

    const divisor = Math.max(1, daysElapsed);
    const dailyAvg = totalGib / divisor;
    const projected = dailyAvg * daysInMonth;
    el.dailyAvg.textContent = dailyAvg.toFixed(2);
    el.projectedTotal.textContent = projected.toFixed(1);
    el.projectedHint.textContent =
      daysElapsed >= daysInMonth ? "本周期已结束" : "按当前日均速率推算";

    el.lastSnapshot.textContent = `最后快照：${formatLocalTime(data.updated_at)}`;
  }

  async function loadMonth(month, cacheBust) {
    showError("");
    const data = await fetchJson(`data/${month}.json`, cacheBust);
    state.currentMonth = month;
    renderSnapshot(data);
  }

  async function init(cacheBust = false) {
    el.refreshBtn.classList.add("is-loading");
    try {
      const index = await fetchJson("data/index.json", cacheBust);
      const months = Array.isArray(index.months) ? index.months : [];
      if (months.length === 0) {
        throw new Error("未找到任何月份流量快照数据。");
      }
      state.months = months;
      const targetMonth =
        state.currentMonth && months.includes(state.currentMonth)
          ? state.currentMonth
          : index.latest_month || months[0];

      el.monthSelect.innerHTML = "";
      months.forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        if (m === targetMonth) opt.selected = true;
        el.monthSelect.appendChild(opt);
      });

      await loadMonth(targetMonth, cacheBust);
    } catch (err) {
      showError(err.message || "加载数据失败，请稍后重试。");
      el.subtitle.textContent = "数据加载异常";
    } finally {
      el.refreshBtn.classList.remove("is-loading");
    }
  }

  el.monthSelect.addEventListener("change", (e) => {
    const m = e.target.value;
    if (m) {
      loadMonth(m, true).catch((err) => {
        showError(err.message || "切换月份失败");
      });
    }
  });

  el.refreshBtn.addEventListener("click", () => {
    init(true);
  });

  el.themeBtn.addEventListener("click", () => {
    const curr = document.documentElement.getAttribute("data-theme");
    applyTheme(curr === "light" ? "dark" : "light");
  });

  initTheme();
  init(false);
})();
