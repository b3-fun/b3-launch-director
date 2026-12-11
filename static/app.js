/* B3IQ Launch Director — Studio Workbench Client */
(() => {
  "use strict";

  const state = {
    kits: [],
    activeKit: null,
    activeReel: "video",
    eventSource: null,
    pollTimer: null,
    filterQuery: "",
    stageStates: {
      scrape: "idle",
      hn_recon: "idle",
      render_media: "idle",
      synthesize: "idle",
    },
  };

  // ── DOM References ────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);

  const sidebar = $("sidebar");
  const sidebarBackdrop = $("sidebar-backdrop");
  const openSidebarBtn = $("open-sidebar-btn");
  const closeSidebarBtn = $("close-sidebar-btn");
  const newKitBtn = $("new-kit-btn");
  const historySearch = $("history-search");
  const historyList = $("history-list");
  const historyCount = $("history-count");
  const healthDot = $("health-dot");
  const healthLabel = $("health-label");
  const runtimeMeta = $("runtime-meta");

  const activeEyebrow = $("active-eyebrow");
  const activeTitle = $("active-title");
  const activeStatus = $("active-status");
  const exportMdBtn = $("export-md-btn");
  const exportZipBtn = $("export-zip-btn");
  const toggleTraceBtn = $("toggle-trace-btn");
  const traceCount = $("trace-count");
  const themeToggle = $("theme-toggle");

  const launcherSection = $("launcher-section");
  const collapseLauncherBtn = $("collapse-launcher-btn");
  const launchForm = $("launch-form");
  const inputUrl = $("input-url");
  const inputName = $("input-name");
  const inputAudience = $("input-audience");
  const inputGoal = $("input-goal");
  const inputRecordVideo = $("input-record-video");
  const submitBtn = $("submit-btn");
  const formError = $("form-error");

  const bannerStack = $("banner-stack");
  const timelineSection = $("timeline-section");
  const timelineStatusLine = $("timeline-status-line");
  const timelinePct = $("timeline-pct");
  const progressBar = $("progress-bar");
  const progressFill = $("progress-fill");
  const liveLog = $("live-log");

  const traceDrawer = $("trace-drawer");
  const traceList = $("trace-list");
  const closeTraceBtn = $("close-trace-btn");

  const studioResults = $("studio-results");
  const briefUrl = $("brief-url");
  const briefHygiene = $("brief-hygiene");
  const briefDuration = $("brief-duration");
  const briefSummary = $("brief-summary");
  const briefAngle = $("brief-angle");
  const kpiHn = $("kpi-hn");
  const kpiShowhn = $("kpi-showhn");
  const kpiXposts = $("kpi-xposts");
  const kpiChecklist = $("kpi-checklist");

  const reelSwitcher = $("reel-switcher");
  const reelStage = $("reel-stage");
  const reelFooter = $("reel-footer");

  const showhnTitleMeter = $("showhn-title-meter");
  const showhnTitleText = $("showhn-title-text");
  const showhnBodyText = $("showhn-body-text");
  const showhnTipsList = $("showhn-tips-list");

  const xthreadMeta = $("xthread-meta");
  const xthreadFullSource = $("xthread-full-source");
  const xthreadList = $("xthread-list");

  const phTaglineMeter = $("ph-tagline-meter");
  const phTaglineText = $("ph-tagline-text");
  const phCommentText = $("ph-comment-text");
  const linkedinText = $("linkedin-text");
  const changelogText = $("changelog-text");

  const matrixTbody = $("matrix-tbody");
  const hnRawCount = $("hn-raw-count");
  const hnRawList = $("hn-raw-list");

  const checklistProgressLabel = $("checklist-progress-label");
  const checklistItems = $("checklist-items");
  const auditDl = $("audit-dl");

  // ── Theme Toggle (B3IQ Light Zinc default + Dark Zinc toggle) ─────────────
  const colorMeta = document.querySelector('meta[name="color-scheme"]');

  function applyTheme(mode) {
    const normalized = mode === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = normalized;
    if (colorMeta) colorMeta.setAttribute("content", normalized);
  }

  applyTheme(document.documentElement.dataset.theme || "light");

  function applyThemeToggle() {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const target = current === "dark" ? "light" : "dark";
    applyTheme(target);
    try {
      localStorage.setItem("color-scheme", target);
    } catch {
      // Storage unavailable (private browsing)
    }
  }

  themeToggle.addEventListener("click", applyThemeToggle);
  window.addEventListener("storage", (event) => {
    if (event.key === "color-scheme" && (event.newValue === "light" || event.newValue === "dark")) {
      applyTheme(event.newValue);
    }
  });

  // ── Accessible Tabs with Arrow Keys + Find-in-Page (`beforematch`) ────────
  const tabsRoot = $("copy-tabs");
  const tabButtons = Array.from(tabsRoot.querySelectorAll('[role="tab"]'));
  const tabPanels = Array.from(tabsRoot.querySelectorAll('[role="tabpanel"]'));

  function selectTab(targetTab, { focus = false } = {}) {
    for (const tab of tabButtons) {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      const panel = $(tab.dataset.panel);
      if (panel) {
        if (selected) {
          panel.removeAttribute("hidden");
        } else {
          panel.setAttribute("hidden", "until-found");
        }
      }
    }
    if (focus) {
      targetTab.focus();
    }
    targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  for (const tab of tabButtons) {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (event) => {
      const idx = tabButtons.indexOf(tab);
      let nextIdx = idx;
      if (event.key === "ArrowRight") nextIdx = (idx + 1) % tabButtons.length;
      else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
      else if (event.key === "Home") nextIdx = 0;
      else if (event.key === "End") nextIdx = tabButtons.length - 1;
      else return;
      event.preventDefault();
      selectTab(tabButtons[nextIdx], { focus: true });
    });
  }

  for (const panel of tabPanels) {
    panel.addEventListener("beforematch", () => {
      const owner = tabButtons.find((t) => t.dataset.panel === panel.id);
      if (owner) selectTab(owner);
    });
  }

  // ── Copy Buttons (Invoker Commands + Fallback + VoiceOver Live Region) ────
  const copyTimers = new WeakMap();
  let lastAnnouncedCopy = "";

  function legacyCopy(text) {
    const prevFocus = document.activeElement;
    const area = Object.assign(document.createElement("textarea"), { value: text });
    area.setAttribute("readonly", "");
    area.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
    document.body.append(area);
    area.select();
    try {
      return document.execCommand("copy");
    } finally {
      area.remove();
      prevFocus?.focus?.({ preventScroll: true });
    }
  }

  function reportCopy(button, ok) {
    const tip = button.nextElementSibling;
    clearTimeout(copyTimers.get(button));
    button.removeAttribute("data-copied");
    button.removeAttribute("data-failed");
    let message = ok ? "Copied" : "Copy failed";
    if (message === lastAnnouncedCopy) message += "\u00A0";
    lastAnnouncedCopy = message;
    if (tip) tip.textContent = "";
    void button.offsetWidth;
    button.setAttribute(ok ? "data-copied" : "data-failed", "");
    requestAnimationFrame(() => {
      if (tip) tip.textContent = message;
    });
    copyTimers.set(
      button,
      setTimeout(() => {
        button.removeAttribute("data-copied");
        button.removeAttribute("data-failed");
        if (tip) tip.textContent = "";
      }, 2000)
    );
  }

  async function runCopy(button, target) {
    if (!target) return;
    const text = target.matches("input, textarea")
      ? target.value
      : (target.textContent || "").trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      reportCopy(button, true);
    } catch {
      reportCopy(button, legacyCopy(text));
    }
  }

  document.addEventListener(
    "command",
    (event) => {
      if (event.command === "--copy") {
        runCopy(event.source, event.target);
      }
    },
    true
  );

  if (!("CommandEvent" in window)) {
    document.addEventListener("click", (event) => {
      if (event.defaultPrevented) return;
      const btn = event.target.closest('button[command="--copy"]');
      if (!btn) return;
      const target = document.getElementById(btn.getAttribute("commandfor") || "");
      if (target) runCopy(btn, target);
    });
  }

  // ── Utilities ─────────────────────────────────────────────────────────────
  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatHost(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, "");
    } catch {
      return String(url || "");
    }
  }

  function formatDuration(ms) {
    if (typeof ms !== "number" || Number.isNaN(ms)) return "—";
    if (ms < 1000) return `${Math.round(ms)} ms`;
    return `${(ms / 1000).toFixed(1)} s`;
  }

  function formatBytes(bytes) {
    if (typeof bytes !== "number" || bytes <= 0) return "";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function formatRelTime(iso) {
    if (!iso) return "";
    const diffSec = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 1000));
    if (diffSec < 60) return "just now";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return new Date(iso).toLocaleDateString();
  }

  function closeSidebarMobile() {
    sidebar.classList.remove("open");
    sidebarBackdrop.hidden = true;
  }

  openSidebarBtn.addEventListener("click", () => {
    sidebar.classList.add("open");
    sidebarBackdrop.hidden = false;
  });
  closeSidebarBtn.addEventListener("click", closeSidebarMobile);
  sidebarBackdrop.addEventListener("click", closeSidebarMobile);

  // ── Health & History Sidebar ──────────────────────────────────────────────
  async function loadHealth() {
    try {
      const res = await fetch("./healthz");
      const data = await res.json();
      healthDot.dataset.state = data.ok ? "ok" : "error";
      healthLabel.textContent = data.demo_mode ? "Demo mode (offline)" : "B3IQ gateway ready";
      runtimeMeta.textContent = `${data.model || "b3os/default"} · SQLite ${data.db || "ok"}`;
    } catch {
      healthDot.dataset.state = "error";
      healthLabel.textContent = "Service unreachable";
    }
  }

  async function loadHistory() {
    const qs = state.filterQuery ? `?q=${encodeURIComponent(state.filterQuery)}` : "";
    try {
      const res = await fetch(`./api/kits${qs}`);
      if (!res.ok) return;
      const data = await res.json();
      state.kits = data.items || [];
      renderHistory();
    } catch {
      // Keep existing list on transient error
    }
  }

  function renderHistory() {
    historyCount.textContent = String(state.kits.length);
    if (!state.kits.length) {
      historyList.innerHTML = `<div class="history-empty">${
        state.filterQuery ? "No matching launch kits." : "No launch kits recorded yet."
      }</div>`;
      return;
    }

    const activeId = state.activeKit?.id;
    historyList.innerHTML = state.kits
      .map((item) => {
        const isActive = item.id === activeId;
        const host = formatHost(item.url);
        const rel = formatRelTime(item.created_at);
        const badge = item.hygiene_score != null ? ` · ${item.hygiene_score}` : "";
        return `
          <div class="history-item${isActive ? " active" : ""}" data-id="${escapeHtml(item.id)}">
            <button type="button" class="history-select" data-action="select" data-id="${escapeHtml(item.id)}">
              <span class="history-top">
                <span class="status-dot" data-state="${escapeHtml(item.status)}"></span>
                <span class="history-name">${escapeHtml(item.product_name)}</span>
              </span>
              <span class="history-sub">${escapeHtml(host)} · ${escapeHtml(rel)}${escapeHtml(badge)}</span>
            </button>
            <button type="button" class="history-del" data-action="delete" data-id="${escapeHtml(item.id)}" aria-label="Delete ${escapeHtml(item.product_name)}" title="Delete kit">
              <svg width="13" height="13" viewBox="0 0 14 14" fill="none" aria-hidden="true">
                <path d="M3 4h8M5.5 4V2.8h3V4M4.3 4l.5 7.5h4.4L9.7 4" stroke="currentColor" stroke-width="1.3" stroke-linecap="square"/>
              </svg>
            </button>
          </div>
        `;
      })
      .join("");
  }

  historyList.addEventListener("click", async (event) => {
    const btn = event.target.closest("button[data-action]");
    if (!btn) return;
    const id = btn.dataset.id;
    if (btn.dataset.action === "select") {
      closeSidebarMobile();
      await openKit(id);
    } else if (btn.dataset.action === "delete") {
      await deleteKit(id);
    }
  });

  let searchDebounce = null;
  historySearch.addEventListener("input", () => {
    state.filterQuery = historySearch.value.trim();
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(loadHistory, 160);
  });

  async function deleteKit(kitId) {
    try {
      const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}`, { method: "DELETE" });
      if (!res.ok) return;
      if (state.activeKit?.id === kitId) {
        stopStream();
        state.activeKit = null;
        showNewKitLauncher();
      }
      await loadHistory();
    } catch {
      // Ignore network error
    }
  }

  // ── Launcher Form & Presets ───────────────────────────────────────────────
  function showNewKitLauncher() {
    stopStream();
    launcherSection.hidden = false;
    collapseLauncherBtn.hidden = !state.activeKit;
    if (!state.activeKit) {
      activeEyebrow.textContent = "BROADCAST WORKBENCH";
      activeTitle.textContent = "URL to Launch Kit";
      activeStatus.hidden = true;
      exportMdBtn.hidden = true;
      exportZipBtn.hidden = true;
      toggleTraceBtn.hidden = true;
      traceDrawer.hidden = true;
      timelineSection.hidden = true;
      studioResults.hidden = true;
      bannerStack.innerHTML = "";
    }
    inputUrl.focus();
  }

  newKitBtn.addEventListener("click", () => {
    closeSidebarMobile();
    state.activeKit = null;
    renderHistory();
    showNewKitLauncher();
  });

  collapseLauncherBtn.addEventListener("click", () => {
    launcherSection.hidden = true;
  });

  for (const chip of document.querySelectorAll(".preset-chip")) {
    chip.addEventListener("click", () => {
      inputUrl.value = chip.dataset.url || "";
      inputName.value = chip.dataset.name || "";
      inputAudience.value = chip.dataset.audience || "";
      inputGoal.value = chip.dataset.goal || "";
      formError.textContent = "";
      inputUrl.focus();
    });
  }

  launchForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    formError.textContent = "";
    const urlVal = inputUrl.value.trim();
    if (!urlVal) {
      formError.textContent = "Enter a product URL or GitHub repository URL.";
      inputUrl.focus();
      return;
    }

    submitBtn.disabled = true;
    submitBtn.querySelector(".btn-label").textContent = "Starting Director…";

    try {
      const res = await fetch("./api/kits", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: urlVal,
          product_name: inputName.value.trim() || null,
          audience: inputAudience.value.trim() || null,
          demo_goal: inputGoal.value.trim() || null,
          record_video: inputRecordVideo.checked,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        const msg =
          Array.isArray(data.detail)
            ? data.detail.map((d) => d.msg).join("; ")
            : data.detail || data.error?.message || `Request failed (HTTP ${res.status})`;
        formError.textContent = msg;
        return;
      }

      state.activeKit = data.kit;
      launcherSection.hidden = true;
      await loadHistory();
      renderKitWorkspace(data.kit, { resetTimeline: true });
      connectStream(data.id);
    } catch (err) {
      formError.textContent = `Could not start launch kit: ${err.message}`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.querySelector(".btn-label").textContent = "Build Launch Kit";
    }
  });

  // ── SSE Live Stream ───────────────────────────────────────────────────────
  function stopStream() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function resetTimeline() {
    state.stageStates = {
      scrape: "idle",
      hn_recon: "idle",
      render_media: "idle",
      synthesize: "idle",
    };
    liveLog.innerHTML = "";
    updateProgress(5, "Connecting to live director stream…");
    applyStageStyles();
  }

  function updateProgress(pct, message) {
    const safePct = Math.max(0, Math.min(100, Number(pct) || 0));
    timelinePct.textContent = `${safePct}%`;
    progressBar.setAttribute("aria-valuenow", String(safePct));
    progressFill.style.width = `${safePct}%`;
    if (message) timelineStatusLine.textContent = message;
  }

  function applyStageStyles() {
    for (const node of document.querySelectorAll(".stage-node")) {
      const key = node.dataset.stage;
      node.dataset.state = state.stageStates[key] || "idle";
    }
  }

  function appendLog(stage, message) {
    const row = document.createElement("div");
    row.className = "log-row";
    row.innerHTML = `<span class="log-stage">[${escapeHtml(stage)}]</span><span>${escapeHtml(message)}</span>`;
    liveLog.append(row);
    liveLog.scrollTop = liveLog.scrollHeight;
  }

  function connectStream(kitId) {
    stopStream();
    timelineSection.hidden = false;
    const es = new EventSource(`./api/kits/${encodeURIComponent(kitId)}/stream`);
    state.eventSource = es;

    const handleEvent = (raw) => {
      let ev;
      try {
        ev = JSON.parse(raw.data);
      } catch {
        return;
      }
      const p = ev.payload || {};
      const stage = ev.stage || "director";
      if (p.progress_pct != null) {
        updateProgress(p.progress_pct, p.message || "");
      } else if (p.message) {
        timelineStatusLine.textContent = p.message;
      }
      if (p.message) {
        appendLog(stage, p.message);
      }

      if (ev.event_type === "stage.started" && stage in state.stageStates) {
        state.stageStates[stage] = "active";
        applyStageStyles();
      } else if (ev.event_type === "stage.completed" && stage in state.stageStates) {
        state.stageStates[stage] = "done";
        applyStageStyles();
      } else if (ev.event_type === "kit.completed") {
        for (const k of Object.keys(state.stageStates)) state.stageStates[k] = "done";
        applyStageStyles();
        updateProgress(100, p.message || "Launch kit ready");
        stopStream();
        openKit(kitId, { keepTimeline: true });
        loadHistory();
      } else if (ev.event_type === "kit.failed") {
        if (stage in state.stageStates) state.stageStates[stage] = "error";
        applyStageStyles();
        stopStream();
        openKit(kitId, { keepTimeline: true });
        loadHistory();
      }
    };

    for (const type of [
      "kit.queued",
      "stage.started",
      "stage.completed",
      "video.progress",
      "kit.completed",
      "kit.failed",
    ]) {
      es.addEventListener(type, handleEvent);
    }

    es.onerror = () => {
      // Browser auto-reconnects unless stream closed cleanly; polling fallback keeps progress live
      if (es.readyState === EventSource.CLOSED && state.activeKit && ["completed", "failed"].includes(state.activeKit.status)) {
        stopStream();
      }
    };

    // Lightweight polling fallback so live runs never stall behind buffering proxies
    state.pollTimer = setInterval(async () => {
      if (!state.activeKit || state.activeKit.id !== kitId) {
        stopStream();
        return;
      }
      try {
        const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}`, { cache: "no-store" });
        if (!res.ok) return;
        const fresh = await res.json();
        if (!state.activeKit || state.activeKit.id !== kitId) return;
        if (fresh.progress_pct != null) {
          updateProgress(fresh.progress_pct, timelineStatusLine.textContent);
        }
        if (fresh.status === "completed" || fresh.status === "failed") {
          for (const k of Object.keys(state.stageStates)) {
            if (fresh.status === "completed") state.stageStates[k] = "done";
          }
          applyStageStyles();
          stopStream();
          state.activeKit = fresh;
          renderKitWorkspace(fresh, { keepTimeline: true });
          await loadHistory();
        }
      } catch {
        // Ignore transient poll errors
      }
    }, 2500);
  }

  // ── Load & Render Full Kit ────────────────────────────────────────────────
  async function openKit(kitId, { keepTimeline = false } = {}) {
    try {
      const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}`);
      if (!res.ok) return;
      const kit = await res.json();
      state.activeKit = kit;
      launcherSection.hidden = true;
      renderHistory();
      renderKitWorkspace(kit, { keepTimeline });
      if (kit.status === "queued" || kit.status === "running") {
        connectStream(kit.id);
      } else {
        stopStream();
      }
    } catch {
      // Ignore transient error
    }
  }

  function renderBanners(kit) {
    const items = [];
    if (kit.demo_mode) {
      items.push({
        kind: "warning",
        title: "DEMO_MODE=1 active (offline preview)",
        detail: "Offline SVG/copy fixtures are shown. Disable DEMO_MODE against B3IQ to record real MP4/GIF renders and live HN queries.",
      });
    }
    if (kit.error) {
      items.push({
        kind: "error",
        title: kit.error.message || "Launch kit failed",
        detail: `${kit.error.stage || "director"} · ${kit.error.endpoint || ""} · ${kit.error.code || "error"}${
          kit.error.detail && kit.error.detail !== kit.error.message ? ` — ${kit.error.detail}` : ""
        }`,
      });
    }
    for (const w of kit.warnings || []) {
      items.push({
        kind: "warning",
        title: `Partial warning (${w.stage || "pipeline"})`,
        detail: w.message || w.detail || JSON.stringify(w),
      });
    }
    bannerStack.innerHTML = items
      .map(
        (b) => `
          <div class="banner ${escapeHtml(b.kind)}">
            <span class="banner-title">${escapeHtml(b.title)}</span>
            <span class="banner-detail">${escapeHtml(b.detail)}</span>
          </div>
        `
      )
      .join("");
  }

  function renderTrace(trace) {
    const rows = Array.isArray(trace) ? trace : [];
    traceCount.textContent = String(rows.length);
    toggleTraceBtn.hidden = rows.length === 0;
    traceList.innerHTML = rows
      .map(
        (entry) => `
          <div class="trace-row">
            <span class="trace-badge ${escapeHtml(entry.status || "ok")}">${escapeHtml(entry.stage || "step")}</span>
            <span><strong>${escapeHtml(entry.endpoint || "")}</strong> — ${escapeHtml(entry.detail || "")}</span>
            <span style="text-align:right">${escapeHtml(formatDuration(entry.duration_ms))}</span>
          </div>
        `
      )
      .join("");
  }

  toggleTraceBtn.addEventListener("click", () => {
    const open = traceDrawer.hidden;
    traceDrawer.hidden = !open;
    toggleTraceBtn.setAttribute("aria-expanded", String(open));
  });

  closeTraceBtn.addEventListener("click", () => {
    traceDrawer.hidden = true;
    toggleTraceBtn.setAttribute("aria-expanded", "false");
  });

  function renderKitWorkspace(kit, { resetTimeline: shouldReset = false, keepTimeline = false } = {}) {
    activeEyebrow.textContent = `LAUNCH KIT // ${kit.id}`;
    activeTitle.textContent = kit.product_name || formatHost(kit.url);
    activeStatus.hidden = false;
    activeStatus.dataset.state = kit.status;
    activeStatus.textContent = kit.status;

    const isDone = kit.status === "completed" && Boolean(kit.kit);
    exportMdBtn.hidden = !isDone;
    exportZipBtn.hidden = !isDone;
    if (isDone) {
      exportMdBtn.href = `./api/kits/${encodeURIComponent(kit.id)}/export.md`;
      exportZipBtn.href = `./api/kits/${encodeURIComponent(kit.id)}/export.zip`;
    }

    renderBanners(kit);
    renderTrace(kit.trace || []);

    if (shouldReset) {
      resetTimeline();
      timelineSection.hidden = false;
    } else if (kit.status === "queued" || kit.status === "running") {
      timelineSection.hidden = false;
      updateProgress(kit.progress_pct || 10, `Running stage: ${kit.stage}`);
    } else if (!keepTimeline) {
      timelineSection.hidden = true;
    }

    if (!isDone) {
      studioResults.hidden = true;
      return;
    }

    studioResults.hidden = false;
    const bundle = kit.kit;
    const hygiene = kit.hygiene || {};
    const hnStories = kit.hn?.stories || [];

    briefUrl.href = kit.final_url || kit.url;
    briefUrl.textContent = kit.final_url || kit.url;
    briefHygiene.textContent = `Hygiene ${hygiene.score ?? "—"}/100`;
    briefDuration.textContent = formatDuration(kit.duration_ms);
    briefSummary.textContent = bundle.product_summary || "";
    briefAngle.textContent = bundle.positioning_angle || "";

    const checklist = bundle.launch_checklist || [];
    const doneCount = checklist.filter((c) => c.done).length;
    kpiHn.textContent = String(hnStories.length);
    kpiShowhn.textContent = `${bundle.show_hn?.char_count ?? (bundle.show_hn?.title || "").length}/80`;
    kpiXposts.textContent = `${(bundle.x_thread || []).length} posts`;
    kpiChecklist.textContent = `${doneCount}/${checklist.length}`;

    // Select default reel asset sensibly
    const video = kit.media?.video || {};
    if (video.mp4_url || video.poster_url) {
      state.activeReel = "video";
    } else if (kit.media?.desktop_screenshot?.url) {
      state.activeReel = "desktop";
    } else {
      state.activeReel = "og";
    }
    renderReel();
    renderCopyStudio(kit);
  }

  // ── Media Reel Renderer ───────────────────────────────────────────────────
  function renderReel() {
    const kit = state.activeKit;
    if (!kit) return;

    for (const btn of reelSwitcher.querySelectorAll(".seg-btn")) {
      btn.setAttribute("aria-pressed", String(btn.dataset.reel === state.activeReel));
    }

    const media = kit.media || {};
    const video = media.video || {};
    const desktop = media.desktop_screenshot || {};
    const mobile = media.mobile_screenshot || {};
    const ogUrl = `./api/kits/${encodeURIComponent(kit.id)}/og.svg`;

    if (state.activeReel === "video") {
      if (video.mp4_url) {
        const posterAttr = video.poster_url ? ` poster="${escapeHtml(video.poster_url)}"` : "";
        reelStage.innerHTML = `
          <video id="reel-video-el" controls playsinline preload="metadata"${posterAttr} src="${escapeHtml(video.mp4_url)}">
            Your browser does not support inline MP4 playback.
          </video>
        `;
        const vidEl = document.getElementById("reel-video-el");
        if (vidEl && video.proxy_mp4_url && video.proxy_mp4_url !== video.mp4_url) {
          vidEl.addEventListener("error", () => {
            if (vidEl.dataset.fallbackApplied) return;
            vidEl.dataset.fallbackApplied = "1";
            vidEl.src = video.proxy_mp4_url;
          });
        }
      } else if (video.poster_url) {
        reelStage.innerHTML = `<img src="${escapeHtml(video.poster_url)}" alt="Demo video poster frame">`;
      } else {
        const reason =
          video.status === "skipped"
            ? "Video recording was disabled for this run."
            : video.error?.detail || video.error?.message || "No demo video artifact was produced for this run.";
        reelStage.innerHTML = `<div class="reel-empty"><strong>Demo Video (${escapeHtml(video.status || "unavailable")})</strong><p>${escapeHtml(reason)}</p></div>`;
      }

      const metaParts = [];
      if (video.width && video.height) metaParts.push(`${video.width}×${video.height}`);
      if (video.fps) metaParts.push(`${video.fps} fps`);
      if (video.duration_ms) metaParts.push(formatDuration(video.duration_ms));
      const metaText = metaParts.join(" · ") || `Goal: ${video.goal || kit.demo_goal || "Auto-planned"}`;

      const actionLinks = [];
      if (video.mp4_url) {
        actionLinks.push(`<a class="btn btn-neutral btn-sm" href="${escapeHtml(video.mp4_url)}" download>Download MP4</a>`);
      }
      if (video.gif_url) {
        actionLinks.push(`<a class="btn btn-neutral btn-sm" href="${escapeHtml(video.gif_url)}" download>Download GIF</a>`);
      }
      if (video.direct_mp4_url && video.direct_mp4_url.startsWith("http")) {
        actionLinks.push(`<a class="btn btn-ghost btn-sm" href="${escapeHtml(video.direct_mp4_url)}" target="_blank" rel="noopener noreferrer">Open Signed URL</a>`);
      }

      const beats = Array.isArray(video.beats) ? video.beats : [];
      const beatsHtml = beats.length
        ? `<div class="beats-strip">${beats
            .map(
              (b, i) => `
                <div class="beat-chip">
                  <strong>BEAT ${i + 1}${b.title ? ` · ${escapeHtml(b.title)}` : ""}</strong>
                  <span>${escapeHtml(b.say || "")}</span>
                </div>
              `
            )
            .join("")}</div>`
        : "";

      reelFooter.innerHTML = `
        <span class="mono-small muted">${escapeHtml(metaText)}</span>
        <div class="reel-actions">${actionLinks.join("")}</div>
        ${beatsHtml}
      `;
      return;
    }

    if (state.activeReel === "desktop") {
      if (desktop.url) {
        reelStage.innerHTML = `<img id="reel-desktop-img" src="${escapeHtml(desktop.url)}" alt="Desktop 1440px screenshot of ${escapeHtml(kit.product_name)}">`;
        const imgEl = document.getElementById("reel-desktop-img");
        if (imgEl && desktop.proxy_url && desktop.proxy_url !== desktop.url) {
          imgEl.addEventListener("error", () => {
            if (imgEl.dataset.fallbackApplied) return;
            imgEl.dataset.fallbackApplied = "1";
            imgEl.src = desktop.proxy_url;
          });
        }
      } else {
        reelStage.innerHTML = `<div class="reel-empty">Desktop screenshot unavailable (${escapeHtml(desktop.error?.message || desktop.status || "none")}).</div>`;
      }
      reelFooter.innerHTML = `
        <span class="mono-small muted">${desktop.width || 1440}×${desktop.height || 900} ${escapeHtml(desktop.format || "png")} ${escapeHtml(formatBytes(desktop.bytes))}</span>
        <div class="reel-actions">
          ${desktop.url ? `<a class="btn btn-neutral btn-sm" href="${escapeHtml(desktop.url)}" download="desktop-1440.png">Download Desktop PNG</a>` : ""}
        </div>
      `;
      return;
    }

    if (state.activeReel === "mobile") {
      if (mobile.url) {
        reelStage.innerHTML = `<img id="reel-mobile-img" class="mobile-frame" src="${escapeHtml(mobile.url)}" alt="Mobile 390px screenshot of ${escapeHtml(kit.product_name)}">`;
        const imgEl = document.getElementById("reel-mobile-img");
        if (imgEl && mobile.proxy_url && mobile.proxy_url !== mobile.url) {
          imgEl.addEventListener("error", () => {
            if (imgEl.dataset.fallbackApplied) return;
            imgEl.dataset.fallbackApplied = "1";
            imgEl.src = mobile.proxy_url;
          });
        }
      } else {
        reelStage.innerHTML = `<div class="reel-empty">Mobile screenshot unavailable (${escapeHtml(mobile.error?.message || mobile.status || "none")}).</div>`;
      }
      reelFooter.innerHTML = `
        <span class="mono-small muted">${mobile.width || 390}×${mobile.height || 844} ${escapeHtml(mobile.format || "png")} ${escapeHtml(formatBytes(mobile.bytes))}</span>
        <div class="reel-actions">
          ${mobile.url ? `<a class="btn btn-neutral btn-sm" href="${escapeHtml(mobile.url)}" download="mobile-390.png">Download Mobile PNG</a>` : ""}
        </div>
      `;
      return;
    }

    // OG Card SVG
    reelStage.innerHTML = `<img src="${escapeHtml(ogUrl)}" alt="Generated 1200x630 Open Graph preview card for ${escapeHtml(kit.product_name)}">`;
    reelFooter.innerHTML = `
      <span class="mono-small muted">1200×630 SVG · Industrial Open Graph Social Preview Card</span>
      <div class="reel-actions">
        <a class="btn btn-neutral btn-sm" href="${escapeHtml(ogUrl)}" download="og-card.svg">Download SVG</a>
        <a class="btn btn-ghost btn-sm" href="${escapeHtml(ogUrl)}" target="_blank" rel="noopener noreferrer">Open Raw SVG</a>
      </div>
    `;
  }

  reelSwitcher.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-reel]");
    if (!btn) return;
    state.activeReel = btn.dataset.reel;
    renderReel();
  });

  // ── Copy Studio Tabs Renderer ─────────────────────────────────────────────
  function renderCopyStudio(kit) {
    const bundle = kit.kit || {};
    const showHn = bundle.show_hn || {};
    const titleStr = showHn.title || "";
    showhnTitleText.textContent = titleStr;
    showhnTitleMeter.textContent = `${titleStr.length} / 80`;
    showhnTitleMeter.classList.toggle("over", titleStr.length > 80);
    showhnBodyText.textContent = showHn.body || "";
    showhnTipsList.innerHTML = (showHn.first_comment_tips || [])
      .map((tip) => `<li>${escapeHtml(tip)}</li>`)
      .join("");

    // X Thread
    const posts = bundle.x_thread || [];
    xthreadMeta.textContent = `${posts.length} posts · max ${Math.max(0, ...posts.map((p) => (p.text || "").length))}/280 chars`;
    xthreadFullSource.textContent = posts.map((p) => `${p.index}/ ${p.text}`).join("\n\n");
    xthreadList.innerHTML = posts
      .map((post) => {
        const len = (post.text || "").length;
        const pid = `xpost-body-${post.index}`;
        return `
          <article class="thread-post">
            <div class="thread-post-head">
              <span class="mono-small"><strong>Post ${escapeHtml(post.index)}</strong> / ${posts.length}</span>
              <div style="display:flex;align-items:center;gap:8px;">
                <span class="char-meter${len > 280 ? " over" : ""}">${len} / 280</span>
                <span class="copy">
                  <button type="button" class="btn btn-neutral btn-sm copy-button" command="--copy" commandfor="${pid}" aria-label="Copy X post ${escapeHtml(post.index)}">
                    <span class="copy-label">Copy</span>
                  </button>
                  <span class="tip" role="status"></span>
                </span>
              </div>
            </div>
            <p class="thread-post-body" id="${pid}">${escapeHtml(post.text)}</p>
            ${post.media_hint ? `<span class="thread-media-hint">MEDIA CUE // ${escapeHtml(post.media_hint)}</span>` : ""}
          </article>
        `;
      })
      .join("");

    // Product Hunt & Social
    const social = bundle.social_blurbs || {};
    const tagline = social.product_hunt_tagline || "";
    phTaglineText.textContent = tagline;
    phTaglineMeter.textContent = `${tagline.length} / 60`;
    phTaglineMeter.classList.toggle("over", tagline.length > 60);
    phCommentText.textContent = social.product_hunt_maker_comment || "";
    linkedinText.textContent = social.linkedin_post || "";
    changelogText.textContent = social.changelog_blurb || "";

    // Competitor Matrix
    const matrix = bundle.competitor_matrix || [];
    matrixTbody.innerHTML = matrix
      .map((row) => {
        const sigText = escapeHtml(row.hn_signal || "");
        const sigCell =
          row.hn_url && /^https?:\/\//i.test(row.hn_url)
            ? `<a href="${escapeHtml(row.hn_url)}" target="_blank" rel="noopener noreferrer">${sigText}</a>`
            : sigText;
        return `
          <tr>
            <th scope="row">${escapeHtml(row.competitor)}</th>
            <td data-label="HN Signal">${sigCell}</td>
            <td data-label="Strength">${escapeHtml(row.strength)}</td>
            <td data-label="Pain / Gap">${escapeHtml(row.gap_or_pain)}</td>
            <td data-label="Our Edge">${escapeHtml(row.our_edge)}</td>
          </tr>
        `;
      })
      .join("");

    const rawStories = kit.hn?.stories || [];
    hnRawCount.textContent = String(rawStories.length);
    hnRawList.innerHTML = rawStories.length
      ? rawStories
          .map(
            (s) => `
              <li>
                <a href="${escapeHtml(s.hn_url || s.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)}</a>
                <span class="mono-small muted"> — ${escapeHtml(s.points)} pts · ${escapeHtml(s.comments)} comments</span>
              </li>
            `
          )
          .join("")
      : `<li class="muted">No raw Hacker News threads captured for this run.</li>`;

    // Checklist & Hygiene Audit
    renderChecklist(kit);
    const hygiene = kit.hygiene || {};
    const auditRows = [
      ["Overall Hygiene Score", `${hygiene.score ?? "—"}/100`],
      ["Show HN Title (≤ 80 chars)", hygiene.show_hn_within_limit ? `PASS (${hygiene.show_hn_chars})` : `CHECK (${hygiene.show_hn_chars})`],
      ["X Thread Bounds (≤ 280 chars)", hygiene.x_posts_within_limit ? `PASS (max ${hygiene.x_max_chars})` : `CHECK (max ${hygiene.x_max_chars})`],
      ["PH Tagline (≤ 60 chars)", hygiene.ph_tagline_within_limit ? `PASS (${hygiene.ph_tagline_chars})` : `CHECK (${hygiene.ph_tagline_chars})`],
      ["Slop / Cliché Hits", (hygiene.cliche_hits || []).length === 0 ? "0 detected" : (hygiene.cliche_hits || []).join(", ")],
      ["Grounded HN Links", `${hygiene.grounded_hn_links ?? 0} of ${hygiene.hn_threads_analyzed ?? 0} threads`],
      ["Demo Video Captured", hygiene.media_video_ready ? "YES" : "NO"],
      ["Screenshots Captured", hygiene.media_screenshots_ready ? "YES" : "NO"],
    ];
    auditDl.innerHTML = auditRows
      .map(([label, val]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(val)}</dd>`)
      .join("");
  }

  function renderChecklist(kit) {
    const items = kit.kit?.launch_checklist || [];
    const done = items.filter((i) => i.done).length;
    checklistProgressLabel.textContent = `${done} of ${items.length} complete`;
    kpiChecklist.textContent = `${done}/${items.length}`;
    checklistItems.innerHTML = items
      .map(
        (item) => `
          <li class="checklist-row${item.done ? " done" : ""}">
            <input
              type="checkbox"
              id="chk-${escapeHtml(item.id)}"
              data-item-id="${escapeHtml(item.id)}"
              ${item.done ? "checked" : ""}
            >
            <label for="chk-${escapeHtml(item.id)}" style="cursor:pointer;flex:1;">
              <span class="checklist-phase">${escapeHtml(item.phase || "Launch")}</span>
              <span class="checklist-task">${escapeHtml(item.task)}</span>
              <span class="checklist-detail">${escapeHtml(item.detail)}</span>
            </label>
          </li>
        `
      )
      .join("");
  }

  checklistItems.addEventListener("change", async (event) => {
    const box = event.target.closest('input[type="checkbox"][data-item-id]');
    if (!box || !state.activeKit) return;
    const itemId = box.dataset.itemId;
    const done = box.checked;
    try {
      const res = await fetch(`./api/kits/${encodeURIComponent(state.activeKit.id)}/checklist`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: itemId, done }),
      });
      if (res.ok) {
        state.activeKit = await res.json();
        renderChecklist(state.activeKit);
      }
    } catch {
      box.checked = !done;
    }
  });

  // ── Keyboard Shortcuts ────────────────────────────────────────────────────
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      state.activeKit = null;
      renderHistory();
      showNewKitLauncher();
    } else if (event.key === "Escape") {
      closeSidebarMobile();
      if (!traceDrawer.hidden) {
        traceDrawer.hidden = true;
        toggleTraceBtn.setAttribute("aria-expanded", "false");
      }
    }
  });

  // ── Boot ──────────────────────────────────────────────────────────────────
  async function init() {
    await Promise.all([loadHealth(), loadHistory()]);
    if (state.kits.length > 0) {
      const preferred = state.kits.find((k) => k.status === "completed") || state.kits[0];
      await openKit(preferred.id);
    } else {
      showNewKitLauncher();
    }
  }

  init();
})();
