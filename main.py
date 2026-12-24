"""Single-entry CLI orchestrator for the 24/7 AI Learning & Creation Assistant."""
from __future__ import annotations

import argparse
import sys
import time
from typing import Any

from collectors import collect_all
from config import BASE_DIR, get_llm_config, get_runtime_config
from http_util import load_dotenv
from llm_pipeline import run_llm_pipeline
from notifier import send_email_briefing
from storage import (
    deduplicate_items,
    load_seen,
    mark_items_seen,
    now_iso,
    save_briefing,
    save_seen,
    today_str,
)


def balance_video_candidates(
    videos: list[dict[str, Any]],
    limit: int,
) -> list[dict[str, Any]]:
    """Interleave YouTube and Bilibili fairly without ever dropping items when one platform is sparse."""
    yt_videos = [v for v in videos if "youtube" in v.get("platform", "").lower()]
    bili_videos = [v for v in videos if "youtube" not in v.get("platform", "").lower()]
    half = max(1, limit // 2)
    n_pairs = min(len(yt_videos), len(bili_videos), half)
    out: list[dict[str, Any]] = []
    for yt, bi in zip(yt_videos[:n_pairs], bili_videos[:n_pairs]):
        out.extend([yt, bi])
    rem = limit - len(out)
    if rem > 0:
        leftovers = yt_videos[n_pairs:] + bili_videos[n_pairs:]
        out.extend(leftovers[:rem])
    return out[:limit]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="序造 · 24小时 AI 学习与创作助理")
    parser.add_argument("--dry-run", action="store_true", help="完整运行并保存简报，但不实际发送邮件")
    parser.add_argument("--no-push", action="store_true", help="跳过邮件推送")
    parser.add_argument("--skip-llm", action="store_true", help="跳过大模型调用，使用本地预览模式生成简报")
    parser.add_argument("--ignore-history", action="store_true", help="忽略历史去重记录（适合当天多次测试/录屏）")
    parser.add_argument("--date", default="", help="手动指定简报日期 YYYY-MM-DD（默认今日北京时间）")
    return parser.parse_args()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)
    t0 = time.monotonic()
    load_dotenv(BASE_DIR / ".env")
    args = parse_args()

    llm_cfg = get_llm_config()
    rt_cfg = get_runtime_config()
    date_str = args.date.strip() or today_str()

    print("=" * 64)
    print(f" 序造 · 24H AI 学习与创作助理  |  日期: {date_str}")
    print("=" * 64)

    # 1. Collect news & hot AI videos
    print(f"\n[1/5] 并发采集全网 AI 资讯 + YouTube / B站热门 AI 视频（近 {rt_cfg['lookback_hours']}h）...")
    collected = collect_all(
        lookback_hours=rt_cfg["lookback_hours"],
        youtube_api_key=rt_cfg["youtube_api_key"],
    )
    raw_news = collected["news"]
    raw_videos = collected["videos"]
    source_status = collected["source_status"]
    ok_sources = sum(1 for s in source_status if s["ok"])
    print(
        f"      采集完成: 资讯 {len(raw_news)} 条, 视频 {len(raw_videos)} 条 "
        f"(数据源可用 {ok_sources}/{len(source_status)})"
    )

    # 2. Deduplicate against batch + historical archive
    print("\n[2/5] 去重与热度初筛...")
    seen = load_seen()
    fresh_news, dropped_news = deduplicate_items(raw_news, seen, ignore_history=args.ignore_history)
    fresh_videos, dropped_videos = deduplicate_items(raw_videos, seen, ignore_history=args.ignore_history)

    # If everything was seen earlier today during a re-run, fall back to batch-deduped items so the brief is never empty
    if not fresh_news and raw_news:
        fresh_news, _ = deduplicate_items(raw_news, {}, ignore_history=True)
    if not fresh_videos and raw_videos:
        fresh_videos, _ = deduplicate_items(raw_videos, {}, ignore_history=True)

    news_candidates = fresh_news[: rt_cfg["max_news_candidates"]]
    video_candidates = balance_video_candidates(fresh_videos, rt_cfg["max_video_candidates"])
    print(
        f"      去重过滤 {dropped_news + dropped_videos} 条 -> "
        f"送入智能体候选池: 资讯 {len(news_candidates)} 条 + 视频 {len(video_candidates)} 条"
    )

    # 3. LLM curation, topic ideation & draft script
    use_preview = args.skip_llm or not llm_cfg["api_key"]
    mode_label = "本地预览模式（未配置 LLM_API_KEY）" if use_preview else f"大模型 {llm_cfg['model']}"
    print(f"\n[3/5] 执行智能体分析（{mode_label}）: 降噪打分 -> 爆款拆解 -> 3 选题 -> 初版脚本...")
    ai_result = run_llm_pipeline(
        news_candidates,
        video_candidates,
        llm_cfg=llm_cfg,
        skip_llm=args.skip_llm,
    )
    print(
        f"      产出完成: 精选资讯 {len(ai_result['curated_news'])} 条, "
        f"拆解视频 {len(ai_result['curated_videos'])} 条, "
        f"选题 {len(ai_result['topics'])} 个, "
        f"脚本分段 {len((ai_result.get('draft_script') or {}).get('segments', []))} 段"
    )

    elapsed_sec = round(time.monotonic() - t0, 1)
    raw_total = len(raw_news) + len(raw_videos)
    selected_total = len(ai_result["curated_news"]) + len(ai_result["curated_videos"])
    filter_rate = round((1 - selected_total / raw_total) * 100, 1) if raw_total else 0.0

    brief: dict[str, Any] = {
        "meta": {
            "date": date_str,
            "generated_at": now_iso(),
            "mode": ai_result["mode"],
            "account": "序造",
            "opening_line": "每天早上醒来，我的AI助理已经替我完成了这些工作。",
        },
        "stats": {
            "raw_news": len(raw_news),
            "raw_videos": len(raw_videos),
            "raw_total": raw_total,
            "dedup_dropped": dropped_news + dropped_videos,
            "candidate_total": len(news_candidates) + len(video_candidates),
            "selected_news": len(ai_result["curated_news"]),
            "selected_videos": len(ai_result["curated_videos"]),
            "filter_rate_pct": filter_rate,
            "topics_count": len(ai_result["topics"]),
            "elapsed_sec": elapsed_sec,
            "usage": ai_result["usage"],
            "estimated_cost_cny": ai_result["estimated_cost_cny"],
            "sources_ok": ok_sources,
            "sources_total": len(source_status),
        },
        "daily_summary": ai_result["daily_summary"],
        "curated_news": ai_result["curated_news"],
        "curated_videos": ai_result["curated_videos"],
        "dropped_samples": ai_result["dropped_samples"],
        "topics": ai_result["topics"],
        "draft_script": ai_result["draft_script"],
        "raw_preview": {
            "news": [
                {
                    "title": n["title"],
                    "source": n["source"],
                    "metrics_text": n.get("metrics_text", ""),
                    "url": n["url"],
                }
                for n in news_candidates[:20]
            ],
            "videos": [
                {
                    "title": v["title"],
                    "platform": v.get("platform", ""),
                    "author": v.get("author", ""),
                    "metrics_text": v.get("metrics_text", ""),
                    "url": v["url"],
                }
                for v in video_candidates[:12]
            ],
        },
        "source_status": source_status,
    }

    # 4. Save dashboard JSON, archive Markdown, and update seen history
    print("\n[4/5] 写入横屏看板数据与 Markdown 每日简报...")
    json_path, md_path = save_briefing(brief)
    if not args.dry_run:
        updated_seen = mark_items_seen(news_candidates + video_candidates, seen, date_str)
        save_seen(updated_seen)
    print(f"      JSON 看板数据: {json_path}")
    print(f"      Markdown 简报: {md_path}")

    # 5. Notify via Email (HTML + plaintext)
    print("\n[5/5] 邮箱晨间简报推送...")
    push_res = send_email_briefing(
        smtp_host=rt_cfg["smtp_host"],
        smtp_port=rt_cfg["smtp_port"],
        smtp_user=rt_cfg["smtp_user"],
        smtp_pass=rt_cfg["smtp_pass"],
        email_to=rt_cfg["email_to"],
        brief=brief,
        dashboard_url=rt_cfg["dashboard_url"],
        from_name=rt_cfg["email_from_name"],
        dry_run=args.dry_run or args.no_push,
    )
    if push_res.get("sent"):
        print(
            f"      邮件发送成功 -> {', '.join(push_res.get('recipients', []))} "
            f"({push_res.get('html_bytes', 0)} bytes)"
        )
    else:
        print(
            f"      已跳过实际发送（原因: {push_res.get('reason')}，"
            f"HTML 邮件 {push_res.get('html_bytes', 0)} bytes 已通过构建校验）"
        )

    print("\n" + "-" * 64)
    print(
        f" 完成！总耗时 {elapsed_sec}s | 消耗 Tokens: {ai_result['usage']['total_tokens']} | "
        f"估算费用: ¥{ai_result['estimated_cost_cny']:.4f}"
    )
    print("-" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
