(function () {
  "use strict";

  var C = BENTO_SETTINGS_CONTEXT || {};
  var pages = C.pages || [];
  var current = C.initialPage || (pages[0] && pages[0].id);
  var values = {};
  var timer = 0;
  var inFlight = false;
  var pending = {};
  var activePicker = null;
  var previewRevision = 0;
  var cancelPreviewSwap = null;

  // Dooicons Stroke. Keep the standalone settings page usable offline.
  var ICONS = {
    "arrow-right": '<path d="M15.17 6a30.2 30.2 0 0 1 5.62 5.406c.14.174.21.384.21.594m-5.83 6a30.2 30.2 0 0 0 5.62-5.406A.95.95 0 0 0 21 12m0 0H3"/>',
    "award": '<path d="M16.365 14.472 18 22c-4.286-2.664-7.714-2.664-12 0l1.635-7.528m8.73 0a7 7 0 1 0-8.73 0m8.73 0A6.97 6.97 0 0 1 12 16a6.97 6.97 0 0 1-4.365-1.528"/>',
    "bluetooth": '<path d="M4 7.935c2.614 1.08 5.125 2.222 7.484 3.605m0 0q.386.226.765.46m-.765-.46-.305-9.023c0-.384.418-.633.774-.462 2.055.992 3.92 2.093 5.577 3.692a1.51 1.51 0 0 1 0 2.188c-1.643 1.586-3.411 2.91-5.28 4.065m-.766-.46v.92m.765-.46c1.87 1.155 3.638 2.48 5.281 4.065a1.51 1.51 0 0 1 0 2.188c-1.655 1.597-3.528 2.703-5.577 3.692-.356.171-.774-.078-.774-.462l.305-9.023m.765-.46q-.38.235-.765.46m0 0c-2.36 1.383-4.87 2.525-7.484 3.605"/>',
    "bookmark-plus": '<path d="M12 13v-3m0 0V7m0 3H9m3 0h3m4-1v13l-1.794-1.537c-1.848-1.584-2.771-2.376-3.808-2.678a5 5 0 0 0-2.796 0c-1.037.302-1.96 1.094-3.808 2.678L5 22V9c0-1.861 0-2.792.245-3.545a5 5 0 0 1 3.21-3.21C9.208 2 10.139 2 12 2s2.792 0 3.545.245a5 5 0 0 1 3.21 3.21C19 6.208 19 7.139 19 9Z"/>',
    "check": '<path d="m5.5 12.5 4.517 5.225.4-.701a28.6 28.6 0 0 1 8.7-9.42L20 7"/>',
    "chevron-down": '<path d="M6 9a30.6 30.6 0 0 0 5.49 5.817c.3.244.72.244 1.02 0A30.6 30.6 0 0 0 18 9"/>',
    "circle-alert": '<path d="M12 12.624v-4M12 16zm9-4a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"/>',
    "circle-check": '<path d="m8.5 12.513 2.341 2.338A15 15 0 0 1 15.4 9.915l.101-.069M21.15 12a9.15 9.15 0 1 1-18.3 0 9.15 9.15 0 0 1 18.3 0Z"/>',
    "circle-help": '<path d="M9.281 9.719A2.719 2.719 0 1 1 13.478 12c-.724.47-1.478 1.137-1.478 2m0 3zm9-5a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"/>',
    "clock-3": '<path d="M12 8v4.816a.5.5 0 0 0 .231.422L15 15m6.15-3a9.15 9.15 0 1 1-18.3 0 9.15 9.15 0 0 1 18.3 0Z"/>',
    "cloud-sun": '<path d="m10.582 2.27.022-.097M2.173 7.496l.097.022m3.015-4.43.054.085m9.588 2.166.084-.053M3.087 12.814l.085-.054m5.115 2.173a5.7 5.7 0 0 1-.136-1.71m0 0A3.9 3.9 0 0 0 8.57 21h8.666a4.767 4.767 0 0 0 1.88-9.149 5.636 5.636 0 0 0-6.167-3.792m-4.798 5.163q.011-.16.032-.318m4.766-4.845a4 4 0 1 0-4.77 4.844h.004M12.95 8.06a5.64 5.64 0 0 0-4.766 4.845"/>',
    "folder-open": '<path d="M20.961 9.997c-.289-.017-.647-.017-1.102-.017H8.445c-.875 0-1.313 0-1.68.151a2 2 0 0 0-.82.627c-.242.314-.357.736-.587 1.581L4.1 16.96c-.374 1.374-.561 2.061-.402 2.604a2 2 0 0 0 .963 1.192m16.3-10.758c.39.023.654.078.861.205.317.194.55.5.655.856.119.407-.021.922-.302 1.952l-.89 3.271c-.46 1.69-.69 2.535-1.175 3.163a4 4 0 0 1-1.64 1.253c-.733.303-1.61.303-3.36.303H7.187c-1.338 0-2.047 0-2.527-.245m16.3-10.758c-.047-.783-.155-1.339-.397-1.813a4 4 0 0 0-1.748-1.748C17.96 6 16.84 6 14.6 6h-1.316c-.47 0-.704 0-.917-.065a1.5 1.5 0 0 1-.517-.276c-.172-.142-.302-.337-.562-.728l-.575-.862c-.261-.391-.391-.586-.563-.728a1.5 1.5 0 0 0-.517-.276C9.42 3 9.185 3 8.716 3H8.4c-2.24 0-3.36 0-4.216.436a4 4 0 0 0-1.748 1.748C2 6.04 2 7.16 2 9.4v5.2c0 2.24 0 3.36.436 4.216a4 4 0 0 0 1.748 1.748q.224.114.477.19"/>',
    "headphones": '<path d="M20.993 15.618a2.378 2.378 0 0 0-4.572-1.31l-1.049 3.658a2.378 2.378 0 1 0 4.572 1.31zm0 0a9.5 9.5 0 0 0 .519-3.106 9.512 9.512 0 1 0-19.024 0c0 1.088.182 2.132.518 3.105m17.987.001-.007.022m-17.98-.023a2.378 2.378 0 0 1 4.573-1.309l1.048 3.658a2.378 2.378 0 0 1-4.571 1.31zm0 0 .018.052"/>',
    "heart": '<path d="M12 21c1 0 10-5.023 10-12.056 0-5.437-6.837-8.282-10-3.517C8.832.653 2 3.502 2 8.944 2 15.977 11 21 12 21Z"/>',
    "history": '<path d="M5.07 3.693a15 15 0 0 0-.487 3.84c0 .339.284.448.56.51h.001m3.66.348a15 15 0 0 1-3.66-.348m0 0a8 8 0 1 1-1.06 5.908M14.001 15l-1.707-1.707a1 1 0 0 1-.293-.707V9"/>',
    "image": '<path d="M21.999 10H21c-1.393 0-2.09 0-2.676.06A11.5 11.5 0 0 0 8.06 20.324c-.02.2-.034.415-.043.665M22 10v3c0 2.8 0 4.2-.545 5.27a5 5 0 0 1-2.185 2.185C18.2 21 16.8 21 14 21h-4c-.756 0-1.41 0-1.983-.01M22 10c-.008-2.15-.068-3.336-.544-4.27a5 5 0 0 0-2.185-2.185C18.2 3 16.8 3 14 3h-4c-2.8 0-4.2 0-5.27.545A5 5 0 0 0 2.545 5.73C2 6.8 2 8.2 2 11v2c0 2.8 0 4.2.545 5.27a5 5 0 0 0 2.185 2.185c.78.398 1.738.505 3.287.534M7.5 9.5a1 1 0 1 1 0-2 1 1 0 0 1 0 2Z"/>',
    "layout-dashboard": '<path d="M3 6.2c0-1.12 0-1.68.218-2.108a2 2 0 0 1 .874-.874C4.52 3 5.08 3 6.2 3h.6c1.12 0 1.68 0 2.108.218a2 2 0 0 1 .874.874C10 4.52 10 5.08 10 6.2v.6c0 1.12 0 1.68-.218 2.108a2 2 0 0 1-.874.874C8.48 10 7.92 10 6.8 10h-.6c-1.12 0-1.68 0-2.108-.218a2 2 0 0 1-.874-.874C3 8.48 3 7.92 3 6.8z"/><path d="M3.813 19.763c-.792-.792-1.188-1.188-1.336-1.645a2 2 0 0 1 0-1.236c.148-.457.544-.853 1.336-1.645l.424-.424c.793-.792 1.189-1.188 1.645-1.336a2 2 0 0 1 1.236 0c.457.148.853.544 1.645 1.336l.424.424c.792.792 1.188 1.188 1.337 1.645a2 2 0 0 1 0 1.236c-.149.457-.545.853-1.337 1.645l-.424.424c-.792.792-1.188 1.188-1.645 1.336a2 2 0 0 1-1.236 0c-.456-.148-.852-.544-1.645-1.336z"/><path d="M14 6.5a3.5 3.5 0 1 1 7 0 3.5 3.5 0 0 1-7 0Z"/><path d="M14 17.2c0-1.12 0-1.68.218-2.108a2 2 0 0 1 .874-.874C15.52 14 16.08 14 17.2 14h.6c1.12 0 1.68 0 2.108.218a2 2 0 0 1 .874.874C21 15.52 21 16.08 21 17.2v.6c0 1.12 0 1.68-.218 2.108a2 2 0 0 1-.874.874C19.48 21 18.92 21 17.8 21h-.6c-1.12 0-1.68 0-2.108-.218a2 2 0 0 1-.874-.874C14 19.48 14 18.92 14 17.8z"/>',
    "leaf": '<path d="M13 10.5s-8 3.5-8 10"/><path d="M5.34 18.212C.34 2.712 15.5 7 19 3c3.082 11.5-1.16 19.712-13.66 15.212Z"/>',
    "lock": '<path d="M12 17v-2m0 0c.513 0 .929-.448.929-1s-.416-1-.929-1-.929.448-.929 1 .416 1 .929 1Zm5.573-5.761V9c0-3.314-2.495-6-5.573-6S6.427 5.686 6.427 9v.239m11.146 0C16.887 9 15.965 9 14.303 9H9.697c-1.662 0-2.584 0-3.27.239m11.146 0q.126.043.242.098c.951.45 1.684 1.307 2.021 2.366.253.793.176 1.794.02 3.795-.133 1.723-.2 2.584-.507 3.26-.41.901-1.119 1.604-1.987 1.969-.65.273-1.454.273-3.06.273H9.698c-1.605 0-2.408 0-3.06-.273-.867-.365-1.577-1.068-1.986-1.969-.308-.676-.374-1.537-.508-3.26-.154-2.001-.232-3.002.02-3.795.338-1.059 1.071-1.916 2.022-2.366q.117-.056.242-.098"/>',
    "monitor": '<path d="M17 22H7m5-5v5m-7.6-5h15.2c.84 0 1.26 0 1.581-.163a1.5 1.5 0 0 0 .656-.656c.163-.32.163-.74.163-1.581V4.4c0-.84 0-1.26-.163-1.581a1.5 1.5 0 0 0-.656-.656C20.861 2 20.441 2 19.6 2H4.4c-.84 0-1.26 0-1.581.163a1.5 1.5 0 0 0-.656.656C2 3.139 2 3.559 2 4.4v10.2c0 .84 0 1.26.163 1.581a1.5 1.5 0 0 0 .656.656c.32.163.74.163 1.581.163Z"/>',
    "moon": '<path d="M21 11.966A6.5 6.5 0 1 1 12.035 3H12a9 9 0 1 0 9 9z"/>',
    "paintbrush": '<path d="M9.484 11a7.83 7.83 0 0 1 3.639-4.094l7.27-3.848c.414-.22.862.229.643.643l-3.849 7.27A7.83 7.83 0 0 1 13 14.645m-8.224.627c-.652.79-.413 1.668-.784 2.523A2.05 2.05 0 0 1 2 19.009c1.42 2.468 5.013 2.67 6.721.446.933-1.215 1.402-3.017.13-4.29-1.217-1.216-3.05-1.138-4.075.107Z"/>',
    "pencil": '<path d="M3.066 18.315c.01-.377.014-.565.06-.742q.06-.237.19-.445c.096-.155.228-.288.494-.555l13.053-13.11a1.57 1.57 0 0 1 1.964-.212 6.3 6.3 0 0 1 1.932 1.965c.404.65.273 1.473-.258 2.006L7.528 20.252c-.275.277-.413.415-.574.514a1.6 1.6 0 0 1-.46.19c-.183.045-.378.044-.767.044L3 20.995z"/>',
    "plus": '<path d="M12 19v-7m0 0V5m0 7H5m7 0h7"/>',
    "rotate-ccw": '<path d="M6.215 2.67a15 15 0 0 0-1.049 3.726c-.049.335.215.485.479.586l.094.035m0 0A8 8 0 1 1 4.25 14m1.489-6.983a15 15 0 0 0 3.476.85"/>',
    "settings-2": '<path d="M3 7h7m0 0a3 3 0 0 0 3 3h1a3 3 0 1 0 0-6h-1a3 3 0 0 0-3 3Zm6 10h5M20 7h1M3 17h3m0 0a3 3 0 0 0 3 3h1a3 3 0 1 0 0-6H9a3 3 0 0 0-3 3Z"/>',
    "sliders-horizontal": '<path d="M17 3v7m0 0a3 3 0 0 0-3 3v1a3 3 0 1 0 6 0v-1a3 3 0 0 0-3-3ZM7 16v5m10-1v1M7 3v3m0 0a3 3 0 0 0-3 3v1a3 3 0 1 0 6 0V9a3 3 0 0 0-3-3Z"/>',
    "star": '<path d="M9.15 6.247c.841-1.764 1.262-2.646 1.812-2.967a2.06 2.06 0 0 1 2.077 0c.549.32.97 1.203 1.812 2.967.25.523.374.785.553.993.21.244.473.436.77.56.254.105.54.143 1.115.219 1.939.255 2.908.383 3.382.807.554.495.8 1.249.642 1.975-.135.621-.844 1.294-2.262 2.64-.42.4-.63.599-.773.833a2.1 2.1 0 0 0-.294.906c-.022.273.03.558.136 1.128.356 1.922.534 2.884.277 3.465a2.06 2.06 0 0 1-1.68 1.221c-.633.064-1.492-.402-3.21-1.335-.51-.276-.764-.414-1.03-.478a2.06 2.06 0 0 0-.953 0c-.267.064-.522.202-1.03.478-1.72.933-2.578 1.4-3.21 1.335a2.06 2.06 0 0 1-1.681-1.22c-.257-.582-.079-1.544.277-3.466.106-.57.159-.855.136-1.128a2.06 2.06 0 0 0-.294-.906c-.143-.234-.353-.434-.773-.832-1.418-1.347-2.127-2.02-2.262-2.641a2.06 2.06 0 0 1 .642-1.975c.474-.424 1.444-.552 3.382-.807.574-.076.862-.114 1.115-.22.297-.123.56-.315.77-.56.179-.207.304-.469.553-.992Z"/>',
    "sticky-note": '<path d="M3 7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v6a8 8 0 0 1-8 8H7a4 4 0 0 1-4-4z"/><path d="M21 9c0 1.146 0 1.72-.167 2.178a2.77 2.77 0 0 1-1.655 1.655C18.719 13 18.146 13 17 13h-1.046c-1.034 0-1.551 0-1.946.201-.347.177-.63.46-.807.807-.201.395-.201.912-.201 1.946V17c0 1.146 0 1.72-.167 2.178a2.77 2.77 0 0 1-1.655 1.655C10.719 21 10.146 21 9 21"/>',
    "sun": '<path d="M12 23v-1m-7.778-2.222.707-.707M1 12h1m2.222-7.778.707.707M12 2V1m7.071 3.929.707-.707M22 12h1m-3.929 7.071.707.707M18 12a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z"/>',
    "trash-2": '<path d="m16 6-1.106-2.211a3.236 3.236 0 0 0-5.788 0L8 6M4 6h16m-10 5v5m4-5v5M6 6h12v9c0 1.864 0 2.796-.305 3.53a4 4 0 0 1-2.164 2.165C14.796 21 13.864 21 12 21s-2.796 0-3.53-.305a4 4 0 0 1-2.166-2.164C6 17.796 6 16.864 6 15z"/>',
    "user": '<path d="M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z"/><path d="M16 15H8a4 4 0 0 0-4 4 2 2 0 0 0 2 2h12a2 2 0 0 0 2-2 4 4 0 0 0-4-4Z"/>',
    "x": '<path d="m6 18 6-6m0 0 6-6m-6 6L6 6m6 6 6 6"/>'
  };

  var PAGE_ICONS = {
    appearance: "paintbrush", bento: "layout-dashboard", forecast: "cloud-sun",
    clock: "clock-3", background: "image", profile: "user",
    behavior: "sliders-horizontal", tea_room: "leaf", garden: "award", tea_shelf: "award", level: "award",
    reviewer: "monitor", favorites: "star", history: "history", note: "sticky-note",
    audio: "headphones", connections: "bluetooth"
  };

  function $(id) { return document.getElementById(id); }
  function node(tag, cls, label) {
    var element = document.createElement(tag);
    if (cls) element.className = cls;
    if (label != null) element.textContent = label;
    return element;
  }
  function icon(name) {
    var box = node("span");
    box.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      (ICONS[name] || ICONS["settings-2"]) + "</svg>";
    return box.firstChild;
  }
  function installIcons(root) {
    (root || document).querySelectorAll("[data-icon]").forEach(function (slot) {
      slot.innerHTML = "";
      slot.appendChild(icon(slot.dataset.icon));
    });
  }
  function readValues() {
    values = {};
    pages.forEach(function (page) {
      (page.sections || []).forEach(function (group) {
        (group.fields || []).forEach(function (field) { values[field.path] = field.value; });
      });
    });
    (C.footprint || []).forEach(function (field) { values[field.path] = field.value; });
  }
  function call(command) {
    return new Promise(function (resolve) {
      try {
        pycmd(command, function (response) {
          if (typeof response === "string") {
            try { response = JSON.parse(response); } catch (_error) { /* keep raw */ }
          }
          resolve(response || {ok: false});
        });
      } catch (error) { resolve({ok: false, error: String(error)}); }
    });
  }
  function send(action, argument) { return call("bws:" + action + ":" + encodeURIComponent(argument || "")); }
  function hexRgba(hex, alpha) {
    var raw = String(hex).replace("#", "");
    if (raw.length === 3) raw = raw.replace(/./g, function (char) { return char + char; });
    var value = parseInt(raw, 16);
    return "rgba(" + ((value >> 16) & 255) + "," + ((value >> 8) & 255) + "," + (value & 255) + "," + alpha + ")";
  }
  function hexToRgb(hex) {
    var raw = String(hex || "").replace("#", "");
    if (raw.length === 3) raw = raw.replace(/./g, function (char) { return char + char; });
    if (raw.length !== 6 || /[^0-9a-f]/i.test(raw)) return [0, 169, 130];
    return [0, 2, 4].map(function (index) { return parseInt(raw.slice(index, index + 2), 16); });
  }
  function mix(hexA, hexB, amount) {
    var a = hexToRgb(hexA);
    var b = hexToRgb(hexB);
    var mixed = [0, 1, 2].map(function (index) {
      return Math.round(a[index] + (b[index] - a[index]) * (1 - amount));
    });
    return "#" + mixed.map(function (channel) {
      return Math.max(0, Math.min(255, channel)).toString(16).padStart(2, "0");
    }).join("");
  }
  function setTokens() {
    var palette = C.palette || {};
    var style = document.documentElement.style;
    var map = {outer: "--bws-outer", panel: "--bws-panel", surface: "--bws-surface", surface_alt: "--bws-surface-alt", inset: "--bws-inset", inset_hover: "--bws-inset-hover", hairline: "--bws-hairline", hairline_soft: "--bws-hairline-soft", fg: "--bws-fg", fg_muted: "--bws-muted", fg_faint: "--bws-faint", danger: "--bws-danger"};
    Object.keys(map).forEach(function (key) { if (palette[key]) style.setProperty(map[key], palette[key]); });
    style.setProperty("--bws-accent", C.accent || "#00a982");
    style.setProperty("--bws-accent-line-strong", mix(C.accent || "#00a982", palette.hairline || "#e3e4e7", 0.55));
    style.setProperty("--bws-accent-wash", hexRgba(C.accent || "#00a982", 0.1));
    style.setProperty("--bws-accent-wash-strong", hexRgba(C.accent || "#00a982", 0.16));
  }
  function status(kind, message) {
    var target = $("bwsAutosave");
    target.dataset.state = kind;
    target.querySelector("span").textContent = message || ({idle: window.onigiriText("Changes save automatically"), saving: window.onigiriText("Saving…"), saved: window.onigiriText("Saved"), error: window.onigiriText("Could not save")}[kind]);
  }
  function renderBridgeStatus() {
    var connected = Boolean(C.onigiriConnected);
    var statusNode = $("bwsBridgeStatus");
    var iconNode = statusNode.querySelector(".bws-bridge-icon");
    statusNode.dataset.connected = String(connected);
    iconNode.dataset.icon = connected ? "circle-check" : "circle-alert";
    $("bwsBridgeLabel").textContent = connected
      ? window.onigiriText("Onigiri installed · Bento bridge active") + (C.onigiriVersion ? " · v" + C.onigiriVersion : "")
      : window.onigiriText("Onigiri not detected");
    installIcons(statusNode);

    var footprint = $("bwsFootprint");
    footprint.hidden = connected;
    document.body.classList.toggle("bws-with-footprint", !connected);
    if (connected) return;
    var fields = $("bwsFootprintFields");
    fields.innerHTML = "";
    (C.footprint || []).forEach(function (field) {
      var label = node("label", "bws-footprint-field");
      var caption = node("span", "", field.label);
      var input = node("input", "bws-number");
      input.type = "number";
      input.min = field.min;
      input.max = field.max;
      input.step = field.step || 1;
      input.value = values[field.path] == null ? field.default : values[field.path];
      input.onchange = function () {
        var next = Math.max(Number(input.min), Math.min(Number(input.max), Number(input.value)));
        input.value = next;
        queue(field.path, next, false);
      };
      label.appendChild(caption);
      label.appendChild(input);
      label.appendChild(node("em", "", field.unit || ""));
      fields.appendChild(label);
    });
  }
  function queue(path, value, delayed) {
    values[path] = value;
    pending[path] = value;
    conditions();
    status("saving");
    clearTimeout(timer);
    timer = setTimeout(flush, delayed ? 280 : 0);
  }
  function flush() {
    if (inFlight) { timer = setTimeout(flush, 120); return; }
    var patch = pending;
    if (!Object.keys(patch).length) return;
    pending = {};
    inFlight = true;
    send("patch", JSON.stringify(patch)).then(function (response) {
      inFlight = false;
      if (!response || !response.ok) {
        Object.keys(patch).forEach(function (key) { if (!(key in pending)) pending[key] = patch[key]; });
        status("error", (response && response.error) || window.onigiriText("Could not save"));
        return;
      }
      status("saved");
      if (response.preview != null) setPreview(response.preview);
      if (Object.keys(pending).length) timer = setTimeout(flush, 100);
    });
  }
  function setPreview(html) {
    var source = html || "";
    C.preview = source;
    var frame = $("bwsPreview");
    if (!frame || frame.dataset.source === source) return;
    if (cancelPreviewSwap) cancelPreviewSwap();
    var stage = frame.parentNode;
    var revision = ++previewRevision;
    stage.querySelectorAll(".bws-preview-next").forEach(function (candidate) { candidate.remove(); });
    var next = node("iframe", "bws-preview-next");
    var settled = false;
    var fallbackTimer = 0;
    next.setAttribute("sandbox", "allow-scripts");
    next.dataset.source = source;
    function removeHooks() {
      clearTimeout(fallbackTimer);
      window.removeEventListener("message", onPreviewReady);
    }
    function commit() {
      if (settled) return;
      settled = true;
      removeHooks();
      if (revision !== previewRevision || !next.isConnected) { next.remove(); return; }
      var active = $("bwsPreview");
      next.classList.remove("bws-preview-next");
      if (active) {
        active.removeAttribute("id");
        active.classList.add("bws-preview-old");
      }
      next.id = "bwsPreview";
      requestAnimationFrame(function () {
        requestAnimationFrame(function () { if (active) active.remove(); });
      });
      cancelPreviewSwap = null;
    }
    function onPreviewReady(event) {
      if (event.source === next.contentWindow && event.data === "bws-preview-ready") commit();
    }
    cancelPreviewSwap = function () {
      if (settled) return;
      settled = true;
      removeHooks();
      next.remove();
      cancelPreviewSwap = null;
    };
    window.addEventListener("message", onPreviewReady);
    next.srcdoc = source;
    stage.appendChild(next);
    fallbackTimer = setTimeout(commit, 2500);
  }
  function optionData(raw) { return typeof raw === "object" ? raw : {value: raw, label: String(raw)}; }
  function closeSelects(except) {
    document.querySelectorAll(".bws-select-menu.is-open").forEach(function (menu) {
      if (menu !== except) {
        menu.classList.remove("is-open");
        menu.closest(".bws-field").classList.remove("has-open-select");
        menu.querySelector(".bws-select-trigger").setAttribute("aria-expanded", "false");
      }
    });
  }
  function selectControl(field) {
    var menu = node("div", "bws-select-menu");
    var trigger = node("button", "bws-select-trigger");
    var triggerLabel = node("span");
    var list = node("div", "bws-select-list");
    var options = (field.options || []).map(optionData);
    var isRich = options.some(function (item) {
      return Boolean(item.image || item.subtitle || item.badge || item.locked || item.next);
    });
    if (isRich) {
      trigger.classList.add("is-rich");
      list.classList.add("is-rich");
    }
    trigger.type = "button";
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    list.setAttribute("role", "listbox");
    trigger.appendChild(triggerLabel);
    trigger.appendChild(icon("chevron-down"));

    function buildRichNode(item, forTrigger) {
      var main = node("span", "bws-select-item-main");
      if (item.image || item.locked) {
        var thumb = node("span", "bws-select-thumb");
        if (item.image) {
          var img = node("img");
          img.src = item.image;
          img.alt = "";
          thumb.appendChild(img);
        } else if (item.locked && !forTrigger) {
          thumb.appendChild(icon("lock"));
        } else {
          thumb.appendChild(icon("leaf"));
        }
        main.appendChild(thumb);
      }
      var copy = node("span", "bws-select-copy");
      copy.appendChild(node("b", "", item.label));
      main.appendChild(copy);
      return main;
    }

    function paint(selected) {
      var match = options.find(function (item) { return String(item.value) === String(selected); }) || options[0] || {label: ""};
      triggerLabel.innerHTML = "";
      if (isRich) {
        triggerLabel.className = "bws-select-item-main";
        triggerLabel.appendChild(buildRichNode(match, true));
      } else {
        triggerLabel.textContent = match.label;
      }
      Array.from(list.children).forEach(function (button) {
        var active = String(button.dataset.value) === String(selected);
        button.classList.toggle("is-active", active);
        button.setAttribute("aria-selected", String(active));
        var oldCheck = button.querySelector(".bws-select-check");
        if (oldCheck) oldCheck.remove();
        if (active && !button.classList.contains("is-locked")) {
          var checkWrap = node("span", "bws-select-check");
          checkWrap.appendChild(icon("check"));
          button.appendChild(checkWrap);
        }
      });
    }
    options.forEach(function (item) {
      var button = node("button", "bws-select-option" + (isRich ? " is-rich" : "") + (item.locked ? " is-locked" : "") + (item.next ? " is-next" : ""));
      button.type = "button";
      button.dataset.value = String(item.value);
      button.setAttribute("role", "option");
      if (isRich) {
        button.appendChild(buildRichNode(item, false));
      } else {
        button.textContent = item.label;
      }
      if (item.locked) {
        button.setAttribute("aria-disabled", "true");
        button.onclick = function (event) {
          event.stopPropagation();
        };
      } else {
        button.onclick = function (event) {
          event.stopPropagation();
          paint(item.value);
          closeSelects();
          queue(field.path, item.value, false);
        };
      }
      list.appendChild(button);
    });
    paint(values[field.path]);
    menu._repaintSelect = paint;
    menu.dataset.selectPath = field.path;
    trigger.onclick = function (event) {
      event.stopPropagation();
      var opening = !menu.classList.contains("is-open");
      closeSelects(menu);
      menu.classList.toggle("is-open", opening);
      menu.closest(".bws-field").classList.toggle("has-open-select", opening);
      trigger.setAttribute("aria-expanded", String(opening));
    };
    trigger.onkeydown = function (event) { if (event.key === "Escape") closeSelects(); };
    menu.appendChild(trigger);
    menu.appendChild(list);
    return menu;
  }
  function sliderControl(field) {
    var slider = node("div", "bws-slider");
    var track = node("div", "bws-slider-track");
    var fill = node("div", "bws-slider-fill");
    var ticksWrap = node("div", "bws-slider-ticks");
    var thumb = node("div", "bws-slider-thumb");
    var output = node("span", "bws-value");
    var min = Number(field.min == null ? 0 : field.min);
    var max = Number(field.max == null ? 100 : field.max);
    var step = Number(field.step || 1);
    var tickCount = Number(field.ticks == null ? 9 : field.ticks);
    var value = Number(values[field.path] == null ? min : values[field.path]);
    var lastHapticValue = value;
    for (var ti = 0; ti < tickCount; ti++) {
      var tick = node("div", "bws-slider-tick");
      tick.style.left = (((ti + 1) / (tickCount + 1)) * 100) + "%";
      ticksWrap.appendChild(tick);
    }
    slider.tabIndex = 0;
    slider.setAttribute("role", "slider");
    slider.setAttribute("aria-valuemin", String(min));
    slider.setAttribute("aria-valuemax", String(max));
    function decimals(number) { var text = String(number); return text.indexOf(".") < 0 ? 0 : text.length - text.indexOf(".") - 1; }
    function snap(raw) {
      var bounded = Math.max(min, Math.min(max, raw));
      return Number((min + Math.round((bounded - min) / step) * step).toFixed(decimals(step)));
    }
    function paint(next, save, delayed) {
      value = snap(next);
      var percent = max === min ? 0 : ((value - min) / (max - min)) * 100;
      fill.style.width = percent + "%";
      thumb.style.left = "max(6px, min(calc(" + percent + "% - 10px), calc(100% - 11px)))";
      output.textContent = value + (field.unit || "");
      slider.setAttribute("aria-valuenow", String(value));
      slider.setAttribute("aria-valuetext", value + (field.unit || ""));
      if (save) queue(field.path, value, delayed);
    }
    function fromPointer(event) {
      var rect = track.getBoundingClientRect();
      if (rect.width <= 0) return;
      paint(min + ((event.clientX - rect.left) / rect.width) * (max - min), true, true);
      if (value !== lastHapticValue) {
        lastHapticValue = value;
        send("haptic", "2");
      }
    }
    var isDragging = false;
    function onPointerMove(event) {
      if (isDragging) fromPointer(event);
    }
    function finishDrag() {
      if (!isDragging) return;
      isDragging = false;
      slider.classList.remove("is-dragging");
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", finishDrag);
      window.removeEventListener("pointercancel", finishDrag);
      window.removeEventListener("blur", finishDrag);
      flush();
    }
    track.onpointerdown = function (event) {
      isDragging = true;
      slider.classList.add("is-dragging");
      fromPointer(event);
      window.addEventListener("pointermove", onPointerMove);
      window.addEventListener("pointerup", finishDrag);
      window.addEventListener("pointercancel", finishDrag);
      window.addEventListener("blur", finishDrag);
    };
    slider.onkeydown = function (event) {
      var change = 0;
      if (event.key === "ArrowLeft" || event.key === "ArrowDown") change = -step;
      if (event.key === "ArrowRight" || event.key === "ArrowUp") change = step;
      if (event.key === "Home" || event.key === window.onigiriText("Home")) { event.preventDefault(); paint(min, true, false); }
      else if (event.key === "End") { event.preventDefault(); paint(max, true, false); }
      else if (change) { event.preventDefault(); paint(value + change, true, false); }
    };
    track.appendChild(fill);
    if (tickCount > 0) track.appendChild(ticksWrap);
    track.appendChild(thumb);
    slider.appendChild(output);
    slider.appendChild(track);
    paint(value, false, false);
    return slider;
  }

  function clampNum(v, a, b) {
    if (typeof v !== "number" || !isFinite(v)) return a;
    return Math.min(b, Math.max(a, v));
  }

  /* ══ 8-Position Interactive Draggable Reviewer Mini-Preview ══════
     3 positions on top (top-left, top-center, top-right),
     3 positions on bottom (bottom-left, bottom-center, bottom-right),
     3 positions on left (top-left, center-left, bottom-left),
     3 positions on right (top-right, center-right, bottom-right)
     = 8 total perimeter positions. */
  var POSITION_SLOTS = [
    {id: "top-left", label: "Top left", x: 0.14, y: 0.18, col: 0, row: 0},
    {id: "top-center", label: "Top center", x: 0.50, y: 0.18, col: 1, row: 0},
    {id: "top-right", label: "Top right", x: 0.86, y: 0.18, col: 2, row: 0},
    {id: "center-left", label: "Middle left", x: 0.14, y: 0.50, col: 0, row: 1},
    {id: "center-right", label: "Middle right", x: 0.86, y: 0.50, col: 2, row: 1},
    {id: "bottom-left", label: "Bottom left", x: 0.14, y: 0.82, col: 0, row: 2},
    {id: "bottom-center", label: "Bottom center", x: 0.50, y: 0.82, col: 1, row: 2},
    {id: "bottom-right", label: "Bottom right", x: 0.86, y: 0.82, col: 2, row: 2}
  ];

  function positionGridControl(field) {
    var stage = node("div", "bws-pos-stage");
    var screen = node("div", "bws-pos-screen");
    var cardHint = node("div", "bws-pos-card-hint");
    var liveRegion = node("div", "bws-visually-hidden");
    liveRegion.setAttribute("aria-live", "polite");
    screen.appendChild(cardHint);

    var currentId = String(values[field.path] || field.default || "top-right");
    if (currentId === "middle-left") currentId = "center-left";
    if (currentId === "middle-right") currentId = "center-right";

    var slotButtons = {};
    POSITION_SLOTS.forEach(function (slot) {
      var btn = node("button", "bws-pos-slot");
      btn.type = "button";
      btn.dataset.posId = slot.id;
      btn.title = slot.label;
      btn.setAttribute("aria-label", slot.label);
      btn.style.left = (slot.x * 100) + "%";
      btn.style.top = (slot.y * 100) + "%";
      btn.onclick = function (e) {
        e.stopPropagation();
        selectSlot(slot.id, true);
      };
      slotButtons[slot.id] = btn;
      screen.appendChild(btn);
    });

    var puck = node("button", "bws-pos-puck");
    puck.type = "button";
    puck.setAttribute(
      "aria-label",
      "Reviewer widget position handle. Drag to any of the 8 screen edges or use arrow keys."
    );
    puck.appendChild(node("span", "bws-pos-puck-dot"));
    puck.appendChild(node("span", "bws-pos-puck-bar"));
    screen.appendChild(puck);

    function findSlot(id) {
      return POSITION_SLOTS.find(function (s) { return s.id === id; }) || POSITION_SLOTS[2];
    }

    function nearestSlot(normX, normY) {
      var best = POSITION_SLOTS[0];
      var bestDist = Infinity;
      POSITION_SLOTS.forEach(function (slot) {
        var dx = normX - slot.x;
        var dy = normY - slot.y;
        var d = dx * dx + dy * dy;
        if (d < bestDist) {
          bestDist = d;
          best = slot;
        }
      });
      return best;
    }

    function highlightSlots(activeId, nearestId) {
      POSITION_SLOTS.forEach(function (slot) {
        var btn = slotButtons[slot.id];
        if (!btn) return;
        btn.classList.toggle("is-active", slot.id === activeId);
        btn.classList.toggle("is-nearest", Boolean(nearestId && slot.id === nearestId));
      });
    }

    function selectSlot(id, save) {
      var slot = findSlot(id);
      currentId = slot.id;
      puck.style.left = (slot.x * 100) + "%";
      puck.style.top = (slot.y * 100) + "%";
      puck.title = slot.label;
      highlightSlots(slot.id, null);
      if (save) {
        liveRegion.textContent = "Reviewer widget moved to " + slot.label;
        send("haptic", "2");
        queue(field.path, slot.id, false);
      }
    }

    var offsetX = 0;
    var offsetY = 0;
    var hoverSlot = null;

    puck.addEventListener("pointerdown", function (e) {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      var rect = puck.getBoundingClientRect();
      offsetX = e.clientX - rect.left;
      offsetY = e.clientY - rect.top;
      puck.setPointerCapture(e.pointerId);
      puck.classList.add("dragging");
      hoverSlot = findSlot(currentId);
    });

    puck.addEventListener("pointermove", function (e) {
      if (!puck.hasPointerCapture(e.pointerId)) return;
      var screenRect = screen.getBoundingClientRect();
      if (screenRect.width <= 0 || screenRect.height <= 0) return;
      var puckW = puck.offsetWidth || 42;
      var puckH = puck.offsetHeight || 24;
      var leftPx = e.clientX - screenRect.left - offsetX;
      var topPx = e.clientY - screenRect.top - offsetY;
      var centerX = clampNum(leftPx + puckW / 2, puckW / 2 + 4, screenRect.width - puckW / 2 - 4);
      var centerY = clampNum(topPx + puckH / 2, puckH / 2 + 4, screenRect.height - puckH / 2 - 4);
      var normX = centerX / screenRect.width;
      var normY = centerY / screenRect.height;
      puck.style.left = (normX * 100) + "%";
      puck.style.top = (normY * 100) + "%";
      var cand = nearestSlot(normX, normY);
      if (!hoverSlot || cand.id !== hoverSlot.id) {
        hoverSlot = cand;
        send("haptic", "2");
      }
      highlightSlots(currentId, hoverSlot.id);
    });

    function endDrag(e) {
      if (!puck.classList.contains("dragging")) return;
      if (e && e.pointerId != null && puck.hasPointerCapture(e.pointerId)) {
        try { puck.releasePointerCapture(e.pointerId); } catch (_err) { /* ignore */ }
      }
      puck.classList.remove("dragging");
      var target = hoverSlot || findSlot(currentId);
      hoverSlot = null;
      selectSlot(target.id, true);
    }

    puck.addEventListener("pointerup", endDrag);
    puck.addEventListener("lostpointercapture", endDrag);

    puck.addEventListener("keydown", function (e) {
      var cur = findSlot(currentId);
      var dc = 0, dr = 0;
      if (e.key === "ArrowLeft") dc = -1;
      else if (e.key === "ArrowRight") dc = 1;
      else if (e.key === "ArrowUp") dr = -1;
      else if (e.key === "ArrowDown") dr = 1;
      else return;
      e.preventDefault();
      var tc = clampNum(cur.col + dc, 0, 2);
      var tr = clampNum(cur.row + dr, 0, 2);
      if (tc === 1 && tr === 1) {
        if (dc !== 0) tc = clampNum(tc + dc, 0, 2);
        if (dr !== 0) tr = clampNum(tr + dr, 0, 2);
      }
      var match = POSITION_SLOTS.find(function (s) { return s.col === tc && s.row === tr; });
      if (match) selectSlot(match.id, true);
    });

    selectSlot(currentId, false);
    stage.appendChild(screen);
    stage.appendChild(liveRegion);
    return stage;
  }

  function teaGardenControl(field) {
    var wrap = node("div", "bws-tea-garden");
    var level = Number(field.level || 1);
    var xp = Number(field.xp || 0);
    var nextLevelXp = Number(field.nextLevelXp || (level * 100));
    var totalBrews = Number(field.totalBrews || 0);
    var xpPercent = nextLevelXp > 0 ? Math.min(100, Math.max(0, (xp / nextLevelXp) * 100)) : 0;
    var teas = field.teas || field.options || [];
    var nextTea = teas.find(function (t) { return Boolean(t.next); }) || teas.find(function (t) { return Boolean(t.locked); });

    /* Hero Card: Level, Total Brews, XP Bar, and Next Tea to Unlock */
    var hero = node("div", "bws-tea-hero");
    var heroTop = node("div", "bws-tea-hero-top");
    heroTop.appendChild(node("span", "bws-tea-level-badge", "Level " + level));
    heroTop.appendChild(node("span", "bws-tea-brews", totalBrews + " Total Brew" + (totalBrews === 1 ? "" : "s")));
    hero.appendChild(heroTop);

    var xpRow = node("div", "bws-tea-xp-row");
    xpRow.appendChild(node("span", "", xp + " / " + nextLevelXp + " XP"));
    xpRow.appendChild(node("span", "", "Next: Level " + (level + 1)));
    hero.appendChild(xpRow);

    var xpTrack = node("div", "bws-tea-xp-track");
    var xpFill = node("div", "bws-tea-xp-fill");
    xpFill.style.width = xpPercent + "%";
    xpTrack.appendChild(xpFill);
    hero.appendChild(xpTrack);

    if (nextTea) {
      var nextCard = node("div", "bws-tea-next-card");
      var nextThumb = node("div", "bws-tea-next-thumb");
      if (nextTea.image) {
        var nextImg = node("img");
        nextImg.src = nextTea.image;
        nextImg.alt = nextTea.label;
        nextThumb.appendChild(nextImg);
      } else {
        nextThumb.appendChild(icon("leaf"));
      }
      var nextCopy = node("div", "bws-tea-next-copy");
      var levelsLeft = Math.max(1, Number(nextTea.unlockLevel || 5) - level);
      nextCopy.appendChild(node("span", "", "Next Tea Unlock · Level " + nextTea.unlockLevel + " (" + levelsLeft + " level" + (levelsLeft === 1 ? "" : "s") + " to go)"));
      nextCopy.appendChild(node("b", "", nextTea.label));
      if (nextTea.description || nextTea.subtitle) {
        nextCopy.appendChild(node("small", "", nextTea.description || nextTea.subtitle));
      }
      nextCard.appendChild(nextThumb);
      nextCard.appendChild(nextCopy);
      hero.appendChild(nextCard);
    } else {
      var allCard = node("div", "bws-tea-next-card");
      var allCopy = node("div", "bws-tea-next-copy");
      allCopy.appendChild(node("span", "", "Grand Tea Master"));
      allCopy.appendChild(node("b", "", "All 15 teas unlocked"));
      allCard.appendChild(allCopy);
      hero.appendChild(allCard);
    }
    wrap.appendChild(hero);

    /* 2-Column Grid of all 15 Teas */
    var grid = node("div", "bws-tea-grid");
    function paintGrid(selectedId) {
      Array.from(grid.children).forEach(function (card) {
        var tid = card.dataset.teaId;
        var locked = card.dataset.locked === "true";
        var isNext = card.dataset.next === "true";
        var unlockLvl = card.dataset.unlockLevel;
        var equipped = !locked && String(tid) === String(selectedId);
        card.classList.toggle("is-equipped", equipped);
        var statusNode = card.querySelector(".bws-tea-card-status");
        if (!statusNode) return;
        statusNode.innerHTML = "";
        if (equipped) {
          statusNode.appendChild(icon("check"));
          statusNode.appendChild(node("span", "", "Equipped"));
        } else if (!locked) {
          statusNode.appendChild(node("span", "", "Unlocked · Click to equip"));
        } else if (isNext) {
          statusNode.appendChild(icon("lock"));
          statusNode.appendChild(node("span", "", "Up Next · Lvl " + unlockLvl));
        } else {
          statusNode.appendChild(icon("lock"));
          statusNode.appendChild(node("span", "", "Unlocks at Lvl " + unlockLvl));
        }
      });
    }

    teas.forEach(function (tea, index) {
      var isFull = tea.value === "keemun" || (index === teas.length - 1 && teas.length % 2 === 1);
      var card = node("button", "bws-tea-card" + (tea.locked ? " is-locked" : "") + (tea.next ? " is-next" : "") + (isFull ? " is-full" : ""));
      card.type = "button";
      card.dataset.teaId = String(tea.value);
      card.dataset.locked = String(Boolean(tea.locked));
      card.dataset.next = String(Boolean(tea.next));
      card.dataset.unlockLevel = String(tea.unlockLevel || 1);

      var thumb = node("div", "bws-tea-card-thumb");
      if (tea.image) {
        var img = node("img");
        img.src = tea.image;
        img.alt = tea.label;
        thumb.appendChild(img);
      } else {
        thumb.appendChild(icon("leaf"));
      }
      card.appendChild(thumb);
      card.appendChild(node("div", "bws-tea-card-title", tea.label));
      if (tea.description || tea.subtitle) {
        card.appendChild(node("div", "bws-tea-card-desc", tea.description || tea.subtitle));
      }
      card.appendChild(node("div", "bws-tea-card-status"));

      if (!tea.locked) {
        card.onclick = function () {
          paintGrid(tea.value);
          document.querySelectorAll(".bws-select-menu").forEach(function (m) {
            if (m.dataset.selectPath === field.path && typeof m._repaintSelect === "function") {
              m._repaintSelect(tea.value);
            }
          });
          queue(field.path, tea.value, false);
        };
      }
      grid.appendChild(card);
    });

    paintGrid(values[field.path] || field.default || "sencha");
    wrap.appendChild(grid);
    return wrap;
  }
  function normalHex(input, fallback) {
    var raw = String(input || "").trim();
    var short = raw.match(/^#([0-9a-f]{3})$/i);
    if (short) return ("#" + short[1].replace(/./g, function (c) { return c + c; })).toUpperCase();
    var qtAlpha = raw.match(/^#([0-9a-f]{2})([0-9a-f]{6})$/i);
    if (qtAlpha) return ("#" + qtAlpha[2]).toUpperCase();
    var full = raw.match(/^#([0-9a-f]{6})/i);
    if (full) return ("#" + full[1]).toUpperCase();
    var probe = document.createElement("span");
    probe.style.color = raw;
    probe.style.display = "none";
    document.body.appendChild(probe);
    var match = getComputedStyle(probe).color.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
    probe.remove();
    if (!match) return fallback || "#000000";
    return "#" + [match[1], match[2], match[3]].map(function (part) { return Number(part).toString(16).padStart(2, "0"); }).join("").toUpperCase();
  }
  function hexToHsv(hex) {
    var number = parseInt(normalHex(hex).slice(1), 16);
    var red = ((number >> 16) & 255) / 255;
    var green = ((number >> 8) & 255) / 255;
    var blue = (number & 255) / 255;
    var max = Math.max(red, green, blue);
    var min = Math.min(red, green, blue);
    var delta = max - min;
    var hue = 0;
    if (delta) {
      if (max === red) hue = 60 * (((green - blue) / delta) % 6);
      else if (max === green) hue = 60 * (((blue - red) / delta) + 2);
      else hue = 60 * (((red - green) / delta) + 4);
    }
    if (hue < 0) hue += 360;
    return {h: hue, s: max ? delta / max : 0, v: max};
  }
  function hsvToHex(hue, saturation, value) {
    var chroma = value * saturation;
    var part = chroma * (1 - Math.abs(((hue / 60) % 2) - 1));
    var offset = value - chroma;
    var rgb = hue < 60 ? [chroma, part, 0] : hue < 120 ? [part, chroma, 0] : hue < 180 ? [0, chroma, part] : hue < 240 ? [0, part, chroma] : hue < 300 ? [part, 0, chroma] : [chroma, 0, part];
    return "#" + rgb.map(function (channel) { return Math.round((channel + offset) * 255).toString(16).padStart(2, "0"); }).join("").toUpperCase();
  }
  function preserveColorAlpha(original, hex) {
    var value = String(original || "").trim();
    var rgba = /^rgba\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*([^)]+)\)$/i.exec(value);
    if (rgba) {
      var number = parseInt(hex.slice(1), 16);
      return "rgba(" + ((number >> 16) & 255) + ", " + ((number >> 8) & 255) + ", " +
        (number & 255) + ", " + rgba[1].trim() + ")";
    }
    if (/^#[0-9a-f]{8}$/i.test(value)) return value.slice(0, 3) + hex.slice(1);
    return hex;
  }
  function closeColorPicker() {
    if (!activePicker) return;
    var overlay = activePicker;
    activePicker = null;
    overlay.classList.add("is-closing");
    setTimeout(function () { overlay.remove(); }, 140);
  }
  function openColorPicker(field, repaintSlot) {
    closeColorPicker();
    var original = normalHex(values[field.path] || field.default || "#000000");
    var hsv = hexToHsv(original);
    var selected = original;
    var overlay = node("div", "bws-picker-overlay");
    var picker = node("section", "bws-picker");
    var head = node("header", "bws-picker-head");
    var body = node("div", "bws-picker-body");
    var foot = node("footer", "bws-picker-foot");
    var close = node("button", "bws-picker-close");
    var sv = node("div", "bws-colorpick-sv");
    var cursor = node("span", "bws-colorpick-cursor");
    var hue = node("input", "bws-colorpick-hue");
    var value = node("input", "bws-colorpick-value");
    var entry = node("label", "bws-colorpick-entry");
    var preview = node("span", "bws-colorpick-preview");
    var text = node("input");
    var cancel = node("button", "bws-picker-btn", window.onigiriText("Cancel"));
    var save = node("button", "bws-picker-btn is-primary", window.onigiriText("Save"));
    close.type = cancel.type = save.type = "button";
    close.appendChild(icon("x"));
    head.appendChild(node("div", "bws-picker-title", field.label));
    head.appendChild(close);
    hue.type = value.type = "range";
    hue.min = 0; hue.max = 360; hue.step = 1;
    value.min = 0; value.max = 100; value.step = 1;
    sv.appendChild(cursor);
    entry.appendChild(preview);
    entry.appendChild(text);
    body.appendChild(sv); body.appendChild(value); body.appendChild(hue); body.appendChild(entry);
    foot.appendChild(cancel); foot.appendChild(save);
    picker.appendChild(head); picker.appendChild(body); picker.appendChild(foot); overlay.appendChild(picker);
    document.body.appendChild(overlay);
    activePicker = overlay;
    function paint() {
      selected = hsvToHex(hsv.h, hsv.s, hsv.v);
      sv.style.setProperty("--bws-picker-hue", String(Math.round(hsv.h)));
      cursor.style.left = (hsv.s * 100) + "%";
      cursor.style.top = ((1 - hsv.v) * 100) + "%";
      hue.value = String(Math.round(hsv.h));
      value.value = String(Math.round(hsv.v * 100));
      preview.style.backgroundColor = selected;
      text.value = selected;
    }
    function setSv(event) {
      var rect = sv.getBoundingClientRect();
      hsv.s = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      hsv.v = 1 - Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
      paint();
    }
    sv.onpointerdown = function (event) { sv.setPointerCapture(event.pointerId); setSv(event); };
    sv.onpointermove = function (event) { if (sv.hasPointerCapture(event.pointerId)) setSv(event); };
    hue.oninput = function () { hsv.h = Number(hue.value); paint(); };
    value.oninput = function () { hsv.v = Number(value.value) / 100; paint(); };
    text.onchange = function () { hsv = hexToHsv(normalHex(text.value, selected)); paint(); };
    close.onclick = cancel.onclick = closeColorPicker;
    overlay.onclick = function (event) { if (event.target === overlay) closeColorPicker(); };
    save.onclick = function () {
      queue(field.path, preserveColorAlpha(original, selected), false);
      repaintSlot(selected);
      closeColorPicker();
    };
    overlay.onkeydown = function (event) { if (event.key === "Escape") closeColorPicker(); };
    overlay.tabIndex = -1;
    paint();
    overlay.focus();
  }
  function colorControl(field) {
    var button = node("button", "bws-colorslot");
    var swatch = node("span", "bws-color-swatch");
    var label = node("span", "bws-color-hex");
    var edit = node("span", "bws-color-edit");
    button.type = "button";
    edit.appendChild(icon("pencil"));
    button.appendChild(swatch); button.appendChild(label); button.appendChild(edit);
    function paint(value) { var normalized = normalHex(value, "#000000"); swatch.style.backgroundColor = normalized; label.textContent = normalized; }
    button.onclick = function () { openColorPicker(field, paint); };
    paint(values[field.path] || field.default);
    return button;
  }
  function actionIcon(path) {
    var action = String(path || "").toLowerCase();
    if (action.indexOf("add") >= 0) return "plus";
    if (action.indexOf("delete") >= 0 || action.indexOf("remove") >= 0) return "trash-2";
    if (action.indexOf("save") >= 0) return "bookmark-plus";
    if (action.indexOf("load") >= 0 || action.indexOf("open") >= 0) return "folder-open";
    return "arrow-right";
  }
  function control(field) {
    var wrap = node("div", "bws-control");
    var input;
    if (field.type === "info") { wrap.appendChild(node("span", "bws-info", values[field.path] == null ? "" : String(values[field.path]))); return wrap; }
    if (field.type === "action") {
      input = node("button", "bws-action");
      input.type = "button";
      input.appendChild(icon(actionIcon(field.path)));
      input.appendChild(node("span", "", field.buttonLabel || field.label));
      input.onclick = function () {
        status("saving");
        send("action", field.path).then(function (response) {
          if (!response || !response.ok) { status("error", (response && response.error) || window.onigiriText("Action failed")); return; }
          if (response.pages) { pages = response.pages; readValues(); nav(); render(); }
          if (response.preview != null) setPreview(response.preview);
          status("saved");
        });
      };
      wrap.appendChild(input);
      return wrap;
    }
    if (field.type === "bool") {
      input = node("button", "bws-switch" + (values[field.path] ? " is-on" : ""));
      input.type = "button";
      input.setAttribute("role", "switch");
      input.setAttribute("aria-checked", String(Boolean(values[field.path])));
      input.onclick = function () {
        var next = !values[field.path];
        input.classList.toggle("is-on", next);
        input.setAttribute("aria-checked", String(next));
        queue(field.path, next, false);
      };
      wrap.appendChild(input);
      return wrap;
    }
    if (field.type === "select" || field.type === window.onigiriText("select")) { wrap.appendChild(selectControl(field)); return wrap; }
    if (field.type === "tea_garden") { wrap.appendChild(teaGardenControl(field)); return wrap; }
    if (field.type === "position_grid") { wrap.appendChild(positionGridControl(field)); return wrap; }
    if (field.type === "heatmap_scrubber" || (field.type === "range" && field.heatmap)) { wrap.appendChild(sliderControl(field)); return wrap; }
    if (field.type === "textarea") {
      input = node("textarea", "bws-textarea"); input.rows = field.rows || 4; input.placeholder = field.placeholder || ""; input.value = values[field.path] || "";
      input.oninput = function () { queue(field.path, input.value, true); };
      wrap.appendChild(input); return wrap;
    }
    if (field.type === "range") { wrap.appendChild(sliderControl(field)); return wrap; }
    if (field.type === "color") { wrap.appendChild(colorControl(field)); return wrap; }
    input = node("input", field.type === "number" ? "bws-number" : "bws-input");
    input.type = field.type === "number" ? "number" : (field.type === "time" ? "time" : "text");
    if (field.min != null) input.min = field.min;
    if (field.max != null) input.max = field.max;
    if (field.step != null) input.step = field.step;
    input.placeholder = field.placeholder || "";
    input.value = values[field.path] == null ? "" : values[field.path];
    input.oninput = function () { queue(field.path, field.type === "number" ? Number(input.value) : input.value, true); };
    input.onchange = flush;
    wrap.appendChild(input);
    if (field.unit) wrap.appendChild(node("span", "bws-value", field.unit));
    return wrap;
  }
  function fieldRow(field) {
    var isStacked = Boolean(field.stacked || field.type === "tea_garden");
    var row = node("div", "bws-field" + (isStacked ? " is-stacked" : ""));
    row.dataset.path = field.path;
    if (!field.hideLabel && (field.label || field.description)) {
      var copy = node("div", "bws-field-copy");
      if (field.label) copy.appendChild(node("b", "", field.label));
      if (field.description) copy.appendChild(node("small", "", field.description));
      row.appendChild(copy);
    }
    row.appendChild(control(field));
    return row;
  }
  function segmentButton(label, active, iconName) {
    var button = node("button", active ? "is-active" : "");
    button.type = "button";
    if (iconName) button.appendChild(icon(iconName));
    button.appendChild(node("span", "", label));
    return button;
  }
  function render() {
    closeSelects();
    var page = pages.find(function (candidate) { return candidate.id === current; }) || pages[0];
    if (!page) return;
    $("bwsPageTitle").textContent = page.title;
    $("bwsPageDesc").textContent = page.description || C.subtitle || "";
    var host = $("bwsPage");
    var previewCard = $("bwsPreviewCard");
    Array.from(host.children).forEach(function (child) {
      if (child !== previewCard) child.remove();
    });
    if (!previewCard) {
      previewCard = node("section", "bws-preview-card");
      previewCard.id = "bwsPreviewCard";
      var previewHead = node("div", "bws-preview-head");
      previewHead.appendChild(node("strong", "", window.onigiriText("Real preview")));
      if ((C.previewVariants || []).length > 1) {
        var variants = node("div", "bws-segments bws-preview-variants");
        (C.previewVariants || []).forEach(function (option) {
          var button = segmentButton(option.label, String(option.value) === String(C.previewVariant));
          button.dataset.variant = String(option.value);
          button.onclick = function () {
            C.previewVariant = option.value; previewRequest();
            Array.from(variants.children).forEach(function (item) { item.classList.toggle("is-active", item === button); });
          };
          variants.appendChild(button);
        });
        previewHead.appendChild(variants);
      }
      var themes = node("div", "bws-segments");
      ["light", "dark"].forEach(function (theme) {
        var button = segmentButton(theme[0].toUpperCase() + theme.slice(1), C.previewTheme === theme, theme === "light" ? "sun" : "moon");
        button.onclick = function () {
          C.previewTheme = theme; previewRequest();
          Array.from(themes.children).forEach(function (item) { item.classList.toggle("is-active", item === button); });
        };
        themes.appendChild(button);
      });
      previewHead.appendChild(themes);
      var reset = node("button", "bws-reset");
      reset.type = "button"; reset.appendChild(icon("rotate-ccw")); reset.appendChild(node("span", "", window.onigiriText("Reset"))); reset.onclick = resetAll;
      previewHead.appendChild(reset);
      previewCard.appendChild(previewHead);
      var stage = node("div", "bws-preview-stage");
      var frame = node("iframe");
      frame.id = "bwsPreview"; frame.setAttribute("sandbox", "allow-scripts");
      if (C.preview && page.showPreview !== false) {
        frame.srcdoc = C.preview;
        frame.dataset.source = C.preview;
      } else {
        frame.dataset.source = "";
      }
      stage.appendChild(frame); previewCard.appendChild(stage); host.appendChild(previewCard);
    }
    var wasHidden = Boolean(previewCard.hidden);
    /* Informational pages can own the full page without pretending their
       content is another state of the widget preview. */
    previewCard.hidden = page.showPreview === false;
    var variantChanged = false;
    if (page.previewVariant && String(C.previewVariant) !== String(page.previewVariant)) {
      C.previewVariant = page.previewVariant;
      variantChanged = true;
      var variantWrap = previewCard.querySelector(".bws-preview-variants");
      if (variantWrap) {
        Array.from(variantWrap.children).forEach(function (btn) {
          btn.classList.toggle("is-active", String(btn.dataset.variant) === String(C.previewVariant));
        });
      }
    }
    if (!previewCard.hidden) {
      var activePreview = $("bwsPreview");
      if (variantChanged || wasHidden || !activePreview || !activePreview.dataset.source) {
        previewRequest();
      }
      requestAnimationFrame(function () {
        var activeFrame = $("bwsPreview");
        if (activeFrame && activeFrame.contentWindow) {
          try { activeFrame.contentWindow.dispatchEvent(new Event("resize")); } catch (_e) { /* ignore */ }
        }
      });
    }
    (page.sections || []).forEach(function (group) {
      var card = node("section", "bws-section");
      var head = node("div", "bws-section-head");
      head.appendChild(node("h2", "", group.title));
      if (group.description) head.appendChild(node("p", "", group.description));
      card.appendChild(head);
      var fields = node("div", "bws-fields");
      (group.fields || []).forEach(function (field) { fields.appendChild(fieldRow(field)); });
      card.appendChild(fields); host.appendChild(card);
    });
    conditions();
  }
  function conditions() {
    document.querySelectorAll(".bws-field").forEach(function (row) {
      var field = null;
      pages.forEach(function (page) { (page.sections || []).forEach(function (group) { (group.fields || []).forEach(function (candidate) { if (candidate.path === row.dataset.path) field = candidate; }); }); });
      if (!field || !field.showIf) { row.classList.remove("is-hidden"); return; }
      var visible = Object.keys(field.showIf).every(function (key) { return String(values[key]) === String(field.showIf[key]); });
      row.classList.toggle("is-hidden", !visible);
    });
  }
  function nav() {
    var host = $("bwsNav");
    host.innerHTML = "";
    pages.forEach(function (page) {
      var button = node("button", "bws-nav-btn" + (page.id === current ? " is-active" : ""));
      var iconSlot = node("span", "bws-nav-icon");
      button.type = "button"; button.dataset.page = page.id;
      iconSlot.appendChild(icon(PAGE_ICONS[page.id] || "settings-2"));
      button.appendChild(iconSlot); button.appendChild(node("span", "bws-nav-label", page.title));
      button.onclick = function () {
        current = page.id;
        Array.from(host.children).forEach(function (item) { item.classList.toggle("is-active", item === button); });
        render();
      };
      host.appendChild(button);
    });
  }
  function previewRequest() {
    send("preview", JSON.stringify({variant: C.previewVariant, theme: C.previewTheme})).then(function (response) { if (response && response.ok) setPreview(response.preview); });
  }
  function confirmReset() {
    return new Promise(function (resolve) {
      if (document.querySelector(".bws-confirm-overlay")) { resolve(false); return; }
      closeSelects(); closeColorPicker();
      var overlay = node("div", "bws-confirm-overlay");
      var dialog = node("section", "bws-confirm-dialog");
      var mark = node("div", "bws-confirm-mark");
      var copy = node("div", "bws-confirm-copy");
      var actions = node("div", "bws-confirm-actions");
      var cancel = node("button", "bws-confirm-button", window.onigiriText("Cancel"));
      var restore = node("button", "bws-confirm-button is-primary", window.onigiriText("Restore defaults"));
      var title = node("h2", "", window.onigiriText("Restore {name} defaults?").replace("{name}", C.title || "Bento"));
      var description = node("p", "", window.onigiriText("This replaces every setting for this widget with its original value."));
      cancel.type = restore.type = "button";
      title.id = "bwsConfirmTitle";
      dialog.setAttribute("role", "alertdialog");
      dialog.setAttribute("aria-modal", "true");
      dialog.setAttribute("aria-labelledby", title.id);
      mark.appendChild(icon("rotate-ccw"));
      copy.appendChild(title); copy.appendChild(description);
      actions.appendChild(cancel); actions.appendChild(restore);
      dialog.appendChild(mark); dialog.appendChild(copy); dialog.appendChild(actions);
      overlay.appendChild(dialog); document.body.appendChild(overlay);
      function finish(confirmed) {
        overlay.classList.add("is-closing");
        setTimeout(function () { overlay.remove(); resolve(confirmed); }, 140);
      }
      cancel.onclick = function () { finish(false); };
      restore.onclick = function () { finish(true); };
      overlay.onclick = function (event) { if (event.target === overlay) finish(false); };
      overlay.onkeydown = function (event) {
        if (event.key === "Escape") { event.preventDefault(); finish(false); }
      };
      setTimeout(function () { restore.focus(); }, 0);
    });
  }
  function resetAll() {
    confirmReset().then(function (confirmed) {
      if (!confirmed) return;
      status("saving");
      send("reset", "").then(function (response) {
        if (!response || !response.ok) { status("error", (response && response.error) || window.onigiriText("Could not reset")); return; }
        pages = response.pages || pages;
        C.footprint = response.footprint || C.footprint;
        readValues(); renderBridgeStatus(); status("saved"); setPreview(response.preview || ""); nav(); render();
      });
    });
  }
  function finish() {
    clearTimeout(timer); flush();
    var checks = 0;
    (function waitForSave() {
      if (inFlight || Object.keys(pending).length) {
        if (++checks > 150) { status("error", window.onigiriText("Save failed; settings left open")); return; }
        setTimeout(waitForSave, 40); return;
      }
      send("done", "");
    })();
  }
  function init() {
    try {
      setTokens(); readValues();
      $("bwsTitle").textContent = C.title || "Bento";
      $("bwsBrandMark").textContent = (C.title || "B")[0].toUpperCase();
      if (C.logo) {
        $("bwsBrandLogo").src = C.logo;
        $("bwsBrandLogo").alt = (C.title || "Bento") + " logo";
        document.querySelector(".bws-brand").classList.add("has-logo");
      }
      if (C.miniLogo) {
        $("bwsBrandMiniLogo").src = C.miniLogo;
        $("bwsBrandMiniLogo").alt = (C.title || "Bento") + " compact logo";
        document.querySelector(".bws-brand").classList.add("has-mini-logo");
      }
      $("bwsDonate").hidden = !C.hasDonate;
      $("bwsBugs").hidden = !C.hasBugs;
      $("bwsDonate").onclick = function () { send("donate", ""); };
      $("bwsBugs").onclick = function () { send("bugs", ""); };
      $("bwsDone").onclick = finish;
      document.addEventListener("click", function () { closeSelects(); });
      document.addEventListener("keydown", function (event) { if (event.key === "Escape") { closeSelects(); closeColorPicker(); } });
      installIcons(document); renderBridgeStatus(); nav(); render(); status("idle");
    } catch (err) {
      var errHost = $("bwsPage");
      if (errHost) {
        errHost.innerHTML = "";
        errHost.appendChild(node("div", "bws-section", String(err && err.stack ? err.stack : err)));
      }
    } finally {
      document.documentElement.classList.remove("bws-booting");
    }
    send("ready", "");
  }

  init();
})();
