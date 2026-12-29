"""YouTube transcript engine for the youtube-advisor MCP server.

Vendored from agent-skills ``skills/youtube-advisor/scripts/get_transcript.py``.
YouTube blocks most datacenter IPs, so fetch tries several routes in order:
  1. youtube-transcript-api, direct
  2. youtube-transcript-api via proxy (YT_PROXY_URL or WEBSHARE_* env)
  3. Supadata hosted transcript API (SUPADATA_API_KEY, comma separated or Secrets Manager {"keys": [...]}; rotates on quota errors)

Optional keys are loaded from process env first, then Secrets Manager.
Never logs secret values.
"""
from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Sequence

logger = logging.getLogger("youtube-advisor.engine")

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

SUPADATA_SECRET_NAME = "supadataapikey"
YT_PROXY_SECRET_NAME = "ytproxyurl"
WEBSHARE_SECRET_NAME = "webshareproxy"


def _aws_region() -> str:
    return (
        os.environ.get("AWS_REGION")
        or os.environ.get("AWS_DEFAULT_REGION")
        or "us-west-2"
    )


def _secret_payload(secret_name: str) -> dict[str, Any] | str | None:
    try:
        import boto3

        client = boto3.client("secretsmanager", region_name=_aws_region())
        response = client.get_secret_value(SecretId=secret_name)
        raw = (response.get("SecretString") or "").strip()
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return raw
        return data if isinstance(data, dict) else raw
    except Exception as exc:
        logger.info(
            "secret %s not loaded: %s",
            secret_name,
            type(exc).__name__,
        )
        return None


def _first_str(data: dict[str, Any], keys: Sequence[str]) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _ensure_env_from_secret(
    env_name: str,
    secret_name: str,
    json_keys: Sequence[str],
) -> str:
    existing = (os.environ.get(env_name) or "").strip()
    if existing:
        return existing
    payload = _secret_payload(secret_name)
    value = ""
    if isinstance(payload, str):
        value = payload.strip()
    elif isinstance(payload, dict):
        value = _first_str(payload, json_keys)
    if value:
        os.environ[env_name] = value
        logger.info("%s loaded from Secrets Manager: %s", env_name, secret_name)
    return value


_SUPADATA_KEYS: list[str] = []
_supadata_idx = 0
_QUOTA_STATUS = (402, 429)


def _split_keys(raw: str) -> list[str]:
    return [k.strip() for k in re.split(r"[,\s]+", raw or "") if k.strip()]


def _load_supadata_keys() -> None:
    """Fill the Supadata key pool from env (comma separated) or Secrets Manager."""
    global _supadata_idx
    keys = _split_keys(os.environ.get("SUPADATA_API_KEY", ""))
    if not keys:
        payload = _secret_payload(SUPADATA_SECRET_NAME)
        if isinstance(payload, str):
            keys = _split_keys(payload)
        elif isinstance(payload, dict):
            listed = payload.get("keys")
            if isinstance(listed, list):
                keys = [k.strip() for k in listed if isinstance(k, str) and k.strip()]
            if not keys:
                keys = _split_keys(
                    _first_str(payload, ("supadata_api_key", "SUPADATA_API_KEY", "key", "value"))
                )
    # de-duplicate, keep order
    _SUPADATA_KEYS[:] = list(dict.fromkeys(keys))
    _supadata_idx = 0
    if _SUPADATA_KEYS:
        os.environ["SUPADATA_API_KEY"] = ",".join(_SUPADATA_KEYS)


def supadata_available() -> bool:
    if not _SUPADATA_KEYS:
        _SUPADATA_KEYS.extend(_split_keys(os.environ.get("SUPADATA_API_KEY", "")))
    return _supadata_idx < len(_SUPADATA_KEYS)


def load_runtime_secrets() -> None:
    """Load optional YouTube fetch keys from env or Secrets Manager."""
    _load_supadata_keys()
    _ensure_env_from_secret(
        "YT_PROXY_URL",
        YT_PROXY_SECRET_NAME,
        ("yt_proxy_url", "YT_PROXY_URL", "proxy_url", "value"),
    )
    payload = None
    if not (
        (os.environ.get("WEBSHARE_PROXY_USERNAME") or "").strip()
        and (os.environ.get("WEBSHARE_PROXY_PASSWORD") or "").strip()
    ):
        payload = _secret_payload(WEBSHARE_SECRET_NAME)
    if isinstance(payload, dict):
        user = _first_str(
            payload,
            ("webshare_proxy_username", "WEBSHARE_PROXY_USERNAME", "username"),
        )
        password = _first_str(
            payload,
            ("webshare_proxy_password", "WEBSHARE_PROXY_PASSWORD", "password"),
        )
        if user:
            os.environ["WEBSHARE_PROXY_USERNAME"] = user
        if password:
            os.environ["WEBSHARE_PROXY_PASSWORD"] = password
        if user or password:
            logger.info("WEBSHARE proxy loaded from Secrets Manager: %s", WEBSHARE_SECRET_NAME)
    logger.info(
        "runtime keys: supadata=%d yt_proxy=%s webshare=%s",
        len(_SUPADATA_KEYS),
        "yes" if (os.environ.get("YT_PROXY_URL") or "").strip() else "no",
        "yes"
        if (os.environ.get("WEBSHARE_PROXY_USERNAME") or "").strip()
        and (os.environ.get("WEBSHARE_PROXY_PASSWORD") or "").strip()
        else "no",
    )


def parse_video_id(s: str) -> str:
    s = (s or "").strip()
    if ID_RE.match(s):
        return s
    u = urllib.parse.urlparse(s)
    host = (u.hostname or "").lower()
    if host.endswith("youtu.be"):
        vid = u.path.lstrip("/").split("/")[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        q = urllib.parse.parse_qs(u.query)
        if "v" in q:
            vid = q["v"][0]
        else:
            m = re.match(r"^/(embed|shorts|live|v)/([^/?]+)", u.path)
            vid = m.group(2) if m else ""
    else:
        vid = ""
    if not ID_RE.match(vid):
        raise ValueError(f"Cannot parse a YouTube video id from: {s}")
    return vid


def fmt_ts(sec: float) -> str:
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


def metadata(vid: str) -> dict[str, Any]:
    """Title/channel via oEmbed (no key, rarely blocked)."""
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
        f"https://www.youtube.com/watch?v={vid}", safe=""
    )
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            d = json.load(r)
        return {"title": d.get("title"), "channel": d.get("author_name")}
    except Exception:
        return {"title": None, "channel": None}


def proxy_config():
    try:
        from youtube_transcript_api.proxies import GenericProxyConfig, WebshareProxyConfig
    except Exception:
        return None, None
    user, pw = os.getenv("WEBSHARE_PROXY_USERNAME"), os.getenv("WEBSHARE_PROXY_PASSWORD")
    if user and pw:
        return WebshareProxyConfig(proxy_username=user, proxy_password=pw), "webshare"
    url = os.getenv("YT_PROXY_URL")
    if url:
        return GenericProxyConfig(http_url=url, https_url=url), "proxy"
    return None, None


def _segs(fetched):
    return [{"start": round(x.start, 1), "text": x.text.replace("\n", " ")} for x in fetched]


def tracks_library(vid, proxy):
    """Real (non-translated) tracks only. YouTube's own translation endpoint is never used."""
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi(proxy_config=proxy) if proxy else YouTubeTranscriptApi()
    tl = api.list(vid)
    out = {}
    for lang in ("ko", "en"):
        try:
            t = tl.find_transcript([lang])
        except Exception:
            continue
        out[lang] = {"segments": _segs(t.fetch()), "auto_generated": t.is_generated}
    if not out:
        t = next(iter(tl))
        out[t.language_code.split("-")[0]] = {
            "segments": _segs(t.fetch()),
            "auto_generated": t.is_generated,
        }
    return out


def _wanted_langs(langs):
    """Always request Korean and English, then any extra caller languages."""
    wanted = []
    for lang in ("ko", "en", *(langs or [])):
        code = (lang or "").strip().split("-")[0].lower()
        if code and code not in wanted:
            wanted.append(code)
    return wanted or ["ko", "en"]


def _transcript_text(segments):
    return "\n".join(f"[{fmt_ts(s['start'])}] {s['text']}" for s in segments)


class SupadataQuotaError(RuntimeError):
    """Current Supadata key is out of quota / rate limited."""


def _supadata_track(vid, lang, key):
    """Fetch one native Supadata track. Ignore fallback tracks in another language."""
    q = urllib.parse.urlencode(
        {
            "url": f"https://www.youtube.com/watch?v={vid}",
            "lang": lang,
            "text": "false",
            "mode": "native",
        }
    )
    req = urllib.request.Request(
        "https://api.supadata.ai/v1/transcript?" + q, headers={"x-api-key": key}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as exc:
        if exc.code in _QUOTA_STATUS:
            raise SupadataQuotaError(f"HTTP {exc.code}") from None
        raise
    got = (d.get("lang") or "").split("-")[0].lower()
    if got and got != lang:
        return None
    segs = [
        {"start": round(c.get("offset", 0) / 1000, 1), "text": c.get("text", "")}
        for c in d.get("content", [])
        if (c.get("text") or "").strip()
    ]
    if not segs:
        return None
    return {"segments": segs, "auto_generated": None}


def _supadata_track_rotating(vid, lang):
    """Use the active key; on quota errors move to the next key and retry."""
    global _supadata_idx
    while supadata_available():
        try:
            return _supadata_track(vid, lang, _SUPADATA_KEYS[_supadata_idx])
        except SupadataQuotaError as exc:
            logger.warning(
                "supadata key #%d/%d exhausted (%s); switching",
                _supadata_idx + 1,
                len(_SUPADATA_KEYS),
                exc,
            )
            _supadata_idx += 1
    raise RuntimeError("all Supadata keys exhausted")


def tracks_supadata(vid, langs):
    if not supadata_available():
        raise RuntimeError("no Supadata key available")
    out = {}
    errors = []
    for lang in _wanted_langs(langs):
        try:
            track = _supadata_track_rotating(vid, lang)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{lang}: {type(exc).__name__}")
            continue
        if track:
            out[lang] = track
    if not out:
        detail = ", ".join(errors) if errors else "no Korean or English track"
        raise RuntimeError(f"Supadata returned no content ({detail})")
    return out


def fetch_tracks(vid, langs):
    routes = [("direct", lambda: tracks_library(vid, None))]
    proxy, pname = proxy_config()
    if proxy:
        routes.append((pname, lambda: tracks_library(vid, proxy)))
    if supadata_available():
        routes.append(("supadata", lambda: tracks_supadata(vid, langs)))
    attempts = []
    for name, fn in routes:
        try:
            tracks = fn()
            if name != "supadata" and supadata_available():
                missing = [lang for lang in ("ko", "en") if lang not in tracks]
                if missing:
                    try:
                        extra = tracks_supadata(vid, missing)
                        tracks.update({code: track for code, track in extra.items() if code not in tracks})
                    except Exception as exc:  # noqa: BLE001
                        attempts.append(
                            {
                                "route": "supadata",
                                "error": f"{type(exc).__name__}: {str(exc).splitlines()[0][:200]}",
                            }
                        )
            return tracks, name, attempts
        except ImportError:
            attempts.append(
                {
                    "route": name,
                    "error": "youtube-transcript-api not installed "
                    "(pip install -U youtube-transcript-api)",
                }
            )
        except Exception as e:  # noqa: BLE001
            attempts.append(
                {"route": name, "error": f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"}
            )
    return None, None, attempts


def _align(base, other):
    """Join `other` segments into each base segment's time window [start, next_start)."""
    rows, j = [], 0
    for i, b in enumerate(base):
        end = base[i + 1]["start"] if i + 1 < len(base) else float("inf")
        parts = []
        while j < len(other) and other[j]["start"] < end:
            parts.append(other[j]["text"])
            j += 1
        rows.append({"start": b["start"], "source": b["text"], "orig": b["text"], "ko": " ".join(parts)})
    return rows


def _group(rows, block_sec):
    """Merge tiny caption lines into ~block_sec paragraphs so the markdown reads well."""
    out, cur = [], None
    for r in rows:
        if cur is None:
            cur = dict(r)
        else:
            cur["source"] = (cur.get("source", "") + " " + r.get("source", "")).strip()
            cur["orig"] = (cur["orig"] + " " + r["orig"]).strip()
            cur["ko"] = (cur["ko"] + " " + r["ko"]).strip()
        if r["start"] - cur["start"] >= block_sec:
            out.append(cur)
            cur = None
    if cur:
        out.append(cur)
    return out


def missing_langs(tracks) -> list[str]:
    missing = []
    if "en" not in tracks:
        missing.append("en")
    if "ko" not in tracks:
        missing.append("ko")
    return missing


def build_blocks(tracks, block_sec):
    """-> (mode, orig_lang, blocks). Final script always targets English + Korean."""
    missing = missing_langs(tracks)
    if not missing:
        rows, mode, ol = _align(tracks["en"]["segments"], tracks["ko"]["segments"]), "both", "en"
    elif "ko" in tracks:
        rows = [
            {"start": s["start"], "source": s["text"], "orig": "", "ko": s["text"]}
            for s in tracks["ko"]["segments"]
        ]
        mode, ol = "translate", "ko"
    elif "en" in tracks:
        rows = [
            {"start": s["start"], "source": s["text"], "orig": s["text"], "ko": ""}
            for s in tracks["en"]["segments"]
        ]
        mode, ol = "translate", "en"
    else:
        ol = next(iter(tracks))
        rows = [
            {"start": s["start"], "source": s["text"], "orig": s["text"], "ko": ""}
            for s in tracks[ol]["segments"]
        ]
        mode = "translate"
    return mode, ol, _group(rows, block_sec)


def apply_translations(blocks, missing, translations=None, translations_en=None):
    """Fill the missing English and/or Korean block text."""
    if missing == ["ko"]:
        if translations is None:
            return False
        if len(translations) != len(blocks):
            raise ValueError(f"translations has {len(translations)} items but there are {len(blocks)} blocks")
        for block, korean in zip(blocks, translations):
            block["ko"] = korean
        return True
    if missing == ["en"]:
        english = translations_en if translations_en is not None else translations
        if english is None:
            return False
        if len(english) != len(blocks):
            raise ValueError(f"translations has {len(english)} items but there are {len(blocks)} blocks")
        for block, text in zip(blocks, english):
            block["orig"] = text
        return True
    if missing == ["en", "ko"]:
        if translations is None or translations_en is None:
            return False
        if len(translations) != len(blocks) or len(translations_en) != len(blocks):
            raise ValueError("English and Korean translations must match the block count")
        for block, korean, english in zip(blocks, translations, translations_en):
            block["ko"] = korean
            block["orig"] = english
        return True
    return False


def render_md(meta, blocks, mode, orig_lang, translated):
    vid, url = meta["video_id"], meta["url"]
    title = meta.get("title") or vid
    translated_en = bool(meta.get("translated_en"))
    translated_ko = bool(meta.get("translated_ko")) if "translated_ko" in meta else bool(translated)
    lines = [
        f"# {title}",
        "",
        f"- 채널: {meta.get('channel') or '-'}",
        f"- 영상: {url}",
        "- 자막 언어: 영어 + 한국어",
        f"- 자막 종류: {meta.get('track_kind')}",
    ]
    if translated_en or translated_ko:
        lines.append("- 빠진 언어는 원문 자막을 AI가 번역한 것이라 오역이 있을 수 있습니다.")
    lines += ["- 시간(예: `0:30`)을 누르면 영상의 해당 지점으로 이동합니다.", "", "## 스크립트", ""]
    for b in blocks:
        t = int(b["start"])
        lines.append(f"### [{fmt_ts(t)}]({url}&t={t}s)")
        lines.append(f"**EN{'(번역)' if translated_en else ''}** {b.get('orig') or ''}")
        lines.append("")
        lines.append(f"**KO{'(번역)' if translated_ko else ''}** {b.get('ko') or ''}")
        lines.append("")
    return "\n".join(lines)


def _mode_label(mode: str, orig_lang: str) -> str:
    if mode == "both":
        return "영어 + 한국어"
    return f"{(orig_lang or 'en').upper()} → 영어·한국어 번역 대기"


def _summary(payload: dict[str, Any]) -> str:
    title = payload.get("title") or payload.get("video_id") or "YouTube"
    channel = payload.get("channel") or "-"
    duration = int(payload.get("duration_sec") or 0)
    mins, secs = divmod(duration, 60)
    hours, mins = divmod(mins, 60)
    dur = f"{hours}:{mins:02d}:{secs:02d}" if hours else f"{mins}:{secs:02d}"
    lines = [
        f"# {title}",
        f"- 채널: {channel}",
        f"- 길이: {dur}",
        f"- 자막: {_mode_label(payload.get('mode') or '', payload.get('orig_lang') or '')}",
        f"- 자막 종류: {payload.get('track_kind') or '-'}",
        f"- 경로: {payload.get('route') or '-'}",
        f"- 블록: {payload.get('block_count') or 0}",
        f"- 영상: {payload.get('url') or ''}",
    ]
    if payload.get("pending_translation"):
        missing = ", ".join(payload.get("missing_langs") or [])
        lines.append(f"- 상태: {missing or '영어·한국어'} 번역이 필요합니다.")
    if payload.get("error"):
        lines.append(f"- 오류: {payload['error']}")
    return "\n".join(lines)


def collect_transcript(
    url: str,
    *,
    lang: str = "ko,en",
    block_sec: int = 30,
    translations: list[str] | None = None,
    translations_en: list[str] | None = None,
) -> dict[str, Any]:
    """Fetch captions and return a structured MCP Apps payload."""
    load_runtime_secrets()
    try:
        vid = parse_video_id(url)
    except ValueError as exc:
        return {
            "ok": False,
            "kind": "youtube-advisor",
            "error": str(exc),
            "code": "INVALID_URL",
            "summary": str(exc),
        }

    langs = [x.strip() for x in (lang or "ko,en").split(",") if x.strip()] or ["ko", "en"]
    tracks, route, attempts = fetch_tracks(vid, langs)
    if not tracks:
        hint = (
            "Likely blocked (cloud IP) or no captions. Configure YT_PROXY_URL / "
            "WEBSHARE_PROXY_USERNAME+PASSWORD, or SUPADATA_API_KEY."
        )
        return {
            "ok": False,
            "kind": "youtube-advisor",
            "video_id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "attempts": attempts,
            "error": hint,
            "code": "TRANSCRIPT_UNAVAILABLE",
            "hint": hint,
            "summary": hint,
        }

    mode, orig_lang, blocks = build_blocks(tracks, int(block_sec or 30))
    missing = missing_langs(tracks)
    translated = False
    translated_en = False
    translated_ko = False
    if translations is not None or translations_en is not None:
        if not missing:
            return {
                "ok": False,
                "kind": "youtube-advisor",
                "video_id": vid,
                "error": "translations are only used when English or Korean is missing",
                "code": "TRANSLATION_NOT_NEEDED",
                "summary": "이 영상은 이미 영어와 한국어 자막이 있어 번역 렌더가 필요 없습니다.",
            }
        try:
            translated = apply_translations(blocks, missing, translations, translations_en)
        except ValueError as exc:
            err = str(exc)
            return {
                "ok": False,
                "kind": "youtube-advisor",
                "video_id": vid,
                "error": err,
                "code": "TRANSLATION_COUNT_MISMATCH",
                "block_count": len(blocks),
                "summary": err,
            }
        if not translated:
            err = "missing translation lists for " + ",".join(missing)
            return {
                "ok": False,
                "kind": "youtube-advisor",
                "video_id": vid,
                "error": err,
                "code": "TRANSLATION_REQUIRED",
                "summary": err,
            }
        translated_en = "en" in missing
        translated_ko = "ko" in missing
        missing = []
        mode = "both"

    main_lang = "ko" if "ko" in tracks else ("en" if "en" in tracks else orig_lang)
    kinds = {
        lang_code: (
            "자동 생성"
            if track["auto_generated"]
            else "수동"
            if track["auto_generated"] is False
            else "-"
        )
        for lang_code, track in tracks.items()
    }
    meta = {
        "video_id": vid,
        "url": f"https://www.youtube.com/watch?v={vid}",
        **metadata(vid),
        "route": route,
        "track_kind": ", ".join(f"{code.upper()}: {kind}" for code, kind in kinds.items()),
    }
    segs = tracks[main_lang]["segments"]
    transcripts = {
        code: _transcript_text(track["segments"])
        for code, track in tracks.items()
        if code in ("ko", "en")
    }
    if translated:
        transcripts = {
            "en": "\n".join(f"[{fmt_ts(b['start'])}] {b.get('orig') or ''}" for b in blocks),
            "ko": "\n".join(f"[{fmt_ts(b['start'])}] {b.get('ko') or ''}" for b in blocks),
        }
    transcript = transcripts.get(main_lang) or _transcript_text(segs)
    pending = bool(missing)
    meta["translated_en"] = translated_en
    meta["translated_ko"] = translated_ko
    markdown = None if pending else render_md(meta, blocks, mode, orig_lang, translated)
    payload: dict[str, Any] = {
        "ok": True,
        "kind": "youtube-advisor",
        **meta,
        "mode": mode,
        "orig_lang": orig_lang,
        "pending_translation": pending,
        "translated": translated,
        "translated_en": translated_en,
        "translated_ko": translated_ko,
        "missing_langs": missing,
        "translate_to": ",".join(missing),
        "markdown_filename": f"{vid}.md",
        "tracks": {
            code: {"auto_generated": track["auto_generated"], "segments": len(track["segments"])}
            for code, track in tracks.items()
        },
        "duration_sec": int(segs[-1]["start"]) if segs else 0,
        "block_count": len(blocks),
        "block_sec": int(block_sec or 30),
        "attempts": attempts,
        "transcript_lang": main_lang,
        "transcript": transcript,
        "transcripts": transcripts,
        "blocks": blocks,
        "markdown": markdown,
        "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
    }
    payload["summary"] = _summary(payload)
    return payload


def show_blocks(url: str, range_text: str = "", block_sec: int = 30) -> dict[str, Any]:
    """Return a slice of original-language blocks for agent translation."""
    payload = collect_transcript(url, block_sec=block_sec)
    if not payload.get("ok"):
        return payload
    blocks = payload.get("blocks") or []
    lo, hi = 0, len(blocks) - 1
    raw = (range_text or "").strip()
    if raw:
        left, _, right = raw.partition("-")
        lo = int(left)
        hi = min(int(right or left), hi)
    lo = max(0, lo)
    hi = max(lo, hi) if blocks else -1
    sliced = []
    for i in range(lo, hi + 1):
        block = blocks[i]
        sliced.append(
            {
                "index": i,
                "start": block.get("start"),
                "timestamp": fmt_ts(block.get("start") or 0),
                "orig": block.get("source") or block.get("orig") or block.get("ko") or "",
                "text": block.get("source") or block.get("orig") or block.get("ko") or "",
            }
        )
    return {
        "ok": True,
        "kind": "youtube-advisor",
        "video_id": payload.get("video_id"),
        "title": payload.get("title"),
        "mode": payload.get("mode"),
        "orig_lang": payload.get("orig_lang"),
        "pending_translation": payload.get("pending_translation"),
        "missing_langs": payload.get("missing_langs") or [],
        "translate_to": payload.get("translate_to") or "",
        "block_count": len(blocks),
        "range": f"{lo}-{hi}" if blocks else "",
        "blocks": sliced,
        "summary": (
            f"{payload.get('title') or payload.get('video_id')} 번역 구간 "
            f"{lo}-{hi} / {len(blocks)} 블록"
        ),
    }
