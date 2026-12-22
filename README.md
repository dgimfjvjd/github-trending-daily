# GitHub 每日热门项目

每天北京时间 **09:00** 自动抓取 GitHub Trending 今日榜，整理成中文 Markdown 简报，并发布为本仓库的 GitHub Issue。

这个定时任务运行在 **GitHub Actions 云端**，不需要打开 Codex，也不需要电脑开机。

## 在哪里看

- 打开本仓库的 **Issues**，查看标题类似 `GitHub 每日热门 · 2026-12-17` 的 Issue。
- Issue 会自动分配给你并带有 `daily-report` 标签，正常情况下 GitHub 会发送站内/邮件通知。
- 如果没收到邮件，检查 GitHub 的 **Settings → Notifications**，确认开启了邮箱通知，并将本仓库设为 Watching。

## 手动测试

1. 打开仓库的 **Actions** 页面。
2. 选择 **GitHub 每日热门项目**。
3. 点击 **Run workflow**。
4. 等待几十秒后到 **Issues** 查看当天简报。

同一天重复运行会更新当天已有 Issue，不会重复创建。

## 调整执行时间

编辑 `.github/workflows/daily.yml` 中的 cron：

```yaml
- cron: "0 1 * * *"
```

GitHub Actions 使用 **UTC 时间**：

- 北京时间 09:00 = UTC 01:00 → `0 1 * * *`
- 北京时间 08:30 = UTC 00:30 → `30 0 * * *`
- 北京时间 21:00 = UTC 13:00 → `0 13 * * *`

GitHub 的定时任务在高峰期可能延迟几分钟，这是正常现象。

## 本地运行

只需要 Python 3.10+，不依赖第三方 Python 包：

```bash
python3 scripts/trending_report.py --output report.md
```

如果要从已经保存的 HTML 测试解析器：

```bash
python3 scripts/trending_report.py \
  --input trending.html \
  --output report.md \
  --now "2026-12-17T09:00:00+08:00"
```

## 工作方式

```text
GitHub Actions（每天 01:00 UTC）
        ↓
scripts/trending_report.py 抓取 GitHub Trending Today
        ↓
生成 report.md
        ↓
通过 GitHub CLI 创建/更新当天 Issue
```

脚本只使用 Python 标准库；如果 GitHub Trending 无法访问或页面结构发生变化，工作流会失败并在 Actions 中显示错误，不会编造数据。

## 文件说明

- `.github/workflows/daily.yml`：云端定时任务。
- `scripts/trending_report.py`：抓取、解析并生成 Markdown 简报。
