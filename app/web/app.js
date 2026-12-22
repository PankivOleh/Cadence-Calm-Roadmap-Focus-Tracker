/* BackendDevRoadMap — Modern ES2022 desktop UI controller */

(() => {
  "use strict";

  const RING_RADIUS = 102;
  const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS;
  const DONE_STATUSES = new Set(["completed", "verified"]);
  const UK_WEEKDAYS_FULL = ["Понеділок", "Вівторок", "Середа", "Четвер", "П’ятниця", "Субота", "Неділя"];

  const THEME_PRESETS = [
    { id: "warm-obsidian", label: "Warm Obsidian" },
    { id: "warm-paper", label: "Warm Paper" },
    { id: "nordic-forest", label: "Nordic Forest" },
    { id: "deep-space", label: "Deep Space" },
    { id: "midnight-ocean", label: "Midnight Ocean" },
    { id: "kyoto-zen", label: "Kyoto Zen" },
  ];
  const LEGACY_THEME_MAP = { dark: "warm-obsidian", system: "warm-obsidian", light: "warm-paper" };
  const VALID_THEME_IDS = new Set(THEME_PRESETS.map((p) => p.id));

  const ACCENT_LABELS = {
    default: "За темою",
    sage: "Шавлія",
    teal: "Морський",
    stellar: "Зоряний синій",
    terracotta: "Теракота",
    sakura: "Сакура",
    lavender: "Лаванда",
  };
  const LEGACY_ACCENT_MAP = {
    indigo: "stellar",
    emerald: "sage",
    amber: "terracotta",
    rose: "sakura",
    violet: "lavender",
  };

  function normalizeTheme(raw) {
    const val = String(raw || "").trim().toLowerCase();
    if (VALID_THEME_IDS.has(val)) return val;
    return LEGACY_THEME_MAP[val] || "warm-obsidian";
  }

  function normalizeAccent(raw) {
    const val = String(raw || "").trim().toLowerCase();
    if (Object.hasOwn(ACCENT_LABELS, val)) return val;
    return LEGACY_ACCENT_MAP[val] || "default";
  }

  const state = {
    boot: null,
    activeView: "today",
    dirtyViews: { today: true, roadmap: true, rhythm: true },
    topicById: new Map(),
    stageByTopicId: new Map(),
    roadmapFilter: "all",
    roadmapSearch: "",
    roadmapViewMode: "list",
    wallpaperDataUrl: "",
    selectedTopicId: null,
    openStageCodes: new Set(["0"]),
    weekOffset: 0,
    weekData: null,
    winsDayFilter: null,
    winsSearch: "",
    showTimerOnRest: false,
    editingWinId: null,
    autosaveTimer: null,
    pendingSession: null,
    confirmResolver: null,
    audioCtx: null,
    music: {
      open: false,
      minimized: false,
      playing: false,
      mode: "idle", // "idle" | "iframe" | "audio"
      currentUrl: "",
      currentTitle: "Музика для фокусу",
    },
    timer: {
      presetKey: "min_20",
      phase: "focus", // "focus" | "break"
      totalSec: 20 * 60,
      remainingSec: 20 * 60,
      elapsedFocusSec: 0,
      running: false,
      lastTickMs: 0,
      startedAtIso: "",
      rafId: null,
    },
  };

  // Safe DOM & escaping helpers
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showToast(message, tone = "info") {
    const container = $("#toast-container");
    const el = document.createElement("div");
    el.className = `toast ${tone === "success" ? "toast-success" : tone === "error" ? "toast-error" : ""}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(6px)";
      el.style.transition = "opacity 0.2s ease, transform 0.2s ease";
      setTimeout(() => el.remove(), 220);
    }, 2800);
  }

  function api() {
    if (window.pywebview && window.pywebview.api) {
      return window.pywebview.api;
    }
    return null;
  }

  function debounce(fn, wait = 90) {
    let t = null;
    return (...args) => {
      if (t !== null) clearTimeout(t);
      t = setTimeout(() => {
        t = null;
        fn(...args);
      }, wait);
    };
  }

  function rebuildTopicIndex() {
    const tMap = new Map();
    const sMap = new Map();
    for (const stage of (state.boot?.stages || [])) {
      for (const t of stage.topics) {
        t.stage_code = stage.code;
        t.stage_title = stage.title;
        t.stage_sort_order = stage.sort_order;
        t.is_job_ready_stage = stage.is_job_ready_stage;
        tMap.set(Number(t.id), t);
        sMap.set(Number(t.id), stage);
      }
    }
    state.topicById = tMap;
    state.stageByTopicId = sMap;
  }

  function markDirty(...views) {
    for (const v of views) state.dirtyViews[v] = true;
  }

  function renderViewIfNeeded(name) {
    if (!state.boot) return;
    if (!state.dirtyViews[name]) return;
    state.dirtyViews[name] = false;
    if (name === "today") renderToday();
    else if (name === "roadmap") renderRoadmap();
    else if (name === "rhythm") renderRhythm();
  }

  function renderScheduleMeta() {
    const b = state.boot;
    if (!b || !b.schedule_summary) return;
    const sum = b.schedule_summary;
    const minM = Number(b.settings?.daily_min_minutes ?? 20);

    const rowsWrap = $("#sidebar-rhythm-rows");
    if (rowsWrap) {
      rowsWrap.innerHTML = (sum.sidebar_rows || []).map((row) => `
        <div class="legend-row">
          <span class="dot dot-${esc(row.tone)}"></span>
          <span>${esc(row.text)}</span>
        </div>
      `).join("");
    }

    const nmtBtn = $("#btn-nmt-start");
    if (nmtBtn) nmtBtn.textContent = `Запустити ${minM} хв`;

    const restTitle = $("#banner-rest-title");
    const restText = $("#banner-rest-text");
    if (restTitle) restTitle.textContent = sum.rest_banner_title || "";
    if (restText) restText.textContent = sum.rest_banner_text || "";

    const recTitle = $("#banner-recovery-title");
    const recText = $("#banner-recovery-text");
    if (recTitle) recTitle.textContent = sum.recovery_banner_title || "";
    if (recText) recText.textContent = sum.recovery_banner_text || "";

    const kpiCur = $("#kpi-current-hint");
    const kpiBest = $("#kpi-best-hint");
    const kpiWeek = $("#kpi-week-hint");
    const foot = $("#rhythm-legend-footnote");
    if (kpiCur) kpiCur.textContent = sum.kpi_study_hint || "";
    if (kpiBest) kpiBest.textContent = sum.kpi_protected_hint || "";
    if (kpiWeek) kpiWeek.textContent = sum.kpi_week_hint || "";
    if (foot) foot.textContent = sum.rhythm_footnote || "";
  }

  function renderScheduleEditor() {
    const b = state.boot;
    if (!b) return;
    const schedule = b.settings?.weekly_schedule || ["recovery", "study", "study", "study", "study", "work_rest", "work_rest"];
    const presets = b.schedule_presets || [];
    const curKey = JSON.stringify(schedule);

    const presetsWrap = $("#schedule-presets-row");
    if (presetsWrap) {
      presetsWrap.innerHTML = presets.map((p) => {
        const isActive = JSON.stringify(p.schedule) === curKey;
        return `<button type="button" class="schedule-preset-btn ${isActive ? "active" : ""}" data-schedule-preset="${esc(p.key)}">${esc(p.label)}</button>`;
      }).join("");
    }

    const daysWrap = $("#schedule-days-editor");
    if (daysWrap) {
      daysWrap.innerHTML = UK_WEEKDAYS_FULL.map((name, idx) => {
        const role = schedule[idx] || "study";
        return `
          <div class="schedule-day-row" data-day-idx="${idx}">
            <span class="schedule-day-name">${esc(name)}</span>
            <div class="segmented schedule-role-seg" role="group" aria-label="${esc(name)}">
              <button type="button" class="seg-btn ${role === "study" ? "active" : ""}" data-day-idx="${idx}" data-role="study">Навчання</button>
              <button type="button" class="seg-btn ${role === "recovery" ? "active" : ""}" data-day-idx="${idx}" data-role="recovery">Відновлення</button>
              <button type="button" class="seg-btn ${role === "work_rest" ? "active" : ""}" data-day-idx="${idx}" data-role="work_rest">Вихідний</button>
            </div>
          </div>
        `;
      }).join("");
    }

    const sumEl = $("#schedule-editor-summary");
    if (sumEl && b.schedule_summary) {
      sumEl.textContent = `${b.schedule_summary.kpi_study_hint} · ${b.schedule_summary.kpi_protected_hint}`;
    }

    const minIn = $("#schedule-min-minutes");
    const targetIn = $("#schedule-target-minutes");
    if (minIn && document.activeElement !== minIn) {
      minIn.value = String(b.settings?.daily_min_minutes ?? 20);
    }
    if (targetIn && document.activeElement !== targetIn) {
      targetIn.value = String(b.settings?.daily_target_minutes ?? 50);
    }
  }

  async function saveSchedule(nextSchedule, minMinutes, targetMinutes, toastMsg = "") {
    const studyCount = nextSchedule.filter((r) => r === "study").length;
    if (studyCount < 1) {
      showToast("У графіку має бути хоча б один навчальний день.", "error");
      return;
    }
    const cleanMin = Math.max(5, Math.min(180, Number(minMinutes) || 20));
    const cleanTarget = Math.max(cleanMin, Math.min(300, Math.max(10, Number(targetMinutes) || 50)));
    const res = await api().update_schedule(nextSchedule, cleanMin, cleanTarget);
    if (res && res.ok) {
      applyBootstrap(res.bootstrap);
      if (state.weekOffset !== 0) {
        await loadWeek(state.weekOffset);
      }
      if (toastMsg) showToast(toastMsg, "success");
    } else if (res && res.error) {
      showToast(res.error, "error");
    }
  }

  // ==================== WEB AUDIO CHIME ENGINE ====================
  function getAudioContext() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return null;
    if (!state.audioCtx) state.audioCtx = new Ctx();
    if (state.audioCtx.state === "suspended") {
      state.audioCtx.resume().catch(() => {});
    }
    return state.audioCtx;
  }

  function _playTone(ctx, freq, startOffset, duration, peakGain, type = "sine") {
    const now = ctx.currentTime + startOffset;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, peakGain), now + 0.025);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.04);
  }

  function playTimerChime(kind = "focus", forceTest = false) {
    const settings = state.boot ? state.boot.settings : {};
    if (!forceTest && settings.sound_enabled === false) return;

    const preset = settings.sound_preset || "chime";
    const vol = Math.max(0, Math.min(1, Number(settings.sound_volume ?? 70) / 100));
    if (!forceTest && vol <= 0.001) return;

    if (preset === "system") {
      api()?.play_chime(kind);
      return;
    }

    const ctx = getAudioContext();
    if (!ctx) {
      api()?.play_chime(kind);
      return;
    }

    const g = Math.max(0.04, vol * 0.24);
    try {
      if (preset === "singing_bowl") {
        const base = kind === "break" ? 261.63 : 220.0;
        _playTone(ctx, base, 0, 2.4, g * 0.85, "sine");
        _playTone(ctx, base * 2.005, 0.01, 1.9, g * 0.35, "sine");
        _playTone(ctx, base * 3.0, 0.02, 1.35, g * 0.16, "triangle");
      } else if (preset === "digital_soft") {
        const freqs = kind === "break" ? [659.25, 880.0] : [587.33, 783.99];
        _playTone(ctx, freqs[0], 0, 0.18, g * 0.7, "sine");
        _playTone(ctx, freqs[1], 0.22, 0.26, g * 0.75, "sine");
      } else {
        // Warm arpeggio chime
        const notes = kind === "break"
          ? [523.25, 659.25, 783.99]
          : [523.25, 659.25, 783.99, 1046.5];
        notes.forEach((n, idx) => {
          _playTone(ctx, n, idx * 0.14, 1.15, g * (idx === notes.length - 1 ? 0.95 : 0.7), "sine");
        });
      }
    } catch (_err) {
      api()?.play_chime(kind);
    }
  }

  // ==================== UI CUSTOMIZATION ====================
  function renderThemePresetGrids() {
    const markup = THEME_PRESETS.map((p) => `
      <button type="button" class="theme-preset-card" data-theme-opt="${esc(p.id)}">
        <span class="preset-swatches" aria-hidden="true">
          <span></span><span></span><span></span><span></span><span></span>
        </span>
        <span class="preset-name">${esc(p.label)}</span>
      </button>
    `).join("");
    const popGrid = $("#popover-theme-grid");
    const setGrid = $("#settings-theme-grid");
    if (popGrid) popGrid.innerHTML = markup;
    if (setGrid) setGrid.innerHTML = markup;
  }

  function initDialTicks() {
    const group = $("#ring-ticks");
    if (!group || group.childElementCount > 0) return;
    const ns = "http://www.w3.org/2000/svg";
    const cx = 116;
    const cy = 116;
    for (let i = 0; i < 60; i++) {
      const major = i % 5 === 0;
      const angle = (i / 60) * Math.PI * 2;
      const rOuter = 113;
      const rInner = major ? 107.5 : 110;
      const line = document.createElementNS(ns, "line");
      line.setAttribute("x1", (cx + rInner * Math.cos(angle)).toFixed(2));
      line.setAttribute("y1", (cy + rInner * Math.sin(angle)).toFixed(2));
      line.setAttribute("x2", (cx + rOuter * Math.cos(angle)).toFixed(2));
      line.setAttribute("y2", (cy + rOuter * Math.sin(angle)).toFixed(2));
      if (major) line.setAttribute("class", "major");
      group.appendChild(line);
    }
  }

  function applyCustomization(settings) {
    if (!settings) return;
    const root = document.documentElement;
    const accent = normalizeAccent(settings.ui_accent);
    root.dataset.accent = accent;
    root.dataset.density = settings.ui_density || "comfortable";
    root.dataset.fontScale = settings.ui_font_scale || "md";
    root.dataset.radius = settings.ui_radius || "soft";
    root.dataset.ambient = settings.ui_ambient_glow === false ? "0" : "1";

    for (const sw of $$("[data-accent-opt].swatch")) {
      sw.classList.toggle("active", sw.dataset.accentOpt === accent);
    }
    const popAccLbl = $("#popover-accent-label");
    if (popAccLbl) popAccLbl.textContent = ACCENT_LABELS[accent] || "За темою";

    for (const btn of $$("#settings-density-seg .seg-btn")) {
      btn.classList.toggle("active", btn.dataset.densityOpt === root.dataset.density);
    }
    for (const btn of $$("#settings-font-seg .seg-btn")) {
      btn.classList.toggle("active", btn.dataset.fontOpt === root.dataset.fontScale);
    }
    for (const btn of $$("#settings-radius-seg .seg-btn")) {
      btn.classList.toggle("active", btn.dataset.radiusOpt === root.dataset.radius);
    }

    const amb = $("#settings-ambient");
    if (amb) amb.checked = settings.ui_ambient_glow !== false;
    const popAmb = $("#popover-ambient");
    if (popAmb) popAmb.checked = settings.ui_ambient_glow !== false;

    const glassMode = settings.ui_glass_mode === "liquid" ? "liquid" : "standard";
    root.dataset.glass = glassMode;
    const sg = $("#settings-liquid-glass");
    const pg = $("#popover-liquid-glass");
    if (sg) sg.checked = glassMode === "liquid";
    if (pg) pg.checked = glassMode === "liquid";

    if (settings.roadmap_view_mode === "map" || settings.roadmap_view_mode === "list") {
      state.roadmapViewMode = settings.roadmap_view_mode;
      syncRoadmapViewModeUI();
    }

    applyWallpaperVisual(state.wallpaperDataUrl, settings);

    const snd = $("#settings-sound");
    if (snd) snd.checked = settings.sound_enabled !== false;
    const sp = $("#settings-sound-preset");
    if (sp) sp.value = settings.sound_preset || "chime";
    const sv = $("#settings-sound-volume");
    const svl = $("#settings-sound-volume-label");
    const volVal = Number(settings.sound_volume ?? 70);
    if (sv) sv.value = String(volVal);
    if (svl) svl.textContent = `${volVal}%`;
  }

  function applyWallpaperVisual(dataUrl, settings) {
    const root = document.documentElement;
    const imgEl = $("#wallpaper-img");
    const hasWp = Boolean(dataUrl);
    if (imgEl) {
      imgEl.style.backgroundImage = hasWp ? `url("${dataUrl}")` : "none";
    }
    root.dataset.hasWallpaper = hasWp ? "1" : "0";

    const dim = Math.max(0, Math.min(85, Number(settings?.bg_wallpaper_dim ?? 48)));
    const blur = Math.max(0, Math.min(24, Number(settings?.bg_wallpaper_blur ?? 4)));
    root.style.setProperty("--wallpaper-dim", `${dim}%`);
    root.style.setProperty("--wallpaper-blur", `${blur}px`);

    for (const id of ["#btn-clear-wallpaper", "#btn-settings-clear-wallpaper", "#popover-wallpaper-sliders", "#settings-wallpaper-sliders"]) {
      const el = $(id);
      if (el) el.classList.toggle("hidden", !hasWp);
    }
    const pDim = $("#popover-wallpaper-dim");
    const sDim = $("#settings-wallpaper-dim");
    const pDimV = $("#popover-wallpaper-dim-val");
    const sDimV = $("#settings-wallpaper-dim-val");
    if (pDim && document.activeElement !== pDim) pDim.value = String(dim);
    if (sDim && document.activeElement !== sDim) sDim.value = String(dim);
    if (pDimV) pDimV.textContent = `${dim}%`;
    if (sDimV) sDimV.textContent = `${dim}%`;

    const pBlur = $("#popover-wallpaper-blur");
    const sBlur = $("#settings-wallpaper-blur");
    const pBlurV = $("#popover-wallpaper-blur-val");
    const sBlurV = $("#settings-wallpaper-blur-val");
    if (pBlur && document.activeElement !== pBlur) pBlur.value = String(blur);
    if (sBlur && document.activeElement !== sBlur) sBlur.value = String(blur);
    if (pBlurV) pBlurV.textContent = `${blur}px`;
    if (sBlurV) sBlurV.textContent = `${blur}px`;
  }

  async function savePreference(partial) {
    if (!state.boot) return;
    Object.assign(state.boot.settings, partial);
    applyCustomization(state.boot.settings);
    if (partial.theme) applyTheme(partial.theme, false);
    if (api()?.update_preferences) {
      await api().update_preferences(partial);
    }
  }

  function switchSettingsTab(tabKey) {
    for (const btn of $$("#settings-tabs .seg-btn")) {
      const active = btn.dataset.settingsTab === tabKey;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    }
    $("#settings-tab-appearance").classList.toggle("hidden", tabKey !== "appearance");
    $("#settings-tab-schedule").classList.toggle("hidden", tabKey !== "schedule");
    $("#settings-tab-backup").classList.toggle("hidden", tabKey !== "backup");
    if (tabKey === "schedule") renderScheduleEditor();
  }

  // ==================== FLOATING MUSIC PLAYER ====================
  function parseMusicUrl(raw) {
    let url = String(raw || "").trim();
    if (!url) return null;
    if (!/^https?:\/\//i.test(url)) url = `https://${url}`;

    let parsed;
    try {
      parsed = new URL(url);
    } catch (_e) {
      return null;
    }

    const host = parsed.hostname.replace(/^www\./, "").toLowerCase();

    // YouTube videos / live / shorts / music.youtube.com
    if (host === "youtube.com" || host === "m.youtube.com" || host === "music.youtube.com" || host === "youtu.be") {
      let videoId = "";
      const listId = parsed.searchParams.get("list") || "";
      if (host === "youtu.be") {
        videoId = parsed.pathname.slice(1).split("/")[0];
      } else if (parsed.pathname.startsWith("/watch")) {
        videoId = parsed.searchParams.get("v") || "";
      } else if (parsed.pathname.startsWith("/live/")) {
        videoId = parsed.pathname.split("/")[2] || "";
      } else if (parsed.pathname.startsWith("/shorts/")) {
        videoId = parsed.pathname.split("/")[2] || "";
      } else if (parsed.pathname.startsWith("/embed/")) {
        videoId = parsed.pathname.split("/")[2] || "";
      } else if (parsed.pathname.startsWith("/playlist") && listId) {
        return {
          mode: "iframe",
          sourceUrl: url,
          embedUrl: `https://www.youtube-nocookie.com/embed/videoseries?list=${encodeURIComponent(listId)}&autoplay=1&rel=0`,
          defaultTitle: "YouTube Плейлист",
        };
      }
      if (videoId) {
        const listParam = listId ? `&list=${encodeURIComponent(listId)}` : "";
        return {
          mode: "iframe",
          sourceUrl: url,
          embedUrl: `https://www.youtube-nocookie.com/embed/${encodeURIComponent(videoId)}?autoplay=1&rel=0&modestbranding=1${listParam}`,
          defaultTitle: "YouTube Фокус",
        };
      }
    }

    // Spotify track / playlist / album / episode
    if (host === "open.spotify.com") {
      const m = parsed.pathname.match(/^\/(track|playlist|album|episode|show)\/([A-Za-z0-9]+)/);
      if (m) {
        return {
          mode: "iframe",
          sourceUrl: url,
          embedUrl: `https://open.spotify.com/embed/${m[1]}/${m[2]}?utm_source=generator&theme=0`,
          defaultTitle: "Spotify",
        };
      }
    }

    // Direct audio / radio stream
    return {
      mode: "audio",
      sourceUrl: url,
      embedUrl: url,
      defaultTitle: host,
    };
  }

  // ==================== FLOWING CANVAS SOUND WAVE ====================
  const waveState = {
    rafId: null,
    phase: 0,
    amp: 0.12,
  };

  function drawAudioWave() {
    const canvas = $("#audio-wave-canvas");
    if (document.hidden || !canvas || !state.music.open || state.music.minimized || state.music.mode !== "audio") {
      waveState.rafId = null;
      return;
    }

    const dpr = window.devicePixelRatio || 1;
    const width = Math.max(180, canvas.clientWidth || 300);
    const height = Math.max(60, canvas.clientHeight || 76);
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }

    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const targetAmp = state.music.playing ? 1.0 : 0.22;
    waveState.amp += (targetAmp - waveState.amp) * 0.14;
    waveState.phase += state.music.playing ? 0.085 : 0.025;

    // Resolve real hex/rgb color because Canvas 2D cannot parse CSS light-dark()
    const accentProbe = $("#btn-music-play-url") || document.body;
    const accent = getComputedStyle(accentProbe).backgroundColor || "#53B8B2";
    const midY = height / 2;

    const layers = [
      { freq: 0.025, speed: 1.0, scale: 0.96, alpha: 0.96, lineWidth: 2.6 },
      { freq: 0.038, speed: -1.35, scale: 0.62, alpha: 0.56, lineWidth: 1.9 },
      { freq: 0.017, speed: 0.65, scale: 0.72, alpha: 0.34, lineWidth: 1.5 },
    ];

    for (const layer of layers) {
      ctx.beginPath();
      ctx.strokeStyle = accent;
      ctx.globalAlpha = layer.alpha;
      ctx.lineWidth = layer.lineWidth;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      const maxAmp = (height * 0.38) * layer.scale * waveState.amp;
      for (let x = 0; x <= width; x += 2) {
        const t = x / width;
        // Smooth Hann-style envelope so waves taper softly at both edges
        const env = Math.pow(Math.sin(Math.PI * t), 1.35);
        const y = midY
          + Math.sin(x * layer.freq + waveState.phase * layer.speed) * maxAmp * env
          + Math.sin(x * layer.freq * 1.9 - waveState.phase * 0.6) * (maxAmp * 0.24) * env;
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    waveState.rafId = requestAnimationFrame(drawAudioWave);
  }

  function startAudioWaveLoop() {
    if (waveState.rafId !== null) return;
    waveState.rafId = requestAnimationFrame(drawAudioWave);
  }

  function stopAudioWaveLoop() {
    if (waveState.rafId !== null) {
      cancelAnimationFrame(waveState.rafId);
      waveState.rafId = null;
    }
  }

  // ==================== CELEBRATION SPARKLE BURST ====================
  function spawnCelebrationBurst(originEl = null) {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const layer = $("#celebration-layer");
    if (!layer) return;

    let cx = window.innerWidth / 2;
    let cy = window.innerHeight / 2;
    if (originEl && originEl.getBoundingClientRect) {
      const r = originEl.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        cx = r.left + r.width / 2;
        cy = r.top + r.height / 2;
      }
    }

    const count = 14;
    for (let i = 0; i < count; i++) {
      const p = document.createElement("span");
      p.className = `sparkle ${i % 2 === 0 ? "sage" : ""} ${i % 3 === 0 ? "diamond" : ""}`;
      const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.3;
      const dist = 42 + Math.random() * 68;
      p.style.left = `${cx}px`;
      p.style.top = `${cy}px`;
      p.style.setProperty("--dx", `${Math.cos(angle) * dist}px`);
      p.style.setProperty("--dy", `${Math.sin(angle) * dist - 14}px`);
      layer.appendChild(p);
      setTimeout(() => p.remove(), 900);
    }
  }

  function pulseBarShimmer(el) {
    if (!el) return;
    el.classList.remove("bar-shimmer");
    void el.offsetWidth;
    el.classList.add("bar-shimmer");
  }

  function updateMusicVisualState() {
    const active = state.music.playing;
    $("#music-disc").classList.toggle("spinning", active);
    const pillDisc = $("#music-pill-disc");
    if (pillDisc) pillDisc.classList.toggle("spinning", active);

    $("#music-header-wave").classList.toggle("active", active);
    $("#sidebar-music-wave").classList.toggle("active", active);
    const pillWave = $("#music-pill-wave");
    if (pillWave) pillWave.classList.toggle("active", active);

    $("#music-active-title").textContent = state.music.currentTitle;
    $("#music-mini-title").textContent = state.music.currentTitle;
    $("#audio-now-title").textContent = state.music.currentTitle;
    $("#btn-audio-toggle").textContent = active ? "Пауза" : "Грати";

    if (state.music.open && !state.music.minimized && state.music.mode === "audio") {
      startAudioWaveLoop();
    } else {
      stopAudioWaveLoop();
    }
  }

  let pendingRenameStation = null;

  function openRenameStationDialog({ stationId = null, currentName = "", newUrl = null }) {
    pendingRenameStation = { stationId, newUrl };
    $("#dlg-rename-station-title").textContent = newUrl ? "Зберегти сет / станцію" : "Перейменувати сет / станцію";
    $("#rs-name").value = currentName || "";
    const dlg = $("#dialog-rename-station");
    dlg.returnValue = "";
    dlg.showModal();
  }

  function renderMusicStations() {
    const wrap = $("#music-stations");
    const stations = (state.boot && state.boot.settings.music_stations) || [];
    wrap.innerHTML = stations.map((s) => `
      <span class="station-pill ${state.music.currentUrl === s.url ? "active" : ""}" data-station-url="${esc(s.url)}" data-station-name="${esc(s.name)}">
        <span class="station-play-lbl">${esc(s.name)}</span>
        <button type="button" class="station-edit" data-edit-station="${esc(s.id)}" title="Перейменувати" aria-label="Перейменувати ${esc(s.name)}">✎</button>
        <button type="button" class="station-del" data-del-station="${esc(s.id)}" title="Видалити станцію" aria-label="Видалити ${esc(s.name)}">×</button>
      </span>
    `).join("");
  }

  function clampMusicWindowToViewport() {
    const win = $("#music-floating");
    if (win.classList.contains("hidden")) return;
    if (win.style.left === "" || win.style.left === "auto") return;
    const rect = win.getBoundingClientRect();
    const maxX = Math.max(8, window.innerWidth - rect.width - 8);
    const maxY = Math.max(8, window.innerHeight - rect.height - 8);
    const nextX = Math.max(8, Math.min(maxX, rect.left));
    const nextY = Math.max(8, Math.min(maxY, rect.top));
    win.style.left = `${nextX}px`;
    win.style.top = `${nextY}px`;
  }

  function openMusicWindow() {
    const el = $("#music-floating");
    el.classList.remove("hidden", "minimized");
    $("#music-mini-pill").classList.add("hidden");
    state.music.open = true;
    state.music.minimized = false;
    renderMusicStations();
    updateMusicVisualState();
    requestAnimationFrame(clampMusicWindowToViewport);
  }

  function minimizeMusicWindow() {
    const el = $("#music-floating");
    el.classList.add("minimized");
    $("#music-mini-pill").classList.remove("hidden");
    state.music.minimized = true;
    stopAudioWaveLoop();
    requestAnimationFrame(clampMusicWindowToViewport);
  }

  function stopAndCloseMusicWindow() {
    const iframe = $("#music-iframe");
    const audio = $("#music-audio");
    iframe.src = "about:blank";
    iframe.classList.add("hidden");
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
    $("#music-audio-box").classList.add("hidden");
    $("#music-empty").classList.remove("hidden");

    const el = $("#music-floating");
    el.classList.add("hidden");
    el.classList.remove("minimized");
    $("#music-mini-pill").classList.add("hidden");

    state.music.open = false;
    state.music.minimized = false;
    state.music.playing = false;
    state.music.mode = "idle";
    state.music.currentUrl = "";
    state.music.currentTitle = "Музика для фокусу";
    updateMusicVisualState();
  }

  function playMusicUrl(rawUrl, titleOverride = "") {
    const info = parseMusicUrl(rawUrl);
    if (!info) {
      showToast("Вставте коректне посилання (YouTube, Spotify або MP3-потік).", "error");
      return;
    }

    openMusicWindow();
    const iframe = $("#music-iframe");
    const audio = $("#music-audio");
    const empty = $("#music-empty");
    const audioBox = $("#music-audio-box");

    empty.classList.add("hidden");
    $("#music-url-input").value = info.sourceUrl;
    state.music.currentUrl = info.sourceUrl;
    state.music.currentTitle = titleOverride || info.defaultTitle;
    state.music.mode = info.mode;

    if (info.mode === "iframe") {
      audio.pause();
      audioBox.classList.add("hidden");
      iframe.classList.remove("hidden");
      iframe.src = info.embedUrl;
      state.music.playing = true;
    } else {
      iframe.src = "about:blank";
      iframe.classList.add("hidden");
      audioBox.classList.remove("hidden");
      audio.volume = Number($("#audio-volume").value || 65) / 100;
      audio.src = info.embedUrl;
      audio.play().then(() => {
        state.music.playing = true;
        updateMusicVisualState();
      }).catch(() => {
        state.music.playing = false;
        updateMusicVisualState();
        showToast("Не вдалося запустити потік. Перевірте URL або з’єднання.", "error");
      });
      state.music.playing = true;
    }

    renderMusicStations();
    updateMusicVisualState();
    api()?.save_music_stations(state.boot.settings.music_stations || [], info.sourceUrl);
  }

  function setupMusicDragging() {
    const win = $("#music-floating");
    const handles = [$("#music-drag-handle"), $("#music-mini-pill")];

    for (const handle of handles) {
      if (!handle) continue;
      let dragging = false;
      let moved = false;
      let startX = 0;
      let startY = 0;
      let offsetX = 0;
      let offsetY = 0;

      handle.addEventListener("pointerdown", (e) => {
        if (e.target.closest("button")) return;
        dragging = true;
        moved = false;
        startX = e.clientX;
        startY = e.clientY;
        const rect = win.getBoundingClientRect();
        offsetX = e.clientX - rect.left;
        offsetY = e.clientY - rect.top;
        win.style.left = `${rect.left}px`;
        win.style.top = `${rect.top}px`;
        win.style.right = "auto";
        win.style.bottom = "auto";
        win.classList.add("dragging");
        try {
          handle.setPointerCapture(e.pointerId);
        } catch (_err) {
          // ignore if capture unavailable
        }
      });

      handle.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        if (Math.hypot(e.clientX - startX, e.clientY - startY) > 5) {
          moved = true;
        }
        const maxX = Math.max(8, window.innerWidth - win.offsetWidth - 8);
        const maxY = Math.max(8, window.innerHeight - win.offsetHeight - 8);
        const x = Math.max(8, Math.min(maxX, e.clientX - offsetX));
        const y = Math.max(8, Math.min(maxY, e.clientY - offsetY));
        win.style.left = `${x}px`;
        win.style.top = `${y}px`;
      });

      const stopDrag = () => {
        if (!dragging) return;
        dragging = false;
        win.classList.remove("dragging");
        // Click (without drag) on minimized pill expands the player
        if (handle.id === "music-mini-pill" && !moved) {
          openMusicWindow();
        }
      };
      handle.addEventListener("pointerup", stopDrag);
      handle.addEventListener("pointercancel", stopDrag);
    }

    // Keyboard activation for minimized pill
    $("#music-mini-pill").addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openMusicWindow();
      }
    });

    window.addEventListener("resize", clampMusicWindowToViewport);
  }

  // Fallback light-dismiss for <dialog closedby="any">
  function setupDialogLightDismiss() {
    if ("closedBy" in HTMLDialogElement.prototype) return;
    const isOutside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of $$('dialog[closedby="any"]')) {
      let downOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        downOutside = isOutside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (downOutside && isOutside(e, dialog)) dialog.close();
      });
    }
  }

  function openConfirm(title, text, okLabel = "Підтвердити") {
    return new Promise((resolve) => {
      const dlg = $("#dialog-confirm");
      $("#dlg-confirm-title").textContent = title;
      $("#dlg-confirm-text").textContent = text;
      $("#dlg-confirm-ok").textContent = okLabel;
      dlg.returnValue = "";
      const onClose = () => {
        const accepted = dlg.returnValue === "confirm";
        dlg.returnValue = "";
        dlg.removeEventListener("close", onClose);
        resolve(accepted);
      };
      dlg.addEventListener("close", onClose);
      dlg.showModal();
    });
  }

  // Theme & Atmosphere management (persisted exclusively in SQLite)
  function applyTheme(theme, persist = false) {
    const mode = normalizeTheme(theme);
    const metaContent = mode === "warm-paper" ? "light" : "dark";
    document.documentElement.dataset.theme = mode;
    const meta = $('meta[name="color-scheme"]');
    if (meta) meta.content = metaContent;

    const preset = THEME_PRESETS.find((p) => p.id === mode);
    const label = preset ? preset.label : mode;
    const popLbl = $("#popover-active-theme-label");
    const setLbl = $("#settings-active-theme-name");
    if (popLbl) popLbl.textContent = label;
    if (setLbl) setLbl.textContent = label;

    for (const card of $$("[data-theme-opt]")) {
      card.classList.toggle("active", card.dataset.themeOpt === mode);
    }

    if (state.boot) state.boot.settings.theme = mode;
    if (persist && api()) {
      api().set_theme(mode).catch(() => {});
    }
  }

  // Navigation (lazy-renders only dirty views)
  function switchView(name) {
    state.activeView = name;
    for (const btn of $$(".nav-item")) {
      const isActive = btn.dataset.view === name;
      btn.classList.toggle("active", isActive);
      if (isActive) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    }
    for (const sec of $$(".view")) {
      sec.classList.toggle("active", sec.id === `view-${name}`);
    }
    renderViewIfNeeded(name);
    $("#main-scroll").scrollTop = 0;
  }

  // Helpers for topics (O(1) lookup via Map index)
  function allTopicsFlat() {
    return Array.from(state.topicById.values());
  }

  function findTopic(topicId) {
    return state.topicById.get(Number(topicId)) || null;
  }

  function getPreset(key) {
    return state.boot.presets.find((p) => p.key === key) || state.boot.presets[0];
  }

  // ==================== RENDER: TODAY ====================
  function renderToday() {
    const b = state.boot;
    $("#today-date").textContent = b.today.formatted;

    const rolePill = $("#pill-day-role");
    rolePill.textContent = b.today.role_label;
    rolePill.className = "pill " + (
      b.today.role === "work_rest" ? "pill-slate" :
      b.today.role === "recovery" ? "pill-purple" : "pill-accent"
    );

    const minPill = $("#pill-today-min");
    const credited = Boolean(b.today.credited);
    if (credited && b.streak.today_minutes > 0) {
      minPill.textContent = `✓ Зараховано (${b.streak.today_minutes} хв)`;
    } else if (credited) {
      minPill.textContent = "✓ День зараховано";
    } else {
      minPill.textContent = `Сьогодні: ${b.streak.today_minutes} хв`;
    }
    minPill.className = `pill tabular ${credited ? "pill-success" : "pill-slate"}`;

    $("#pill-streak").textContent = `Серія: ${b.streak.current} дн.`;

    // Banners
    const nmt = b.never_miss_twice;
    $("#banner-nmt").classList.toggle("hidden", !nmt.show);
    if (nmt.show) {
      $("#nmt-title").textContent = nmt.title;
      $("#nmt-message").textContent = nmt.message;
    }

    const isRest = b.today.role === "work_rest";
    const isRecovery = b.today.role === "recovery";
    $("#banner-rest").classList.toggle("hidden", !isRest);
    $("#banner-recovery").classList.toggle("hidden", !isRecovery);

    if (isRest) {
      const show = state.showTimerOnRest || state.timer.running;
      $("#timer-card").classList.toggle("hidden", !show);
      $("#btn-toggle-rest-timer").textContent = show ? "Сховати таймер" : "Показати таймер";
    } else {
      $("#timer-card").classList.remove("hidden");
    }

    // Default recovery preset on recovery days when idle; fall back to min_20 on study days
    if (isRecovery && !state.timer.running && state.timer.elapsedFocusSec === 0 && state.timer.presetKey === "min_20") {
      applyPreset("recovery_15", false);
    } else if (!isRecovery && !state.timer.running && state.timer.elapsedFocusSec === 0 && state.timer.presetKey === "recovery_15") {
      applyPreset("min_20", false);
    }

    // First step
    const stepText = (b.current_next_step || "").trim();
    $("#first-step-display").textContent = stepText || (
      "Обери один найменший крок — наприклад, відкрити першу тему Етапу 0 і запустити 20-хвилинний мінімум."
    );

    // Progress
    const jr = b.progress.job_ready;
    const ov = b.progress.overall;
    $("#jr-pct").textContent = `${jr.percent}%`;
    $("#jr-bar").style.width = `${jr.percent}%`;
    $("#jr-meta").textContent =
      `${jr.done} із ${jr.total} тем · Мініпроєкти: ${jr.mini_projects_done}/${jr.mini_projects_total} · На практиці: ${jr.verified}`;

    $("#ov-pct").textContent = `${ov.percent}%`;
    $("#ov-bar").style.width = `${ov.percent}%`;
    $("#ov-meta").textContent =
      `${ov.done} із ${ov.total} тем · Мініпроєкти: ${ov.mini_projects_done}/${ov.mini_projects_total} · В процесі: ${ov.in_progress}`;

    // Timer presets & topic options
    renderTimerPresets();
    renderTimerTopics();
    renderTimerVisual();

    // Mini week strip
    const w = b.week;
    const totalStudy = w.study_days_total ?? b.schedule_summary?.study_days_per_week ?? 4;
    const isDefaultSched = b.schedule_summary?.is_default !== false;
    $("#mini-week-summary").textContent = `${w.done_count} / ${totalStudy} навч. днів`;
    const grid = $("#mini-week-grid");
    grid.innerHTML = w.days.map((d) => {
      let dotClass = "";
      if (d.status === "work_rest") dotClass = "outline";
      else if (d.status === "recovery_rest") dotClass = "outline-purple";
      else if (d.status === "recovery_light") dotClass = "recovery-light";
      else if (d.status === "done_target") dotClass = "done-target";
      else if (d.status === "done_min") dotClass = "done-min";
      else if (d.status === "partial" || d.status === "missed_soft") dotClass = "partial";
      else if (d.status === "pending_today") dotClass = "pending-today";

      const restLbl = isDefaultSched ? "зміна" : "вих.";
      const sub = d.minutes > 0 ? `${d.minutes}м` : (d.role === "work_rest" ? restLbl : (d.role === "recovery" ? "відн." : "—"));
      return `
        <button type="button" class="mini-day ${d.is_today ? "today" : ""}" data-jump-day="${esc(d.iso)}" title="${esc(d.full_date)} · ${esc(d.label)}">
          <span class="mini-day-wd">${esc(d.weekday_short)}</span>
          <span class="mini-day-dot ${dotClass}"></span>
          <span class="mini-day-sub tabular">${esc(sub)}</span>
        </button>
      `;
    }).join("");
  }

  function renderTimerPresets() {
    const isRecovery = state.boot.today.role === "recovery";
    const visible = state.boot.presets.filter((p) => !p.is_recovery || isRecovery);
    const wrap = $("#timer-presets");
    wrap.innerHTML = visible.map((p) => `
      <button type="button" class="seg-btn ${p.key === state.timer.presetKey ? "active" : ""}" data-preset="${esc(p.key)}">
        ${esc(p.label)}
      </button>
    `).join("");
  }

  function renderTimerTopics() {
    const select = $("#timer-topic-select");
    const prev = select.value;
    const topics = allTopicsFlat().sort((a, b) => {
      const rank = (s) => s === "in_progress" ? 0 : (s === "not_started" ? 1 : 2);
      const r = rank(a.status) - rank(b.status);
      if (r !== 0) return r;
      if (a.stage_sort_order !== b.stage_sort_order) return a.stage_sort_order - b.stage_sort_order;
      return a.sort_order - b.sort_order;
    });

    select.innerHTML = `<option value="">Без прив’язки до конкретної теми</option>` +
      topics.map((t) => {
        const prefix = t.is_mini_project ? "★ " : (t.status === "in_progress" ? "▸ " : "");
        return `<option value="${t.id}">[Етап ${esc(t.stage_code)}] ${prefix}${esc(t.title)}</option>`;
      }).join("");

    if (prev && select.querySelector(`option[value="${CSS.escape(prev)}"]`)) {
      select.value = prev;
    }
  }

  function applyPreset(key, render = true) {
    stopTimerLoop();
    const preset = getPreset(key);
    state.timer.presetKey = preset.key;
    state.timer.phase = "focus";
    state.timer.totalSec = preset.focus_minutes * 60;
    state.timer.remainingSec = state.timer.totalSec;
    state.timer.elapsedFocusSec = 0;
    state.timer.running = false;
    state.timer.startedAtIso = "";
    if (render) {
      renderTimerPresets();
      renderTimerVisual();
    }
  }

  function startBreak(minutes) {
    stopTimerLoop();
    state.timer.phase = "break";
    state.timer.totalSec = Math.max(60, minutes * 60);
    state.timer.remainingSec = state.timer.totalSec;
    state.timer.running = true;
    state.timer.lastTickMs = performance.now();
    renderTimerVisual();
    runTimerLoop();
  }

  function stopTimerLoop() {
    if (state.timer.rafId !== null) {
      clearInterval(state.timer.rafId);
      state.timer.rafId = null;
    }
  }

  function runTimerLoop() {
    stopTimerLoop();
    state.timer.rafId = setInterval(() => {
      if (!state.timer.running) return;
      const now = performance.now();
      const dt = Math.max(0, (now - state.timer.lastTickMs) / 1000);
      state.timer.lastTickMs = now;
      state.timer.remainingSec = Math.max(0, state.timer.remainingSec - dt);
      if (state.timer.phase === "focus") {
        state.timer.elapsedFocusSec += dt;
      }
      renderTimerVisual();

      if (state.timer.remainingSec <= 0) {
        stopTimerLoop();
        state.timer.running = false;
        if (state.timer.phase === "break") {
          playTimerChime("break");
          applyPreset(state.timer.presetKey, true);
          showToast("Перерва завершена — можна продовжувати або відпочивати!", "success");
          return;
        }
        const preset = getPreset(state.timer.presetKey);
        const topicVal = $("#timer-topic-select").value;
        const payload = {
          duration_minutes: preset.focus_minutes,
          mode: preset.key,
          topic_id: topicVal ? Number(topicVal) : null,
          started_at: state.timer.startedAtIso || new Date().toISOString().slice(0, 19),
          is_recovery_mode: preset.is_recovery || state.boot.today.role === "recovery",
          break_minutes: preset.break_minutes,
        };
        applyPreset(state.timer.presetKey, true);
        openSessionCompleteDialog(payload);
      }
    }, 250);
  }

  function toggleTimer() {
    if (state.timer.running) {
      const now = performance.now();
      const dt = Math.max(0, (now - state.timer.lastTickMs) / 1000);
      state.timer.remainingSec = Math.max(0, state.timer.remainingSec - dt);
      if (state.timer.phase === "focus") state.timer.elapsedFocusSec += dt;
      state.timer.running = false;
      stopTimerLoop();
    } else {
      if (!state.timer.startedAtIso && state.timer.phase === "focus") {
        state.timer.startedAtIso = new Date().toISOString().slice(0, 19);
      }
      state.timer.running = true;
      state.timer.lastTickMs = performance.now();
      runTimerLoop();
    }
    renderTimerVisual();
  }

  function finishTimerEarly() {
    if (state.timer.running) {
      const dt = Math.max(0, (performance.now() - state.timer.lastTickMs) / 1000);
      if (state.timer.phase === "focus") state.timer.elapsedFocusSec += dt;
      state.timer.running = false;
      stopTimerLoop();
    }
    const mins = Math.max(1, Math.round(state.timer.elapsedFocusSec / 60));
    const preset = getPreset(state.timer.presetKey);
    const topicVal = $("#timer-topic-select").value;
    const payload = {
      duration_minutes: mins,
      mode: preset.key,
      topic_id: topicVal ? Number(topicVal) : null,
      started_at: state.timer.startedAtIso || new Date().toISOString().slice(0, 19),
      is_recovery_mode: preset.is_recovery || state.boot.today.role === "recovery",
      break_minutes: 0,
    };
    applyPreset(state.timer.presetKey, true);
    openSessionCompleteDialog(payload);
  }

  function renderTimerVisual() {
    const t = state.timer;
    const preset = getPreset(t.presetKey);
    const rem = Math.max(0, Math.round(t.remainingSec));
    const mm = String(Math.floor(rem / 60)).padStart(2, "0");
    const ss = String(rem % 60).padStart(2, "0");
    $("#timer-clock").textContent = `${mm}:${ss}`;

    const ratio = t.totalSec > 0 ? Math.max(0, Math.min(1, 1 - t.remainingSec / t.totalSec)) : 0;
    const offset = RING_CIRCUMFERENCE * (1 - ratio);
    const progressEl = $("#ring-progress");
    const tipEl = $("#ring-tip");
    progressEl.style.strokeDasharray = `${RING_CIRCUMFERENCE}`;
    progressEl.style.strokeDashoffset = `${offset}`;

    if (tipEl) {
      const angle = ratio * Math.PI * 2;
      tipEl.setAttribute("cx", String(116 + RING_RADIUS * Math.cos(angle)));
      tipEl.setAttribute("cy", String(116 + RING_RADIUS * Math.sin(angle)));
    }

    const wrap = $(".ring-wrap");
    wrap.classList.toggle("is-running", t.running);
    wrap.classList.toggle("has-progress", ratio > 0.002);
    $("#btn-timer-toggle").classList.toggle("is-running", t.running);
    const phasePill = $("#timer-phase-pill");
    if (t.phase === "break") {
      wrap.dataset.tone = "success";
      phasePill.textContent = "Перерва";
      phasePill.className = "pill pill-success";
      $("#timer-sub").textContent = "ВІДПОЧИНОК";
    } else if (preset.is_recovery) {
      wrap.dataset.tone = "purple";
      phasePill.textContent = "Легкий режим";
      phasePill.className = "pill pill-purple";
      $("#timer-sub").textContent = `ВІДНОВЛЕННЯ · ${preset.focus_minutes} ХВ`;
    } else {
      wrap.dataset.tone = "accent";
      phasePill.textContent = t.running ? "В процесі" : "Фокус";
      phasePill.className = "pill pill-accent";
      $("#timer-sub").textContent = `ФОКУС · ${preset.short_label.toUpperCase()}`;
    }

    $("#timer-desc").textContent = preset.description;
    $("#btn-timer-toggle").textContent = t.running ? "Пауза" : (t.elapsedFocusSec > 0 ? "Продовжити" : "Старт фокусу");
    $("#btn-timer-finish").disabled = !(t.phase === "focus" && t.elapsedFocusSec >= 60);
  }

  function openSessionCompleteDialog(payload) {
    playTimerChime("focus");
    state.pendingSession = payload;
    $("#dlg-session-badge").textContent = `✓ Зараховано ${payload.duration_minutes} хв`;
    $("#sc-win").value = "";
    $("#sc-next").value = "";

    const topic = payload.topic_id ? findTopic(payload.topic_id) : null;
    const wrap = $("#sc-topic-status-wrap");
    if (topic) {
      wrap.classList.remove("hidden");
      $("#sc-topic-status-label").textContent = `Статус теми «${topic.title}»`;
      const sel = $("#sc-topic-status");
      sel.innerHTML = state.boot.status_order.map((s) =>
        `<option value="${s}" ${s === topic.status ? "selected" : ""}>${esc(state.boot.status_labels[s])}</option>`
      ).join("");
    } else {
      wrap.classList.add("hidden");
    }

    $("#sc-save-btn").textContent = payload.break_minutes > 0
      ? `Зберегти і перерва (${payload.break_minutes} хв)`
      : "Зберегти сесію";

    const dlg = $("#dialog-session-complete");
    dlg.returnValue = "";
    dlg.showModal();
  }

  // ==================== RENDER: ROADMAP ====================
  function topicMatches(stage, topic) {
    if (state.roadmapFilter === "job_ready" && !stage.is_job_ready_stage) return false;
    if (state.roadmapFilter === "mini" && !topic.is_mini_project) return false;
    if (state.roadmapFilter === "in_progress" && topic.status !== "in_progress") return false;
    if (state.roadmapFilter === "not_started" && topic.status !== "not_started") return false;

    const q = state.roadmapSearch.trim().toLowerCase();
    if (q) {
      const hay = `${stage.title} ${topic.title} ${topic.notes} ${topic.links}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }

  function setRoadmapViewMode(mode) {
    state.roadmapViewMode = mode === "map" ? "map" : "list";
    syncRoadmapViewModeUI();
    renderRoadmap();
    if (state.boot) {
      savePreference({ roadmap_view_mode: state.roadmapViewMode });
    }
  }

  function syncRoadmapViewModeUI() {
    const isMap = state.roadmapViewMode === "map";
    for (const btn of $$("#roadmap-view-toggle .seg-btn")) {
      btn.classList.toggle("active", btn.dataset.roadmapMode === state.roadmapViewMode);
    }
    $("#roadmap-accordion")?.classList.toggle("hidden", isMap);
    $("#roadmap-visual-map")?.classList.toggle("hidden", !isMap);
    $("#btn-toggle-all-stages")?.classList.toggle("hidden", isMap);
  }

  function renderRoadmap() {
    syncRoadmapViewModeUI();
    if (state.roadmapViewMode === "map") {
      renderRoadmapVisualMap();
      return;
    }

    const acc = $("#roadmap-accordion");
    const forceExpand = Boolean(state.roadmapSearch.trim()) || state.roadmapFilter !== "all";
    let firstVisibleId = null;
    const htmlParts = [];

    for (const stage of state.boot.stages) {
      const filtered = stage.topics.filter((t) => topicMatches(stage, t));
      if (filtered.length === 0) continue;

      const doneCount = stage.topics.filter((t) => DONE_STATUSES.has(t.status)).length;
      const totalCount = stage.topics.length;
      const pct = totalCount ? Math.round((doneCount / totalCount) * 100) : 0;
      const isOpen = forceExpand || state.openStageCodes.has(String(stage.code));

      const rowsHtml = filtered.map((t) => {
        if (firstVisibleId === null) firstVisibleId = t.id;
        const isDone = DONE_STATUSES.has(t.status);
        const isSelected = t.id === state.selectedTopicId;
        const tags = [];
        if (t.is_mini_project) tags.push(`<span class="pill pill-accent">Мініпроєкт</span>`);
        if (t.is_bonus) tags.push(`<span class="pill pill-subtle">Додатково</span>`);
        if (t.is_custom) tags.push(`<span class="pill pill-purple">Власна</span>`);
        if ((t.notes || "").trim() || (t.links || "").trim()) tags.push(`<span class="pill pill-subtle">Нотатки</span>`);

        const opts = state.boot.status_order.map((s) =>
          `<option value="${s}" ${s === t.status ? "selected" : ""}>${esc(state.boot.status_labels[s])}</option>`
        ).join("");

        return `
          <div class="topic-row ${t.is_mini_project ? "mini" : ""} ${isDone ? "done" : ""} ${isSelected ? "selected" : ""}" data-topic-id="${t.id}">
            <input type="checkbox" class="chk topic-chk" ${isDone ? "checked" : ""} aria-label="Позначити як пройдено: ${esc(t.title)}">
            <div class="topic-main">
              <div class="topic-title">${esc(t.title)}</div>
              ${tags.length ? `<div class="topic-tags">${tags.join("")}</div>` : ""}
            </div>
            <select class="input select topic-status-select" aria-label="Статус теми">${opts}</select>
          </div>
        `;
      }).join("");

      htmlParts.push(`
        <details class="stage-card" data-stage-code="${esc(stage.code)}" ${isOpen ? "open" : ""}>
          <summary class="stage-summary">
            <div class="stage-summary-top">
              <div class="stage-summary-left">
                <svg class="chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M6 9l6 6 6-6"/>
                </svg>
                <span class="stage-name">${esc(stage.title)}</span>
              </div>
              <div class="stage-summary-right">
                ${stage.badge ? `<span class="pill pill-amber">${esc(stage.badge)}</span>` : ""}
                <span class="pill tabular ${totalCount && doneCount === totalCount ? "pill-success" : "pill-slate"}">${doneCount} / ${totalCount}</span>
              </div>
            </div>
            <div class="progress-track progress-track-thin">
              <div class="progress-fill fill-success" style="width: ${pct}%"></div>
            </div>
          </summary>
          <div class="stage-topics">${rowsHtml}</div>
        </details>
      `);
    }

    if (htmlParts.length === 0) {
      acc.innerHTML = `<div class="empty-state"><div class="empty-state-title">Нічого не знайдено</div><div>Спробуй змінити пошуковий запит або фільтр.</div></div>`;
    } else {
      acc.innerHTML = htmlParts.join("");
    }

    syncToggleAllButton();

    if (state.selectedTopicId === null && firstVisibleId !== null) {
      state.selectedTopicId = firstVisibleId;
    }
    renderTopicDetail();
  }

  function renderRoadmapVisualMap() {
    const wrap = $("#roadmap-visual-map");
    if (!wrap) return;
    const RING_R = 17;
    const RING_C = 2 * Math.PI * RING_R;

    const visibleStages = [];
    for (const stage of state.boot.stages) {
      const filtered = stage.topics.filter((t) => topicMatches(stage, t));
      if (filtered.length > 0) visibleStages.push({ stage, filtered });
    }

    if (visibleStages.length === 0) {
      wrap.innerHTML = `<div class="empty-state"><div class="empty-state-title">Нічого не знайдено</div><div>Спробуй змінити пошуковий запит або фільтр.</div></div>`;
      renderTopicDetail();
      return;
    }

    let firstVisibleId = null;
    let lastJrIdx = -1;
    visibleStages.forEach((item, idx) => {
      if (item.stage.is_job_ready_stage) lastJrIdx = idx;
    });

    const parts = [];
    visibleStages.forEach(({ stage, filtered }, idx) => {
      const doneCount = stage.topics.filter((t) => DONE_STATUSES.has(t.status)).length;
      const totalCount = stage.topics.length;
      const pct = totalCount ? Math.round((doneCount / totalCount) * 100) : 0;
      const dashOffset = RING_C * (1 - pct / 100);
      const isComplete = totalCount > 0 && doneCount === totalCount;

      if (idx > 0) {
        const prev = visibleStages[idx - 1].stage;
        const prevActive = prev.topics.some((t) => DONE_STATUSES.has(t.status));
        const dPath = idx % 2 === 1
          ? "M 180 0 C 180 18, 260 16, 260 34"
          : "M 260 0 C 260 18, 180 16, 180 34";
        parts.push(`
          <svg class="map-connector" viewBox="0 0 440 34" preserveAspectRatio="none" data-after-stage="${esc(prev.code)}" aria-hidden="true">
            <path class="map-connector-path ${prevActive ? "active" : ""}" d="${dPath}"/>
          </svg>
        `);
      }

      const nodesHtml = filtered.map((t) => {
        if (firstVisibleId === null) firstVisibleId = t.id;
        const isDone = DONE_STATUSES.has(t.status);
        const isSelected = t.id === state.selectedTopicId;
        const checkMark = isDone ? "✓" : "";
        const tags = [];
        if (t.is_mini_project) tags.push(`<span class="pill pill-amber">★ Мініпроєкт</span>`);
        if (t.is_bonus) tags.push(`<span class="pill pill-subtle">Додатково</span>`);
        if (t.is_custom) tags.push(`<span class="pill pill-purple">Власна</span>`);
        if (t.status === "in_progress") tags.push(`<span class="pill pill-amber">В процесі</span>`);
        if (t.status === "verified") tags.push(`<span class="pill pill-accent">На практиці</span>`);

        return `
          <div class="map-node ${t.is_mini_project ? "mini" : ""} ${isDone ? "done" : ""} ${isSelected ? "selected" : ""}" data-topic-id="${t.id}" data-status="${esc(t.status)}" role="button" tabindex="0">
            <button type="button" class="map-node-check" data-map-toggle="${t.id}" aria-label="Перемкнути статус: ${esc(t.title)}" title="${isDone ? "Зняти позначку" : "Позначити пройденим"}">${checkMark}</button>
            <div class="map-node-body">
              <div class="map-node-title">${esc(t.title)}</div>
              ${tags.length ? `<div class="map-node-tags">${tags.join("")}</div>` : ""}
            </div>
          </div>
        `;
      }).join("");

      parts.push(`
        <article class="map-stage ${isComplete ? "is-complete" : ""}" data-stage-code="${esc(stage.code)}">
          <div class="map-stage-head">
            <div class="map-stage-ring" aria-hidden="true">
              <svg viewBox="0 0 44 44">
                <circle class="map-ring-track" cx="22" cy="22" r="${RING_R}"/>
                <circle class="map-ring-fill" cx="22" cy="22" r="${RING_R}" stroke-dasharray="${RING_C.toFixed(2)}" stroke-dashoffset="${dashOffset.toFixed(2)}"/>
              </svg>
              <span class="map-stage-ring-label">${pct}%</span>
            </div>
            <div class="map-stage-meta">
              <span class="map-stage-code">Етап ${esc(stage.code)}</span>
              <h3 class="map-stage-title">${esc(stage.title)}</h3>
            </div>
            <div class="map-stage-right">
              ${stage.badge ? `<span class="pill pill-amber">${esc(stage.badge)}</span>` : ""}
              <span class="pill tabular ${isComplete ? "pill-success" : "pill-slate"}" data-map-count>${doneCount} / ${totalCount}</span>
            </div>
          </div>
          <div class="map-nodes-grid">${nodesHtml}</div>
        </article>
      `);

      if (idx === lastJrIdx && idx < visibleStages.length - 1) {
        parts.push(`<div class="map-milestone-divider"><span>★ Рубіж Min. Job Ready — можна починати подаватись на вакансії</span></div>`);
      }
    });

    wrap.innerHTML = parts.join("");
    if (state.selectedTopicId === null && firstVisibleId !== null) {
      state.selectedTopicId = firstVisibleId;
    }
    renderTopicDetail();
  }

  function syncToggleAllButton() {
    const items = $$(".stage-card");
    const allOpen = items.length > 0 && items.every((d) => d.open);
    const btn = $("#btn-toggle-all-stages");
    btn.setAttribute("aria-expanded", String(allOpen));
    btn.textContent = allOpen ? "Згорнути всі" : "Розгорнути всі";
  }

  function flushAutosave() {
    if (state.autosaveTimer !== null) {
      clearTimeout(state.autosaveTimer);
      state.autosaveTimer = null;
      const t = findTopic(state.selectedTopicId);
      if (t) {
        const notes = $("#detail-notes").value;
        const links = $("#detail-links").value;
        t.notes = notes;
        t.links = links;
        api()?.update_topic_notes(t.id, notes, links);
      }
    }
  }

  function selectTopic(topicId) {
    flushAutosave();
    state.selectedTopicId = Number(topicId);
    for (const row of $$(".topic-row, .map-node")) {
      row.classList.toggle("selected", Number(row.dataset.topicId) === state.selectedTopicId);
    }
    renderTopicDetail();
  }

  function renderTopicDetail() {
    const topic = state.selectedTopicId ? findTopic(state.selectedTopicId) : null;
    const disabled = !topic;
    $("#detail-notes").disabled = disabled;
    $("#detail-links").disabled = disabled;
    $("#btn-detail-focus").disabled = disabled;
    $("#btn-detail-first-step").disabled = disabled;

    if (!topic) {
      $("#detail-stage").textContent = "Обери тему зліва";
      $("#detail-title").textContent = "Деталі та нотатки";
      $("#detail-tags").innerHTML = "";
      $("#detail-status-pills").innerHTML = "";
      $("#detail-notes").value = "";
      $("#detail-links").value = "";
      $("#detail-link-chips").innerHTML = "";
      $("#btn-detail-delete").classList.add("hidden");
      return;
    }

    $("#detail-stage").textContent = topic.stage_title;
    $("#detail-title").textContent = topic.title;

    const tags = [];
    if (topic.is_mini_project) tags.push(`<span class="pill pill-accent">Мініпроєкт</span>`);
    if (topic.is_bonus) tags.push(`<span class="pill pill-subtle">Додатково</span>`);
    if (topic.is_custom) tags.push(`<span class="pill pill-purple">Власна</span>`);
    $("#detail-tags").innerHTML = tags.join("");

    $("#detail-status-pills").innerHTML = state.boot.status_order.map((st) => `
      <button type="button" class="status-pill-btn ${topic.status === st ? "active" : ""}" data-status="${st}">
        ${esc(state.boot.status_labels[st])}
      </button>
    `).join("");

    if (document.activeElement !== $("#detail-notes")) {
      $("#detail-notes").value = topic.notes || "";
    }
    if (document.activeElement !== $("#detail-links")) {
      $("#detail-links").value = topic.links || "";
    }
    $("#detail-save-state").textContent = "";
    renderDetailLinks(topic.links || "");

    $("#btn-detail-delete").classList.toggle("hidden", !topic.is_custom);
  }

  function renderDetailLinks(raw) {
    const urls = raw.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const wrap = $("#detail-link-chips");
    wrap.innerHTML = urls.map((u) => `
      <button type="button" class="link-chip" data-url="${esc(u)}" title="${esc(u)}">↗ ${esc(u)}</button>
    `).join("");
  }

  function patchTopicInPlace(topicId, status) {
    const topic = findTopic(topicId);
    const stage = state.stageByTopicId.get(Number(topicId));
    const isDone = DONE_STATUSES.has(status);
    const row = document.querySelector(`.topic-row[data-topic-id="${Number(topicId)}"]`);
    if (row) {
      row.classList.toggle("done", isDone);
      const chk = row.querySelector(".topic-chk");
      if (chk) chk.checked = isDone;
      const sel = row.querySelector(".topic-status-select");
      if (sel) sel.value = status;
    }
    if (stage) {
      const doneCount = stage.topics.filter((t) => DONE_STATUSES.has(t.status)).length;
      const totalCount = stage.topics.length;
      const pct = totalCount ? Math.round((doneCount / totalCount) * 100) : 0;
      const codeEsc = CSS.escape(String(stage.code));
      const card = document.querySelector(`.stage-card[data-stage-code="${codeEsc}"]`);
      if (card) {
        const pills = card.querySelectorAll(".stage-summary-right .pill");
        const countPill = pills[pills.length - 1];
        if (countPill) {
          countPill.textContent = `${doneCount} / ${totalCount}`;
          countPill.classList.toggle("pill-success", totalCount > 0 && doneCount === totalCount);
          countPill.classList.toggle("pill-slate", !(totalCount > 0 && doneCount === totalCount));
        }
        const bar = card.querySelector(".progress-fill");
        if (bar) bar.style.width = `${pct}%`;
      }

      // Also patch Visual Roadmap Map node, donut ring & outgoing connector in-place
      const mapNode = document.querySelector(`.map-node[data-topic-id="${Number(topicId)}"]`);
      if (mapNode) {
        mapNode.classList.toggle("done", isDone);
        mapNode.dataset.status = status;
        const orb = mapNode.querySelector(".map-node-check");
        if (orb) orb.textContent = isDone ? "✓" : "";
      }
      const mapStage = document.querySelector(`.map-stage[data-stage-code="${codeEsc}"]`);
      if (mapStage) {
        const isComplete = totalCount > 0 && doneCount === totalCount;
        mapStage.classList.toggle("is-complete", isComplete);
        const cnt = mapStage.querySelector("[data-map-count]");
        if (cnt) {
          cnt.textContent = `${doneCount} / ${totalCount}`;
          cnt.classList.toggle("pill-success", isComplete);
          cnt.classList.toggle("pill-slate", !isComplete);
        }
        const ringLbl = mapStage.querySelector(".map-stage-ring-label");
        if (ringLbl) ringLbl.textContent = `${pct}%`;
        const ringFill = mapStage.querySelector(".map-ring-fill");
        if (ringFill) {
          const ringC = 2 * Math.PI * 17;
          ringFill.style.strokeDashoffset = (ringC * (1 - pct / 100)).toFixed(2);
        }
      }
      const conn = document.querySelector(`.map-connector[data-after-stage="${codeEsc}"] .map-connector-path`);
      if (conn) conn.classList.toggle("active", doneCount > 0);
    }
    if (topic && Number(state.selectedTopicId) === Number(topicId)) {
      for (const btn of $$("#detail-status-pills .status-pill-btn")) {
        btn.classList.toggle("active", btn.dataset.status === status);
      }
    }
  }

  async function updateTopicStatus(topicId, status) {
    const prevJr = state.boot.progress.job_ready.percent;
    const prevOv = state.boot.progress.overall.percent;
    const prevCredited = Boolean(state.boot.today.credited);
    const prevTopic = findTopic(topicId);
    const wasDone = prevTopic && DONE_STATUSES.has(prevTopic.status);

    state.selectedTopicId = Number(topicId);
    const res = await api().update_topic_status(Number(topicId), status);
    if (res && res.ok) {
      if (res.bootstrap) {
        applyBootstrap(res.bootstrap);
      } else {
        if (prevTopic) prevTopic.status = res.status || status;
        if (res.today) state.boot.today = res.today;
        if (res.streak) state.boot.streak = res.streak;
        if (res.never_miss_twice) state.boot.never_miss_twice = res.never_miss_twice;
        if (res.week) {
          state.boot.week = res.week;
          if (state.weekOffset === 0) state.weekData = res.week;
        }
        if (res.progress) state.boot.progress = res.progress;
        if (res.roadmaps) state.boot.roadmaps = res.roadmaps;
        renderRoadmapSwitcher();
        markDirty("today", "rhythm");

        const filterNeedsRebuild = state.roadmapFilter === "in_progress" || state.roadmapFilter === "not_started";
        if (state.activeView === "roadmap") {
          if (filterNeedsRebuild) {
            renderRoadmap();
            state.dirtyViews.roadmap = false;
          } else {
            patchTopicInPlace(topicId, res.status || status);
          }
        } else {
          markDirty("roadmap");
          renderViewIfNeeded(state.activeView);
        }
      }

      const row = document.querySelector(`.topic-row[data-topic-id="${Number(topicId)}"]`);
      if (row) {
        row.classList.add("row-just-updated");
        setTimeout(() => row.classList.remove("row-just-updated"), 700);
      }
      const activePill = document.querySelector(`#detail-status-pills .status-pill-btn[data-status="${status}"]`);
      if (activePill) {
        activePill.classList.add("pop");
        setTimeout(() => activePill.classList.remove("pop"), 320);
      }
      if (state.activeView === "today") {
        if (state.boot.progress.job_ready.percent > prevJr) pulseBarShimmer($("#jr-bar"));
        if (state.boot.progress.overall.percent > prevOv) pulseBarShimmer($("#ov-bar"));
      }

      if (prevTopic && prevTopic.is_mini_project && !wasDone && DONE_STATUSES.has(status)) {
        spawnCelebrationBurst(row || activePill);
        showToast("Мініпроєкт завершено! Чудова робота!", "success");
      } else if (!prevCredited && state.boot.today.credited) {
        spawnCelebrationBurst(row || activePill);
        showToast("Сьогоднішній день зараховано!", "success");
      }
    }
  }

  function scheduleAutosave() {
    const topic = state.selectedTopicId ? findTopic(state.selectedTopicId) : null;
    if (!topic) return;
    $("#detail-save-state").textContent = "Збереження...";
    if (state.autosaveTimer !== null) clearTimeout(state.autosaveTimer);
    state.autosaveTimer = setTimeout(async () => {
      state.autosaveTimer = null;
      const notes = $("#detail-notes").value;
      const links = $("#detail-links").value;
      topic.notes = notes;
      topic.links = links;
      await api().update_topic_notes(topic.id, notes, links);
      renderDetailLinks(links);
      $("#detail-save-state").textContent = "✓ Збережено";
    }, 400);
  }

  // ==================== RENDER: RHYTHM ====================
  async function loadWeek(offset) {
    state.weekOffset = offset;
    const data = await api().get_week_view(offset);
    state.weekData = data;
    renderRhythm();
  }

  function renderRhythm() {
    const b = state.boot;
    const week = state.weekData || b.week;
    const totalStudy = week.study_days_total ?? b.schedule_summary?.study_days_per_week ?? 4;

    $("#kpi-current").textContent = `${b.streak.current} дн.`;
    $("#kpi-best").textContent = `${b.streak.best} дн.`;
    $("#kpi-week").textContent = `${week.done_count} / ${totalStudy}`;
    $("#kpi-wins").textContent = String(b.wins_count);

    $("#week-range-label").textContent = week.range_label;
    const grid = $("#week-grid");
    grid.innerHTML = week.days.map((d) => `
      <button type="button" class="day-cell ${state.winsDayFilter === d.iso ? "selected" : ""}" data-status="${esc(d.status)}" data-day="${esc(d.iso)}">
        <div class="day-top">
          <span class="day-wd">${esc(d.weekday_short)}</span>
          <span class="day-short-date">${esc(d.short_date)}</span>
        </div>
        ${d.is_today ? `<span class="pill pill-accent">Сьогодні</span>` : ""}
        <div class="day-label">${esc(d.label)}</div>
        <div class="day-sub tabular">${esc(d.sublabel)}</div>
      </button>
    `).join("");

    renderWinsList();
  }

  function renderWinsList() {
    const pill = $("#wins-day-pill");
    const clearBtn = $("#btn-clear-day-filter");
    if (state.winsDayFilter) {
      pill.textContent = `День: ${state.winsDayFilter}`;
      pill.classList.remove("hidden");
      clearBtn.classList.remove("hidden");
    } else {
      pill.classList.add("hidden");
      clearBtn.classList.add("hidden");
    }

    const q = state.winsSearch.trim().toLowerCase();
    const filtered = state.boot.wins.filter((w) => {
      if (state.winsDayFilter && w.win_date !== state.winsDayFilter) return false;
      if (q) {
        const hay = `${w.text} ${w.topic_title || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const list = $("#wins-list");
    if (filtered.length === 0) {
      list.innerHTML = `
        <div class="empty-state">
          <div class="empty-state-title">Тут з’являться твої маленькі перемоги</div>
          <div>Заверши коротку 20-хвилинну сесію або натисни «+ Додати перемогу».</div>
        </div>
      `;
      return;
    }

    const groups = new Map();
    for (const w of filtered) {
      if (!groups.has(w.win_date)) groups.set(w.win_date, []);
      groups.get(w.win_date).push(w);
    }

    const out = [];
    for (const [dayIso, items] of groups.entries()) {
      const itemsHtml = items.map((w) => {
        const meta = [];
        if (w.topic_title) meta.push(w.topic_title);
        if (w.duration_minutes > 0) meta.push(`${w.duration_minutes} хв`);
        return `
          <div class="win-item">
            <div class="win-content">
              <div class="win-text">${esc(w.text)}</div>
              ${meta.length ? `<div class="win-meta">${esc(meta.join(" · "))}</div>` : ""}
            </div>
            <div class="win-actions">
              <button type="button" class="btn btn-ghost btn-sm" data-edit-win="${w.id}">Змінити</button>
              <button type="button" class="btn btn-ghost btn-sm" data-del-win="${w.id}">Видалити</button>
            </div>
          </div>
        `;
      }).join("");
      out.push(`
        <div class="wins-day-group">
          <div class="wins-day-header">${esc(dayIso)}</div>
          ${itemsHtml}
        </div>
      `);
    }
    list.innerHTML = out.join("");
  }

  function openManualWinDialog(editing = null) {
    state.editingWinId = editing ? editing.id : null;
    $("#dlg-win-title").textContent = editing ? "Редагувати перемогу" : "Нова маленька перемога";
    $("#mw-submit-btn").textContent = editing ? "Зберегти" : "Додати";
    $("#mw-text").value = editing ? editing.text : "";
    $("#mw-date").value = editing ? editing.win_date : (state.winsDayFilter || state.boot.today.iso);
    $("#mw-date").disabled = Boolean(editing);
    $("#mw-minutes-wrap").classList.toggle("hidden", Boolean(editing));
    $("#mw-topic-wrap").classList.toggle("hidden", Boolean(editing));

    if (!editing) {
      $("#mw-minutes").value = "0";
      const sel = $("#mw-topic");
      sel.innerHTML = `<option value="">Без прив’язки до теми</option>` +
        allTopicsFlat().map((t) => `<option value="${t.id}">[Етап ${esc(t.stage_code)}] ${esc(t.title)}</option>`).join("");
    }
    const dlg = $("#dialog-manual-win");
    dlg.returnValue = "";
    dlg.showModal();
  }

  function renderRoadmapSwitcher() {
    const roadmaps = state.boot.roadmaps || [];
    const activeId = state.boot.active_roadmap_id;
    const activeRm = roadmaps.find((r) => r.id === activeId) || roadmaps[0];
    const subEl = $("#brand-active-roadmap");
    if (subEl && activeRm) {
      subEl.textContent = activeRm.name;
      subEl.title = activeRm.name;
    }

    const sel = $("#roadmap-switcher");
    if (sel) {
      sel.innerHTML = roadmaps.map((r) =>
        `<option value="${r.id}" ${r.id === activeId ? "selected" : ""}>${esc(r.name)} (${r.percent}%)</option>`
      ).join("");
    }
    renderRoadmapsManageList();
  }

  function renderRoadmapsManageList() {
    const list = $("#roadmaps-manage-list");
    if (!list) return;
    const roadmaps = state.boot.roadmaps || [];
    const activeId = state.boot.active_roadmap_id;
    list.innerHTML = roadmaps.map((r) => `
      <div class="roadmap-manage-item ${r.id === activeId ? "active" : ""}">
        <div class="roadmap-manage-meta">
          <div class="roadmap-manage-name">${esc(r.name)}</div>
          <div class="roadmap-manage-sub">${r.done}/${r.total} тем · ${r.percent}%${r.is_default ? " · вбудована" : ""}</div>
        </div>
        <div class="roadmap-manage-actions">
          ${r.id !== activeId ? `<button type="button" class="btn btn-secondary btn-sm" data-switch-rm="${r.id}">Відкрити</button>` : `<span class="pill pill-accent">Активна</span>`}
          ${!r.is_default ? `<button type="button" class="btn btn-ghost btn-sm" data-delete-rm="${r.id}">Видалити</button>` : ""}
        </div>
      </div>
    `).join("");
  }

  async function switchRoadmap(roadmapId) {
    flushAutosave();
    const res = await api().switch_roadmap(Number(roadmapId));
    if (res && res.ok) {
      state.selectedTopicId = null;
      const firstStage = res.bootstrap.stages[0];
      state.openStageCodes = new Set(firstStage ? [String(firstStage.code)] : []);
      applyBootstrap(res.bootstrap);
      showToast("Дорожню карту перемкнуто.", "success");
    }
  }

  function applyBootstrap(boot) {
    state.boot = boot;
    rebuildTopicIndex();
    if (state.weekOffset === 0) {
      state.weekData = boot.week;
    }
    applyTheme(boot.settings.theme, false);
    applyCustomization(boot.settings);
    renderScheduleMeta();
    renderRoadmapSwitcher();
    if (state.music.open) renderMusicStations();
    if ($("#dialog-settings")?.open) renderScheduleEditor();
    markDirty("today", "roadmap", "rhythm");
    renderViewIfNeeded(state.activeView);
  }

  // ==================== WIRE EVENTS ====================
  function wireEvents() {
    // Sidebar nav
    for (const btn of $$(".nav-item")) {
      btn.addEventListener("click", () => {
        flushAutosave();
        switchView(btn.dataset.view);
      });
    }
    $("#roadmap-switcher").addEventListener("change", (e) => {
      switchRoadmap(Number(e.target.value));
    });
    const openImportDialog = () => {
      renderRoadmapsManageList();
      $("#dialog-import-roadmap").showModal();
    };
    $("#btn-sidebar-import-roadmap").addEventListener("click", openImportDialog);
    $("#btn-open-import-roadmap").addEventListener("click", openImportDialog);
    $("#btn-import-close").addEventListener("click", () => $("#dialog-import-roadmap").close());
    $("#btn-pick-roadmap-file").addEventListener("click", async () => {
      const res = await api().import_roadmap_dialog();
      if (res && res.ok) {
        state.selectedTopicId = null;
        const firstStage = res.bootstrap.stages[0];
        state.openStageCodes = new Set(firstStage ? [String(firstStage.code)] : []);
        applyBootstrap(res.bootstrap);
        $("#dialog-import-roadmap").close();
        switchView("roadmap");
        spawnCelebrationBurst($("#btn-open-import-roadmap"));
        showToast(`Імпортовано «${res.name}» (${res.topics_count} тем)`, "success");
      } else if (res && !res.cancelled && res.error) {
        showToast(res.error, "error");
      }
    });
    $("#btn-save-roadmap-template").addEventListener("click", async () => {
      const res = await api().export_roadmap_template_dialog();
      if (res && res.ok) showToast("Шаблон збережено!", "success");
      else if (res && !res.cancelled && res.error) showToast(res.error, "error");
    });

    // Rename station / set dialog
    $("#btn-rs-cancel").addEventListener("click", () => {
      pendingRenameStation = null;
      $("#dialog-rename-station").close();
    });
    $("#form-rename-station").addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = $("#rs-name").value.trim();
      if (!name) {
        showToast("Введіть назву.", "error");
        return;
      }
      const ctx = pendingRenameStation;
      pendingRenameStation = null;
      $("#dialog-rename-station").close();
      if (!ctx) return;

      const stations = [...(state.boot.settings.music_stations || [])];
      if (ctx.newUrl) {
        stations.push({ id: `st_${Date.now().toString(36)}`, name: name.slice(0, 60), url: ctx.newUrl });
        if (state.music.currentUrl === ctx.newUrl) state.music.currentTitle = name.slice(0, 60);
      } else if (ctx.stationId) {
        const idx = stations.findIndex((s) => s.id === ctx.stationId);
        if (idx >= 0) {
          stations[idx] = { ...stations[idx], name: name.slice(0, 60) };
          if (state.music.currentUrl === stations[idx].url) {
            state.music.currentTitle = stations[idx].name;
          }
        }
      }
      const res = await api().save_music_stations(stations, ctx.newUrl || null);
      if (res && res.ok) {
        state.boot.settings.music_stations = res.stations;
        renderMusicStations();
        updateMusicVisualState();
        showToast(ctx.newUrl ? "Станцію збережено!" : "Назву оновлено!", "success");
      }
    });

    $("#btn-toggle-music").addEventListener("click", () => {
      if (!state.music.open || state.music.minimized) openMusicWindow();
      else minimizeMusicWindow();
    });
    $("#btn-open-settings").addEventListener("click", () => {
      $("#settings-db-path").textContent = state.boot.settings.db_path;
      applyTheme(state.boot.settings.theme, false);
      applyCustomization(state.boot.settings);
      switchSettingsTab("appearance");
      $("#dialog-settings").showModal();
    });
    $("#btn-settings-close").addEventListener("click", () => $("#dialog-settings").close());

    // Floating music player controls
    setupMusicDragging();
    $("#btn-music-minimize").addEventListener("click", minimizeMusicWindow);
    $("#btn-music-close").addEventListener("click", stopAndCloseMusicWindow);
    $("#btn-music-expand").addEventListener("click", (e) => {
      e.stopPropagation();
      openMusicWindow();
    });
    $("#btn-music-play-url").addEventListener("click", () => {
      playMusicUrl($("#music-url-input").value);
    });
    $("#music-url-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        playMusicUrl($("#music-url-input").value);
      }
    });
    $("#btn-music-save-url").addEventListener("click", () => {
      const raw = $("#music-url-input").value.trim();
      const info = parseMusicUrl(raw);
      if (!info) {
        showToast("Спочатку вставте коректне посилання.", "error");
        return;
      }
      const stations = state.boot.settings.music_stations || [];
      if (stations.some((s) => s.url === info.sourceUrl)) {
        const existing = stations.find((s) => s.url === info.sourceUrl);
        openRenameStationDialog({ stationId: existing.id, currentName: existing.name });
        return;
      }
      const label = state.music.currentUrl === info.sourceUrl && state.music.currentTitle !== "Музика для фокусу"
        ? state.music.currentTitle
        : info.defaultTitle;
      openRenameStationDialog({ currentName: label.slice(0, 40), newUrl: info.sourceUrl });
    });
    $("#btn-music-open-ext").addEventListener("click", () => {
      const target = $("#music-url-input").value.trim() || state.music.currentUrl;
      if (!target) {
        showToast("Спочатку оберіть станцію або вставте URL.");
        return;
      }
      api()?.open_external_url(target);
    });
    $("#btn-audio-toggle").addEventListener("click", () => {
      const audio = $("#music-audio");
      if (audio.paused) {
        audio.play().then(() => {
          state.music.playing = true;
          updateMusicVisualState();
        }).catch(() => {});
      } else {
        audio.pause();
        state.music.playing = false;
        updateMusicVisualState();
      }
    });
    $("#audio-volume").addEventListener("input", (e) => {
      $("#music-audio").volume = Number(e.target.value) / 100;
    });

    // System color scheme listener (no-op unless needed later)

    // Today actions
    $("#btn-nmt-start").addEventListener("click", () => {
      applyPreset("min_20", true);
      if (!state.timer.running) toggleTimer();
    });
    $("#btn-toggle-rest-timer").addEventListener("click", () => {
      state.showTimerOnRest = !state.showTimerOnRest;
      renderToday();
    });
    $("#btn-timer-toggle").addEventListener("click", toggleTimer);
    $("#btn-timer-reset").addEventListener("click", () => applyPreset(state.timer.presetKey, true));
    $("#btn-timer-finish").addEventListener("click", finishTimerEarly);

    // Inline first step edit
    $("#btn-edit-step").addEventListener("click", () => {
      $("#first-step-input").value = state.boot.current_next_step || "";
      $("#first-step-display").classList.add("hidden");
      $("#first-step-edit-wrap").classList.remove("hidden");
      $("#first-step-input").focus();
    });
    $("#btn-cancel-step").addEventListener("click", () => {
      $("#first-step-edit-wrap").classList.add("hidden");
      $("#first-step-display").classList.remove("hidden");
    });
    const saveFirstStep = async () => {
      const val = $("#first-step-input").value.trim();
      const res = await api().set_next_step(val);
      if (res && res.ok) {
        state.boot.current_next_step = res.current_next_step;
        $("#first-step-edit-wrap").classList.add("hidden");
        $("#first-step-display").classList.remove("hidden");
        renderToday();
        showToast("Перший крок оновлено.", "success");
      }
    };
    $("#btn-save-step").addEventListener("click", saveFirstStep);
    $("#first-step-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        saveFirstStep();
      } else if (e.key === "Escape") {
        $("#btn-cancel-step").click();
      }
    });

    // Roadmap toolbar (debounced search)
    const debouncedRoadmapSearch = debounce((val) => {
      state.roadmapSearch = val;
      renderRoadmap();
    }, 90);
    $("#roadmap-search").addEventListener("input", (e) => {
      debouncedRoadmapSearch(e.target.value);
    });
    for (const chip of $$("#roadmap-filters .chip")) {
      chip.addEventListener("click", () => {
        for (const c of $$("#roadmap-filters .chip")) c.classList.remove("active");
        chip.classList.add("active");
        state.roadmapFilter = chip.dataset.filter;
        renderRoadmap();
      });
    }

    // Delegated listeners (bound once, zero per-render leak/overhead)
    $("#roadmap-accordion").addEventListener("toggle", (e) => {
      const det = e.target;
      if (!det.classList?.contains("stage-card")) return;
      const forceExpand = Boolean(state.roadmapSearch.trim()) || state.roadmapFilter !== "all";
      if (!forceExpand) {
        if (det.open) state.openStageCodes.add(det.dataset.stageCode);
        else state.openStageCodes.delete(det.dataset.stageCode);
      }
      syncToggleAllButton();
    }, true);
    $("#roadmap-accordion").addEventListener("click", (e) => {
      if (e.target.closest(".topic-chk") || e.target.closest(".topic-status-select")) return;
      const row = e.target.closest(".topic-row");
      if (!row) return;
      selectTopic(Number(row.dataset.topicId));
    });
    $("#roadmap-accordion").addEventListener("change", async (e) => {
      const row = e.target.closest(".topic-row");
      if (!row) return;
      const tid = Number(row.dataset.topicId);
      if (e.target.classList.contains("topic-chk")) {
        await updateTopicStatus(tid, e.target.checked ? "completed" : "not_started");
      } else if (e.target.classList.contains("topic-status-select")) {
        await updateTopicStatus(tid, e.target.value);
      }
    });
    $("#detail-status-pills").addEventListener("click", (e) => {
      const btn = e.target.closest(".status-pill-btn");
      if (!btn || !state.selectedTopicId) return;
      updateTopicStatus(state.selectedTopicId, btn.dataset.status);
    });
    $("#detail-link-chips").addEventListener("click", (e) => {
      const btn = e.target.closest(".link-chip");
      if (!btn) return;
      api()?.open_external_url(btn.dataset.url);
    });
    $("#mini-week-grid").addEventListener("click", (e) => {
      const el = e.target.closest(".mini-day");
      if (!el) return;
      state.winsDayFilter = el.dataset.jumpDay;
      markDirty("rhythm");
      switchView("rhythm");
    });
    $("#timer-presets").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      if (state.timer.running && state.timer.phase === "focus") {
        showToast("Спочатку постав таймер на паузу або скинь його.");
        return;
      }
      applyPreset(btn.dataset.preset, true);
    });
    $("#week-grid").addEventListener("click", (e) => {
      const cell = e.target.closest(".day-cell");
      if (!cell) return;
      const iso = cell.dataset.day;
      state.winsDayFilter = state.winsDayFilter === iso ? null : iso;
      renderRhythm();
    });
    $("#wins-list").addEventListener("click", async (e) => {
      const editBtn = e.target.closest("[data-edit-win]");
      if (editBtn) {
        const winId = Number(editBtn.dataset.editWin);
        const w = state.boot.wins.find((x) => x.id === winId);
        if (w) openManualWinDialog(w);
        return;
      }
      const delBtn = e.target.closest("[data-del-win]");
      if (delBtn) {
        const winId = Number(delBtn.dataset.delWin);
        const ok = await openConfirm("Видалити запис", "Видалити цю маленьку перемогу з журналу?", "Видалити");
        if (!ok) return;
        const res = await api().delete_win(winId);
        if (res && res.ok) {
          applyBootstrap(res.bootstrap);
          showToast("Запис видалено.");
        }
      }
    });
    $("#music-stations").addEventListener("click", async (e) => {
      const editBtn = e.target.closest("[data-edit-station]");
      if (editBtn) {
        e.stopPropagation();
        const found = (state.boot.settings.music_stations || []).find((s) => s.id === editBtn.dataset.editStation);
        if (found) openRenameStationDialog({ stationId: found.id, currentName: found.name });
        return;
      }
      const delBtn = e.target.closest("[data-del-station]");
      if (delBtn) {
        e.stopPropagation();
        const next = (state.boot.settings.music_stations || []).filter((s) => s.id !== delBtn.dataset.delStation);
        state.boot.settings.music_stations = next;
        renderMusicStations();
        await api()?.save_music_stations(next, null);
        return;
      }
      const pill = e.target.closest(".station-pill");
      if (pill) playMusicUrl(pill.dataset.stationUrl, pill.dataset.stationName);
    });
    $("#roadmaps-manage-list").addEventListener("click", async (e) => {
      const swBtn = e.target.closest("[data-switch-rm]");
      if (swBtn) {
        await switchRoadmap(Number(swBtn.dataset.switchRm));
        return;
      }
      const delBtn = e.target.closest("[data-delete-rm]");
      if (delBtn) {
        const rid = Number(delBtn.dataset.deleteRm);
        const rm = (state.boot.roadmaps || []).find((x) => x.id === rid);
        const ok = await openConfirm(
          "Видалити дорожню карту",
          `Видалити «${rm ? rm.name : "карту"}» разом з її темами? Основна карта збережеться.`,
          "Видалити"
        );
        if (!ok) return;
        const res = await api().delete_roadmap(rid);
        if (res && res.ok) {
          state.selectedTopicId = null;
          state.openStageCodes = new Set();
          applyBootstrap(res.bootstrap);
          showToast("Дорожню карту видалено.");
        } else if (res && res.error) {
          showToast(res.error, "error");
        }
      }
    });

    // Customizable weekly schedule editor events
    $("#schedule-presets-row").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-schedule-preset]");
      if (!btn) return;
      const preset = (state.boot.schedule_presets || []).find((p) => p.key === btn.dataset.schedulePreset);
      if (!preset) return;
      saveSchedule(
        [...preset.schedule],
        state.boot.settings.daily_min_minutes,
        state.boot.settings.daily_target_minutes,
        `Застосовано шаблон: ${preset.label}`
      );
    });
    $("#schedule-days-editor").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn[data-day-idx]");
      if (!btn) return;
      const idx = Number(btn.dataset.dayIdx);
      const role = btn.dataset.role;
      const next = [...state.boot.settings.weekly_schedule];
      if (next[idx] === role) return;
      next[idx] = role;
      saveSchedule(
        next,
        state.boot.settings.daily_min_minutes,
        state.boot.settings.daily_target_minutes
      );
    });
    const handleMinutesChange = () => {
      saveSchedule(
        [...state.boot.settings.weekly_schedule],
        $("#schedule-min-minutes").value,
        $("#schedule-target-minutes").value,
        "Щоденну норму часу оновлено."
      );
    };
    $("#schedule-min-minutes").addEventListener("change", handleMinutesChange);
    $("#schedule-target-minutes").addEventListener("change", handleMinutesChange);
    $("#btn-reset-schedule").addEventListener("click", async () => {
      const res = await api().reset_schedule();
      if (res && res.ok) {
        applyBootstrap(res.bootstrap);
        showToast("Графік скинуто до стандартного (Вт–Пт).", "success");
      }
    });

    // Pause animations & audio wave loop when window is hidden/minimized
    document.addEventListener("visibilitychange", () => {
      document.body.classList.toggle("page-hidden", document.hidden);
      if (document.hidden) {
        stopAudioWaveLoop();
      } else if (state.music.open && !state.music.minimized && state.music.mode === "audio") {
        startAudioWaveLoop();
      }
    });
    $("#btn-toggle-all-stages").addEventListener("click", () => {
      const btn = $("#btn-toggle-all-stages");
      const expand = btn.getAttribute("aria-expanded") !== "true";
      for (const s of state.boot.stages) {
        if (expand) state.openStageCodes.add(String(s.code));
        else state.openStageCodes.delete(String(s.code));
      }
      for (const det of $$(".stage-card")) det.open = expand;
      syncToggleAllButton();
    });
    $("#btn-add-topic").addEventListener("click", () => {
      const sel = $("#at-stage");
      sel.innerHTML = state.boot.stages.map((s) => `<option value="${s.id}">${esc(s.title)}</option>`).join("");
      $("#at-title").value = "";
      $("#at-mini").checked = false;
      $("#dialog-add-topic").showModal();
    });

    // Detail drawer actions
    $("#detail-notes").addEventListener("input", scheduleAutosave);
    $("#detail-links").addEventListener("input", scheduleAutosave);
    $("#btn-detail-focus").addEventListener("click", () => {
      if (!state.selectedTopicId) return;
      state.showTimerOnRest = true;
      switchView("today");
      renderToday();
      $("#timer-topic-select").value = String(state.selectedTopicId);
      showToast("Тему вибрано в таймері фокусу.");
    });
    $("#btn-detail-first-step").addEventListener("click", async () => {
      const t = findTopic(state.selectedTopicId);
      if (!t) return;
      const res = await api().set_next_step(`Розібрати тему: ${t.title}`);
      if (res && res.ok) {
        state.boot.current_next_step = res.current_next_step;
        renderToday();
        showToast("Додано у «Перший крок на сьогодні».", "success");
      }
    });
    $("#btn-detail-delete").addEventListener("click", async () => {
      const t = findTopic(state.selectedTopicId);
      if (!t || !t.is_custom) return;
      const ok = await openConfirm("Видалити тему", `Видалити «${t.title}» разом із нотатками?`, "Видалити");
      if (!ok) return;
      const res = await api().delete_custom_topic(t.id);
      if (res && res.ok) {
        state.boot.progress = res.progress;
        state.boot.stages = res.stages;
        if (res.roadmaps) state.boot.roadmaps = res.roadmaps;
        rebuildTopicIndex();
        state.selectedTopicId = null;
        renderRoadmapSwitcher();
        markDirty("today", "roadmap");
        renderViewIfNeeded(state.activeView);
        showToast("Власну тему видалено.");
      }
    });

    // Rhythm view
    $("#btn-week-prev").addEventListener("click", () => loadWeek(state.weekOffset - 1));
    $("#btn-week-next").addEventListener("click", () => loadWeek(state.weekOffset + 1));
    $("#btn-week-today").addEventListener("click", () => loadWeek(0));
    $("#btn-clear-day-filter").addEventListener("click", () => {
      state.winsDayFilter = null;
      renderRhythm();
    });
    const debouncedWinsSearch = debounce((val) => {
      state.winsSearch = val;
      renderWinsList();
    }, 90);
    $("#wins-search").addEventListener("input", (e) => {
      debouncedWinsSearch(e.target.value);
    });
    $("#btn-add-win").addEventListener("click", () => openManualWinDialog(null));

    // Session Complete modal submit
    $("#dialog-session-complete").addEventListener("close", async () => {
      const dlg = $("#dialog-session-complete");
      const choice = dlg.returnValue;
      dlg.returnValue = "";
      const p = state.pendingSession;
      state.pendingSession = null;
      if (!p) return;

      const saveNotes = choice === "save";
      const res = await api().record_session({
        duration_minutes: p.duration_minutes,
        mode: p.mode,
        topic_id: p.topic_id,
        started_at: p.started_at,
        ended_at: new Date().toISOString().slice(0, 19),
        is_recovery_mode: p.is_recovery_mode,
        win_note: saveNotes ? $("#sc-win").value.trim() : "",
        next_step_note: saveNotes ? $("#sc-next").value.trim() : "",
        new_topic_status: p.topic_id ? $("#sc-topic-status").value : null,
      });
      if (res && res.ok) {
        applyBootstrap(res.bootstrap);
        spawnCelebrationBurst($("#btn-timer-toggle"));
        pulseBarShimmer($("#jr-bar"));
        showToast(`Зараховано ${p.duration_minutes} хв фокусу`, "success");
        if (p.break_minutes > 0) {
          startBreak(p.break_minutes);
        }
      }
    });

    // Manual Win modal
    $("#btn-mw-cancel").addEventListener("click", () => $("#dialog-manual-win").close());
    $("#form-manual-win").addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = $("#mw-text").value.trim();
      if (!text) {
        showToast("Напиши хоча б короткий рядок.", "error");
        return;
      }
      $("#dialog-manual-win").close();
      if (state.editingWinId !== null) {
        const res = await api().update_win(state.editingWinId, text);
        if (res && res.ok) {
          applyBootstrap(res.bootstrap);
          showToast("Запис оновлено.", "success");
        }
      } else {
        const res = await api().add_manual_win(
          $("#mw-date").value || state.boot.today.iso,
          text,
          Number($("#mw-minutes").value || 0),
          $("#mw-topic").value || null
        );
        if (res && res.ok) {
          applyBootstrap(res.bootstrap);
          spawnCelebrationBurst($("#btn-add-win"));
          showToast("Маленьку перемогу додано!", "success");
        }
      }
      state.editingWinId = null;
    });

    // Add Topic modal
    $("#btn-at-cancel").addEventListener("click", () => $("#dialog-add-topic").close());
    $("#form-add-topic").addEventListener("submit", async (e) => {
      e.preventDefault();
      const title = $("#at-title").value.trim();
      if (!title) {
        showToast("Введи назву теми.", "error");
        return;
      }
      const stageId = Number($("#at-stage").value);
      const isMini = $("#at-mini").checked;
      $("#dialog-add-topic").close();
      const res = await api().add_custom_topic(stageId, title, isMini);
      if (res && res.ok) {
        state.boot.progress = res.progress;
        state.boot.stages = res.stages;
        if (res.roadmaps) state.boot.roadmaps = res.roadmaps;
        rebuildTopicIndex();
        state.selectedTopicId = res.topic_id;
        const st = state.boot.stages.find((s) => s.id === stageId);
        if (st) state.openStageCodes.add(String(st.code));
        renderRoadmapSwitcher();
        markDirty("today", "roadmap");
        renderViewIfNeeded(state.activeView);
        showToast("Тему додано до дорожньої карти.", "success");
      }
    });

    // Theme & Atmosphere popover + Settings theme controls
    const handleThemeGridClick = (e) => {
      const card = e.target.closest("[data-theme-opt]");
      if (!card) return;
      applyTheme(card.dataset.themeOpt, true);
    };
    const popThemeGrid = $("#popover-theme-grid");
    const setThemeGrid = $("#settings-theme-grid");
    if (popThemeGrid) popThemeGrid.addEventListener("click", handleThemeGridClick);
    if (setThemeGrid) setThemeGrid.addEventListener("click", handleThemeGridClick);

    const handleAccentClick = (e) => {
      const btn = e.target.closest("[data-accent-opt]");
      if (!btn) return;
      savePreference({ ui_accent: btn.dataset.accentOpt });
    };
    $("#popover-accent-row")?.addEventListener("click", handleAccentClick);
    $("#settings-accent-row")?.addEventListener("click", handleAccentClick);
    $("#btn-settings-accent-default")?.addEventListener("click", () => {
      savePreference({ ui_accent: "default" });
    });
    $("#popover-ambient")?.addEventListener("change", (e) => {
      savePreference({ ui_ambient_glow: e.target.checked });
    });

    const handleGlassToggle = (e) => {
      savePreference({ ui_glass_mode: e.target.checked ? "liquid" : "standard" });
    };
    $("#popover-liquid-glass")?.addEventListener("change", handleGlassToggle);
    $("#settings-liquid-glass")?.addEventListener("change", handleGlassToggle);

    const handlePickWallpaper = async () => {
      const res = await api()?.pick_wallpaper_dialog();
      if (res && res.ok) {
        state.wallpaperDataUrl = res.data_url || "";
        state.boot.settings = res.settings;
        applyCustomization(res.settings);
        showToast("Фонове зображення застосовано!", "success");
      } else if (res && !res.cancelled && res.error) {
        showToast(res.error, "error");
      }
    };
    $("#btn-pick-wallpaper")?.addEventListener("click", handlePickWallpaper);
    $("#btn-settings-pick-wallpaper")?.addEventListener("click", handlePickWallpaper);

    const handleClearWallpaper = async () => {
      const res = await api()?.clear_wallpaper();
      if (res && res.ok) {
        state.wallpaperDataUrl = "";
        state.boot.settings = res.settings;
        applyCustomization(res.settings);
        showToast("Фонове зображення прибрано.");
      }
    };
    $("#btn-clear-wallpaper")?.addEventListener("click", handleClearWallpaper);
    $("#btn-settings-clear-wallpaper")?.addEventListener("click", handleClearWallpaper);

    const wireWpSlider = (sel, key, suffix) => {
      const el = $(sel);
      if (!el) return;
      el.addEventListener("input", (e) => {
        const val = Number(e.target.value);
        state.boot.settings[key] = val;
        document.documentElement.style.setProperty(
          key === "bg_wallpaper_dim" ? "--wallpaper-dim" : "--wallpaper-blur",
          `${val}${suffix}`
        );
        const lbl = $(`${sel}-val`);
        if (lbl) lbl.textContent = `${val}${suffix}`;
      });
      el.addEventListener("change", (e) => {
        savePreference({ [key]: Number(e.target.value) });
      });
    };
    wireWpSlider("#popover-wallpaper-dim", "bg_wallpaper_dim", "%");
    wireWpSlider("#settings-wallpaper-dim", "bg_wallpaper_dim", "%");
    wireWpSlider("#popover-wallpaper-blur", "bg_wallpaper_blur", "px");
    wireWpSlider("#settings-wallpaper-blur", "bg_wallpaper_blur", "px");

    // Roadmap List / Visual Map toggle & delegated node events
    $("#roadmap-view-toggle")?.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-roadmap-mode]");
      if (!btn) return;
      setRoadmapViewMode(btn.dataset.roadmapMode);
    });
    $("#roadmap-visual-map")?.addEventListener("click", async (e) => {
      const orb = e.target.closest("[data-map-toggle]");
      if (orb) {
        e.stopPropagation();
        const tid = Number(orb.dataset.mapToggle);
        const t = findTopic(tid);
        if (!t) return;
        const nextStatus = DONE_STATUSES.has(t.status) ? "not_started" : "completed";
        await updateTopicStatus(tid, nextStatus);
        return;
      }
      const node = e.target.closest(".map-node");
      if (node) selectTopic(Number(node.dataset.topicId));
    });
    $("#roadmap-visual-map")?.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const node = e.target.closest(".map-node");
      if (!node || e.target.closest("[data-map-toggle]")) return;
      e.preventDefault();
      selectTopic(Number(node.dataset.topicId));
    });

    // Settings tabs & customization controls
    for (const btn of $$("#settings-tabs .seg-btn")) {
      btn.addEventListener("click", () => switchSettingsTab(btn.dataset.settingsTab));
    }
    for (const btn of $$("#settings-density-seg .seg-btn")) {
      btn.addEventListener("click", () => savePreference({ ui_density: btn.dataset.densityOpt }));
    }
    for (const btn of $$("#settings-font-seg .seg-btn")) {
      btn.addEventListener("click", () => savePreference({ ui_font_scale: btn.dataset.fontOpt }));
    }
    for (const btn of $$("#settings-radius-seg .seg-btn")) {
      btn.addEventListener("click", () => savePreference({ ui_radius: btn.dataset.radiusOpt }));
    }
    $("#settings-ambient").addEventListener("change", (e) => {
      savePreference({ ui_ambient_glow: e.target.checked });
    });
    $("#btn-reset-ui").addEventListener("click", async () => {
      const res = await api().reset_ui_preferences();
      if (res && res.ok) {
        state.boot.settings = res.settings;
        applyCustomization(res.settings);
        showToast("Оформлення скинуто до стандарту.");
      }
    });
    $("#settings-sound").addEventListener("change", (e) => {
      savePreference({ sound_enabled: e.target.checked });
    });
    $("#settings-sound-preset").addEventListener("change", (e) => {
      savePreference({ sound_preset: e.target.value });
      playTimerChime("focus", true);
    });
    $("#settings-sound-volume").addEventListener("input", (e) => {
      const val = Number(e.target.value);
      state.boot.settings.sound_volume = val;
      $("#settings-sound-volume-label").textContent = `${val}%`;
    });
    $("#settings-sound-volume").addEventListener("change", (e) => {
      savePreference({ sound_volume: Number(e.target.value) });
    });
    $("#btn-test-sound").addEventListener("click", () => {
      playTimerChime("focus", true);
      showToast("Звуковий сигнал перевірено");
    });
    $("#btn-open-db-folder").addEventListener("click", () => api()?.open_data_folder());
    $("#btn-export-json").addEventListener("click", async () => {
      const res = await api().export_json_dialog();
      if (res.ok) showToast(`JSON-бекап збережено`, "success");
      else if (!res.cancelled && res.error) showToast(res.error, "error");
    });
    $("#btn-import-json").addEventListener("click", async () => {
      const ok = await openConfirm(
        "Імпорт JSON-бекапу",
        "Поточний прогрес буде замінено даними з вибраного файлу. Перед цим автоматично створиться .bak-копія бази.",
        "Продовжити"
      );
      if (!ok) return;
      const res = await api().import_json_dialog();
      if (res.ok) {
        applyBootstrap(res.bootstrap);
        showToast(`Відновлено: ${res.summary.topics} тем, ${res.summary.wins} перемог`, "success");
      } else if (!res.cancelled && res.error) {
        showToast(res.error, "error");
      }
    });
    $("#btn-export-md").addEventListener("click", async () => {
      const res = await api().export_markdown_dialog();
      if (res.ok) showToast("Markdown-звіт збережено", "success");
      else if (!res.cancelled && res.error) showToast(res.error, "error");
    });
  }

  // ==================== BOOTSTRAP ====================
  async function waitForPywebview() {
    if (api()) return api();
    return new Promise((resolve) => {
      const handler = () => resolve(api());
      window.addEventListener("pywebviewready", handler, { once: true });
      setTimeout(() => resolve(api()), 4000);
    });
  }

  async function init() {
    renderThemePresetGrids();
    initDialTicks();
    setupDialogLightDismiss();
    wireEvents();

    const bridge = await waitForPywebview();
    if (!bridge) {
      document.body.innerHTML = `<div style="padding:40px;font-family:sans-serif">Не вдалося підключити локальний міст pywebview.</div>`;
      return;
    }

    try {
      const boot = await bridge.get_bootstrap();
      applyBootstrap(boot);

      // Lazily load persisted custom wallpaper only when configured
      if (boot.settings?.has_wallpaper && bridge.get_wallpaper) {
        bridge.get_wallpaper().then((wp) => {
          if (wp && wp.ok && wp.has_wallpaper && wp.data_url) {
            state.wallpaperDataUrl = wp.data_url;
            applyWallpaperVisual(state.wallpaperDataUrl, state.boot.settings);
          }
        }).catch(() => {});
      }

      // Automated smoke test mode (?smoke=1)
      const params = new URLSearchParams(window.location.search);
      if (params.get("smoke") === "1") {
        setTimeout(() => {
          try {
            if (!boot.progress || boot.progress.job_ready.total <= 0) {
              throw new Error("Job Ready stages missing");
            }
            switchView("roadmap");
            switchView("rhythm");
            switchView("today");
            applyTheme("warm-paper", false);
            applyTheme("warm-obsidian", false);
            bridge.finish_smoke_test(true, `stages=${boot.stages.length}`);
          } catch (err) {
            bridge.finish_smoke_test(false, String(err));
          }
        }, 250);
      }
    } catch (err) {
      showToast(`Помилка ініціалізації: ${err}`, "error");
      const params = new URLSearchParams(window.location.search);
      if (params.get("smoke") === "1") {
        bridge.finish_smoke_test(false, String(err));
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
