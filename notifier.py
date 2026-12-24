"""Email SMTP notifier (HTML + plain-text multipart) using Python standard library."""
from __future__ import annotations

import html
import smtplib
import ssl
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any

from storage import render_briefing_markdown


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def build_email_subject(brief: dict[str, Any]) -> str:
    date_str = brief.get("meta", {}).get("date", "")
    topics = brief.get("topics") or []
    lead = topics[0].get("title", "")[:22] if topics else "今日 AI 热点与选题简报"
    return f"序造 AI 创作简报 ({date_str})｜{lead}"


def build_email_html(brief: dict[str, Any], dashboard_url: str = "") -> str:
    """Render a clean, mobile-friendly HTML morning briefing email."""
    meta = brief.get("meta", {})
    stats = brief.get("stats", {})
    date_str = _esc(meta.get("date", ""))
    generated_at = _esc(meta.get("generated_at", ""))

    news_html = []
    for idx, item in enumerate(brief.get("curated_news", [])[:6], 1):
        title = _esc(item.get("title_zh") or item.get("title", ""))
        url = _esc(item.get("url", ""))
        source = _esc(item.get("source", ""))
        category = _esc(item.get("category", "AI"))
        score = f"{float(item.get('score', 0)):.1f}"
        summary = _esc(item.get("summary", ""))
        why = _esc(item.get("why_it_matters", ""))
        news_html.append(
            f"""
            <tr>
              <td style="padding:14px 16px;border-bottom:1px solid #eceef2;">
                <div style="font-size:12px;color:#64748b;margin-bottom:4px;">
                  <span style="display:inline-block;background:#fef3c7;color:#92400e;padding:2px 7px;border-radius:4px;font-weight:600;margin-right:6px;">{category}</span>
                  <span>{source}</span>
                  <span style="float:right;color:#b45309;font-weight:700;">{score} / 10</span>
                </div>
                <div style="font-size:15px;font-weight:700;line-height:1.45;margin:4px 0;">
                  <a href="{url}" style="color:#0f172a;text-decoration:none;">{idx}. {title} ↗</a>
                </div>
                <div style="font-size:13.5px;color:#475569;line-height:1.6;">{summary}</div>
                {f'<div style="margin-top:6px;padding:6px 10px;background:#fffbeb;border-left:3px solid #d97706;font-size:12.5px;color:#78350f;">值得关注：{why}</div>' if why else ''}
              </td>
            </tr>
            """
        )

    videos_html = []
    for idx, vid in enumerate(brief.get("curated_videos", [])[:5], 1):
        title = _esc(vid.get("title_zh") or vid.get("title", ""))
        url = _esc(vid.get("url", ""))
        platform = _esc(vid.get("platform", ""))
        author = _esc(vid.get("author", ""))
        metrics = _esc(vid.get("metrics_text", ""))
        hook = _esc(vid.get("viral_hook", ""))
        takeaway = _esc(vid.get("takeaway", ""))
        is_yt = "youtube" in str(vid.get("platform", "")).lower()
        badge_bg = "#fee2e2" if is_yt else "#e0f2fe"
        badge_fg = "#b91c1c" if is_yt else "#0369a1"
        videos_html.append(
            f"""
            <tr>
              <td style="padding:12px 16px;border-bottom:1px solid #eceef2;">
                <div style="font-size:12px;color:#64748b;margin-bottom:4px;">
                  <span style="display:inline-block;background:{badge_bg};color:{badge_fg};padding:2px 7px;border-radius:4px;font-weight:600;margin-right:6px;">{platform}</span>
                  <span>{author}</span>
                  <span style="float:right;color:#334155;font-weight:600;">{metrics}</span>
                </div>
                <div style="font-size:14.5px;font-weight:700;line-height:1.45;margin:4px 0;">
                  <a href="{url}" style="color:#0f172a;text-decoration:none;">{idx}. {title} ↗</a>
                </div>
                <div style="font-size:13px;color:#475569;line-height:1.55;"><strong>爆点：</strong>{hook}</div>
                <div style="font-size:13px;color:#475569;line-height:1.55;margin-top:2px;"><strong>借鉴：</strong>{takeaway}</div>
              </td>
            </tr>
            """
        )

    topics_html = []
    for idx, t in enumerate(brief.get("topics", [])[:3], 1):
        star = "★ Top 1（已生成初版脚本）" if idx == 1 else f"选题 {idx}"
        topics_html.append(
            f"""
            <div style="padding:12px 14px;margin-bottom:10px;border-radius:8px;border:1px solid {'#f59e0b' if idx == 1 else '#e2e8f0'};background:{'#fffbeb' if idx == 1 else '#f8fafc'};">
              <div style="font-size:12px;font-weight:700;color:{'#b45309' if idx == 1 else '#475569'};margin-bottom:4px;">
                {star} · 推荐指数 {float(t.get('priority', 0)):.1f}/10
              </div>
              <div style="font-size:15px;font-weight:700;color:#0f172a;margin-bottom:4px;">{_esc(t.get('title', ''))}</div>
              <div style="font-size:13px;color:#334155;line-height:1.55;"><strong>0-3秒钩子：</strong>{_esc(t.get('hook', ''))}</div>
              <div style="font-size:13px;color:#475569;line-height:1.55;margin-top:2px;"><strong>核心看点：</strong>{_esc(t.get('angle', ''))}</div>
            </div>
            """
        )

    script = brief.get("draft_script") or {}
    segments_html = []
    for seg in script.get("segments", []):
        segments_html.append(
            f"""
            <div style="padding:10px 12px;margin-bottom:8px;background:#f8fafc;border-radius:6px;border:1px solid #e2e8f0;">
              <div style="font-size:12px;font-weight:700;color:#b45309;font-family:monospace;">{_esc(seg.get('time', ''))}</div>
              <div style="font-size:12.5px;color:#0369a1;margin:3px 0;">画面：{_esc(seg.get('visual', ''))}</div>
              <div style="font-size:13.5px;color:#0f172a;line-height:1.6;">{_esc(seg.get('voiceover', ''))}</div>
            </div>
            """
        )

    cta_btn = (
        f"""
        <div style="text-align:center;margin:22px 0 6px;">
          <a href="{_esc(dashboard_url)}" style="display:inline-block;background:#d97706;color:#ffffff;font-weight:700;font-size:14px;padding:12px 26px;border-radius:8px;text-decoration:none;">
            打开 1920×1080 完整横屏简报看板 ↗
          </a>
        </div>
        """
        if dashboard_url
        else ""
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<body style="margin:0;padding:0;background:#f1f5f9;font-family:'PingFang SC','Microsoft YaHei',-apple-system,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="680" cellspacing="0" cellpadding="0" style="max-width:680px;width:100%;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #e2e8f0;">
          <!-- Dark Studio Header -->
          <tr>
            <td style="background:#0f131a;padding:26px 24px;color:#f3f1ec;">
              <div style="font-size:12px;letter-spacing:0.08em;color:#e5a93b;font-weight:700;margin-bottom:8px;">
                序造 · 24H AI 学习与创作助理 ｜ {date_str}
              </div>
              <div style="font-size:20px;font-weight:700;line-height:1.4;margin-bottom:10px;">
                「每天早上醒来，我的 AI 助理已经替我完成了这些工作。」
              </div>
              <div style="font-size:13.5px;color:#cbd5e1;line-height:1.6;">
                {_esc(brief.get('daily_summary', ''))}
              </div>
              <div style="margin-top:16px;padding-top:14px;border-top:1px solid rgba(255,255,255,0.12);font-size:12.5px;color:#94a3b8;font-family:monospace;">
                全网采集 <strong style="color:#f8fafc;">{stats.get('raw_total', 0)}</strong> 条
                &nbsp;｜&nbsp; 精选 <strong style="color:#e5a93b;">{stats.get('selected_news', 0)}</strong> 资讯 + <strong style="color:#e5a93b;">{stats.get('selected_videos', 0)}</strong> 视频
                &nbsp;｜&nbsp; 耗时 <strong style="color:#f8fafc;">{stats.get('elapsed_sec', 0)}s</strong>
                &nbsp;｜&nbsp; 成本 <strong style="color:#38b27a;">¥{float(stats.get('estimated_cost_cny', 0)):.3f}</strong>
              </div>
            </td>
          </tr>

          <!-- Section 1: Curated News -->
          <tr>
            <td style="padding:20px 24px 6px;">
              <div style="font-size:16px;font-weight:700;color:#0f172a;padding-bottom:8px;border-bottom:2px solid #0f172a;">
                01｜今日值得关注的 AI 行业动态
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:0 8px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                {''.join(news_html)}
              </table>
            </td>
          </tr>

          <!-- Section 2: Hot AI Videos -->
          <tr>
            <td style="padding:22px 24px 6px;">
              <div style="font-size:16px;font-weight:700;color:#0f172a;padding-bottom:8px;border-bottom:2px solid #0f172a;">
                02｜最新最火 AI 短视频拆解（YouTube / B站）
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:0 8px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                {''.join(videos_html)}
              </table>
            </td>
          </tr>

          <!-- Section 3: Topics -->
          <tr>
            <td style="padding:22px 24px 8px;">
              <div style="font-size:16px;font-weight:700;color:#0f172a;padding-bottom:8px;border-bottom:2px solid #0f172a;margin-bottom:14px;">
                03｜今日推荐内容选题（3 选 1）
              </div>
              {''.join(topics_html)}
            </td>
          </tr>

          <!-- Section 4: Draft Script -->
          <tr>
            <td style="padding:14px 24px 24px;">
              <div style="font-size:16px;font-weight:700;color:#0f172a;padding-bottom:8px;border-bottom:2px solid #0f172a;margin-bottom:12px;">
                04｜Top 1 横屏初版脚本
              </div>
              <div style="font-size:15px;font-weight:700;margin-bottom:6px;">{_esc(script.get('title', ''))}</div>
              {f'<div style="padding:8px 12px;background:#fef2f2;border-left:3px solid #dc2626;color:#991b1b;font-size:13px;font-weight:600;margin-bottom:12px;">开场字幕：「{_esc(script.get("opening_subtitle", ""))}」</div>' if script.get('opening_subtitle') else ''}
              {''.join(segments_html)}
              {f'<div style="padding:10px 12px;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:6px;font-size:13px;color:#065f46;margin-top:8px;"><strong>评论区互动引导：</strong>{_esc(script.get("cta", ""))}</div>' if script.get('cta') else ''}
              {cta_btn}
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background:#f8fafc;padding:14px 24px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;text-align:center;">
              由 序造 24H AI 助理自动生成 · {generated_at} · 模式 {_esc(meta.get('mode', ''))}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_email_briefing(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    email_to: str,
    brief: dict[str, Any],
    dashboard_url: str = "",
    from_name: str = "序造 AI 助理",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Send HTML + plain-text daily briefing email via SMTP (SSL 465 or STARTTLS 587)."""
    subject = build_email_subject(brief)
    plain_body = render_briefing_markdown(brief)
    if dashboard_url:
        plain_body += f"\n完整横屏看板：{dashboard_url}\n"
    html_body = build_email_html(brief, dashboard_url=dashboard_url)

    recipients = [addr.strip() for addr in (email_to or "").split(",") if addr.strip()]
    if dry_run or not (smtp_host and smtp_user and smtp_pass and recipients):
        missing = []
        if not smtp_host:
            missing.append("SMTP_HOST")
        if not smtp_user:
            missing.append("SMTP_USER")
        if not smtp_pass:
            missing.append("SMTP_PASS")
        if not recipients:
            missing.append("EMAIL_TO")
        return {
            "sent": False,
            "reason": "dry_run" if dry_run else f"missing_{','.join(missing)}",
            "subject": subject,
            "html_bytes": len(html_body.encode("utf-8")),
            "recipients": recipients,
        }

    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header(from_name, "utf-8")), smtp_user))
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    context = ssl.create_default_context()
    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=25, context=context) as server:
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=25) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_string())

    return {
        "sent": True,
        "subject": subject,
        "recipients": recipients,
        "html_bytes": len(html_body.encode("utf-8")),
    }
