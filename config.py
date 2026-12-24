"""Configuration for the 24/7 AI Learning & Creation Assistant (Xuzhao 6-Track Edition)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
DOCS_DIR = BASE_DIR / "docs"
DOCS_DATA_DIR = DOCS_DIR / "data"

# Account persona & 6 strict creative-engineering tracks for Xuzhao
ACCOUNT_PROFILE = {
    "name": "序造",
    "tracks": [
        "AI视频制作与爆款拆解（即梦/Seedance/可灵/Sora/Veo/Runway/ComfyUI工作流、配音剪辑自动化，以及高播放 AI 短片/爆款视频的前3秒钩子、节奏结构、视觉奇观与可复刻制作链路拆解）",
        "代码视频制作（Remotion/Manim/Motion Canvas/Three.js/Canvas/Shader/FFmpeg 代码生成视觉与科普短视频）",
        "AI智能体开发（Claude Code/Codex/Cursor/MCP/Skills、多智能体编排、自动化工作流与真实 Agent 工程）",
        "三维模型（AI 3D 生成/Hunyuan3D/Tripo/Meshy/Gaussian Splatting、Blender Python 与 MCP 自动化建模渲染）",
        "游戏开发（Godot/Unity/Unreal/WebGL 小游戏、AI 辅助游戏原型、程序化生成与技术美术管线）",
        "实用工具与软件开发（Vibe Coding 实战软件、提效小工具、开源独立开发产品与工程落地）",
    ],
    "reject_topics": (
        "严格淘汰：大厂融资估值八卦、高管人事变动、政策/伦理/安全护栏口水战、"
        "无实测无代码演示的纯公关通稿、纯抽象理论且无开源代码或可视化演示的论文。"
    ),
    "positioning": (
        "围绕 AI 视频制作、代码视频制作、AI 智能体开发、三维模型、游戏开发、实用工具与软件开发六大赛道，"
        "展示真实可运行的工程落地、视觉创作工作流与工具实战"
    ),
    "audience": "关注 AI 创作落地、代码视觉、3D/游戏开发、智能体与实用软件工具的创作者、开发者与产品实践者",
    "video_format": "1920x1080 横屏技术与创作实战视频（90-150 秒），结果画面前置、实测有数据、克制专业、杜绝空话和营销腔",
    "tone": "克制、实测导向、画面和代码说话、坦诚讲边界与成本",
}

# Verified, high-signal feeds across AI engineering, 3D/Blender, game dev, and dev tools
RSS_NEWS_SOURCES = [
    {"name": "OpenAI News", "url": "https://openai.com/news/rss.xml", "lang": "en", "category": "官方动态"},
    {"name": "Google DeepMind", "url": "https://deepmind.google/blog/rss.xml", "lang": "en", "category": "官方动态"},
    {"name": "Hugging Face Blog", "url": "https://huggingface.co/blog/feed.xml", "lang": "en", "category": "开源生态"},
    {"name": "Simon Willison", "url": "https://simonwillison.net/atom/everything/", "lang": "en", "category": "实用工具开发"},
    {"name": "BlenderNation", "url": "https://www.blendernation.com/feed/", "lang": "en", "category": "三维模型"},
    {"name": "80 Level", "url": "https://80.lv/feed/", "lang": "en", "category": "游戏与3D"},
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/category/artificial-intelligence/feed/", "lang": "en", "category": "行业动态", "ai_filter": True},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "lang": "en", "category": "行业动态", "ai_filter": True},
    {"name": "量子位", "url": "https://www.qbitai.com/feed", "lang": "zh", "category": "行业动态", "ai_filter": True},
    {"name": "IT之家 AI", "url": "https://www.ithome.com/rss/", "lang": "zh", "category": "行业动态", "ai_filter": True},
    {"name": "爱范儿 AI", "url": "https://www.ifanr.com/feed", "lang": "zh", "category": "实用工具开发", "ai_filter": True},
    {"name": "少数派 AI", "url": "https://sspai.com/feed", "lang": "zh", "category": "实用工具开发", "ai_filter": True},
]

# 10 verified vertical YouTube creators spanning all 6 Xuzhao tracks
YOUTUBE_AI_CHANNELS = [
    {"name": "Fireship", "channel_id": "UCsBjURrPoezykLs9EqgamOA", "track": "实用工具开发"},
    {"name": "AI Jason", "channel_id": "UCrXSVX9a1mj8l0CMLwKgMVw", "track": "智能体开发"},
    {"name": "Two Minute Papers", "channel_id": "UCbfYPyITQ-7l4upoX8nvctg", "track": "AI视频与3D"},
    {"name": "Matt Wolfe", "channel_id": "UChpleBmo18P08aKCIgti38g", "track": "AI视频制作"},
    {"name": "Olivio Sarikas", "channel_id": "UCCKx8mAHiFus-XYQLy_WnaA", "track": "AI视频制作"},
    {"name": "3Blue1Brown", "channel_id": "UCYO_jab_esuFRV4b17AJtAw", "track": "代码视频"},
    {"name": "Hyperplexed", "channel_id": "UCmEzz-dPBVQhUHRTT4OoIAQ", "track": "代码视频"},
    {"name": "Blender Guru", "channel_id": "UCOKHwx1VCdgnxwbjyb9Iu1g", "track": "三维模型"},
    {"name": "Brackeys", "channel_id": "UCYbK_tjZ2OrIZFBvU6CCMiA", "track": "游戏开发"},
    {"name": "The Coding Train", "channel_id": "UCvjgXvBlbQiydffZU7m1_aw", "track": "代码视频"},
]

# Focused Bilibili search queries mapped to Xuzhao's 6 tracks + viral AI video dissection
BILIBILI_AI_QUERIES = [
    "AI视频 爆款 短片",
    "AI视频制作 工作流 即梦 可灵",
    "代码生成视频 Remotion Manim",
    "AI Agent 智能体开发",
    "Blender AI 3D建模",
    "AI 游戏开发 Godot Unity",
    "AI编程 实用工具 软件开发",
]

# Focused keywords for filtering general tech feeds & Hacker News strictly toward Xuzhao's 6 tracks
AI_KEYWORDS = (
    # AI video production
    "sora", "veo", "kling", "seedance", "runway", "comfyui", "video generation", "text-to-video",
    "image-to-video", "wan2", "hunyuanvideo", "ltx", "dubbing", "tts", "即梦", "可灵", "ai视频", "文生视频", "漫剧",
    # Code-rendered video & creative visuals
    "remotion", "manim", "motion canvas", "ffmpeg", "three.js", "threejs", "webgl", "webgpu", "shader",
    "glsl", "svg animation", "generative art", "canvas", "代码视频", "代码生成视频", "可视化动画",
    # AI agents & automation engineering
    "agent", "mcp", "claude code", "codex", "cursor", "windsurf", "workflow", "automation",
    "openclaw", "cua", "computer use", "skill", "智能体", "工作流", "自动化",
    # 3D models & Blender
    "blender", "3d model", "3d generation", "gaussian splatting", "3dgs", "hunyuan3d", "tripo",
    "meshy", "rodin", "nerf", "mesh", "rigging", "geometry nodes", "三维", "3d建模", "建模",
    # Game development
    "godot", "unity", "unreal", "ue5", "gamedev", "game dev", "game engine", "indie game",
    "procedural generation", "游戏开发", "独立游戏", "游戏引擎", "技术美术",
    # Practical tools & software dev
    "vibe coding", "open source", "cli tool", "desktop app", "developer tool", "deepseek",
    "qwen", "gemini", "claude", "gpt", "开源工具", "实用工具", "独立开发", "ai编程", "软件开发",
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
        "max_news_candidates": int(os.getenv("MAX_NEWS_CANDIDATES", "50")),
        "max_video_candidates": int(os.getenv("MAX_VIDEO_CANDIDATES", "30")),
        "lookback_hours": int(os.getenv("LOOKBACK_HOURS", "72")),
    }
