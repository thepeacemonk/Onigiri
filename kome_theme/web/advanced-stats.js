/* Kome advanced statistics.
 *
 * This is deliberately dependency-free. Charts are SVG/HTML generated in the
 * existing Onigiri WebView, period changes use the established ba:* bridge,
 * and every icon is an inline stroke icon using currentColor.
 */
(function () {
  "use strict";

  function mount() {
    var root = document.querySelector("[data-ba-advanced-stats]");
    if (!root || root.__baMounted) return;
    root.__baMounted = true;

  var state = {
    data: window.__baAdvancedStatsData || null,
    period: window.__baAdvancedStatsPeriod || "30d",
    loading: false,
    revealed: false,
  };
  var revealObserver = null;

  // Dooicons Stroke and Onigiri drawings.
  var ICONS = {
    "target": '<path d="M12 21.15a9.15 9.15 0 1 0 0-18.3 9.15 9.15 0 0 0 0 18.3Z"/><path d="M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10Z"/><path d="M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/>',
    "activity": '<path d="M2 12h3.28a1 1 0 0 0 .948-.684L9 3l6 18 2.772-8.316a1 1 0 0 1 .949-.684H22"/>',
    "zap": '<path d="m6.054 8.38 5.756-4.513c1.638-1.284 2.457-1.926 3.018-1.863.485.055.912.366 1.136.828.26.533-.003 1.58-.53 3.673l-.44 1.753c-.211.838-.316 1.257-.244 1.62.064.32.221.611.45.83.259.249.652.361 1.438.585l.51.146c1.512.432 2.268.648 2.57 1.087.264.382.348.872.23 1.328-.137.526-.772 1.014-2.041 1.99l-5.652 4.342c-1.628 1.25-2.442 1.876-3 1.81a1.46 1.46 0 0 1-1.129-.831c-.257-.532.003-1.565.522-3.63l.394-1.568c.211-.838.316-1.257.244-1.621a1.6 1.6 0 0 0-.45-.83c-.259-.248-.652-.36-1.438-.585l-.568-.162c-1.496-.427-2.244-.64-2.546-1.077a1.63 1.63 0 0 1-.234-1.322c.132-.524.756-1.013 2.004-1.99Z"/>',
    "calendar": '<path d="M8 2v2.128M8 6V4.128M16 2v2.128M16 6V4.128M20.96 10c.04.788.04 1.755.04 3 0 2.796 0 4.194-.457 5.296a6 6 0 0 1-3.247 3.247C16.194 22 14.796 22 12 22s-4.193 0-5.296-.457a6 6 0 0 1-3.247-3.247C3 17.194 3 15.796 3 13c0-1.245 0-2.212.04-3m17.92 0c-.05-.982-.163-1.684-.417-2.296a6 6 0 0 0-3.247-3.247A5 5 0 0 0 16 4.127M20.96 10H3.04m0 0c.05-.982.163-1.684.417-2.296a6 6 0 0 1 3.247-3.247A5 5 0 0 1 8 4.127m0 0C8.941 4 10.172 4 12 4s3.059 0 4 .128M7.01 14H7m9.01 4H16m1-4h-6m1 4H8"/>',
    "trend": '<path d="m2 16.852.73-.937a21.8 21.8 0 0 1 6.61-5.664.696.696 0 0 1 .916.222l3.212 4.818a.64.64 0 0 0 .926.15 20.05 20.05 0 0 0 5.944-7.53l.321-.707M22 11.826a17.3 17.3 0 0 0-1.123-4.38.48.48 0 0 0-.218-.242M16.014 8.37a17.3 17.3 0 0 1 4.354-1.217.5.5 0 0 1 .291.051"/>',
    "clock": '<path d="M12 8v4.816a.5.5 0 0 0 .231.422L15 15m6.15-3a9.15 9.15 0 1 1-18.3 0 9.15 9.15 0 0 1 18.3 0Z"/>',
    "cards": '<path d="M20.923 14.574c-.118.235-.486.41-1.222.757l-6.272 2.966c-.524.248-.786.372-1.06.42a2.1 2.1 0 0 1-.737 0c-.275-.048-.537-.172-1.061-.42l-6.272-2.966c-.736-.348-1.104-.522-1.222-.757m10.352-.777 6.272-2.966c.736-.348 1.104-.522 1.222-.757a.72.72 0 0 0 0-.648c-.118-.235-.486-.41-1.222-.757l-6.272-2.966c-.524-.248-.786-.372-1.06-.42a2.1 2.1 0 0 0-.737 0c-.275.048-.537.172-1.061.42L4.299 8.669c-.736.348-1.104.522-1.222.757a.72.72 0 0 0 0 .648c.118.235.486.41 1.222.757l6.272 2.966c.524.248.786.372 1.06.42.244.044.494.044.737 0 .275-.048.537-.172 1.061-.42Z"/>',
    "timer": '<path d="M12 2v4m0 0a8 8 0 1 0 0 16 8 8 0 0 0 0-16Zm-2-4h4m5.366 3.322 1.06 1.06M14.639 11.1l-2.829 2.83m2.842-2.83-2.829 2.828"/>',
    "sunrise": '<path d="M16.004 20.996a5 5 0 1 0-8.012-.007m8.012.007-8.013-.007m8.013.007L21 21m-13.009-.011L3 20.984M9.557 5.29a12.2 12.2 0 0 1 2.082-2.162A.57.57 0 0 1 12 3m2.443 2.29a12.2 12.2 0 0 0-2.082-2.162A.57.57 0 0 0 12 3m0 0v6M2 17h1m18 0h1M4.472 10.422l.753.658m14.31-.658-.754.658"/>',
    "sun": '<path d="M12 23v-1m-7.778-2.222.707-.707M1 12h1m2.222-7.778.707.707M12 2V1m7.071 3.929.707-.707M22 12h1m-3.929 7.071.707.707M18 12a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z"/>',
    "sunset": '<path d="M16.004 20.996a5 5 0 1 0-8.012-.007m8.012.007-8.013-.007m8.013.007L21 21m-13.009-.011L3 20.984M9.557 6.71c.602.804 1.302 1.53 2.082 2.162A.57.57 0 0 0 12 9m2.443-2.29a12.2 12.2 0 0 1-2.082 2.162A.57.57 0 0 1 12 9m0 0V3M2 17h1m18 0h1M4.472 10.422l.753.658m14.31-.658-.754.658"/>',
    "moon": '<path d="M21 11.966A6.5 6.5 0 1 1 12.035 3H12a9 9 0 1 0 9 9z"/>',
    "book": '<path d="M12 6C9.9 4.7 7.3 4.1 4.7 4.3 3.3 4.4 2.5 5 2.5 6.7v10q0 2.1 2.2 2c2.6-.2 5.2.4 7.3 1.7 2.1-1.3 4.7-1.9 7.3-1.7q2.2.1 2.2-2v-10c0-1.7-.8-2.3-2.2-2.4C16.7 4.1 14.1 4.7 12 6Zm0 0v14"/>',
    "tag": '<path d="M8.51 8.512h.02m7.243-2.639 2.421 2.421c1.316 1.317 1.974 1.975 2.334 2.68a5 5 0 0 1 0 4.54c-.36.706-1.018 1.364-2.334 2.68s-1.974 1.974-2.68 2.334a5 5 0 0 1-4.54 0c-.705-.36-1.363-1.018-2.68-2.334l-2.421-2.421c-1.113-1.114-1.67-1.67-2.056-2.323a6 6 0 0 1-.717-1.869c-.15-.743-.108-1.53-.026-3.101l.044-.821c.08-1.525.12-2.287.437-2.878A3 3 0 0 1 4.78 3.555c.59-.317 1.353-.357 2.878-.437l.82-.044c1.573-.082 2.359-.124 3.102.026a6 6 0 0 1 1.869.717c.653.386 1.21.943 2.323 2.056ZM9.49 8.488a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z"/>',
    "brain": '<path d="M12 5.8c0-4.3-6.3-4.3-6.3.7-3.5.9-4.2 5.1-2 7.2-1.5 2.7.1 5.3 2.8 5.3 1.3 3.9 5.5 3 5.5-.7V5.8c0-4.3 6.3-4.3 6.3.7 3.5.9 4.2 5.1 2 7.2 1.5 2.7-.1 5.3-2.8 5.3-1.3 3.9-5.5 3-5.5-.7M8 10q0 2 4 2m4-3q0 2-4 2m-8.3 2.7q3-1 4 2m12.6-2q-3-1-4 2"/>',
    "rotate": '<path d="M17.5 2.474A15 15 0 0 1 18.548 6.2a.48.48 0 0 1-.297.515l-.181.07M6.5 21.527A15 15 0 0 1 5.45 17.8a.48.48 0 0 1 .297-.515l.182-.07M14.5 7.67a15 15 0 0 0 3.57-.884m0 0a8 8 0 0 0-13.912 6.797m15.75-2.79A8 8 0 0 1 5.93 17.215m3.57-.885a15 15 0 0 0-3.57.884"/>',
    "rocket": '<path d="m5.83 18.169-2.827 2.828m4.95-.707-.708.707m-3.535-4.95-.708.708M11.36 6.148H6.98c-.327 0-.543.06-.823.228L4.344 7.464c-.433.26-.65.39-.712.55a.5.5 0 0 0 .03.424c.082.15.314.249.779.448l3.473 1.488m3.445-4.226c-.641.642-1.247 1.416-2.17 2.594l-.863 1.104-.412.528m3.445-4.226c.294-.295.596-.561.94-.826.747-.577 2.313-1.415 3.208-1.717 1.306-.44 1.886-.484 3.048-.572.998-.076 1.817-.022 2.125.287.308.308.363 1.126.287 2.125-.088 1.161-.132 1.742-.572 3.048-.302.895-1.14 2.461-1.717 3.208a10 10 0 0 1-.826.94m-9.938-2.267c-.327.429-.518.709-.634.995a3 3 0 0 0 .157 2.586c.204.367.543.707 1.222 1.385.68.68 1.019 1.019 1.386 1.223a3 3 0 0 0 2.586.157c.286-.116.566-.307.994-.635m0 0 1.489 3.474c.199.464.298.697.448.78a.5.5 0 0 0 .424.028c.16-.062.29-.278.55-.711l1.088-1.814c.168-.28.228-.496.228-.823V12.64m-4.227 3.444q.23-.176.529-.411l1.104-.864c1.178-.922 1.952-1.528 2.594-2.17"/>',
    "grid": '<path d="M21 9H3m12 12V3m6 12H3m6 6V3m.4 18h5.2c2.24 0 3.36 0 4.216-.436a4 4 0 0 0 1.748-1.748C21 17.96 21 16.84 21 14.6V9.4c0-2.24 0-3.36-.436-4.216a4 4 0 0 0-1.748-1.748C17.96 3 16.84 3 14.6 3H9.4c-2.24 0-3.36 0-4.216.436a4 4 0 0 0-1.748 1.748C3 6.04 3 7.16 3 9.4v5.2c0 2.24 0 3.36.436 4.216a4 4 0 0 0 1.748 1.748C6.04 21 7.16 21 9.4 21Z"/>',
    "search": '<path d="m21 21-6.05-6.05m0 0a7 7 0 1 0-9.9-9.9 7 7 0 0 0 9.9 9.9Z"/>',
    "info": '<path d="M12 12v4m0-7.375zM21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"/>'
  };

  function icon(name, className) {
    return '<svg class="ba-as-icon ' + (className || "") + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[name] || ICONS.activity) + '</svg>';
  }

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function number(value, digits) {
    var n = Number(value || 0);
    if (!isFinite(n)) n = 0;
    return n.toLocaleString((window.ONIGIRI_LOCALIZATION || {}).locale || "en", {
      maximumFractionDigits: digits == null ? 1 : digits,
    });
  }

  function clamp(value, low, high) {
    return Math.max(low, Math.min(high, Number(value || 0)));
  }

  function pathFor(values, width, height, pad) {
    values = (values || []).map(Number).filter(isFinite);
    if (!values.length) return "";
    var min = Math.min.apply(Math, values);
    var max = Math.max.apply(Math, values);
    var span = max - min || 1;
    return values.map(function (value, index) {
      var x = pad + ((width - pad * 2) * index / Math.max(1, values.length - 1));
      var y = height - pad - ((height - pad * 2) * (value - min) / span);
      return (index ? "L" : window.onigiriText("M")) + x.toFixed(1) + " " + y.toFixed(1);
    }).join(" ");
  }

  function spark(values, className, label) {
    var d = pathFor(values, 320, 96, 6);
    if (!d) return window.onigiriTemplate('<div class="ba-as-empty-chart">No activity in this period</div>');
    return '<svg class="ba-as-spark ' + (className || "") + '" viewBox="0 0 320 96" preserveAspectRatio="none" role="img" aria-label="' + esc(label || window.onigiriText("Trend")) + '">' +
      '<path class="ba-as-gridline" d="M6 24H314M6 48H314M6 72H314"/>' +
      '<path class="ba-as-spark-line" d="' + d + '"/>' +
      '</svg>';
  }

  function periods() {
    var options = [
      [window.onigiriText("today"), window.onigiriText("Today")], ["7d", "7D"], ["30d", "30D"],
      ["90d", "90D"], ["12m", "1Y"], ["all", window.onigiriText("All")],
    ];
    return window.onigiriTemplate('<div class="ba-as-periods" role="group" aria-label="Statistics range">') +
      options.map(function (item) {
        var isActive = state.period === item[0];
        return '<button type="button" class="ba-as-period' + (isActive ? " is-active" : "") + '" data-ba-as-period="' + item[0] + '" aria-pressed="' + isActive + '">' + item[1] + '</button>';
      }).join("") + '</div>';
  }

  function metricCard(name, iconName, value, detail, tone) {
    return '<article class="ba-as-card ba-as-score ba-as-tone-' + tone + '">' +
      '<div class="ba-as-card-kicker">' + icon(iconName) + '<span>' + esc(name) + '</span></div>' +
      '<div class="ba-as-score-value">' + number(value) + '<small>/100</small></div>' +
      '<p>' + esc(detail) + '</p>' +
      '<div class="ba-as-meter" aria-hidden="true"><i style="width:' + clamp(value, 0, 100) + '%"></i></div>' +
      '</article>';
  }

  function renderScores(data) {
    var scores = data.scores || {};
    var activity = data.activity || {};
    return '<div class="ba-as-score-grid">' +
      metricCard(window.onigiriText("Retention"), "target", (scores.retention || {}).value, window.onigiriText("Mature cards remembered"), "accent") +
      metricCard(window.onigiriText("Consistency"), "activity", (scores.consistency || {}).value, number(activity.daysActive, 0) + window.onigiriText(" active days"), "green") +
      metricCard(window.onigiriText("Efficiency"), "zap", (scores.efficiency || {}).value, window.onigiriText("Accuracy balanced with pace"), "gold") +
      '</div>';
  }

  function renderActivity(data) {
    var activity = data.activity || {};
    var mature = data.matureCardStats || {};
    var lapse = data.lapseAnalysis || {};
    var velocity = data.learningVelocity || {};
    var items = [
      ["calendar", window.onigiriText("Current streak"), number(activity.currentStreak, 0), window.onigiriText("days")],
      ["trend", window.onigiriText("Longest streak"), number(activity.longestStreak, 0), window.onigiriText("days")],
      ["brain", window.onigiriText("Mature cards"), number(mature.totalMature, 0), window.onigiriText("cards")],
      ["rotate", window.onigiriText("Lapses"), number(lapse.totalLapses, 0), number(lapse.lapseRate) + "% " + window.onigiriText("rate")],
      ["rocket", window.onigiriText("Learning velocity"), number(velocity.newCardsPerDay), window.onigiriText("new / day")],
    ];
    return window.onigiriTemplate('<section class="ba-as-card ba-as-summary"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Activity</span><h3>Study pulse</h3></div></div><div class="ba-as-summary-grid">') +
      items.map(function (item) {
        return '<div class="ba-as-summary-item">' + icon(item[0]) + '<span>' + esc(item[1]) + '</span><strong>' + esc(item[2]) + '</strong><small>' + esc(item[3]) + '</small></div>';
      }).join("") + '</div></section>';
  }

  function renderMetrics(data) {
    var metrics = data.metricsOverTime || {};
    var lines = [
      [window.onigiriText("Retention"), metrics.retention || [], "ba-as-line-accent"],
      [window.onigiriText("Consistency"), metrics.consistency || [], "ba-as-line-green"],
      [window.onigiriText("Efficiency"), metrics.efficiency || [], "ba-as-line-gold"],
    ];
    return window.onigiriTemplate('<section class="ba-as-card ba-as-wide"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Trajectory</span><h3>Key metrics over time</h3></div><div class="ba-as-legend">') +
      lines.map(function (line) { return '<span class="' + line[2] + '"><i></i>' + line[0] + '</span>'; }).join("") +
      '</div></div><div class="ba-as-multi-chart">' +
      lines.map(function (line) { return spark(line[1], line[2], line[0] + " · " + window.onigiriText("Trend")); }).join("") +
      '</div></section>';
  }

  function renderUsage(data) {
    var trends = data.usageTrends || {};
    var items = [
      ["timer", window.onigiriText("Duration"), trends.duration || {}, window.onigiriText("min / active day"), "accent"],
      ["cards", window.onigiriText("Cards reviewed"), trends.cardsReviewed || {}, window.onigiriText("cards / active day"), "green"],
      ["clock", window.onigiriText("Answer pace"), trends.secondsPerCard || {}, window.onigiriText("seconds / card"), "gold"],
    ];
    return window.onigiriTemplate('<section class="ba-as-block"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Volume</span><h3>Usage trends</h3></div></div><div class="ba-as-usage-grid">') +
      items.map(function (item) {
        return '<article class="ba-as-card ba-as-usage ba-as-tone-' + item[4] + '"><div class="ba-as-card-kicker">' + icon(item[0]) + '<span>' + item[1] + '</span></div><strong>' + number(item[2].avg) + '</strong><small>' + item[3] + '</small>' + spark(item[2].data || [], "", item[1] + " · " + window.onigiriText("Trend")) + '</article>';
      }).join("") + '</div></section>';
  }

  function renderTimeOfDay(data) {
    var iconNames = { Morning: "sunrise", Afternoon: "sun", Evening: "sunset", Night: "moon" };
    return window.onigiriTemplate('<section class="ba-as-block"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Timing</span><h3>Performance by time of day</h3></div></div><div class="ba-as-time-grid">') +
      (data.timeOfDay || []).map(function (item) {
        return '<article class="ba-as-card ba-as-time">' + icon(iconNames[item.period] || "clock") + '<div><strong>' + esc(window.onigiriText(item.period)) + '</strong><small>' + esc(({"6 AM - 12 PM": "06:00–12:00", "12 PM - 6 PM": "12:00–18:00", "6 PM - 12 AM": "18:00–00:00", "12 AM - 6 AM": "00:00–06:00"})[item.range] || item.range) + '</small></div><b>' + number(item.pct, 0) + window.onigiriTemplate('%</b><div class="ba-as-time-metrics"><span>Retention <strong>') + number(item.retention) + window.onigiriTemplate('%</strong></span><span>Efficiency <strong>') + number(item.efficiency) + '</strong></span></div></article>';
      }).join("") + '</div></section>';
  }

  function performanceTable(title, iconName, rows, isTag) {
    var tableRows = Array.isArray(rows) ? rows : [];
    var id = isTag ? "tags" : "topics";
    var filterLabel = esc(window.onigiriText(isTag ? "Filter tags" : "Filter topics"));
    return '<section class="ba-as-card ba-as-table-card" data-ba-as-table="' + id + window.onigiriTemplate('"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Breakdown</span><h3>') + icon(iconName) + esc(title) + '</h3></div><label class="ba-as-search">' + icon("search") + '<input type="search" data-ba-as-search="' + id + '" placeholder="' + filterLabel + '" aria-label="' + filterLabel + window.onigiriTemplate('"></label></div><div class="ba-as-table-scroll"><table><thead><tr><th>Name</th>') + (isTag ? window.onigiriTemplate('<th>Reviews</th>') : '') + window.onigiriTemplate('<th>Retention</th><th>Efficiency</th></tr></thead><tbody>') +
      tableRows.map(function (row) {
        var name = row.name || row.category || row.tag || row.fullTag || window.onigiriText("Untitled");
        return '<tr data-ba-as-name="' + esc(String(name).toLowerCase()) + '"><td title="' + esc(row.fullName || row.fullCategory || row.fullTag || name) + '">' + esc(name) + '</td>' + (isTag ? '<td>' + number(row.reviews || row.reviewCount, 0) + '</td>' : '') + '<td><span class="ba-as-cell-meter"><i style="width:' + clamp(row.retention, 0, 100) + '%"></i></span>' + number(row.retention) + '%</td><td>' + number(row.efficiency) + '</td></tr>';
      }).join("") + '</tbody></table></div></section>';
  }

  function renderSession(data) {
    var session = data.sessionAnalysis || {};
    var dist = session.distribution || [];
    var max = Math.max.apply(Math, dist.map(function (item) { return Number(item.pct || 0); }).concat([1]));
    return window.onigiriTemplate('<section class="ba-as-card"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Rhythm</span><h3>') + icon("timer") + window.onigiriTemplate('Session analysis</h3></div></div><div class="ba-as-mini-stats"><span><strong>') + number(session.avgSessionLength, 0) + window.onigiriTemplate('</strong>avg min</span><span><strong>') + number(session.medianSessionLength, 0) + window.onigiriTemplate('</strong>median min</span><span><strong>') + number(session.sessionsPerDay) + window.onigiriTemplate('</strong>sessions / day</span></div><div class="ba-as-horizontal-bars">') +
      dist.map(function (item) { return '<div><span>' + esc(({"6 AM - 12 PM": "06:00–12:00", "12 PM - 6 PM": "12:00–18:00", "6 PM - 12 AM": "18:00–00:00", "12 AM - 6 AM": "00:00–06:00"})[item.range] || item.range) + '</span><i><b style="width:' + (Number(item.pct || 0) / max * 100) + '%"></b></i><strong>' + number(item.pct, 0) + '%</strong></div>'; }).join("") + '</div></section>';
  }

  function renderRetention(data) {
    var interval = data.retentionByInterval || {};
    var labels = interval.labels || [];
    var values = interval.retention || [];
    return window.onigiriTemplate('<section class="ba-as-card"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Memory</span><h3>') + icon("brain") + window.onigiriTemplate('Retention by interval</h3></div></div><div class="ba-as-interval-chart">') +
      labels.map(function (label, index) { var value = values[index] || 0; return '<div><strong>' + number(value) + '%</strong><i><b style="height:' + clamp(value, 0, 100) + '%"></b></i><span>' + esc(label) + '</span></div>'; }).join("") +
      (labels.length ? "" : window.onigiriTemplate('<div class="ba-as-empty-chart">No mature reviews in this period</div>')) + '</div></section>';
  }

  function renderWeeklyHeatmap(data) {
    var heat = data.weeklyHeatmap || {};
    var rows = heat.data || [];
    var peak = Math.max.apply(Math, rows.reduce(function (all, row) { return all.concat(row || []); }, []).concat([1]));
    return window.onigiriTemplate('<section class="ba-as-card ba-as-weekly"><div class="ba-as-section-head"><div><span class="ba-as-eyebrow">Schedule</span><h3>') + icon("grid") + window.onigiriTemplate('Weekly study heatmap</h3></div></div><div class="ba-as-week-grid"><div class="ba-as-hours"><span></span><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div>') +
      rows.map(function (row, day) {
        return '<div class="ba-as-week-row"><span>' + esc(window.onigiriText((heat.days || [])[day] || "")) + '</span>' + (row || []).map(function (value, hour) { var level = value ? Math.max(1, Math.ceil(Number(value) / peak * 4)) : 0; return '<i class="is-l' + level + '" title="' + esc(window.onigiriText((heat.days || [])[day] || "") + " " + String(hour).padStart(2, "0") + ":00 · " + number(value, 0) + window.onigiriTemplate(" " + window.onigiriText("reviews"))) + '"></i>'; }).join("") + '</div>';
      }).join("") + '</div></section>';
  }

  function renderCollapsed() {
    root.classList.add("is-collapsed");
    root.classList.remove("has-reveal-motion", "is-loading");
    root.innerHTML = window.onigiriTemplate('<button type="button" class="ba-as-reveal-button" data-ba-as-reveal>See Kome insights</button>');
    root.querySelector("[data-ba-as-reveal]").addEventListener("click", function (event) {
      var button = event.currentTarget;
      if (state.loading) return;
      state.loading = true;
      root.classList.add("is-loading");
      button.textContent = window.onigiriText("Loading Kome insights");
      try { pycmd("ba:advanced-stats-reveal"); }
      catch (error) { window.__baAdvancedStatsError(String(error)); }
    });
  }

  /* One observer handles every card. Opacity and translate are compositor-only,
     and each node is unobserved as soon as it arrives. */
  function prepareScrollReveals() {
    if (revealObserver) revealObserver.disconnect();
    root.classList.remove("has-reveal-motion");
    var reduced = window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced || !window.IntersectionObserver) return;

    var cards = root.querySelectorAll(".ba-as-card");
    if (!cards.length) return;
    root.classList.add("has-reveal-motion");
    Array.prototype.forEach.call(cards, function (card) {
      card.setAttribute("data-ba-as-scroll-reveal", "");
    });
    revealObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-visible");
        revealObserver.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -7% 0px", threshold: 0.06 });
    Array.prototype.forEach.call(cards, function (card) {
      revealObserver.observe(card);
    });
  }

  function render() {
    if (!state.revealed) {
      renderCollapsed();
      return;
    }
    root.classList.remove("is-collapsed");
    root.classList.toggle("is-loading", state.loading);
    var data = state.data || {};
    var error = root.getAttribute("data-error");
    if (error) {
      root.classList.remove("has-reveal-motion");
      root.innerHTML = '<div class="ba-as-card ba-as-error">' + icon("info") + window.onigiriTemplate('<div><strong>Advanced statistics could not load</strong><span>') + esc(error) + '</span></div></div>';
      return;
    }
    root.innerHTML = window.onigiriTemplate('<header class="ba-as-header"><h2 class="ba-as-title">Things Insights</h2>') + periods() + '</header>' +
      renderScores(data) + renderActivity(data) + renderMetrics(data) +
      renderTimeOfDay(data) + renderUsage(data) +
      '<div class="ba-as-two">' + renderSession(data) + renderRetention(data) + '</div>' +
      renderWeeklyHeatmap(data) +
      '<div class="ba-as-two ba-as-tables">' + performanceTable(window.onigiriText("Performance by topic"), "book", data.topics, false) + performanceTable(window.onigiriText("Performance by tag"), "tag", data.tagPerformance, true) + '</div>';
    bind();
    prepareScrollReveals();
  }

  function bind() {
    Array.prototype.forEach.call(root.querySelectorAll("[data-ba-as-period]"), function (button) {
      button.addEventListener("click", function () {
        var period = button.getAttribute("data-ba-as-period");
        if (!period || period === state.period || state.loading) return;
        state.loading = true;
        root.classList.add("is-loading");
        try { pycmd("ba:advanced-stats-period:" + period); }
        catch (error) { window.__baAdvancedStatsError(String(error)); }
      });
    });
    Array.prototype.forEach.call(root.querySelectorAll("[data-ba-as-search]"), function (input) {
      var filterTimer = 0;
      input.addEventListener("input", function () {
        if (filterTimer) clearTimeout(filterTimer);
        filterTimer = setTimeout(function () {
          filterTimer = 0;
          var table = root.querySelector('[data-ba-as-table="' + input.getAttribute("data-ba-as-search") + '"]');
          var needle = input.value.trim().toLowerCase();
          if (!table) return;
          Array.prototype.forEach.call(table.querySelectorAll("tbody tr"), function (row) {
            row.hidden = needle && (row.getAttribute("data-ba-as-name") || "").indexOf(needle) < 0;
          });
        }, 120);
      });
    });
  }

  window.addEventListener("pagehide", function () {
    if (revealObserver) {
      revealObserver.disconnect();
      revealObserver = null;
    }
  }, { once: true });

  window.__baSetAdvancedStats = function (data, period) {
    state.data = data || {};
    state.period = period || state.period;
    state.loading = false;
    state.revealed = true;
    root.removeAttribute("data-error");
    render();
  };

  window.__baAdvancedStatsError = function (message) {
    state.loading = false;
    state.revealed = true;
    root.setAttribute("data-error", message || window.onigiriText("Unknown error"));
    render();
  };

    render();
  }

  /* Anki places registered web_content.js assets in the document head. The
     stats mount lives later in DeckBrowserContent.stats, so querying it at
     module evaluation time races the body parser and leaves an empty node.
     Mount at the same lifecycle boundary as Kome's deck-list scripts. */
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mount);
  } else {
    mount();
  }
})();
