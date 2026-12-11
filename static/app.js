/* B3IQ Launch Director — B3IQ v4 Studio Workbench Client */
(() => {
  "use strict";

  const state = {
    kits: [],
    activeKit: null,
    activeReel: "video",
    eventSource: null,
    pollTimer: null,
    filterQuery: "",
    health: { ok: true, demo_mode: false },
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

  const activeTitle = $("active-title");
  const activeLead = $("active-lead");
  const headerStatus = $("header-status");
  const headerStatusLabel = $("header-status-label");
  const exportMenu = $("export-menu");
  const exportMdBtn = $("export-md-btn");
  const copyBundleBtn = $("copy-bundle-btn");
  const copyBundleLabel = $("copy-bundle-label");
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
  const kpiHygiene = $("kpi-hygiene");
  const kpiHygieneSub = $("kpi-hygiene-sub");
  const kpiShowhn = $("kpi-showhn");
  const kpiShowhnSub = $("kpi-showhn-sub");
  const kpiXposts = $("kpi-xposts");
  const kpiXpostsSub = $("kpi-xposts-sub");
  const kpiMedia = $("kpi-media");
  const kpiMediaSub = $("kpi-media-sub");

  const reelSwitcher = $("reel-switcher");
  const reelStage = $("reel-stage");
  const reelFooter = $("reel-footer");

  const showhnTitleMeter = $("showhn-title-meter");
  const showhnTitleText = $("showhn-title-text");
  const briefAngle = $("brief-angle");
  const xpostPreviewBlock = $("xpost-preview-block");
  const xpostPreviewLabel = $("xpost-preview-label");
  const xpostPreviewMeter = $("xpost-preview-meter");
  const xpostPreviewText = $("xpost-preview-text");
  const jumpXthreadBtn = $("jump-xthread-btn");
  const showhnBodyText = $("showhn-body-text");
  const showhnTipsList = $("showhn-tips-list");

  const xthreadMeta = $("xthread-meta");
  const xthreadFullSource = $("xthread-full-source");
  const xthreadList = $("xthread-list");

  const phTaglineMeter = $("ph-tagline-meter");
  const phTaglineText = $("ph-tagline-text");
  const phCommentText = $("ph-comment-text");
  const changelogText = $("changelog-text");
  const linkedinText = $("linkedin-text");

  const briefSummary = $("brief-summary");
  const hnContextMeta = $("hn-context-meta");
  const positioningList = $("positioning-list");
  const positioningEmpty = $("positioning-empty");
  const hnRawDetails = $("hn-raw-details");
  const hnRawCount = $("hn-raw-count");
  const hnRawList = $("hn-raw-list");

  const checklistProgressLabel = $("checklist-progress-label");
  const checklistItems = $("checklist-items");
  const auditDl = $("audit-dl");
  const toastRegion = $("toast-region");

  let openKitSeq = 0;
  let historySeq = 0;

  async function safeJson(res) {
    try {
      return await res.json();
    } catch {
      return null;
    }
  }

  function showToast(message, tone = "error") {
    if (!toastRegion || !message) return;
    const item = document.createElement("div");
    item.className = "toast";
    item.dataset.tone = tone;
    item.textContent = message;
    toastRegion.append(item);
    setTimeout(() => {
      item.remove();
    }, 4000);
  }

  function preferredAssetUrl(url, proxyUrl) {
    if (url && String(url).startsWith("data:")) return url;
    return proxyUrl || url || "";
  }

  // ── SVG Icon Snippets ─────────────────────────────────────────────────────
  const ICON_DOWNLOAD =
    '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></svg>';
  const ICON_COPY =
    '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>';
  const ICON_CHEVRON =
    '<svg viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 9.5 3.5-3.5 3.5 3.5"/></svg>';

  // ── Theme Toggle (B3IQ Light Zinc default + Dark Zinc toggle) ─────────────
  const colorMeta = document.querySelector('meta[name="color-scheme"]');

  function applyTheme(mode) {
    const normalized = mode === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = normalized;
    if (colorMeta) colorMeta.setAttribute("content", normalized);
  }

  applyTheme(document.documentElement.dataset.theme || "light");

  themeToggle.addEventListener("click", () => {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const target = current === "dark" ? "light" : "dark";
    applyTheme(target);
    try {
      localStorage.setItem("color-scheme", target);
    } catch {}
  });

  window.addEventListener("storage", (event) => {
    if (event.key === "color-scheme" && (event.newValue === "light" || event.newValue === "dark")) {
      applyTheme(event.newValue);
    }
  });

  // ── Inline Header Status Helper ───────────────────────────────────────────
  function setHeaderStatus(tone, label) {
    headerStatus.dataset.tone = tone;
    headerStatusLabel.textContent = label;
  }

  // ── Native <details class="b3-menu"> Outside-Click & Esc Dismiss ──────────
  function closeAllMenus(except = null) {
    for (const menu of document.querySelectorAll("details.b3-menu[open]")) {
      if (menu !== except) menu.removeAttribute("open");
    }
  }

  document.addEventListener("click", (event) => {
    const insideMenu = event.target.closest("details.b3-menu");
    closeAllMenus(insideMenu);
  });

  // ── Accessible Tabs with Arrow Keys (Launch Copy & Media Reel) ────────────
  const tabsRoot = $("copy-tabs");
  const tabButtons = Array.from(tabsRoot.querySelectorAll('[role="tab"]'));

  function selectTab(targetTab, { focus = false } = {}) {
    for (const tab of tabButtons) {
      const selected = tab === targetTab;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      const panel = $(tab.dataset.panel);
      if (panel) {
        panel.hidden = !selected;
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

  jumpXthreadBtn.addEventListener("click", () => {
    selectTab($("tab-xthread"), { focus: false });
  });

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

  async function writeClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      return legacyCopy(text);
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
    const ok = await writeClipboard(text);
    reportCopy(button, ok);
  }

  function triggerCopyForButton(btn) {
    const target = document.getElementById(btn.getAttribute("commandfor") || "");
    if (target) runCopy(btn, target);
  }

  document.addEventListener(
    "command",
    (event) => {
      if (event.command === "--copy" && event.source) {
        const lastAt = Number(event.source.dataset.copyHandledAt || 0);
        if (lastAt && Date.now() - lastAt < 120) return;
        event.source.dataset.copyHandledAt = String(Date.now());
        runCopy(event.source, event.target);
      }
    },
    true
  );

  document.addEventListener("click", (event) => {
    const btn = event.target.closest('button[command="--copy"]');
    if (!btn) return;
    const insideSummary = Boolean(btn.closest("summary"));
    if (insideSummary) {
      event.preventDefault();
      event.stopPropagation();
    }
    if (insideSummary || !("CommandEvent" in window)) {
      btn.dataset.copyHandledAt = String(Date.now());
      triggerCopyForButton(btn);
    }
  });

  // Copy full launch bundle from Export menu
  function buildBundleText(kit) {
    const b = kit?.kit || {};
    const lines = [
      `# ${kit.product_name || formatHost(kit.url)} Launch Kit`,
      kit.final_url || kit.url || "",
      "",
    ];
    if (b.show_hn?.title) {
      lines.push("## Show HN", b.show_hn.title, "", b.show_hn.body || "", "");
    }
    if (b.positioning_angle) {
      lines.push("## Pitch", b.positioning_angle, "");
    }
    if (Array.isArray(b.x_thread) && b.x_thread.length) {
      lines.push("## X Thread", ...b.x_thread.map((p) => `${p.index}/ ${p.text}`), "");
    }
    if (b.social_blurbs?.product_hunt_tagline) {
      lines.push(
        "## Product Hunt",
        b.social_blurbs.product_hunt_tagline,
        "",
        b.social_blurbs.product_hunt_maker_comment || "",
        ""
      );
    }
    if (b.social_blurbs?.linkedin_post) {
      lines.push("## LinkedIn", b.social_blurbs.linkedin_post, "");
    }
    return lines.join("\n").trim();
  }

  copyBundleBtn.addEventListener("click", async () => {
    if (!state.activeKit) return;
    const ok = await writeClipboard(buildBundleText(state.activeKit));
    copyBundleLabel.textContent = ok ? "Copied bundle" : "Copy failed";
    setTimeout(() => {
      copyBundleLabel.textContent = "Copy bundle";
      exportMenu.removeAttribute("open");
    }, 850);
  });

  exportMdBtn.addEventListener("click", () => {
    exportMenu.removeAttribute("open");
  });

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
    return `${(ms / 1000).toFixed(1)}s`;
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
  function applyHealthToHeaderIfIdle() {
    if (state.activeKit) return;
    if (!state.health.ok) {
      setHeaderStatus("error", "Offline");
    } else if (state.health.demo_mode) {
      setHeaderStatus("warning", "Demo");
    } else {
      setHeaderStatus("live", "Live");
    }
  }

  function applyKitHeaderStatus(status) {
    if (status === "completed") {
      setHeaderStatus("live", "Ready");
    } else if (status === "failed") {
      setHeaderStatus("error", "Failed");
    } else if (status === "queued") {
      setHeaderStatus("warning", "Queued");
    } else {
      setHeaderStatus("warning", "Running");
    }
  }

  function syncKitStatusUI(kitId, status, extras = {}) {
    let historyChanged = false;
    const item = state.kits.find((k) => k.id === kitId);
    if (item) {
      if (status && item.status !== status) {
        item.status = status;
        historyChanged = true;
      }
      if (extras.stage) item.stage = extras.stage;
      if (extras.progress_pct != null) item.progress_pct = extras.progress_pct;
      if (extras.product_name && item.product_name !== extras.product_name) {
        item.product_name = extras.product_name;
        historyChanged = true;
      }
    }
    if (state.activeKit && state.activeKit.id === kitId) {
      if (status) state.activeKit.status = status;
      if (extras.stage) state.activeKit.stage = extras.stage;
      if (extras.progress_pct != null) state.activeKit.progress_pct = extras.progress_pct;
      if (extras.product_name) {
        state.activeKit.product_name = extras.product_name;
        activeTitle.textContent = extras.product_name;
      }
      if (status) applyKitHeaderStatus(status);
    }
    if (historyChanged) {
      renderHistory();
    }
  }

  async function loadHealth() {
    try {
      const res = await fetch("./healthz", { cache: "no-store" });
      const data = await safeJson(res);
      state.health = {
        ok: Boolean(res.ok && data?.ok),
        demo_mode: Boolean(data?.demo_mode),
      };
    } catch {
      state.health = { ok: false, demo_mode: false };
    }
    applyHealthToHeaderIfIdle();
  }

  async function loadHistory() {
    const seq = ++historySeq;
    const qs = state.filterQuery ? `?q=${encodeURIComponent(state.filterQuery)}` : "";
    try {
      const res = await fetch(`./api/kits${qs}`, { cache: "no-store" });
      if (!res.ok || seq !== historySeq) return;
      const data = await safeJson(res);
      if (!data || seq !== historySeq) return;
      state.kits = data.items || [];
      if (state.activeKit) {
        const match = state.kits.find((k) => k.id === state.activeKit.id);
        if (match && match.status && match.status !== state.activeKit.status) {
          state.activeKit.status = match.status;
          if (match.stage) state.activeKit.stage = match.stage;
          if (match.progress_pct != null) state.activeKit.progress_pct = match.progress_pct;
          applyKitHeaderStatus(match.status);
        }
      }
      renderHistory();
    } catch {}
  }

  function renderHistory() {
    historyCount.textContent = String(state.kits.length);
    if (!state.kits.length) {
      historyList.innerHTML = `<div class="history-empty">${
        state.filterQuery ? "No matching launch kits." : "No launch kits saved yet."
      }</div>`;
      return;
    }

    const activeId = state.activeKit?.id;
    historyList.innerHTML = state.kits
      .map((item) => {
        const isActive = item.id === activeId;
        const host = formatHost(item.url);
        const rel = formatRelTime(item.created_at);
        let rightBadge = "";
        if (item.status === "completed" && item.hygiene_score != null) {
          rightBadge = `<span class="history-score" title="Hygiene score">${escapeHtml(item.hygiene_score)}</span>`;
        } else if (item.status === "queued") {
          rightBadge = '<span class="b3-pill history-score" data-tone="warning">Queued</span>';
        } else if (item.status === "running") {
          rightBadge = '<span class="b3-pill history-score" data-tone="brand">Running</span>';
        } else if (item.status === "failed") {
          rightBadge = '<span class="b3-pill history-score" data-tone="error">Failed</span>';
        }
        return `
          <div class="history-item${isActive ? " active" : ""}" data-id="${escapeHtml(item.id)}">
            <button type="button" class="history-select" data-action="select" data-id="${escapeHtml(item.id)}"${isActive ? ' aria-current="page"' : ""}>
              <span class="history-text">
                <span class="history-name">${escapeHtml(item.product_name)}</span>
                <span class="history-sub">${escapeHtml(host)} · ${escapeHtml(rel)}</span>
              </span>
              <span class="history-right">${rightBadge}</span>
            </button>
            <button type="button" class="history-del" data-action="delete" data-id="${escapeHtml(item.id)}" aria-label="Delete ${escapeHtml(item.product_name)}" title="Delete kit">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 6h18"/>
                <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/>
                <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>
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
      if (!res.ok) {
        const errData = await safeJson(res);
        showToast(errData?.detail || `Could not delete launch kit (HTTP ${res.status}).`, "error");
        return;
      }
      if (state.activeKit?.id === kitId) {
        openKitSeq++;
        stopStream();
        state.activeKit = null;
        showNewKitLauncher();
      }
      await loadHistory();
    } catch {
      showToast("Could not delete launch kit due to a network error.", "error");
    }
  }

  // ── Launcher Form & Presets ───────────────────────────────────────────────
  function showNewKitLauncher() {
    closeAllMenus();
    launcherSection.hidden = false;
    collapseLauncherBtn.hidden = !state.activeKit;
    if (!state.activeKit) {
      stopStream();
      activeTitle.textContent = "New launch kit";
      activeLead.textContent = "Turn any product URL or repository into a demo reel, Show HN draft, and launch kit.";
      applyHealthToHeaderIfIdle();
      exportMenu.hidden = true;
      exportZipBtn.hidden = true;
      toggleTraceBtn.hidden = true;
      traceDrawer.hidden = true;
      timelineSection.hidden = true;
      studioResults.hidden = true;
      bannerStack.innerHTML = "";
    }
    launcherSection.scrollIntoView({ behavior: "smooth", block: "nearest" });
    inputUrl.focus();
  }

  newKitBtn.addEventListener("click", () => {
    closeSidebarMobile();
    showNewKitLauncher();
  });

  collapseLauncherBtn.addEventListener("click", () => {
    launcherSection.hidden = true;
    if (state.activeKit) {
      renderHistory();
      renderKitWorkspace(state.activeKit);
      if (
        (state.activeKit.status === "queued" || state.activeKit.status === "running") &&
        !state.eventSource
      ) {
        connectStream(state.activeKit.id);
      }
    }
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
    submitBtn.querySelector(".btn-label").textContent = "Starting…";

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
      if (!res.ok) {
        const errData = await safeJson(res);
        const msg =
          Array.isArray(errData?.detail)
            ? errData.detail.map((d) => d.msg).join("; ")
            : errData?.detail || errData?.error?.message || `Request failed (HTTP ${res.status})`;
        formError.textContent = msg;
        return;
      }

      const data = await safeJson(res);
      if (!data || !data.kit) {
        formError.textContent = "Unexpected response from server while creating launch kit.";
        return;
      }

      openKitSeq++;
      state.activeKit = data.kit;
      launcherSection.hidden = true;
      collapseLauncherBtn.hidden = true;
      await loadHistory();
      renderKitWorkspace(state.activeKit, { resetTimeline: true });
      connectStream(data.id);
    } catch (err) {
      formError.textContent = `Could not start launch kit: ${err.message}`;
    } finally {
      submitBtn.disabled = false;
      submitBtn.querySelector(".btn-label").textContent = "Build launch kit";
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
    updateProgress(5, "Connecting to live launch stream…");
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

      if (ev.event_type === "kit.queued") {
        syncKitStatusUI(kitId, "queued", { stage: "queued", progress_pct: p.progress_pct });
      } else if (ev.event_type === "stage.started") {
        syncKitStatusUI(kitId, "running", { stage, progress_pct: p.progress_pct });
        if (stage in state.stageStates) {
          state.stageStates[stage] = "active";
          applyStageStyles();
        }
      } else if (ev.event_type === "stage.completed") {
        syncKitStatusUI(kitId, "running", {
          stage,
          progress_pct: p.progress_pct,
          product_name: p.product_name,
        });
        if (stage in state.stageStates) {
          state.stageStates[stage] = "done";
          applyStageStyles();
        }
      } else if (ev.event_type === "video.progress") {
        syncKitStatusUI(kitId, "running", { stage: "render_media" });
      } else if (ev.event_type === "kit.completed") {
        syncKitStatusUI(kitId, "completed", { stage: "completed", progress_pct: 100 });
        for (const k of Object.keys(state.stageStates)) state.stageStates[k] = "done";
        applyStageStyles();
        updateProgress(100, p.message || "Launch kit ready");
        stopStream();
        openKit(kitId, { keepTimeline: false });
        loadHistory();
      } else if (ev.event_type === "kit.failed") {
        syncKitStatusUI(kitId, "failed", { stage });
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
      if (es.readyState === EventSource.CLOSED && state.activeKit && ["completed", "failed"].includes(state.activeKit.status)) {
        stopStream();
      }
    };

    state.pollTimer = setInterval(async () => {
      if (!state.activeKit || state.activeKit.id !== kitId) {
        stopStream();
        return;
      }
      try {
        const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}`, { cache: "no-store" });
        if (!res.ok) {
          if (res.status === 404) stopStream();
          return;
        }
        const fresh = await safeJson(res);
        if (!fresh || !state.activeKit || state.activeKit.id !== kitId) return;
        syncKitStatusUI(kitId, fresh.status, {
          stage: fresh.stage,
          progress_pct: fresh.progress_pct,
          product_name: fresh.product_name,
        });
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
          renderKitWorkspace(fresh, { keepTimeline: fresh.status === "failed" });
          await loadHistory();
        }
      } catch {}
    }, 2500);
  }

  // ── Load & Render Full Kit ────────────────────────────────────────────────
  async function openKit(kitId, { keepTimeline = false } = {}) {
    const seq = ++openKitSeq;
    try {
      const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}`, { cache: "no-store" });
      if (seq !== openKitSeq) return;
      if (!res.ok) {
        const errData = await safeJson(res);
        showToast(errData?.detail || `Could not load launch kit (HTTP ${res.status}).`, "error");
        return;
      }
      const kit = await safeJson(res);
      if (seq !== openKitSeq) return;
      if (!kit) {
        showToast("Received invalid launch kit response from server.", "error");
        return;
      }
      state.activeKit = kit;
      launcherSection.hidden = true;
      collapseLauncherBtn.hidden = true;
      closeAllMenus();
      renderHistory();
      renderKitWorkspace(kit, { keepTimeline });
      if (kit.status === "queued" || kit.status === "running") {
        connectStream(kit.id);
      } else {
        stopStream();
      }
    } catch (err) {
      if (seq !== openKitSeq) return;
      showToast(`Could not load launch kit: ${err?.message || "network error"}`, "error");
    }
  }

  function renderBanners(kit) {
    const items = [];
    if (kit.demo_mode) {
      items.push({
        kind: "warning",
        title: "Demo mode active (offline preview)",
        detail: "Offline SVG and copy fixtures are shown. Run in live mode to record real MP4 walkthroughs and live HN research.",
      });
    }
    if (kit.error) {
      items.push({
        kind: "error",
        title: kit.error.message || "Launch kit failed",
        detail: `${kit.error.stage || "pipeline"} · ${kit.error.detail || kit.error.code || "error"}`,
      });
    }
    for (const w of kit.warnings || []) {
      items.push({
        kind: "warning",
        title: `Partial notice (${w.stage || "pipeline"})`,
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
      .map((entry) => {
        const st = entry.status || "ok";
        const tone = st === "ok" ? "success" : st === "error" ? "error" : "warning";
        return `
          <div class="trace-row">
            <span class="b3-pill" data-tone="${tone}">${escapeHtml(entry.stage || "step")}</span>
            <span><span class="trace-endpoint">${escapeHtml(entry.endpoint || "")}</span>${entry.detail ? ` — ${escapeHtml(entry.detail)}` : ""}</span>
            <span class="b3-label tabular-nums" style="text-align:right">${escapeHtml(formatDuration(entry.duration_ms))}</span>
          </div>
        `;
      })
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
    const productName = kit.product_name || formatHost(kit.url);
    const targetUrl = kit.final_url || kit.url || "";
    const host = formatHost(targetUrl);
    const hygiene = kit.hygiene || {};

    activeTitle.textContent = productName;

    // Unboxed inline live status in topbar right
    applyKitHeaderStatus(kit.status);

    // Concise 1-line subtitle: hono.dev · 17.5s (no duplicate Hygiene score)
    const leadParts = [];
    if (targetUrl && /^https?:\/\//i.test(targetUrl)) {
      leadParts.push(`<a href="${escapeHtml(targetUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(host)}</a>`);
    } else if (host) {
      leadParts.push(escapeHtml(host));
    }
    if (kit.duration_ms != null) {
      leadParts.push(escapeHtml(formatDuration(kit.duration_ms)));
    }
    activeLead.innerHTML = leadParts.join(" · ") || "Preparing launch kit…";

    const isDone = kit.status === "completed" && Boolean(kit.kit);
    exportMenu.hidden = !isDone;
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
    const showHnTitle = bundle.show_hn?.title || "";
    const showHnLen = bundle.show_hn?.char_count ?? showHnTitle.length;
    const xPosts = bundle.x_thread || [];
    const maxXChars = Math.max(0, ...xPosts.map((p) => (p.text || "").length));
    const clicheHits = hygiene.cliche_hits || [];

    const media = kit.media || {};
    const videoMp4 = preferredAssetUrl(media.video?.mp4_url, media.video?.proxy_mp4_url);
    const videoPoster = preferredAssetUrl(media.video?.poster_url, media.video?.proxy_poster_url);
    const desktopUrl = preferredAssetUrl(media.desktop_screenshot?.url, media.desktop_screenshot?.proxy_url);
    const mobileUrl = preferredAssetUrl(media.mobile_screenshot?.url, media.mobile_screenshot?.proxy_url);
    const hasVideo = Boolean(videoMp4 || videoPoster);
    const pngCount = (desktopUrl ? 1 : 0) + (mobileUrl ? 1 : 0);
    const totalAssets = (hasVideo ? 1 : 0) + pngCount + 1;
    const assetParts = [];
    if (hasVideo) assetParts.push("Video");
    if (pngCount > 0) assetParts.push(`${pngCount} PNG`);
    assetParts.push("OG");

    kpiHygiene.textContent = hygiene.score != null ? `${hygiene.score}/100` : "—";
    kpiHygieneSub.textContent = clicheHits.length === 0 ? "0 clichés" : `${clicheHits.length} flagged`;

    kpiShowhn.textContent = `${showHnLen} / 80`;
    kpiShowhnSub.textContent = showHnLen <= 80 ? "Within 80-char limit" : "Over 80-char limit";

    kpiXposts.textContent = `${xPosts.length} posts`;
    kpiXpostsSub.textContent = `Max ${maxXChars} / 280 chars`;

    kpiMedia.textContent = `${totalAssets} ${totalAssets === 1 ? "asset" : "assets"}`;
    kpiMediaSub.textContent = assetParts.join(" · ");

    // Select default reel asset sensibly
    if (hasVideo) {
      state.activeReel = "video";
    } else if (desktopUrl) {
      state.activeReel = "desktop";
    } else {
      state.activeReel = "og";
    }
    renderReel();
    renderCopyStudio(kit);
  }

  // ── Media Reel Renderer (single crisp .b3-media-frame, compact footer) ────
  function renderReel() {
    const kit = state.activeKit;
    if (!kit) return;

    for (const btn of reelSwitcher.querySelectorAll("button[data-reel]")) {
      const active = btn.dataset.reel === state.activeReel;
      btn.setAttribute("aria-selected", String(active));
      btn.tabIndex = active ? 0 : -1;
    }

    const media = kit.media || {};
    const video = media.video || {};
    const desktop = media.desktop_screenshot || {};
    const mobile = media.mobile_screenshot || {};
    const ogUrl = `./api/kits/${encodeURIComponent(kit.id)}/og.svg`;

    const videoMp4 = preferredAssetUrl(video.mp4_url, video.proxy_mp4_url);
    const videoGif = preferredAssetUrl(video.gif_url, video.proxy_gif_url);
    const videoPoster = preferredAssetUrl(video.poster_url, video.proxy_poster_url);
    const desktopSrc = preferredAssetUrl(desktop.url, desktop.proxy_url);
    const mobileSrc = preferredAssetUrl(mobile.url, mobile.proxy_url);

    if (state.activeReel === "video") {
      if (videoMp4) {
        const posterAttr = videoPoster ? ` poster="${escapeHtml(videoPoster)}"` : "";
        reelStage.innerHTML = `
          <div class="b3-media-frame reel-media-frame is-video">
            <video id="reel-video-el" controls playsinline preload="metadata"${posterAttr} src="${escapeHtml(videoMp4)}">
              Your browser does not support inline MP4 playback.
            </video>
          </div>
        `;
      } else if (videoPoster) {
        reelStage.innerHTML = `<div class="b3-media-frame reel-media-frame"><img src="${escapeHtml(videoPoster)}" alt="Demo video poster frame"></div>`;
      } else {
        const reason =
          video.status === "skipped"
            ? "Video recording was disabled for this run."
            : video.error?.detail || video.error?.message || "No demo video artifact was produced for this run.";
        reelStage.innerHTML = `<div class="b3-well reel-empty"><strong>Demo video unavailable</strong><span>${escapeHtml(reason)}</span></div>`;
      }

      const metaParts = [];
      if (video.width && video.height) metaParts.push(`${video.width}×${video.height}`);
      if (video.fps) metaParts.push(`${video.fps} fps`);
      if (video.duration_ms) metaParts.push(formatDuration(video.duration_ms));
      const metaText = metaParts.join(" · ") || "Walkthrough video";

      const actionLinks = [];
      const beats = Array.isArray(video.beats) ? video.beats : [];
      if (beats.length > 0) {
        const beatsItems = beats
          .map(
            (b, i) => `
              <div class="beat-row">
                <strong>Beat ${i + 1}${b.title ? ` · ${escapeHtml(b.title)}` : ""}</strong>
                <span>${escapeHtml(b.say || "")}</span>
              </div>
            `
          )
          .join("");
        actionLinks.push(`
          <details class="b3-menu beats-menu">
            <summary class="b3-btn b3-btn-ghost" data-size="xs">
              <span>Beats</span>
              ${ICON_CHEVRON}
            </summary>
            <div class="b3-menu-panel">${beatsItems}</div>
          </details>
        `);
      }
      if (videoMp4) {
        actionLinks.push(`<a class="b3-btn b3-btn-raised" data-size="xs" href="${escapeHtml(videoMp4)}" download>${ICON_DOWNLOAD}<span>MP4</span></a>`);
      }
      if (videoGif) {
        actionLinks.push(`<a class="b3-btn b3-btn-raised" data-size="xs" href="${escapeHtml(videoGif)}" download>${ICON_DOWNLOAD}<span>GIF</span></a>`);
      }

      reelFooter.innerHTML = `
        <span class="b3-label tabular-nums">${escapeHtml(metaText)}</span>
        <div class="reel-actions">${actionLinks.join("")}</div>
      `;
      return;
    }

    if (state.activeReel === "desktop") {
      if (desktopSrc) {
        reelStage.innerHTML = `<div class="b3-media-frame reel-media-frame"><img id="reel-desktop-img" src="${escapeHtml(desktopSrc)}" alt="Desktop 1440px screenshot of ${escapeHtml(kit.product_name)}"></div>`;
      } else {
        reelStage.innerHTML = `<div class="b3-well reel-empty">Desktop screenshot unavailable.</div>`;
      }
      const sizeStr = formatBytes(desktop.bytes);
      reelFooter.innerHTML = `
        <span class="b3-label tabular-nums">${desktop.width || 1440}×${desktop.height || 900} PNG${sizeStr ? ` · ${escapeHtml(sizeStr)}` : ""}</span>
        <div class="reel-actions">
          ${desktopSrc ? `<a class="b3-btn b3-btn-raised" data-size="xs" href="${escapeHtml(desktopSrc)}" download="desktop-1440.png">${ICON_DOWNLOAD}<span>PNG</span></a>` : ""}
        </div>
      `;
      return;
    }

    if (state.activeReel === "mobile") {
      if (mobileSrc) {
        reelStage.innerHTML = `<div class="b3-media-frame reel-media-frame"><img id="reel-mobile-img" class="reel-contain" src="${escapeHtml(mobileSrc)}" alt="Mobile 390px screenshot of ${escapeHtml(kit.product_name)}"></div>`;
      } else {
        reelStage.innerHTML = `<div class="b3-well reel-empty">Mobile screenshot unavailable.</div>`;
      }
      const sizeStr = formatBytes(mobile.bytes);
      reelFooter.innerHTML = `
        <span class="b3-label tabular-nums">${mobile.width || 390}×${mobile.height || 844} PNG${sizeStr ? ` · ${escapeHtml(sizeStr)}` : ""}</span>
        <div class="reel-actions">
          ${mobileSrc ? `<a class="b3-btn b3-btn-raised" data-size="xs" href="${escapeHtml(mobileSrc)}" download="mobile-390.png">${ICON_DOWNLOAD}<span>PNG</span></a>` : ""}
        </div>
      `;
      return;
    }

    // OG Card SVG
    reelStage.innerHTML = `<div class="b3-media-frame reel-media-frame"><img class="reel-contain" src="${escapeHtml(ogUrl)}" alt="Generated 1200x630 Open Graph preview card for ${escapeHtml(kit.product_name)}"></div>`;
    reelFooter.innerHTML = `
      <span class="b3-label tabular-nums">1200×630 SVG · Open Graph card</span>
      <div class="reel-actions">
        <a class="b3-btn b3-btn-raised" data-size="xs" href="${escapeHtml(ogUrl)}" download="og-card.svg">${ICON_DOWNLOAD}<span>SVG</span></a>
        <a class="b3-btn b3-btn-quiet" data-size="xs" href="${escapeHtml(ogUrl)}" target="_blank" rel="noopener noreferrer">Open</a>
      </div>
    `;
  }

  const reelButtons = Array.from(reelSwitcher.querySelectorAll("button[data-reel]"));
  reelSwitcher.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-reel]");
    if (!btn) return;
    state.activeReel = btn.dataset.reel;
    renderReel();
  });
  reelSwitcher.addEventListener("keydown", (event) => {
    const btn = event.target.closest("button[data-reel]");
    if (!btn) return;
    const idx = reelButtons.indexOf(btn);
    let nextIdx = idx;
    if (event.key === "ArrowRight") nextIdx = (idx + 1) % reelButtons.length;
    else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + reelButtons.length) % reelButtons.length;
    else if (event.key === "Home") nextIdx = 0;
    else if (event.key === "End") nextIdx = reelButtons.length - 1;
    else return;
    event.preventDefault();
    state.activeReel = reelButtons[nextIdx].dataset.reel;
    renderReel();
    reelButtons[nextIdx].focus();
  });

  // ── Copy Studio Tabs Renderer ─────────────────────────────────────────────
  function renderCopyStudio(kit) {
    const bundle = kit.kit || {};
    const showHn = bundle.show_hn || {};
    const titleStr = showHn.title || "";
    showhnTitleText.textContent = titleStr;
    showhnTitleMeter.textContent = `${titleStr.length} / 80`;
    showhnTitleMeter.dataset.tone = titleStr.length > 80 ? "error" : "ok";

    briefAngle.textContent = bundle.positioning_angle || bundle.product_summary || "";
    briefSummary.textContent = bundle.product_summary || "";

    showhnBodyText.textContent = showHn.body || "";
    showhnTipsList.innerHTML = (showHn.first_comment_tips || [])
      .map((tip) => `<li>${escapeHtml(tip)}</li>`)
      .join("");

    // X Thread + Post 1 preview in Show HN tab
    const posts = bundle.x_thread || [];
    if (posts.length > 0) {
      const first = posts[0];
      const firstLen = (first.text || "").length;
      xpostPreviewBlock.hidden = false;
      xpostPreviewLabel.textContent = `Post 1 of ${posts.length}`;
      xpostPreviewText.textContent = first.text || "";
      xpostPreviewMeter.textContent = `${firstLen} / 280`;
      xpostPreviewMeter.dataset.tone = firstLen > 280 ? "error" : "ok";
      jumpXthreadBtn.textContent = `All ${posts.length} →`;
    } else {
      xpostPreviewBlock.hidden = true;
    }

    xthreadMeta.textContent = `${posts.length} posts · max ${Math.max(0, ...posts.map((p) => (p.text || "").length))} / 280 chars`;
    xthreadFullSource.textContent = posts.map((p) => `${p.index}/ ${p.text}`).join("\n\n");
    xthreadList.innerHTML = posts
      .map((post) => {
        const len = (post.text || "").length;
        const pid = `xpost-body-${post.index}`;
        return `
          <article class="thread-post">
            <div class="thread-post-head">
              <div class="copy-section__meta">
                <span class="b3-label tabular-nums"><strong>Post ${escapeHtml(post.index)}</strong> of ${posts.length}</span>
                <span class="char-meter tabular-nums" data-tone="${len > 280 ? "error" : "ok"}">${len} / 280</span>
              </div>
              <span class="copy">
                <button type="button" class="b3-btn b3-btn-raised copy-button" data-size="xs" command="--copy" commandfor="${pid}" aria-label="Copy X post ${escapeHtml(post.index)}">
                  ${ICON_COPY}<span class="copy-label">Copy</span>
                </button>
                <span class="tip" role="status"></span>
              </span>
            </div>
            <p class="thread-post-body" id="${pid}">${escapeHtml(post.text)}</p>
            ${post.media_hint ? `<span class="thread-media-hint">${escapeHtml(post.media_hint)}</span>` : ""}
          </article>
        `;
      })
      .join("");

    // Product Hunt, Changelog & LinkedIn
    const social = bundle.social_blurbs || {};
    const tagline = social.product_hunt_tagline || "";
    phTaglineText.textContent = tagline;
    phTaglineMeter.textContent = `${tagline.length} / 60`;
    phTaglineMeter.dataset.tone = tagline.length > 60 ? "error" : "ok";
    phCommentText.textContent = social.product_hunt_maker_comment || "";
    changelogText.textContent = social.changelog_blurb || "";
    linkedinText.textContent = social.linkedin_post || "";

    // Positioning Tab (Competitor comparison + HN sources)
    const matrix = bundle.competitor_matrix || [];
    const rawStories = kit.hn?.stories || [];
    hnContextMeta.textContent = rawStories.length > 0
      ? `${rawStories.length} HN ${rawStories.length === 1 ? "thread" : "threads"}`
      : "Market comparison";

    positioningList.hidden = matrix.length === 0;
    positioningEmpty.hidden = matrix.length > 0;
    positioningList.innerHTML = matrix
      .map((row) => {
        const sigText = escapeHtml(row.hn_signal || "");
        const sigEl =
          row.hn_url && /^https?:\/\//i.test(row.hn_url)
            ? `<a class="pos-signal" href="${escapeHtml(row.hn_url)}" target="_blank" rel="noopener noreferrer">${sigText} ↗</a>`
            : sigText
            ? `<span class="pos-signal">${sigText}</span>`
            : "";
        return `
          <li class="pos-row">
            <div class="pos-row__head">
              <span class="pos-competitor">${escapeHtml(row.competitor)}</span>
              ${sigEl}
            </div>
            <dl class="pos-grid">
              <dt>Strength</dt>
              <dd>${escapeHtml(row.strength)}</dd>
              <dt>Gap</dt>
              <dd>${escapeHtml(row.gap_or_pain)}</dd>
              <dt>Our edge</dt>
              <dd class="pos-edge">${escapeHtml(row.our_edge)}</dd>
            </dl>
          </li>
        `;
      })
      .join("");

    hnRawCount.textContent = String(rawStories.length);
    hnRawDetails.hidden = rawStories.length === 0;
    hnRawList.innerHTML = rawStories
      .map(
        (s) => `
          <li>
            <a href="${escapeHtml(s.hn_url || s.url || "#")}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)}</a>
            <span class="b3-label tabular-nums"> — ${escapeHtml(s.points)} pts · ${escapeHtml(s.comments)} comments</span>
          </li>
        `
      )
      .join("");

    // Checklist & Hygiene Audit
    renderChecklist(kit);
    const hygiene = kit.hygiene || {};
    const auditRows = [
      ["Hygiene score", `${hygiene.score ?? "—"}/100`],
      ["Show HN title (≤ 80)", hygiene.show_hn_within_limit ? `Pass (${hygiene.show_hn_chars})` : `Check (${hygiene.show_hn_chars})`],
      ["X thread (≤ 280)", hygiene.x_posts_within_limit ? `Pass (max ${hygiene.x_max_chars})` : `Check (max ${hygiene.x_max_chars})`],
      ["PH tagline (≤ 60)", hygiene.ph_tagline_within_limit ? `Pass (${hygiene.ph_tagline_chars})` : `Check (${hygiene.ph_tagline_chars})`],
      ["Cliché hits", (hygiene.cliche_hits || []).length === 0 ? "0 detected" : (hygiene.cliche_hits || []).join(", ")],
      ["Grounded HN links", `${hygiene.grounded_hn_links ?? 0} / ${hygiene.hn_threads_analyzed ?? 0}`],
      ["Demo video", hygiene.media_video_ready ? "Ready" : "Unavailable"],
      ["Screenshots", hygiene.media_screenshots_ready ? "Ready" : "Unavailable"],
    ];
    auditDl.innerHTML = auditRows
      .map(([label, val]) => `<dt>${escapeHtml(label)}</dt><dd>${escapeHtml(val)}</dd>`)
      .join("");
  }

  function renderChecklist(kit) {
    const items = kit.kit?.launch_checklist || [];
    const done = items.filter((i) => i.done).length;
    checklistProgressLabel.textContent = `${done} of ${items.length} complete`;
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
    const kitId = state.activeKit.id;
    const itemId = box.dataset.itemId;
    const done = box.checked;
    box.disabled = true;
    try {
      const res = await fetch(`./api/kits/${encodeURIComponent(kitId)}/checklist`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item_id: itemId, done }),
      });
      if (!res.ok) {
        const errData = await safeJson(res);
        box.checked = !done;
        if (state.activeKit?.id === kitId) {
          renderChecklist(state.activeKit);
        }
        showToast(errData?.detail || `Could not save checklist item (HTTP ${res.status}).`, "error");
        return;
      }
      const updated = await safeJson(res);
      if (!updated) {
        box.checked = !done;
        if (state.activeKit?.id === kitId) {
          renderChecklist(state.activeKit);
        }
        showToast("Invalid response while saving checklist item.", "error");
        return;
      }
      if (state.activeKit?.id === kitId) {
        state.activeKit = updated;
        renderChecklist(state.activeKit);
      }
    } catch {
      box.checked = !done;
      if (state.activeKit?.id === kitId) {
        renderChecklist(state.activeKit);
      }
      showToast("Could not save checklist item. Changes reverted.", "error");
    } finally {
      if (box.isConnected) box.disabled = false;
    }
  });

  // ── Keyboard Shortcuts ────────────────────────────────────────────────────
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      showNewKitLauncher();
    } else if (event.key === "Escape") {
      closeAllMenus();
      closeSidebarMobile();
      if (!launcherSection.hidden && state.activeKit) {
        launcherSection.hidden = true;
      }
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
