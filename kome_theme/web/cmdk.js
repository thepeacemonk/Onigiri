/* Anki Design — Cmd-K palette.
   Self-contained overlay injected on every themed webview. Listens for
   Cmd-K / Ctrl-K globally on the page; opens a centered modal with an
   input + ranked result list. Python is asked for results via
   pycmd("ba:cmdk-search:<q>"); it pushes back through
   window.__baCmdkResults({...}). Selecting an item sends
   pycmd("ba:cmdk-do:<encoded-action>"). */
(function () {
  "use strict";
  if (window.__baCmdk) return;
  window.__baCmdk = true;

  // ---------------------------------------------------------------- //
  // ICONS
  // ---------------------------------------------------------------- //
  var ICONS = {
    "search": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 21-6.05-6.05m0 0a7 7 0 1 0-9.9-9.9 7 7 0 0 0 9.9 9.9Z"/></svg>',
    "deck": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12c-.12.254-.49.441-1.233.816l-6.325 3.196c-.529.267-.793.4-1.07.453a2 2 0 0 1-.743 0c-.278-.052-.542-.186-1.07-.453l-6.326-3.196C3.49 12.441 3.119 12.254 3 12m18 4.5c-.12.254-.49.441-1.233.816l-6.325 3.196c-.529.267-.793.4-1.07.453a2 2 0 0 1-.743 0c-.278-.052-.542-.186-1.07-.453l-6.326-3.196C3.49 16.941 3.119 16.754 3 16.5m10.43-4.953 6.27-2.966c.737-.348 1.105-.522 1.223-.757a.72.72 0 0 0 0-.648c-.118-.235-.486-.41-1.222-.757l-6.272-2.966c-.524-.248-.786-.372-1.06-.42a2.1 2.1 0 0 0-.737 0c-.275.048-.537.172-1.061.42L4.299 6.419c-.736.348-1.104.522-1.222.757a.72.72 0 0 0 0 .648c.118.235.486.41 1.222.757l6.272 2.966c.524.248.786.372 1.06.42.244.044.494.044.737 0 .275-.048.537-.172 1.061-.42Z"/></svg>',
    "card": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 9h20M6 13h3m6.6 7H8.4c-2.24 0-3.36 0-4.216-.436a4 4 0 0 1-1.748-1.748C2 16.96 2 15.84 2 13.6v-3.2c0-2.24 0-3.36.436-4.216a4 4 0 0 1 1.748-1.748C5.04 4 6.16 4 8.4 4h7.2c2.24 0 3.36 0 4.216.436a4 4 0 0 1 1.748 1.748C22 7.04 22 8.16 22 10.4v3.2c0 2.24 0 3.36-.436 4.216a4 4 0 0 1-1.748 1.748C18.96 20 17.84 20 15.6 20Z"/></svg>',
    "tag": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8.51 8.512h.02m7.243-2.639 2.421 2.421c1.316 1.317 1.974 1.975 2.334 2.68a5 5 0 0 1 0 4.54c-.36.706-1.018 1.364-2.334 2.68s-1.974 1.974-2.68 2.334a5 5 0 0 1-4.54 0c-.705-.36-1.363-1.018-2.68-2.334l-2.421-2.421c-1.113-1.114-1.67-1.67-2.056-2.323a6 6 0 0 1-.717-1.869c-.15-.743-.108-1.53-.026-3.101l.044-.821c.08-1.525.12-2.287.437-2.878A3 3 0 0 1 4.78 3.555c.59-.317 1.353-.357 2.878-.437l.82-.044c1.573-.082 2.359-.124 3.102.026a6 6 0 0 1 1.869.717c.653.386 1.21.943 2.323 2.056ZM9.49 8.488a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/></svg>',
    "add": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19v-7m0 0V5m0 7H5m7 0h7"/></svg>',
    "browse": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 21-6.05-6.05m0 0a7 7 0 1 0-9.9-9.9 7 7 0 0 0 9.9 9.9Z"/></svg>',
    "stats": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 20v-6m6 6V4m6 16V10"/></svg>',
    "sync": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 2.474A15 15 0 0 1 18.548 6.2a.48.48 0 0 1-.297.515l-.181.07M6.5 21.527A15 15 0 0 1 5.45 17.8a.48.48 0 0 1 .297-.515l.182-.07M14.5 7.67a15 15 0 0 0 3.57-.884m0 0a8 8 0 0 0-13.912 6.797m15.75-2.79A8 8 0 0 1 5.93 17.215m3.57-.885a15 15 0 0 0-3.57.884"/></svg>',
    "settings": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.398 4.28c.387-1.706 2.817-1.706 3.204 0l.051.225a1.642 1.642 0 0 0 2.478 1.027l.196-.124c1.48-.933 3.198.786 2.265 2.265l-.123.196a1.642 1.642 0 0 0 1.026 2.478l.226.051c1.705.387 1.705 2.817 0 3.204l-.226.051a1.642 1.642 0 0 0-1.027 2.478l.124.196c.933 1.48-.786 3.198-2.265 2.265l-.196-.123a1.642 1.642 0 0 0-2.478 1.026l-.051.226c-.387 1.705-2.817 1.705-3.204 0l-.051-.226a1.642 1.642 0 0 0-2.478-1.027l-.196.124c-1.48.933-3.198-.786-2.265-2.265l.124-.196a1.642 1.642 0 0 0-1.027-2.478l-.226-.051c-1.705-.387-1.705-2.817 0-3.204l.226-.051a1.643 1.643 0 0 0 1.027-2.478l-.124-.196c-.933-1.48.786-3.198 2.265-2.265l.196.124a1.643 1.643 0 0 0 2.478-1.027z"/><path d="M10.99 12c0-.552.458-1 1.01-1s1.01.448 1.01 1-.458 1-1.01 1-1.01-.448-1.01-1Z"/></svg>',
    "import": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 20H5m1-9.83a30.2 30.2 0 0 0 5.406 5.62c.174.14.384.21.594.21m6-5.83a30.2 30.2 0 0 1-5.406 5.62A.95.95 0 0 1 12 16m0 0V4"/></svg>',
    "undo": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8.03 3.916a20.8 20.8 0 0 0-3.885 3.679.64.64 0 0 0-.145.404m4.03 4.084a20.8 20.8 0 0 1-3.885-3.68A.64.64 0 0 1 4 8m0 0h11a5 5 0 1 1 0 10h-3"/></svg>',
    "home": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12.759c0-1.017 0-1.526.119-2.002a4 4 0 0 1 .513-1.19c.265-.414.634-.763 1.374-1.461l2.6-2.456c1.546-1.46 2.32-2.19 3.201-2.466a4 4 0 0 1 2.386 0c.882.275 1.655 1.006 3.201 2.466l2.6 2.456c.74.698 1.11 1.047 1.374 1.46a4 4 0 0 1 .513 1.191c.119.476.119.985.119 2.002v3.574c0 1.085 0 1.628-.12 2.073a3.5 3.5 0 0 1-2.474 2.475c-.445.119-.988.119-2.073.119-.31 0-.465 0-.592-.034a1 1 0 0 1-.707-.707C15 20.132 15 19.977 15 19.667V17c0-.465 0-.697-.03-.891a2.5 2.5 0 0 0-2.079-2.078C12.697 14 12.464 14 12 14s-.697 0-.891.03a2.5 2.5 0 0 0-2.079 2.08C9 16.303 9 16.535 9 17v2.667c0 .31 0 .465-.034.592a1 1 0 0 1-.707.707C8.132 21 7.977 21 7.667 21c-1.085 0-1.628 0-2.073-.12a3.5 3.5 0 0 1-2.475-2.474C3 17.96 3 17.418 3 16.333z"/></svg>',
    "flag": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 3v18m1.472-7.483a6.6 6.6 0 0 1 5.377.522 6.6 6.6 0 0 0 5.218.573l1.309-.405A.89.89 0 0 0 19 13.36V4.485c0-.89-1.666-.067-2.045.05A6.03 6.03 0 0 1 12 3.904a6.03 6.03 0 0 0-4.955-.633L5.6 3.717a.85.85 0 0 0-.6.813v8.927c0 .756 1.138.173 1.472.06Z"/></svg>',
    "play": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 11.723c0-3.818 0-5.728.798-6.793a4 4 0 0 1 2.917-1.593c1.328-.095 2.934.938 6.146 3.002l.431.278c2.787 1.791 4.18 2.687 4.662 3.826a4 4 0 0 1 0 3.114c-.481 1.14-1.875 2.035-4.662 3.827l-.431.277c-3.212 2.065-4.818 3.097-6.146 3.002a4 4 0 0 1-2.917-1.592C5 18.005 5 16.096 5 12.278z"/></svg>',
    "eye": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12c0 2-3.5 7-9 7s-9-5-9-7 3.5-7 9-7 9 5 9 7Z"/><path d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z"/></svg>',
    "theme": '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 23v-1m-7.778-2.222.707-.707M1 12h1m2.222-7.778.707.707M12 2V1m7.071 3.929.707-.707M22 12h1m-3.929 7.071.707.707M18 12a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z"/></svg>'
  };
  function svg(kind) { return ICONS[kind] || ICONS.search; }

  // ---------------------------------------------------------------- //
  // DOM
  // ---------------------------------------------------------------- //
  var root, input, list, hintEl;
  var isOpen = false;
  var activeIdx = 0;
  var currentResults = [];     // flat list (sections + items interleaved)
  var currentItems = [];       // items only, in display order
  var seq = 0;                 // server query counter (latest-wins)

  function build() {
    if (root) return root;
    root = document.createElement("div");
    root.className = "ba-cmdk-back";
    root.setAttribute("data-open", "false");
    root.innerHTML =
      window.onigiriTemplate('<div class="ba-cmdk" role="dialog" aria-label="Command palette">') +
      '  <div class="ba-cmdk-input-row">' +
      '    <span class="ba-cmdk-glyph">' + svg("search") + "</span>" +
      '    <input class="ba-cmdk-input" type="text" autocomplete="off" ' +
      '           spellcheck="false" autocapitalize="off" ' +
      window.onigiriTemplate('           placeholder="Search decks, cards, tags, actions…" />') +
      '    <span class="ba-cmdk-hint">' +
      '      <span class="ba-cmdk-kbd">Esc</span> ' + window.onigiriText('to close') +
      "    </span>" +
      "  </div>" +
      '  <div class="ba-cmdk-list" role="listbox"></div>' +
      '  <div class="ba-cmdk-foot">' +
      '    <span class="ba-cmdk-foot-l">' +
      '      <span class="ba-cmdk-foot-item">' +
      '        <span class="ba-cmdk-kbd">↑</span>' +
      '        <span class="ba-cmdk-kbd">↓</span> ' + window.onigiriText('navigate') +
      "      </span>" +
      '      <span class="ba-cmdk-foot-item">' +
      '        <span class="ba-cmdk-kbd">↵</span> ' + window.onigiriText('select') +
      "      </span>" +
      "    </span>" +
      '    <span class="ba-cmdk-foot-r">Anki Design</span>' +
      "  </div>" +
      "</div>";

    document.body.appendChild(root);
    input = root.querySelector(".ba-cmdk-input");
    list = root.querySelector(".ba-cmdk-list");
    hintEl = root.querySelector(".ba-cmdk-hint");

    // Click outside the panel closes.
    root.addEventListener("mousedown", function (e) {
      if (e.target === root) close();
    });
    // Suppress accidental form submission inside the host page.
    root.addEventListener("submit", function (e) { e.preventDefault(); });

    input.addEventListener("input", onInput);
    input.addEventListener("keydown", onKey);

    list.addEventListener("mousemove", function (e) {
      var row = e.target.closest(".ba-cmdk-item");
      if (!row) return;
      var idx = parseInt(row.getAttribute("data-idx"), 10);
      if (!isNaN(idx) && idx !== activeIdx) {
        activeIdx = idx;
        repaintActive();
      }
    });
    list.addEventListener("click", function (e) {
      var row = e.target.closest(".ba-cmdk-item");
      if (!row) return;
      var idx = parseInt(row.getAttribute("data-idx"), 10);
      if (!isNaN(idx)) {
        activeIdx = idx;
        commit();
      }
    });

    return root;
  }

  function pycmdSend(cmd) {
    try { if (typeof pycmd === "function") pycmd("ba:" + cmd); } catch (e) {}
  }

  // ---------------------------------------------------------------- //
  // INPUT / KEYS
  // ---------------------------------------------------------------- //
  var debounceTimer = null;
  function onInput() {
    clearTimeout(debounceTimer);
    var q = input.value;
    debounceTimer = setTimeout(function () { runSearch(q); }, 180);
  }
  function runSearch(q) {
    seq += 1;
    // Encode the query through URI so colons in user text (e.g. "deck:foo")
    // don't collide with our pycmd colon delimiter on the Python side.
    pycmdSend("cmdk-search:" + seq + ":" + encodeURIComponent(q || ""));
  }

  function onKey(e) {
    if (e.key === "Escape") {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      moveActive(+1);
      return;
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      moveActive(-1);
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      commit();
      return;
    }
    if ((e.key === "n" || e.key === "p") && (e.ctrlKey || e.metaKey)) {
      // Ctrl-N / Ctrl-P (Emacs-style), parallels common palette UX.
      e.preventDefault();
      moveActive(e.key === "n" ? +1 : -1);
      return;
    }
    if (e.key === "Tab") {
      // Tab kills focus traps in some host pages — keep focus on the input.
      e.preventDefault();
    }
  }

  function moveActive(delta) {
    if (!currentItems.length) return;
    activeIdx = (activeIdx + delta + currentItems.length) % currentItems.length;
    repaintActive();
    scrollActiveIntoView();
  }
  function repaintActive() {
    if (!list) return;
    var rows = list.querySelectorAll(".ba-cmdk-item");
    for (var i = 0; i < rows.length; i++) {
      var idx = parseInt(rows[i].getAttribute("data-idx"), 10);
      rows[i].setAttribute("data-active", idx === activeIdx ? "true" : "false");
    }
  }
  function scrollActiveIntoView() {
    var row = list.querySelector('.ba-cmdk-item[data-idx="' + activeIdx + '"]');
    if (!row) return;
    var rTop = row.offsetTop;
    var rBot = rTop + row.offsetHeight;
    var lTop = list.scrollTop;
    var lBot = lTop + list.clientHeight;
    if (rTop < lTop + 8) list.scrollTop = Math.max(0, rTop - 8);
    else if (rBot > lBot - 8) list.scrollTop = rBot - list.clientHeight + 8;
  }

  function commit() {
    var item = currentItems[activeIdx];
    if (!item) return;
    // Hide immediately so the user feels the click; the Python action will
    // run and may navigate (closing the webview anyway).
    var action = item.do || "";
    close();
    if (action) pycmdSend("cmdk-do:" + action);
  }

  // ---------------------------------------------------------------- //
  // RENDER
  // ---------------------------------------------------------------- //
  function escapeHtml(s) {
    return String(s || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  // Wraps occurrences of `q`'s tokens in <em> for the title field. Server
  // returns the title plain — we highlight client-side so it always tracks
  // the current input even when the server response races ahead.
  function highlight(text, q) {
    var s = escapeHtml(text);
    if (!q) return s;
    var tokens = String(q).trim().split(/\s+/).filter(Boolean);
    tokens.sort(function (a, b) { return b.length - a.length; });
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i].replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      if (!t) continue;
      try {
        s = s.replace(new RegExp("(" + t + ")", "ig"), "<em>$1</em>");
      } catch (e) {}
    }
    return s;
  }

  function renderResults(payload) {
    var sections = (payload && payload.sections) || [];
    var q = (payload && payload.q) || "";
    currentItems = [];
    var html = "";
    var idx = 0;

    for (var s = 0; s < sections.length; s++) {
      var sec = sections[s] || {};
      var items = sec.items || [];
      if (!items.length) continue;
      html += '<div class="ba-cmdk-section">' + escapeHtml(sec.title || "") + "</div>";
      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        currentItems.push(it);
        var meta = it.meta ? '<span class="ba-cmdk-meta">' + escapeHtml(it.meta) + "</span>" : "";
        var chip = it.chip ? '<span class="ba-cmdk-chip">' + escapeHtml(it.chip) + "</span>" : "";
        var sub = it.sub
          ? '<div class="ba-cmdk-sub">' + highlight(it.sub, q) + "</div>"
          : "";
        html +=
          '<div class="ba-cmdk-item" role="option" data-idx="' + idx + '" data-active="false">' +
          '  <span class="ba-cmdk-ico">' + svg(it.icon || "search") + "</span>" +
          '  <div class="ba-cmdk-body">' +
          '    <div class="ba-cmdk-title">' + highlight(it.title, q) + "</div>" +
          sub +
          "  </div>" +
          meta + chip +
          "</div>";
        idx += 1;
      }
    }

    if (!currentItems.length) {
      var emptyMsg = q
        ? window.onigiriTemplate('<div class="ba-cmdk-empty">No matches for <strong>')
            + escapeHtml(q) + "</strong></div>"
        : window.onigiriTemplate('<div class="ba-cmdk-empty">Type to search decks, cards, tags, actions.</div>');
      list.innerHTML = emptyMsg;
      activeIdx = 0;
      return;
    }

    list.innerHTML = html;
    activeIdx = Math.min(activeIdx, currentItems.length - 1);
    if (activeIdx < 0) activeIdx = 0;
    repaintActive();
    list.scrollTop = 0;
  }

  // Python pushes here. Payload: { seq, q, sections: [{title, items: [...]}] }
  // Items: { do, title, sub?, meta?, chip?, icon? }
  window.__baCmdkResults = function (payload) {
    if (!root || !isOpen) return;
    if (!payload) return;
    // Latest-wins: drop replies older than the input we currently care about.
    if (payload.seq && payload.seq < seq - 1) return;
    renderResults(payload);
  };

  // ---------------------------------------------------------------- //
  // OPEN / CLOSE
  // ---------------------------------------------------------------- //
  function open(initialQuery) {
    build();
    if (isOpen) {
      if (initialQuery != null) input.value = initialQuery;
      input.focus();
      input.select();
      runSearch(input.value);
      return;
    }
    isOpen = true;
    activeIdx = 0;
    if (initialQuery != null) input.value = initialQuery;
    root.setAttribute("data-open", "true");
    list.innerHTML =
      window.onigiriTemplate('<div class="ba-cmdk-empty">Loading…</div>');
    // Async focus so the open animation kicks in before the keyboard caret.
    requestAnimationFrame(function () {
      input.focus();
      input.select();
      runSearch(input.value);
    });
  }
  function close() {
    if (!root || !isOpen) return;
    isOpen = false;
    root.setAttribute("data-open", "false");
    try { input.blur(); } catch (e) {}
    // Notify Python so the cmdk overlay (a Qt frame holding a dedicated
    // webview for use over embeds) can hide itself. No-op when the palette
    // is hosted in mw.web / reviewer.web.
    pycmdSend("cmdk-closed");
  }
  function toggle(initialQuery) {
    if (isOpen) close();
    else open(initialQuery);
  }
  window.__baCmdkOpen = open;
  window.__baCmdkClose = close;
  window.__baCmdkToggle = toggle;

  // ---------------------------------------------------------------- //
  // GLOBAL HOTKEY (Cmd-K / Ctrl-K; also Cmd-Shift-P like VS Code)
  // ---------------------------------------------------------------- //
  // Capture-phase listener so we win even when a host element wants the
  // event. We accept the modifier on either Meta (macOS) or Ctrl. Route
  // through Python (`ba:cmdk-open`) when opening so any Qt-side embed
  // (Add Cards, Browser, Stats, Settings) is torn down before the
  // palette renders — otherwise the embed overlay sits on top of mw.web
  // and obscures the palette.
  document.addEventListener("keydown", function (e) {
    var mod = e.metaKey || e.ctrlKey;
    if (!mod) return;
    var k = (e.key || "").toLowerCase();
    if (k === "k" || (e.shiftKey && k === "p")) {
      e.preventDefault();
      e.stopPropagation();
      if (isOpen) {
        close();
      } else {
        pycmdSend("cmdk-open");
      }
    }
  }, true);

  // Build lazily on first toggle to keep DOM clean until needed.
})();
