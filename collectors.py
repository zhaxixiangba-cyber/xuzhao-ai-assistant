"""Concurrent collectors for AI industry news, YouTube AI videos, and Bilibili AI hot videos."""
from __future__ import annotations

import concurrent.futures
import email.utils
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

from config import (
    AI_KEYWORDS,
    BILIBILI_AI_QUERIES,
    RSS_NEWS_SOURCES,
    YOUTUBE_AI_CHANNELS,
)
from http_util import http_get, http_get_json

UTC = timezone.utc
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def clean_text(raw: str | None, max_len: int = 280) -> str:
    if not raw:
        return ""
    text = html.unescape(TAG_RE.sub(" ", raw))
    text = WS_RE.sub(" ", text).strip()
    return text[:max_len]


def is_ai_related(text: str) -> bool:
    lowered = text.lower()
    return any(kw in lowered for kw in AI_KEYWORDS)


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    # RFC 2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(text)
        if dt is not None:
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:  # noqa: BLE001
        pass
    # ISO 8601 (Atom / YouTube / GitHub)
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    except Exception:  # noqa: BLE001
        return None


def format_count(num: int) -> str:
    if num >= 100_000_000:
        return f"{num / 100_000_000:.1f}亿"
    if num >= 10_000:
        return f"{num / 10_000:.1f}万"
    return f"{num:,}"


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def parse_feed_xml(xml_bytes: bytes, source: dict[str, Any], cutoff: datetime) -> list[dict[str, Any]]:
    """Parse RSS 2.0 or Atom XML bytes into normalized news items."""
    root = ET.fromstring(xml_bytes)
    items: list[dict[str, Any]] = []
    need_ai_filter = bool(source.get("ai_filter"))

    # Collect either RSS <item> or Atom <entry>
    nodes = [el for el in root.iter() if _local_name(el.tag) in ("item", "entry")]
    for node in nodes[:25]:
        title = ""
        link = ""
        summary = ""
        pub_raw = ""
        for child in node:
            cname = _local_name(child.tag)
            if cname == "title" and not title:
                title = clean_text(child.text, 180)
            elif cname == "link":
                href = child.attrib.get("href")
                rel = child.attrib.get("rel", "alternate")
                if href and rel in ("alternate", ""):
                    link = href.strip()
                elif child.text and not link:
                    link = child.text.strip()
            elif cname in ("description", "summary", "content") and not summary:
                summary = clean_text(child.text, 280)
            elif cname in ("pubDate", "published", "updated") and not pub_raw:
                pub_raw = (child.text or "").strip()

        if not title or not link:
            continue
        if need_ai_filter and not is_ai_related(f"{title} {summary}"):
            continue
        dt = parse_timestamp(pub_raw)
        if dt and dt < cutoff:
            continue
        items.append({
            "kind": "news",
            "title": title,
            "url": link,
            "source": source["name"],
            "category": source.get("category", "行业资讯"),
            "lang": source.get("lang", "en"),
            "summary": summary,
            "published_at": dt.isoformat() if dt else "",
            "hot_score": 50,
            "metrics_text": source["name"],
        })
    return items


def collect_rss_source(source: dict[str, Any], cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    try:
        raw = http_get(source["url"], timeout=10, retries=0)
        items = parse_feed_xml(raw, source, cutoff)
        return source["name"], items, None
    except Exception as err:  # noqa: BLE001
        return source["name"], [], str(err)


def collect_hacker_news(cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    """Fetch recent high-signal AI stories from Hacker News Algolia API."""
    try:
        since_ts = int(cutoff.timestamp())
        data = http_get_json(
            "https://hn.algolia.com/api/v1/search",
            params={
                "tags": "story",
                "numericFilters": f"points>45,created_at_i>{since_ts}",
                "hitsPerPage": 40,
            },
            timeout=14,
            retries=1,
        )
        items: list[dict[str, Any]] = []
        for hit in data.get("hits", []):
            title = clean_text(hit.get("title"), 180)
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            if not title or not is_ai_related(title):
                continue
            points = int(hit.get("points") or 0)
            comments = int(hit.get("num_comments") or 0)
            items.append({
                "kind": "news",
                "title": title,
                "url": url,
                "source": "Hacker News",
                "category": "开发者热议",
                "lang": "en",
                "summary": f"HN 热度 {points} 赞 / {comments} 评论",
                "published_at": hit.get("created_at", ""),
                "hot_score": min(100, 40 + points // 5),
                "metrics_text": f"{points} pts · {comments} 评论",
            })
        return "Hacker News", items[:12], None
    except Exception as err:  # noqa: BLE001
        return "Hacker News", [], str(err)


def collect_github_ai_trending(cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    """Fetch fast-rising open-source repos across Xuzhao's 6 tracks (agents/tools, video/code-video, 3D/gamedev)."""
    now_utc = datetime.now(UTC)
    queries = [
        ("智能体开发", f"(ai-agent OR mcp OR claude-code OR vibe-coding) created:>={(now_utc - timedelta(days=14)).strftime('%Y-%m-%d')}", 80, 6),
        ("代码与AI视频", f"(remotion OR manim OR comfyui OR video-generation OR ffmpeg) created:>={(now_utc - timedelta(days=30)).strftime('%Y-%m-%d')}", 30, 6),
        ("3D与游戏开发", f"(blender OR 3d-generation OR gaussian-splatting OR godot OR threejs) created:>={(now_utc - timedelta(days=30)).strftime('%Y-%m-%d')}", 30, 6),
    ]
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    errors: list[str] = []

    for track_label, q_str, min_stars, limit in queries:
        try:
            data = http_get_json(
                "https://api.github.com/search/repositories",
                headers={"Accept": "application/vnd.github+json"},
                params={"q": q_str, "sort": "stars", "order": "desc", "per_page": limit},
                timeout=12,
                retries=0,
            )
            for repo in data.get("items", []):
                stars = int(repo.get("stargazers_count") or 0)
                url = repo.get("html_url", "")
                if stars < min_stars or not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                full_name = repo.get("full_name", "")
                desc = clean_text(repo.get("description"), 240)
                items.append({
                    "kind": "news",
                    "title": f"{full_name}: {desc[:90] or '近期高星开源项目'}",
                    "url": url,
                    "source": f"GitHub · {track_label}",
                    "category": track_label,
                    "lang": "en",
                    "summary": f"{desc}（语言: {repo.get('language') or 'Multi'}，近期 Star {format_count(stars)}）",
                    "published_at": repo.get("pushed_at", ""),
                    "hot_score": min(100, 58 + stars // 100),
                    "metrics_text": f"★ {format_count(stars)}",
                })
        except Exception as err:  # noqa: BLE001
            errors.append(f"{track_label}: {err}")

    err_msg = "; ".join(errors) if (errors and not items) else None
    return "GitHub 六大赛道开源", items, err_msg


def parse_youtube_atom(xml_bytes: bytes, channel_name: str, cutoff: datetime) -> list[dict[str, Any]]:
    """Parse official YouTube channel Atom feed with view counts and thumbnails."""
    root = ET.fromstring(xml_bytes)
    videos: list[dict[str, Any]] = []
    for entry in [el for el in root.iter() if _local_name(el.tag) == "entry"][:8]:
        video_id = ""
        title = ""
        url = ""
        published = ""
        thumb = ""
        desc = ""
        views = 0

        for child in entry:
            cname = _local_name(child.tag)
            if cname == "videoId":
                video_id = (child.text or "").strip()
            elif cname == "title":
                title = clean_text(child.text, 160)
            elif cname == "link" and child.attrib.get("href"):
                url = child.attrib["href"].strip()
            elif cname == "published":
                published = (child.text or "").strip()
            elif cname == "group":
                for sub in child:
                    sname = _local_name(sub.tag)
                    if sname == "thumbnail" and not thumb:
                        thumb = sub.attrib.get("url", "")
                    elif sname == "description" and not desc:
                        desc = clean_text(sub.text, 240)
                    elif sname == "community":
                        for csub in sub:
                            if _local_name(csub.tag) == "statistics":
                                views = int(csub.attrib.get("views") or 0)

        if not title or not url:
            continue
        dt = parse_timestamp(published)
        # Allow slightly wider window for YouTube creators so top weekly AI videos are included
        yt_cutoff = cutoff - timedelta(days=4)
        if dt and dt < yt_cutoff:
            continue
        is_short = "/shorts/" in url
        videos.append({
            "kind": "video",
            "platform": "YouTube Shorts" if is_short else "YouTube",
            "title": title,
            "url": url,
            "video_id": video_id,
            "author": channel_name,
            "thumbnail": thumb or (f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else ""),
            "summary": desc,
            "published_at": dt.isoformat() if dt else "",
            "views": views,
            "hot_score": min(100, 45 + views // 5000),
            "metrics_text": f"{format_count(views)} 播放" if views else "新发布",
        })
    return videos


def collect_hf_daily_papers(cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    """Fetch curated daily trending AI papers from Hugging Face Daily Papers API."""
    try:
        data = http_get_json("https://huggingface.co/api/daily_papers", timeout=14, retries=1)
        items: list[dict[str, Any]] = []
        for entry in (data if isinstance(data, list) else [])[:10]:
            paper = entry.get("paper") or {}
            pid = paper.get("id", "")
            title = clean_text(entry.get("title") or paper.get("title"), 180)
            if not title or not pid:
                continue
            upvotes = int(paper.get("upvotes") or 0)
            summary = clean_text(entry.get("summary") or paper.get("summary"), 240)
            items.append({
                "kind": "news",
                "title": title,
                "url": f"https://huggingface.co/papers/{pid}",
                "source": "HF Daily Papers",
                "category": "前沿论文",
                "lang": "en",
                "summary": summary,
                "published_at": entry.get("publishedAt", ""),
                "hot_score": min(100, 52 + upvotes),
                "metrics_text": f"▲ {upvotes} upvotes",
            })
        return "HF Daily Papers", items, None
    except Exception as err:  # noqa: BLE001
        return "HF Daily Papers", [], str(err)


def _parse_compact_views(text: str) -> int:
    """Parse view count strings like '45K views', '1.2M views', '128,500 views', '3.4万次观看'."""
    if not text:
        return 0
    cleaned = text.replace(",", "").strip().lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*([km万亿])?", cleaned)
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2) or ""
    mult = {"k": 1_000, "m": 1_000_000, "万": 10_000, "亿": 100_000_000}.get(unit, 1)
    return int(val * mult)


def _parse_youtube_page_fallback(html_text: str, channel_name: str) -> list[dict[str, Any]]:
    """Fallback parser extracting latest videos from YouTube ytInitialData (lockupViewModel + videoRenderer)."""
    marker = "var ytInitialData = "
    idx = html_text.find(marker)
    if idx == -1:
        return []
    brace_start = html_text.find("{", idx + len(marker))
    if brace_start == -1:
        return []
    try:
        data, _ = json.JSONDecoder().raw_decode(html_text, brace_start)
    except Exception:  # noqa: BLE001
        return []

    videos: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def add_video(vid: str, title: str, views: int, pub_text: str) -> None:
        if not vid or not title or vid in seen_ids or len(videos) >= 5:
            return
        seen_ids.add(vid)
        videos.append({
            "kind": "video",
            "platform": "YouTube",
            "title": title,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "video_id": vid,
            "author": channel_name,
            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "summary": f"{pub_text} 发布".strip() if pub_text else "",
            "published_at": "",
            "views": views,
            "hot_score": min(100, 45 + views // 5000),
            "metrics_text": f"{format_count(views)} 播放" if views else (pub_text or "新发布"),
        })

    def walk(node: Any) -> None:
        if len(videos) >= 5:
            return
        if isinstance(node, dict):
            # New YouTube channel page layout: lockupViewModel
            lvm = node.get("lockupViewModel")
            if isinstance(lvm, dict) and lvm.get("contentId"):
                vid = str(lvm.get("contentId", ""))
                meta_vm = (lvm.get("metadata") or {}).get("lockupMetadataViewModel") or {}
                title = clean_text((meta_vm.get("title") or {}).get("content"), 160)
                rows = (
                    (meta_vm.get("metadata") or {})
                    .get("contentMetadataViewModel", {})
                    .get("metadataRows", [])
                )
                parts: list[str] = []
                for row in rows:
                    for part in row.get("metadataParts", []):
                        txt = (part.get("text") or {}).get("content", "")
                        if txt:
                            parts.append(txt)
                views = 0
                pub_text = ""
                for p in parts:
                    if any(tok in p.lower() for tok in ("view", "观看", "次播放")):
                        views = _parse_compact_views(p)
                    elif any(tok in p.lower() for tok in ("ago", "前", "day", "hour", "week", "month")):
                        pub_text = p
                add_video(vid, title, views, pub_text)
                return

            # Classic YouTube layout: videoRenderer
            vr = node.get("videoRenderer")
            if isinstance(vr, dict) and vr.get("videoId"):
                vid = str(vr["videoId"])
                runs = (vr.get("title") or {}).get("runs") or []
                title = clean_text(runs[0].get("text") if runs else "", 160)
                vtext = (vr.get("viewCountText") or {}).get("simpleText", "")
                pub_text = (vr.get("publishedTimeText") or {}).get("simpleText", "")
                add_video(vid, title, _parse_compact_views(vtext), pub_text)
                return

            for val in node.values():
                walk(val)
        elif isinstance(node, list):
            for el in node:
                walk(el)

    walk(data)
    return videos


def collect_youtube_channel(channel: dict[str, str], cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    feed_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel['channel_id']}"
    try:
        raw = http_get(
            feed_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; RSSReader/1.0)"},
            timeout=6,
            retries=0,
        )
        items = parse_youtube_atom(raw, channel["name"], cutoff)
        return f"YouTube:{channel['name']}", items, None
    except Exception as rss_err:  # noqa: BLE001
        # Fallback to channel /videos page when YouTube Atom feed transiently returns 503
        try:
            page_url = f"https://www.youtube.com/channel/{channel['channel_id']}/videos"
            page_bytes = http_get(
                page_url,
                headers={"Cookie": "CONSENT=YES+cb.20210328-17-p0.en+FX+999"},
                timeout=10,
                retries=0,
            )
            items = _parse_youtube_page_fallback(page_bytes.decode("utf-8", errors="ignore"), channel["name"])
            if items:
                return f"YouTube:{channel['name']}", items, None
        except Exception:  # noqa: BLE001
            pass
        return f"YouTube:{channel['name']}", [], str(rss_err)


def collect_youtube_api_shorts(api_key: str, cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    """Optional: fetch global trending AI Shorts via YouTube Data API v3 when key is configured."""
    if not api_key:
        return "YouTube API Shorts", [], None
    try:
        published_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        search_res = http_get_json(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": "AI agent OR AI tool OR AI workflow",
                "type": "video",
                "order": "viewCount",
                "publishedAfter": published_after,
                "videoDuration": "short",
                "maxResults": 8,
                "key": api_key,
            },
            timeout=14,
            retries=1,
        )
        ids = [it["id"]["videoId"] for it in search_res.get("items", []) if it.get("id", {}).get("videoId")]
        if not ids:
            return "YouTube API Shorts", [], None
        stats_res = http_get_json(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": ",".join(ids), "key": api_key},
            timeout=14,
            retries=1,
        )
        videos: list[dict[str, Any]] = []
        for v in stats_res.get("items", []):
            snip = v.get("snippet", {})
            st = v.get("statistics", {})
            views = int(st.get("viewCount") or 0)
            likes = int(st.get("likeCount") or 0)
            vid = v.get("id", "")
            videos.append({
                "kind": "video",
                "platform": "YouTube Shorts",
                "title": clean_text(snip.get("title"), 160),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "video_id": vid,
                "author": snip.get("channelTitle", "YouTube"),
                "thumbnail": snip.get("thumbnails", {}).get("high", {}).get("url", ""),
                "summary": clean_text(snip.get("description"), 240),
                "published_at": snip.get("publishedAt", ""),
                "views": views,
                "hot_score": min(100, 50 + views // 5000),
                "metrics_text": f"{format_count(views)} 播放 · {format_count(likes)} 赞",
            })
        return "YouTube API Shorts", videos, None
    except Exception as err:  # noqa: BLE001
        return "YouTube API Shorts", [], str(err)


def _get_bilibili_cookie() -> str:
    try:
        spi = http_get_json(
            "https://api.bilibili.com/x/frontend/finger/spi",
            headers={"Referer": "https://www.bilibili.com/"},
            timeout=10,
            retries=1,
        )
        data = spi.get("data") or {}
        b3 = data.get("b_3", "")
        b4 = data.get("b_4", "")
        if b3:
            return f"buvid3={b3}; buvid4={b4}"
    except Exception:  # noqa: BLE001
        pass
    return "buvid3=ai-daily-assistant-0001"


def collect_bilibili_ai_videos(cutoff: datetime) -> tuple[str, list[dict[str, Any]], str | None]:
    """Fetch trending AI videos from Bilibili public search & popular fallback."""
    cookie = _get_bilibili_cookie()
    headers = {
        "Referer": "https://search.bilibili.com/",
        "Cookie": cookie,
    }
    videos: list[dict[str, Any]] = []
    errors: list[str] = []
    # Allow 14-day window for niche vertical tracks (code-video / 3D / gamedev) on Bilibili
    bili_cutoff_ts = int((cutoff - timedelta(days=11)).timestamp())

    for q_idx, query in enumerate(BILIBILI_AI_QUERIES):
        if q_idx > 0:
            time.sleep(0.45)  # Gentle spacing to avoid Bilibili search rate limiting
        try:
            res = http_get_json(
                "https://api.bilibili.com/x/web-interface/search/type",
                headers=headers,
                params={
                    "search_type": "video",
                    "keyword": query,
                    "order": "click",
                    "pubtime_begin_s": bili_cutoff_ts,
                    "page": 1,
                    "page_size": 10,
                },
                timeout=12,
                retries=0,
            )
            if res.get("code") != 0:
                errors.append(f"{query}: code={res.get('code')}")
                continue
            for item in (res.get("data") or {}).get("result", [])[:5]:
                title = clean_text(item.get("title"), 160)
                bvid = item.get("bvid", "")
                if not title or not bvid:
                    continue
                play = int(item.get("play") or 0)
                like = int(item.get("like") or 0)
                danmaku = int(item.get("video_review") or 0)
                pic = item.get("pic") or ""
                if pic.startswith("//"):
                    pic = "https:" + pic
                pubdate = int(item.get("pubdate") or 0)
                if pubdate and pubdate < bili_cutoff_ts:
                    continue
                pub_iso = datetime.fromtimestamp(pubdate, tz=UTC).isoformat() if pubdate else ""
                videos.append({
                    "kind": "video",
                    "platform": "B站",
                    "title": title,
                    "url": f"https://www.bilibili.com/video/{bvid}",
                    "video_id": bvid,
                    "author": item.get("author", "B站 UP主"),
                    "thumbnail": pic,
                    "summary": clean_text(item.get("description"), 220),
                    "published_at": pub_iso,
                    "views": play,
                    "hot_score": min(100, 45 + play // 3000),
                    "metrics_text": f"{format_count(play)} 播放 · {format_count(like)} 赞 · {format_count(danmaku)} 弹幕",
                })
        except Exception as err:  # noqa: BLE001
            errors.append(f"{query}: {err}")

    # Fallback: Bilibili popular videos filtered by AI keywords if search was throttled
    if not videos:
        try:
            pop = http_get_json(
                "https://api.bilibili.com/x/web-interface/popular",
                headers={"Referer": "https://www.bilibili.com/", "Cookie": cookie},
                params={"pn": 1, "ps": 50},
                timeout=14,
                retries=1,
            )
            for item in (pop.get("data") or {}).get("list", []):
                title = clean_text(item.get("title"), 160)
                desc = clean_text(item.get("desc"), 200)
                if not is_ai_related(f"{title} {desc}"):
                    continue
                bvid = item.get("bvid", "")
                stat = item.get("stat") or {}
                play = int(stat.get("view") or 0)
                like = int(stat.get("like") or 0)
                videos.append({
                    "kind": "video",
                    "platform": "B站",
                    "title": title,
                    "url": f"https://www.bilibili.com/video/{bvid}",
                    "video_id": bvid,
                    "author": (item.get("owner") or {}).get("name", "B站 UP主"),
                    "thumbnail": item.get("pic", ""),
                    "summary": desc,
                    "published_at": "",
                    "views": play,
                    "hot_score": min(100, 50 + play // 5000),
                    "metrics_text": f"{format_count(play)} 播放 · {format_count(like)} 赞",
                })
        except Exception as err:  # noqa: BLE001
            errors.append(f"popular: {err}")

    err_msg = "; ".join(errors) if (errors and not videos) else None
    return "B站 AI 热门", videos, err_msg


def collect_all(lookback_hours: int = 72, youtube_api_key: str = "") -> dict[str, Any]:
    """Run all collectors in parallel and return news, videos, and per-source telemetry."""
    cutoff = datetime.now(UTC) - timedelta(hours=lookback_hours)
    news_items: list[dict[str, Any]] = []
    video_items: list[dict[str, Any]] = []
    source_status: list[dict[str, Any]] = []

    tasks: list[tuple[str, Any, tuple[Any, ...]]] = []
    for src in RSS_NEWS_SOURCES:
        tasks.append(("news", collect_rss_source, (src, cutoff)))
    tasks.append(("news", collect_hacker_news, (cutoff,)))
    tasks.append(("news", collect_github_ai_trending, (cutoff,)))
    tasks.append(("news", collect_hf_daily_papers, (cutoff,)))

    if youtube_api_key:
        tasks.append(("video", collect_youtube_api_shorts, (youtube_api_key, cutoff)))
    tasks.append(("video", collect_bilibili_ai_videos, (cutoff,)))

    def collect_youtube_batch() -> list[tuple[str, list[dict[str, Any]], str | None]]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as yt_pool:
            return list(yt_pool.map(lambda ch: collect_youtube_channel(ch, cutoff), YOUTUBE_AI_CHANNELS))

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        future_map = {pool.submit(fn, *args): bucket for bucket, fn, args in tasks}
        yt_future = pool.submit(collect_youtube_batch)
        for fut in concurrent.futures.as_completed(future_map):
            bucket = future_map[fut]
            name, items, err = fut.result()
            source_status.append({
                "source": name,
                "bucket": bucket,
                "count": len(items),
                "ok": err is None,
                "error": err[:120] if err else "",
            })
            if bucket == "news":
                news_items.extend(items)
            else:
                video_items.extend(items)
        for name, items, err in yt_future.result():
            source_status.append({
                "source": name,
                "bucket": "video",
                "count": len(items),
                "ok": err is None,
                "error": err[:120] if err else "",
            })
            video_items.extend(items)

    # Sort candidates by recency & hotness so the best reach the LLM window
    news_items.sort(key=lambda x: (x.get("hot_score", 0), x.get("published_at", "")), reverse=True)
    video_items.sort(key=lambda x: (x.get("views", 0), x.get("published_at", "")), reverse=True)
    source_status.sort(key=lambda x: (x["bucket"], x["source"]))

    return {
        "news": news_items,
        "videos": video_items,
        "source_status": source_status,
    }
