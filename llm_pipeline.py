"""LLM curation, topic generation, and widescreen draft script pipeline."""
from __future__ import annotations

import json
import re
from typing import Any

from config import ACCOUNT_PROFILE, MODEL_PRICING_CNY_PER_1M
from http_util import http_post_json

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Robustly parse a JSON object from LLM output, stripping markdown fences if present."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("LLM returned empty content")
    match = JSON_FENCE_RE.search(text)
    if match:
        text = match.group(1).strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        obj = json.loads(text[start : end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError(f"Failed to parse JSON from LLM response: {text[:240]}")


def estimate_cost_cny(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    lowered = model.lower()
    in_price, out_price = 2.0, 8.0  # sensible fallback (DeepSeek-class pricing)
    for key, pair in MODEL_PRICING_CNY_PER_1M.items():
        if key in lowered:
            in_price, out_price = pair
            break
    return round((prompt_tokens * in_price + completion_tokens * out_price) / 1_000_000, 4)


def call_llm_json(
    llm_cfg: dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
) -> tuple[dict[str, Any], dict[str, int]]:
    """Invoke any OpenAI-compatible /chat/completions endpoint and return parsed JSON + token usage."""
    api_key = llm_cfg.get("api_key", "")
    if not api_key:
        raise RuntimeError("Missing LLM_API_KEY in environment or .env")

    endpoint = f"{llm_cfg['base_url']}/chat/completions"
    payload: dict[str, Any] = {
        "model": llm_cfg["model"],
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    # Request JSON mode where supported; fall back transparently if provider rejects response_format
    payload_with_fmt = dict(payload, response_format={"type": "json_object"})
    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        resp = http_post_json(endpoint, payload_with_fmt, headers=headers, timeout=llm_cfg["timeout"])
    except RuntimeError as err:
        if "400" in str(err) and "response_format" in str(err).lower():
            resp = http_post_json(endpoint, payload, headers=headers, timeout=llm_cfg["timeout"])
        else:
            raise

    choices = resp.get("choices") or []
    if not choices:
        raise RuntimeError(f"LLM response missing choices: {resp}")
    content = choices[0].get("message", {}).get("content", "")
    usage_raw = resp.get("usage") or {}
    usage = {
        "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
        "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
        "total_tokens": int(usage_raw.get("total_tokens") or 0),
    }
    return extract_json_object(content), usage


def _merge_usage(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {
        "prompt_tokens": a["prompt_tokens"] + b["prompt_tokens"],
        "completion_tokens": a["completion_tokens"] + b["completion_tokens"],
        "total_tokens": a["total_tokens"] + b["total_tokens"],
    }


def _pack_candidates(news: list[dict[str, Any]], videos: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], str]:
    lookup: dict[str, dict[str, Any]] = {}
    lines = ["=== 候选 AI 行业资讯 ==="]
    for idx, item in enumerate(news, 1):
        cid = f"N{idx}"
        lookup[cid] = item
        lines.append(
            f"[{cid}] ({item.get('source', '')} | {item.get('category', '')} | {item.get('metrics_text', '')}) "
            f"{item.get('title', '')} —— {item.get('summary', '')[:160]}"
        )
    lines.append("\n=== 候选热门 AI 短视频（YouTube / B站） ===")
    for idx, vid in enumerate(videos, 1):
        cid = f"V{idx}"
        lookup[cid] = vid
        lines.append(
            f"[{cid}] ({vid.get('platform', '')} | {vid.get('author', '')} | {vid.get('metrics_text', '')}) "
            f"{vid.get('title', '')} —— {vid.get('summary', '')[:140]}"
        )
    return lookup, "\n".join(lines)


def build_rule_based_fallback(
    news: list[dict[str, Any]],
    videos: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deterministic fallback briefing when --skip-llm is used or no LLM_API_KEY is set."""
    top_news = news[:6]
    top_videos = videos[:5]
    dropped = news[6:10] + videos[5:7]

    curated_news = [
        {
            "id": f"N{i}",
            "title": it["title"],
            "title_zh": it["title"],
            "url": it["url"],
            "source": it["source"],
            "category": it.get("category", "行业资讯"),
            "metrics_text": it.get("metrics_text", ""),
            "published_at": it.get("published_at", ""),
            "score": round(max(6.5, min(9.5, it.get("hot_score", 60) / 10)), 1),
            "summary": it.get("summary") or "（当前为未接入大模型预览模式，填入 LLM_API_KEY 后自动生成深度中文摘要）",
            "why_it_matters": "接入 LLM_API_KEY 后将自动提炼技术影响与创作者落地启发。",
        }
        for i, it in enumerate(top_news, 1)
    ]

    curated_videos = [
        {
            "id": f"V{i}",
            "platform": v.get("platform", "Video"),
            "title": v["title"],
            "title_zh": v["title"],
            "url": v["url"],
            "author": v.get("author", ""),
            "thumbnail": v.get("thumbnail", ""),
            "metrics_text": v.get("metrics_text", ""),
            "views": v.get("views", 0),
            "published_at": v.get("published_at", ""),
            "score": round(max(6.5, min(9.5, v.get("hot_score", 60) / 10)), 1),
            "viral_hook": "（预览模式）接入大模型后将自动拆解该视频的标题钩子与传播结构。",
            "takeaway": "可结合实测案例做本土化技术复现或工作流拆解。",
        }
        for i, v in enumerate(top_videos, 1)
    ]

    dropped_samples = [
        {
            "id": f"DROP-{i}",
            "kind": it.get("kind", "news"),
            "title": it.get("title", ""),
            "source": it.get("source") or it.get("platform", ""),
            "reason": "预览模式按热度排序暂列候选池，启用大模型后按信息密度与相关性过滤。",
        }
        for i, it in enumerate(dropped, 1)
    ]

    lead_title = curated_news[0]["title"] if curated_news else "AI 智能体每日自动化工作流"
    topics = [
        {
            "title": f"实测拆解：{lead_title[:24]}，普通创作者怎么用进日常工作流？",
            "priority": 9.2,
            "format": "1920×1080 横屏实战拆解（110秒）",
            "angle": "跳过空洞概念，直接演示真实输入、运行过程与最终产出，帮观众省掉踩坑时间。",
            "hook": "每天早上醒来，我的 AI 助理已经替我筛完 80 条资讯并写好初版脚本。",
            "target_audience": "有 AI 效率与自动化落地需求的创作者、产品与开发者",
            "source_basis": curated_news[0]["source"] if curated_news else "今日采集池",
        },
        {
            "title": "本周最火的 AI 工具/项目横评：哪些真能干活，哪些只是演示泡沫？",
            "priority": 8.5,
            "format": "1920×1080 横屏对比评测（120秒）",
            "angle": "基于今日高热度开源项目与热门视频，挑 3 个同类方案做同一任务实测。",
            "hook": "同样刷屏的三个 AI 工具，我拿真实工作流跑了一遍，结果差距有点大。",
            "target_audience": "想选型 AI 工具但不想交智商税的实用派观众",
            "source_basis": "GitHub / YouTube / B站热门视频",
        },
        {
            "title": "零服务器成本：用 GitHub Actions 搭一个 24 小时替你盯 AI 动态的助理",
            "priority": 8.3,
            "format": "1920×1080 横屏工程实录（130秒）",
            "angle": "完整展示采集、去重、AI 筛选、企业微信推送的极简闭环，以及真实每日账单。",
            "hook": "不用买服务器，每天不到一毛钱，让 AI 每天早上七点准时把简报发到手机。",
            "target_audience": "对 AI Agent 落地感兴趣、想复刻自动化助理的用户",
            "source_basis": "本系统真实架构与运行数据",
        },
    ]

    draft_script = {
        "title": "我给自己做了一个24小时工作的AI学习与创作助理",
        "alt_titles": [
            "每天不到1毛钱：我做了一个早上7点准时交稿的AI创作助理",
            "从视觉创作到实用AI：我把每天两小时的选题调研交给了智能体",
        ],
        "duration_estimate": "115 秒（横屏 1920×1080）",
        "opening_subtitle": "每天早上醒来，我的AI助理已经替我完成了这些工作。",
        "segments": [
            {
                "time": "00:00 - 00:12",
                "visual": "黑底极简字幕切清晨桌面，手机弹出企业微信简报推送，随即展开横屏可视化看板总览。",
                "voiceover": "每天早上醒来，我的 AI 助理已经替我完成了这些工作：抓完昨晚全网最新的 AI 动态和热门视频，筛掉噪音，顺手把今天的 3 个选题和初版脚本都放进了看板里。",
            },
            {
                "time": "00:12 - 00:35",
                "visual": "展示需求提示词截图，叠加极简五步架构动画：采集 → 去噪筛选 → 选题 → 脚本 → 企微推送。",
                "voiceover": "以前每天光刷资讯、找爆款视频就要花一两个小时，还经常看完就忘。这次我干脆把整套调研流程拆成五步，做成一个 24 小时自动跑的轻量智能体。",
            },
            {
                "time": "00:35 - 01:15",
                "visual": "终端实时采集日志滚动 → 切到看板「降噪对比」页，展示原始几十条数据被 AI 过滤打分的真实过程。",
                "voiceover": "它每天早上七点在云端自动醒来，先并发抓取官方博客、GitHub 开源项目，加上 YouTube 和 B 站的热门 AI 视频；接着让大模型按信息密度打分，把重复搬运和营销水文直接筛掉，只留下真正值得看的变化。",
            },
            {
                "time": "01:15 - 01:40",
                "visual": "点击看板右侧选题卡与初版脚本，展示一键复制和真实每日运行耗时/费用统计。",
                "voiceover": "最后它会结合《序造》的定位给出三个选题，并把排名第一的写成初版脚本，同步推到我的企业微信。当然它写完不是直接能发，大约能替我完成前百分之七十的苦活，真正的判断和质感还得人来把关。",
            },
            {
                "time": "01:40 - 01:55",
                "visual": "回到总览看板与定时运行记录，字幕浮现评论互动问题。",
                "voiceover": "这套系统托管在云端，不用买服务器，每天跑一次不到一毛钱。如果你也想把每天最重复的一件工作交给 AI 助理，评论区告诉我是什么，下期挑一个直接做出来。",
            },
        ],
        "cta": "评论区聊聊：你每天工作里最耗时间、最想交给 AI 助理接手的 1 件重复工作是什么？",
    }

    return {
        "mode": "preview_no_llm",
        "daily_summary": (
            f"今日共采集 {len(news)} 条 AI 资讯与 {len(videos)} 条热门 AI 视频。"
            "当前为离线/无 Key 预览模式，配置 LLM_API_KEY 后将自动执行大模型语义去噪、爆款拆解、定制选题与脚本撰写。"
        ),
        "curated_news": curated_news,
        "curated_videos": curated_videos,
        "dropped_samples": dropped_samples,
        "topics": topics,
        "draft_script": draft_script,
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "estimated_cost_cny": 0.0,
    }


def run_llm_pipeline(
    news_candidates: list[dict[str, Any]],
    video_candidates: list[dict[str, Any]],
    llm_cfg: dict[str, Any],
    skip_llm: bool = False,
) -> dict[str, Any]:
    """Run the 2-stage LLM brain: (1) Curate & filter, (2) Generate topics & draft script."""
    if skip_llm or not llm_cfg.get("api_key"):
        return build_rule_based_fallback(news_candidates, video_candidates)

    lookup, packed_text = _pack_candidates(news_candidates, video_candidates)

    # Stage 1: Curate, filter noise, summarize, and dissect viral video hooks
    curator_system = (
        "你是顶级 AI 科技主编兼短视频内容分析师，服务于技术实战类创作者账号。"
        "你的职责是从原始采集池中淘汰水文、标题党、重复搬运和低信息密度内容，只保留真正有技术变化、工具落地价值或爆款借鉴意义的内容。"
        "必须严格输出合法 JSON，不要输出任何额外说明文字，严禁编造不在候选列表里的 ID。"
    )
    curator_user = f"""请基于下方今日候选数据，完成筛选整理并输出严格 JSON：

{packed_text}

请返回如下 JSON 结构：
{{
  "daily_summary": "2 句话高度凝练今日 AI 领域最核心的 1-2 个趋势变化，克制务实，不要空话",
  "curated_news": [
    {{
      "id": "必须是候选列表里的 N 编号，如 N1",
      "title_zh": "精准中文标题（不超过 32 字）",
      "category": "官方发布 / 开源项目 / 工程实战 / 前沿论文 / 行业趋势 之一",
      "score": 8.8,
      "summary": "1-2 句说清具体发生了什么（优先保留模型名、数字、功能变化）",
      "why_it_matters": "1 句话说明为什么值得 AI 应用者和创作者关注"
    }}
  ],
  "curated_videos": [
    {{
      "id": "必须是候选列表里的 V 编号，如 V1",
      "title_zh": "中文译名或精炼标题（不超过 32 字）",
      "score": 8.6,
      "viral_hook": "1 句话拆解这条视频为什么火/标题与切入点钩子在哪",
      "takeaway": "1 句话说明《序造》账号可以怎么借鉴或差异化切入"
    }}
  ],
  "dropped_samples": [
    {{
      "id": "从你淘汰的候选中挑 5-6 条代表性 N/V 编号",
      "reason": "10-24 字说明淘汰原因（如：纯公关通稿无实测、与 N2 重复报道、偏泛科技非 AI 落地）"
    }}
  ]
}}

要求：
1. curated_news 选 5-7 条（按 score 从高到低），优先保留开源工具、大模型/Agent 实测更新、工程实战。
2. curated_videos 选 4-6 条（尽量兼顾 YouTube 与 B 站，按 score 从高到低）。
3. dropped_samples 选 5-6 条被淘汰的典型候选，用于展示智能体的降噪过滤能力。
"""

    curation, usage1 = call_llm_json(llm_cfg, curator_system, curator_user, temperature=0.25)

    # Re-attach ground-truth URLs, thumbnails, and metrics from original candidates (zero hallucination)
    curated_news: list[dict[str, Any]] = []
    for item in curation.get("curated_news", []):
        src = lookup.get(str(item.get("id", "")).strip())
        if not src or src.get("kind") != "news":
            continue
        curated_news.append({
            "id": item["id"],
            "title": src["title"],
            "title_zh": item.get("title_zh") or src["title"],
            "url": src["url"],
            "source": src["source"],
            "category": item.get("category") or src.get("category", "行业资讯"),
            "metrics_text": src.get("metrics_text", ""),
            "published_at": src.get("published_at", ""),
            "score": float(item.get("score") or 8.0),
            "summary": item.get("summary") or src.get("summary", ""),
            "why_it_matters": item.get("why_it_matters", ""),
        })

    curated_videos: list[dict[str, Any]] = []
    for item in curation.get("curated_videos", []):
        src = lookup.get(str(item.get("id", "")).strip())
        if not src or src.get("kind") != "video":
            continue
        curated_videos.append({
            "id": item["id"],
            "platform": src.get("platform", "Video"),
            "title": src["title"],
            "title_zh": item.get("title_zh") or src["title"],
            "url": src["url"],
            "author": src.get("author", ""),
            "thumbnail": src.get("thumbnail", ""),
            "metrics_text": src.get("metrics_text", ""),
            "views": src.get("views", 0),
            "published_at": src.get("published_at", ""),
            "score": float(item.get("score") or 8.0),
            "viral_hook": item.get("viral_hook", ""),
            "takeaway": item.get("takeaway", ""),
        })

    dropped_samples: list[dict[str, Any]] = []
    for item in curation.get("dropped_samples", []):
        src = lookup.get(str(item.get("id", "")).strip())
        if not src:
            continue
        dropped_samples.append({
            "id": item["id"],
            "kind": src.get("kind", "news"),
            "title": src.get("title", ""),
            "source": src.get("source") or src.get("platform", ""),
            "reason": item.get("reason", "信息密度偏低，未进入今日精选"),
        })

    # Stage 2: Strategist & Scriptwriter tailored to 序造
    strategist_system = (
        "你是《序造》账号的资深内容策划与横屏技术视频编剧。"
        "你写出的选题和口播必须有真实工程感、具体动作和可验证结果，严禁“震惊、颠覆、天花板、不是A而是B”等廉价 AI 营销腔。"
        "必须严格输出合法 JSON。"
    )
    compact_digest = json.dumps(
        {
            "daily_summary": curation.get("daily_summary", ""),
            "curated_news": [
                {"id": x["id"], "title_zh": x["title_zh"], "summary": x["summary"], "why": x["why_it_matters"]}
                for x in curated_news
            ],
            "curated_videos": [
                {"id": x["id"], "platform": x["platform"], "title_zh": x["title_zh"], "hook": x["viral_hook"]}
                for x in curated_videos
            ],
        },
        ensure_ascii=False,
    )

    strategist_user = f"""账号信息：
- 账号名称：{ACCOUNT_PROFILE['name']}
- 定位延伸：{ACCOUNT_PROFILE['positioning']}
- 目标观众：{ACCOUNT_PROFILE['audience']}
- 视频规格：{ACCOUNT_PROFILE['video_format']}
- 表达风格：{ACCOUNT_PROFILE['tone']}

今日精选素材：
{compact_digest}

请基于以上素材，生成 3 个差异化内容选题，并为推荐指数第 1 的选题编写可直接开拍的初版横屏脚本，严格输出 JSON：
{{
  "topics": [
    {{
      "title": "有具体看点的横屏视频标题（14-28字）",
      "priority": 9.3,
      "format": "例如：横屏实战演示 110秒 / 横屏对比拆解 120秒",
      "angle": "核心切入角度与可见成果",
      "hook": "0-3 秒开场一句话钩子（具体画面/结果先行）",
      "target_audience": "最能吸引哪类有 AI 应用需求的用户",
      "source_basis": "关联的今日素材编号与来源"
    }}
  ],
  "draft_script": {{
    "title": "Top 1 选题主标题",
    "alt_titles": ["备选标题 A", "备选标题 B"],
    "duration_estimate": "例如：110-130 秒（横屏 1920×1080）",
    "opening_subtitle": "0-3 秒开场大字幕（短、狠、具体）",
    "segments": [
      {{
        "time": "00:00 - 00:12",
        "visual": "具体画面/录屏/界面特写建议",
        "voiceover": "自然、有停顿感、像真人说话的口播词"
      }}
    ],
    "cta": "与本片主题强相关的评论区互动引导（用于筛选有 AI 需求的用户，不要泛泛求点赞）"
  }}
}}

要求：
1. topics 必须恰好 3 个，彼此切入角度有明显区分（例如：实测落地 / 热门工具对比 / 自动化工作流复刻）。
2. draft_script.segments 安排 5-6 段，覆盖 0-12s 结果前置 → 问题拆解 → 实测过程 → 局限坦白 → 结尾引导。
"""

    creative, usage2 = call_llm_json(llm_cfg, strategist_system, strategist_user, temperature=0.45)
    total_usage = _merge_usage(usage1, usage2)
    cost_cny = estimate_cost_cny(
        llm_cfg["model"],
        total_usage["prompt_tokens"],
        total_usage["completion_tokens"],
    )

    return {
        "mode": f"llm:{llm_cfg['model']}",
        "daily_summary": curation.get("daily_summary", ""),
        "curated_news": curated_news,
        "curated_videos": curated_videos,
        "dropped_samples": dropped_samples,
        "topics": (creative.get("topics") or [])[:3],
        "draft_script": creative.get("draft_script") or {},
        "usage": total_usage,
        "estimated_cost_cny": cost_cny,
    }
