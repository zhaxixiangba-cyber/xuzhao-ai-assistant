# 序造 · 24小时 AI 学习与创作助理

> 「每天早上醒来，我的 AI 助理已经替我完成了这些工作。」

一个**纯 Python 标准库、零第三方依赖、零服务器成本**的 24 小时自动化 AI 学习与创作智能体：每天清晨 07:00 在 GitHub Actions 云端自动醒来，完成全网 AI 资讯 + YouTube / B 站热门 AI 短视频采集 → 大模型降噪筛选与爆款拆解 → 生成 3 个定制选题 → 撰写 Top 1 横屏初版脚本 → 更新 GitHub Pages 横屏可视化看板并发送 HTML 晨间简报到你的邮箱。

## 核心工作流

1. **多源采集（`collectors.py`）**：并发抓取 OpenAI / DeepMind / Hugging Face 官方动态与 Daily Papers、Hacker News、GitHub AI 热门开源项目、中文科技源，以及 YouTube 头部 AI 频道与 B 站 AI 热门视频。
2. **去重与归档（`storage.py`）**：跨天自动去重，生成 `docs/data/YYYY-MM-DD.json`（驱动看板与历史日历切换）与 `output/brief-YYYY-MM-DD.md`（可直接复制到提词器）。
3. **大模型分析（`llm_pipeline.py`）**：兼容 OpenAI / 统一网关协议，自动输出今日精选 AI 动态、热门 AI 短视频爆点拆解、降噪淘汰样本、3 个《序造》定制选题卡与 Top 1 完整横屏初版脚本。
4. **横屏看板与邮箱推送（`docs/index.html` + `notifier.py`）**：暗色工作室风宽屏简报看板（支持一键复制脚本、切换「AI 降噪对比」与「数据源监控」视图），并通过 SMTP 发送排版精美的 HTML 晨间简报邮件。

## 一、本地快速运行

```powershell
# 1. 复制配置并填写模型 Key 与邮箱 SMTP 信息
Copy-Item .env.example .env

# 2. 运行完整流程（先不发邮件可加 --dry-run）
python main.py --dry-run

# 3. 本地查看 1920×1080 横屏看板
python -m http.server 8080 --directory docs
```

## 二、GitHub Actions 24H 云端运行 Secrets 清单

在仓库 `Settings -> Secrets and variables -> Actions` 配置：
- `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`
- `SMTP_HOST` / `SMTP_PORT`（默认 `465`）/ `SMTP_USER` / `SMTP_PASS`（授权码）/ `EMAIL_TO`
- `DASHBOARD_URL`（GitHub Pages 看板地址）
- `YOUTUBE_API_KEY`（可选）

并在 `Settings -> Pages` 开启 `Deploy from a branch` → `main` 分支 `/docs` 目录。

## 自检测试

```powershell
python -m unittest discover -s tests -v
```
