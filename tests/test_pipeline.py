"""Lightweight stdlib self-checks for parsing, dedup, LLM JSON extraction, and WeCom formatting."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors import _parse_youtube_page_fallback, parse_feed_xml, parse_youtube_atom
from llm_pipeline import build_rule_based_fallback, extract_json_object
from main import balance_video_candidates
from notifier import build_email_html, build_email_subject, send_email_briefing
from storage import deduplicate_items, render_briefing_markdown


class PipelineUnitTests(unittest.TestCase):
    def test_parse_rss_and_ai_filter(self) -> None:
        now_rfc = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>DeepSeek releases new open-source AI Agent framework</title>
            <link>https://example.com/ai-agent</link>
            <description><![CDATA[<p>Fast &amp; lightweight agent workflow.</p>]]></description>
            <pubDate>{now_rfc}</pubDate>
          </item>
          <item>
            <title>Local coffee shop opens downtown</title>
            <link>https://example.com/coffee</link>
            <description>No tech here</description>
            <pubDate>{now_rfc}</pubDate>
          </item>
        </channel></rss>""".encode("utf-8")
        cutoff = datetime.now(timezone.utc) - timedelta(days=3)
        items = parse_feed_xml(xml, {"name": "TestFeed", "ai_filter": True, "category": "行业资讯"}, cutoff)
        self.assertEqual(len(items), 1)
        self.assertIn("DeepSeek", items[0]["title"])

    def test_parse_youtube_atom(self) -> None:
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
              xmlns:media="http://search.yahoo.com/mrss/"
              xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <yt:videoId>abc123XYZ</yt:videoId>
            <title>Build a 24/7 AI Agent in 10 Minutes</title>
            <link rel="alternate" href="https://www.youtube.com/watch?v=abc123XYZ"/>
            <published>{now_iso}</published>
            <media:group>
              <media:thumbnail url="https://i.ytimg.com/vi/abc123XYZ/hqdefault.jpg"/>
              <media:description>Real demo</media:description>
              <media:community><media:statistics views="128500"/></media:community>
            </media:group>
          </entry>
        </feed>""".encode("utf-8")
        cutoff = datetime.now(timezone.utc) - timedelta(days=3)
        vids = parse_youtube_atom(xml, "AI Creator", cutoff)
        self.assertEqual(len(vids), 1)
        self.assertEqual(vids[0]["views"], 128500)
        self.assertEqual(vids[0]["platform"], "YouTube")

    def test_dedup_and_email_rendering(self) -> None:
        raw = [
            {"title": "Item A", "url": "https://a.com/1"},
            {"title": "Item A dup", "url": "https://a.com/1#top"},
            {"title": "Item B", "url": "https://b.com/2"},
        ]
        fresh, dropped = deduplicate_items(raw, seen={}, ignore_history=False)
        self.assertEqual(len(fresh), 2)
        self.assertEqual(dropped, 1)

        preview = build_rule_based_fallback(
            [{"kind": "news", "title": "Model X", "url": "https://x.com", "source": "HN", "hot_score": 80}],
            [{"kind": "video", "platform": "B站", "title": "AI实战", "url": "https://b23.tv/1", "hot_score": 85}],
        )
        brief = {
            "meta": {"date": "2026-12-24", "generated_at": "2026-12-24 07:00:00 CST", "mode": "test"},
            "stats": {
                "raw_total": 80,
                "selected_news": 1,
                "selected_videos": 1,
                "elapsed_sec": 12.3,
                "estimated_cost_cny": 0.06,
            },
            **preview,
        }
        subject = build_email_subject(brief)
        self.assertIn("2026-12-24", subject)
        html_doc = build_email_html(brief, dashboard_url="https://demo.github.io/ai-daily-assistant/")
        self.assertIn("打开 1920×1080 完整横屏简报看板", html_doc)
        dry = send_email_briefing("", 465, "", "", "", brief, dry_run=True)
        self.assertFalse(dry["sent"])
        self.assertEqual(dry["reason"], "dry_run")
        md = render_briefing_markdown(brief)
        self.assertIn("Top 1 选题初版横屏脚本", md)

    def test_extract_json_object(self) -> None:
        fenced = 'Some preamble\n```json\n{"daily_summary": "ok", "curated_news": []}\n```'
        parsed = extract_json_object(fenced)
        self.assertEqual(parsed["daily_summary"], "ok")

    def test_youtube_lockup_fallback(self) -> None:
        html_doc = (
            '<script>var ytInitialData = {"contents":{"lockupViewModel":{"contentId":"vid999AAA",'
            '"metadata":{"lockupMetadataViewModel":{"title":{"content":"New AI Agent Demo"},'
            '"metadata":{"contentMetadataViewModel":{"metadataRows":['
            '{"metadataParts":[{"text":{"content":"82K views"}},{"text":{"content":"1 day ago"}}]}]}}}}}}};</script>'
        )
        vids = _parse_youtube_page_fallback(html_doc, "Matt Wolfe")
        self.assertEqual(len(vids), 1)
        self.assertEqual(vids[0]["views"], 82000)
        self.assertEqual(vids[0]["title"], "New AI Agent Demo")

    def test_balance_video_candidates_sparse_platform(self) -> None:
        vids = [{"platform": "YouTube", "title": f"YT{i}"} for i in range(12)] + [{"platform": "B站", "title": "B1"}]
        balanced = balance_video_candidates(vids, limit=25)
        self.assertEqual(len(balanced), 13)
        self.assertEqual(balanced[0]["title"], "YT0")
        self.assertEqual(balanced[1]["title"], "B1")


if __name__ == "__main__":
    unittest.main()
