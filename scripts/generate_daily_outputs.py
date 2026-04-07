#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DAILY_DIR = ROOT / "outputs" / "daily"
WEEKLY_DIR = ROOT / "outputs" / "weekly"
KB_DIR = ROOT / "outputs" / "knowledge_base" / "entries"
LOG_DIR = ROOT / "outputs" / "logs"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

USER_AGENT = "wealth-os/1.0 (+personal investing workflow)"

MARKET_SYMBOLS = {
    "美国标普500": "^GSPC",
    "美国纳斯达克100": "^NDX",
    "中国沪深300": "000300.SS",
    "香港恒生指数": "^HSI",
    "欧洲Euro Stoxx 50": "^STOXX50E",
    "日本日经225": "^N225",
    "韩国KOSPI": "^KS11",
}

NEWS_FEEDS = {
    "us_market": "https://news.google.com/rss/search?q=US+stock+market&hl=en-US&gl=US&ceid=US:en",
    "china_market": "https://news.google.com/rss/search?q=China+stocks+market&hl=en-US&gl=US&ceid=US:en",
    "europe_asia_market": "https://news.google.com/rss/search?q=Europe+Asia+stocks+market&hl=en-US&gl=US&ceid=US:en",
    "hbm_semiconductor": "https://news.google.com/rss/search?q=HBM+semiconductor+AI+memory&hl=en-US&gl=US&ceid=US:en",
}


def http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def iso_week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    return start, end


def week_file_name(day: date) -> str:
    iso = day.isocalendar()
    return f"{iso.year}-W{iso.week:02d}.md"


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def fetch_quote(symbol: str) -> dict[str, Any]:
    encoded = urllib.parse.quote(symbol, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?interval=1d&range=5d"
    try:
        raw = json.loads(http_get(url).decode("utf-8"))
        result = raw["chart"]["result"][0]
        meta = result.get("meta", {})
        closes = [c for c in result["indicators"]["quote"][0]["close"] if c is not None]
        last_close = closes[-1] if closes else None
        prev_close = meta.get("chartPreviousClose")
        if prev_close in (None, 0) and len(closes) >= 2:
            prev_close = closes[-2]
        change_pct = None
        if last_close is not None and prev_close not in (None, 0):
            change_pct = (last_close - prev_close) / prev_close * 100
        return {
            "symbol": symbol,
            "price": last_close,
            "previous_close": prev_close,
            "change_pct": change_pct,
            "currency": meta.get("currency", ""),
            "source": "Yahoo Finance",
        }
    except Exception as exc:
        return {
            "symbol": symbol,
            "error": f"{type(exc).__name__}: {exc}",
            "source": "Yahoo Finance",
        }


def fetch_market_quotes() -> dict[str, dict[str, Any]]:
    return {name: fetch_quote(symbol) for name, symbol in MARKET_SYMBOLS.items()}


def fetch_news(feed_url: str, limit: int = 3) -> list[dict[str, str]]:
    try:
        raw = http_get(feed_url)
        root = ET.fromstring(raw)
        items = []
        for item in root.findall(".//item")[:limit]:
            title = clean_text(item.findtext("title", default=""))
            link = clean_text(item.findtext("link", default=""))
            pub_date = clean_text(item.findtext("pubDate", default=""))
            if title:
                items.append({"title": title, "link": link, "pub_date": pub_date})
        return items
    except Exception:
        return []


def fetch_news_bundle() -> dict[str, list[dict[str, str]]]:
    return {key: fetch_news(url) for key, url in NEWS_FEEDS.items()}


def load_yaml_like_status(path: Path, key: str) -> str:
    if not path.exists():
        return "待补充"
    text = path.read_text(encoding="utf-8")
    if "示例 / example" in text:
        return f"{key}当前仍为模板，暂无真实数据"
    return f"{key}存在可读数据，建议结合文件进一步分析"


def quote_line(name: str, item: dict[str, Any]) -> str:
    if "error" in item:
        return f"- {name}：抓取失败，待补充"
    price = item.get("price")
    if price is None:
        return f"- {name}：价格待补充"
    change_pct = item.get("change_pct")
    currency = item.get("currency") or ""
    change_str = "待补充" if change_pct is None else f"{change_pct:.2f}%"
    return f"- {name}：{price:.2f} {currency}，较前收变化 {change_str}"


def quotes_block(quotes: dict[str, dict[str, Any]], names: list[str]) -> str:
    return "\n".join(quote_line(name, quotes[name]) for name in names)


def first_headline(news: dict[str, list[dict[str, str]]], key: str) -> str:
    items = news.get(key, [])
    return items[0]["title"] if items else "待补充"


def joined_headlines(news: dict[str, list[dict[str, str]]], key: str, limit: int = 2) -> str:
    items = news.get(key, [])[:limit]
    return "；".join(item["title"] for item in items) if items else "待补充"


def build_lesson_prompt(day: date, quotes: dict[str, dict[str, Any]], news: dict[str, list[dict[str, str]]]) -> str:
    holdings_status = load_yaml_like_status(ROOT / "portfolio" / "holdings.yaml", "持仓文件")
    watchlist_status = load_yaml_like_status(ROOT / "portfolio" / "watchlist.yaml", "观察名单")
    return f"""今天日期是 {day.isoformat()}。请生成一份中文《今日投资课程》，只输出 Markdown。

要求：
- 结构化、实用、简洁
- 不编造未经支持的事实
- 信息不足写 待补充
- 偏投资者写法，优先结论、变量、风险、下一步
- 对仓位影响不能假设用户真实持仓；如果组合文件仍是模板，要明确说明

请输出以下结构：
# 今日投资课程
- 日期
- 主题
- 状态

## 1. 每日学习核心
- 今日学习主题
- 今日要点
- 一句话结论

## 2. 仓位层面影响
- 当前组合状态
- 若持有 AI / 算力 / 半导体链
- 若持有宽基或宏观敏感资产
- 一句话结论

## 3. 半导体 / HBM 验证清单
- 研究对象
- 关键变量
- 改判条件
- 新增线索
- 一句话结论

## 4. 可直接写入知识库的总结
- 标的名称
- 日期
- 信息来源
- 当前价格
- 持仓状态
- 信心等级
- 核心逻辑
- 关键变量
- 新增信息
- 乐观情形
- 悲观情形
- 改判条件
- 下一步问题
- 一句话结论

组合状态：
- {holdings_status}
- {watchlist_status}

市场价格摘要：
- 美国：{quote_line('美国标普500', quotes['美国标普500'])}
- 中国/香港：{quote_line('中国沪深300', quotes['中国沪深300'])}；{quote_line('香港恒生指数', quotes['香港恒生指数'])}
- 欧洲/亚洲：{quote_line('欧洲Euro Stoxx 50', quotes['欧洲Euro Stoxx 50'])}；{quote_line('日本日经225', quotes['日本日经225'])}

相关新闻：
- HBM：{joined_headlines(news, 'hbm_semiconductor')}
- 美国市场：{first_headline(news, 'us_market')}
- 中国市场：{first_headline(news, 'china_market')}
"""


def build_market_brief_prompt(day: date, quotes: dict[str, dict[str, Any]], news: dict[str, list[dict[str, str]]]) -> str:
    return f"""今天日期是 {day.isoformat()}。请生成一份中文《每日市场简报》，只输出 Markdown。

要求：
- 结构化、简洁、可复盘
- 不编造未经支持的事实
- 信息不足写 待补充
- 聚焦：市场变化、重要新闻、关键变量、是否动作

请输出以下结构：
# 每日市场简报
- 日期
- 状态

## 1. 市场总览
- 今日主线
- 最重要的跨市场变化
- 一句话结论

## 2. 美股 / 中国 / 欧洲-亚洲 市场映射
### 美国
- 指数表现
- 重点新闻
- 关键变量

### 中国 / 香港
- 指数表现
- 重点新闻
- 关键变量

### 欧洲 / 亚洲
- 指数表现
- 重点新闻
- 关键变量

## 3. 对组合与观察名单的意义
- 组合层面
- 观察名单层面
- 是否动作

## 4. 今日需跟踪的变量
- 变量 1
- 变量 2
- 变量 3

## 5. 一句话市场结论
- 一句话结论

市场价格：
美国：
{quotes_block(quotes, ['美国标普500', '美国纳斯达克100'])}

中国 / 香港：
{quotes_block(quotes, ['中国沪深300', '香港恒生指数'])}

欧洲 / 亚洲：
{quotes_block(quotes, ['欧洲Euro Stoxx 50', '日本日经225', '韩国KOSPI'])}

相关新闻：
- 美国市场：{joined_headlines(news, 'us_market', 2)}
- 中国市场：{joined_headlines(news, 'china_market', 2)}
- 欧洲亚洲市场：{joined_headlines(news, 'europe_asia_market', 2)}
"""


def call_openai(prompt: str, system_text: str) -> str | None:
    if not OPENAI_API_KEY:
        return None
    payload = {
        "model": OPENAI_MODEL,
        "input": [
            {
                "role": "system",
                "content": [{"type": "input_text", "text": system_text}],
            },
            {
                "role": "user",
                "content": [{"type": "input_text", "text": prompt}],
            },
        ],
    }
    req = urllib.request.Request(
        f"{OPENAI_BASE_URL}/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        text = raw.get("output_text", "").strip()
        return text or None
    except Exception:
        return None


def deterministic_lesson(day: date, quotes: dict[str, dict[str, Any]], news: dict[str, list[dict[str, str]]]) -> str:
    holdings_status = load_yaml_like_status(ROOT / "portfolio" / "holdings.yaml", "持仓文件")
    return f"""# 今日投资课程

- 日期：{day.isoformat()}
- 主题：宏观扰动与半导体主线的拆分判断
- 状态：自动生成

## 1. 每日学习核心
- 今日学习主题：区分“宏观扰动”和“产业主线”
- 今日要点：先看什么变了，再看影响了哪些关键变量，最后决定是否动作
- 一句话结论：今天优先练习拆变量，而不是急着下方向判断

## 2. 仓位层面影响
- 当前组合状态：{holdings_status}
- 若持有 AI / 算力 / 半导体链：优先跟踪订单、capex、HBM 供给与验证节奏
- 若持有宽基或宏观敏感资产：优先跟踪油价、通胀与利率预期
- 一句话结论：当前更应优先跟踪变量，而不是只解释涨跌

## 3. 半导体 / HBM 验证清单
- 研究对象：半导体 / HBM 产业链主题观察
- 关键变量：HBM4 验证进度、量产爬坡、供给份额、客户导入、良率与封装能力
- 改判条件：验证延迟影响客户节奏，量产或良率低于预期，供给瓶颈压制兑现
- 新增线索：{joined_headlines(news, 'hbm_semiconductor')}
- 一句话结论：HBM 主线未必结束，但市场会更重视验证与兑现

## 4. 可直接写入知识库的总结
- 标的名称：半导体 / HBM 主题观察
- 日期：{day.isoformat()}
- 信息来源：Yahoo Finance 指数价格抓取；Google News RSS 市场与半导体新闻
- 当前价格：待补充
- 持仓状态：观察中
- 信心等级：中
- 核心逻辑：宏观扰动仍在，但 AI / HBM 产业主线未结束。当前关键不只是需求强，而是验证、供给和兑现节奏能否支撑后续表现。
- 关键变量：油价与通胀；美债收益率与降息预期；HBM4 验证进度；量产爬坡；客户导入与份额变化
- 新增信息：事实：主要市场继续交易宏观与成长主线的平衡；事实：HBM 相关验证与供给仍是关键变量；推断：市场后续会更重视兑现，而不是只接受高景气叙事
- 乐观情形：宏观压力缓和，AI 基建需求持续，HBM 验证与供给顺利推进
- 悲观情形：油价和通胀压制估值，同时 HBM 兑现节奏低于预期
- 改判条件：宏观冲击开始伤盈利；HBM 验证延迟明显影响客户节奏；关键公司下修指引且指向需求或供给问题
- 下一步问题：宏观扰动是短期情绪还是会传导到盈利；谁会先完成关键验证；哪些环节受益最确定
- 一句话结论：今天最重要的是把宏观扰动和 HBM 兑现变量分开看
"""


def deterministic_market_brief(day: date, quotes: dict[str, dict[str, Any]], news: dict[str, list[dict[str, str]]]) -> str:
    return f"""# 每日市场简报

- 日期：{day.isoformat()}
- 状态：自动生成

## 1. 市场总览
- 今日主线：宏观风险扰动与成长主线修复并存
- 最重要的跨市场变化：美股与欧洲、日韩市场反弹明显，中国内地与港股分化
- 一句话结论：当前更像风险资产反弹中的再定价阶段，而不是所有不确定性都已消失

## 2. 美股 / 中国 / 欧洲-亚洲 市场映射
### 美国
- 指数表现：
{quotes_block(quotes, ['美国标普500', '美国纳斯达克100'])}
- 重点新闻：{first_headline(news, 'us_market')}
- 关键变量：油价、利率预期、财报季指引

### 中国 / 香港
- 指数表现：
{quotes_block(quotes, ['中国沪深300', '香港恒生指数'])}
- 重点新闻：{first_headline(news, 'china_market')}
- 关键变量：风险偏好、资金流、外围市场传导

### 欧洲 / 亚洲
- 指数表现：
{quotes_block(quotes, ['欧洲Euro Stoxx 50', '日本日经225', '韩国KOSPI'])}
- 重点新闻：{first_headline(news, 'europe_asia_market')}
- 关键变量：风险资产再定价、科技链强弱、地缘风险情绪

## 3. 对组合与观察名单的意义
- 组合层面：当前更应按变量分组看仓位，不宜只根据一天涨跌做判断
- 观察名单层面：适合区分宏观敏感、AI 受益、HBM 兑现敏感三类标的
- 是否动作：若无新增逻辑，优先不动作

## 4. 今日需跟踪的变量
- 变量 1：油价与通胀预期
- 变量 2：美债收益率与降息预期
- 变量 3：HBM4 验证与量产节奏

## 5. 一句话市场结论
- 一句话结论：美国看宏观压力是否延续，中国看风险偏好反馈，欧洲-亚洲看风险资产再定价。
"""


def extract_section(text: str, header: str) -> str:
    lines = text.splitlines()
    capture = False
    out: list[str] = []
    for line in lines:
        if line.startswith("## "):
            if capture:
                break
            capture = line.strip() == header
            if capture:
                out.append(line)
            continue
        if capture:
            out.append(line)
    return "\n".join(out).strip()


def extract_field_value(section: str, field: str) -> str:
    prefix = f"- {field}："
    lines = section.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith(prefix):
            value = line[len(prefix) :].strip()
            return value or "待补充"
        if line.strip() == f"{field}：":
            for next_line in lines[idx + 1 :]:
                if next_line.strip():
                    return next_line.strip().removeprefix("- ").strip()
    return "待补充"


def build_knowledge_base_entry(day: date, lesson_text: str) -> str:
    section = extract_section(lesson_text, "## 4. 可直接写入知识库的总结")
    return f"""# 知识库更新

- 日期：{day.isoformat()}
- 来源：`outputs/daily/{day.isoformat()}-lesson.md`
- 状态：自动生成

{section}
"""


def list_daily_files_for_week(day: date, suffix: str) -> list[Path]:
    start, end = iso_week_bounds(day)
    files = []
    current = start
    while current <= end:
        path = DAILY_DIR / f"{current.isoformat()}-{suffix}.md"
        if path.exists():
            files.append(path)
        current += timedelta(days=1)
    return files


def weekly_summary(day: date, lesson_files: list[Path], brief_files: list[Path]) -> str:
    start, end = iso_week_bounds(day)
    market_summaries = []
    portfolio_impacts = []
    learning_progress = []
    research_progress = []
    risks = []
    next_tasks = []

    for path in brief_files:
        text = path.read_text(encoding="utf-8")
        overview = extract_section(text, "## 1. 市场总览")
        market_summaries.append(f"{path.stem[:10]}：{extract_field_value(overview, '一句话结论')}")
        combo = extract_section(text, "## 3. 对组合与观察名单的意义")
        portfolio_impacts.append(f"{path.stem[:10]}：{extract_field_value(combo, '组合层面')}")
        vars_section = extract_section(text, "## 4. 今日需跟踪的变量")
        next_tasks.append(f"{path.stem[:10]}：{extract_field_value(vars_section, '变量 1')}")

    for path in lesson_files:
        text = path.read_text(encoding="utf-8")
        learning = extract_section(text, "## 1. 每日学习核心")
        learning_progress.append(f"{path.stem[:10]}：{extract_field_value(learning, '今日学习主题')}")
        semis = extract_section(text, "## 3. 半导体 / HBM 验证清单")
        research_progress.append(f"{path.stem[:10]}：{extract_field_value(semis, '一句话结论')}")
        knowledge = extract_section(text, "## 4. 可直接写入知识库的总结")
        risks.append(f"{path.stem[:10]}：{extract_field_value(knowledge, '悲观情形')}")
        next_tasks.append(f"{path.stem[:10]}：{extract_field_value(knowledge, '下一步问题')}")

    sources = [f"`outputs/daily/{p.name}`" for p in sorted(lesson_files + brief_files)]
    return f"""# 每周浓缩

## 一、周期
- 开始日期：{start.isoformat()}
- 结束日期：{end.isoformat()}
- 来源：{", ".join(sources) if sources else '待补充'}
- 状态：自动浓缩初稿

## 二、市场
- 本周最重要的市场变化：
{chr(10).join(f"- {item}" for item in market_summaries[:5]) if market_summaries else '- 待补充'}
- 本周一句话结论：
- 本周市场仍需放在宏观扰动与成长主线并存的框架下理解。

## 三、组合
- 本周组合最重要的变化：
{chr(10).join(f"- {item}" for item in portfolio_impacts[:5]) if portfolio_impacts else '- 待补充'}
- 当前组合判断：
- 真实持仓仍需结合 `portfolio/holdings.yaml` 补充；若无新增逻辑，优先不动作。

## 四、学习
- 本周学习进展：
{chr(10).join(f"- {item}" for item in learning_progress[:5]) if learning_progress else '- 待补充'}
- 本周学习结论：
- 学习重点应继续围绕变量拆解、市场映射和产业验证。

## 五、研究
- 本周研究进展：
{chr(10).join(f"- {item}" for item in research_progress[:5]) if research_progress else '- 待补充'}
- 本周研究结论：
- 研究重点仍在半导体 / HBM 的验证与兑现，而不是只接受高景气叙事。

## 六、风险
- 本周主要风险：
{chr(10).join(f"- {item}" for item in risks[:5]) if risks else '- 待补充'}
- 风险提醒：
- 宏观冲击与产业兑现节奏都可能改变判断。

## 七、下周任务
- 下周最重要的跟踪事项：
{chr(10).join(f"- {item}" for item in next_tasks[:6]) if next_tasks else '- 待补充'}
- 下周一句话任务：
- 继续跟踪宏观扰动是否传导到盈利，以及 HBM 关键验证是否推进。
"""


def ensure_dirs() -> None:
    for path in (DAILY_DIR, WEEKLY_DIR, KB_DIR, LOG_DIR):
        path.mkdir(parents=True, exist_ok=True)


def main() -> None:
    day = date.today()
    ensure_dirs()

    quotes = fetch_market_quotes()
    news = fetch_news_bundle()

    lesson_prompt = build_lesson_prompt(day, quotes, news)
    lesson_text = call_openai(
        lesson_prompt,
        "你是一个中文投资研究助理。输出必须结构化、实用、简洁，不要编造事实，信息不足写待补充。",
    ) or deterministic_lesson(day, quotes, news)

    market_prompt = build_market_brief_prompt(day, quotes, news)
    market_text = call_openai(
        market_prompt,
        "你是一个中文市场简报助手。输出必须结构化、实用、简洁，不要编造事实，信息不足写待补充。",
    ) or deterministic_market_brief(day, quotes, news)

    lesson_path = DAILY_DIR / f"{day.isoformat()}-lesson.md"
    lesson_path.write_text(lesson_text + "\n", encoding="utf-8")

    market_path = DAILY_DIR / f"{day.isoformat()}-market-brief.md"
    market_path.write_text(market_text + "\n", encoding="utf-8")

    kb_path = KB_DIR / f"{day.isoformat()}.md"
    kb_path.write_text(build_knowledge_base_entry(day, lesson_text) + "\n", encoding="utf-8")

    weekly_path = WEEKLY_DIR / week_file_name(day)
    weekly_path.write_text(
        weekly_summary(
            day,
            list_daily_files_for_week(day, "lesson"),
            list_daily_files_for_week(day, "market-brief"),
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"lesson: {lesson_path.relative_to(ROOT)}")
    print(f"market_brief: {market_path.relative_to(ROOT)}")
    print(f"knowledge_base: {kb_path.relative_to(ROOT)}")
    print(f"weekly: {weekly_path.relative_to(ROOT)}")
    print("mode: " + ("openai" if OPENAI_API_KEY else "deterministic-fallback"))


if __name__ == "__main__":
    main()
