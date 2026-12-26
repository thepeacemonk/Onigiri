(function (global) {
  "use strict";

  if (global.OnigiriOneko) return;

  var TILE = 32;
  var CELL_SIZE = 16;
  var STEER_LERP = 0.3;
  var MAX_VEL_FACTOR = 1.5;
  var DEFAULT_Z_INDEX = 2147483000;
  var BUBBLE_DISPLAY_FRAMES = 20;
  var BUBBLE_COOLDOWN_FRAMES = 120;
  var MOUSE_LOOP_MIN_STEP = 5;
  var MOUSE_LOOP_WINDING_TRIGGER = 6.2;
  var MOUSE_LOOP_WINDING_CAP = 13;
  var MOUSE_LOOP_WINDING_DECAY = 0.96;
  var CLOCK_CHECK_FRAMES = 600;
  var ERRAND_CHECK_FRAMES = 50;
  var ERRAND_CHANCE = 0.25;
  var ERRAND_REST_FRAMES = 300;
  var BOX_NAP_FRAMES = 150;
  var KNOCK_STARE_FRAMES = 12;
  var KNOCKED_DOWN_MS = 5000;
  var MAX_TOSS_SPEED = 3;
  var HARD_TOSS_SPEED = 1.6;
  var MAX_TREATS = 5;
  var GREETING_GAP_MS = 30 * 60 * 1000;
  var MAX_AFFECTION = 999;

  var SPRITE_SETS = {
    idle: [[-3, -3]],
    alert: [[-7, -3]],
    scratchSelf: [[-5, 0], [-6, 0], [-7, 0]],
    scratchWallN: [[0, 0], [0, -1]],
    scratchWallS: [[-7, -1], [-6, -2]],
    scratchWallE: [[-2, -2], [-2, -3]],
    scratchWallW: [[-4, 0], [-4, -1]],
    tired: [[-3, -2]],
    sleeping: [[-2, 0], [-2, -1]],
    N: [[-1, -2], [-1, -3]],
    NE: [[0, -2], [0, -3]],
    E: [[-3, 0], [-3, -1]],
    SE: [[-5, -1], [-5, -2]],
    S: [[-6, -3], [-7, -2]],
    SW: [[-5, -3], [-6, -1]],
    W: [[-4, -2], [-4, -3]],
    NW: [[-1, 0], [-1, -1]],
  };

  var IDLE_DURATIONS = {
    sleeping: 80,
    scratchSelf: 24,
    tired: 40,
    scratchWallN: 24,
    scratchWallS: 24,
    scratchWallE: 24,
    scratchWallW: 24,
  };

  var DIRECTION_RANGES = [
    { min: -22.5, max: 22.5, dir: "E" },
    { min: 22.5, max: 67.5, dir: "SE" },
    { min: 67.5, max: 112.5, dir: "S" },
    { min: 112.5, max: 157.5, dir: "SW" },
    { min: -157.5, max: -112.5, dir: "NW" },
    { min: -112.5, max: -67.5, dir: "N" },
    { min: -67.5, max: -22.5, dir: "NE" },
  ];

  var MESSAGES = {
    idle: [
      "waiting is an art form",
      "pixels are just tiny warm squares",
      "I see the cursor. I simply do not care",
      "404: motivation not found",
      "contemplating the void...",
      "this spot is mine now",
      "do not disturb. cat at work",
      "every pixel is a potential nap spot",
      "I'm not staring. I'm supervising",
      "local cat does nothing, is perfect",
      "this is my emotional support pixel",
      "meow means meow",
      "running on 1% battery and pure spite",
      "I accept tribute in the form of attention",
    ],
    moving: [
      "stalking the cursor like it's prey",
      "tiny hunter, big ambitions",
      "tail up, confidence higher",
      "pat pat pat — stealth engaged",
      "almost caught it... almost",
      "zoomies (polite edition)",
      "ear twitch: target acquired",
      "main character energy, four paws",
      "big stretch, bigger chase",
      "focused. fluffy. unstoppable.",
      "hunting the invisible red dot",
      "my paws are doing their best",
    ],
    circle: [
      "dizzy hooman detected",
      "this is not a merry-go-round",
      "pick a direction. any direction.",
      "stop orbiting me like a moon",
      "I'm a cat not a centrifuge",
      "hooman.exe has entered spin cycle",
    ],
    sleeping: [
      "zzz...",
      "*soft purr*",
      "*tiny snore*",
      "dreaming of fish...",
      "...mrrp...",
      "*whisker twitch*",
      "five more minutes...",
      "dreaming of warm sunbeams...",
      "*curled up tight*",
    ],
    scratchSelf: [
      "itchy spot right here",
      "self-care is important",
      "spa day!",
      "adjusting the floof distribution",
      "exfoliating like a pro",
    ],
    tired: [
      "I need a snack break",
      "low power mode activated",
      "yawn... where was I going",
      "energy level: potato",
    ],
    wall: [
      "this wall has it coming",
      "redecorating!",
      "sharpening my claws for later",
      "claiming this territory",
    ],
    alert: [
      "what was that?!",
      "ears: activated",
      "investigating...",
      "my spidey senses are tingling",
    ],
    freerun: [
      "I don't follow rules ya silly hooman",
      "corners are optional in my book",
      "shortcut time!",
      "free roam, full drama",
    ],
    pet: [
      "purrrrr",
      "right there. yes. there.",
      "you may continue",
      "head scritches accepted",
      "*slow blink*",
      "best hooman",
    ],
    fondPet: [
      "purrrrrr",
      "you are my favorite",
      "more pets. now. forever",
      "this is the good stuff",
      "*slow blink*",
    ],
    treat: [
      "nom nom nom",
      "fish! my favorite food group",
      "more please",
      "crunchy. 5 stars",
    ],
    tossSoft: [
      "I meant to do that",
      "nailed the landing",
      "always land on my feet",
      "wheee. again?",
    ],
    tossHard: [
      "HEY. rude",
      "I was not done being held",
      "my dignity. gone",
      "do that again and I sit on your keyboard",
    ],
    held: [
      "put me down",
      "unhand me, hooman",
      "I am a liquid",
      "where are we going",
    ],
    box: [
      "if I fits, I sits",
      "this box is mine now",
      "perfect fit",
      "box. good.",
    ],
    knockStare: ["...", "what's this", "watch this"],
    knock: [
      "oops",
      "gravity check: still works",
      "I regret nothing",
      "you saw nothing",
    ],
    onigimon: [
      "cheering on your Onigimon!",
      "cozy battle bar perch!",
      "watching the fight from here",
      "guarding the Onigimon team!",
    ],
    seasons: {
      halloween: [
        "trick or treat. mostly treat",
        "black cat energy, any coat",
        "boo. did I scare you",
        "I dressed up as a cat",
      ],
      winter: [
        "is the tree for climbing",
        "the box is the present",
        "warm lap wanted, apply within",
        "snow is just cold sand",
      ],
      newYear: [
        "new year, same nap spot",
        "resolution: more treats",
        "counting down to my next nap",
      ],
    },
    greetings: {
      0: ["oh. a new hooman", "who are you. do you have snacks", "hello, stranger"],
      1: ["you again. acceptable", "I remember you. vaguely", "back so soon?"],
      2: ["my hooman is back!", "I saved you a warm pixel", "there you are. I waited"],
      3: ["I missed you. don't tell anyone", "best hooman has returned", "finally. I have so much to tell you"],
    },
  };

  var SOUND_POOLS = {
    idle: ["Cat_idle1.ogg", "Cat_idle2.ogg", "Cat_idle3.ogg", "Cat_idle4.ogg"],
    moving: [
      "Cat_baby_ambient1.ogg", "Cat_baby_ambient2.ogg", "Cat_baby_ambient3.ogg",
      "Cat_baby_ambient4.ogg", "Cat_baby_ambient5.ogg", "Cat_baby_ambient6.ogg",
      "Cat_baby_ambient7.ogg",
    ],
    sleeping: ["Cat_purr1.ogg", "Cat_purr2.ogg", "Cat_purr3.ogg"],
    scratchSelf: ["Cat_beg1.ogg", "Cat_beg2.ogg", "Cat_beg3.ogg"],
    scratchWall: ["Cat_hiss1.ogg", "Cat_hiss2.ogg", "Cat_hiss3.ogg"],
    tired: ["Cat_purreow1.ogg", "Cat_purreow2.ogg"],
    freerun: [
      "Cat_royal_ambient1.ogg", "Cat_royal_ambient2.ogg",
      "Cat_royal_ambient3.ogg", "Cat_royal_ambient4.ogg",
    ],
    alert: ["Cat_idle1.ogg", "Cat_idle2.ogg", "Cat_idle3.ogg", "Cat_idle4.ogg"],
    pet: ["Cat_purr1.ogg", "Cat_purr2.ogg", "Cat_purreow1.ogg"],
    eat: ["Cat_eat1.ogg", "Cat_eat2.ogg"],
    hiss: ["Cat_hiss1.ogg", "Cat_hiss2.ogg", "Cat_hiss3.ogg"],
  };

  var HAT_WIDTH = 13;
  var HAT_HEIGHT = 10;
  var HATS = {
    halloween: {
      rows: [
        ".......PP..", "......PPP..", ".....PPPP..", ".....PPPP..",
        "....PPPPPP.", "....PPPPPP.", "...POOOOOP.", "PPPPPPPPPPP",
      ],
      colors: { P: "#4a2470", O: "#f28c28" },
    },
    winter: {
      rows: [
        "........WW.", ".......RWW.", "......RR...", ".....RRRR..",
        "....RRRRRR.", "...RRRRRRR.", "WWWWWWWWWWW", "WWWWWWWWWWW",
      ],
      colors: { R: "#d62839", W: "#f4f1ea" },
    },
    newYear: {
      rows: [
        ".....YY....", ".....GG....", "....GBBG...", "....BGGB...",
        "...GBBBBG..", "...BGGGGB..", "..GBBBBBBG.", "..BGGGGGGB.",
      ],
      colors: { Y: "#ffd23f", G: "#ffb627", B: "#2e86de" },
    },
  };

  var HAT_ANCHORS = {
    "-3,-3": [16, 6], "-3,-2": [16, 6], "-7,-3": [16, 5],
    "-5,0": [11, 7], "-6,0": [11, 7], "-7,0": [14, 5],
    "0,0": [15, 4], "0,-1": [15, 4],
    "-7,-1": [16, 13], "-6,-2": [16, 13],
    "-2,-2": [25, 4], "-2,-3": [25, 4],
    "-4,0": [7, 4], "-4,-1": [7, 4],
    "-2,0": [18, 13], "-2,-1": [19, 16],
    "-1,-2": [16, 4], "-1,-3": [16, 4],
    "0,-2": [22, 5], "0,-3": [22, 4],
    "-3,0": [25, 7], "-3,-1": [25, 7],
    "-5,-1": [26, 12], "-5,-2": [23, 10],
    "-6,-3": [16, 4], "-7,-2": [16, 4],
    "-5,-3": [7, 12], "-6,-1": [7, 10],
    "-4,-2": [7, 7], "-4,-3": [7, 7],
    "-1,0": [10, 5], "-1,-1": [10, 5],
  };

  var TYPING_TARGETS = "a,button,input,select,textarea,label,summary,[role='button'],[contenteditable],anki-editable,.rich-text-editable";
  var NOT_TYPED_INPUTS = {
    button: 1, checkbox: 1, color: 1, file: 1, image: 1,
    radio: 1, range: 1, reset: 1, submit: 1,
  };
  var PERCH_SELECTOR = "a[href],button,[role='button'],.oh-stage,.oh-bar,.oh-collapsed-pill,[data-oneko-perch]";
  var BED_REST_SELECTOR = "[data-oneko-rest='true']";
  var ONIGIRI_WIDGET_SELECTOR = [
    "#outer",
    ".oh-stage",
    ".oh-bar",
    ".oh-collapsed-pill",
    ".stat-card",
    "#onigiri-heatmap-container",
    ".onigiri-favorites-widget",
    ".onigimon-card",
    ".hex-land-preview",
    ".prep-station-widget",
    ".hashi-notes-widget",
    ".onigiri-ankimon-team-widget",
    ".sidebar-left",
    ".external-widget-container > *",
    ".onigiri-widget-container > :not(.onigiri-menu-title)",
    "[data-oneko-widget-surface]"
  ].join(",");

  function pixelArtSVG(rows, colors) {
    var w = rows[0].length + 2;
    var h = rows.length + 2;
    var rects = [];
    function filled(x, y) {
      return Boolean(rows[y] && colors[rows[y][x]]);
    }
    for (var y = -1; y <= rows.length; y++) {
      for (var x = -1; x <= rows[0].length; x++) {
        var fill = filled(x, y)
          ? colors[rows[y][x]]
          : (filled(x - 1, y) || filled(x + 1, y) || filled(x, y - 1) || filled(x, y + 1) ? "#1b1b1b" : null);
        if (fill) {
          rects.push('<rect x="' + (x + 1) + '" y="' + (y + 1) + '" width="1" height="1" fill="' + fill + '"/>');
        }
      }
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + " " + h + '" shape-rendering="crispEdges" style="display:block;width:100%;height:100%">' + rects.join("") + "</svg>";
  }

  var FISH_SVG = pixelArtSVG(
    [".OO...O", "OOOO.OO", "OBOOOOO", "OOOO.OO", ".OO...O"],
    { O: "#f4a261", B: "#1b1b1b" }
  );

  var DOT_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 7 7" shape-rendering="crispEdges" aria-hidden="true" style="display:block;width:100%;height:100%"><rect x="3" y="0" width="1" height="1" fill="#ff3b30"/><rect x="2" y="1" width="3" height="1" fill="#ff3b30"/><rect x="1" y="2" width="5" height="1" fill="#ff3b30"/><rect x="0" y="3" width="7" height="1" fill="#ff3b30"/><rect x="1" y="4" width="5" height="1" fill="#ff3b30"/><rect x="2" y="5" width="3" height="1" fill="#ff3b30"/><rect x="3" y="6" width="1" height="1" fill="#ff3b30"/><rect x="2" y="2" width="1" height="1" fill="#fff"/></svg>';

  function clamp(v, lo, hi, fallback) {
    var n = Number(v);
    if (!Number.isFinite(n)) return fallback;
    return Math.max(lo, Math.min(hi, n));
  }

  function resolveSeason(setting, birthday, now) {
    now = now || new Date();
    var m = now.getMonth() + 1;
    var d = now.getDate();
    if (birthday === String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0")) {
      return "birthday";
    }
    if (setting !== true) return null;
    if (m === 10 && d >= 20) return "halloween";
    if (m === 12 && d >= 18 && d <= 29) return "winter";
    if ((m === 12 && d >= 30) || (m === 1 && d <= 2)) return "newYear";
    return null;
  }

  function moodForHour(h) {
    if (h >= 5 && h < 8) return { speed: 1.25, freerun: 2.5, idle: 1.5 };
    if (h >= 8 && h < 12) return { speed: 1.1, freerun: 1.4, idle: 1 };
    if (h >= 12 && h < 17) return { speed: 0.9, freerun: 0.7, idle: 0.6 };
    if (h >= 17 && h < 21) return { speed: 1.25, freerun: 2.5, idle: 1.5 };
    if (h >= 21 && h < 23) return { speed: 1, freerun: 0.8, idle: 0.8 };
    return { speed: 0.7, freerun: 0.25, idle: 0.35 };
  }

  function normalizeConfig(raw) {
    var r = raw || {};
    var thoughts = r.bubbleText;
    if (typeof thoughts === "string") {
      thoughts = thoughts.split(/\r?\n/).map(function (t) { return t.trim(); }).filter(Boolean);
    } else if (!Array.isArray(thoughts)) {
      thoughts = [];
    }
    return {
      enabled: r.enabled !== false,
      hidden: Boolean(r.hidden),
      paused: Boolean(r.paused),
      skin: String(r.skin || "classic"),
      spriteSrc: String(r.spriteSrc || ""),
      skinDataMap: r.skinDataMap || null,
      assetBase: String(r.assetBase || "./").replace(/\/?$/, "/"),
      soundBase: String(r.soundBase || (String(r.assetBase || "./").replace(/\/?$/, "/") + "cat-sounds/")),
      scale: clamp(r.scale, 0.5, 3, 1),
      opacity: clamp(r.opacity, 0.1, 1, 1),
      hueRotate: clamp(r.hueRotate, 0, 360, 0),
      rotationAmount: clamp(r.rotationAmount, 0, 45, 15),
      speed: clamp(r.speed, 1, 30, 10),
      followDistance: clamp(r.followDistance, 10, 200, 20),
      idleThreshold: clamp(r.idleThreshold, 100, 5000, 1000),
      animationSpeed: clamp(r.animationSpeed, 0.5, 2, 1),
      freerunChance: clamp(r.freerunChance, 0, 0.3, 0.06),
      freerunDuration: clamp(r.freerunDuration, 10, 200, 40),
      followCursor: r.followCursor !== false,
      sleepEnabled: r.sleepEnabled !== false,
      friend: Boolean(r.friend),
      laserPointer: Boolean(r.laserPointer),
      napWhileTyping: Boolean(r.napWhileTyping),
      followFocus: Boolean(r.followFocus),
      perchOnHover: Boolean(r.perchOnHover),
      pettable: Boolean(r.pettable),
      grabbable: Boolean(r.grabbable),
      treats: Boolean(r.treats),
      timeOfDay: Boolean(r.timeOfDay),
      affection: Boolean(r.affection),
      affectionCount: clamp(r.affectionCount, 0, MAX_AFFECTION, 0),
      persistPosition: r.persistPosition !== false,
      restingInBed: Boolean(r.resting_in_bed),
      avoidObstacles: Boolean(r.avoidObstacles),
      seasonal: r.seasonal === undefined ? true : r.seasonal,
      birthday: String(r.birthday || ""),
      reducedMotion: r.reducedMotion === "rest" ? "rest" : "hide",
      meow: Boolean(r.meow),
      volume: clamp(r.volume, 0, 1, 0.5),
      soundClips: r.soundClips || {},
      petLabel: String(r.petLabel || "Pet the cat"),
      bubbleEnabled: r.bubbleEnabled !== false,
      bubblePlacement: r.bubblePlacement === "above" || r.bubblePlacement === "below" ? r.bubblePlacement : "auto",
      bubbleScale: clamp(r.bubbleScale, 0.5, 2, 1),
      bubbleChance: clamp(r.bubbleChance, 0, 1, 0.5),
      bubbleDisplayFrames: clamp(r.bubbleDisplayFrames, 5, 600, BUBBLE_DISPLAY_FRAMES),
      bubbleCooldown: clamp(r.bubbleCooldown, 0, 500, BUBBLE_COOLDOWN_FRAMES),
      thoughts: thoughts,
      contextThoughts: Array.isArray(r.contextThoughts)
        ? r.contextThoughts.map(function (line) { return String(line || "").trim().slice(0, 120); }).filter(Boolean).slice(0, 40)
        : [],
      storageKey: String(r.storageKey || "oneko:anki"),
      zIndex: clamp(r.zIndex, 10, 2147483647, DEFAULT_Z_INDEX),
    };
  }

  function createAudioPool(size) {
    var pool = [];
    var idx = 0;
    return {
      play: function (url, volume) {
        if (!url) return;
        try {
          var audio = pool[idx] || (pool[idx] = new Audio());
          idx = (idx + 1) % size;
          audio.pause();
          if (audio.getAttribute("src") !== url) audio.src = url;
          audio.volume = volume;
          audio.currentTime = 0;
          var p = audio.play();
          if (p && typeof p.catch === "function") p.catch(function () {});
        } catch (_e) {}
      },
      destroy: function () {
        for (var i = 0; i < pool.length; i++) {
          try {
            pool[i].pause();
            pool[i].removeAttribute("src");
            pool[i].load();
          } catch (_e) {}
        }
        pool.length = 0;
        idx = 0;
      },
    };
  }

  function createInstance(rawConfig, options) {
    var opts = options || {};
    var container = opts.container || document.body;
    var isContained = container !== document.body;
    var isOuterDock = Boolean(opts.dockOuter);
    if (!isContained && !isOuterDock && ((global.innerWidth || 800) < 160 || (global.innerHeight || 600) < 130)) {
      return {
        update: function () {},
        pet: function () {},
        restOnBed: function () { return false; },
        wakeUp: function () {},
        toggleRestOnBed: function () { return false; },
        dropTreat: function () {},
        say: function () {},
        testSound: function () {},
        reactToReview: function () {},
        isVisible: function () { return false; },
        destroy: function () {},
      };
    }
    var cfg = normalizeConfig(rawConfig);
    var audioPool = createAudioPool(3);
    var destroyed = false;
    var packCats = [];
    var treats = [];
    var motionQuery = global.matchMedia ? global.matchMedia("(prefers-reduced-motion: reduce)") : null;
    var loopTimer = 0;
    var laserCleanup = null;
    var docListeners = [];
    var winListeners = [];
    var timers = new Set();
    var containerRect = null;
    var containerSize = null;
    var containerObserver = null;

    function addListener(target, type, fn, opt) {
      target.addEventListener(type, fn, opt);
      if (target === document) docListeners.push([type, fn, opt]);
      else if (target === global) winListeners.push([type, fn, opt]);
    }

    function setManagedTimeout(fn, ms) {
      var id = global.setTimeout(function () {
        timers.delete(id);
        if (!destroyed) fn();
      }, ms);
      timers.add(id);
      return id;
    }

    function clearManagedTimeout(id) {
      if (!id) return;
      timers.delete(id);
      global.clearTimeout(id);
    }

    function bounds() {
      if (isContained) {
        return containerSize || (containerSize = {
          w: Math.max(32, container.clientWidth),
          h: Math.max(32, container.clientHeight),
          offsetX: 0,
          offsetY: 0,
        });
      }
      return {
        w: Math.max(80, global.innerWidth || 800),
        h: Math.max(isOuterDock ? 32 : 80, global.innerHeight || 600),
        offsetX: 0,
        offsetY: 0,
      };
    }

    function toLocal(clientX, clientY) {
      if (!isContained) return { x: clientX, y: clientY };
      if (!containerRect) containerRect = container.getBoundingClientRect();
      return { x: clientX - containerRect.left, y: clientY - containerRect.top };
    }
    if (isContained) {
      var invalidateContainerRect = function () { containerRect = null; };
      var invalidateContainerSize = function () { containerSize = containerRect = null; };
      addListener(global, "resize", invalidateContainerSize);
      addListener(document, "scroll", invalidateContainerRect, true);
      if (global.ResizeObserver) {
        containerObserver = new global.ResizeObserver(function (entries) {
          if (destroyed) return;
          var rect = entries[0].contentRect;
          containerRect = null;
          containerSize = { w: Math.max(32, rect.width), h: Math.max(32, rect.height) };
          packCats.forEach(function (cat) { cat.restrain(); });
        });
        containerObserver.observe(container);
      }
    }

    function resolveSkinUrl(skinId, customSrc) {
      if (customSrc) return customSrc;
      if (cfg.skinDataMap && cfg.skinDataMap[skinId]) return cfg.skinDataMap[skinId];
      return cfg.assetBase + "skins/" + encodeURIComponent(skinId) + ".png";
    }

    function resolveSoundUrl(event) {
      var custom = cfg.soundClips && cfg.soundClips[event];
      if (custom) {
        if (custom.mode === "mute") return null;
        if (custom.mode === "custom" && custom.dataUrl) return custom.dataUrl;
      }
      var pool = SOUND_POOLS[event];
      if (!pool || !pool.length) return null;
      var file = pool[Math.floor(Math.random() * pool.length)];
      return cfg.soundBase + file;
    }

    function removeTreat(treat) {
      if (!treat || treat.eaten) return;
      treat.eaten = true;
      if (treat.el && treat.el.parentNode) treat.el.parentNode.removeChild(treat.el);
      var i = treats.indexOf(treat);
      if (i !== -1) treats.splice(i, 1);
    }

    function spawnTreat(x, y) {
      var b = bounds();
      var w = 18;
      var h = 14;
      var cx = Math.max(w, Math.min(b.w - w, x));
      var cy = Math.max(h, Math.min(b.h - h, y));
      var el = document.createElement("div");
      el.setAttribute("aria-hidden", "true");
      el.setAttribute("data-oneko-treat", "");
      el.innerHTML = FISH_SVG;
      el.style.cssText = [
        "position:" + (isContained ? "absolute" : "fixed"),
        "pointer-events:none",
        "left:" + (cx - w / 2) + "px",
        "top:" + (cy - h / 2) + "px",
        "width:" + w + "px",
        "height:" + h + "px",
        "z-index:" + cfg.zIndex,
      ].join(";");
      container.appendChild(el);
      if (el.animate) {
        el.animate(
          [{ transform: "translateY(-14px)", opacity: 0 }, { transform: "none", opacity: 1 }],
          { duration: 220, easing: "cubic-bezier(0.3, 1.4, 0.6, 1)" }
        );
      }
      var treat = { x: cx, y: cy, el: el, eaten: false };
      treats.push(treat);
      while (treats.length > MAX_TREATS) removeTreat(treats[0]);
      return treat;
    }

    function clearAllTreats() {
      while (treats.length) removeTreat(treats[0]);
    }

    function mountLaser() {
      if (laserCleanup || isOuterDock) return;
      var posMode = isContained ? "absolute" : "fixed";
      var cursorEl = isContained ? container : document.body;
      var moveTarget = isContained ? container : document;
      var TRAIL_LEN = 16;
      var DOT_SIZE = 9;
      var dot = document.createElement("div");
      dot.setAttribute("aria-hidden", "true");
      dot.style.cssText = [
        "position:" + posMode, "width:" + DOT_SIZE + "px", "height:" + DOT_SIZE + "px",
        "pointer-events:none", "z-index:" + cfg.zIndex, "left:0", "top:0",
        "image-rendering:pixelated",
        "transform:translate(-50%,-50%) translate(-100px,-100px)",
        "filter:drop-shadow(0 0 4px #ff3b30)",
      ].join(";");
      dot.innerHTML = DOT_SVG;
      var trail = [];
      for (var i = 1; i <= TRAIL_LEN; i++) {
        var t = i / (TRAIL_LEN + 1);
        var sz = Math.max(2, DOT_SIZE * (1 - t * 0.85));
        var d = document.createElement("div");
        d.setAttribute("aria-hidden", "true");
        d.style.cssText = [
          "position:" + posMode, "width:" + sz + "px", "height:" + sz + "px",
          "pointer-events:none", "z-index:" + cfg.zIndex, "left:0", "top:0",
          "opacity:" + (0.5 * (1 - t)),
          "transform:translate(-50%,-50%) translate(-100px,-100px)",
        ].join(";");
        d.innerHTML = DOT_SVG;
        container.appendChild(d);
        trail.push(d);
      }
      container.appendChild(dot);

      var prevCursor = cursorEl.style.getPropertyValue("cursor");
      var prevPrio = cursorEl.style.getPropertyPriority("cursor");
      cursorEl.style.setProperty("cursor", "none");

      var bInit = bounds();
      var px = bInit.w / 2;
      var py = bInit.h / 2;
      var SLOTS = TRAIL_LEN + 1;
      var hx = new Float64Array(SLOTS).fill(px);
      var hy = new Float64Array(SLOTS).fill(py);
      var head = 0;
      var raf = 0;
      var still = 0;

      function placeDot(node, slot) {
        node.style.transform = "translate(-50%,-50%) translate(" + hx[slot] + "px," + hy[slot] + "px)";
      }
      function tick() {
        if (destroyed) return;
        head = (head + SLOTS - 1) % SLOTS;
        hx[head] = px;
        hy[head] = py;
        placeDot(dot, head);
        for (var k = 0; k < trail.length; k++) placeDot(trail[k], (head + k + 1) % SLOTS);
        still++;
        raf = still > SLOTS ? 0 : global.requestAnimationFrame(tick);
      }
      function onMove(ev) {
        var pt = toLocal(ev.clientX, ev.clientY);
        px = pt.x;
        py = pt.y;
        still = 0;
        if (!raf) raf = global.requestAnimationFrame(tick);
      }
      moveTarget.addEventListener("mousemove", onMove);
      raf = global.requestAnimationFrame(tick);

      laserCleanup = function () {
        global.cancelAnimationFrame(raf);
        moveTarget.removeEventListener("mousemove", onMove);
        if (dot.parentNode) dot.parentNode.removeChild(dot);
        for (var j = 0; j < trail.length; j++) {
          if (trail[j].parentNode) trail[j].parentNode.removeChild(trail[j]);
        }
        if (prevCursor) cursorEl.style.setProperty("cursor", prevCursor, prevPrio);
        else cursorEl.style.removeProperty("cursor");
        laserCleanup = null;
      };
    }

    function unmountLaser() {
      if (laserCleanup) laserCleanup();
    }

    function collectOpenShadowRoots() {
      var roots = [];
      var seen = new Set();
      function pushRoot(host) {
        var sr = host && host.shadowRoot;
        if (sr && !seen.has(sr)) {
          seen.add(sr);
          roots.push(sr);
        }
      }
      pushRoot(document.getElementById("onigimon-hud-host"));
      var bodyChildren = document.body && document.body.children;
      if (bodyChildren) {
        for (var i = 0; i < Math.min(bodyChildren.length, 48); i++) {
          pushRoot(bodyChildren[i]);
        }
      }
      return roots;
    }

    function elementsFromPointDeep(clientX, clientY) {
      var out = [];
      var seen = new Set();
      function appendStack(list) {
        if (!list) return;
        for (var i = 0; i < list.length; i++) {
          if (!seen.has(list[i])) {
            seen.add(list[i]);
            out.push(list[i]);
          }
        }
      }
      var roots = collectOpenShadowRoots();
      for (var r = 0; r < roots.length; r++) {
        if (typeof roots[r].elementsFromPoint === "function") {
          try { appendStack(roots[r].elementsFromPoint(clientX, clientY)); } catch (_e) {}
        } else if (typeof roots[r].elementFromPoint === "function") {
          try {
            var hit = roots[r].elementFromPoint(clientX, clientY);
            if (hit) appendStack([hit]);
          } catch (_e) {}
        }
      }
      if (typeof document.elementsFromPoint === "function") {
        try { appendStack(document.elementsFromPoint(clientX, clientY)); } catch (_e) {}
      }
      return out;
    }

    function createCat(isFriend) {
      var b = bounds();
      var startPos = { x: b.w * (isFriend ? 0.42 : 0.5), y: b.h * 0.5 };
      if (!isFriend && cfg.persistPosition && !isContained) {
        try {
          var saved = JSON.parse(global.localStorage.getItem(cfg.storageKey + ":pos") || "null");
          if (saved && Number.isFinite(saved.x) && Number.isFinite(saved.y)) {
            startPos.x = Math.max(16, Math.min(b.w - 16, saved.x));
            startPos.y = Math.max(16, Math.min(b.h - 16, saved.y));
          }
        } catch (_e) {}
      }

      var s = {
        isFriend: Boolean(isFriend),
        x: startPos.x,
        y: startPos.y,
        vx: 0,
        vy: 0,
        mx: startPos.x,
        my: startPos.y,
        frameCount: 0,
        idleTime: 0,
        idleAnim: null,
        idleAnimFrame: 0,
        rotation: 0,
        freerun: false,
        freerunTimer: 0,
        lastState: "idle",
        soundCooldown: 0,
        bubbleVisible: false,
        bubbleForced: false,
        bubbleTimer: 0,
        bubbleCooldown: 0,
        lastBubbleIdx: -1,
        loopPrevAngle: null,
        mouseCircleWinding: 0,
        typingNap: false,
        held: false,
        perchTarget: null,
        focusTarget: null,
        grab: null,
        errand: null,
        errandCooldown: 50,
        bedRest: null,
        widgetPerch: null,
        sayRequest: null,
        season: null,
        seasonCheckedFrame: -Infinity,
        seasonKey: "",
        mood: { speed: 1, freerun: 1, idle: 1 },
        moodCheckedFrame: -Infinity,
        affection: cfg.affectionCount || 0,
        affectionLoaded: false,
        soundAt: 0,
        flightRaf: 0,
        obstacles: [],
        lastObstacleScan: -Infinity,
      };

      var el = document.createElement("div");
      el.setAttribute("data-oneko-cat", isFriend ? "friend" : "primary");
      el.setAttribute("aria-hidden", "true");
      el.style.cssText = [
        "width:" + TILE + "px",
        "height:" + TILE + "px",
        "position:" + (isContained ? "absolute" : "fixed"),
        "pointer-events:none",
        "image-rendering:pixelated",
        "left:0",
        "top:0",
        "translate:" + Math.floor(s.x - TILE / 2) + "px " + Math.floor(s.y - TILE / 2) + "px",
        "z-index:" + cfg.zIndex,
        "background-repeat:no-repeat",
        "background-size:256px 128px",
        "background-position:-96px -96px",
        "transform-origin:center center",
      ].join(";");

      // Speech bubble
      var bubble = document.createElement("div");
      bubble.setAttribute("aria-hidden", "true");
      bubble.style.cssText = [
        "position:" + (isContained ? "absolute" : "fixed"),
        "pointer-events:none",
        "z-index:" + (cfg.zIndex + 1),
        "opacity:0",
        "transition:opacity 0.2s ease-out",
        "transform:translateX(-50%)",
        "display:flex",
        "flex-direction:column",
        "align-items:center",
      ].join(";");

      var bubbleText = document.createElement("div");
      bubbleText.style.cssText = [
        "padding:4px 8px",
        "border-radius:8px",
        "box-sizing:border-box",
        "font-size:10px",
        "line-height:1.25",
        "font-weight:600",
        "font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace",
        "color:var(--oneko-fg, var(--fg, #202124))",
        "background:var(--oneko-surface, var(--canvas-inset, #ffffff))",
        "border:1px solid var(--oneko-hairline, var(--border, rgba(128,128,128,0.28)))",
        "box-shadow:0 4px 12px rgba(0,0,0,0.12)",
        "max-width:160px",
        "width:max-content",
        "white-space:normal",
        "word-break:break-word",
      ].join(";");
      bubble.appendChild(bubbleText);

      var tailWrap = document.createElement("div");
      tailWrap.style.cssText = "position:relative;line-height:0;flex-shrink:0;";
      tailWrap.innerHTML = '<svg width="12" height="7" viewBox="0 0 12 7" overflow="visible" style="display:block"><path d="M 6 7 L 1.5 1.5 L 10.5 1.5 Z" fill="var(--oneko-surface, var(--canvas-inset, #ffffff))" stroke="var(--oneko-hairline, var(--border, rgba(128,128,128,0.28)))" stroke-width="1" stroke-linejoin="miter" style="paint-order:stroke fill"/></svg>';
      bubble.appendChild(tailWrap);

      var hatEl = null;
      var styleCache = {
        bgPos: "",
        transform: "",
        hatDisplay: "",
        hatTransform: "",
        skinUrl: "",
        opacity: "",
        filter: "",
        grabbable: null,
        position: "",
        bubbleTop: "",
        bubbleLeft: "",
        bubbleTransform: "",
        bubbleFlex: "",
        tailDisplay: "",
        tailCss: "",
      };
      var bubbleMeasure = { w: 100, h: 30, dirty: true };

      function setCatTransform(tr) {
        if (styleCache.transform === tr) return;
        styleCache.transform = tr;
        el.style.transform = tr;
      }

      container.appendChild(el);
      container.appendChild(bubble);

      function catScale() {
        return isFriend ? Math.max(0.5, cfg.scale / 2) : cfg.scale;
      }

      function applyVisuals() {
        var sc = catScale();
        setCatTransform("scale(" + sc + ") rotate(" + s.rotation + "deg)");
        var opStr = String(cfg.opacity);
        if (styleCache.opacity !== opStr) {
          styleCache.opacity = opStr;
          el.style.opacity = opStr;
        }
        var filterStr = cfg.hueRotate ? "hue-rotate(" + cfg.hueRotate + "deg)" : "";
        if (styleCache.filter !== filterStr) {
          styleCache.filter = filterStr;
          el.style.filter = filterStr;
        }
        var url = isFriend
          ? resolveSkinUrl("classic", "")
          : resolveSkinUrl(cfg.skin, cfg.spriteSrc);
        if (styleCache.skinUrl !== url) {
          styleCache.skinUrl = url;
          el.style.backgroundImage = 'url("' + url.replace(/"/g, '\\"') + '")';
        }
        var grabbableOn = !isFriend && cfg.grabbable && !cfg.paused;
        if (styleCache.grabbable !== grabbableOn) {
          styleCache.grabbable = grabbableOn;
          el.style.pointerEvents = grabbableOn ? "auto" : "none";
          el.style.cursor = grabbableOn ? "grab" : "";
          el.style.touchAction = grabbableOn ? "none" : "";
          el.removeAttribute("title");
        }
        if (!isFriend) wearHat();
        setSprite(s.lastSpriteName || "idle", s.lastSpriteFrame || 0);
        if (s.bubbleVisible && cfg.bubbleEnabled) positionBubble();
      }

      function setSprite(name, frame) {
        s.lastSpriteName = name;
        s.lastSpriteFrame = frame;
        var set = SPRITE_SETS[name];
        if (!set || !set.length) return;
        var sp = set[frame % set.length];
        var nextPos = (sp[0] * TILE) + "px " + (sp[1] * TILE) + "px";
        if (styleCache.bgPos !== nextPos) {
          styleCache.bgPos = nextPos;
          el.style.backgroundPosition = nextPos;
        }
        if (hatEl) {
          var anchor = HAT_ANCHORS[sp[0] + "," + sp[1]];
          if (!anchor) {
            if (styleCache.hatDisplay !== "none") {
              styleCache.hatDisplay = "none";
              hatEl.style.display = "none";
            }
          } else {
            if (styleCache.hatDisplay !== "") {
              styleCache.hatDisplay = "";
              hatEl.style.display = "";
            }
            var hatTr = "translate(" + (anchor[0] - Math.floor(HAT_WIDTH / 2)) + "px," + (anchor[1] - (HAT_HEIGHT - 1)) + "px)";
            if (styleCache.hatTransform !== hatTr) {
              styleCache.hatTransform = hatTr;
              hatEl.style.transform = hatTr;
            }
          }
        }
      }

      var RECENT_CAP = 18;
      var recentPhrases = [];
      try {
        var storedRecent = JSON.parse(global.localStorage.getItem(cfg.storageKey + ":recentPhrases") || "null");
        if (Array.isArray(storedRecent)) recentPhrases = storedRecent.slice(-RECENT_CAP);
      } catch (_e) {}

      function pickPool(pool) {
        if (!pool || !pool.length) return "";
        var fresh = [];
        for (var i = 0; i < pool.length; i++) {
          if (recentPhrases.indexOf(pool[i]) === -1) fresh.push(pool[i]);
        }
        var chosen;
        if (fresh.length) {
          chosen = fresh[Math.floor(Math.random() * fresh.length)];
        } else {
          // Pick the least recently used phrase in this pool
          var bestPos = Infinity;
          chosen = pool[0];
          for (var j = 0; j < pool.length; j++) {
            var pos = recentPhrases.lastIndexOf(pool[j]);
            if (pos < bestPos) { bestPos = pos; chosen = pool[j]; }
          }
        }
        var prevIdx = recentPhrases.indexOf(chosen);
        if (prevIdx !== -1) recentPhrases.splice(prevIdx, 1);
        recentPhrases.push(chosen);
        if (recentPhrases.length > RECENT_CAP) recentPhrases.shift();
        try {
          global.localStorage.setItem(cfg.storageKey + ":recentPhrases", JSON.stringify(recentPhrases));
        } catch (_e) {}
        return chosen;
      }

      function presentBubble(text, frames, forced) {
        if (isFriend) return;
        if (!forced && (!cfg.bubbleEnabled || (s.bubbleForced && s.bubbleVisible))) return;
        s.bubbleVisible = true;
        s.bubbleForced = Boolean(forced);
        s.bubbleTimer = frames;
        s.bubbleCooldown = 0;
        if (bubbleText.textContent !== text) {
          bubbleText.textContent = text;
          bubbleMeasure.dirty = true;
        }
        bubble.style.opacity = "1";
      }

      function hideBubble() {
        s.bubbleVisible = false;
        s.bubbleForced = false;
        bubble.style.opacity = "0";
        var asleep = s.idleAnim === "sleeping" || s.typingNap;
        s.bubbleCooldown = Math.round(cfg.bubbleCooldown * (asleep ? 2.2 : 1));
      }

      function positionBubble() {
        var b = bounds();
        var sc = catScale() * cfg.bubbleScale;
        if (bubbleMeasure.dirty) {
          bubbleMeasure.w = bubble.offsetWidth || bubbleText.offsetWidth || 100;
          bubbleMeasure.h = bubble.offsetHeight || 30;
          bubbleMeasure.dirty = false;
        }
        var bw = bubbleMeasure.w;
        var bh = bubbleMeasure.h;
        var margin = 6;
        var halfCat = (TILE * catScale()) / 2;
        var halfB = (bw * sc) / 2;
        var bTr = "translateX(-50%) scale(" + sc + ")";
        if (styleCache.bubbleTransform !== bTr) {
          styleCache.bubbleTransform = bTr;
          bubble.style.transform = bTr;
          bubble.style.transformOrigin = "top center";
        }
        // Slim container (such as #outer bottom bar): place bubble beside the cat instead of clipping over/under it
        if (b.h < bh * sc + halfCat * 2 + 12) {
          var sideGap = halfCat + halfB + 10;
          var placeRight = s.x + sideGap + halfB <= b.w - margin;
          var sideX = placeRight ? s.x + sideGap : Math.max(margin + halfB, s.x - sideGap);
          var midY = Math.max(2, Math.floor((b.h - bh * sc) / 2)) + "px";
          var sideLeft = Math.round(sideX) + "px";
          if (styleCache.bubbleTop !== midY) { styleCache.bubbleTop = midY; bubble.style.top = midY; }
          if (styleCache.bubbleLeft !== sideLeft) { styleCache.bubbleLeft = sideLeft; bubble.style.left = sideLeft; }
          if (styleCache.tailDisplay !== "none") { styleCache.tailDisplay = "none"; tailWrap.style.display = "none"; }
          return;
        }
        if (styleCache.tailDisplay !== "") { styleCache.tailDisplay = ""; tailWrap.style.display = ""; }
        var aboveY = Math.floor(s.y - halfCat - 8 - bh * sc);
        var belowY = Math.floor(s.y + halfCat + 8);
        var showBelow = cfg.bubblePlacement === "below" || (cfg.bubblePlacement === "auto" && aboveY < margin && s.y < b.h / 2);
        var topPx = Math.round(Math.max(margin, Math.min(b.h - margin - bh * sc, showBelow ? belowY : aboveY))) + "px";
        var flexDir = showBelow ? "column-reverse" : "column";
        var nextTailCss = showBelow
          ? "position:relative;line-height:0;flex-shrink:0;transform:scaleY(-1);margin-top:0;margin-bottom:-2px;"
          : "position:relative;line-height:0;flex-shrink:0;transform:none;margin-top:-2px;margin-bottom:0;";
        if (styleCache.bubbleTop !== topPx) { styleCache.bubbleTop = topPx; bubble.style.top = topPx; }
        if (styleCache.bubbleFlex !== flexDir) { styleCache.bubbleFlex = flexDir; bubble.style.flexDirection = flexDir; }
        if (styleCache.tailCss !== nextTailCss) { styleCache.tailCss = nextTailCss; tailWrap.style.cssText = nextTailCss; }
        var left = s.x;
        if (halfB * 2 > b.w - margin * 2) left = b.w / 2;
        else if (s.x - halfB < margin) left = margin + halfB;
        else if (s.x + halfB > b.w - margin) left = b.w - margin - halfB;
        var leftPx = Math.round(left) + "px";
        if (styleCache.bubbleLeft !== leftPx) { styleCache.bubbleLeft = leftPx; bubble.style.left = leftPx; }
      }

      function playSound(eventName) {
        if (isFriend || !cfg.meow || cfg.volume === 0 || document.hidden || s.soundCooldown > 0) return;
        var url = resolveSoundUrl(eventName);
        if (!url) return;
        s.soundCooldown = 20;
        audioPool.play(url, cfg.volume);
      }

      function bumpAffection() {
        s.affection = Math.min(MAX_AFFECTION, s.affection + 1);
        if (cfg.affection && !isFriend) {
          if (typeof opts.onAffection === "function") opts.onAffection(s.affection);
        }
        return s.affection;
      }

      function pet() {
        s.typingNap = false;
        s.freerun = false;
        s.idleAnim = null;
        s.idleAnimFrame = 0;
        s.idleTime = Math.max(s.idleTime, 1);
        var aff = bumpAffection();
        var pool = (s.widgetPerch && isOnigimonStageNode(s.widgetPerch.el) && Math.random() < 0.45)
          ? MESSAGES.onigimon
          : (cfg.affection && aff >= 5 ? MESSAGES.fondPet : MESSAGES.pet);
        presentBubble(pickPool(pool), cfg.bubbleDisplayFrames, false);
        playSound("pet");
        if (typeof opts.onPet === "function") opts.onPet({ affection: aff });
      }

      function wearHat() {
        var key = cfg.seasonal + ":" + cfg.birthday;
        if (s.seasonKey === key && s.frameCount - s.seasonCheckedFrame < CLOCK_CHECK_FRAMES) return;
        s.seasonKey = key;
        s.seasonCheckedFrame = s.frameCount;
        var nextSeason = resolveSeason(cfg.seasonal, cfg.birthday);
        if (nextSeason === s.season && (hatEl || !nextSeason)) return;
        s.season = nextSeason;
        if (hatEl && hatEl.parentNode) hatEl.parentNode.removeChild(hatEl);
        hatEl = null;
        styleCache.hatDisplay = "";
        styleCache.hatTransform = "";
        if (!nextSeason) return;
        hatEl = document.createElement("div");
        hatEl.setAttribute("data-oneko-hat", nextSeason);
        hatEl.style.cssText = "position:absolute;left:0;top:0;width:" + HAT_WIDTH + "px;height:" + HAT_HEIGHT + "px;pointer-events:none;display:none;";
        if (nextSeason === "birthday") {
          hatEl.style.backgroundImage = 'url("' + cfg.assetBase + 'birthday-hat.svg")';
          hatEl.style.backgroundSize = "contain";
        } else {
          hatEl.innerHTML = pixelArtSVG(HATS[nextSeason].rows, HATS[nextSeason].colors);
        }
        el.appendChild(hatEl);
      }

      function place(x, y) {
        var b = bounds();
        s.x = Math.max(16, Math.min(b.w - 16, x));
        s.y = Math.max(16, Math.min(b.h - 16, y));
        var position = Math.floor(s.x - TILE / 2) + "px " + Math.floor(s.y - TILE / 2) + "px";
        if (styleCache.position !== position) {
          styleCache.position = position;
          el.style.translate = position;
        }
      }

      var anchorRectCache = new global.WeakMap();
      var ANCHOR_RECT_TTL = 1000;

      function getCachedRect(target) {
        if (!target) return null;
        var now = global.performance ? global.performance.now() : Date.now();
        var cached = anchorRectCache.get(target);
        if (cached && cached.gen === anchorRectGen && (now - cached.ts) < ANCHOR_RECT_TTL) {
          return cached.rect;
        }
        var rect = target.getBoundingClientRect();
        anchorRectCache.set(target, { gen: anchorRectGen, ts: now, rect: rect });
        return rect;
      }

      function bedAnchor(bedEl) {
        var target = bedEl && document.body.contains(bedEl) ? bedEl : document.querySelector(BED_REST_SELECTOR);
        if (!target) return null;
        var br = getCachedRect(target);
        if (!br || br.width < 8 || br.height < 8) return null;
        return toLocal(br.left + br.width / 2, br.top + br.height * 0.44);
      }

      function syncBedUi(resting) {
        if (isFriend || isContained) return;
        var card = document.getElementById("oneko-bento-widget");
        if (!card) return;
        card.classList.toggle("is-resting", Boolean(resting));

      }

      function goToBed(bedEl, callOpts) {
        if (isFriend) return false;
        var o = callOpts || {};
        var target = bedEl && document.body.contains(bedEl) ? bedEl : document.querySelector(BED_REST_SELECTOR);
        var pt = target ? bedAnchor(target) : null;
        if (!target || !pt) {
          s.bedRest = null;
          syncBedUi(false);
          return false;
        }
        s.widgetPerch = null;
        s.errand = null;
        s.perchTarget = null;
        s.focusTarget = null;
        s.typingNap = false;
        s.held = false;
        s.freerun = false;
        s.bedRest = { el: target, arrived: Boolean(o.immediate) };
        cfg.restingInBed = true;
        if (o.immediate) {
          place(pt.x, pt.y);
          s.vx = 0;
          s.vy = 0;
          s.rotation = 0;
          setCatTransform("scale(" + catScale() + ") rotate(0deg)");
          s.idleAnim = cfg.sleepEnabled ? "sleeping" : "idle";
          s.idleAnimFrame = 0;
          s.idleTime = Math.max(s.idleTime, 1);
          syncBedUi(true);
          if (!o.silent) {
            presentBubble("Cozy bed!", cfg.bubbleDisplayFrames, false);
            playSound("sleeping");
          }
        } else {
          s.idleAnim = null;
          s.idleAnimFrame = 0;
          syncBedUi(true);
          if (!o.silent) {
            presentBubble("Going to bed...", cfg.bubbleDisplayFrames, false);
            playSound("pet");
          }
        }
        if (typeof opts.onRestChange === "function") opts.onRestChange(true);
        return true;
      }

      function wakeFromBed(callOpts) {
        if (isFriend) return;
        var o = callOpts || {};
        var wasResting = Boolean(s.bedRest);
        cfg.restingInBed = false;
        s.bedRest = null;
        s.widgetPerch = null;
        if (s.idleAnim === "sleeping") {
          s.idleAnim = null;
          s.idleAnimFrame = 0;
        }
        syncBedUi(false);
        if (wasResting && !o.silent) {
          presentBubble("Ready to play!", cfg.bubbleDisplayFrames, false);
          playSound("pet");
        }
        if (wasResting && typeof opts.onRestChange === "function") opts.onRestChange(false);
      }

      function perchOnOuter(posOpts) {
        if (isFriend) return false;
        var o = posOpts || {};
        var outerEl = document.getElementById("outer") || document.body;
        if (!outerEl || !outerEl.getBoundingClientRect) return false;
        var wr = outerEl.getBoundingClientRect();
        if (!wr || wr.width < 40 || wr.height < 20) return false;
        var sc = catScale();
        var rawX = Number.isFinite(o.x)
          ? o.x - wr.left
          : (Number.isFinite(o.xRatio) ? o.xRatio * wr.width : wr.width * 0.5);
        var rawY = Number.isFinite(o.y) ? o.y - wr.top : wr.height * 0.5;
        var padY = Math.min(14, Math.max(8, wr.height * 0.25));
        var offX = Math.max(16, Math.min(Math.max(16, wr.width - 16), rawX));
        var offY = Math.max(padY, Math.min(Math.max(padY, wr.height - padY), rawY));
        s.bedRest = null;
        s.errand = null;
        s.perchTarget = null;
        s.focusTarget = null;
        s.typingNap = false;
        s.freerun = false;
        s.widgetPerch = { el: outerEl, selector: outerEl.id === "outer" ? "#outer" : "", offsetX: offX, offsetY: offY };
        s.grab = null;
        s.vx = 0;
        s.vy = 0;
        s.rotation = 0;
        place(wr.left + offX, wr.top + offY);
        setCatTransform("scale(" + sc + ") rotate(0deg)");
        s.idleAnim = cfg.sleepEnabled ? "sleeping" : "idle";
        s.idleAnimFrame = 0;
        s.idleTime = Math.max(s.idleTime, 1);
        if (!o.silent) {
          presentBubble("Comfy answer bar!", cfg.bubbleDisplayFrames, false);
          playSound("pet");
        }
        return true;
      }

      function isNodeAlive(node) {
        if (!node) return false;
        if ("isConnected" in node) return Boolean(node.isConnected);
        return document.body.contains(node);
      }

      function queryAllDeep(selector) {
        var out = [];
        var seen = new Set();
        function appendList(list) {
          if (!list) return;
          for (var i = 0; i < list.length; i++) {
            if (!seen.has(list[i])) {
              seen.add(list[i]);
              out.push(list[i]);
            }
          }
        }
        try { appendList(document.querySelectorAll(selector)); } catch (_e) {}
        var roots = collectOpenShadowRoots();
        for (var r = 0; r < roots.length; r++) {
          try { appendList(roots[r].querySelectorAll(selector)); } catch (_e) {}
        }
        return out;
      }

      function queryFirstDeep(selector) {
        try {
          var first = document.querySelector(selector);
          if (first) return first;
        } catch (_e) {}
        var roots = collectOpenShadowRoots();
        for (var r = 0; r < roots.length; r++) {
          try {
            var hit = roots[r].querySelector(selector);
            if (hit) return hit;
          } catch (_e) {}
        }
        return null;
      }

      function isOnigimonStageNode(node) {
        return Boolean(node && node.classList && (node.classList.contains("oh-stage") || node.classList.contains("oh-bar") || node.classList.contains("oh-collapsed-pill")));
      }

      function isEligibleWidgetNode(node) {
        if (!node || node === el || node === bubble || el.contains(node) || bubble.contains(node)) return false;
        if (node.id === "oneko-bento-widget" || (node.closest && node.closest("#oneko-bento-widget"))) return false;
        if (node.querySelector && node.querySelector("#oneko-bento-widget")) return false;
        if (node.closest && (node.closest(".onigiri-menu-title") || node.closest(".onigiri-widget-title"))) return false;
        if (node.classList && (node.classList.contains("onigiri-menu-title") || node.classList.contains("onigiri-widget-title"))) return false;
        var isOuter = node.id === "outer" || Boolean(node.matches && node.matches("#outer"));
        var isStage = isOnigimonStageNode(node);
        var minH = (isOuter || isStage) ? 20 : 40;
        var r = node.getBoundingClientRect ? node.getBoundingClientRect() : null;
        if (!r || r.width < 40 || r.height < minH || r.bottom <= 0 || r.top >= (global.innerHeight || 800)) return false;
        if (typeof global.getComputedStyle === "function") {
          try {
            var cs = global.getComputedStyle(node);
            if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity || "1") <= 0.02) return false;
            var hasBorder = parseFloat(cs.borderTopWidth || "0") > 0 && cs.borderTopStyle !== "none";
            var bg = cs.backgroundColor || "";
            var hasBg = bg !== "" && bg !== "transparent" && bg !== "rgba(0, 0, 0, 0)";
            if (!isOuter && !isStage && !hasBorder && !hasBg && !node.matches("#outer,.oh-stage,.oh-bar,.oh-collapsed-pill,[data-oneko-widget-surface],.stat-card,.sidebar-left")) {
              return false;
            }
          } catch (_e) {}
        }
        return true;
      }

      function resolveVisualWidgetBox(node) {
        if (!node) return null;
        if (node.classList && node.classList.contains("oh-stage") && node.querySelector) {
          var innerStage = node.querySelector(".oh-bar, .oh-collapsed-pill");
          if (innerStage && isEligibleWidgetNode(innerStage)) return innerStage;
        }
        if (isEligibleWidgetNode(node)) return node;
        if (node.children) {
          for (var i = 0; i < node.children.length; i++) {
            if (isEligibleWidgetNode(node.children[i])) return node.children[i];
          }
        }
        return null;
      }

      function findDropTarget(clientX, clientY) {
        if (isContained) return null;
        var stack = elementsFromPointDeep(clientX, clientY);
        for (var i = 0; i < stack.length; i++) {
          var node = stack[i];
          if (!node || node === el || node === bubble || el.contains(node) || bubble.contains(node)) continue;
          if (node.closest) {
            var rest = node.closest(BED_REST_SELECTOR) || node.closest("#oneko-bento-widget");
            if (rest) {
              var bedNode = document.querySelector(BED_REST_SELECTOR) || rest;
              return { kind: "bed", el: bedNode };
            }
          }
        }

        // 1) Priority magnetic snap to top borders of visible Onigiri widgets & Onigimon stage near paws or cursor
        var sc = catScale();
        var footY = s.y + 11 * sc;
        var candidates = queryAllDeep(ONIGIRI_WIDGET_SELECTOR);
        var bestEdge = null;
        var bestEdgeDist = 24;
        for (var ci = 0; ci < Math.min(candidates.length, 60); ci++) {
          var card = resolveVisualWidgetBox(candidates[ci]);
          if (!card) continue;
          var r = card.getBoundingClientRect();
          if (clientX >= r.left - 8 && clientX <= r.right + 8) {
            var dy = Math.min(Math.abs(footY - r.top), Math.abs(clientY - r.top));
            if (dy <= bestEdgeDist) {
              bestEdgeDist = dy;
              bestEdge = card;
            }
          }
        }
        if (bestEdge) {
          return { kind: "widget-edge", el: bestEdge };
        }

        // 2) Fallback: released inside a visible widget card or Onigimon bar body
        for (var j = 0; j < stack.length; j++) {
          var n2 = stack[j];
          if (!n2 || n2 === el || n2 === bubble || el.contains(n2) || bubble.contains(n2)) continue;
          if (n2.closest) {
            var w = n2.closest(ONIGIRI_WIDGET_SELECTOR);
            var resolved = resolveVisualWidgetBox(w);
            if (resolved) return { kind: "widget", el: resolved };
          }
        }
        return null;
      }

      function scanObstacles() {
        if (!cfg.avoidObstacles || isContained || s.frameCount - s.lastObstacleScan < 40) return;
        s.lastObstacleScan = s.frameCount;
        var nodes = queryAllDeep(ONIGIRI_WIDGET_SELECTOR + ', [data-oneko-obstacle], [data-oneko-zone="avoid"]');
        var list = [];
        var max = Math.min(nodes.length, 60);
        for (var i = 0; i < max; i++) {
          var node = resolveVisualWidgetBox(nodes[i]) || nodes[i];
          if (node === el || node.contains(el)) continue;
          var r = node.getBoundingClientRect();
          if (r.width > 12 && r.height > 12 && r.bottom > 0 && r.top < (global.innerHeight || 800)) {
            list.push({ left: r.left - 12, top: r.top - 12, right: r.right + 12, bottom: r.bottom + 12 });
          }
        }
        s.obstacles = list;
      }

      function avoidObstacleStep(from, proposed) {
        if (!s.obstacles.length) return proposed;
        for (var i = 0; i < s.obstacles.length; i++) {
          var r = s.obstacles[i];
          if (proposed.x > r.left && proposed.x < r.right && proposed.y > r.top && proposed.y < r.bottom) {
            // Slide along nearest edge so the cat walks around widgets smoothly.
            var dl = Math.abs(proposed.x - r.left);
            var dr = Math.abs(r.right - proposed.x);
            var dt = Math.abs(proposed.y - r.top);
            var db = Math.abs(r.bottom - proposed.y);
            var min = Math.min(dl, dr, dt, db);
            if (min === dl) return { x: r.left, y: proposed.y };
            if (min === dr) return { x: r.right, y: proposed.y };
            if (min === dt) return { x: proposed.x, y: r.top };
            return { x: proposed.x, y: r.bottom };
          }
        }
        return proposed;
      }

      function updateBubbleFrame() {
        if (s.sayRequest) {
          presentBubble(s.sayRequest.text, s.sayRequest.frames, true);
          s.sayRequest = null;
        }
        if (!cfg.bubbleEnabled && !s.bubbleForced) {
          if (s.bubbleVisible) hideBubble();
          return;
        }
        if (s.bubbleVisible) {
          positionBubble();
          s.bubbleTimer--;
          if (s.bubbleTimer <= 0) hideBubble();
          return;
        }
        if (s.bubbleCooldown > 0) {
          s.bubbleCooldown--;
          return;
        }
        var isSleeping = s.idleAnim === "sleeping" || s.typingNap;
        var idleFrames = Math.max(1, Math.round(cfg.idleThreshold / 100));
        var idleRate = cfg.bubbleChance * (isSleeping ? 0.025 : 0.08);
        var moveRate = cfg.bubbleChance * 0.006 * (Math.abs(s.mouseCircleWinding) >= MOUSE_LOOP_WINDING_TRIGGER ? 4.2 : 1);
        var trigger = isSleeping
          ? (s.idleTime > idleFrames && Math.random() < idleRate)
          : ((s.idleTime > idleFrames && Math.random() < idleRate) || (s.idleTime === 0 && Math.random() < moveRate));
        if (!trigger) return;

        var msg;
        if (isSleeping) msg = pickPool(MESSAGES.sleeping);
        else if (cfg.thoughts.length) msg = pickPool(cfg.thoughts);
        else if (s.idleAnim === "tired") msg = pickPool(MESSAGES.tired);
        else if (s.idleAnim === "scratchSelf") msg = pickPool(MESSAGES.scratchSelf);
        else if (s.idleAnim === "alert") msg = pickPool(MESSAGES.alert);
        else if (s.idleAnim && s.idleAnim.indexOf("scratchWall") === 0) msg = pickPool(MESSAGES.wall);
        else if (MESSAGES.seasons[s.season] && Math.random() < 0.3) msg = pickPool(MESSAGES.seasons[s.season]);
        else if (cfg.contextThoughts.length && Math.random() < 0.45) msg = pickPool(cfg.contextThoughts);
        else if (s.idleTime > 0) msg = pickPool(MESSAGES.idle);
        else if (Math.abs(s.mouseCircleWinding) >= MOUSE_LOOP_WINDING_TRIGGER) msg = pickPool(MESSAGES.circle);
        else msg = pickPool(MESSAGES.moving);

        presentBubble(msg, cfg.bubbleDisplayFrames, false);
        positionBubble();
      }

      function pickTarget() {
        if (isFriend && packCats[0]) {
          return { x: packCats[0].s.x, y: packCats[0].s.y };
        }
        if (s.errand && s.errand.kind === "treat") {
          return { x: s.errand.treat.x, y: s.errand.treat.y };
        }
        if (s.bedRest) {
          var bedPt = bedAnchor(s.bedRest.el);
          if (bedPt) return bedPt;
        }
        if (s.widgetPerch && s.widgetPerch.el && isNodeAlive(s.widgetPerch.el)) {
          var wr = getCachedRect(s.widgetPerch.el);
          return toLocal(wr.left + s.widgetPerch.offsetX, wr.top + s.widgetPerch.offsetY);
        }
        if (s.errand && s.errand.kind === "box") {
          var br = getCachedRect(s.errand.el);
          var pt = toLocal(br.left + br.width / 2, br.top + br.height / 2);
          return pt;
        }
        if (!cfg.followCursor || s.typingNap || s.held) return { x: s.x, y: s.y };
        return s.perchTarget || s.focusTarget || { x: s.mx, y: s.my };
      }

      function chooseErrand() {
        if (s.errand && s.errand.kind === "treat" && s.errand.treat.eaten) s.errand = null;
        if (isFriend || s.grab || s.bedRest || s.widgetPerch || s.typingNap || s.held) return;
        if (treats.length) {
          var best = null;
          var bestD = Infinity;
          for (var i = 0; i < treats.length; i++) {
            var d = Math.hypot(treats[i].x - s.x, treats[i].y - s.y);
            if (d < bestD) { bestD = d; best = treats[i]; }
          }
          if (best && (!s.errand || s.errand.kind !== "treat")) {
            s.idleAnim = null;
            s.errand = { kind: "treat", treat: best, frames: 0 };
            return;
          }
        }
        if (s.errand || !cfg.followCursor || cfg.laserPointer || s.perchTarget || isContained) return;
        if (--s.errandCooldown > 0) return;
        s.errandCooldown = ERRAND_CHECK_FRAMES;
        if (s.idleTime === 0 || Math.random() >= ERRAND_CHANCE) return;
        var boxes = document.querySelectorAll("[data-oneko-box]");
        if (boxes.length) {
          var box = boxes[Math.floor(Math.random() * boxes.length)];
          var rect = box.getBoundingClientRect();
          if (rect.width > 24 && rect.height > 20 && rect.top >= 0 && rect.bottom <= (global.innerHeight || 800)) {
            s.errand = { kind: "box", el: box, frames: 0, arrived: false };
          }
        }
      }

      function tickErrand() {
        if (!s.errand) return;
        var pt = pickTarget();
        var d = Math.hypot(pt.x - s.x, pt.y - s.y);
        var arrived = d < 16 || (s.idleTime > 2 && d < 52);
        if (s.errand.kind === "treat") {
          if (arrived) {
            removeTreat(s.errand.treat);
            var aff = bumpAffection();
            presentBubble(pickPool(MESSAGES.treat), cfg.bubbleDisplayFrames, false);
            playSound("eat");
            if (typeof opts.onTreat === "function") opts.onTreat({ affection: aff });
            s.errand = null;
          } else if (++s.errand.frames > 240) {
            s.errand = null;
          }
        } else if (s.errand.kind === "box") {
          if (!s.errand.arrived) {
            if (arrived) {
              s.errand.arrived = true;
              s.errand.frames = 0;
              presentBubble(pickPool(MESSAGES.box), cfg.bubbleDisplayFrames, false);
              if (cfg.sleepEnabled) {
                s.idleAnim = "sleeping";
                s.idleAnimFrame = 0;
              }
            } else if (++s.errand.frames > 100) {
              s.errand = null;
              s.errandCooldown = ERRAND_REST_FRAMES;
            }
          } else if (++s.errand.frames > BOX_NAP_FRAMES) {
            s.errand = null;
            s.errandCooldown = ERRAND_REST_FRAMES;
          }
        }
      }

      function tickFrame() {
        s.frameCount++;
        if (s.soundCooldown > 0) s.soundCooldown--;
        s.mouseCircleWinding *= MOUSE_LOOP_WINDING_DECAY;

        if (!isFriend) {
          wearHat();
          if (!cfg.timeOfDay) {
            s.mood = { speed: 1, freerun: 1, idle: 1 };
          } else if (s.frameCount - s.moodCheckedFrame >= CLOCK_CHECK_FRAMES) {
            s.mood = moodForHour(new Date().getHours());
            s.moodCheckedFrame = s.frameCount;
          }
          if (cfg.affection && !s.affectionLoaded) {
            s.affectionLoaded = true;
            try {
              var lastGreet = Number(global.localStorage.getItem(cfg.storageKey + ":lastGreeting") || "0");
              var isRestingNow = s.idleAnim === "sleeping" || Boolean(s.bedRest) || Boolean(s.widgetPerch) || s.typingNap || cfg.restingInBed || isOuterDock;
              if (cfg.bubbleEnabled && !isRestingNow && (!lastGreet || Date.now() - lastGreet >= GREETING_GAP_MS)) {
                var tier = s.affection >= 15 ? 3 : s.affection >= 5 ? 2 : s.affection >= 1 ? 1 : 0;
                s.sayRequest = { text: pickPool(MESSAGES.greetings[tier]), frames: cfg.bubbleDisplayFrames };
                global.localStorage.setItem(cfg.storageKey + ":lastGreeting", String(Date.now()));
              }
            } catch (_e) {}
          }
          chooseErrand();
        }

        if (s.typingNap && cfg.sleepEnabled && s.idleAnim !== "sleeping") {
          s.freerun = false;
          s.idleAnim = "sleeping";
          s.idleAnimFrame = 0;
          s.idleTime = Math.max(s.idleTime, 1);
        }

        updateBubbleFrame();

        if (s.grab) {
          s.idleAnim = null;
          s.freerun = false;
          if (s.grab.phase === "landed") {
            setSprite("idle", 0);
            s.idleTime = Math.max(s.idleTime, 1);
            if (--s.grab.frames <= 0) s.grab = null;
          } else {
            setSprite("alert", 0);
            s.idleTime = 0;
          }
          return;
        }

        if (s.bedRest && (!s.bedRest.el || !document.body.contains(s.bedRest.el))) {
          var reboundBed = document.querySelector(BED_REST_SELECTOR);
          if (reboundBed) s.bedRest.el = reboundBed;
          else wakeFromBed({ silent: true });
        }
        if (s.widgetPerch && (!s.widgetPerch.el || !isNodeAlive(s.widgetPerch.el))) {
          var reboundTarget = s.widgetPerch.selector ? queryFirstDeep(s.widgetPerch.selector) : null;
          if (reboundTarget) s.widgetPerch.el = resolveVisualWidgetBox(reboundTarget) || reboundTarget;
          else s.widgetPerch = null;
        }

        var pinnedRest = Boolean((s.bedRest && s.bedRest.arrived) || s.widgetPerch);
        var target = pickTarget();
        var dx = target.x - s.x;
        var dy = target.y - s.y;
        var dist = Math.hypot(dx, dy);
        var stopDist = isFriend
          ? Math.max(cfg.followDistance, TILE * cfg.scale)
          : (s.bedRest || s.errand || s.perchTarget ? Math.min(cfg.followDistance, 8) : cfg.followDistance);

        if (pinnedRest && !(s.errand && s.errand.kind === "treat")) {
          if (dist > 2) place(target.x, target.y);
          s.vx = 0;
          s.vy = 0;
          s.freerun = false;
          s.rotation = 0;
          setCatTransform("scale(" + catScale() + ") rotate(0deg)");
          if (!s.idleAnim) {
            s.idleAnim = cfg.sleepEnabled ? "sleeping" : "idle";
            s.idleAnimFrame = 0;
          }
          dist = 0;
        } else if (s.bedRest && !s.bedRest.arrived && dist <= Math.max(10, stopDist)) {
          s.bedRest.arrived = true;
          place(target.x, target.y);
          s.vx = 0;
          s.vy = 0;
          s.idleAnim = cfg.sleepEnabled ? "sleeping" : "idle";
          s.idleAnimFrame = 0;
          syncBedUi(true);
          presentBubble("Cozy bed!", cfg.bubbleDisplayFrames, false);
          playSound("sleeping");
          dist = 0;
        }

        if (dist > stopDist && !s.typingNap && !s.held && !pinnedRest) {
          if (s.idleAnim && !(s.errand && s.errand.kind === "box" && s.errand.arrived)) {
            s.idleAnim = null;
            s.idleAnimFrame = 0;
            s.idleTime = 0;
          }
        }

        if (!cfg.sleepEnabled && (s.idleAnim === "sleeping" || s.idleAnim === "tired")) {
          s.idleAnim = null;
          s.idleAnimFrame = 0;
          s.idleTime = 0;
        }

        if (s.idleAnim) {
          var sprites = SPRITE_SETS[s.idleAnim] || SPRITE_SETS.idle;
          var baseDur = IDLE_DURATIONS[s.idleAnim] || sprites.length * 8;
          var dur = Math.max(1, Math.round(baseDur / cfg.animationSpeed));
          var perFrame = Math.max(1, Math.floor(dur / sprites.length));
          var idx = Math.floor(s.idleAnimFrame / perFrame) % sprites.length;
          setSprite(s.idleAnim, idx);
          if (s.rotation !== 0) {
            s.rotation = 0;
            setCatTransform("scale(" + catScale() + ") rotate(0deg)");
          }
          s.idleAnimFrame++;
          if (s.idleAnimFrame >= dur && s.idleAnim !== "sleeping") {
            s.idleAnim = null;
            s.idleAnimFrame = 0;
          }
          tickErrand();
          reportState(dist);
          return;
        }

        if (dist < stopDist || !cfg.followCursor || s.typingNap || s.held) {
          setSprite("idle", s.frameCount);
          if (s.rotation !== 0) {
            s.rotation = 0;
            setCatTransform("scale(" + catScale() + ") rotate(0deg)");
          }
          s.vx *= 0.5;
          s.vy *= 0.5;
          s.idleTime++;
          s.freerun = false;
          var threshold = Math.max(1, Math.round((cfg.idleThreshold * s.mood.idle) / 100));
          if (s.idleTime >= threshold && Math.random() < 0.1) {
            s.idleAnimFrame = 0;
            if (cfg.sleepEnabled && s.idleTime > threshold * 3) {
              s.idleAnim = "sleeping";
            } else {
              var b = bounds();
              var pool = ["scratchSelf"];
              if (cfg.sleepEnabled) pool.push("tired");
              if (s.x <= 18) pool.push("scratchWallW");
              if (s.x >= b.w - 18) pool.push("scratchWallE");
              if (s.y <= 18) pool.push("scratchWallN");
              if (s.y >= b.h - 18) pool.push("scratchWallS");
              s.idleAnim = pool[Math.floor(Math.random() * pool.length)];
            }
          }
        } else {
          if (!s.freerun && !s.errand && Math.random() < cfg.freerunChance * s.mood.freerun) {
            s.freerun = true;
            s.freerunTimer = cfg.freerunDuration;
            presentBubble(pickPool(MESSAGES.freerun), cfg.freerunDuration, false);
          } else if (s.freerun && --s.freerunTimer <= 0) {
            s.freerun = false;
          }
          scanObstacles();
          var curSpeed = cfg.speed * s.mood.speed;
          s.vx += ((dx / dist) * curSpeed - s.vx) * STEER_LERP;
          s.vy += ((dy / dist) * curSpeed - s.vy) * STEER_LERP;
          var vmag = Math.hypot(s.vx, s.vy);
          var maxV = curSpeed * MAX_VEL_FACTOR;
          if (vmag > maxV) {
            s.vx = (s.vx / vmag) * maxV;
            s.vy = (s.vy / vmag) * maxV;
            vmag = maxV;
          }
          var b = bounds();
          var proposed = {
            x: Math.max(16, Math.min(b.w - 16, s.x + s.vx)),
            y: Math.max(16, Math.min(b.h - 16, s.y + s.vy)),
          };
          var safe = (s.freerun || s.bedRest) ? proposed : avoidObstacleStep({ x: s.x, y: s.y }, proposed);
          place(safe.x, safe.y);
          var angle = Math.atan2(s.vy, s.vx) * (180 / Math.PI);
          var dir = "E";
          if (angle >= 157.5 || angle < -157.5) dir = "W";
          else {
            for (var ri = 0; ri < DIRECTION_RANGES.length; ri++) {
              if (angle >= DIRECTION_RANGES[ri].min && angle < DIRECTION_RANGES[ri].max) {
                dir = DIRECTION_RANGES[ri].dir;
                break;
              }
            }
          }
          setSprite(dir, s.frameCount);
          if (vmag > 0.5 && cfg.rotationAmount > 0) {
            s.rotation = (angle / 180) * cfg.rotationAmount;
          } else {
            s.rotation = 0;
          }
          setCatTransform("scale(" + catScale() + ") rotate(" + s.rotation + "deg)");
          s.idleTime = 0;
        }

        tickErrand();
        reportState(dist);
      }

      function reportState(dist) {
        var activity = s.grab && s.grab.phase !== "landed"
          ? "alert"
          : s.freerun
            ? "freerun"
            : s.idleAnim || (s.idleTime > 0 ? "idle" : "moving");
        if (activity !== s.lastState) {
          s.lastState = activity;
          playSound(activity.indexOf("scratchWall") === 0 ? "scratchWall" : activity);
          if (!isFriend && typeof opts.onStateChange === "function") opts.onStateChange(activity);
        }
        if (!isFriend) {
          if (activity === "idle" && s.idleTime > 0 && s.idleTime % 60 === 0) playSound("idle");
          else if (activity === "sleeping" && s.frameCount % 100 === 0) playSound("sleeping");
          else if (activity === "moving" && s.frameCount % 80 === 0) playSound("moving");
          if (typeof opts.onLiveTick === "function") {
            opts.onLiveTick({
              state: activity,
              posX: Math.round(s.x),
              posY: Math.round(s.y),
              velMag: Number(Math.hypot(s.vx, s.vy).toFixed(1)),
              idleTime: s.idleTime,
              distToMouse: Math.round(dist),
              frameCount: s.frameCount,
              freerunActive: s.freerun,
              bubbleVisible: s.bubbleVisible,
              affection: s.affection,
            });
          }
        }
      }

      // Grab & toss interaction on cat element
      function onCatDown(ev) {
        if (isFriend || !cfg.grabbable || ev.button > 0 || cfg.paused) return;
        ev.preventDefault();
        ev.stopPropagation();
        if (el.setPointerCapture) try { el.setPointerCapture(ev.pointerId); } catch (_e) {}
        global.cancelAnimationFrame(s.flightRaf);
        s.typingNap = false;
        s.freerun = false;
        s.idleAnim = null;
        var pt = toLocal(ev.clientX, ev.clientY);
        s.grab = {
          phase: "held",
          samples: [{ x: pt.x, y: pt.y, t: ev.timeStamp }],
          startT: ev.timeStamp,
          travel: 0,
        };
        el.style.cursor = "grabbing";
        setSprite("alert", 0);
        s.rotation = 0;
        el.style.transform = "scale(" + catScale() + ") rotate(0deg)";
      }

      function onCatMove(ev) {
        if (!s.grab || s.grab.phase !== "held") return;
        var pt = toLocal(ev.clientX, ev.clientY);
        var prev = s.grab.samples[s.grab.samples.length - 1];
        s.grab.travel += Math.hypot(pt.x - prev.x, pt.y - prev.y);
        if (s.grab.travel >= 6) {
          if (s.bedRest) wakeFromBed({ silent: true });
          s.widgetPerch = null;
        }
        s.grab.samples.push({ x: pt.x, y: pt.y, t: ev.timeStamp });
        if (s.grab.samples.length > 8) s.grab.samples.shift();
        place(pt.x, pt.y);
        s.mx = pt.x;
        s.my = pt.y;
        if (s.grab.travel > 40 && !s.bubbleVisible && Math.random() < 0.02) {
          presentBubble(pickPool(MESSAGES.held), cfg.bubbleDisplayFrames, false);
        }
      }

      function landCat(hard) {
        global.cancelAnimationFrame(s.flightRaf);
        s.flightRaf = 0;
        s.grab = { phase: "landed", frames: 8 };
        s.vx = 0;
        s.vy = 0;
        s.rotation = 0;
        el.style.transform = "scale(" + catScale() + ") rotate(0deg)";
        presentBubble(pickPool(hard ? MESSAGES.tossHard : MESSAGES.tossSoft), cfg.bubbleDisplayFrames, false);
        playSound(hard ? "hiss" : "pet");
      }

      function onCatUp(ev) {
        if (!s.grab || s.grab.phase !== "held") return;
        el.style.cursor = "grab";
        if (s.grab.travel < 6 && ev.timeStamp - s.grab.startT < 500) {
          s.grab = null;
          pet();
          return;
        }
        var pt = toLocal(ev.clientX, ev.clientY);
        var recent = s.grab.samples.filter(function (sm) { return ev.timeStamp - sm.t < 100; });
        var first = recent[0] || s.grab.samples[s.grab.samples.length - 1];
        var elapsed = Math.max(16, ev.timeStamp - first.t);
        var vx = (pt.x - first.x) / elapsed;
        var vy = (pt.y - first.y) / elapsed;
        var sp = Math.hypot(vx, vy);
        if (sp > MAX_TOSS_SPEED) {
          vx = (vx / sp) * MAX_TOSS_SPEED;
          vy = (vy / sp) * MAX_TOSS_SPEED;
        }
        if (isOuterDock) {
          if (ev.clientY < -2 && typeof opts.onUndockBottom === "function") {
            s.grab = null;
            opts.onUndockBottom({
              x: ev.clientX,
              width: global.innerWidth || 800,
              yDelta: ev.clientY,
            });
            return;
          }
          perchOnOuter({ x: ev.clientX, y: ev.clientY, silent: true });
          if (typeof opts.onOuterMove === "function") {
            opts.onOuterMove({
              x: ev.clientX,
              width: global.innerWidth || 800,
              y: Math.max(0, ev.clientY),
            });
          }
          return;
        }
        if (sp < 0.25) {
          var dropTarget = findDropTarget(ev.clientX, ev.clientY);
          if (dropTarget && dropTarget.kind === "bed") {
            s.grab = null;
            goToBed(dropTarget.el, { immediate: true });
            return;
          }
          if (dropTarget && (dropTarget.kind === "widget-edge" || dropTarget.kind === "widget")) {
            var wr = dropTarget.el.getBoundingClientRect();
            var sc = catScale();
            var snapEdge = dropTarget.kind === "widget-edge" || Math.abs(ev.clientY - wr.top) <= 22;
            var offX = Math.max(16, Math.min(Math.max(16, wr.width - 16), ev.clientX - wr.left));
            var offY = snapEdge
              ? -(11 * sc)
              : Math.max(14, Math.min(Math.max(14, wr.height - 14), ev.clientY - wr.top));
            var onStage = isOnigimonStageNode(dropTarget.el);
            s.widgetPerch = {
              el: dropTarget.el,
              selector: dropTarget.el.id === "outer" ? "#outer" : (onStage ? ".oh-bar,.oh-collapsed-pill,.oh-stage" : ""),
              offsetX: offX,
              offsetY: offY,
            };
            s.grab = null;
            s.vx = 0;
            s.vy = 0;
            s.rotation = 0;
            place(wr.left + offX, wr.top + offY);
            setCatTransform("scale(" + sc + ") rotate(0deg)");
            s.idleAnim = cfg.sleepEnabled ? "sleeping" : "idle";
            s.idleAnimFrame = 0;
            s.idleTime = Math.max(s.idleTime, 1);
            var perchLine = dropTarget.el.id === "outer"
              ? "Comfy answer bar!"
              : (onStage ? pickPool(MESSAGES.onigimon) : "Comfy widget perch!");
            presentBubble(perchLine, cfg.bubbleDisplayFrames, false);
            playSound("pet");
            return;
          }
          if (!isContained && ev.clientY >= (global.innerHeight || 600) - 4 && typeof opts.onDockBottom === "function") {
            opts.onDockBottom({
              x: ev.clientX,
              width: global.innerWidth || 800,
              y: Math.max(0, ev.clientY - (global.innerHeight || 600)),
            });
          }
          landCat(false);
          return;
        }
        if (!isContained && sp < 0.35 && ev.clientY >= (global.innerHeight || 600) - 4 && typeof opts.onDockBottom === "function") {
          opts.onDockBottom({
            x: ev.clientX,
            width: global.innerWidth || 800,
            y: Math.max(0, ev.clientY - (global.innerHeight || 600)),
          });
        }
        var hard = sp > HARD_TOSS_SPEED;
        s.grab = { phase: "flying" };
        var last = performance.now();
        var spin = 0;
        function flyStep(now) {
          if (destroyed || !s.grab || s.grab.phase !== "flying") return;
          var dt = Math.min(50, now - last);
          last = now;
          if (!cfg.paused) {
            var b = bounds();
            var nx = s.x + vx * dt;
            var ny = s.y + vy * dt;
            if (nx < 16 || nx > b.w - 16) { vx *= -0.5; nx = Math.max(16, Math.min(b.w - 16, nx)); }
            if (ny < 16 || ny > b.h - 16) { vy *= -0.5; ny = Math.max(16, Math.min(b.h - 16, ny)); }
            place(nx, ny);
            var drag = Math.exp(-dt / 260);
            vx *= drag;
            vy *= drag;
            spin += vx * dt * 0.9;
            setCatTransform("scale(" + catScale() + ") rotate(" + spin + "deg)");
          }
          if (Math.hypot(vx, vy) < 0.06) landCat(hard);
          else s.flightRaf = global.requestAnimationFrame(flyStep);
        }
        s.flightRaf = global.requestAnimationFrame(flyStep);
      }

      function onCatCancel() {
        if (s.grab && s.grab.phase === "held") landCat(false);
      }

      el.addEventListener("pointerdown", onCatDown);
      el.addEventListener("pointermove", onCatMove);
      el.addEventListener("pointerup", onCatUp);
      el.addEventListener("pointercancel", onCatCancel);

      // Pettable keyboard accessibility
      var keydownPet = null;
      var focusPet = null;
      var blurPet = null;
      if (!isFriend && cfg.pettable) {
        el.removeAttribute("aria-hidden");
        el.setAttribute("role", "button");
        el.setAttribute("aria-label", cfg.petLabel);
        el.tabIndex = 0;
        focusPet = function () { s.held = true; el.style.outline = "2px solid var(--accent-color, #43414E)"; el.style.outlineOffset = "2px"; };
        blurPet = function () { s.held = false; el.style.outline = ""; };
        keydownPet = function (ev) {
          if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            if (!ev.repeat) pet();
          }
        };
        el.addEventListener("focus", focusPet);
        el.addEventListener("blur", blurPet);
        el.addEventListener("keydown", keydownPet);
      }

      applyVisuals();

      return {
        s: s,
        el: el,
        applyVisuals: applyVisuals,
        restrain: function () {
          place(s.x, s.y);
          if (s.bubbleVisible) positionBubble();
        },
        setAffection: function (value) { s.affection = Math.max(s.affection, value); },
        tickFrame: tickFrame,
        pet: pet,
        goToBed: goToBed,
        wakeFromBed: wakeFromBed,
        perchOnOuter: perchOnOuter,
        isRestingInBed: function () { return Boolean(s.bedRest); },
        say: function (txt) {
          s.sayRequest = { text: String(txt || "").slice(0, 200), frames: cfg.bubbleDisplayFrames };
        },
        react: function (data) {
          var d = data || {};
          if (s.idleAnim === "sleeping" || s.typingNap) {
            return;
          }
          var msg = String(d.message || "").trim();
          if (msg) {
            s.sayRequest = { text: msg.slice(0, 120), frames: cfg.bubbleDisplayFrames };
          }
          if (d.kind === "wrong") {
            s.idleAnim = "alert";
            s.idleAnimFrame = 0;
          } else if (d.sound) {
            playSound(d.sound);
          }
        },
        setSprite: setSprite,
        destroy: function () {
          global.cancelAnimationFrame(s.flightRaf);
          syncBedUi(false);
          el.removeEventListener("pointerdown", onCatDown);
          el.removeEventListener("pointermove", onCatMove);
          el.removeEventListener("pointerup", onCatUp);
          el.removeEventListener("pointercancel", onCatCancel);
          if (focusPet) el.removeEventListener("focus", focusPet);
          if (blurPet) el.removeEventListener("blur", blurPet);
          if (keydownPet) el.removeEventListener("keydown", keydownPet);
          if (el.parentNode) el.parentNode.removeChild(el);
          if (bubble.parentNode) bubble.parentNode.removeChild(bubble);
        },
      };
    }

    var bootOuterApplied = false;

    function syncCats() {
      var shouldHide = !cfg.enabled || cfg.hidden || (!isContained && cfg.paused) || (motionQuery && motionQuery.matches && cfg.reducedMotion === "hide");
      if (shouldHide) {
        if (!isContained && !isOuterDock) {
          var hideCard = document.getElementById("oneko-bento-widget");
          if (hideCard && hideCard.classList) hideCard.classList.remove("has-screen-cat");
        }
        stopAllCats();
        clearAllTreats();
        audioPool.destroy();
        return;
      }
      if (!packCats.length) {
        packCats.push(createCat(false));
      }
      if (cfg.friend && packCats.length < 2) {
        packCats.push(createCat(true));
      } else if (!cfg.friend && packCats.length > 1) {
        while (packCats.length > 1) packCats.pop().destroy();
      }
      for (var i = 0; i < packCats.length; i++) packCats[i].applyVisuals();

      if (isOuterDock && packCats[0] && !bootOuterApplied) {
        bootOuterApplied = true;
        packCats[0].perchOnOuter({
          xRatio: opts.outerXRatio,
          y: opts.outerY,
          x: opts.outerX,
          silent: opts.silent,
        });
      }

      if (!isContained && !isOuterDock && packCats[0]) {
        var card = document.getElementById("oneko-bento-widget");
        if (card) {
          card.dataset.onekoEngineBound = "1";
          if (card.classList) card.classList.add("has-screen-cat");
        }
        if (cfg.restingInBed && !packCats[0].isRestingInBed() && document.querySelector(BED_REST_SELECTOR)) {
          packCats[0].goToBed(null, { immediate: true, silent: true });
        } else if (!cfg.restingInBed && packCats[0].isRestingInBed()) {
          packCats[0].wakeFromBed({ silent: true });
        }
      }

      if (!document.hidden && cfg.laserPointer && cfg.followCursor && !cfg.paused && !isOuterDock && !(motionQuery && motionQuery.matches)) {
        mountLaser();
      } else {
        unmountLaser();
      }

      startLoop();
    }

    function stopAllCats() {
      global.clearInterval(loopTimer);
      loopTimer = 0;
      unmountLaser();
      while (packCats.length) packCats.pop().destroy();
    }

    function startLoop() {
      global.clearInterval(loopTimer);
      loopTimer = 0;
      if (destroyed || cfg.paused || document.hidden || !packCats.length) return;
      if (motionQuery && motionQuery.matches) {
        if (cfg.reducedMotion === "rest" && packCats[0]) {
          packCats[0].setSprite("sleeping", 0);
        }
        return;
      }
      loopTimer = global.setInterval(function () {
        if (destroyed || cfg.paused || document.hidden) return;
        for (var i = 0; i < packCats.length; i++) packCats[i].tickFrame();
      }, 100);
    }

    // Shared page listeners (one set per engine instance, cleaned up in destroy)
    var perchTimer = 0;
    var perchAfter = 0;
    var napAnchor = null;
    var mouseListenTarget = isContained ? container : document;

    function searchPerch() {
      perchTimer = 0;
      if (!cfg.perchOnHover || !cfg.followCursor || !packCats.length) return;
      var remaining = perchAfter - global.performance.now();
      if (remaining > 0) {
        perchTimer = setManagedTimeout(searchPerch, remaining);
        return;
      }
      var primary = packCats[0].s;
      var deepHits = elementsFromPointDeep(primary.mx, primary.my);
      for (var hi = 0; hi < deepHits.length; hi++) {
        var hit = deepHits[hi];
        if (!hit || hit === packCats[0].el || !hit.closest) continue;
        var target = hit.closest(PERCH_SELECTOR);
        if (!target || target === packCats[0].el) continue;
        if (target.classList.contains("oh-stage")) {
          target = target.querySelector(".oh-bar, .oh-collapsed-pill") || target;
        }
        var rect = target.getBoundingClientRect();
        if (rect.width > 0 && rect.width <= (global.innerWidth || 800) * 0.6) {
          primary.perchTarget = {
            x: rect.left + rect.width / 2,
            y: Math.max(16, rect.top - 11 * cfg.scale),
          };
        }
        break;
      }
    }

    var anchorRectGen = 0;
    var bumpAnchorRectGen = function () { anchorRectGen++; };
    addListener(global, "resize", bumpAnchorRectGen);
    addListener(document, "scroll", bumpAnchorRectGen, true);

    var mouseMoveRaf = 0;
    var pendingMouseX = 0;
    var pendingMouseY = 0;

    function flushMouseMove() {
      mouseMoveRaf = 0;
      if (destroyed || !packCats.length || document.hidden || !(cfg.followCursor || cfg.napWhileTyping)) return;
      var pt = toLocal(pendingMouseX, pendingMouseY);
      var primary = packCats[0].s;
      var dx = pt.x - primary.mx;
      var dy = pt.y - primary.my;
      var traveled = Math.hypot(dx, dy) >= MOUSE_LOOP_MIN_STEP;
      if (traveled && primary.loopPrevAngle !== null) {
        var a = Math.atan2(dy, dx);
        var da = a - primary.loopPrevAngle;
        if (da > Math.PI) da -= 2 * Math.PI;
        if (da < -Math.PI) da += 2 * Math.PI;
        primary.mouseCircleWinding = Math.max(-MOUSE_LOOP_WINDING_CAP, Math.min(MOUSE_LOOP_WINDING_CAP, primary.mouseCircleWinding + da));
        primary.loopPrevAngle = a;
      } else if (traveled) {
        primary.loopPrevAngle = Math.atan2(dy, dx);
      }
      primary.mx = pt.x;
      primary.my = pt.y;
      if (primary.typingNap && (!napAnchor || Math.hypot(pt.x - napAnchor.x, pt.y - napAnchor.y) > 4)) {
        primary.typingNap = false;
      }
      primary.perchTarget = null;
      primary.focusTarget = null;
      if (cfg.followCursor && cfg.perchOnHover && !isContained && !isOuterDock) {
        perchAfter = global.performance.now() + 700;
        if (!perchTimer) perchTimer = setManagedTimeout(searchPerch, 700);
      }
    }

    function onMouseMove(ev) {
      if (!packCats.length || document.hidden || !(cfg.followCursor || cfg.napWhileTyping)) return;
      pendingMouseX = ev.clientX;
      pendingMouseY = ev.clientY;
      if (!mouseMoveRaf) {
        mouseMoveRaf = global.requestAnimationFrame(flushMouseMove);
      }
    }
    mouseListenTarget.addEventListener("mousemove", onMouseMove);

    function onKeyDown(ev) {
      if (!packCats.length || !cfg.napWhileTyping || isContained) return;
      if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (!(ev.key.length === 1 || ev.key === "Backspace" || ev.key === "Delete")) return;
      var t = ev.target;
      if (!(t instanceof HTMLElement)) return;
      var typing = t.isContentEditable || t.tagName === "ANKI-EDITABLE" || t instanceof HTMLTextAreaElement || (t instanceof HTMLInputElement && !NOT_TYPED_INPUTS[t.type]);
      if (!typing) return;
      var p = packCats[0].s;
      p.typingNap = true;
      p.perchTarget = null;
      napAnchor = { x: p.mx, y: p.my };
    }
    addListener(document, "keydown", onKeyDown, true);

    function onFocusIn(ev) {
      if (!packCats.length || !cfg.followFocus || isContained) return;
      var t = ev.target;
      if (!(t instanceof Element) || t === packCats[0].el) return;
      try { if (!t.matches(":focus-visible")) return; } catch (_e) {}
      var r = t.getBoundingClientRect();
      var reach = (TILE * cfg.scale) / 2 + 8;
      var below = r.bottom + reach;
      packCats[0].s.focusTarget = {
        x: Math.min((global.innerWidth || 800) - 16, Math.max(16, r.left + r.width / 2)),
        y: below < (global.innerHeight || 600) - 16 ? below : Math.max(16, r.top - reach),
      };
    }
    addListener(document, "focusin", onFocusIn);

    function onDblClick(ev) {
      if (!cfg.treats || cfg.paused || !packCats.length) return;
      if (ev.target instanceof Element && ev.target.closest(TYPING_TARGETS)) return;
      var sel = global.getSelection ? global.getSelection().toString().trim() : "";
      if (sel) return;
      var pt = toLocal(ev.clientX, ev.clientY);
      spawnTreat(pt.x, pt.y);
    }
    mouseListenTarget.addEventListener("dblclick", onDblClick);

    function persistPosition() {
      if (!isContained && !isOuterDock && cfg.persistPosition && packCats[0]) {
        try {
          global.localStorage.setItem(cfg.storageKey + ":pos", JSON.stringify({ x: packCats[0].s.x, y: packCats[0].s.y }));
        } catch (_e) {}
      }
    }

    function onVisibilityChange() {
      if (document.hidden) {
        if (mouseMoveRaf) {
          global.cancelAnimationFrame(mouseMoveRaf);
          mouseMoveRaf = 0;
        }
        persistPosition();
        clearManagedTimeout(perchTimer);
        perchTimer = 0;
        clearBedHold();
        unmountLaser();
        audioPool.destroy();
        global.clearInterval(loopTimer);
        loopTimer = 0;
      } else {
        syncCats();
      }
    }
    addListener(document, "visibilitychange", onVisibilityChange);

    function onMotionChange() { syncCats(); }
    if (motionQuery && motionQuery.addEventListener) {
      motionQuery.addEventListener("change", onMotionChange);
    }
    // Long-press on Oneko's Bento resting bed to call/release Oneko
    var bedHoldTimer = 0;
    var bedHoldStart = null;
    var suppressBedClickUntil = 0;
    function clearBedHold() {
      if (bedHoldTimer) {
        global.clearTimeout(bedHoldTimer);
        bedHoldTimer = 0;
      }
      if (bedHoldStart && bedHoldStart.card) {
        bedHoldStart.card.classList.remove("is-holding");
      }
      bedHoldStart = null;
    }
    if (!isContained && !isOuterDock) {
      addListener(document, "pointerdown", function (ev) {
        if (ev.button > 0 || !packCats[0] || cfg.paused || cfg.hidden) return;
        var tgt = ev.target;
        if (!tgt || !tgt.closest) return;
        if (tgt.closest("button,.oneko-dock")) return;
        var card = tgt.closest("#oneko-bento-widget");
        if (!card) return;
        clearBedHold();
        bedHoldStart = { x: ev.clientX, y: ev.clientY, card: card };
        card.classList.add("is-holding");
        bedHoldTimer = global.setTimeout(function () {
          bedHoldTimer = 0;
          if (bedHoldStart && bedHoldStart.card) bedHoldStart.card.classList.remove("is-holding");
          bedHoldStart = null;
          suppressBedClickUntil = Date.now() + 450;
          card.dataset.onekoSkipClick = "1";
          if (!packCats[0]) return;
          if (packCats[0].isRestingInBed()) packCats[0].wakeFromBed();
          else packCats[0].goToBed(card.querySelector(BED_REST_SELECTOR) || card);
        }, 450);
      });
      addListener(document, "pointermove", function (ev) {
        if (!bedHoldStart) return;
        if (Math.hypot(ev.clientX - bedHoldStart.x, ev.clientY - bedHoldStart.y) > 8) clearBedHold();
      });
      addListener(document, "pointerup", clearBedHold);
      addListener(document, "pointercancel", clearBedHold);
      addListener(document, "click", function (ev) {
        if (Date.now() < suppressBedClickUntil) {
          var card = ev.target && ev.target.closest ? ev.target.closest("#oneko-bento-widget") : null;
          if (card) {
            ev.preventDefault();
            ev.stopPropagation();
          }
        }
      }, true);
    }

    var instance = {
      update: function (nextRaw) {
        if (destroyed) return;
        cfg = normalizeConfig(nextRaw);
        if (packCats[0]) packCats[0].setAffection(cfg.affectionCount);
        if (!cfg.meow) audioPool.destroy();
        if (!cfg.treats) clearAllTreats();
        syncCats();
      },
      isVisible: function () { return packCats.length > 0; },
      pet: function () {
        if (!destroyed && cfg.pettable && packCats[0]) packCats[0].pet();
      },
      restOnBed: function (bedEl, callOpts) {
        if (!destroyed && packCats[0]) return packCats[0].goToBed(bedEl, callOpts);
        return false;
      },
      wakeUp: function (callOpts) {
        if (!destroyed && packCats[0]) packCats[0].wakeFromBed(callOpts);
      },
      toggleRestOnBed: function (bedEl) {
        if (destroyed || !packCats[0]) return false;
        if (packCats[0].isRestingInBed()) {
          packCats[0].wakeFromBed();
          return false;
        }
        return packCats[0].goToBed(bedEl);
      },
      dropTreat: function (x, y) {
        if (destroyed || !cfg.treats || !packCats.length) return;
        if (packCats[0]) {
          if (packCats[0].isRestingInBed()) packCats[0].wakeFromBed({ silent: true });
          packCats[0].s.widgetPerch = null;
        }
        var b = bounds();
        spawnTreat(x == null ? b.w * (0.25 + Math.random() * 0.5) : x, y == null ? b.h * (0.25 + Math.random() * 0.5) : y);
      },
      say: function (text) {
        if (!destroyed && packCats[0]) packCats[0].say(text);
      },
      reactToReview: function (data) {
        if (!destroyed && packCats[0] && cfg.bubbleEnabled) packCats[0].react(data);
      },
      testSound: function (eventName) {
        if (destroyed) return;
        var url = resolveSoundUrl(eventName || "pet");
        if (url) audioPool.play(url, cfg.volume);
      },
      destroy: function () {
        if (destroyed) return;
        persistPosition();
        destroyed = true;
        clearBedHold();
        if (containerObserver) containerObserver.disconnect();
        if (!isContained) {
          var boundCard = document.getElementById("oneko-bento-widget");
          if (boundCard) {
            delete boundCard.dataset.onekoEngineBound;
            boundCard.classList.remove("has-screen-cat");
          }
        }
        if (mouseMoveRaf) {
          global.cancelAnimationFrame(mouseMoveRaf);
          mouseMoveRaf = 0;
        }
        clearManagedTimeout(perchTimer);
        perchTimer = 0;
        timers.forEach(function (id) { global.clearTimeout(id); });
        timers.clear();
        stopAllCats();
        clearAllTreats();
        audioPool.destroy();
        mouseListenTarget.removeEventListener("mousemove", onMouseMove);
        mouseListenTarget.removeEventListener("dblclick", onDblClick);
        for (var i = 0; i < docListeners.length; i++) {
          document.removeEventListener(docListeners[i][0], docListeners[i][1], docListeners[i][2]);
        }
        for (var j = 0; j < winListeners.length; j++) {
          global.removeEventListener(winListeners[j][0], winListeners[j][1], winListeners[j][2]);
        }
        if (motionQuery && motionQuery.removeEventListener) {
          motionQuery.removeEventListener("change", onMotionChange);
        }
      },
    };

    syncCats();
    return instance;
  }

  var activeSingleton = null;

  global.OnigiriOneko = {
    mount: function (rawConfig, options) {
      if (activeSingleton) {
        activeSingleton.destroy();
        activeSingleton = null;
      }
      activeSingleton = createInstance(rawConfig, options);
      return activeSingleton;
    },
    create: function (rawConfig, options) {
      return createInstance(rawConfig, options);
    },
    update: function (rawConfig) {
      if (activeSingleton) activeSingleton.update(rawConfig);
    },
    isVisible: function () { return Boolean(activeSingleton && activeSingleton.isVisible()); },
    pet: function () { if (activeSingleton) activeSingleton.pet(); },
    restOnBed: function (bedEl, callOpts) { return activeSingleton ? activeSingleton.restOnBed(bedEl, callOpts) : false; },
    wakeUp: function (callOpts) { if (activeSingleton) activeSingleton.wakeUp(callOpts); },
    toggleRestOnBed: function (bedEl) { return activeSingleton ? activeSingleton.toggleRestOnBed(bedEl) : false; },
    dropTreat: function (x, y) { if (activeSingleton) activeSingleton.dropTreat(x, y); },
    say: function (text) { if (activeSingleton) activeSingleton.say(text); },
    reactToReview: function (data) { if (activeSingleton) activeSingleton.reactToReview(data); },
    destroy: function () {
      if (activeSingleton) {
        activeSingleton.destroy();
        activeSingleton = null;
      }
    },
    SOUND_POOLS: SOUND_POOLS,
  };
})(window);
