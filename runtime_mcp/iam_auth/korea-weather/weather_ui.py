"""MCP Apps HTML for korea-weather charts (단기예보 + 동네예보)."""

# Stable Apps resource URI (no version suffix). Keep legacy aliases registered so
# older tool results / host caches that still ask for v33/v34 keep working.
VIEW_URI = "ui://korea-weather/weather.html"
LEGACY_VIEW_URIS = (
    "ui://korea-weather/weather-v33.html",
    "ui://korea-weather/weather-v34.html",
)

WEATHER_HTML = r"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Korea Weather</title>
  <style>
    :root {
      --bg: #f3f6fa;
      --panel: #ffffff;
      --text: #1f2a37;
      --muted: #6b7c90;
      --line: #d7e0ea;
      --accent: #2f7ed8;
      --accent-soft: #e8f2fc;
      --temp-min: #2f7ed8;
      --temp-max: #e4572e;
      --chart: #2f7ed8;
      --feels: #8a97a8;
      --sun: #d64545;
      --sat: #2f7ed8;
      --today: #fff7e8;
      --header: #1f5fa8;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0;
      background: linear-gradient(180deg, #eaf3fb 0%, var(--bg) 180px);
      color: var(--text);
      font-family: "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
      min-height: 100%;
    }
    .wrap { padding: 14px 14px 18px; max-width: 980px; margin: 0 auto; }
    header {
      display: flex; justify-content: space-between; gap: 12px; align-items: flex-start;
      margin-bottom: 10px;
    }
    h1 { margin: 0; font-size: 1.2rem; letter-spacing: -0.02em; color: var(--header); }
    .sub { color: var(--muted); font-size: 0.78rem; margin-top: 4px; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; }
    button, select {
      appearance: none; border: 1px solid var(--line); background: #fff;
      color: var(--text); border-radius: 8px; padding: 7px 11px; font-size: 0.84rem;
      cursor: pointer;
    }
    button:hover, select:hover { border-color: var(--accent); }
    button.primary {
      background: linear-gradient(180deg, #3b8ee0, #2f7ed8);
      border-color: #2a6fbe; color: #fff; font-weight: 650;
    }
    .status { color: var(--muted); font-size: 0.76rem; margin-bottom: 10px; min-height: 1.1em; }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 12px;
      margin-bottom: 12px;
      box-shadow: 0 1px 2px rgba(31, 42, 55, 0.04);
    }
    .period { font-size: 0.98rem; font-weight: 700; margin-bottom: 4px; color: var(--header); }
    .announce { color: var(--muted); font-size: 0.8rem; margin-bottom: 8px; }
    .summary { display: flex; flex-direction: column; gap: 5px; }
    .line {
      font-size: 0.86rem; line-height: 1.45;
      padding: 8px 10px; border-radius: 8px; background: #f7fafc;
      border: 1px solid #e7eef5;
    }
    .line.depth_1 { border-left: 3px solid var(--accent); font-weight: 650; }
    .line.depth_2 { border-left: 3px solid #8eb8e8; }
    .line.depth_3, .line.depth_4 { border-left: 3px solid #f0b27a; color: #44566b; font-size: 0.8rem; }
    .section-block { margin-bottom: 14px; }
    .section-title {
      margin: 0 0 8px; font-size: 1.02rem; color: var(--header); font-weight: 800;
      display: flex; justify-content: space-between; align-items: baseline; gap: 8px;
      padding-bottom: 6px; border-bottom: 2px solid #cfe2f5;
    }
    .section-title .hint { color: var(--muted); font-size: 0.74rem; font-weight: 400; }
    .table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    table {
      width: 100%; border-collapse: collapse; min-width: 560px;
      font-size: 0.8rem;
    }
    th, td {
      border: 1px solid var(--line); padding: 8px 6px; text-align: center;
      white-space: nowrap;
    }
    th { background: var(--accent-soft); color: var(--header); font-weight: 650; }
    td.label, th.label { text-align: left; color: var(--text); background: #f5f8fb; }
    .links { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 4px; }
    .links a { color: var(--accent); font-size: 0.8rem; text-decoration: none; }
    .links a:hover { text-decoration: underline; }
    .empty { color: var(--muted); padding: 24px 8px; text-align: center; }

    /* Hourly — date pills live inside the grid (날씨누리 style), not as extra tabs */
    .hourly-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .hourly {
      display: grid;
      grid-template-columns: 78px 1fr;
      min-width: 100%;
      font-size: 0.74rem;
      background: #fff;
    }
    .hourly-labels {
      display: flex; flex-direction: column;
      color: #5d7086; font-weight: 650;
      border-right: 1px solid var(--line);
      background: #f7fafc;
      position: sticky; left: 0; z-index: 3;
    }
    .hourly-labels > div {
      height: 40px; display: flex; align-items: center; padding: 0 8px;
      border-bottom: 1px solid var(--line);
    }
    .hourly-labels > .date-label-row { height: 44px; }
    .hourly-labels > .chart-label {
      height: 132px; flex-direction: column; justify-content: center; gap: 6px; align-items: flex-start;
    }
    .hourly-labels .legend {
      display: flex; align-items: center; gap: 6px; font-size: 0.7rem; font-weight: 600;
    }
    .hourly-labels .lg-temp::before,
    .hourly-labels .lg-feels::before {
      content: ""; width: 16px; height: 0; border-top: 2.5px solid var(--chart); display: inline-block;
    }
    .hourly-labels .lg-feels::before {
      border-top: 2px dashed var(--feels);
    }
    .hourly-scroll { overflow: visible; }
    .hourly-cols {
      position: relative;
      display: grid;
      grid-auto-flow: column;
      grid-auto-columns: 60px;
    }
    .hourly-date-track {
      position: absolute;
      left: 0; top: 0; height: 44px;
      z-index: 4; pointer-events: none;
    }
    .hourly-date-group {
      position: absolute; top: 4px; height: 36px;
      display: flex; align-items: center; gap: 6px;
      padding-left: 4px; white-space: nowrap;
      overflow: visible;
    }
    .date-pill {
      display: inline-flex; align-items: center; justify-content: center;
      min-width: 72px; height: 28px; padding: 0 10px;
      border-radius: 999px; font-size: 0.78rem; font-weight: 700;
      border: 1px solid var(--accent); background: #fff; color: var(--header);
      box-shadow: 0 1px 2px rgba(31, 95, 168, 0.08);
    }
    .date-pill.active {
      background: var(--accent); border-color: var(--accent); color: #fff;
    }
    .date-pill.wd-0 { color: var(--sun); border-color: #f0a0a0; }
    .date-pill.active.wd-0 { background: #d64545; border-color: #d64545; color: #fff; }
    .date-pill.wd-6 { color: var(--sat); }
    /* --sat equals --accent: without this, an active (today) Saturday pill is blue on blue. */
    .date-pill.active.wd-6 { color: #fff; }
    .date-range {
      font-size: 0.7rem; color: var(--muted); font-weight: 600;
    }
    .date-range .tmin { color: var(--temp-min); }
    .date-range .tmax { color: var(--temp-max); }
    .hcol {
      border-right: 1px solid #edf2f7;
      text-align: center;
      background: #fff;
    }
    .hcol.day-start {
      border-left: 1px dashed #9ec2e8;
    }
    .hcol > div {
      height: 40px; display: flex; align-items: center; justify-content: center;
      border-bottom: 1px solid var(--line); padding: 0 2px;
    }
    .hcol .date-spacer {
      height: 44px; border-bottom: 1px solid var(--line);
      background: #fbfdff;
    }
    .hcol .time-cell { font-weight: 700; color: #334155; }
    .hcol img.wic { width: 36px; height: 36px; image-rendering: auto; }
    .hcol .chart-cell { height: 132px; position: relative; overflow: visible; background: #fbfdff; }
    .hcol .temp-point, .hcol .feels-point {
      position: absolute; left: 50%; transform: translate(-50%, -50%);
      white-space: nowrap; z-index: 2; font-weight: 700;
    }
    .hcol .temp-point { color: var(--chart); font-size: 0.8rem; }
    .hcol .feels-point { color: var(--feels); font-size: 0.7rem; font-weight: 600; }
    .hourly-svg {
      position: absolute;
      left: 0;
      top: 124px; /* 날짜(44)+시각(40)+날씨(40) */
      height: 132px;
      overflow: visible;
      pointer-events: none;
      z-index: 1;
    }

    /* Daily KMA grid */
    .daily-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .daily-grid {
      display: grid;
      grid-auto-flow: row;
      min-width: max-content;
      font-size: 0.74rem;
      border: 1px solid var(--line);
      border-radius: 10px;
      overflow: hidden;
      background: #fff;
    }
    .dg-cell {
      min-height: 38px;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      border-right: 1px solid var(--line);
      border-bottom: 1px solid var(--line);
      padding: 4px 2px;
      text-align: center;
      background: #fff;
    }
    .dg-row-label {
      position: sticky; left: 0; z-index: 2;
      background: #f5f8fb;
      font-weight: 700; color: #5d7086;
      align-items: flex-start; padding-left: 10px;
    }
    .dg-date {
      background: #f0f6fc;
      color: #1f2a37; font-weight: 700; font-size: 0.74rem; line-height: 1.25;
      min-height: 52px;
    }
    .dg-date .rel { display: block; font-size: 0.68rem; font-weight: 600; color: var(--muted); }
    .dg-date.wd-0 { color: var(--sun); background: #fff5f5; }
    .dg-date.wd-6 { color: var(--sat); background: #f0f6ff; }
    .dg-date.today { background: var(--today); box-shadow: inset 0 0 0 2px #f0c36a; }
    .dg-ampm { color: var(--muted); font-size: 0.7rem; background: #fafcfe; }
    .dg-icon {
      min-height: 64px; gap: 2px; padding-top: 6px; padding-bottom: 6px;
    }
    .dg-icon img.wic { width: 48px; height: 48px; }
    .dg-icon .sky {
      font-size: 0.62rem; color: #5d7086; line-height: 1.15;
      max-width: 56px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    }
    .dg-temp { font-weight: 800; font-size: 0.95rem; }
    .dg-temp.min { color: var(--temp-min); }
    .dg-temp.max { color: var(--temp-max); }
    .dg-pop { color: #44566b; font-weight: 600; }
    .dg-span2 { grid-column: span 2; }

    .current-grid {
      display: grid;
      grid-template-columns: auto 1fr;
      gap: 12px 16px;
      align-items: center;
    }
    .current-temp {
      font-size: 2.2rem; font-weight: 800; letter-spacing: -0.03em;
      line-height: 1; color: var(--header);
    }
    .current-meta { color: var(--muted); font-size: 0.82rem; display: flex; flex-direction: column; gap: 4px; }
    .chip-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
    .chip {
      font-size: 0.75rem; padding: 5px 8px; border-radius: 999px;
      background: var(--accent-soft); border: 1px solid #cfe2f5; color: #335978;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>Korea Weather</h1>
        <div class="sub">weather.go.kr · 동네예보 · 단기예보 종합 · 시간별 차트</div>
      </div>
      <div class="actions">
        <select id="region-filter" title="지역"></select>
        <button class="primary" id="refresh-btn">새로고침</button>
      </div>
    </header>
    <div class="status" id="status">불러오는 중…</div>
    <div id="main"></div>
    <div class="links">
      <a id="source-link" href="https://www.weather.go.kr/w/forecast/overall/short-term.do" target="_blank" rel="noreferrer">단기예보 종합</a>
      <a id="pdf-link" href="#" target="_blank" rel="noreferrer" style="display:none;">PDF 통보문</a>
      <a href="https://www.weather.go.kr/w/index.do" target="_blank" rel="noreferrer">날씨누리</a>
    </div>
  </div>
  <script>
    const statusEl = document.getElementById("status");
    const mainEl = document.getElementById("main");
    const regionFilter = document.getElementById("region-filter");
    const refreshBtn = document.getElementById("refresh-btn");
    const sourceLink = document.getElementById("source-link");
    const pdfLink = document.getElementById("pdf-link");

    let payload = null;
    let nextId = 1;
    const pending = new Map();

    function post(msg) {
      parent.postMessage(msg, "*");
    }

    function request(method, params) {
      const id = nextId++;
      return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        post({ jsonrpc: "2.0", id, method, params });
        setTimeout(() => {
          if (pending.has(id)) {
            pending.delete(id);
            reject(new Error("timeout"));
          }
        }, 30000);
      });
    }

    function dash(v) {
      if (v === null || v === undefined || v === "" || v === "-") return "-";
      return String(v);
    }

    function escapeHtml(s) {
      return String(s)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function numOrNull(v) {
      if (v === null || v === undefined || v === "" || v === "-") return null;
      const n = parseFloat(String(v).replace(/[^\d.-]/g, ""));
      return Number.isFinite(n) ? n : null;
    }

    function stripTempUnit(v) {
      const n = numOrNull(v);
      return n === null ? "-" : String(n);
    }

    function looksLikeWeather(obj) {
      return !!(
        obj &&
        typeof obj === "object" &&
        (obj.hourly || obj.daily || obj.region || obj.current || obj.kind === "dong")
      );
    }

    function parsePayload(result) {
      if (!result) return null;
      // Already a weather object (or host passed structuredContent only).
      if (looksLikeWeather(result)) return result;
      if (looksLikeWeather(result.structuredContent)) return result.structuredContent;
      const text = result?.content?.find((c) => c.type === "text")?.text;
      if (!text) return null;
      try {
        const parsed = JSON.parse(text);
        if (looksLikeWeather(parsed)) return parsed;
        if (parsed && typeof parsed === "object") return parsed;
        return { summary: text };
      } catch {
        // Truncated JSON from stream → treat as missing so we can auto-refetch.
        if (/truncated/i.test(text) || text.trimStart().startsWith("{")) return null;
        return { summary: text };
      }
    }

    function fillRegionOptions(regions, currentId) {
      regionFilter.innerHTML = "";
      for (const r of regions || []) {
        const opt = document.createElement("option");
        opt.value = r.stn_id;
        opt.textContent = r.name;
        regionFilter.appendChild(opt);
      }
      if (currentId) regionFilter.value = String(currentId);
    }

    function reportSize() {
      const height = Math.ceil(document.documentElement.getBoundingClientRect().height);
      post({
        jsonrpc: "2.0",
        method: "ui/notifications/size-changed",
        params: { height: height || 480, width: window.innerWidth },
      });
    }

    function weekdayKo(dateStr) {
      try {
        const d = new Date(dateStr + "T00:00:00");
        return ["일","월","화","수","목","금","토"][d.getDay()];
      } catch { return ""; }
    }

    function weekdayIdx(dateStr) {
      try {
        return new Date(dateStr + "T00:00:00").getDay();
      } catch { return -1; }
    }

    function todayIso() {
      const d = new Date();
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return y + "-" + m + "-" + day;
    }

    function relativeDayLabel(dateStr, today) {
      if (!dateStr) return "";
      try {
        const a = new Date(today + "T00:00:00");
        const b = new Date(dateStr + "T00:00:00");
        const diff = Math.round((b - a) / 86400000);
        if (diff === 0) return "오늘";
        if (diff === 1) return "내일";
        if (diff === 2) return "모레";
      } catch {}
      return "";
    }

    function weatherIcon(url, alt, size) {
      if (!url) return '<span style="color:#8a97a8">' + escapeHtml(dash(alt)) + "</span>";
      const px = size || 36;
      return (
        '<img class="wic" src="' + escapeHtml(url) + '" alt="' + escapeHtml(dash(alt)) +
        '" title="' + escapeHtml(dash(alt)) + '" width="' + px + '" height="' + px +
        '" loading="lazy" referrerpolicy="no-referrer" />'
      );
    }

    function renderTable(days, rows) {
      if (!days || !days.length || !rows || !rows.length) return "";
      let head = "<tr><th class='label'>예보요소</th>";
      for (const d of days) head += "<th>" + escapeHtml(d) + "</th>";
      head += "</tr>";
      let body = "";
      for (const row of rows) {
        body += "<tr><td class='label'>" + escapeHtml(row.label) + "</td>";
        const vals = row.values || [];
        for (let i = 0; i < days.length; i++) {
          body += "<td>" + escapeHtml(dash(vals[i])) + "</td>";
        }
        body += "</tr>";
      }
      return (
        '<div class="section-title">기온·해상</div>' +
        '<div class="panel table-wrap"><table><thead>' + head +
        "</thead><tbody>" + body + "</tbody></table></div>"
      );
    }

    function dayRangesFromHourly(hourly, daily) {
      const byDate = {};
      for (const h of hourly || []) {
        const date = h.date || "";
        if (!date) continue;
        if (!byDate[date]) byDate[date] = { date: date, temps: [] };
        const t = numOrNull(h.temp);
        if (t !== null) byDate[date].temps.push(t);
      }
      for (const d of daily || []) {
        const date = d.date || "";
        if (!date) continue;
        if (!byDate[date]) byDate[date] = { date: date, temps: [] };
        byDate[date].min = numOrNull(d.min_temp || d["최저기온"]);
        byDate[date].max = numOrNull(d.max_temp || d["최고기온"]);
      }
      return Object.keys(byDate).sort().map((date) => {
        const row = byDate[date];
        const temps = row.temps || [];
        const min = row.min != null ? row.min : (temps.length ? Math.min(...temps) : null);
        const max = row.max != null ? row.max : (temps.length ? Math.max(...temps) : null);
        return { date, min, max };
      });
    }

    function renderHourly(hourly, site, daily) {
      if (!hourly || !hourly.length) return "";
      const temps = hourly.map((h) => numOrNull(h.temp));
      const feels = hourly.map((h) => numOrNull(h.feels_like));
      const all = temps.concat(feels).filter((t) => t !== null);
      const tMin = all.length ? Math.min(...all) - 1 : 0;
      const tMax = all.length ? Math.max(...all) + 1 : 30;
      const span = Math.max(tMax - tMin, 1);
      const chartH = 132;
      const padY = 20;
      const yOf = (t) =>
        t === null ? null : padY + ((tMax - t) / span) * (chartH - padY * 2);
      const ys = temps.map(yOf);
      const yf = feels.map(yOf);

      const colW = 60;
      function polyPoints(arr) {
        const pts = [];
        for (let i = 0; i < arr.length; i++) {
          if (arr[i] === null) continue;
          pts.push((i * colW + colW / 2) + "," + arr[i]);
        }
        return pts;
      }
      const polyTemp = polyPoints(ys);
      const polyFeels = polyPoints(yf);
      const svgW = hourly.length * colW;
      const svg =
        '<svg class="hourly-svg" width="' + svgW + '" height="' + chartH +
        '" viewBox="0 0 ' + svgW + " " + chartH +
        '" preserveAspectRatio="none" aria-hidden="true">' +
        (polyFeels.length
          ? '<polyline fill="none" stroke="#8a97a8" stroke-width="2" stroke-dasharray="5 4" points="' +
            polyFeels.join(" ") + '" />' +
            polyFeels.map((p) => {
              const [x, y] = p.split(",");
              return '<circle cx="' + x + '" cy="' + y + '" r="2.2" fill="#8a97a8" />';
            }).join("")
          : "") +
        '<polyline fill="none" stroke="#2f7ed8" stroke-width="2.4" points="' +
        polyTemp.join(" ") + '" />' +
        polyTemp.map((p) => {
          const [x, y] = p.split(",");
          return '<circle cx="' + x + '" cy="' + y + '" r="3" fill="#2f7ed8" />';
        }).join("") +
        "</svg>";

      const ranges = dayRangesFromHourly(hourly, daily);
      const rangeByDate = {};
      for (const r of ranges) rangeByDate[r.date] = r;

      // Group columns by date for in-grid date pills (날씨누리).
      const groups = [];
      for (let i = 0; i < hourly.length; i++) {
        const date = hourly[i].date || "";
        if (!groups.length || groups[groups.length - 1].date !== date) {
          groups.push({ date: date, start: i, count: 1 });
        } else {
          groups[groups.length - 1].count += 1;
        }
      }

      let dateTrack = '<div class="hourly-date-track" style="width:' + svgW + 'px">';
      for (let g = 0; g < groups.length; g++) {
        const grp = groups[g];
        const wd = weekdayIdx(grp.date);
        const md = grp.date
          ? (grp.date.slice(5).replace("-", ".") + " " + weekdayKo(grp.date))
          : "";
        const range = rangeByDate[grp.date] || {};
        const showRange = g > 0 && (range.min !== null || range.max !== null);
        const rangeHtml = showRange
          ? ('<span class="date-range">최저 <span class="tmin">' +
              (range.min !== null ? range.min + "℃" : "-") +
              '</span> | 최고 <span class="tmax">' +
              (range.max !== null ? range.max + "℃" : "-") +
              "</span></span>")
          : "";
        dateTrack +=
          '<div class="hourly-date-group" style="left:' + (grp.start * colW) +
            'px;width:' + (grp.count * colW) + 'px">' +
            '<span class="date-pill' +
              (g === 0 ? " active" : "") +
              (wd === 0 ? " wd-0" : wd === 6 ? " wd-6" : "") +
              '">' + escapeHtml(md) + "</span>" +
            rangeHtml +
          "</div>";
      }
      dateTrack += "</div>";

      let cols = "";
      let prevDate = "";
      for (let i = 0; i < hourly.length; i++) {
        const h = hourly[i];
        const date = h.date || "";
        const dayStart = date && date !== prevDate;
        prevDate = date || prevDate;
        const y = ys[i];
        const yFeel = yf[i];
        const tempLabel = temps[i] !== null ? (temps[i] + "℃") : "-";
        const feelLabel = feels[i] !== null ? (feels[i] + "℃") : "";
        cols +=
          '<div class="hcol' + (dayStart ? " day-start" : "") +
            '" data-date="' + escapeHtml(date) + '">' +
            '<div class="date-spacer"></div>' +
            '<div class="time-cell">' + escapeHtml(dash(h.hour_label || h.time)) + "</div>" +
            "<div>" + weatherIcon(h.icon_url, h.condition, 36) + "</div>" +
            '<div class="chart-cell">' +
              (y !== null
                ? '<span class="temp-point" style="top:' + Math.max(12, y - 12) + 'px">' +
                  escapeHtml(tempLabel) + "</span>"
                : "") +
              (yFeel !== null && feelLabel
                ? '<span class="feels-point" style="top:' + Math.min(chartH - 10, yFeel + 14) + 'px">' +
                  escapeHtml(feelLabel) + "</span>"
                : "") +
            "</div>" +
            "<div>" + escapeHtml(dash(h.precip_intensity)) + "</div>" +
            "<div>" + escapeHtml(dash(h.precip_prob)) + "</div>" +
            "<div title=\"" + escapeHtml(dash(h.wind)) + "\">" +
              escapeHtml(dash(h.wind_short || h.wind)) +
            "</div>" +
            "<div>" + escapeHtml(dash(h.humidity)) + "</div>" +
          "</div>";
      }

      const siteHint = site && site.label
        ? ("대표지점 " + site.label + " · 3시간")
        : "3시간 간격";

      return (
        '<div class="section-block">' +
          '<div class="section-title">시간별 예보' +
            '<span class="hint">' + escapeHtml(siteHint) + "</span></div>" +
          '<div class="panel hourly-wrap" id="hourly-scroll"><div class="hourly">' +
            '<div class="hourly-labels">' +
              '<div class="date-label-row">날짜</div>' +
              "<div>시각</div><div>날씨</div>" +
              '<div class="chart-label">' +
                '<span class="legend lg-temp">기온</span>' +
                '<span class="legend lg-feels">체감온도</span>' +
              "</div>" +
              "<div>강수강도</div><div>강수확률</div>" +
              "<div>바람</div><div>습도</div>" +
            "</div>" +
            '<div class="hourly-scroll"><div class="hourly-cols">' +
              dateTrack + svg + cols +
            "</div></div></div></div>" +
        "</div>"
      );
    }

    function renderCurrent(current, location) {
      if (!current || !Object.keys(current).length) return "";
      const temp = dash(current.temp || current["기온"]);
      const sky = dash(current.condition || current["날씨"]);
      const feels = dash(current.feels_like || current["체감온도"]);
      const humid = dash(current.humidity || current["습도"]);
      const wind = dash(current.wind || current["바람"]);
      const iconUrl = current.icon_url || "";
      const title = (location && (location.name || location.address)) || "현재 날씨";
      const chips = [
        feels !== "-" ? ("체감 " + feels + "℃") : null,
        humid !== "-" ? ("습도 " + humid) : null,
        wind !== "-" ? ("바람 " + wind) : null,
        current["미세먼지"] ? ("미세 " + current["미세먼지"]) : null,
        current["초미세먼지"] ? ("초미세 " + current["초미세먼지"]) : null,
      ].filter(Boolean).map((t) => '<span class="chip">' + escapeHtml(t) + "</span>").join("");
      return (
        '<div class="section-title">현재 날씨<span class="hint">' +
          escapeHtml(title) + "</span></div>" +
        '<div class="panel">' +
          '<div class="current-grid">' +
            weatherIcon(iconUrl, sky, 56) +
            "<div>" +
              '<div class="current-temp">' + escapeHtml(temp) +
                (temp !== "-" ? "℃" : "") + "</div>" +
              '<div class="current-meta">' +
                "<div>" + escapeHtml(sky) + "</div>" +
                (current["관측시각"]
                  ? "<div>" + escapeHtml(current["관측시각"]) + "</div>"
                  : "") +
              "</div>" +
            "</div>" +
          "</div>" +
          (chips ? '<div class="chip-row">' + chips + "</div>" : "") +
        "</div>"
      );
    }

    function renderDaily(daily) {
      if (!daily || !daily.length) return "";
      const today = todayIso();
      const days = daily.slice(0, 10);
      const n = days.length;

      let html = '<div class="daily-grid" style="grid-template-columns: 72px repeat(' +
        (n * 2) + ', 58px)">';

      html += '<div class="dg-cell dg-row-label">날짜</div>';
      for (let i = 0; i < n; i++) {
        const d = days[i];
        const date = d.date || "";
        const wd = weekdayIdx(date);
        const dayNum = date ? Number(date.split("-")[2]) : "";
        const rel = relativeDayLabel(date, today);
        const label = (dayNum ? (dayNum + "일(" + weekdayKo(date) + ")") : dash(d.label));
        html +=
          '<div class="dg-cell dg-date dg-span2' +
            (wd === 0 ? " wd-0" : wd === 6 ? " wd-6" : "") +
            (rel === "오늘" ? " today" : "") +
            '">' +
            escapeHtml(label) +
            (rel ? '<span class="rel">' + escapeHtml(rel) + "</span>" : "") +
          "</div>";
      }

      html += '<div class="dg-cell dg-row-label">시각</div>';
      for (let i = 0; i < n; i++) {
        html += '<div class="dg-cell dg-ampm">오전</div><div class="dg-cell dg-ampm">오후</div>';
      }

      html += '<div class="dg-cell dg-row-label">날씨</div>';
      for (let i = 0; i < n; i++) {
        const d = days[i];
        const amSky = d.am_sky || d["오전날씨"] || "";
        const pmSky = d.pm_sky || d["오후날씨"] || "";
        html +=
          '<div class="dg-cell dg-icon">' +
            weatherIcon(d.am_icon_url, amSky || "오전", 48) +
            (amSky ? '<div class="sky">' + escapeHtml(amSky) + "</div>" : "") +
          "</div>" +
          '<div class="dg-cell dg-icon">' +
            weatherIcon(d.pm_icon_url, pmSky || "오후", 48) +
            (pmSky ? '<div class="sky">' + escapeHtml(pmSky) + "</div>" : "") +
          "</div>";
      }

      html += '<div class="dg-cell dg-row-label">기온</div>';
      for (let i = 0; i < n; i++) {
        const d = days[i];
        const mn = stripTempUnit(d.min_temp || d["최저기온"]);
        const mx = stripTempUnit(d.max_temp || d["최고기온"]);
        html +=
          '<div class="dg-cell dg-temp min">' + escapeHtml(mn) + "</div>" +
          '<div class="dg-cell dg-temp max">' + escapeHtml(mx) + "</div>";
      }

      html += '<div class="dg-cell dg-row-label">강수확률</div>';
      for (let i = 0; i < n; i++) {
        const d = days[i];
        html +=
          '<div class="dg-cell dg-pop">' + escapeHtml(dash(d.am_pop || d["오전강수확률"])) + "</div>" +
          '<div class="dg-cell dg-pop">' + escapeHtml(dash(d.pm_pop || d["오후강수확률"])) + "</div>";
      }

      html += "</div>";
      return (
        '<div class="section-block">' +
          '<div class="section-title">일별 예보' +
            '<span class="hint">날짜 · 오전/오후 아이콘 · 기온 · 강수확률</span></div>' +
          '<div class="panel daily-wrap">' + html + "</div>" +
        "</div>"
      );
    }

    function render() {
      const hasShort = payload && (payload.summary_lines || payload.days || payload.rows);
      const hasDong = payload && (payload.current || payload.daily || payload.kind === "dong");
      if (!payload || (!payload.region && !hasDong && !(payload.hourly || []).length)) {
        statusEl.textContent = "날씨 데이터가 없습니다.";
        mainEl.innerHTML = '<div class="empty">도구를 다시 호출해 주세요.</div>';
        reportSize();
        return;
      }

      fillRegionOptions(payload.regions, payload.region && payload.region.stn_id);
      statusEl.textContent = [
        payload.region && payload.region.name ? ("지역 " + payload.region.name) : null,
        payload.location && payload.location.name ? payload.location.name : null,
        payload.hourly_site && payload.hourly_site.label
          ? ("대표지점 " + payload.hourly_site.label)
          : null,
        payload.announce || null,
        payload.resolve_note || null,
        payload.fetched_at ? ("갱신 " + payload.fetched_at) : null,
      ].filter(Boolean).join(" · ");

      const lines = (payload.summary_lines || []).map((item) => {
        const depth = item.depth || "depth_2";
        const text = typeof item === "string" ? item : item.text;
        return '<div class="line ' + escapeHtml(depth) + '">' + escapeHtml(text) + "</div>";
      }).join("");

      let shortPanel = "";
      if (hasShort) {
        shortPanel =
          '<div class="panel">' +
            '<div class="period">' + escapeHtml(dash(payload.period)) + "</div>" +
            '<div class="announce">' + escapeHtml(dash(payload.announce)) + "</div>" +
            '<div class="summary">' + (lines || '<div class="empty">요약 없음</div>') + "</div>" +
          "</div>";
      }

      // Match weather.go.kr layout: 일별 예보 first, then 시간별 예보.
      mainEl.innerHTML =
        renderDaily(payload.daily) +
        renderHourly(payload.hourly, payload.hourly_site, payload.daily) +
        renderCurrent(payload.current, payload.location) +
        shortPanel +
        renderTable(payload.days, payload.rows);

      if (payload.source_url) sourceLink.href = payload.source_url;
      if (payload.pdf_url) {
        pdfLink.href = payload.pdf_url;
        pdfLink.style.display = "";
      } else {
        pdfLink.style.display = "none";
      }
      reportSize();
    }

    function applyResult(result) {
      payload = parsePayload(result);
      render();
    }

    let lastToolInput = null;

    window.addEventListener("message", (event) => {
      const data = event.data;
      if (!data || data.jsonrpc !== "2.0") return;
      if (data.id !== undefined && (data.result !== undefined || data.error)) {
        const waiter = pending.get(data.id);
        if (!waiter) return;
        pending.delete(data.id);
        if (data.error) waiter.reject(new Error(data.error.message || "error"));
        else waiter.resolve(data.result);
        return;
      }
      if (data.method === "ui/notifications/tool-input") {
        const args = data.params && data.params.arguments;
        if (args && typeof args === "object") lastToolInput = args;
        return;
      }
      if (data.method === "ui/notifications/tool-result") {
        applyResult(data.params || {});
      }
    });


    function readBootstrap() {
      const boot = window.__MCP_HOST_BOOTSTRAP__;
      if (boot && boot.toolResult) {
        applyResult(boot.toolResult);
        return true;
      }
      return false;
    }

    function hasWeatherPayload() {
      return !!(payload && (payload.hourly || payload.daily || payload.current || payload.region));
    }

    async function reload(region) {
      statusEl.textContent = "새로고침 중…";
      try {
        const kind = payload && payload.kind;
        const locName = payload && payload.location && payload.location.name;
        const input = lastToolInput || {};
        let args;
        if (region) {
          args = { region: region };
        } else if (input.location) {
          args = { location: input.location };
        } else if (input.region) {
          args = { region: input.region };
        } else if (kind === "dong" && locName) {
          args = { location: locName };
        } else {
          args = { region: regionFilter.value || "전국" };
        }
        const result = await request("tools/call", {
          name: "get_weather",
          arguments: args,
        });
        applyResult(result);
        if (!hasWeatherPayload()) {
          statusEl.textContent = "날씨 데이터가 없습니다.";
        }
      } catch (err) {
        statusEl.textContent = "새로고침 실패: " + (err && err.message ? err.message : err);
      }
    }

    refreshBtn.addEventListener("click", () => reload());
    regionFilter.addEventListener("change", () => reload(regionFilter.value));

    (async function connect() {
      // Host injects __MCP_HOST_BOOTSTRAP__ AFTER this script; wait a tick.
      readBootstrap();
      await new Promise((r) => setTimeout(r, 0));
      readBootstrap();
      try {
        await request("ui/initialize", {
          appInfo: { name: "Korea Weather", version: "3.4.1" },
          appCapabilities: {},
          protocolVersion: "2026-01-26",
        });
        post({ jsonrpc: "2.0", method: "ui/notifications/initialized" });
        // Host pushes tool-result after initialized; give it a couple of frames.
        await new Promise((r) => setTimeout(r, 0));
        readBootstrap();
        await new Promise((r) => setTimeout(r, 50));
        if (!hasWeatherPayload()) {
          // Same path as the Refresh button — fetch via host tools/call.
          await reload();
        }
        reportSize();
      } catch (err) {
        readBootstrap();
        if (!hasWeatherPayload()) {
          try {
            await reload();
          } catch (_) {
            statusEl.textContent = "호스트 연결 실패: " + (err && err.message ? err.message : err);
          }
        }
      }
    })();
  </script>
</body>
</html>
"""
