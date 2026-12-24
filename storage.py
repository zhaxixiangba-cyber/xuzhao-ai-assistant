"""Git-friendly deduplication state and daily briefing archive storage."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR, DOCS_DATA_DIR, OUTPUT_DIR

BEIJING_TZ = timezone(timedelta(hours=8))
SEEN_FILE = DATA_DIR / "seen_items.json"


def today_str() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")


def now_iso() -> str:
    return datetime.now(BEIJING_TZ).strftime("%Y-%m-%d %H:%M:%S CST")


def normalize_key(url: str, title: str) -> str:
    cleaned = (url or "").split("#")[0].strip().lower()
    if cleaned:
        return hashlib.sha1(cleaned.encode("utf-8")).hexdigest()[:16]
    return hashlib.sha1((title or "").strip().lower().encode("utf-8")).hexdigest()[:16]


def load_seen(retention_days: int = 21) -> dict[str, str]:
    """Load seen URL hashes and prune entries older than retention_days."""
    if not SEEN_FILE.exists():
        return {}
    try:
        data = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    cutoff = (datetime.now(BEIJING_TZ) - timedelta(days=retention_days)).strftime("%Y-%m-%d")
    return {k: v for k, v in data.items() if isinstance(v, str) and v >= cutoff}


def save_seen(seen: dict[str, str]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(
        json.dumps(seen, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def deduplicate_items(
    items: list[dict[str, Any]],
    seen: dict[str, str],
    ignore_history: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    """Remove duplicates within the current run and optionally against prior days."""
    fresh: list[dict[str, Any]] = []
    batch_keys: set[str] = set()
    batch_titles: set[str] = set()
    dropped = 0

    for item in items:
        key = normalize_key(item.get("url", ""), item.get("title", ""))
        title_norm = "".join(ch for ch in (item.get("title", "").lower()) if ch.isalnum())[:48]
        if key in batch_keys or (title_norm and title_norm in batch_titles):
            dropped += 1
            continue
        if not ignore_history and key in seen:
            dropped += 1
            continue
        batch_keys.add(key)
        if title_norm:
            batch_titles.add(title_norm)
        item["dedup_key"] = key
        fresh.append(item)

    return fresh, dropped


def mark_items_seen(items: list[dict[str, Any]], seen: dict[str, str], date_str: str) -> dict[str, str]:
    updated = dict(seen)
    for item in items:
        key = item.get("dedup_key") or normalize_key(item.get("url", ""), item.get("title", ""))
        updated[key] = date_str
    return updated


def render_briefing_markdown(brief: dict[str, Any]) -> str:
    """Render a clean Markdown daily briefing for archiving or teleprompter export."""
    meta = brief.get("meta", {})
    stats = brief.get("stats", {})
    lines = [
        f"# 序造 · AI 每日学习与创作简报（{meta.get('date', '')}）",
        "",
        f"> 生成时间：{meta.get('generated_at', '')} ｜ 采集 {stats.get('raw_total', 0)} 条 → 精选 {stats.get('selected_news', 0)} 条资讯 + {stats.get('selected_videos', 0)} 条爆款视频 ｜ 耗时 {stats.get('elapsed_sec', 0)}s ｜ 估算费用 ¥{stats.get('estimated_cost_cny', 0):.3f}",
        "",
        f"## 今日一句话总览",
        "",
        brief.get("daily_summary", ""),
        "",
        "## 一、今日值得关注的 AI 行业动态",
        "",
    ]

    for idx, item in enumerate(brief.get("curated_news", []), 1):
        lines.extend([
            f"### {idx}. [{item.get('category', 'AI')}] {item.get('title_zh', item.get('title', ''))}（{item.get('score', 0)}/10）",
            f"- **来源**：{item.get('source', '')} ｜ [原文链接]({item.get('url', '')})",
            f"- **核心事实**：{item.get('summary', '')}",
            f"- **值得关注**：{item.get('why_it_matters', '')}",
            "",
        ])

    lines.extend(["## 二、最新热门 AI 短视频拆解", ""])
    for idx, vid in enumerate(brief.get("curated_videos", []), 1):
        lines.extend([
            f"### {idx}. [{vid.get('platform', '')}] {vid.get('title_zh', vid.get('title', ''))}（{vid.get('score', 0)}/10）",
            f"- **作者/频道**：{vid.get('author', '')} ｜ **热度**：{vid.get('metrics_text', '')} ｜ [观看原片]({vid.get('url', '')})",
            f"- **爆点拆解**：{vid.get('viral_hook', '')}",
            f"- **可借鉴角度**：{vid.get('takeaway', '')}",
            "",
        ])

    lines.extend(["## 三、今日推荐内容选题（3 选 1）", ""])
    for idx, topic in enumerate(brief.get("topics", []), 1):
        lines.extend([
            f"### 选题 {idx}：{topic.get('title', '')}（推荐指数 {topic.get('priority', 0)}/10）",
            f"- **核心看点**：{topic.get('angle', '')}",
            f"- **0-3秒钩子**：{topic.get('hook', '')}",
            f"- **目标受众与转化**：{topic.get('target_audience', '')}",
            f"- **素材依据**：{topic.get('source_basis', '')}",
            "",
        ])

    script = brief.get("draft_script", {})
    if script:
        lines.extend([
            "## 四、Top 1 选题初版横屏脚本",
            "",
            f"- **主标题**：{script.get('title', '')}",
            f"- **备选标题**：{' / '.join(script.get('alt_titles', []))}",
            f"- **预计时长**：{script.get('duration_estimate', '110-130 秒')}",
            f"- **开场字幕**：「{script.get('opening_subtitle', '')}」",
            "",
            "| 时间段 | 画面 / 录屏建议 | 口播词 |",
            "| :--- | :--- | :--- |",
        ])
        for seg in script.get("segments", []):
            visual = str(seg.get("visual", "")).replace("|", "｜").replace("\n", " ")
            voice = str(seg.get("voiceover", "")).replace("|", "｜").replace("\n", " ")
            lines.append(f"| {seg.get('time', '')} | {visual} | {voice} |")
        lines.extend([
            "",
            f"- **结尾互动引导**：{script.get('cta', '')}",
            "",
        ])

    return "\n".join(lines).strip() + "\n"


def save_briefing(brief: dict[str, Any]) -> tuple[Path, Path]:
    """Write daily JSON (for Web Dashboard), update history index, and save Markdown."""
    date_str = brief["meta"]["date"]
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    json_text = json.dumps(brief, ensure_ascii=False, indent=2)
    dated_json = DOCS_DATA_DIR / f"{date_str}.json"
    latest_json = DOCS_DATA_DIR / "latest.json"
    dated_json.write_text(json_text, encoding="utf-8")
    latest_json.write_text(json_text, encoding="utf-8")

    # Maintain archive index for the dashboard date switcher
    index_path = DOCS_DATA_DIR / "index.json"
    entries: list[dict[str, Any]] = []
    if index_path.exists():
        try:
            entries = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            entries = []
    entries = [e for e in entries if e.get("date") != date_str]
    entries.insert(0, {
        "date": date_str,
        "generated_at": brief["meta"].get("generated_at", ""),
        "summary": brief.get("daily_summary", "")[:90],
        "raw_total": brief.get("stats", {}).get("raw_total", 0),
        "selected_total": (
            brief.get("stats", {}).get("selected_news", 0)
            + brief.get("stats", {}).get("selected_videos", 0)
        ),
        "top_topic": (brief.get("topics") or [{}])[0].get("title", ""),
        "file": f"data/{date_str}.json",
    })
    entries.sort(key=lambda x: x.get("date", ""), reverse=True)
    index_path.write_text(
        json.dumps(entries[:60], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_path = OUTPUT_DIR / f"brief-{date_str}.md"
    md_path.write_text(render_briefing_markdown(brief), encoding="utf-8")
    return dated_json, md_path
