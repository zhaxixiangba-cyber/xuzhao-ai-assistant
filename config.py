"""Configuration for the 24/7 AI Learning & Creation Assistant."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
DOCS_DIR = BASE_DIR / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"

# Account persona used by the strategist & scriptwriter stages
ACCOUNT_PROFILE = {
    "name": "序造",
    "positioning": "从代码视觉创作延伸到实用 AI 技术落地，展示真实可运行的 AI 工作流与智能体工程实践",
    "audience": "关注 AI 前沿应用、希望用 AI 提效或寻找实用 AI 落地案例的创作者、开发者与产品/运营从业者",
    "video_format": "1920x1080 横屏中短视频（90-150 秒），节奏紧凑、先亮结果再拆过程、实事求是、杜绝空话和营销腔",
    "tone": "克制、专业、坦诚、有实测数据和真实画面证据",
}

# Verified, high-signal AI industry news feeds (RSS / Atom)
RSS_NEWS_SOURCES = [
    {"name": "OpenAI News", "url": "https://openai.com/news/rss.xml", "lang": "en", "category": "官方动态"},
    {"name": "Google DeepMind", "url": "https://deepmind.google/blog/rss.xml", "lang": "en", "category": "官方动态"},
    {"name": "Hugging Face Blog", "url": "https://huggingface.co/blog/feed.xml", "lang": "en", "category": "开源生态"},
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "lang": "en", "category": "行业资讯"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "lang": "en", "category": "行业资讯"},
    {"name": "Simon Willison", "url": "https://simonwillison.net/atom/everything/", "lang": "en", "category": "工程实战"},
    {"name": "量子位", "url": "https://www.qbitai.com/feed", "lang": "zh", "category": "行业资讯"},
    {"name": "IT之家 AI", "url": "https://www.ithome.com/rss/", "lang": "zh", "category": "行业资讯", "ai_filter": True},
    {"name": "爱范儿 AI", "url": "https://www.ifanr.com/feed", "lang": "zh", "category": "产品应用", "ai_filter": True},
    {"name": "少数派 AI", "url": "https://sspai.com/feed", "lang": "zh", "category": "效率工具", "ai_filter": True},
]

# High-signal AI YouTube creators (official free Atom feeds, no API key required)
YOUTUBE_AI_CHANNELS = [
    {"name": "Two Minute Papers", "channel_id": "UCbfYPyITQ-7l4upoX8nvctg"},
    {"name": "Matt Wolfe", "channel_id": "UChpleBmo18P08aKCIgti38g"},
    {"name": "Matthew Berman", "channel_id": "UCawZsQWqfGSbCI5yjkdVkTA"},
    {"name": "AI Explained", "channel_id": "UCNJ1Ymd5yFuUPtn21xtRbbw"},
    {"name": "Fireship", "channel_id": "UCsBjURrPoezykLs9EqgamOA"},
    {"name": "Andrej Karpathy", "channel_id": "UCXUPKJO5MZQN11PqgIvyuvQ"},
    {"name": "AI Jason", "channel_id": "UCrXSVX9a1mj8l0CMLwKgMVw"},
    {"name": "Greg Isenberg", "channel_id": "UCPjNBjflYl0-HQtUvOx0Ibw"},
]

# Bilibili AI hot video search queries (public search API, sorted by views/recency)
BILIBILI_AI_QUERIES = [
    "AI Agent 智能体",
    "AI 工具 教程 工作流",
    "大模型 最新",
]

# Keywords used to filter general tech feeds & Hacker News
AI_KEYWORDS = (
    "ai", "llm", "agent", "gpt", "claude", "gemini", "deepseek", "qwen",
    "openai", "anthropic", "deepmind", "diffusion", "rag", "mcp", "cursor",
    "copilot", "model", "transformer", "multimodal", "video generation",
    "sora", "kling", "seedance", "vibe coding", "大模型", "智能体", "人工智能",
    "提示词", "工作流", "开源模型", "多模态", "文生视频", "生成式",
)

# Approximate CNY cost per 1M tokens for transparent daily cost reporting
MODEL_PRICING_CNY_PER_1M = {
    "deepseek-chat": (2.0, 8.0),
    "deepseek-reasoner": (4.0, 16.0),
    "qwen-plus": (0.8, 2.0),
    "qwen-max": (2.4, 9.6),
    "gemini-2.5-flash": (1.1, 4.4),
    "gemini-2.5-pro": (9.0, 72.0),
    "gpt-4o-mini": (1.1, 4.4),
    "gpt-4o": (18.0, 72.0),
    "moonshot-v1-32k": (12.0, 12.0),
}


def get_llm_config() -> dict:
    """Read OpenAI-compatible LLM settings from environment."""
    return {
        "api_key": os.getenv("LLM_API_KEY", "").strip(),
        "base_url": os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip().rstrip("/"),
        "model": os.getenv("LLM_MODEL", "deepseek-chat").strip(),
        "timeout": int(os.getenv("LLM_TIMEOUT", "120")),
    }


def get_runtime_config() -> dict:
    """Read runtime delivery & limits settings from environment."""
    smtp_user = os.getenv("SMTP_USER", "").strip()
    return {
        "smtp_host": os.getenv("SMTP_HOST", "").strip(),
        "smtp_port": int(os.getenv("SMTP_PORT", "465")),
        "smtp_user": smtp_user,
        "smtp_pass": os.getenv("SMTP_PASS", "").strip(),
        "email_to": os.getenv("EMAIL_TO", "").strip() or smtp_user,
        "email_from_name": os.getenv("EMAIL_FROM_NAME", "序造 AI 助理").strip(),
        "dashboard_url": os.getenv("DASHBOARD_URL", "").strip(),
        "youtube_api_key": os.getenv("YOUTUBE_API_KEY", "").strip(),
        "max_news_candidates": int(os.getenv("MAX_NEWS_CANDIDATES", "45")),
        "max_video_candidates": int(os.getenv("MAX_VIDEO_CANDIDATES", "25")),
        "lookback_hours": int(os.getenv("LOOKBACK_HOURS", "72")),
    }
