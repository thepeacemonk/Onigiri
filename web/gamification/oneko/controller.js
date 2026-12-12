(function () {
  "use strict";

  const game = window;
  if (game.OnigiriOnekoController) return;

  const screenKeys = {
    deck_browser: "show_in_deck_browser",
    overview: "show_in_overview",
    reviewer: "show_in_reviewer",
    other_screens: "show_in_other_screens",
  };

  let request = null;
  let active = null;
  let loading = null;
  let hiddenPage = false;
  let waitingForDom = false;
  let widget = null;
  let widgetEvents = null;

  function bridge(action, values = [], callback) {
    if (!request || typeof pycmd !== "function") return;
    pycmd(["onigiri-oneko", request.profile, action, ...values].join(":"), callback);
  }

  function paintAffection(count) {
    const badge = widget?.querySelector(".oneko-affection b");
    if (badge && Number.isFinite(count)) badge.textContent = String(count);
  }

  function updateWidget(prefs, node) {
    if (widget !== node) {
      widgetEvents?.abort();
      widgetEvents = null;
      widget = node;
      if (widget) {
        widgetEvents = new AbortController();
        widget.addEventListener("click", onAction, { signal: widgetEvents.signal });
      }
    }
    if (!widget) return;
    const spot = widget.querySelector(".oneko-bed-spot");
    if (request.bed && spot && spot.dataset.onekoBedKey !== request.bed.key) {
      spot.querySelector(".oneko-pixel-bed").outerHTML = request.bed.svg;
      spot.dataset.onekoBedKey = request.bed.key;
    }
    widget.dataset.onekoMode = prefs.roam_mode;
    widget.dataset.onekoPaused = prefs.paused ? "1" : "0";
    widget.dataset.onekoHidden = prefs.hidden ? "1" : "0";
    const today = new Date();
    const monthDay = String(today.getMonth() + 1).padStart(2, "0") + "-" +
      String(today.getDate()).padStart(2, "0");
    widget.dataset.onekoBirthday = prefs.birthday === monthDay ? "1" : "0";
    paintAffection(prefs.affectionCount);
    const sprite = widget.querySelector(".oneko-mini-cat");
    const spriteUrl = prefs.spriteSrc || prefs.assetBase + "skins/" + encodeURIComponent(prefs.skin) + ".png";
    sprite.style.backgroundImage = "url(" + JSON.stringify(spriteUrl) + ")";
    sprite.style.opacity = String(prefs.opacity);
    sprite.style.filter = "hue-rotate(" + prefs.hueRotate + "deg)";
    const treat = widget.querySelector("[data-oneko-action='treat']");
    if (treat) treat.disabled = !prefs.treats || !canPlay();
    paintRestControl(prefs);
  }

  function paintRestControl(prefs) {
    const button = widget?.querySelector("[data-oneko-action='rest']");
    if (!button) return;
    const wake = prefs.paused || prefs.resting_in_bed;
    const label = wake ? button.dataset.wakeLabel : button.dataset.restLabel;
    if (label) {
      button.title = label;
      button.setAttribute("aria-label", label);
    }
    const onScreen = prefs.roam_mode === "screen" && prefs[screenKeys[request.screen]];
    button.disabled = prefs.hidden || !(onScreen || (prefs.paused && prefs.roam_mode === "widget_only"));
  }

  function onAction(event) {
    const action = event.target.closest("button[data-oneko-action]")?.dataset.onekoAction;
    if (action === "settings") bridge("settings");
    if (action === "pet" && request.prefs.pettable) {
      if (active && game.OnigiriOneko.isVisible()) game.OnigiriOneko.pet();
      else bridge("pet", [], paintAffection);
    }
    if (action === "treat") game.OnigiriOneko?.dropTreat();
    if (action === "rest") {
      if (request.prefs.paused) bridge("wake");
      else game.OnigiriOneko?.toggleRestOnBed();
    }
  }

  function canPlay() {
    if (!request) return false;
    const prefs = request.prefs;
    return prefs.enabled && !prefs.hidden && !prefs.paused &&
      (prefs.roam_mode === "screen" ? prefs[screenKeys[request.screen]] : Boolean(widget));
  }

  function stop() {
    if (active) game.OnigiriOneko?.destroy();
    widget?.classList.remove("has-screen-cat", "is-resting");
    active = null;
  }

  function refresh() {
    if (hiddenPage) return;
    if (document.readyState === "loading") {
      if (!waitingForDom) {
        waitingForDom = true;
        document.addEventListener("DOMContentLoaded", () => {
          waitingForDom = false;
          refresh();
        }, { once: true });
      }
      return;
    }
    if (!request) {
      stop();
      updateWidget(null, null);
      return;
    }
    const prefs = request.prefs;
    updateWidget(prefs, request.widget ? document.getElementById("oneko-bento-widget") : null);
    if (!canPlay()) {
      stop();
      return;
    }
    if (!game.OnigiriOneko) {
      if (loading) return;
      loading = document.createElement("script");
      loading.src = request.engine;
      loading.addEventListener("load", () => {
        loading = null;
        refresh();
      }, { once: true });
      loading.addEventListener("error", () => {
        loading?.remove();
        loading = null;
      }, { once: true });
      document.head.appendChild(loading);
      return;
    }

    const room = prefs.roam_mode === "widget_only" ? widget?.querySelector(".oneko-room") : null;
    const dock = request.dock;
    const mode = room ? "widget" : dock ? "dock" : "screen";
    const next = { mode, room, dock, profile: request.profile, screen: request.screen };
    const same = active && active.mode === mode && active.room === room &&
      active.screen === request.screen && active.profile === request.profile &&
      active.dock?.x === dock?.x && active.dock?.y === dock?.y;
    if (same) {
      game.OnigiriOneko.update(prefs);
    } else {
      stop();
      game.OnigiriOneko.mount(prefs, {
        container: room || undefined,
        dockOuter: Boolean(dock),
        outerXRatio: dock?.x,
        outerY: dock?.y,
        silent: true,
        onAffection(count) {
          paintAffection(count);
          bridge("pet", [], paintAffection);
        },
        onRestChange(resting) {
          request.prefs.resting_in_bed = resting;
          paintRestControl(request.prefs);
          bridge("rest", [resting ? "1" : "0"]);
        },
        onDockBottom(info) {
          bridge("dock", [((info.x || 0) / Math.max(1, info.width)).toFixed(4), Math.round(info.y || 20)]);
        },
        onUndockBottom() { bridge("undock"); },
        onOuterMove(info) {
          bridge("move", [((info.x || 0) / Math.max(1, info.width)).toFixed(4), Math.round(info.y || 20)]);
        },
      });
      active = next;
    }
    if (widget && mode === "widget") widget.classList.toggle("has-screen-cat", game.OnigiriOneko.isVisible());
  }

  game.addEventListener("pagehide", () => {
    hiddenPage = true;
    stop();
    updateWidget(null, null);
  });
  game.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    hiddenPage = false;
    refresh();
  });

  game.OnigiriOnekoController = {
    sync(next) {
      request = next;
      refresh();
    },
  };
  game.OnigiriOnekoController.sync(game.__onigiriOnekoRequest || null);
})();
