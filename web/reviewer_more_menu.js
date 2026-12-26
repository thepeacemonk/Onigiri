(function () {
  "use strict";

  if (window.OnigiriReviewerMoreMenu) return;

  const HOST_ID = "onigiri-reviewer-more-menu-host";
  const FLAG_FALLBACK_COLORS = {
    1: "#ff5a5f",
    2: "#ff9f0a",
    3: "#30d158",
    4: "#0a84ff",
    5: "#ff6482",
    6: "#40c8e0",
    7: "#bf5af2"
  };

  let host = null;
  let shadow = null;
  let root = null;
  let backdrop = null;
  let panel = null;
  let state = "closed"; // "closed" | "open" | "closing"
  let closeTimer = null;
  let actionTimer = null;
  let currentData = null;

  function cssText() {
    return window.onigiriMoreMenuCssText || "";
  }

  function isNightMode(fallbackDark) {
    const html = document.documentElement;
    const body = document.body;
    const domDark = [html, body].some(
      (el) =>
        el &&
        (el.classList.contains("night-mode") ||
          el.classList.contains("nightMode") ||
          el.classList.contains("night_mode"))
    );
    return domDark || Boolean(fallbackDark);
  }

  function isRtl() {
    const html = document.documentElement;
    const body = document.body;
    const loc = window.ONIGIRI_LOCALIZATION || {};
    return (
      (html && html.getAttribute("dir") === "rtl") ||
      (body && body.getAttribute("dir") === "rtl") ||
      loc.dir === "rtl" ||
      (html && getComputedStyle(html).direction === "rtl")
    );
  }

  function sendCmd(cmd) {
    if (typeof window.pycmd === "function") {
      window.pycmd(cmd);
    }
  }

  function svgEl(cls, paths, active = false) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", active ? "currentColor" : "none");
    if (active) svg.setAttribute("fill-opacity", "0.2");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", cls);
    paths.forEach((d) => {
      const path = document.createElementNS(ns, "path");
      path.setAttribute("d", d);
      svg.appendChild(path);
    });
    return svg;
  }

  const ICONS = {
    flag: (filled) => svgEl("rm-flag-svg", ["M5 3v18m1.472-7.483a6.6 6.6 0 0 1 5.377.522 6.6 6.6 0 0 0 5.218.573l1.309-.405A.89.89 0 0 0 19 13.36V4.485c0-.89-1.666-.067-2.045.05A6.03 6.03 0 0 1 12 3.904a6.03 6.03 0 0 0-4.955-.633L5.6 3.717a.85.85 0 0 0-.6.813v8.927c0 .756 1.138.173 1.472.06Z"], filled),
    star: (filled) => svgEl("rm-quick-icon", ["M9.15 6.247c.841-1.764 1.262-2.646 1.812-2.967a2.06 2.06 0 0 1 2.077 0c.549.32.97 1.203 1.812 2.967.25.523.374.785.553.993.21.244.473.436.77.56.254.105.54.143 1.115.219 1.939.255 2.908.383 3.382.807.554.495.8 1.249.642 1.975-.135.621-.844 1.294-2.262 2.64-.42.4-.63.599-.773.833a2.1 2.1 0 0 0-.294.906c-.022.273.03.558.136 1.128.356 1.922.534 2.884.277 3.465a2.06 2.06 0 0 1-1.68 1.221c-.633.064-1.492-.402-3.21-1.335-.51-.276-.764-.414-1.03-.478a2.06 2.06 0 0 0-.953 0c-.267.064-.522.202-1.03.478-1.72.933-2.578 1.4-3.21 1.335a2.06 2.06 0 0 1-1.681-1.22c-.257-.582-.079-1.544.277-3.466.106-.57.159-.855.136-1.128a2.06 2.06 0 0 0-.294-.906c-.143-.234-.353-.434-.773-.832-1.418-1.347-2.127-2.02-2.262-2.641a2.06 2.06 0 0 1 .642-1.975c.474-.424 1.444-.552 3.382-.807.574-.076.862-.114 1.115-.22.297-.123.56-.315.77-.56.179-.207.304-.469.553-.992Z"], filled),
    bolt: () => svgEl("rm-quick-icon", ["m6.054 8.38 5.756-4.513c1.638-1.284 2.457-1.926 3.018-1.863.485.055.912.366 1.136.828.26.533-.003 1.58-.53 3.673l-.44 1.753c-.211.838-.316 1.257-.244 1.62.064.32.221.611.45.83.259.249.652.361 1.438.585l.51.146c1.512.432 2.268.648 2.57 1.087.264.382.348.872.23 1.328-.137.526-.772 1.014-2.041 1.99l-5.652 4.342c-1.628 1.25-2.442 1.876-3 1.81a1.46 1.46 0 0 1-1.129-.831c-.257-.532.003-1.565.522-3.63l.394-1.568c.211-.838.316-1.257.244-1.621a1.6 1.6 0 0 0-.45-.83c-.259-.248-.652-.36-1.438-.585l-.568-.162c-1.496-.427-2.244-.64-2.546-1.077a1.63 1.63 0 0 1-.234-1.322c.132-.524.756-1.013 2.004-1.99Z"]),
    sliders: () => svgEl("rm-quick-icon", ["M17 3v7m0 0a3 3 0 0 0-3 3v1a3 3 0 1 0 6 0v-1a3 3 0 0 0-3-3ZM7 16v5m10-1v1M7 3v3m0 0a3 3 0 0 0-3 3v1a3 3 0 1 0 6 0V9a3 3 0 0 0-3-3Z"]),
    info: () => svgEl("rm-quick-icon", ["M12 12v4m0-7.375zM21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"]),
    history: () => svgEl("rm-quick-icon", ["M5.07 3.693a15 15 0 0 0-.487 3.84c0 .339.284.448.56.51h.001m3.66.348a15 15 0 0 1-3.66-.348m0 0a8 8 0 1 1-1.06 5.908M14.001 15l-1.707-1.707a1 1 0 0 1-.293-.707V9"]),
    bury: () => svgEl("rm-row-icon", ["M19 20H5m1-9.83a30.2 30.2 0 0 0 5.406 5.62c.174.14.384.21.594.21m6-5.83a30.2 30.2 0 0 1-5.406 5.62A.95.95 0 0 1 12 16m0 0V4"]),
    suspend: () => svgEl("rm-row-icon", ["M9.501 9v6m5-6v6m6.65-3a9.15 9.15 0 1 1-18.3 0 9.15 9.15 0 0 1 18.3 0Z"]),
    calendar: () => svgEl("rm-row-icon", ["M8 2v2.128M8 6V4.128M16 2v2.128M16 6V4.128M20.96 10c.04.788.04 1.755.04 3 0 2.796 0 4.194-.457 5.296a6 6 0 0 1-3.247 3.247C16.194 22 14.796 22 12 22s-4.193 0-5.296-.457a6 6 0 0 1-3.247-3.247C3 17.194 3 15.796 3 13c0-1.245 0-2.212.04-3m17.92 0c-.05-.982-.163-1.684-.417-2.296a6 6 0 0 0-3.247-3.247A5 5 0 0 0 16 4.127M20.96 10H3.04m0 0c.05-.982.163-1.684.417-2.296a6 6 0 0 1 3.247-3.247A5 5 0 0 1 8 4.127m0 0C8.941 4 10.172 4 12 4s3.059 0 4 .128"]),
    reset: () => svgEl("rm-row-icon", ["M6.215 2.67a15 15 0 0 0-1.049 3.726c-.049.335.215.485.479.586l.094.035m0 0A8 8 0 1 1 4.25 14m1.489-6.983a15 15 0 0 0 3.476.85"]),
    copy: () => svgEl("rm-row-icon", ["M16.902 16.902a4 4 0 0 0 .643-.147 5 5 0 0 0 3.21-3.21C21 12.792 21 11.861 21 10s0-2.792-.245-3.545a5 5 0 0 0-3.21-3.21C16.792 3 15.861 3 14 3s-2.792 0-3.545.245a5 5 0 0 0-3.21 3.21 4 4 0 0 0-.147.643m9.804 9.804C17 16.239 17 15.372 17 14c0-1.861 0-2.792-.245-3.545a5 5 0 0 0-3.21-3.21C12.792 7 11.861 7 10 7c-1.373 0-2.24 0-2.902.098m9.804 9.804a4 4 0 0 1-.147.643 5 5 0 0 1-3.21 3.21C12.792 21 11.861 21 10 21s-2.792 0-3.545-.245a5 5 0 0 1-3.21-3.21C3 16.792 3 15.861 3 14s0-2.792.245-3.545a5 5 0 0 1 3.21-3.21c.198-.065.407-.112.643-.147"]),
    trash: () => svgEl("rm-row-icon", ["m16 6-1.106-2.211a3.236 3.236 0 0 0-5.788 0L8 6M4 6h16m-10 5v5m4-5v5M6 6h12v9c0 1.864 0 2.796-.305 3.53a4 4 0 0 1-2.164 2.165C14.796 21 13.864 21 12 21s-2.796 0-3.53-.305a4 4 0 0 1-2.166-2.164C6 17.796 6 16.864 6 15z"]),
    rewind: () => svgEl("rm-media-icon", ["M11 8a20.4 20.4 0 0 0-3.894 3.702.47.47 0 0 0 0 .596A20.4 20.4 0 0 0 11 16m6-8a20.4 20.4 0 0 0-3.894 3.702.47.47 0 0 0 0 .596A20.4 20.4 0 0 0 17 16"]),
    forward: () => svgEl("rm-media-icon", ["M13 8a20.4 20.4 0 0 1 3.894 3.702.47.47 0 0 1 0 .596A20.4 20.4 0 0 1 13 16M7 8a20.4 20.4 0 0 1 3.894 3.702.47.47 0 0 1 0 .596A20.4 20.4 0 0 1 7 16"]),
    replay: () => svgEl("rm-media-icon", ["M17.783 2.67a15 15 0 0 1 1.049 3.726c.049.335-.215.485-.479.586l-.094.035m0 0A8 8 0 1 0 19.748 14m-1.489-6.983a15 15 0 0 1-3.476.85"]),
    pause: () => svgEl("rm-media-icon", ["M9 6v12m6-12v12"]),
    mic: () => svgEl("rm-media-icon", ["M16.655 11.561a4.28 4.28 0 1 0-4.216-4.218m.002-.022 4.238 4.238-9.908 8.865a2.263 2.263 0 0 1-3.195-3.195z"]),
    volume: () => svgEl("rm-media-icon", ["M17 14a2.9 2.9 0 0 0 .74-.917c.172-.344.26-.711.26-1.083 0-.371-.088-.74-.26-1.082A2.9 2.9 0 0 0 17 10m1 9c.786-.38 1.5-.939 2.102-1.642a7.8 7.8 0 0 0 1.405-2.458c.325-.92.493-1.905.493-2.9s-.168-1.98-.493-2.9a7.8 7.8 0 0 0-1.405-2.457A6.5 6.5 0 0 0 18 5m-4 .088v13.825c0 1.71-1.934 2.706-3.326 1.711L7.86 18.615a4.9 4.9 0 0 0-1.898-.822A4.93 4.93 0 0 1 2 12.959v-1.918a4.93 4.93 0 0 1 3.963-4.833 4.9 4.9 0 0 0 1.898-.823l2.813-2.009c1.392-.994 3.326 0 3.326 1.712Z"]),
    chevron: () => svgEl("rm-chevron", ["M9 18a30.6 30.6 0 0 0 5.817-5.49.8.8 0 0 0 0-1.02A30.6 30.6 0 0 0 9 6"]),
  };

  function makeKbd(text, bare) {
    if (!text) return null;
    const span = document.createElement("span");
    span.className = "rm-kbd" + (bare ? " is-bare" : "");
    span.setAttribute("aria-hidden", "true");
    span.textContent = text;
    return span;
  }

  function makeFlagGlyph(iconUrl, filled) {
    if (iconUrl) {
      const glyph = document.createElement("span");
      glyph.className = "rm-flag-glyph";
      glyph.setAttribute("aria-hidden", "true");
      const safeUrl = 'url("' + String(iconUrl).replace(/"/g, "%22") + '")';
      glyph.style.setProperty("--rm-flag-mask", safeUrl);
      return glyph;
    }
    return ICONS.flag(filled);
  }

  function stripTrailingEllipsis(text) {
    if (!text) return "";
    return String(text).replace(/(?:\.{3}|…)+\s*$/, "").trim();
  }

  function ensureHost() {
    if (!document.body) return null;
    host = document.getElementById(HOST_ID);
    if (!host) {
      shadow = null;
      root = null;
      backdrop = null;
      panel = null;
      host = document.createElement("div");
      host.id = HOST_ID;
      host.style.cssText = [
        "all: initial !important",
        "position: fixed !important",
        "inset: 0 !important",
        "display: block !important",
        "z-index: 2147483200 !important",
        "pointer-events: none !important",
        "contain: layout style paint !important"
      ].join("; ");
      document.body.appendChild(host);
    } else if (shadow && host.shadowRoot !== shadow) {
      shadow = null;
      root = null;
      backdrop = null;
      panel = null;
    }
    if (!shadow) {
      shadow = host.shadowRoot || host.attachShadow({ mode: "open" });
      const style = document.createElement("style");
      style.id = "onigiri-more-menu-style";
      style.textContent = cssText();

      root = document.createElement("div");
      root.id = "onigiri-more-menu-root";

      backdrop = document.createElement("div");
      backdrop.className = "rm-backdrop";
      backdrop.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        requestClose();
      });

      panel = document.createElement("div");
      panel.className = "rm-panel";
      panel.setAttribute("role", "menu");
      panel.setAttribute("aria-label", "More options");
      panel.addEventListener("keydown", handlePanelKeydown);

      root.appendChild(backdrop);
      root.appendChild(panel);
      shadow.appendChild(style);
      shadow.appendChild(root);
    }
    return shadow;
  }

  function focusableButtons() {
    if (!panel) return [];
    return Array.from(panel.querySelectorAll("button:not(:disabled)")).filter(
      (btn) => btn.offsetParent !== null && !btn.hidden
    );
  }

  function handlePanelKeydown(e) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      requestClose();
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const items = focusableButtons();
    if (!items.length) return;
    e.preventDefault();
    e.stopPropagation();
    const active = shadow && shadow.activeElement;
    const idx = items.indexOf(active);
    let nextIdx = 0;
    if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = items.length - 1;
    else if (e.key === "ArrowDown") nextIdx = idx < 0 ? 0 : (idx + 1) % items.length;
    else if (e.key === "ArrowUp") nextIdx = idx <= 0 ? items.length - 1 : idx - 1;
    items[nextIdx].focus({ preventScroll: true });
  }

  function triggerAction(actionId, opts) {
    const o = opts || {};
    if (actionTimer) {
      clearTimeout(actionTimer);
      actionTimer = null;
    }
    if (o.keepOpen) {
      sendCmd("onigiri_more_menu:act:" + actionId);
      if (o.pulseEl) {
        o.pulseEl.classList.remove("is-pulsing");
        void o.pulseEl.offsetWidth;
        o.pulseEl.classList.add("is-pulsing");
        setTimeout(() => o.pulseEl.classList.remove("is-pulsing"), 220);
      }
      return;
    }
    if (o.delayMs && o.delayMs > 0) {
      sendCmd("onigiri_more_menu:act:" + actionId);
      actionTimer = setTimeout(() => {
        actionTimer = null;
        requestClose();
      }, o.delayMs);
      return;
    }
    closeImmediate(true);
    sendCmd("onigiri_more_menu:act:" + actionId);
  }

  function renderPanel(data) {
    currentData = data || {};
    const labels = currentData.labels || {};
    const shortcuts = currentData.shortcuts || {};
    const flags = Array.isArray(currentData.flags) ? currentData.flags : [];
    const activeFlag = Number(currentData.flag || 0);
    let marked = Boolean(currentData.marked);
    let autoAdvance = Boolean(currentData.autoAdvance);
    const hasPrev = Boolean(currentData.hasPreviousCard);
    const customItems = Array.isArray(currentData.customItems) ? currentData.customItems : [];

    panel.textContent = "";

    if (typeof currentData.anchorRight === "number" && isFinite(currentData.anchorRight)) {
      const clamped = Math.max(8, Math.min(200, Math.round(currentData.anchorRight)));
      root.style.setProperty("--rm-anchor-right", clamped + "px");
    } else {
      root.style.removeProperty("--rm-anchor-right");
    }

    // ── 1. Flag Strip ──
    const flagDock = document.createElement("div");
    flagDock.className = "rm-dock rm-section";
    flagDock.style.setProperty("--rm-stagger", "0");

    const flagHeader = document.createElement("div");
    flagHeader.className = "rm-flag-header";

    const flagStatus = document.createElement("div");
    flagStatus.className = "rm-flag-status";
    const flagDot = document.createElement("span");
    flagDot.className = "rm-flag-dot-live";
    const flagName = document.createElement("span");
    flagName.className = "rm-flag-name";
    flagStatus.append(flagDot, flagName);

    const flagHeaderRight = document.createElement("div");
    flagHeaderRight.className = "rm-flag-header-right";
    const flagShortcutHint = document.createElement("span");
    flagShortcutHint.className = "rm-kbd";
    flagShortcutHint.setAttribute("aria-hidden", "true");
    flagShortcutHint.hidden = true;
    const clearBtn = document.createElement("button");
    clearBtn.type = "button";
    clearBtn.className = "rm-flag-clear";
    clearBtn.textContent = labels.clearFlag || "Clear";
    clearBtn.hidden = activeFlag <= 0;

    flagHeaderRight.append(flagShortcutHint, clearBtn);
    flagHeader.append(flagStatus, flagHeaderRight);

    const flagRow = document.createElement("div");
    flagRow.className = "rm-flag-row";

    let currentActiveFlag = activeFlag;

    function updateFlagStatus(previewIndex) {
      const targetIdx = previewIndex !== null && previewIndex !== undefined ? previewIndex : currentActiveFlag;
      const found = flags.find((f) => Number(f.index) === Number(targetIdx));
      if (found) {
        const color = found.color || FLAG_FALLBACK_COLORS[found.index] || "var(--rm-accent)";
        flagDot.style.background = color;
        flagDot.style.transform = "scale(1.15)";
        flagName.textContent = found.label;
        if (found.shortcut) {
          flagShortcutHint.textContent = found.shortcut;
          flagShortcutHint.hidden = false;
        } else {
          flagShortcutHint.hidden = true;
        }
      } else {
        flagDot.style.background = "";
        flagDot.style.transform = "";
        flagName.textContent = labels.flagCard || "Flag Card";
        flagShortcutHint.hidden = true;
      }
      clearBtn.hidden = currentActiveFlag <= 0;
    }

    const liveFlagIcons =
      (window.onigiriReviewerFlagIcons && typeof window.onigiriReviewerFlagIcons === "object")
        ? window.onigiriReviewerFlagIcons
        : {};
    const flagButtons = [];
    flags.forEach((f) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rm-flag-btn";
      btn.setAttribute("aria-label", f.label);
      btn.setAttribute("aria-pressed", Number(f.index) === currentActiveFlag ? "true" : "false");
      const flagColor = f.color || "var(--flag-" + f.index + ", " + (FLAG_FALLBACK_COLORS[f.index] || "#ff5a5f") + ")";
      const iconUrl = f.iconUrl || liveFlagIcons[String(f.index)] || "";
      btn.style.setProperty("--rm-flag-color", flagColor);
      if (Number(f.index) === currentActiveFlag) btn.classList.add("is-active");
      btn.appendChild(makeFlagGlyph(iconUrl, Number(f.index) === currentActiveFlag));

      btn.addEventListener("pointerenter", () => updateFlagStatus(f.index));
      btn.addEventListener("focus", () => updateFlagStatus(f.index));
      btn.addEventListener("pointerleave", () => updateFlagStatus(null));
      btn.addEventListener("blur", () => updateFlagStatus(null));

      btn.addEventListener("click", () => {
        const nextFlag = currentActiveFlag === Number(f.index) ? 0 : Number(f.index);
        currentActiveFlag = nextFlag;
        flagButtons.forEach((item) => {
          const on = item.index === currentActiveFlag;
          item.btn.classList.toggle("is-active", on);
          item.btn.setAttribute("aria-pressed", on ? "true" : "false");
          item.btn.replaceChildren(makeFlagGlyph(item.iconUrl, on));
        });
        updateFlagStatus(null);
        triggerAction("flag:" + f.index, { delayMs: 180 });
      });

      flagButtons.push({ index: Number(f.index), btn, iconUrl });
      flagRow.appendChild(btn);
    });

    clearBtn.addEventListener("click", () => {
      currentActiveFlag = 0;
      flagButtons.forEach((item) => {
        item.btn.classList.remove("is-active");
        item.btn.setAttribute("aria-pressed", "false");
        item.btn.replaceChildren(makeFlagGlyph(item.iconUrl, false));
      });
      updateFlagStatus(null);
      triggerAction("flag:0", { delayMs: 150 });
    });

    updateFlagStatus(null);
    flagDock.append(flagHeader, flagRow);
    panel.appendChild(flagDock);

    // ── 2. Quick Actions Grid (Mark, Auto Advance, Options, Info + Prev) ──
    const quickGrid = document.createElement("div");
    quickGrid.className = "rm-quick-grid rm-section";
    quickGrid.style.setProperty("--rm-stagger", "1");

    function makeQuickBtn(opts) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rm-quick-btn" + (opts.cls ? " " + opts.cls : "");
      if (typeof opts.pressed === "boolean") {
        btn.setAttribute("aria-pressed", opts.pressed ? "true" : "false");
      }
      const iconEl = opts.icon();
      const lbl = document.createElement("span");
      lbl.className = "rm-quick-label";
      lbl.textContent = opts.label;
      btn.append(iconEl, lbl);
      const kbd = makeKbd(opts.shortcut, false);
      if (kbd) btn.appendChild(kbd);
      return btn;
    }

    // Mark Note
    const markBtn = makeQuickBtn({
      cls: "is-mark",
      pressed: marked,
      icon: () => ICONS.star(marked),
      label: labels.markNote || "Mark",
      shortcut: shortcuts.mark
    });
    markBtn.addEventListener("click", () => {
      marked = !marked;
      markBtn.setAttribute("aria-pressed", marked ? "true" : "false");
      markBtn.replaceChild(ICONS.star(marked), markBtn.firstChild);
      triggerAction("mark", { delayMs: 180 });
    });
    quickGrid.appendChild(markBtn);

    // Auto Advance
    const autoBtn = makeQuickBtn({
      cls: "is-auto",
      pressed: autoAdvance,
      icon: () => ICONS.bolt(),
      label: labels.autoAdvance || "Auto",
      shortcut: shortcuts.autoAdvance
    });
    autoBtn.addEventListener("click", () => {
      autoAdvance = !autoAdvance;
      autoBtn.setAttribute("aria-pressed", autoAdvance ? "true" : "false");
      triggerAction("auto_advance", { delayMs: 180 });
    });
    quickGrid.appendChild(autoBtn);

    // Deck Options
    const optionsBtn = makeQuickBtn({
      icon: () => ICONS.sliders(),
      label: labels.options || "Options",
      shortcut: shortcuts.options
    });
    optionsBtn.addEventListener("click", () => triggerAction("options"));
    quickGrid.appendChild(optionsBtn);

    // Card Info + optional Prev Card Info
    const infoCell = document.createElement("div");
    infoCell.className = "rm-quick-cell";
    const infoBtn = makeQuickBtn({
      icon: () => ICONS.info(),
      label: labels.cardInfo || "Card Info",
      shortcut: shortcuts.cardInfo
    });
    infoBtn.addEventListener("click", () => triggerAction("card_info"));
    infoCell.appendChild(infoBtn);

    if (hasPrev) {
      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "rm-prev-info-btn";
      prevBtn.setAttribute(
        "aria-label",
        (labels.previousCardInfo || "Previous Card Info") +
          (shortcuts.previousCardInfo ? " (" + shortcuts.previousCardInfo + ")" : "")
      );
      prevBtn.title =
        (labels.previousCardInfo || "Previous Card Info") +
        (shortcuts.previousCardInfo ? " · " + shortcuts.previousCardInfo : "");
      prevBtn.appendChild(ICONS.history());
      prevBtn.addEventListener("click", () => triggerAction("prev_card_info"));
      infoCell.appendChild(prevBtn);
    }
    quickGrid.appendChild(infoCell);
    panel.appendChild(quickGrid);

    // ── 3. Card & Note Actions ──
    const actionsSection = document.createElement("div");
    actionsSection.className = "rm-dock rm-section-list rm-section";
    actionsSection.style.setProperty("--rm-stagger", "2");

    function makeSplitRow(iconFn, titleText, leftLabel, leftShortcut, leftAct, rightLabel, rightShortcut, rightAct) {
      const row = document.createElement("div");
      row.className = "rm-split-row";

      const left = document.createElement("div");
      left.className = "rm-split-left";
      left.appendChild(iconFn());
      const title = document.createElement("span");
      title.className = "rm-split-title";
      title.textContent = titleText;
      left.appendChild(title);

      const pills = document.createElement("div");
      pills.className = "rm-split-pills";

      [
        { label: leftLabel, kbd: leftShortcut, act: leftAct },
        { label: rightLabel, kbd: rightShortcut, act: rightAct }
      ].forEach((spec) => {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "rm-mini-pill";
        const span = document.createElement("span");
        span.textContent = spec.label;
        pill.appendChild(span);
        const kbd = makeKbd(spec.kbd, true);
        if (kbd) pill.appendChild(kbd);
        pill.addEventListener("click", () => triggerAction(spec.act));
        pills.appendChild(pill);
      });

      row.append(left, pills);
      return row;
    }

    function makeActionRow(opts) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rm-item-btn" + (opts.danger ? " is-danger" : "");
      btn.appendChild(opts.icon());
      const lbl = document.createElement("span");
      lbl.className = "rm-item-label";
      lbl.textContent = opts.label;
      btn.appendChild(lbl);
      const kbd = makeKbd(opts.shortcut, false);
      if (kbd) btn.appendChild(kbd);
      btn.addEventListener("click", () => triggerAction(opts.action));
      return btn;
    }

    actionsSection.appendChild(
      makeSplitRow(
        ICONS.bury,
        labels.buryGroup || "Bury",
        labels.cardWord || "Card",
        shortcuts.buryCard,
        "bury_card",
        labels.noteWord || "Note",
        shortcuts.buryNote,
        "bury_note"
      )
    );
    actionsSection.appendChild(
      makeSplitRow(
        ICONS.suspend,
        labels.suspendGroup || "Suspend",
        labels.cardWord || "Card",
        shortcuts.suspendCard,
        "suspend_card",
        labels.noteWord || "Note",
        shortcuts.suspendNote,
        "suspend_note"
      )
    );

    const div1 = document.createElement("div");
    div1.className = "rm-divider";
    actionsSection.appendChild(div1);

    actionsSection.appendChild(
      makeActionRow({
        icon: ICONS.calendar,
        label: stripTrailingEllipsis(labels.setDueDate) || "Set Due Date",
        shortcut: shortcuts.setDueDate,
        action: "set_due"
      })
    );
    actionsSection.appendChild(
      makeActionRow({
        icon: ICONS.reset,
        label: stripTrailingEllipsis(labels.resetCard) || "Reset Card",
        shortcut: shortcuts.resetCard,
        action: "reset_card"
      })
    );
    actionsSection.appendChild(
      makeActionRow({
        icon: ICONS.copy,
        label: stripTrailingEllipsis(labels.createCopy) || "Create Copy",
        shortcut: shortcuts.createCopy,
        action: "create_copy"
      })
    );
    actionsSection.appendChild(
      makeActionRow({
        icon: ICONS.trash,
        label: stripTrailingEllipsis(labels.deleteNote) || "Delete Note",
        shortcut: shortcuts.deleteNote,
        action: "delete_note",
        danger: true
      })
    );

    panel.appendChild(actionsSection);

    // ── 4. Audio & Voice Dock ──
    const mediaDock = document.createElement("div");
    mediaDock.className = "rm-dock rm-section";
    mediaDock.style.setProperty("--rm-stagger", "3");

    const mediaRow = document.createElement("div");
    mediaRow.className = "rm-media-row";

    function makeMediaBtn(opts) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "rm-media-btn";
      if (opts.title) {
        btn.title = opts.title + (opts.shortcut ? " (" + opts.shortcut + ")" : "");
      }
      btn.appendChild(opts.icon());
      if (opts.label) {
        const lbl = document.createElement("span");
        lbl.className = "rm-media-label";
        lbl.textContent = opts.label;
        btn.appendChild(lbl);
      }
      const kbd = makeKbd(opts.shortcut, true);
      if (kbd && opts.showKbd) btn.appendChild(kbd);
      btn.addEventListener("click", () => {
        triggerAction(opts.action, { keepOpen: Boolean(opts.keepOpen), pulseEl: btn });
      });
      return btn;
    }

    mediaRow.append(
      makeMediaBtn({
        icon: ICONS.rewind,
        label: "-5s",
        title: labels.audioBack || "Audio -5s",
        shortcut: shortcuts.audioBack,
        action: "seek_back",
        keepOpen: true
      }),
      makeMediaBtn({
        icon: ICONS.replay,
        label: labels.replayShort || "Replay",
        title: labels.replayAudio || "Replay Audio",
        shortcut: shortcuts.replayAudio,
        action: "replay_audio",
        keepOpen: true
      }),
      makeMediaBtn({
        icon: ICONS.pause,
        label: "",
        title: labels.pauseAudio || "Pause Audio",
        shortcut: shortcuts.pauseAudio,
        action: "pause_audio",
        keepOpen: true,
        showKbd: true
      }),
      makeMediaBtn({
        icon: ICONS.forward,
        label: "+5s",
        title: labels.audioForward || "Audio +5s",
        shortcut: shortcuts.audioForward,
        action: "seek_fwd",
        keepOpen: true
      })
    );

    const voiceRow = document.createElement("div");
    voiceRow.className = "rm-voice-row";
    voiceRow.append(
      makeMediaBtn({
        icon: ICONS.mic,
        label: labels.recordShort || "Record",
        title: labels.recordVoice || "Record Own Voice",
        shortcut: shortcuts.recordVoice,
        action: "record_voice",
        keepOpen: false,
        showKbd: true
      }),
      makeMediaBtn({
        icon: ICONS.volume,
        label: labels.playVoiceShort || "Replay",
        title: labels.replayVoice || "Replay Own Voice",
        shortcut: shortcuts.replayVoice,
        action: "replay_voice",
        keepOpen: true,
        showKbd: true
      })
    );

    mediaDock.append(mediaRow, voiceRow);
    panel.appendChild(mediaDock);

    // ── 5. Third-party Add-on Extensions (only if present) ──
    if (customItems.length > 0) {
      const extSection = document.createElement("div");
      extSection.className = "rm-dock rm-section-list rm-section";
      extSection.style.setProperty("--rm-stagger", "4");

      const heading = document.createElement("div");
      heading.className = "rm-custom-heading";
      heading.textContent = labels.extensions || "Add-ons";
      extSection.appendChild(heading);

      function buildCustomItem(item, container) {
        if (item.type === "separator") {
          const hr = document.createElement("div");
          hr.className = "rm-divider";
          container.appendChild(hr);
          return;
        }
        if (item.type === "submenu" && Array.isArray(item.items)) {
          const toggle = document.createElement("button");
          toggle.type = "button";
          toggle.className = "rm-item-btn rm-submenu-toggle";
          toggle.setAttribute("aria-expanded", "false");
          if (item.disabled) toggle.disabled = true;

          const lbl = document.createElement("span");
          lbl.className = "rm-item-label";
          lbl.textContent = item.label || "";
          toggle.append(lbl, ICONS.chevron());

          const subList = document.createElement("div");
          subList.className = "rm-submenu-list";
          item.items.forEach((child) => buildCustomItem(child, subList));

          toggle.addEventListener("click", () => {
            const nextOpen = toggle.getAttribute("aria-expanded") !== "true";
            toggle.setAttribute("aria-expanded", nextOpen ? "true" : "false");
            subList.classList.toggle("is-open", nextOpen);
          });
          container.append(toggle, subList);
          return;
        }
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "rm-item-btn";
        if (item.disabled) btn.disabled = true;
        if (item.checkable) {
          const check = document.createElement("span");
          check.className = "rm-check-dot";
          check.textContent = item.checked ? "✓" : "";
          btn.appendChild(check);
        }
        const lbl = document.createElement("span");
        lbl.className = "rm-item-label";
        lbl.textContent = item.label || "";
        btn.appendChild(lbl);
        if (item.shortcut) {
          const kbd = makeKbd(item.shortcut, false);
          if (kbd) btn.appendChild(kbd);
        }
        btn.addEventListener("click", () => {
          closeImmediate(true);
          sendCmd("onigiri_more_menu:custom:" + String(item.id));
        });
        container.appendChild(btn);
      }

      customItems.forEach((item) => buildCustomItem(item, extSection));
      panel.appendChild(extSection);
    }
  }

  function syncEnvironment() {
    if (!host || !root) return;
    host.classList.toggle("night-mode", isNightMode(currentData && currentData.dark));
    root.classList.toggle("is-rtl", isRtl());
  }

  function open(data, focusFirst) {
    ensureHost();
    if (!panel) return;
    if (closeTimer) {
      clearTimeout(closeTimer);
      closeTimer = null;
    }
    if (actionTimer) {
      clearTimeout(actionTimer);
      actionTimer = null;
    }
    renderPanel(data);
    syncEnvironment();

    panel.classList.remove("is-closing");
    panel.classList.add("is-visible");
    // Restart entrance animation cleanly
    panel.classList.remove("is-open");
    void panel.offsetWidth;
    panel.classList.add("is-open");

    backdrop.classList.add("is-active");
    state = "open";

    if (focusFirst) {
      const items = focusableButtons();
      if (items.length) {
        items[0].focus({ preventScroll: true });
      }
    }
  }

  function closeImmediate(skipNotify) {
    if (closeTimer) {
      clearTimeout(closeTimer);
      closeTimer = null;
    }
    if (actionTimer) {
      clearTimeout(actionTimer);
      actionTimer = null;
    }
    if (!panel) {
      state = "closed";
      return;
    }
    panel.classList.remove("is-open", "is-closing", "is-visible");
    backdrop.classList.remove("is-active");
    state = "closed";
    if (!skipNotify) {
      sendCmd("onigiri_more_menu:closed");
    }
  }

  function close() {
    if (state === "closed" || !panel) return;
    if (state === "closing") return;
    if (actionTimer) {
      clearTimeout(actionTimer);
      actionTimer = null;
    }
    state = "closing";
    backdrop.classList.remove("is-active");
    panel.classList.remove("is-open");
    panel.classList.add("is-closing");
    closeTimer = setTimeout(() => {
      closeTimer = null;
      if (state === "closing") {
        panel.classList.remove("is-closing", "is-visible");
        state = "closed";
      }
    }, 135);
  }

  function requestClose() {
    if (state === "closed" || state === "closing") return;
    close();
    sendCmd("onigiri_more_menu:closed");
  }

  function observeTheme() {
    const observer = new MutationObserver(() => {
      if (state !== "closed") syncEnvironment();
    });
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "dir"]
    });
    if (document.body) {
      observer.observe(document.body, {
        attributes: true,
        attributeFilter: ["class", "dir"]
      });
    }
    window.addEventListener("pagehide", () => observer.disconnect(), { once: true });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", observeTheme, { once: true });
  } else {
    observeTheme();
  }

  window.OnigiriReviewerMoreMenu = {
    open,
    close,
    closeImmediate,
    isOpen: () => state === "open"
  };
})();
