"""MCP Apps HTML for youtube-advisor transcript viewer."""

VIEW_URI = "ui://youtube-advisor/transcript.html"

TRANSCRIPT_HTML = r"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>YouTube Advisor</title>
  <style>
    :root {
      --bg: #f6f4f1;
      --panel: #ffffff;
      --text: #1f2430;
      --muted: #6b7280;
      --line: #e5e1da;
      --accent: #c4302b;
      --accent-soft: #fdecea;
      --header: #1f2430;
      --ko: #0f6b4c;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0; padding: 0;
      background: linear-gradient(180deg, #fff7f6 0%, var(--bg) 160px);
      color: var(--text);
      font-family: "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
      min-height: 100%;
    }
    .wrap { padding: 14px 14px 18px; max-width: 980px; margin: 0 auto; }
    header {
      display: flex; justify-content: space-between; gap: 12px; align-items: flex-start;
      margin-bottom: 10px;
    }
    h1 { margin: 0; font-size: 1.15rem; letter-spacing: -0.02em; color: var(--header); }
    .sub { color: var(--muted); font-size: 0.78rem; margin-top: 4px; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; }
    button, input {
      appearance: none; border: 1px solid var(--line); background: #fff;
      color: var(--text); border-radius: 8px; padding: 7px 11px; font-size: 0.84rem;
    }
    button { cursor: pointer; }
    button:hover { border-color: var(--accent); }
    button.primary {
      background: linear-gradient(180deg, #d44540, #c4302b);
      border-color: #b02b27; color: #fff; font-weight: 650;
    }
    input.search { min-width: 180px; }
    .status { color: var(--muted); font-size: 0.76rem; margin-bottom: 10px; min-height: 1.1em; }
    .hero {
      display: grid; grid-template-columns: 168px 1fr; gap: 12px;
      background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
      padding: 12px; margin-bottom: 12px;
    }
    .hero img {
      width: 168px; height: 94px; object-fit: cover; border-radius: 8px; background: #111;
    }
    .meta { display: flex; flex-direction: column; gap: 4px; }
    .meta .title { font-weight: 750; font-size: 1.02rem; }
    .chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
    .chip {
      font-size: 0.72rem; border: 1px solid var(--line); border-radius: 999px;
      padding: 2px 8px; color: var(--muted); background: #fafafa;
    }
    .chip.warn { color: #9a3412; background: #fff7ed; border-color: #fed7aa; }
    .panel {
      background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
      padding: 8px 10px; margin-bottom: 12px;
    }
    .block { padding: 10px 6px; border-bottom: 1px solid var(--line); }
    .block:last-child { border-bottom: 0; }
    .ts {
      display: inline-block; font-variant-numeric: tabular-nums; font-size: 0.78rem;
      color: var(--accent); text-decoration: none; font-weight: 700; margin-bottom: 4px;
    }
    .orig { color: #374151; font-size: 0.9rem; line-height: 1.5; }
    .ko { color: var(--ko); font-size: 0.9rem; line-height: 1.5; margin-top: 4px; }
    .label { font-size: 0.68rem; font-weight: 700; letter-spacing: 0.04em; color: var(--muted); }
    .empty { color: var(--muted); padding: 24px 8px; text-align: center; }
    a.watch { color: var(--accent); font-size: 0.8rem; text-decoration: none; }
    @media (max-width: 640px) {
      .hero { grid-template-columns: 1fr; }
      .hero img { width: 100%; height: auto; aspect-ratio: 16/9; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>YouTube Advisor</h1>
        <div class="sub">자막 스크립트 · 시간 링크로 해당 장면 이동</div>
      </div>
      <div class="actions">
        <input id="search" class="search" type="search" placeholder="스크립트 검색" />
        <button id="refresh-btn" class="primary" type="button">새로고침</button>
      </div>
    </header>
    <div id="status" class="status"></div>
    <div id="main"><div class="empty">스크립트를 불러오는 중…</div></div>
  </div>
  <script>
    const statusEl = document.getElementById("status");
    const mainEl = document.getElementById("main");
    const searchEl = document.getElementById("search");
    const refreshBtn = document.getElementById("refresh-btn");

    let payload = null;
    let nextId = 1;
    const pending = new Map();
    let lastToolInput = null;

    function post(msg) { parent.postMessage(msg, "*"); }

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

    function escapeHtml(s) {
      return String(s == null ? "" : s)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function fmtTs(sec) {
      sec = Math.max(0, Math.floor(Number(sec) || 0));
      const h = Math.floor(sec / 3600);
      const m = Math.floor((sec % 3600) / 60);
      const s = sec % 60;
      const mm = String(m).padStart(h ? 2 : 1, "0");
      const ss = String(s).padStart(2, "0");
      return h ? (h + ":" + String(m).padStart(2, "0") + ":" + ss) : (m + ":" + ss);
    }

    function looksLikeAdvisor(obj) {
      return !!(obj && typeof obj === "object" && (obj.kind === "youtube-advisor" || obj.blocks || obj.video_id));
    }

    function isTranscriptView(obj) {
      if (!obj || typeof obj !== "object") return false;
      if (obj.ok === false) return true;
      if (obj.thumbnail_url || obj.markdown) return true;
      const first = obj.blocks && obj.blocks[0];
      return !!(first && Object.prototype.hasOwnProperty.call(first, "ko"));
    }

    function parsePayload(result) {
      if (!result) return null;
      if (looksLikeAdvisor(result)) return result;
      if (looksLikeAdvisor(result.structuredContent)) return result.structuredContent;
      const text = result && result.content && result.content.find((c) => c.type === "text");
      const raw = text && text.text;
      if (!raw) return null;
      try {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") return parsed;
        return { summary: raw };
      } catch {
        if (/truncated/i.test(raw) || raw.trimStart().startsWith("{")) return null;
        return { summary: raw };
      }
    }

    function hasPayload() {
      return !!(payload && (payload.blocks || payload.video_id || payload.error));
    }

    function reportSize() {
      const height = Math.ceil(document.documentElement.getBoundingClientRect().height);
      post({
        jsonrpc: "2.0",
        method: "ui/notifications/size-changed",
        params: { height: height || 480, width: window.innerWidth },
      });
    }

    function durationLabel(sec) {
      sec = Math.max(0, Math.floor(Number(sec) || 0));
      return fmtTs(sec);
    }

    function modeLabel(p) {
      if (p.mode === "both" || p.translated) return "영어 + 한국어";
      if (p.pending_translation) return "영어·한국어 번역 대기";
      return p.mode || "-";
    }

    function render() {
      if (!payload) {
        statusEl.textContent = "스크립트 데이터가 없습니다.";
        mainEl.innerHTML = '<div class="empty">도구를 다시 호출해 주세요.</div>';
        reportSize();
        return;
      }
      if (payload.ok === false) {
        statusEl.textContent = payload.error || payload.summary || "자막을 가져오지 못했습니다.";
        mainEl.innerHTML = '<div class="empty">' + escapeHtml(statusEl.textContent) + "</div>";
        reportSize();
        return;
      }

      statusEl.textContent = [
        payload.channel || null,
        payload.duration_sec != null ? ("길이 " + durationLabel(payload.duration_sec)) : null,
        payload.route ? ("경로 " + payload.route) : null,
        payload.block_count != null ? (payload.block_count + "블록") : null,
      ].filter(Boolean).join(" · ");

      const q = (searchEl.value || "").trim().toLowerCase();
      const blocks = (payload.blocks || []).filter((b) => {
        if (!q) return true;
        return String(b.orig || "").toLowerCase().includes(q) || String(b.ko || "").toLowerCase().includes(q);
      });

      const chips = [
        '<span class="chip">' + escapeHtml(modeLabel(payload)) + "</span>",
        payload.track_kind ? ('<span class="chip">' + escapeHtml(payload.track_kind) + "</span>") : "",
        payload.pending_translation ? '<span class="chip warn">영어·한국어 번역 대기</span>' : "",
      ].join("");

      const hero =
        '<div class="hero">' +
          (payload.thumbnail_url
            ? '<img src="' + escapeHtml(payload.thumbnail_url) + '" alt="" referrerpolicy="no-referrer" />'
            : "<div></div>") +
          '<div class="meta">' +
            '<div class="title">' + escapeHtml(payload.title || payload.video_id || "YouTube") + "</div>" +
            '<div class="sub">' + escapeHtml(payload.channel || "-") + "</div>" +
            '<div class="chips">' + chips + "</div>" +
            (payload.url ? '<a class="watch" href="' + escapeHtml(payload.url) + '" target="_blank" rel="noopener">YouTube에서 보기</a>' : "") +
          "</div>" +
        "</div>";

      let list = "";
      if (!blocks.length) {
        list = '<div class="empty">' + (q ? "검색 결과가 없습니다." : "표시할 스크립트 블록이 없습니다.") + "</div>";
      } else {
        list = '<div class="panel">' + blocks.map((b) => {
          const t = Math.floor(Number(b.start) || 0);
          const href = (payload.url || "") + "&t=" + t + "s";
          let body =
            '<div class="label">EN' + (payload.translated_en ? "(번역)" : "") + "</div>" +
            '<div class="orig">' + escapeHtml(b.orig || (payload.pending_translation ? "영어 번역 대기" : "")) + "</div>" +
            '<div class="label">KO' + (payload.translated_ko ? "(번역)" : "") + "</div>" +
            '<div class="ko">' + escapeHtml(b.ko || (payload.pending_translation ? "한국어 번역 대기" : "")) + "</div>";
          return (
            '<div class="block">' +
              '<a class="ts" href="' + escapeHtml(href) + '" target="_blank" rel="noopener">' +
                escapeHtml(fmtTs(t)) +
              "</a>" + body +
            "</div>"
          );
        }).join("") + "</div>";
      }

      mainEl.innerHTML = hero + list;
      reportSize();
    }

    function applyResult(result) {
      const next = parsePayload(result);
      if (next && !isTranscriptView(next) && payload && isTranscriptView(payload)) return;
      if (next && !isTranscriptView(next)) {
        statusEl.textContent = "스크립트 뷰어는 첫 조회 결과만 표시합니다.";
        return;
      }
      payload = next;
      render();
    }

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
        if (boot.toolInput && typeof boot.toolInput === "object") lastToolInput = boot.toolInput;
        return true;
      }
      return false;
    }

    async function reload() {
      statusEl.textContent = "새로고침 중…";
      try {
        const input = lastToolInput || {};
        const url = input.url || (payload && (payload.url || payload.video_id)) || "";
        if (!url) {
          statusEl.textContent = "영상 URL이 없습니다.";
          return;
        }
        const args = { url: url };
        if (input.lang) args.lang = input.lang;
        if (input.block_sec) args.block_sec = input.block_sec;
        const result = await request("tools/call", { name: "get_transcript", arguments: args });
        applyResult(result);
      } catch (err) {
        statusEl.textContent = "새로고침 실패: " + (err && err.message ? err.message : err);
      }
    }

    searchEl.addEventListener("input", () => render());
    refreshBtn.addEventListener("click", () => reload());

    (async function connect() {
      readBootstrap();
      await new Promise((r) => setTimeout(r, 0));
      readBootstrap();
      try {
        await request("ui/initialize", {
          appInfo: { name: "YouTube Advisor", version: "1.0.0" },
          appCapabilities: {},
          protocolVersion: "2026-01-26",
        });
        post({ jsonrpc: "2.0", method: "ui/notifications/initialized" });
        await new Promise((r) => setTimeout(r, 0));
        readBootstrap();
        await new Promise((r) => setTimeout(r, 50));
        if (!hasPayload()) await reload();
        reportSize();
      } catch (err) {
        readBootstrap();
        if (!hasPayload()) {
          try { await reload(); }
          catch (_) {
            statusEl.textContent = "호스트 연결 실패: " + (err && err.message ? err.message : err);
          }
        }
      }
    })();
  </script>
</body>
</html>
"""
