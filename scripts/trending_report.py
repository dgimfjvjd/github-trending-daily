#!/usr/bin/env python3
"""Fetch GitHub Trending (today), parse it, and render a Markdown report.

Uses only the Python standard library so it is safe to run on GitHub Actions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

TRENDING_URL = "https://github.com/trending?since=daily"
SHANGHAI = ZoneInfo("Asia/Shanghai")
WEEKDAYS = "一二三四五六日"

ARTICLE_RE = re.compile(
    r'<article\b[^>]*\bclass="[^"]*\bBox-row\b[^"]*"[^>]*>.*?</article>',
    re.IGNORECASE | re.DOTALL,
)
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
NAME_RE = re.compile(
    r'<h2\b[^>]*>.*?<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
DESCRIPTION_RE = re.compile(
    r'<p\b[^>]*\bclass="[^"]*\bcol-9\b[^"]*"[^>]*>(.*?)</p>',
    re.IGNORECASE | re.DOTALL,
)
LANGUAGE_RE = re.compile(
    r'<span\b[^>]*itemprop="programmingLanguage"[^>]*>(.*?)</span>',
    re.IGNORECASE | re.DOTALL,
)
STARS_RE = re.compile(
    r'<a\b[^>]*href="[^"]*/stargazers"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
FORKS_RE = re.compile(
    r'<a\b[^>]*href="[^"]*/forks"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
TODAY_RE = re.compile(
    r'<span\b[^>]*\bclass="[^"]*float-sm-right[^"]*"[^>]*>(.*?)</span>',
    re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True)
class Repo:
    rank: int
    full_name: str
    url: str
    description: str
    language: str
    stars: int
    forks: int
    stars_today: int


def clean_text(value: str) -> str:
    """Turn a small HTML fragment into clean plain text."""
    text = TAG_RE.sub(" ", value or "")
    text = html.unescape(text)
    return SPACE_RE.sub(" ", text).strip()


def parse_count(value: str) -> int:
    """Parse values such as '10,449', '1.2k', or '620 stars today'."""
    text = clean_text(value).lower().replace(",", "")
    if "k" in text:
        match = re.search(r"(\d+(?:\.\d+)?)\s*k", text)
        if match:
            return int(float(match.group(1)) * 1000)
    match = re.search(r"\d+", text)
    return int(match.group(0)) if match else 0


def parse_repositories(page_html: str) -> list[Repo]:
    articles = ARTICLE_RE.findall(page_html)
    if not articles:
        raise ValueError("No GitHub Trending repositories were found in the HTML response.")

    repos: list[Repo] = []
    for index, article in enumerate(articles, start=1):
        name_match = NAME_RE.search(article)
        if not name_match:
            continue

        href = html.unescape(name_match.group(1)).strip()
        full_name = href.strip("/")
        if "/" not in full_name:
            continue

        description_match = DESCRIPTION_RE.search(article)
        language_match = LANGUAGE_RE.search(article)
        stars_match = STARS_RE.search(article)
        forks_match = FORKS_RE.search(article)
        today_match = TODAY_RE.search(article)

        description = clean_text(description_match.group(1)) if description_match else ""
        language = clean_text(language_match.group(1)) if language_match else "Unknown"
        stars = parse_count(stars_match.group(1)) if stars_match else 0
        forks = parse_count(forks_match.group(1)) if forks_match else 0
        stars_today = parse_count(today_match.group(1)) if today_match else 0

        repos.append(
            Repo(
                rank=index,
                full_name=full_name,
                url=href if href.startswith("http") else f"https://github.com{href}",
                description=description,
                language=language,
                stars=stars,
                forks=forks,
                stars_today=stars_today,
            )
        )

    if not repos:
        raise ValueError("GitHub Trending HTML was returned, but no repository records could be parsed.")
    return repos


def fetch_html(url: str, attempts: int = 3) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; github-trending-daily/1.0)",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
    }
    last_error: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            request = Request(url, headers=headers)
            with urlopen(request, timeout=30) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < attempts:
                time.sleep(attempt * 2)

    raise RuntimeError(f"Unable to fetch {url} after {attempts} attempts: {last_error}")


def escape_markdown_cell(value: str) -> str:
    value = value.replace("\\", "\\\\").replace("|", "\\|")
    return SPACE_RE.sub(" ", value).strip()


def heat_label(stars_today: int) -> str:
    if stars_today >= 1000:
        return "🔥 今日爆发"
    if stars_today >= 500:
        return "📈 今日高增"
    if stars_today >= 100:
        return "👀 今日活跃"
    return "🧰 稳健热门"


def build_report(repos: list[Repo], now: dt.datetime) -> str:
    now = now.astimezone(SHANGHAI)
    date_text = now.strftime("%Y-%m-%d")
    time_text = now.strftime("%Y-%m-%d %H:%M")
    weekday = WEEKDAYS[now.weekday()]

    top_gainers = sorted(repos, key=lambda item: item.stars_today, reverse=True)[:3]
    top_gainers_text = "、".join(
        f"[{item.full_name}]({item.url})（+{item.stars_today:,}）" for item in top_gainers
    )

    language_counts = Counter(item.language for item in repos)
    language_text = "、".join(
        f"{language} ×{count}" for language, count in language_counts.most_common()
    )
    fast_growing = sum(1 for item in repos if item.stars_today >= 500)

    lines: list[str] = [
        f"# GitHub 每日热门项目 · {date_text}（周{weekday}）",
        "",
        f"> 抓取时间：{time_text}（Asia/Shanghai）  ",
        "> 数据来源：[GitHub Trending · Today](https://github.com/trending?since=daily)  ",
        "> `今日 +Star` 是 GitHub 页面显示的当日新增 Star，不是项目总 Star；排名为页面当前顺序，数字会继续变化。",
        "",
        "## 今日速览",
        "",
        f"- **今日新增最多**：{top_gainers_text}",
        f"- **语言分布**：{language_text}",
        f"- **热度概况**：共收录 {len(repos)} 个项目，其中 {fast_growing} 个项目今日新增至少 500 Star。",
        "",
        "## 完整榜单",
        "",
        "| # | 项目 | 语言 | 今日 +Star | 总 Star | 热度标签 | 项目简介 |",
        "|---:|---|---|---:|---:|---|---|",
    ]

    for item in repos:
        description = escape_markdown_cell(item.description) or "（仓库未填写简介，点击项目链接查看 README）"
        lines.append(
            "| {rank} | [{name}]({url}) | {language} | +{today:,} | {total:,} | {heat} | {description} |".format(
                rank=item.rank,
                name=item.full_name,
                url=item.url,
                language=escape_markdown_cell(item.language),
                today=item.stars_today,
                total=item.stars,
                heat=heat_label(item.stars_today),
                description=description,
            )
        )

    lines.extend(
        [
            "",
            "## 怎么读这份榜单",
            "",
            "- **今日爆发**：当天新增 Star 很高，适合优先打开项目主页看 README、Demo 和 Issue。",
            "- **今日高增 / 活跃**：有明确上升势头，可以结合自己的技术栈筛选。",
            "- **稳健热门**：当日增量不高但总 Star 高，通常是成熟工具；不要把它们误认为当天刚发布的新项目。",
            "",
            "---",
            "",
            "由 GitHub Actions 自动抓取并生成。若当天页面获取失败，工作流会报错，不会编造数据。",
            "",
        ]
    )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="report.md", help="Path to write the Markdown report")
    parser.add_argument("--input", help="Optional local HTML file, useful for testing without network")
    parser.add_argument("--url", default=TRENDING_URL, help="GitHub Trending URL")
    parser.add_argument("--now", help="Optional ISO timestamp override for reproducible tests")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.input:
            page_html = Path(args.input).read_text(encoding="utf-8")
        else:
            page_html = fetch_html(args.url)

        repos = parse_repositories(page_html)
        now = dt.datetime.fromisoformat(args.now) if args.now else dt.datetime.now(tz=SHANGHAI)
        if now.tzinfo is None:
            now = now.replace(tzinfo=SHANGHAI)

        report = build_report(repos, now)
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")

        print(f"Wrote {len(repos)} repositories to {output_path}")
        for item in sorted(repos, key=lambda r: r.stars_today, reverse=True)[:3]:
            print(f"Top gainer: {item.full_name} (+{item.stars_today:,} stars today)")
        return 0
    except Exception as exc:  # noqa: BLE001 - workflow needs a clear non-zero failure
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
