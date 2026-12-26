(function () {
  "use strict";

  if (window.OnigimonHUD) return;

  const HOST_ID = "onigimon-hud-host";
  const STYLE_ID = "onigimon-hud-style";
  const SUPPRESS_STYLE_ID = "onigimon-ankimon-suppress";

  const POKEBALL_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9.5"/><circle cx="12" cy="12.5" r="3"/><path d="M2.6 11.1Q6 12.3 9 12.5M15 12.5Q18 12.3 21.4 11.1"/></svg>';

  const BAG_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14.887 6.988a5.9 5.9 0 0 0-1.85-.298h-2.074q-.482 0-.945.076m4.869.222c6.185 2.031 8.735 13.808.922 14.777a31 31 0 0 1-7.618 0C.007 20.75 3.194 7.875 10.018 6.766m4.869.222 1.777-4.444-.65-.26a3.98 3.98 0 0 0-3.68.384 3.97 3.97 0 0 1-2.985.59l-.977-.195 1.646 3.703"/></svg>';

  const GRIP_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7.5 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M7.5 13a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M7.5 20a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 6a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 13a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/><path d="M16.5 20a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/></svg>';

  const CYCLE_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 2.474A15 15 0 0 1 18.548 6.2a.48.48 0 0 1-.297.515l-.181.07M6.5 21.527A15 15 0 0 1 5.45 17.8a.48.48 0 0 1 .297-.515l.182-.07M14.5 7.67a15 15 0 0 0 3.57-.884m0 0a8 8 0 0 0-13.912 6.797m15.75-2.79A8 8 0 0 1 5.93 17.215m3.57-.885a15 15 0 0 0-3.57.884"/></svg>';

  const MINIMIZE_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14"/></svg>';

  const BELL_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.159 17.724a60 60 0 0 1-3.733-.297 1.587 1.587 0 0 1-1.33-2.08c.161-.485.324-.963.367-1.478l.355-4.26a7.207 7.207 0 0 1 14.365 0l.355 4.262c.043.515.206.993.367 1.479a1.587 1.587 0 0 1-1.33 2.077 60 60 0 0 1-3.732.297m-5.684 0q2.841.135 5.684 0m-5.684 0v.434a2.842 2.842 0 1 0 5.684 0v-.434"/></svg>';

  const BELL_OFF_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6.466 17.534 3 21m3.466-3.466L17.914 6.086M6.466 17.534a60 60 0 0 1-1.04-.107 1.587 1.587 0 0 1-1.33-2.08c.161-.485.324-.963.367-1.478l.355-4.26a7.207 7.207 0 0 1 13.096-3.523M21 3l-3.086 3.086m1.285 3.71.34 4.075c.042.515.205.993.366 1.479a1.587 1.587 0 0 1-1.33 2.077 60 60 0 0 1-7.366.36L9.495 19.5a2.842 2.842 0 0 0 5.348-1.342v-.346"/></svg>';

  const DEFEAT_SWORD_SVG =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M14.5 17.5 3 6V3h3l11.5 11.5"/>' +
    '<path d="M13 19l6-6"/>' +
    '<path d="M16 16l4 4"/>' +
    '<path d="M19 21l2-2"/>' +
    "</svg>";

  const VICTORY_CROWN_SVG =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19.23 21.5a20.6 20.6 0 0 0-14.46 0m15.172-3.793L22.426 6.94c.143-.616-.61-1.034-1.058-.587-2.555 2.556-6.89 1.666-8.232-1.69l-.765-1.912a.4.4 0 0 0-.742 0l-.765 1.912C9.522 8.02 5.186 8.91 2.631 6.353c-.447-.447-1.2-.03-1.058.587l2.485 10.767a22.62 22.62 0 0 1 15.884 0Z"/></svg>';

  const FAINT_SWIRL_SVG =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M12 22a10 10 0 1 1 8.5-4.7"/>' +
    '<path d="m9 9 6 6"/>' +
    '<path d="m15 9-6 6"/>' +
    "</svg>";

  const LONG_PRESS_MS = 380;
  const LONG_PRESS_MOVE_PX = 6;

  const STATUS_STYLES = {
    burn: { label: "BRN", bg: "rgba(232, 106, 51, 0.16)", fg: "#c84f1d", darkFg: "#ff9b70" },
    burned: { label: "BRN", bg: "rgba(232, 106, 51, 0.16)", fg: "#c84f1d", darkFg: "#ff9b70" },
    brn: { label: "BRN", bg: "rgba(232, 106, 51, 0.16)", fg: "#c84f1d", darkFg: "#ff9b70" },
    poison: { label: "PSN", bg: "rgba(155, 89, 182, 0.18)", fg: "#7b3d96", darkFg: "#d59ef0" },
    poisoned: { label: "PSN", bg: "rgba(155, 89, 182, 0.18)", fg: "#7b3d96", darkFg: "#d59ef0" },
    psn: { label: "PSN", bg: "rgba(155, 89, 182, 0.18)", fg: "#7b3d96", darkFg: "#d59ef0" },
    tox: { label: "TOX", bg: "rgba(155, 89, 182, 0.22)", fg: "#6c2c88", darkFg: "#e0aaf8" },
    paralysis: { label: "PAR", bg: "rgba(218, 165, 32, 0.18)", fg: "#9a6f00", darkFg: "#f2ca52" },
    paralyzed: { label: "PAR", bg: "rgba(218, 165, 32, 0.18)", fg: "#9a6f00", darkFg: "#f2ca52" },
    par: { label: "PAR", bg: "rgba(218, 165, 32, 0.18)", fg: "#9a6f00", darkFg: "#f2ca52" },
    sleep: { label: "SLP", bg: "rgba(110, 128, 152, 0.18)", fg: "#4a5c73", darkFg: "#b7c8de" },
    asleep: { label: "SLP", bg: "rgba(110, 128, 152, 0.18)", fg: "#4a5c73", darkFg: "#b7c8de" },
    slp: { label: "SLP", bg: "rgba(110, 128, 152, 0.18)", fg: "#4a5c73", darkFg: "#b7c8de" },
    freeze: { label: "FRZ", bg: "rgba(74, 174, 219, 0.18)", fg: "#1b749c", darkFg: "#8cd6f5" },
    frozen: { label: "FRZ", bg: "rgba(74, 174, 219, 0.18)", fg: "#1b749c", darkFg: "#8cd6f5" },
    frz: { label: "FRZ", bg: "rgba(74, 174, 219, 0.18)", fg: "#1b749c", darkFg: "#8cd6f5" },
    fainted: { label: "FNT", bg: "rgba(207, 85, 76, 0.16)", fg: "#b53f36", darkFg: "#f09088" },
  };

  const TYPE_COLORS = {
    normal: "#8d8f7e",
    fire: "#dc6b3c",
    water: "#4c89d9",
    electric: "#cfa01d",
    grass: "#4e9d59",
    ice: "#55adc4",
    fighting: "#b84b44",
    poison: "#9654a8",
    ground: "#b88f4c",
    flying: "#788cd9",
    psychic: "#d95d87",
    bug: "#84a334",
    rock: "#a18c4d",
    ghost: "#6b5ca5",
    dragon: "#6354d6",
    dark: "#695b51",
    steel: "#7a8ea3",
    fairy: "#d1739d",
  };

  let enabled = Boolean(window.onigimonHudEnabled);
  let lastPayload = null;
  let userHidden = undefined;
  let collapsed = false;
  let bagOpen = false;
  let customPosition = null; // null = default bottom-center, or { x: 0..100, y: 0..100 }
  let dragState = null;
  let suppressExpandClick = false;
  let els = null;
  let themeObserver = null;
  let prevBattle = { mainHp: null, enemyHp: null };
  let lastOutcomeSeq = 0;
  let outcomeTimer = 0;
  let centerWasActions = false;
  let longPressState = null;
  let inspectSide = null;

  function labels() {
    const src =
      window.onigimonHudLabels && typeof window.onigimonHudLabels === "object"
        ? window.onigimonHudLabels
        : {};
    return {
      catchLabel: src.catchLabel || "Catch",
      defeatLabel: src.defeatLabel || "Defeat",
      cycleTeam: src.cycleTeam || "Switch companion",
      hideHud: src.hideHud || "Minimize HUD",
      showHud: src.showHud || "Onigimon",
      fainted: src.fainted || "Fainted",
      victoryLabel: src.victoryLabel || "Victory!",
      caughtLabel: src.caughtLabel || "Caught!",
      defeatedLabel: src.defeatedLabel || "Defeat",
      koLabel: src.koLabel || "KO!",
      itemsTitle: src.itemsTitle || "Items",
      itemsEmpty: src.itemsEmpty || "No items in your bag yet.",
      dragHint: src.dragHint || "Drag to move · Double-click to reset",
      inspectHint: src.inspectHint || "Hold to enlarge",
      muteNotifications: src.muteNotifications || "Silence Ankimon notifications",
      unmuteNotifications: src.unmuteNotifications || "Enable Ankimon notifications",
      closeLabel: src.closeLabel || "Close",
      roundLabel: src.roundLabel || "Round",
    };
  }

  function isNightMode(payload) {
    if (payload && typeof payload.night_mode === "boolean") {
      return payload.night_mode;
    }
    const root = document.documentElement;
    const body = document.body;
    return [root, body].some(
      (el) =>
        el &&
        (el.classList.contains("night-mode") ||
          el.classList.contains("nightMode") ||
          el.classList.contains("night_mode"))
    );
  }

  function parseHexRgb(hex) {
    const raw = String(hex || "").trim();
    const m = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.exec(raw);
    if (!m) return null;
    let body = m[1];
    if (body.length === 3) {
      body = body[0] + body[0] + body[1] + body[1] + body[2] + body[2];
    }
    return {
      r: parseInt(body.slice(0, 2), 16),
      g: parseInt(body.slice(2, 4), 16),
      b: parseInt(body.slice(4, 6), 16),
    };
  }

  function relativeLuminance(rgb) {
    const lin = (c) => {
      const s = c / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * lin(rgb.r) + 0.7152 * lin(rgb.g) + 0.0722 * lin(rgb.b);
  }

  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }

  function applyAnkimonSuppression(active) {
    const existing = document.getElementById(SUPPRESS_STYLE_ID);
    if (active) {
      if (!existing) {
        const style = document.createElement("style");
        style.id = SUPPRESS_STYLE_ID;
        style.textContent =
          "#ankimon-hud-host { display: none !important; visibility: hidden !important; opacity: 0 !important; pointer-events: none !important; }";
        (document.head || document.documentElement).appendChild(style);
      }
      if (window.__ankimonHud && typeof window.__ankimonHud.clear === "function") {
        try {
          window.__ankimonHud.clear();
        } catch (_) {}
      }
    } else if (existing) {
      existing.remove();
    }
  }

  function sendCmd(cmd) {
    if (typeof window.pycmd === "function") {
      try {
        window.pycmd(cmd);
      } catch (_) {}
    }
  }

  function hpLevel(hp, maxHp) {
    const pct = maxHp > 0 ? (hp / maxHp) * 100 : 0;
    if (pct <= 25) return "low";
    if (pct <= 50) return "mid";
    return "high";
  }

  function applyCustomAppearance(payload) {
    if (!els || !els.host || !els.shell) return;
    const night = isNightMode(payload);
    els.host.classList.toggle("night-mode", night);

    const styleCfg = (payload && payload.style) || {};
    const mode =
      styleCfg.mode === "minimal" || styleCfg.mode === "war" ? styleCfg.mode : "battle";
    const isStatic = styleCfg.motion === "static";
    const scalePct = clamp(Number(styleCfg.scale) || 100, 75, 135);
    const rawOpacity = styleCfg.opacity;
    const opacityPct = clamp(
      rawOpacity === undefined || rawOpacity === null || rawOpacity === ""
        ? 88
        : Number(rawOpacity),
      0,
      100
    );
    const shadowEnabled = styleCfg.shadow !== false;

    els.shell.setAttribute("data-mode", mode);
    els.shell.classList.toggle("is-static", isStatic);
    els.shell.classList.toggle("has-no-shadow", !shadowEnabled || opacityPct <= 0);
    els.shell.style.setProperty("--oh-scale", String(scalePct / 100));

    const hex = night
      ? styleCfg.bg_color_dark || "#202124"
      : styleCfg.bg_color_light || "#ffffff";
    const rgb = parseHexRgb(hex) || (night ? { r: 32, g: 33, b: 36 } : { r: 255, g: 255, b: 255 });
    const alpha = +(opacityPct / 100).toFixed(3);
    const hoverAlpha = +(Math.min(1, alpha + 0.08 * Math.max(0.25, alpha))).toFixed(3);
    const blurPx = alpha <= 0.01 || alpha >= 0.99 ? 0 : Math.round(Math.sin(alpha * Math.PI) * 14);
    const blurValue = blurPx > 0 ? `blur(${blurPx}px) saturate(135%)` : "none";

    // Choose crisp text ink: follows custom background color when opaque enough,
    // otherwise follows Anki's light/dark theme so text stays readable over the card.
    const isLightSurface = opacityPct >= 40 ? relativeLuminance(rgb) > 0.42 : !night;
    const borderRgb = isLightSurface ? "17, 24, 39" : "255, 255, 255";
    const borderAlpha = +(0.12 * alpha).toFixed(3);
    const borderStrongAlpha = +(0.22 * alpha).toFixed(3);
    const subtleAlpha = +((isLightSurface ? 0.065 : 0.085) * alpha).toFixed(3);
    const dividerAlpha = +(0.11 * alpha).toFixed(3);
    const shadowValue =
      !shadowEnabled || alpha <= 0.01
        ? "none"
        : isLightSurface
          ? `0 10px 28px rgba(15, 23, 42, ${(0.12 * alpha).toFixed(3)}), 0 1px 3px rgba(15, 23, 42, ${(0.07 * alpha).toFixed(3)})`
          : `0 14px 34px rgba(0, 0, 0, ${(0.44 * alpha).toFixed(3)}), 0 1px 3px rgba(0, 0, 0, ${(0.30 * alpha).toFixed(3)})`;

    const surfaceRgba = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${alpha})`;
    const borderRgba = `rgba(${borderRgb}, ${borderAlpha})`;

    els.shell.style.setProperty("--oh-surface", surfaceRgba);
    els.shell.style.setProperty("--oh-surface-hover", `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${hoverAlpha})`);
    els.shell.style.setProperty("--oh-blur", blurValue);
    els.shell.style.setProperty("--oh-bar-border", borderRgba);
    els.shell.style.setProperty("--oh-border", borderRgba);
    els.shell.style.setProperty("--oh-border-strong", `rgba(${borderRgb}, ${borderStrongAlpha})`);
    els.shell.style.setProperty("--oh-surface-subtle", `rgba(${borderRgb}, ${subtleAlpha})`);
    els.shell.style.setProperty("--oh-divider", `rgba(${borderRgb}, ${dividerAlpha})`);
    els.shell.style.setProperty("--oh-shadow", shadowValue);

    if (isLightSurface) {
      els.shell.style.setProperty("--oh-ink", "#1e2022");
      els.shell.style.setProperty("--oh-muted", "#5c6066");
      els.shell.style.setProperty("--oh-faint", "#858990");
      els.shell.style.setProperty("--oh-track", "rgba(17, 24, 39, 0.11)");
    } else {
      els.shell.style.setProperty("--oh-ink", "#f1f2f4");
      els.shell.style.setProperty("--oh-muted", "#a5aab2");
      els.shell.style.setProperty("--oh-faint", "#7e838c");
      els.shell.style.setProperty("--oh-track", "rgba(255, 255, 255, 0.14)");
    }

    [els.bar, els.collapsedPill].forEach((node) => {
      if (!node || !node.style) return;
      node.style.background = surfaceRgba;
      node.style.backdropFilter = blurValue;
      node.style.webkitBackdropFilter = blurValue;
      node.style.borderColor = borderRgba;
      node.style.boxShadow = shadowValue;
    });

    if (styleCfg.position && typeof styleCfg.position === "object") {
      const px = Number(styleCfg.position.x);
      const py = Number(styleCfg.position.y);
      if (Number.isFinite(px) && Number.isFinite(py)) {
        customPosition = { x: clamp(px, 0, 100), y: clamp(py, 0, 100) };
      } else {
        customPosition = null;
      }
    } else if (styleCfg.position === null) {
      customPosition = null;
    }
  }

  function applyShellPosition() {
    if (!els || !els.shell) return;
    if (!customPosition) {
      els.shell.classList.remove("is-positioned");
      els.shell.style.removeProperty("left");
      els.shell.style.removeProperty("top");
      syncBagDirection();
      return;
    }
    const vw = window.innerWidth || 1000;
    const vh = window.innerHeight || 700;
    const activeEl = collapsed ? els.collapsedPill : els.bar;
    const rect =
      activeEl && typeof activeEl.getBoundingClientRect === "function"
        ? activeEl.getBoundingClientRect()
        : { width: 320, height: 56 };
    const margin = 8;
    const maxX = Math.max(margin, vw - (rect.width || 320) - margin);
    const maxY = Math.max(margin, vh - (rect.height || 56) - margin);
    const left = margin + (customPosition.x / 100) * Math.max(0, maxX - margin);
    const top = margin + (customPosition.y / 100) * Math.max(0, maxY - margin);

    els.shell.classList.add("is-positioned");
    els.shell.style.left = Math.round(clamp(left, margin, maxX)) + "px";
    els.shell.style.top = Math.round(clamp(top, margin, maxY)) + "px";
    syncBagDirection();
  }

  function syncBagDirection() {
    if (!els || !els.shell) return;
    if (!bagOpen) return;
    const vw = window.innerWidth || 1000;
    const rect =
      els.bar && typeof els.bar.getBoundingClientRect === "function"
        ? els.bar.getBoundingClientRect()
        : { top: 400, left: 200 };
    els.shell.classList.toggle("is-bag-below", rect.top < 250);
    els.shell.classList.toggle("is-bag-align-right", vw - (rect.left || 0) < 340);
  }

  function startDrag(event, sourceEl) {
    if (!els || !els.shell) return;
    if (event.button !== undefined && event.button !== 0) return;
    // Do not start drag from interactive buttons inside the bar (unless it's the collapsed pill itself).
    if (sourceEl === els.bar && event.target && event.target.closest) {
      if (event.target.closest("button, .oh-bag-panel")) {
        return;
      }
    }

    const activeEl = collapsed ? els.collapsedPill : els.bar;
    const rect =
      activeEl && typeof activeEl.getBoundingClientRect === "function"
        ? activeEl.getBoundingClientRect()
        : { left: 100, top: 100, width: 320, height: 56 };

    dragState = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originLeft: rect.left,
      originTop: rect.top,
      width: rect.width || 320,
      height: rect.height || 56,
      moved: false,
      sourceEl,
    };

    if (sourceEl && typeof sourceEl.setPointerCapture === "function" && event.pointerId != null) {
      try {
        sourceEl.setPointerCapture(event.pointerId);
      } catch (_) {}
    }
  }

  function onDragMove(event) {
    if (!dragState || !els || !els.shell) return;
    if (dragState.pointerId != null && event.pointerId != null && event.pointerId !== dragState.pointerId) {
      return;
    }
    const dx = event.clientX - dragState.startX;
    const dy = event.clientY - dragState.startY;
    if (!dragState.moved) {
      if (Math.hypot(dx, dy) < 4) return;
      cancelLongPress();
      dragState.moved = true;
      els.shell.classList.add("is-dragging", "is-positioned");
    }

    const vw = window.innerWidth || 1000;
    const vh = window.innerHeight || 700;
    const margin = 8;
    const maxX = Math.max(margin, vw - dragState.width - margin);
    const maxY = Math.max(margin, vh - dragState.height - margin);
    const nextLeft = clamp(dragState.originLeft + dx, margin, maxX);
    const nextTop = clamp(dragState.originTop + dy, margin, maxY);

    els.shell.style.left = Math.round(nextLeft) + "px";
    els.shell.style.top = Math.round(nextTop) + "px";
    dragState.lastLeft = nextLeft;
    dragState.lastTop = nextTop;
    syncBagDirection();
  }

  function endDrag(event) {
    if (!dragState || !els || !els.shell) return;
    if (dragState.pointerId != null && event.pointerId != null && event.pointerId !== dragState.pointerId) {
      return;
    }
    const state = dragState;
    dragState = null;

    if (
      state.sourceEl &&
      typeof state.sourceEl.releasePointerCapture === "function" &&
      state.pointerId != null
    ) {
      try {
        state.sourceEl.releasePointerCapture(state.pointerId);
      } catch (_) {}
    }

    els.shell.classList.remove("is-dragging");
    if (!state.moved) return;

    if (state.sourceEl === els.collapsedPill) {
      suppressExpandClick = true;
      window.setTimeout(() => {
        suppressExpandClick = false;
      }, 60);
    }

    const vw = window.innerWidth || 1000;
    const vh = window.innerHeight || 700;
    const margin = 8;
    const spanX = Math.max(1, vw - state.width - margin * 2);
    const spanY = Math.max(1, vh - state.height - margin * 2);
    const pctX = Number(clamp(((state.lastLeft - margin) / spanX) * 100, 0, 100).toFixed(2));
    const pctY = Number(clamp(((state.lastTop - margin) / spanY) * 100, 0, 100).toFixed(2));
    customPosition = { x: pctX, y: pctY };
    sendCmd(`onigimon_hud:set_position:${pctX}:${pctY}`);
  }

  function cancelLongPress() {
    if (!longPressState) return;
    if (longPressState.timer && typeof window.clearTimeout === "function") {
      window.clearTimeout(longPressState.timer);
    }
    if (longPressState.wrapEl) {
      longPressState.wrapEl.classList.remove("is-pressing");
    }
    longPressState = null;
  }

  function startSpriteLongPress(event, side, wrapEl) {
    if (event && event.button !== undefined && event.button !== 0) return;
    cancelLongPress();
    if (!wrapEl) return;
    wrapEl.classList.add("is-pressing");
    const startX = Number((event && event.clientX) || 0);
    const startY = Number((event && event.clientY) || 0);
    const timer = window.setTimeout(() => {
      if (!longPressState || longPressState.side !== side) return;
      const heldWrap = longPressState.wrapEl;
      longPressState = null;
      if (heldWrap) heldWrap.classList.remove("is-pressing");
      if (dragState && !dragState.moved) {
        dragState = null;
      }
      openSpriteInspect(side);
    }, LONG_PRESS_MS);
    longPressState = { timer, side, startX, startY, wrapEl };
  }

  function moveSpriteLongPress(event) {
    if (!longPressState || !event) return;
    const dx = Number(event.clientX || 0) - longPressState.startX;
    const dy = Number(event.clientY || 0) - longPressState.startY;
    if (Math.hypot(dx, dy) > LONG_PRESS_MOVE_PX) {
      cancelLongPress();
    }
  }

  function buildFighterNodes(side) {
    const root = document.createElement("div");
    root.className = "oh-fighter oh-fighter--" + side;

    const spriteWrap = document.createElement("div");
    spriteWrap.className = "oh-sprite-wrap";
    spriteWrap.addEventListener("pointerdown", (e) => startSpriteLongPress(e, side, spriteWrap));
    spriteWrap.addEventListener("pointermove", moveSpriteLongPress);
    spriteWrap.addEventListener("pointerup", cancelLongPress);
    spriteWrap.addEventListener("pointercancel", cancelLongPress);
    spriteWrap.addEventListener("pointerleave", cancelLongPress);
    spriteWrap.addEventListener("contextmenu", (e) => {
      if (longPressState && typeof e.preventDefault === "function") {
        e.preventDefault();
      }
    });

    const sprite = document.createElement("img");
    sprite.className = "oh-sprite";
    sprite.alt = "";
    sprite.draggable = false;
    spriteWrap.appendChild(sprite);

    const deltaLayer = document.createElement("div");
    deltaLayer.className = "oh-delta-layer";
    spriteWrap.appendChild(deltaLayer);

    const info = document.createElement("div");
    info.className = "oh-info";

    const header = document.createElement("div");
    header.className = "oh-header";

    const owned = document.createElement("span");
    owned.className = "oh-owned";
    owned.innerHTML = POKEBALL_SVG;
    owned.title = labels().caughtLabel;
    owned.setAttribute("aria-label", labels().caughtLabel);
    owned.hidden = true;

    const idSpan = document.createElement("span");
    idSpan.className = "oh-meta-muted";
    idSpan.hidden = true;

    const name = document.createElement("span");
    name.className = "oh-name";

    const shiny = document.createElement("span");
    shiny.className = "oh-shiny";
    shiny.textContent = "✦";
    shiny.hidden = true;

    const genSpan = document.createElement("span");
    genSpan.className = "oh-meta-muted";
    genSpan.hidden = true;

    const level = document.createElement("span");
    level.className = "oh-level";
    level.hidden = true;

    const badges = document.createElement("span");
    badges.className = "oh-badges";

    header.append(owned, idSpan, name, shiny, genSpan, level, badges);

    const typesRow = document.createElement("div");
    typesRow.className = "oh-types";
    typesRow.hidden = true;

    const hpRow = document.createElement("div");
    hpRow.className = "oh-hp-row";

    const hpProgress = document.createElement("progress");
    hpProgress.className = "oh-progress";
    hpProgress.max = 100;
    hpProgress.value = 100;

    const hpText = document.createElement("span");
    hpText.className = "oh-hp-text";

    hpRow.append(hpProgress, hpText);

    info.append(header, typesRow, hpRow);

    let xpRow = null;
    let xpProgress = null;
    let xpText = null;
    if (side === "main") {
      xpRow = document.createElement("div");
      xpRow.className = "oh-xp-row";

      xpProgress = document.createElement("progress");
      xpProgress.className = "oh-progress oh-progress--xp";
      xpProgress.max = 100;
      xpProgress.value = 0;

      xpText = document.createElement("span");
      xpText.className = "oh-xp-text";
      xpText.hidden = true;

      xpRow.append(xpProgress, xpText);
      info.append(xpRow);
    }

    root.append(spriteWrap, info);

    return {
      root,
      spriteWrap,
      sprite,
      deltaLayer,
      info,
      owned,
      idSpan,
      name,
      shiny,
      genSpan,
      level,
      badges,
      typesRow,
      hpRow,
      hpProgress,
      hpText,
      xpRow,
      xpProgress,
      xpText,
      lastSpriteUrl: "",
    };
  }

  function ensureHost() {
    if (els && els.host && els.host.isConnected) {
      return els;
    }

    const parent = document.body || document.documentElement;
    if (!parent) return null;

    let host = document.getElementById(HOST_ID);
    if (!host) {
      host = document.createElement("div");
      host.id = HOST_ID;
      parent.appendChild(host);
    }

    host.style.cssText = [
      "all: initial !important",
      "position: fixed !important",
      "inset: 0 !important",
      "display: block !important",
      "width: auto !important",
      "height: auto !important",
      "margin: 0 !important",
      "padding: 0 !important",
      "border: 0 !important",
      "background: transparent !important",
      "z-index: 2147482900 !important",
      "pointer-events: none !important",
      "contain: layout style paint !important",
    ].join(";");

    const shadow = host.shadowRoot || host.attachShadow({ mode: "open" });
    shadow.textContent = "";

    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = String(window.onigimonHudCssText || "");
    shadow.appendChild(style);

    const shell = document.createElement("div");
    shell.className = "oh-shell";
    shell.setAttribute("role", "region");
    shell.setAttribute("aria-label", "Onigimon Battle HUD");

    const stage = document.createElement("div");
    stage.className = "oh-stage";

    const bar = document.createElement("div");
    bar.className = "oh-bar";

    const mainRow = document.createElement("div");
    mainRow.className = "oh-main-row";

    const grip = document.createElement("span");
    grip.className = "oh-grip";
    grip.innerHTML = GRIP_SVG;
    grip.addEventListener("dblclick", (e) => {
      e.stopPropagation();
      customPosition = null;
      applyShellPosition();
      sendCmd("onigimon_hud:reset_position");
    });

    const main = buildFighterNodes("main");
    const center = document.createElement("div");
    center.className = "oh-center";
    const enemy = buildFighterNodes("enemy");

    const inlineBagBtn = document.createElement("button");
    inlineBagBtn.type = "button";
    inlineBagBtn.className = "oh-inline-btn";
    inlineBagBtn.innerHTML = BAG_SVG;
    const inlineBagCount = document.createElement("span");
    inlineBagCount.className = "oh-bag-count";
    inlineBagBtn.appendChild(inlineBagCount);
    inlineBagBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleBag();
    });

    mainRow.append(grip, inlineBagBtn, main.root, center, enemy.root);

    const warStrip = document.createElement("div");
    warStrip.className = "oh-war-strip";
    warStrip.hidden = true;

    const tools = document.createElement("div");
    tools.className = "oh-tools";

    const hoverBagBtn = document.createElement("button");
    hoverBagBtn.type = "button";
    hoverBagBtn.className = "oh-tool-btn";
    hoverBagBtn.innerHTML = BAG_SVG;
    hoverBagBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleBag();
    });

    const cycleBtn = document.createElement("button");
    cycleBtn.type = "button";
    cycleBtn.className = "oh-tool-btn";
    cycleBtn.innerHTML = CYCLE_SVG;
    cycleBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      sendCmd("onigimon_hud:cycle_team");
    });

    const muteBtn = document.createElement("button");
    muteBtn.type = "button";
    muteBtn.className = "oh-tool-btn";
    muteBtn.innerHTML = BELL_SVG;
    muteBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      sendCmd("onigimon_hud:toggle_ankimon_notifications");
    });

    const minBtn = document.createElement("button");
    minBtn.type = "button";
    minBtn.className = "oh-tool-btn";
    minBtn.innerHTML = MINIMIZE_SVG;
    minBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      bagOpen = false;
      collapsed = true;
      renderVisibility();
    });

    tools.append(hoverBagBtn, cycleBtn, muteBtn, minBtn);

    const bagPanel = document.createElement("div");
    bagPanel.className = "oh-bag-panel";
    bagPanel.setAttribute("role", "dialog");
    bagPanel.hidden = true;

    const bagHead = document.createElement("div");
    bagHead.className = "oh-bag-head";
    const bagTitle = document.createElement("span");
    bagTitle.className = "oh-bag-title";
    const bagCurrencies = document.createElement("div");
    bagCurrencies.className = "oh-bag-currencies";
    const bagClose = document.createElement("button");
    bagClose.type = "button";
    bagClose.className = "oh-bag-close";
    bagClose.textContent = "×";
    bagClose.setAttribute("aria-label", "Close");
    bagClose.addEventListener("click", (e) => {
      e.stopPropagation();
      bagOpen = false;
      renderBagVisibility();
    });
    bagHead.append(bagTitle, bagCurrencies, bagClose);

    const bagBody = document.createElement("div");
    bagPanel.append(bagHead, bagBody);

    const outcomeScene = document.createElement("div");
    outcomeScene.className = "oh-outcome-scene";
    outcomeScene.hidden = true;
    outcomeScene.setAttribute("aria-hidden", "true");
    const sceneGlow = document.createElement("div");
    sceneGlow.className = "oh-scene-glow";
    const mainSlot = document.createElement("div");
    mainSlot.className = "oh-scene-slot is-main";
    const outcomeMain = document.createElement("img");
    outcomeMain.className = "oh-scene-sprite oh-scene-main";
    outcomeMain.alt = "";
    mainSlot.append(outcomeMain);
    const outcomeStatus = document.createElement("span");
    outcomeStatus.className = "oh-scene-status";
    const enemySlot = document.createElement("div");
    enemySlot.className = "oh-scene-slot is-enemy";
    const outcomeEnemy = document.createElement("img");
    outcomeEnemy.className = "oh-scene-sprite oh-scene-enemy";
    outcomeEnemy.alt = "";
    const sceneBall = document.createElement("span");
    sceneBall.className = "oh-scene-ball";
    const sceneRing = document.createElement("span");
    sceneRing.className = "oh-scene-ring";
    enemySlot.append(outcomeEnemy, sceneBall, sceneRing);
    outcomeScene.append(sceneGlow, mainSlot, outcomeStatus, enemySlot);
    bar.append(mainRow, warStrip, tools, bagPanel, outcomeScene);
    bar.addEventListener("pointerdown", (e) => startDrag(e, bar));
    bar.addEventListener("pointermove", onDragMove);
    bar.addEventListener("pointerup", endDrag);
    bar.addEventListener("pointercancel", endDrag);

    const collapsedPill = document.createElement("button");
    collapsedPill.type = "button";
    collapsedPill.className = "oh-collapsed-pill";
    collapsedPill.hidden = true;
    collapsedPill.innerHTML = POKEBALL_SVG;
    const collapsedLabel = document.createElement("span");
    const collapsedDot = document.createElement("span");
    collapsedDot.className = "oh-collapsed-dot";
    collapsedPill.append(collapsedLabel, collapsedDot);
    collapsedPill.addEventListener("pointerdown", (e) => startDrag(e, collapsedPill));
    collapsedPill.addEventListener("pointermove", onDragMove);
    collapsedPill.addEventListener("pointerup", endDrag);
    collapsedPill.addEventListener("pointercancel", endDrag);
    collapsedPill.addEventListener("click", (e) => {
      e.stopPropagation();
      if (suppressExpandClick) return;
      collapsed = false;
      renderVisibility();
    });

    const inspectDialog = document.createElement("dialog");
    inspectDialog.className = "oh-inspect-dialog";
    inspectDialog.setAttribute("closedby", "any");
    inspectDialog.setAttribute("aria-labelledby", "oh-inspect-name");
    inspectDialog.hidden = true;

    const inspectCard = document.createElement("div");
    inspectCard.className = "oh-inspect-card";

    const inspectHead = document.createElement("div");
    inspectHead.className = "oh-inspect-head";
    const inspectMeta = document.createElement("div");
    inspectMeta.className = "oh-inspect-meta";
    const inspectOwned = document.createElement("span");
    inspectOwned.className = "oh-owned";
    inspectOwned.innerHTML = POKEBALL_SVG;
    inspectOwned.hidden = true;
    const inspectId = document.createElement("span");
    inspectId.className = "oh-meta-muted";
    inspectId.hidden = true;
    const inspectGen = document.createElement("span");
    inspectGen.className = "oh-meta-muted";
    inspectGen.hidden = true;
    const inspectShiny = document.createElement("span");
    inspectShiny.className = "oh-shiny";
    inspectShiny.textContent = "✦";
    inspectShiny.hidden = true;
    inspectMeta.append(inspectOwned, inspectId, inspectGen, inspectShiny);

    const inspectClose = document.createElement("button");
    inspectClose.type = "button";
    inspectClose.className = "oh-inspect-close";
    inspectClose.textContent = "×";
    inspectClose.setAttribute("aria-label", "Close");
    inspectClose.addEventListener("click", (e) => {
      e.stopPropagation();
      closeSpriteInspect();
    });
    inspectHead.append(inspectMeta, inspectClose);

    const inspectStage = document.createElement("div");
    inspectStage.className = "oh-inspect-stage";
    const inspectImg = document.createElement("img");
    inspectImg.className = "oh-inspect-sprite";
    inspectImg.alt = "";
    inspectImg.draggable = false;
    inspectStage.appendChild(inspectImg);

    const inspectTitleRow = document.createElement("div");
    inspectTitleRow.className = "oh-inspect-title-row";
    const inspectName = document.createElement("h1");
    inspectName.id = "oh-inspect-name";
    inspectName.className = "oh-inspect-name";
    const inspectLevel = document.createElement("span");
    inspectLevel.className = "oh-inspect-level";
    inspectTitleRow.append(inspectName, inspectLevel);

    const inspectTypes = document.createElement("div");
    inspectTypes.className = "oh-types oh-inspect-types";
    inspectTypes.hidden = true;

    const inspectHpRow = document.createElement("div");
    inspectHpRow.className = "oh-hp-row oh-inspect-hp";
    const inspectHpProgress = document.createElement("progress");
    inspectHpProgress.className = "oh-progress";
    inspectHpProgress.max = 100;
    inspectHpProgress.value = 100;
    const inspectHpText = document.createElement("span");
    inspectHpText.className = "oh-inspect-hp-text";
    inspectHpRow.append(inspectHpProgress, inspectHpText);

    const inspectXpRow = document.createElement("div");
    inspectXpRow.className = "oh-xp-row oh-inspect-xp";
    inspectXpRow.hidden = true;
    const inspectXpProgress = document.createElement("progress");
    inspectXpProgress.className = "oh-progress oh-progress--xp";
    inspectXpProgress.max = 100;
    inspectXpProgress.value = 0;
    const inspectXpText = document.createElement("span");
    inspectXpText.className = "oh-inspect-xp-text";
    inspectXpRow.append(inspectXpProgress, inspectXpText);

    inspectCard.append(inspectHead, inspectStage, inspectTitleRow, inspectTypes, inspectHpRow, inspectXpRow);
    inspectDialog.appendChild(inspectCard);

    let inspectPressedOutside = false;
    const isOutsideDialog = (evt) => {
      if (!evt || typeof inspectDialog.getBoundingClientRect !== "function") return false;
      const r = inspectDialog.getBoundingClientRect();
      return evt.clientX < r.left || evt.clientX > r.right || evt.clientY < r.top || evt.clientY > r.bottom;
    };
    inspectDialog.addEventListener("pointerdown", (e) => {
      inspectPressedOutside = isOutsideDialog(e);
    });
    inspectDialog.addEventListener("pointerup", (e) => {
      if (inspectPressedOutside && isOutsideDialog(e)) {
        closeSpriteInspect();
      }
      inspectPressedOutside = false;
    });
    inspectDialog.addEventListener("close", () => {
      inspectSide = null;
      inspectDialog.hidden = true;
    });

    const liveRegion = document.createElement("div");
    liveRegion.className = "oh-sr-only";
    liveRegion.setAttribute("aria-live", "polite");

    stage.append(bar, collapsedPill);
    shell.append(stage, inspectDialog, liveRegion);
    shadow.appendChild(shell);

    els = {
      host,
      shadow,
      shell,
      stage,
      bar,
      outcomeScene,
      outcomeMain,
      outcomeStatus,
      outcomeEnemy,
      mainRow,
      grip,
      main,
      center,
      enemy,
      inlineBagBtn,
      inlineBagCount,
      warStrip,
      tools,
      hoverBagBtn,
      cycleBtn,
      muteBtn,
      minBtn,
      bagPanel,
      bagTitle,
      bagCurrencies,
      bagBody,
      collapsedPill,
      collapsedLabel,
      collapsedDot,
      inspectDialog,
      inspectOwned,
      inspectId,
      inspectGen,
      inspectShiny,
      inspectClose,
      inspectImg,
      inspectName,
      inspectLevel,
      inspectTypes,
      inspectHpProgress,
      inspectHpText,
      inspectXpRow,
      inspectXpProgress,
      inspectXpText,
      liveRegion,
    };

    applyCustomAppearance(lastPayload);
    installThemeObserver();
    return els;
  }

  function installThemeObserver() {
    if (themeObserver || typeof MutationObserver !== "function") return;
    themeObserver = new MutationObserver(() => {
      applyCustomAppearance(lastPayload);
    });
    if (document.documentElement) {
      themeObserver.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["class"],
      });
    }
    if (document.body) {
      themeObserver.observe(document.body, {
        attributes: true,
        attributeFilter: ["class"],
      });
    }
  }

  const shakeCleanups = new WeakMap();

  function triggerShake(spriteEl) {
    if (!spriteEl || (els && els.shell && els.shell.classList.contains("is-static"))) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    if (
      spriteEl.classList.contains("is-victory-hop") ||
      spriteEl.classList.contains("is-victory-flourish") ||
      spriteEl.classList.contains("is-catch-celebrate") ||
      spriteEl.classList.contains("is-ko-drop") ||
      spriteEl.classList.contains("is-catch-absorb") ||
      spriteEl.classList.contains("is-defeat-slump") ||
      spriteEl.classList.contains("is-enemy-taunt")
    ) {
      return;
    }
    const previous = shakeCleanups.get(spriteEl);
    if (previous) {
      previous();
      // Only a restart needs to flush the previous animation's style.
      void spriteEl.offsetWidth;
    }
    spriteEl.classList.add("is-shaking");
    const clear = (event) => {
      if (event && event.animationName !== "oh-hit-shake") return;
      window.clearTimeout(timer);
      spriteEl.removeEventListener("animationend", clear);
      spriteEl.classList.remove("is-shaking");
      shakeCleanups.delete(spriteEl);
    };
    const timer = window.setTimeout(clear, 420);
    shakeCleanups.set(spriteEl, clear);
    spriteEl.addEventListener("animationend", clear);
  }

  function renderInspectDialog(side) {
    if (!els || !els.inspectDialog || !lastPayload) return false;
    const data = side === "main" ? lastPayload.main : lastPayload.enemy;
    if (!data) return false;
    const txt = labels();
    const spriteUrl = data.inspect_sprite_url || data.sprite_url || "";
    els.inspectImg.src = spriteUrl;
    els.inspectImg.alt = String(data.name || "");
    els.inspectName.textContent = String(data.name || "");
    els.inspectLevel.textContent = data.level != null ? "Lv." + data.level : "";
    els.inspectLevel.hidden = data.level == null;
    els.inspectOwned.hidden = !data.owned;
    if (data.pokedex_id != null) {
      els.inspectId.textContent = "#" + data.pokedex_id;
      els.inspectId.hidden = false;
    } else {
      els.inspectId.hidden = true;
    }
    if (data.generation != null) {
      els.inspectGen.textContent = "G" + data.generation;
      els.inspectGen.hidden = false;
    } else {
      els.inspectGen.hidden = true;
    }
    els.inspectShiny.hidden = !data.shiny;
    els.inspectClose.setAttribute("aria-label", txt.closeLabel);

    renderTypes(els.inspectTypes, data.types, true);

    const hp = Math.max(0, Number(data.hp) || 0);
    const maxHp = Math.max(1, Number(data.max_hp) || 1);
    els.inspectHpProgress.max = maxHp;
    els.inspectHpProgress.value = Math.min(hp, maxHp);
    els.inspectHpProgress.dataset.level = hpLevel(hp, maxHp);
    els.inspectHpText.textContent = `HP ${hp}/${maxHp}`;

    if (side === "main" && data.xp_next != null) {
      const xpNext = Math.max(1, Number(data.xp_next) || 1);
      const xpCur = Math.max(0, Number(data.xp) || 0);
      els.inspectXpRow.hidden = false;
      els.inspectXpProgress.max = xpNext;
      els.inspectXpProgress.value = Math.min(xpCur, xpNext);
      els.inspectXpText.textContent = `XP ${xpCur}/${xpNext}`;
    } else {
      els.inspectXpRow.hidden = true;
    }
    return true;
  }

  function openSpriteInspect(side) {
    if (!enabled || !lastPayload || collapsed) return false;
    const normalized = side === "main" ? "main" : "enemy";
    const ui = ensureHost();
    if (!ui || !ui.inspectDialog) return false;
    if (!renderInspectDialog(normalized)) return false;

    bagOpen = false;
    renderBagVisibility();
    inspectSide = normalized;
    ui.inspectDialog.hidden = false;
    ui.inspectDialog.setAttribute("data-open", "true");
    if (typeof ui.inspectDialog.showModal === "function") {
      try {
        if (!ui.inspectDialog.open) {
          ui.inspectDialog.showModal();
        }
      } catch (_) {
        ui.inspectDialog.setAttribute("open", "");
      }
    } else {
      ui.inspectDialog.setAttribute("open", "");
    }
    return true;
  }

  function closeSpriteInspect() {
    inspectSide = null;
    if (!els || !els.inspectDialog) return;
    els.inspectDialog.setAttribute("data-open", "false");
    if (els.inspectDialog.open && typeof els.inspectDialog.close === "function") {
      try {
        els.inspectDialog.close();
      } catch (_) {}
    }
    els.inspectDialog.hidden = true;
  }

  function clearOutcomeClasses() {
    if (!els) return;
    els.bar.classList.remove("is-outcome-scene", "is-outcome-scene-active");
    els.bar.style.removeProperty("width");
    els.bar.style.removeProperty("height");
    els.outcomeScene.hidden = true;
    els.outcomeScene.className = "oh-outcome-scene";
    els.bar.classList.remove("is-outcome-victory", "is-outcome-catch", "is-outcome-defeat");
    els.main.spriteWrap.classList.remove("is-aura-victory", "is-aura-catch", "is-aura-defeat");
    els.enemy.spriteWrap.classList.remove("is-aura-ko", "is-aura-catch", "is-aura-defeat");
    els.main.sprite.classList.remove(
      "is-victory-hop",
      "is-victory-flourish",
      "is-catch-celebrate",
      "is-defeat-slump"
    );
    els.enemy.sprite.classList.remove(
      "is-ko-drop",
      "is-catch-absorb",
      "is-enemy-taunt",
      "is-enemy-enter"
    );
  }

  function spawnFxSparks(layer, kind) {
    if (!layer || !els || els.shell.classList.contains("is-static")) return;
    const sparks =
      kind === "catch"
        ? [
            { x: "-20px", y: "-18px", delay: "0ms", glyph: "★" },
            { x: "20px", y: "-20px", delay: "60ms", glyph: "✦" },
            { x: "-13px", y: "-28px", delay: "120ms", glyph: "✧" },
            { x: "15px", y: "-26px", delay: "170ms", glyph: "★" },
            { x: "0px", y: "-30px", delay: "220ms", glyph: "✦" },
          ]
        : kind === "victory"
          ? [
              { x: "-20px", y: "-19px", delay: "0ms", glyph: "★" },
              { x: "20px", y: "-21px", delay: "70ms", glyph: "✦" },
              { x: "-10px", y: "-28px", delay: "130ms", glyph: "✧" },
              { x: "12px", y: "-27px", delay: "180ms", glyph: "★" },
            ]
          : [
              { x: "-17px", y: "-18px", delay: "0ms", glyph: "✦" },
              { x: "17px", y: "-21px", delay: "80ms", glyph: "✦" },
              { x: "0px", y: "-26px", delay: "150ms", glyph: "✧" },
            ];

    for (const cfg of sparks) {
      const spark = document.createElement("span");
      spark.classList.add("oh-fx-spark");
      if (kind === "catch") spark.classList.add("is-catch");
      spark.textContent = cfg.glyph;
      spark.style.setProperty("--fx-x", cfg.x);
      spark.style.setProperty("--fx-y", cfg.y);
      spark.style.setProperty("--fx-delay", cfg.delay);
      layer.appendChild(spark);

      let removed = false;
      const cleanup = () => {
        if (removed) return;
        removed = true;
        spark.remove();
      };
      spark.addEventListener("animationend", cleanup, { once: true });
      window.setTimeout(cleanup, 1150);
    }
  }

  function spawnOutcomeChip(layer, text, variant) {
    if (!layer || !text) return;
    const chip = document.createElement("span");
    chip.classList.add("oh-outcome-chip", "is-" + variant);

    const iconSvg =
      variant === "catch"
        ? POKEBALL_SVG
        : variant === "victory"
          ? VICTORY_CROWN_SVG
          : variant === "ko"
            ? DEFEAT_SWORD_SVG
            : FAINT_SWIRL_SVG;
    const iconWrap = document.createElement("span");
    iconWrap.classList.add("oh-outcome-icon");
    if (variant === "catch") iconWrap.classList.add("is-wobble");
    iconWrap.innerHTML = iconSvg;

    const labelSpan = document.createElement("span");
    labelSpan.textContent = String(text);
    chip.append(iconWrap, labelSpan);
    layer.appendChild(chip);

    let removed = false;
    const cleanup = () => {
      if (removed) return;
      removed = true;
      chip.remove();
    };
    chip.addEventListener("animationend", cleanup, { once: true });
    window.setTimeout(cleanup, 1600);
  }

  function playOutcome(outcome, opts) {
    if (!enabled || !outcome || !outcome.kind) return;
    const seq = Number(outcome.seq) || 0;
    if (seq > 0 && seq === lastOutcomeSeq) return;
    if (seq > 0) lastOutcomeSeq = seq;

    const ui = ensureHost();
    if (!ui || ui.shell.classList.contains("is-hidden") || collapsed) return;

    const kind = String(outcome.kind).toLowerCase();
    if (kind !== "victory" && kind !== "catch" && kind !== "ko" && kind !== "defeat") {
      return;
    }

    if (outcomeTimer && typeof window.clearTimeout === "function") {
      window.clearTimeout(outcomeTimer);
      outcomeTimer = 0;
    }

    clearOutcomeClasses();
    void ui.bar.offsetWidth;

    const isStatic = ui.shell.classList.contains("is-static");
    const txt = labels();
    const enemyHp =
      opts && opts.enemyHp != null
        ? Number(opts.enemyHp)
        : Number((lastPayload && lastPayload.enemy && lastPayload.enemy.hp) || 0);
    const hasMain = !ui.main.root.hidden;

    if (kind !== "ko") {
      if (opts && opts.barSize && opts.barSize.width > 0 && opts.barSize.height > 0) {
        ui.bar.style.setProperty("width", opts.barSize.width + "px");
        ui.bar.style.setProperty("height", opts.barSize.height + "px");
      }
      const previous = (opts && opts.previousPayload) || lastPayload || {};
      const current = lastPayload || {};
      const main = previous.main || current.main || {};
      const enemy = previous.enemy || current.enemy || {};
      ui.outcomeMain.hidden = !hasMain || !main.sprite_url;
      ui.outcomeEnemy.hidden = !enemy.sprite_url;
      ui.outcomeMain.src = main.sprite_url || "";
      ui.outcomeEnemy.src = enemy.sprite_url || "";
      ui.outcomeMain.style.setProperty("--scene-flip", main.flip ? "-1" : "1");
      ui.outcomeEnemy.style.setProperty("--scene-flip", enemy.flip ? "-1" : "1");
      ui.outcomeStatus.textContent = kind === "catch" ? txt.caughtLabel : kind === "victory" ? txt.victoryLabel : txt.defeatedLabel;
      ui.outcomeScene.classList.add("is-" + kind);
      ui.outcomeScene.hidden = false;
      ui.bar.classList.add("is-outcome-scene", "is-outcome-scene-active");
      bagOpen = false;
      renderBagVisibility();
      if (!isStatic && kind !== "defeat") {
        const sparkSlot = kind === "catch" ? ui.outcomeEnemy.parentNode : ui.outcomeMain.parentNode;
        window.setTimeout(() => {
          if (!els || els.outcomeScene.hidden || els.outcomeScene.classList.contains("is-leaving")) return;
          if (!els.outcomeScene.classList.contains("is-" + kind)) return;
          spawnFxSparks(sparkSlot, kind);
        }, kind === "catch" ? 2300 : 1000);
      }
    }

    if (kind === "ko") {
      ui.bar.classList.add("is-outcome-victory");
      if (hasMain) {
        ui.main.spriteWrap.classList.add("is-aura-victory");
      }
      ui.enemy.spriteWrap.classList.add("is-aura-ko");
      if (!isStatic) {
        if (hasMain) {
          ui.main.sprite.classList.add("is-victory-hop");
          spawnFxSparks(ui.main.deltaLayer, "ko");
        }
        ui.enemy.sprite.classList.add("is-ko-drop");
      }
      spawnOutcomeChip(ui.enemy.deltaLayer, txt.koLabel, "ko");
      if (ui.liveRegion) ui.liveRegion.textContent = txt.koLabel;
    } else if (kind === "victory") {
      ui.bar.classList.add("is-outcome-victory");
      if (hasMain) {
        ui.main.spriteWrap.classList.add("is-aura-victory");
      }
      if (!isStatic) {
        if (hasMain) {
          ui.main.sprite.classList.add("is-victory-flourish");
          spawnFxSparks(ui.main.deltaLayer, "victory");
        }
        ui.enemy.sprite.classList.add(enemyHp > 0 ? "is-enemy-enter" : "is-ko-drop");
      }
      spawnOutcomeChip(hasMain ? ui.main.deltaLayer : ui.enemy.deltaLayer, txt.victoryLabel, "victory");
      if (ui.liveRegion) ui.liveRegion.textContent = txt.victoryLabel;
    } else if (kind === "catch") {
      ui.bar.classList.add("is-outcome-catch");
      if (hasMain) {
        ui.main.spriteWrap.classList.add("is-aura-catch");
      }
      ui.enemy.spriteWrap.classList.add("is-aura-catch");
      if (!isStatic) {
        if (hasMain) {
          ui.main.sprite.classList.add("is-catch-celebrate");
          spawnFxSparks(ui.main.deltaLayer, "catch");
        }
        ui.enemy.sprite.classList.add(enemyHp > 0 ? "is-enemy-enter" : "is-catch-absorb");
      }
      spawnOutcomeChip(hasMain ? ui.main.deltaLayer : ui.enemy.deltaLayer, txt.caughtLabel, "catch");
      if (ui.liveRegion) ui.liveRegion.textContent = txt.caughtLabel;
    } else if (kind === "defeat") {
      ui.bar.classList.add("is-outcome-defeat");
      if (hasMain) {
        ui.main.spriteWrap.classList.add("is-aura-defeat");
      }
      if (!isStatic) {
        if (hasMain) {
          ui.main.sprite.classList.add("is-defeat-slump");
        }
        if (enemyHp > 0) {
          ui.enemy.sprite.classList.add("is-enemy-taunt");
        }
      }
      spawnOutcomeChip(hasMain ? ui.main.deltaLayer : ui.enemy.deltaLayer, txt.defeatedLabel, "defeat");
      if (ui.liveRegion) ui.liveRegion.textContent = txt.defeatedLabel;
    }

    if (kind === "ko") {
      outcomeTimer = window.setTimeout(() => {
        outcomeTimer = 0;
        clearOutcomeClasses();
      }, 1500);
    } else {
      // Phase 1: the scene plays; phase 2: it fades out while the HUD fades back in.
      outcomeTimer = window.setTimeout(() => {
        if (!els) return;
        els.outcomeScene.classList.add("is-leaving");
        els.bar.classList.remove("is-outcome-scene-active");
        outcomeTimer = window.setTimeout(() => {
          outcomeTimer = 0;
          clearOutcomeClasses();
        }, 420);
      }, isStatic
        ? kind === "catch" ? 2700 : kind === "defeat" ? 2500 : 2200
        : kind === "catch" ? 3100 : kind === "defeat" ? 2900 : 2500);
    }
  }

  function renderBadges(container, status, boosts, night, mode) {
    container.textContent = "";
    const statusKey = String(status || "").toLowerCase();
    const allowStatus = mode === "minimal" ? statusKey === "fainted" : true;
    if (allowStatus && statusKey && statusKey !== "fighting" && STATUS_STYLES[statusKey]) {
      const cfg = STATUS_STYLES[statusKey];
      const chip = document.createElement("span");
      chip.className = "oh-status-chip";
      chip.textContent = cfg.label;
      chip.style.setProperty("--oh-status-bg", cfg.bg);
      chip.style.setProperty("--oh-status-fg", night ? cfg.darkFg : cfg.fg);
      container.appendChild(chip);
    }

    if (mode !== "minimal" && Array.isArray(boosts)) {
      for (const boost of boosts) {
        if (!boost || !boost.label) continue;
        const chip = document.createElement("span");
        chip.className = "oh-boost-chip" + (boost.stage < 0 ? " is-down" : "");
        chip.textContent = boost.label;
        container.appendChild(chip);
      }
    }
  }

  function renderTypes(container, types, show) {
    container.textContent = "";
    if (!show || !Array.isArray(types) || !types.length) {
      container.hidden = true;
      return;
    }
    for (const raw of types) {
      const t = String(raw || "").trim().toLowerCase();
      if (!t) continue;
      const hex = TYPE_COLORS[t] || "#7a8594";
      const rgb = parseHexRgb(hex);
      const chip = document.createElement("span");
      chip.className = "oh-type-chip";
      chip.textContent = t;
      if (rgb) {
        chip.style.setProperty("--oh-type-bg", `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0.16)`);
        chip.style.setProperty("--oh-type-fg", hex);
      }
      container.appendChild(chip);
    }
    container.hidden = container.children.length === 0;
  }

  function updateFighter(nodes, data, flags, night, mode) {
    if (!data) {
      nodes.root.hidden = true;
      return;
    }
    nodes.root.hidden = false;

    const isMinimal = mode === "minimal";
    const isWar = mode === "war";

    const hp = Math.max(0, Number(data.hp) || 0);
    const maxHp = Math.max(1, Number(data.max_hp) || 1);
    const isFainted = hp <= 0;
    nodes.root.classList.toggle("is-fainted", isFainted);

    const showSprite = Boolean(data.show_sprite && data.sprite_url);
    nodes.spriteWrap.hidden = !showSprite;
    if (showSprite) {
      if (nodes.lastSpriteUrl !== data.sprite_url) {
        nodes.sprite.src = data.sprite_url;
        nodes.lastSpriteUrl = data.sprite_url;
      }
      nodes.sprite.alt = data.name || "";
      nodes.sprite.style.setProperty("--oh-sprite-flip", data.flip ? "-1" : "1");
      if (data.shake) {
        triggerShake(nodes.sprite);
      }
    }

    nodes.owned.hidden = !(flags.show_owned && data.owned);

    const showId = isWar || (!isMinimal && flags.show_id);
    if (showId && data.pokedex_id != null) {
      nodes.idSpan.textContent = "#" + data.pokedex_id;
      nodes.idSpan.hidden = false;
    } else {
      nodes.idSpan.hidden = true;
    }

    nodes.name.textContent = flags.show_name ? String(data.name || "") : "";
    nodes.name.hidden = !flags.show_name;

    nodes.shiny.hidden = !(data.shiny && data.show_shiny);

    const showGen = isWar || (!isMinimal && flags.show_gen);
    if (showGen && data.generation != null) {
      nodes.genSpan.textContent = "G" + data.generation;
      nodes.genSpan.hidden = false;
    } else {
      nodes.genSpan.hidden = true;
    }

    if (flags.show_level && data.level != null) {
      nodes.level.textContent = "Lv." + data.level;
      nodes.level.hidden = false;
    } else {
      nodes.level.hidden = true;
    }

    const effectiveStatus = isFainted ? "fainted" : data.status;
    renderBadges(
      nodes.badges,
      flags.show_status ? effectiveStatus : "",
      data.boosts,
      night,
      mode
    );

    renderTypes(nodes.typesRow, data.types, isWar);

    const showHpBar = Boolean(flags.show_hp_bars);
    const showHpText = !isMinimal && Boolean(flags.show_hp_text);
    nodes.hpRow.hidden = !showHpBar && !showHpText;

    nodes.hpProgress.hidden = !showHpBar;
    if (showHpBar) {
      nodes.hpProgress.max = maxHp;
      nodes.hpProgress.value = Math.min(hp, maxHp);
      nodes.hpProgress.dataset.level = hpLevel(hp, maxHp);
      nodes.hpProgress.setAttribute(
        "aria-label",
        (data.name || "Pokemon") + " HP " + hp + " / " + maxHp
      );
    }

    nodes.hpText.hidden = !showHpText;
    if (showHpText) {
      const pct = Math.round((hp / maxHp) * 100);
      nodes.hpText.textContent = isWar ? `${hp}/${maxHp} · ${pct}%` : `${hp}/${maxHp}`;
    }

    if (nodes.xpRow) {
      const showXpBar = !isMinimal && Boolean(flags.show_xp_bar);
      const showXpValues = isWar || (!isMinimal && Boolean(flags.show_xp_values));
      nodes.xpRow.hidden = !showXpBar && !showXpValues;
      if (nodes.xpProgress) {
        nodes.xpProgress.hidden = !showXpBar;
        if (showXpBar) {
          const xpNext = Math.max(1, Number(data.xp_next) || 1);
          const xpCur = Math.max(0, Math.min(xpNext, Number(data.xp) || 0));
          nodes.xpProgress.max = xpNext;
          nodes.xpProgress.value = xpCur;
          nodes.xpProgress.setAttribute("aria-label", "XP " + xpCur + " / " + xpNext);
        }
      }
      if (nodes.xpText) {
        nodes.xpText.hidden = !showXpValues;
        if (showXpValues) {
          const xpNext = Math.max(1, Number(data.xp_next) || 1);
          const xpCur = Math.max(0, Number(data.xp) || 0);
          nodes.xpText.textContent = "XP " + xpCur + "/" + xpNext;
        }
      }
    }
  }

  function updateWarStrip(payload, mode) {
    if (!els || !els.warStrip) return;
    if (mode !== "war") {
      els.warStrip.hidden = true;
      els.warStrip.textContent = "";
      return;
    }
    const war = (payload && payload.war) || {};
    const txt = labels();
    els.warStrip.textContent = "";

    const leftGroup = document.createElement("div");
    leftGroup.className = "oh-war-group";

    if (war.cards_per_round) {
      const roundPill = document.createElement("span");
      roundPill.className = "oh-war-pill";
      roundPill.textContent = `${txt.roundLabel} ${war.cards_battle_round || 0}/${war.cards_per_round}`;
      leftGroup.appendChild(roundPill);
    }

    if (war.multiplier != null) {
      const multPill = document.createElement("span");
      multPill.className = "oh-war-pill";
      multPill.textContent = `×${Number(war.multiplier).toFixed(war.multiplier % 1 === 0 ? 0 : 1)}`;
      leftGroup.appendChild(multPill);
    }

    const stats = war.main_stats || {};
    const statOrder = [
      ["atk", "ATK"],
      ["def", "DEF"],
      ["spa", "SpA"],
      ["spd", "SpD"],
      ["spe", "SPE"],
    ];
    for (const [key, label] of statOrder) {
      if (stats[key] == null) continue;
      const span = document.createElement("span");
      span.className = "oh-war-stat";
      span.append(document.createTextNode(label + " "));
      const val = document.createElement("b");
      val.textContent = String(stats[key]);
      span.appendChild(val);
      leftGroup.appendChild(span);
    }

    const rightGroup = document.createElement("div");
    rightGroup.className = "oh-war-group";

    if (war.enemy_ability) {
      const ab = document.createElement("span");
      ab.className = "oh-war-stat";
      const val = document.createElement("b");
      val.textContent = String(war.enemy_ability);
      ab.appendChild(val);
      rightGroup.appendChild(ab);
    }

    if (war.enemy_tier) {
      const tier = document.createElement("span");
      tier.className = "oh-war-pill";
      tier.textContent = String(war.enemy_tier);
      rightGroup.appendChild(tier);
    }

    els.warStrip.append(leftGroup, rightGroup);
    els.warStrip.hidden = !leftGroup.children.length && !rightGroup.children.length;
  }

  function updateCenter(payload) {
    if (!els) return;
    const center = els.center;
    center.textContent = "";

    const txt = labels();
    const shortcuts = (payload && payload.shortcuts) || {};
    const enemyFainted = Boolean(payload && payload.enemy && Number(payload.enemy.hp) <= 0);
    const autoMode = Number((payload && payload.automatic_battle) || 0);
    const override = payload && payload.auto_battle_override;

    const isActionState = enemyFainted && autoMode === 0;
    const enteringActions = isActionState && !centerWasActions;
    centerWasActions = isActionState;

    if (isActionState) {
      const catchBtn = document.createElement("button");
      catchBtn.type = "button";
      catchBtn.className = "oh-action-btn oh-action-btn--catch";
      if (enteringActions) catchBtn.classList.add("is-entering");
      const catchIcon = document.createElement("span");
      catchIcon.className = "oh-action-icon";
      catchIcon.innerHTML = POKEBALL_SVG;
      catchBtn.append(catchIcon, document.createTextNode(txt.catchLabel));
      if (shortcuts.catch) {
        const kbd = document.createElement("span");
        kbd.className = "oh-kbd";
        kbd.textContent = String(shortcuts.catch).toUpperCase();
        catchBtn.appendChild(kbd);
      }
      catchBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        sendCmd("onigimon_hud:catch");
      });

      const defeatBtn = document.createElement("button");
      defeatBtn.type = "button";
      defeatBtn.className = "oh-action-btn oh-action-btn--defeat";
      if (enteringActions) defeatBtn.classList.add("is-entering");
      const defeatIcon = document.createElement("span");
      defeatIcon.className = "oh-action-icon";
      defeatIcon.innerHTML = DEFEAT_SWORD_SVG;
      defeatBtn.append(defeatIcon, document.createTextNode(txt.defeatLabel));
      if (shortcuts.defeat) {
        const kbd = document.createElement("span");
        kbd.className = "oh-kbd";
        kbd.textContent = String(shortcuts.defeat).toUpperCase();
        defeatBtn.appendChild(kbd);
      }
      defeatBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        sendCmd("onigimon_hud:defeat");
      });

      center.append(catchBtn, defeatBtn);
      return;
    }

    if (override === "catch" || override === "defeat") {
      const pill = document.createElement("span");
      pill.className = "oh-override-pill";
      pill.textContent = override === "catch" ? txt.catchLabel : txt.defeatLabel;
      center.appendChild(pill);
      return;
    }

    if (payload && payload.show_main) {
      const divider = document.createElement("div");
      divider.className = "oh-divider";
      divider.setAttribute("aria-hidden", "true");
      center.appendChild(divider);
    }
  }

  function renderBagContent(inventory) {
    if (!els) return;
    const txt = labels();
    els.bagTitle.textContent = txt.itemsTitle;
    els.bagCurrencies.textContent = "";
    els.bagBody.textContent = "";

    const inv = inventory || {};
    const currencies = Array.isArray(inv.currencies) ? inv.currencies : [];
    for (const cur of currencies) {
      const pill = document.createElement("span");
      pill.className = "oh-currency-pill";
      pill.title = cur.label || "";
      if (cur.icon_url) {
        const img = document.createElement("img");
        img.src = cur.icon_url;
        img.alt = "";
        pill.appendChild(img);
      }
      const val = document.createElement("span");
      val.textContent = String(cur.count || 0);
      pill.appendChild(val);
      els.bagCurrencies.appendChild(pill);
    }

    const items = Array.isArray(inv.items) ? inv.items : [];
    if (!items.length) {
      const empty = document.createElement("div");
      empty.className = "oh-bag-empty";
      empty.textContent = txt.itemsEmpty;
      els.bagBody.appendChild(empty);
      return;
    }

    const grid = document.createElement("div");
    grid.className = "oh-bag-grid";
    for (const item of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "oh-bag-item";
      btn.disabled = !item.usable;
      btn.title = item.effect ? `${item.label} — ${item.effect}` : item.label;

      if (item.icon_url) {
        const img = document.createElement("img");
        img.src = item.icon_url;
        img.alt = "";
        btn.appendChild(img);
      }

      const meta = document.createElement("div");
      meta.className = "oh-bag-item-meta";
      const name = document.createElement("span");
      name.className = "oh-bag-item-name";
      name.textContent = item.label || item.key;
      meta.appendChild(name);
      if (item.effect) {
        const eff = document.createElement("span");
        eff.className = "oh-bag-item-effect";
        eff.textContent = item.effect;
        meta.appendChild(eff);
      }

      const qty = document.createElement("span");
      qty.className = "oh-bag-item-qty";
      qty.textContent = "×" + item.count;

      btn.append(meta, qty);
      if (item.usable) {
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          sendCmd("onigimon_hud:use_item:" + encodeURIComponent(item.key));
        });
      }
      grid.appendChild(btn);
    }
    els.bagBody.appendChild(grid);
  }

  function renderBagVisibility() {
    if (!els) return;
    els.bagPanel.hidden = !bagOpen || collapsed;
    els.inlineBagBtn.classList.toggle("is-active", bagOpen);
    if (bagOpen && !collapsed) {
      syncBagDirection();
    }
  }

  function toggleBag() {
    bagOpen = !bagOpen;
    if (bagOpen && lastPayload && lastPayload.inventory) {
      renderBagContent(lastPayload.inventory);
    }
    renderBagVisibility();
  }

  function renderVisibility() {
    if (!els) return;
    const payloadHidden = !lastPayload || Boolean(lastPayload.hidden);
    const shouldHide = !enabled || payloadHidden || Boolean(userHidden);
    els.shell.classList.toggle("is-hidden", shouldHide);
    if (shouldHide) {
      bagOpen = false;
      els.bagPanel.hidden = true;
      return;
    }

    els.shell.classList.toggle("is-collapsed", collapsed);
    els.bar.hidden = collapsed;
    els.collapsedPill.hidden = !collapsed;

    if (collapsed) {
      const txt = labels();
      els.collapsedLabel.textContent = txt.showHud;
      const enemy = lastPayload && lastPayload.enemy;
      els.collapsedDot.dataset.level = enemy
        ? hpLevel(Number(enemy.hp) || 0, Math.max(1, Number(enemy.max_hp) || 1))
        : "high";
    }

    renderBagVisibility();
    applyShellPosition();
  }

  function update(payload) {
    const previousPayload = lastPayload;
    lastPayload = payload || null;
    if (!enabled) {
      clear();
      return;
    }

    applyAnkimonSuppression(true);

    if (!payload || payload.hidden) {
      if (els) renderVisibility();
      return;
    }

    if (userHidden === undefined) {
      userHidden = Boolean(payload.hidden_on_startup);
    }

    const ui = ensureHost();
    if (!ui) return;

    const barSize = previousPayload && ui.bar.offsetWidth > 0 && ui.bar.offsetHeight > 0
      ? { width: ui.bar.offsetWidth, height: ui.bar.offsetHeight }
      : null;

    applyCustomAppearance(payload);
    const night = isNightMode(payload);
    const styleCfg = (payload && payload.style) || {};
    const mode =
      styleCfg.mode === "minimal" || styleCfg.mode === "war" ? styleCfg.mode : "battle";

    const flags = payload.flags || {};
    const showMain = Boolean(payload.show_main && payload.main);
    const nextMainHp = showMain && payload.main ? Math.max(0, Number(payload.main.hp) || 0) : null;
    const nextEnemyHp = payload.enemy ? Math.max(0, Number(payload.enemy.hp) || 0) : null;
    const mainJustFainted =
      prevBattle.mainHp !== null && prevBattle.mainHp > 0 && nextMainHp !== null && nextMainHp <= 0;
    const enemyJustFainted =
      prevBattle.enemyHp !== null && prevBattle.enemyHp > 0 && nextEnemyHp !== null && nextEnemyHp <= 0;
    prevBattle = { mainHp: nextMainHp, enemyHp: nextEnemyHp };

    updateFighter(ui.main, showMain ? payload.main : null, flags, night, mode);
    updateFighter(ui.enemy, payload.enemy || null, flags, night, mode);
    updateCenter(payload);
    updateWarStrip(payload, mode);

    const inv = payload.inventory || {};
    const totalCount = Number(inv.total_count) || 0;
    ui.inlineBagCount.textContent = totalCount > 0 ? String(totalCount) : "";
    ui.inlineBagCount.hidden = totalCount <= 0;
    ui.inlineBagBtn.hidden = mode === "minimal";
    ui.hoverBagBtn.hidden = mode !== "minimal";
    if (bagOpen) {
      renderBagContent(inv);
    }

    const txt = labels();
    const shortcuts = payload.shortcuts || {};
    ui.grip.title = txt.dragHint;
    ui.main.spriteWrap.title = txt.inspectHint;
    ui.enemy.spriteWrap.title = txt.inspectHint;
    ui.inlineBagBtn.title = txt.itemsTitle;
    ui.inlineBagBtn.setAttribute("aria-label", txt.itemsTitle);
    ui.hoverBagBtn.title = txt.itemsTitle;
    ui.hoverBagBtn.setAttribute("aria-label", txt.itemsTitle);

    const canCycle = Boolean(payload.can_cycle_team);
    ui.cycleBtn.hidden = !canCycle;
    ui.cycleBtn.title = shortcuts.team_cycle
      ? txt.cycleTeam + " (" + String(shortcuts.team_cycle).toUpperCase() + ")"
      : txt.cycleTeam;
    ui.cycleBtn.setAttribute("aria-label", ui.cycleBtn.title);

    const notifEnabled = payload.ankimon_notifications_enabled !== false;
    ui.muteBtn.innerHTML = notifEnabled ? BELL_SVG : BELL_OFF_SVG;
    ui.muteBtn.classList.toggle("is-muted", !notifEnabled);
    ui.muteBtn.title = notifEnabled ? txt.muteNotifications : txt.unmuteNotifications;
    ui.muteBtn.setAttribute("aria-label", ui.muteBtn.title);
    ui.muteBtn.setAttribute("aria-pressed", String(!notifEnabled));

    ui.minBtn.title = txt.hideHud + " (8)";
    ui.minBtn.setAttribute("aria-label", ui.minBtn.title);

    if (inspectSide) {
      renderInspectDialog(inspectSide);
    }

    renderVisibility();

    if (payload.outcome && payload.outcome.kind) {
      playOutcome(payload.outcome, { mainHp: nextMainHp, enemyHp: nextEnemyHp, previousPayload, barSize });
    } else if (mainJustFainted) {
      playOutcome({ kind: "defeat" }, { mainHp: nextMainHp, enemyHp: nextEnemyHp, previousPayload, barSize });
    } else if (enemyJustFainted) {
      playOutcome({ kind: "ko" }, { mainHp: nextMainHp, enemyHp: nextEnemyHp });
    }
  }

  function showDelta(detail) {
    if (!enabled || !detail || !detail.text) return;
    const ui = ensureHost();
    if (!ui || ui.shell.classList.contains("is-hidden") || collapsed) return;

    const side = detail.side === "main" && !ui.main.root.hidden ? "main" : "enemy";
    const target = side === "main" ? ui.main : ui.enemy;
    const layer = target.deltaLayer;
    if (!layer) return;

    const chip = document.createElement("span");
    chip.className = "oh-delta" + (detail.kind === "heal" ? " is-heal" : "");
    chip.textContent = String(detail.text).trim();
    layer.appendChild(chip);

    if (ui.liveRegion) {
      ui.liveRegion.textContent = String(detail.text).trim();
    }

    let removed = false;
    const cleanup = () => {
      if (removed) return;
      removed = true;
      chip.remove();
    };
    chip.addEventListener("animationend", cleanup, { once: true });
    window.setTimeout(cleanup, 1250);
  }

  function clear() {
    cancelLongPress();
    closeSpriteInspect();
    lastPayload = null;
    bagOpen = false;
    prevBattle = { mainHp: null, enemyHp: null };
    lastOutcomeSeq = 0;
    centerWasActions = false;
    if (outcomeTimer && typeof window.clearTimeout === "function") {
      window.clearTimeout(outcomeTimer);
      outcomeTimer = 0;
    }
    if (themeObserver) {
      try { themeObserver.disconnect(); } catch (_err) {}
      themeObserver = null;
    }
    if (els && els.host) {
      shakeCleanups.get(els.main.sprite)?.();
      shakeCleanups.get(els.enemy.sprite)?.();
      els.host.remove();
    }
    els = null;
  }

  function setEnabled(next) {
    enabled = Boolean(next);
    window.onigimonHudEnabled = enabled;
    applyAnkimonSuppression(enabled);
    if (!enabled) {
      clear();
    }
  }

  function isEditableTarget(target) {
    if (!target || target.nodeType !== 1) return false;
    const tag = target.tagName;
    return (
      tag === "INPUT" ||
      tag === "TEXTAREA" ||
      tag === "SELECT" ||
      target.isContentEditable
    );
  }

  function onHudKeydown(event) {
    if (!enabled) return;
    if (event.key === "Escape" && inspectSide) {
      closeSpriteInspect();
      return;
    }
    if (event.key === "Escape" && bagOpen) {
      bagOpen = false;
      renderBagVisibility();
      return;
    }
    if (event.key !== "8" || event.ctrlKey || event.metaKey || event.altKey) return;
    if (isEditableTarget(event.target)) return;
    if (!lastPayload || lastPayload.hidden) return;
    userHidden = !userHidden;
    if (!userHidden) {
      collapsed = false;
      update(lastPayload);
    } else {
      renderVisibility();
    }
  }

  function onHudPointerdown(event) {
    if (!bagOpen || !els) return;
    const path = typeof event.composedPath === "function" ? event.composedPath() : [];
    if (
      path.includes(els.bagPanel) ||
      path.includes(els.inlineBagBtn) ||
      path.includes(els.hoverBagBtn)
    ) {
      return;
    }
    bagOpen = false;
    renderBagVisibility();
  }

  function onHudResize() {
    if (els && customPosition) {
      applyShellPosition();
    }
  }

  function cleanupGlobalHudListeners() {
    document.removeEventListener("keydown", onHudKeydown);
    document.removeEventListener("pointerdown", onHudPointerdown);
    if (typeof window.removeEventListener === "function") {
      window.removeEventListener("resize", onHudResize);
    }
    clear();
  }

  document.addEventListener("keydown", onHudKeydown);
  document.addEventListener("pointerdown", onHudPointerdown);

  if (typeof window.addEventListener === "function") {
    window.addEventListener("resize", onHudResize, { passive: true });
    window.addEventListener("pagehide", cleanupGlobalHudListeners, { once: true });
  }

  if (enabled) {
    applyAnkimonSuppression(true);
  }

  window.OnigimonHUD = {
    update,
    showDelta,
    playOutcome,
    inspectFighter: openSpriteInspect,
    closeInspect: closeSpriteInspect,
    clear,
    setEnabled,
    isEnabled: () => enabled,
  };
})();
