import io
import math
import numbers
import re
import time
from datetime import datetime, timezone
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.agents.technical_analysis_agent import make_json_safe
from app.agents.supervisor_agent import (
    supervisor_graph,
    GRAPH_RECURSION_LIMIT,
    DEFAULT_MAX_ATTEMPTS,
)

router = APIRouter(
    prefix="/report",
    tags=["Research Report"]
)

# ---------------------------------------------------------
# CONTENT TYPES
# Every number or statement in the report is tagged as one of these,
# so a reader can tell data from computation from interpretation.
# ---------------------------------------------------------

FACT = "fact"
CALC = "calculated"
AI = "ai"

KIND_LABELS = {
    FACT: "FACT",
    CALC: "CALCULATED",
    AI: "AI INTERPRETATION",
}

LEGEND = [
    {
        "kind": FACT,
        "label": KIND_LABELS[FACT],
        "meaning": (
            "Data taken as retrieved from a named source, such as Yahoo "
            "Finance prices and news or the project's financial dataset."
        ),
    },
    {
        "kind": CALC,
        "label": KIND_LABELS[CALC],
        "meaning": (
            "Metrics computed by code from that data with fixed formulas, "
            "such as indicators, volatility, drawdown and risk scores."
        ),
    },
    {
        "kind": AI,
        "label": KIND_LABELS[AI],
        "meaning": (
            "Output of a machine-learning model, a keyword-based text "
            "classifier or a pre-written template. These are interpretations, "
            "not facts, and they can be wrong. No large language model is "
            "used in this version."
        ),
    },
]

SRC_YAHOO = "Yahoo Finance"
SRC_DATASET = "Project financial dataset"
SRC_PRICE_CALC = "Calculated from Yahoo Finance prices"

# Risk items that depend on the machine-learning prediction
ML_RISK_NAMES = {"Profit decline expected", "Uncertain profit outlook"}


# ---------------------------------------------------------
# SMALL HELPERS
# ---------------------------------------------------------

def _fmt(value, digits=2, suffix="", empty="Not available"):
    if value is None:
        return empty

    if isinstance(value, bool):
        return "Yes" if value else "No"

    if isinstance(value, numbers.Real):
        if not math.isfinite(value):
            return empty

        return f"{value:,.{digits}f}{suffix}"

    return str(value)


def _year(value):
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return "Not available"


def _fmt_dt(value):
    """ISO timestamp or date -> readable text in UTC."""
    if not value:
        return None

    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)

        if parsed.tzinfo is None:
            return parsed.strftime("%d %b %Y")

        return parsed.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return str(value)


def _row(label, value, kind, source="", as_of=None):
    return {
        "label": label,
        "value": value,
        "kind": kind,
        "source": source,
        "as_of": as_of,
    }


# Block constructors. Every section is a list of these simple blocks, so the
# JSON view, the Markdown export and the PDF export all render the same data.

def metrics(rows):
    return {"type": "metrics", "rows": rows}


def text(content, kind=None):
    return {"type": "text", "kind": kind, "text": content}


def bullets(items, kind=None, title=None):
    return {"type": "list", "kind": kind, "title": title, "items": items}


def notice(content, level="warning"):
    return {"type": "notice", "level": level, "text": content}


def table(title, columns, rows):
    return {"type": "table", "title": title, "columns": columns, "rows": rows}


def section(section_id, title, status, blocks):
    return {"id": section_id, "title": title, "status": status,
            "blocks": blocks}


def unavailable_section(section_id, title, task, requested=True):
    if not requested:
        return section(section_id, title, "not_requested", [
            notice("This analysis was not part of the request.", "info")
        ])

    reason = (task or {}).get("reason") or "No output was produced."

    return section(section_id, title, "unavailable", [
        notice(f"Unavailable: {reason}", "warning")
    ])


# ---------------------------------------------------------
# SECTION BUILDERS
# ---------------------------------------------------------

def build_overview(understanding, fundamental, technical, news, risk):
    sector = (risk or {}).get("sector") or {}

    yahoo_ticker = (
        (technical or {}).get("ticker")
        or (risk or {}).get("ticker")
        or (news or {}).get("ticker")
        or understanding["ticker"]
    )

    company = (
        (fundamental or {}).get("company")
        or (risk or {}).get("company")
        or understanding.get("company_hint")
    )

    rows = [
        _row("Company", company or "Not available", FACT,
             SRC_DATASET if (fundamental or (risk or {}).get("company"))
             else "Request"),
        _row("Ticker", yahoo_ticker, FACT, SRC_YAHOO),
        _row("Exchange", understanding["market"], FACT, "Request"),
        _row("Sector", sector.get("sector") or "Not available", FACT,
             SRC_YAHOO),
        _row("Industry", sector.get("industry") or "Not available", FACT,
             SRC_YAHOO),
    ]

    if technical and technical.get("latest_price") is not None:
        chart = technical.get("chart_data") or [{}]

        rows.append(_row(
            "Latest closing price", _fmt(technical["latest_price"]), FACT,
            SRC_YAHOO, _fmt_dt(chart[-1].get("date"))
        ))
    elif risk and risk.get("latest_price") is not None:
        rows.append(_row(
            "Latest closing price", _fmt(risk["latest_price"]), FACT,
            SRC_YAHOO, _fmt_dt(risk.get("generated_at"))
        ))

    if sector.get("beta") is not None:
        rows.append(_row("Beta (market sensitivity)", _fmt(sector["beta"]),
                         FACT, SRC_YAHOO))

    return section("overview", "Company Overview", "completed",
                   [metrics(rows)])


def build_fundamental(fundamental):
    source = SRC_DATASET
    year = _year(fundamental["financial_year"])

    rows = [
        _row("Latest financial year in dataset", year, FACT, source),
    ]

    for key, value in (fundamental.get("financial_metrics") or {}).items():
        rows.append(_row(
            key.replace("_", " "),
            _fmt(value) if value is not None else "Not available",
            FACT, source, f"FY {year}"
        ))

    rows.extend([
        _row("Predicted outcome", fundamental.get("prediction") or "N/A", AI,
             f"{fundamental['model_name']} model"),
        _row("Probability of profit decline",
             _fmt(fundamental["decline_probability"], 1, "%"), AI,
             f"{fundamental['model_name']} model"),
        _row("Probability of no decline",
             _fmt(fundamental["no_decline_probability"], 1, "%"), AI,
             f"{fundamental['model_name']} model"),
    ])

    blocks = [
        metrics(rows),
        text(
            f"Financial figures are shown as recorded in the dataset "
            f"(units are those of the dataset). The prediction comes from a "
            f"{fundamental['model_name']} model trained on historical annual "
            f"financial data. It estimates the chance that next year's net "
            f"profit falls, and it is an interpretation, not a fact.",
            AI,
        ),
    ]

    missing = [
        k for k, v in (fundamental.get("financial_metrics") or {}).items()
        if v is None
    ]

    if missing:
        blocks.append(notice(
            "These metrics were missing in the dataset: "
            + ", ".join(missing) + ".", "warning"
        ))

    return section("fundamental", "Fundamental Analysis", "completed", blocks)


def build_technical(technical):
    ind = technical["indicators"]
    chart = technical.get("chart_data") or [{}]
    as_of = _fmt_dt(chart[-1].get("date"))

    volatility = technical.get("historical_volatility") or {}

    rows = [
        _row("Latest closing price", _fmt(technical["latest_price"]), FACT,
             SRC_YAHOO, as_of),
    ]

    for label, key in [
        ("SMA 20", "sma_20"), ("SMA 50", "sma_50"),
        ("EMA 20", "ema_20"), ("EMA 50", "ema_50"),
        ("RSI (14)", "rsi"), ("MACD", "macd"),
        ("MACD signal line", "macd_signal"),
        ("MACD histogram", "macd_histogram"),
    ]:
        rows.append(_row(label, _fmt(ind.get(key)), CALC,
                         SRC_PRICE_CALC, as_of))

    rows.extend([
        _row("RSI status", ind.get("rsi_status") or "N/A", CALC,
             "Rule on RSI value", as_of),
        _row("MACD status", ind.get("macd_status") or "N/A", CALC,
             "Rule on MACD values", as_of),
        _row("MACD crossover", ind.get("macd_crossover") or "None", CALC,
             "Rule on MACD values", as_of),
        _row("Price trend", technical.get("trend") or "N/A", CALC,
             "Rule on SMA 20 and SMA 50", as_of),
        _row("Current SMA signal", technical.get("current_signal") or "N/A",
             CALC, "Rule on SMA crossover", as_of),
        _row("Annualized historical volatility",
             f"{_fmt(volatility.get('value'))}% "
             f"({volatility.get('level', 'N/A')})",
             CALC, SRC_PRICE_CALC, as_of),
    ])

    crossover = technical.get("last_crossover")

    rows.append(_row(
        "Latest SMA crossover",
        f"{crossover['signal']} on {_fmt_dt(crossover['date'])}"
        if crossover else "None in the period",
        CALC, SRC_PRICE_CALC
    ))

    blocks = [metrics(rows)]

    detected = [
        f"{c['name']}: {c['explanation']}"
        for c in (technical.get("technical_conditions") or [])
        if c.get("detected")
    ]

    if detected:
        blocks.append(bullets(detected, CALC,
                              "Technical conditions detected"))
    else:
        blocks.append(text(
            "None of the predefined technical conditions were detected "
            "in the latest sessions.", CALC
        ))

    if technical.get("analysis"):
        blocks.append(text(technical["analysis"], AI))

    return section("technical", "Technical Analysis", "completed", blocks)


def build_news(news):
    overall = news["overall"]
    retrieved = _fmt_dt(news.get("retrieved_at"))

    rows = [
        _row("Articles retrieved", str(overall["article_count"]), FACT,
             SRC_YAHOO, retrieved),
        _row("Official company announcements found",
             str(len(news["official_announcements"])), FACT, SRC_YAHOO,
             retrieved),
        _row("Overall sentiment", overall["sentiment"], AI,
             "Keyword-based classifier"),
        _row("Positive articles", str(overall["positive"]), AI,
             "Keyword-based classifier"),
        _row("Negative articles", str(overall["negative"]), AI,
             "Keyword-based classifier"),
        _row("Neutral articles", str(overall["neutral"]), AI,
             "Keyword-based classifier"),
    ]

    articles = [
        {
            "title": a["title"],
            "source": a["source"],
            "url": a["url"],
            "published_at": _fmt_dt(a["published_at"]),
            "official": a["is_official"],
            "sentiment": a["sentiment"],
            "event": a["primary_event"],
            "uncertain": a["uncertain"],
        }
        for a in news["articles"][:12]
    ]

    blocks = [
        metrics(rows),
        {"type": "news", "items": articles},
    ]

    key_events = [
        f"{a['primary_event']}: {a['title']} - {a['why_it_matters']}"
        for a in news["key_events"][:5] if a["why_it_matters"]
    ]

    if key_events:
        blocks.append(bullets(key_events, AI,
                              "Key corporate events and why they may matter"))

    if not news["official_announcements"]:
        blocks.append(notice(
            "No official company press releases were available, so this "
            "section relies mostly on third-party reporting.", "info"
        ))

    return section("news", "News and Sentiment Summary", "completed", blocks)


def build_risk(risk):
    vol = risk["volatility"]
    dd = risk["drawdown"]
    rating = risk["risk_rating"]
    reliability = risk["reliability"]
    generated = _fmt_dt(risk.get("generated_at"))
    src = f"Calculated from Yahoo Finance prices ({risk['period']})"

    rows = [
        _row("Overall risk rating",
             f"{rating['level']} ({rating['score']}/100)", CALC,
             "Weighted score of volatility, drawdown, risks and conflicts",
             generated),
        _row("Reliability of this assessment",
             f"{reliability['level']} ({reliability['score']}/100)", CALC,
             "Score reduced for missing, outdated or conflicting data",
             generated),
        _row("Annualized volatility",
             f"{_fmt(vol['annualized_volatility'])}% ({vol['level']})",
             CALC, src),
        _row("Current 30-day volatility",
             f"{_fmt(vol['current_30d_volatility'])}% "
             f"(trend: {vol['trend']})", CALC, src),
        _row("1-day Value at Risk (95%)",
             f"{_fmt(vol['value_at_risk_95'])}%", CALC, src),
        _row("Worst single day",
             f"{_fmt(vol['worst_day_return'])}% on "
             f"{_fmt_dt(vol['worst_day_date'])}", CALC, src),
        _row("Maximum drawdown", f"{_fmt(dd['max_drawdown'])}%", CALC, src),
        _row("Drawdown peak to trough",
             f"{_fmt_dt(dd['peak_date'])} to {_fmt_dt(dd['trough_date'])}",
             CALC, src),
        _row("Drawdown recovery",
             _fmt_dt(dd["recovery_date"]) if dd["recovered"]
             else "Not yet recovered", CALC, src),
        _row("Current drawdown", f"{_fmt(dd['current_drawdown'])}%", CALC,
             src),
    ]

    blocks = [metrics(rows)]

    def risk_rows(items, default_kind):
        return [
            [
                item["severity"],
                item["name"],
                item["detail"],
                KIND_LABELS[
                    AI if (item["name"] in ML_RISK_NAMES
                           or default_kind == AI) else CALC
                ],
                item["source"],
            ]
            for item in items
        ]

    issue_rows = (
        risk_rows(risk["market_risks"], CALC)
        + risk_rows(risk["financial_risks"], CALC)
        + risk_rows(risk["news_risks"], AI)
    )

    if issue_rows:
        blocks.append(table(
            "Identified risks",
            ["Severity", "Risk", "Detail", "Type", "Source"],
            issue_rows,
        ))
    else:
        blocks.append(text(
            "No significant risks were flagged from the available data.",
            CALC
        ))

    sector = risk["sector"]

    if sector.get("market_sensitivity"):
        blocks.append(text(sector["market_sensitivity"], CALC))

    if sector.get("general_risks"):
        blocks.append(bullets(
            sector["general_risks"], AI,
            f"General risk themes for the {sector.get('sector')} sector "
            "(not computed from this company's data)"
        ))

    scenario_rows = [
        [
            s["name"],
            f"{_fmt(s['price_low'])} to {_fmt(s['price_high'])}"
            if s["price_low"] != s["price_high"] else _fmt(s["price_low"]),
            f"{_fmt(s['move_percent'])}%",
            "; ".join(s["drivers"]),
        ]
        for s in risk["scenarios"]
    ]

    blocks.append(table(
        "Alternative scenarios for the next ~3 months "
        "(price ranges calculated from historical volatility; "
        "drivers are AI interpretation)",
        ["Scenario", "Price range", "Move", "What would drive it"],
        scenario_rows,
    ))

    blocks.append(notice(
        "Scenario ranges assume normally distributed returns and no "
        "price drift. They are illustrations, not forecasts.", "info"
    ))

    return section("risk", "Risk Assessment", "completed", blocks)


def build_conflicts(state, tasks):
    signals = state.get("signals") or {}
    conflicts = state.get("conflicts") or []

    names = {
        "technical": ("Technical analysis", CALC),
        "fundamental": ("Fundamental analysis", AI),
        "news": ("News sentiment", AI),
    }

    blocks = [metrics([
        _row("Agreement between agents", state.get("agreement") or "N/A",
             CALC, "Comparison of the agent signals"),
    ])]

    if signals:
        blocks.append(table(
            "Signal from each analysis",
            ["Analysis", "Signal", "Basis", "Type"],
            [
                [names[key][0], value["signal"], value["reason"],
                 KIND_LABELS[names[key][1]]]
                for key, value in signals.items()
            ],
        ))

    if conflicts:
        blocks.append({
            "type": "conflicts",
            "items": [
                {
                    "agents": c["agents"],
                    "severity": c["severity"],
                    "message": c["message"],
                    "details": c["details"],
                    "context": c.get("context", ""),
                    "resolution": c.get("resolution", ""),
                }
                for c in conflicts
            ],
        })
    else:
        blocks.append(text(
            "No conflicts were detected between the available analyses.",
            CALC
        ))

    return section("conflicts", "Conflicting Findings", "completed", blocks)


def build_sources(tasks, technical, news, fundamental, risk, yahoo_ticker,
                  generated_at):
    rows = []

    quote_url = (
        f"https://finance.yahoo.com/quote/{yahoo_ticker}"
        if yahoo_ticker else ""
    )

    if technical:
        chart = technical.get("chart_data") or [{}]

        rows.append([
            "Price history and indicators", SRC_YAHOO, quote_url,
            f"Prices up to {_fmt_dt(chart[-1].get('date'))}",
        ])

    if news:
        rows.append([
            f"News ({news['overall']['article_count']} articles)",
            SRC_YAHOO, quote_url, f"Retrieved {_fmt_dt(news.get('retrieved_at'))}",
        ])

    if fundamental:
        rows.append([
            "Annual financial data and profit-decline model",
            f"{SRC_DATASET} ({fundamental['model_name']})", "",
            f"Financial year {_year(fundamental['financial_year'])}",
        ])

    if risk:
        rows.append([
            "Risk metrics and scenarios",
            "Calculated by the Risk Analysis Agent", "",
            f"Generated {_fmt_dt(risk.get('generated_at'))}",
        ])

    rows.append(["This report", "Research Report module", "",
                 f"Generated {_fmt_dt(generated_at)}"])

    blocks = [table(
        "Data sources and timestamps",
        ["Content", "Source", "Link", "Timestamp"],
        rows,
    )]

    article_rows = []

    if news:
        for index, article in enumerate(news["articles"][:12], start=1):
            if article.get("url"):
                article_rows.append([
                    str(index), article["title"], article["source"],
                    article["url"],
                    _fmt_dt(article["published_at"]) or "Date unavailable",
                ])

    if article_rows:
        blocks.append(table(
            "News source links",
            ["#", "Headline", "Publisher", "Link", "Published"],
            article_rows,
        ))

    return section("sources", "Sources and Timestamps", "completed", blocks)


def build_limitations(tasks, risk, understanding):
    blocks = []

    unavailable = [
        f"{t['label']}: {t['reason']}"
        for t in tasks.values() if t["status"] == "unavailable"
    ]

    if unavailable:
        blocks.append(bullets(unavailable, None,
                              "Information that could not be obtained"))

    blocks.append(bullets(
        [
            "Market insights are not included because no Market Research "
            "Agent is connected yet."
        ],
        None,
    ))

    retried = [
        f"{t['label']} needed {t['attempts']} attempts."
        for t in tasks.values()
        if t["status"] == "completed" and t["attempts"] > 1
    ]

    if retried:
        blocks.append(bullets(retried, None, "Retries during data collection"))

    warnings = [
        f"{t['label']}: {w}"
        for t in tasks.values() for w in t["warnings"]
    ]

    if warnings:
        blocks.append(bullets(warnings, None, "Validation warnings"))

    if risk:
        issues = [
            f"{d['agent']} ({d['status']}): {d['message']}"
            for d in risk["data_quality"] if d["status"] != "OK"
        ]

        if issues:
            blocks.append(bullets(issues, None,
                                  "Missing, incomplete or outdated data"))

        if risk["reliability"]["deductions"]:
            blocks.append(bullets(
                risk["reliability"]["deductions"], None,
                f"Why reliability is {risk['reliability']['level'].lower()}"
            ))

        blocks.append(bullets(risk["uncertainty"], None,
                              "Uncertainty and limitations of the methods"))
    else:
        baseline = [
            "Past prices and past financial results do not guarantee "
            "future performance.",
            "AI interpretations (model predictions, keyword sentiment and "
            "template explanations) can be wrong. Check the original "
            "sources before relying on them.",
            "The risk analysis was not part of this report, so volatility, "
            "drawdown and scenario limits are not assessed here.",
        ]

        blocks.append(bullets(baseline, None,
                              "Uncertainty and limitations of the methods"))

    return section("limitations", "Data Limitations and Uncertainty",
                   "completed", blocks)


def key_findings(fundamental, technical, news, risk, state, tasks):
    findings = []

    if fundamental:
        findings.append(
            f"Fundamental: the {fundamental['model_name']} model estimates a "
            f"{fundamental['decline_probability']:.1f}% probability of profit "
            f"decline (financial year {_year(fundamental['financial_year'])})."
        )

    if technical:
        ind = technical["indicators"]
        findings.append(
            f"Technical: the price trend is {technical['trend']}, RSI shows "
            f"{ind.get('rsi_status')} conditions and MACD momentum is "
            f"{ind.get('macd_status')}."
        )

    if news:
        o = news["overall"]
        findings.append(
            f"News: {o['article_count']} recent articles, {o['positive']} "
            f"positive, {o['negative']} negative and {o['neutral']} neutral "
            f"(overall {o['sentiment'].lower()})."
        )

    if risk:
        findings.append(
            f"Risk: overall rating is {risk['risk_rating']['level'].lower()} "
            f"({risk['risk_rating']['score']}/100), annualized volatility "
            f"{_fmt(risk['volatility']['annualized_volatility'])}%, maximum "
            f"drawdown {_fmt(risk['drawdown']['max_drawdown'])}%."
        )

    for conflict in state.get("conflicts") or []:
        if conflict["severity"] in ("High", "Medium"):
            findings.append(f"Disagreement: {conflict['message']}")

    for task in tasks.values():
        if task["status"] == "unavailable":
            findings.append(
                f"Not available: {task['label']} ({task['reason']})"
            )

    return findings


# ---------------------------------------------------------
# BUILD THE FULL STRUCTURED REPORT
# ---------------------------------------------------------

def build_structured_report(state, elapsed):
    tasks = state["tasks"]
    understanding = state["understanding"]

    done = {
        agent: task["result"]
        for agent, task in tasks.items() if task["status"] == "completed"
    }

    fundamental = done.get("fundamental")
    technical = done.get("technical")
    news = done.get("news")
    risk = done.get("risk")

    generated_at = datetime.now(timezone.utc).isoformat()

    yahoo_ticker = (
        (technical or {}).get("ticker")
        or (risk or {}).get("ticker")
        or (news or {}).get("ticker")
        or understanding["ticker"]
    )

    company = (
        (fundamental or {}).get("company")
        or (risk or {}).get("company")
        or understanding.get("company_hint")
    )

    def part(agent, title, section_id, builder, value):
        if agent not in tasks:
            return unavailable_section(section_id, title, None,
                                       requested=False)

        if value is None:
            return unavailable_section(section_id, title, tasks[agent])

        return builder(value)

    summary_blocks = [
        bullets(key_findings(fundamental, technical, news, risk, state,
                             tasks), AI, None),
    ]

    all_done = all(t["status"] == "completed" for t in tasks.values())

    summary_blocks.insert(0, metrics([
        _row("Report status", "Complete" if all_done else "Partial", CALC,
             "Supervisor workflow"),
        _row("Analyses completed",
             f"{len(done)} of {len(tasks)}", CALC, "Supervisor workflow"),
    ]))

    sections = [
        section("summary", "Summary of Findings", "completed",
                summary_blocks),
        build_overview(understanding, fundamental, technical, news, risk),
        part("fundamental", "Fundamental Analysis", "fundamental",
             build_fundamental, fundamental),
        part("technical", "Technical Analysis", "technical",
             build_technical, technical),
        part("news", "News and Sentiment Summary", "news",
             build_news, news),
        part("risk", "Risk Assessment", "risk", build_risk, risk),
        build_conflicts(state, tasks),
        build_sources(tasks, technical, news, fundamental, risk,
                      yahoo_ticker, generated_at),
        build_limitations(tasks, risk, understanding),
    ]

    date_stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    safe_ticker = re.sub(r"[^A-Za-z0-9_-]", "", understanding["ticker"])

    return {
        "meta": {
            "title": f"Research Report: {company or understanding['ticker']}",
            "company": company,
            "ticker": yahoo_ticker,
            "market": understanding["market"],
            "request": state["request"],
            "generated_at": generated_at,
            "status": state.get("status"),
            "workflow_message": state.get("message"),
            "analyses_completed": sorted(done.keys()),
            "analyses_unavailable": sorted(
                a for a, t in tasks.items() if t["status"] == "unavailable"
            ),
            "elapsed_seconds": round(elapsed, 2),
            "file_stem": f"{safe_ticker}_research_report_{date_stamp}",
        },
        "legend": LEGEND,
        "sections": sections,
        "disclaimer": (
            "This report is generated automatically from the available "
            "agent outputs for research and learning. It is not investment "
            "advice. Sections marked unavailable were not filled in, and "
            "nothing was invented to cover the gaps."
        ),
    }


# ---------------------------------------------------------
# MARKDOWN EXPORT
# ---------------------------------------------------------

def _md(value):
    return (
        str(value if value is not None else "")
        .replace("|", "\\|")
        .replace("\n", " ")
        .strip()
    )


def _md_cell(value):
    value = _md(value)

    if value.startswith("http"):
        return f"[link]({value})"

    return value


def _md_tag(kind):
    return f"*[{KIND_LABELS[kind]}]* " if kind else ""


def render_markdown(report):
    meta = report["meta"]
    lines = [
        f"# {meta['title']}",
        "",
        f"- **Ticker:** {meta['ticker']} ({meta['market']})",
        f"- **Request:** {_md(meta['request'])}",
        f"- **Generated:** {_fmt_dt(meta['generated_at'])}",
        f"- **Status:** {meta['status']} - {_md(meta['workflow_message'])}",
        "",
        "## How to read this report",
        "",
        "| Tag | Meaning |",
        "| --- | --- |",
    ]

    for item in report["legend"]:
        lines.append(f"| **{item['label']}** | {_md(item['meaning'])} |")

    lines.append("")

    for sec in report["sections"]:
        lines.extend([f"## {sec['title']}", ""])

        for block in sec["blocks"]:
            kind = block.get("type")

            if kind == "metrics":
                lines.extend([
                    "| Item | Value | Type | Source / as of |",
                    "| --- | --- | --- | --- |",
                ])

                for r in block["rows"]:
                    source = _md(r["source"])

                    if r.get("as_of"):
                        source += f" (as of {_md(r['as_of'])})"

                    lines.append(
                        f"| {_md(r['label'])} | {_md(r['value'])} | "
                        f"{KIND_LABELS[r['kind']]} | {source} |"
                    )

                lines.append("")

            elif kind == "text":
                lines.extend([
                    f"{_md_tag(block.get('kind'))}{_md(block['text'])}", ""
                ])

            elif kind == "list":
                if block.get("title"):
                    lines.extend([
                        f"**{_md_tag(block.get('kind'))}{_md(block['title'])}**",
                        "",
                    ])

                for item in block["items"]:
                    lines.append(
                        f"- {_md_tag(block.get('kind')) if not block.get('title') else ''}"
                        f"{_md(item)}"
                    )

                lines.append("")

            elif kind == "notice":
                label = "Note" if block["level"] == "info" else "Warning"
                lines.extend([f"> **{label}:** {_md(block['text'])}", ""])

            elif kind == "table":
                if block.get("title"):
                    lines.extend([f"**{_md(block['title'])}**", ""])

                lines.append("| " + " | ".join(block["columns"]) + " |")
                lines.append("| " + " | ".join("---" for _ in block["columns"])
                             + " |")

                for r in block["rows"]:
                    lines.append("| " + " | ".join(_md_cell(c) for c in r)
                                 + " |")

                lines.append("")

            elif kind == "news":
                for index, item in enumerate(block["items"], start=1):
                    title = _md(item["title"])
                    headline = (
                        f"[{title}]({item['url']})" if item["url"] else title
                    )
                    flags = []

                    if item["official"]:
                        flags.append("official announcement")

                    if item["uncertain"]:
                        flags.append("unconfirmed")

                    lines.append(
                        f"{index}. {headline} - {_md(item['source'])}, "
                        f"{item['published_at'] or 'date unavailable'}. "
                        f"Sentiment: **{item['sentiment']}**, event: "
                        f"{_md(item['event'])} "
                        f"*[{KIND_LABELS[AI]}]*"
                        + (f" ({', '.join(flags)})" if flags else "")
                    )

                lines.append("")

            elif kind == "conflicts":
                for c in block["items"]:
                    lines.extend([
                        f"- **{' vs '.join(c['agents'])}** "
                        f"(severity: {c['severity']})",
                        f"  - *[{KIND_LABELS[CALC]}]* {_md(c['message'])}",
                    ])

                    for detail in c["details"]:
                        lines.append(f"  - {_md(detail)}")

                    lines.append(
                        f"  - *[{KIND_LABELS[AI]}]* Why both can be valid: "
                        f"{_md(c['context'])}"
                    )
                    lines.append(f"  - {_md(c['resolution'])}")

                lines.append("")

    lines.extend(["---", "", f"*{report['disclaimer']}*", ""])

    return "\n".join(lines)


# ---------------------------------------------------------
# PDF EXPORT (uses reportlab)
# ---------------------------------------------------------

def _pdf_safe(value):
    """Standard PDF fonts cannot show every character, so convert
    unsupported ones to a safe form."""
    value = str(value if value is not None else "")
    value = value.replace("\u20b9", "Rs. ")

    return value.encode("cp1252", errors="replace").decode("cp1252")


def _pdf_text(value):
    return escape(_pdf_safe(value))


def render_pdf(report):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
        )
    except ImportError:
        raise HTTPException(
            status_code=501,
            detail="PDF export needs the reportlab package. "
                   "Run: pip install reportlab"
        )

    kind_colors = {FACT: "#15803d", CALC: "#7c3aed", AI: "#c2410c"}

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9,
                          leading=12.5, textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("small", parent=base, fontSize=8, leading=10.5)
    head = ParagraphStyle("head", parent=small, fontName="Helvetica-Bold",
                          textColor=colors.white)
    title_style = ParagraphStyle("title", parent=base, fontName="Helvetica-Bold",
                                 fontSize=20, leading=25, spaceAfter=4)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold",
                        fontSize=13, leading=17, spaceBefore=14, spaceAfter=6,
                        backColor=colors.HexColor("#e2e8f0"), borderPadding=5)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold",
                        fontSize=10, leading=13, spaceBefore=8, spaceAfter=4)
    note_style = ParagraphStyle("note", parent=base, fontSize=8.5,
                                leading=11.5)

    def kind_tag(kind):
        if not kind:
            return ""

        return (
            f'<font color="{kind_colors[kind]}" size="7"><b>'
            f"[{KIND_LABELS[kind]}]</b></font> "
        )

    def cell(value, style=small):
        value = "" if value is None else str(value)

        if value.startswith("http"):
            shown = value if len(value) <= 55 else value[:52] + "..."
            href = escape(value, {'"': "&quot;"})

            return Paragraph(
                f'<a href="{href}" color="#2563eb">{_pdf_text(shown)}</a>',
                style,
            )

        return Paragraph(_pdf_text(value), style)

    def grid(data, widths):
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, colors.HexColor("#f8fafc")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    page_width = A4[0] - 36 * mm      # usable width in points
    story = []

    meta = report["meta"]

    story.append(Paragraph(_pdf_text(meta["title"]), title_style))
    story.append(Paragraph(
        _pdf_text(
            f"{meta['ticker']} ({meta['market']})  |  Generated "
            f"{_fmt_dt(meta['generated_at'])}  |  Status: {meta['status']}"
        ), small))
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        _pdf_text(f"Request: {meta['request']}"), small))
    story.append(Spacer(1, 8))

    # Legend
    story.append(Paragraph("How to read this report", h2))
    legend_data = [[Paragraph("Tag", head), Paragraph("Meaning", head)]]

    for item in report["legend"]:
        legend_data.append([
            Paragraph(
                f'<font color="{kind_colors[item["kind"]]}"><b>'
                f"{item['label']}</b></font>", small),
            cell(item["meaning"]),
        ])

    story.append(grid(legend_data, [95, page_width - 95]))

    def render_block(block):
        kind = block.get("type")
        out = []

        if kind == "metrics":
            data = [[Paragraph(h, head) for h in
                     ("Item", "Value", "Type", "Source / as of")]]

            for r in block["rows"]:
                source = _pdf_text(r["source"])

                if r.get("as_of"):
                    source += f"<br/>as of {_pdf_text(r['as_of'])}"

                data.append([
                    cell(r["label"]),
                    cell(r["value"]),
                    Paragraph(
                        f'<font color="{kind_colors[r["kind"]]}" size="7"><b>'
                        f"{KIND_LABELS[r['kind']]}</b></font>", small),
                    Paragraph(source, small),
                ])

            widths = [128, 120, 94, page_width - 342]
            out.append(grid(data, widths))

        elif kind == "text":
            out.append(Paragraph(
                kind_tag(block.get("kind")) + _pdf_text(block["text"]),
                base))

        elif kind == "list":
            if block.get("title"):
                out.append(Paragraph(
                    kind_tag(block.get("kind")) + _pdf_text(block["title"]),
                    h2))

            for item in block["items"]:
                prefix = "" if block.get("title") else kind_tag(
                    block.get("kind"))
                out.append(Paragraph(
                    f"&bull; {prefix}{_pdf_text(item)}",
                    ParagraphStyle("li", parent=base, leftIndent=10,
                                   firstLineIndent=-8, spaceAfter=2)))

        elif kind == "notice":
            bg = "#eff6ff" if block["level"] == "info" else "#fffbeb"
            edge = "#bfdbfe" if block["level"] == "info" else "#fde68a"
            box = Table([[Paragraph(_pdf_text(block["text"]), note_style)]],
                        colWidths=[page_width])
            box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(edge)),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            out.append(box)

        elif kind == "table":
            if block.get("title"):
                out.append(Paragraph(_pdf_text(block["title"]), h2))

            columns = block["columns"]
            data = [[Paragraph(_pdf_text(c), head) for c in columns]]

            for r in block["rows"]:
                data.append([cell(c) for c in r])

            # Give text-heavy columns more room
            weights = [
                3 if c in ("Detail", "Headline", "What would drive it",
                           "Basis", "Content") else
                2 if c in ("Risk", "Source", "Link", "Timestamp", "Publisher",
                           "Published", "Scenario", "Price range", "Analysis")
                else 1
                for c in columns
            ]
            # Short columns get a fixed width so labels never break mid-word
            fixed = {"Type": 94, "Severity": 50, "#": 18, "Move": 48}
            fixed_total = sum(fixed.get(c, 0) for c in columns)
            flexible = sum(w for c, w in zip(columns, weights)
                           if c not in fixed)
            widths = [
                fixed[c] if c in fixed
                else (page_width - fixed_total) * w / flexible
                for c, w in zip(columns, weights)
            ]
            out.append(grid(data, widths))

        elif kind == "news":
            data = [[Paragraph(h, head) for h in (
                "#", "Headline", "Source / published",
                "AI sentiment / event")]]

            for index, item in enumerate(block["items"], start=1):
                headline = _pdf_text(item["title"])

                if item["url"]:
                    href = escape(item["url"], {'"': "&quot;"})
                    headline = (
                        f'<a href="{href}" color="#2563eb">{headline}</a>'
                    )

                flags = []

                if item["official"]:
                    flags.append("official")

                if item["uncertain"]:
                    flags.append("unconfirmed")

                data.append([
                    Paragraph(str(index), small),
                    Paragraph(headline, small),
                    Paragraph(
                        f"{_pdf_text(item['source'])}<br/>"
                        f"{_pdf_text(item['published_at'] or 'Date unavailable')}",
                        small),
                    Paragraph(
                        f"<b>{_pdf_text(item['sentiment'])}</b><br/>"
                        f"{_pdf_text(item['event'])}"
                        + (f"<br/>({', '.join(flags)})" if flags else ""),
                        small),
                ])

            out.append(grid(data, [18, page_width - 18 - 130 - 90, 130, 90]))

        elif kind == "conflicts":
            for c in block["items"]:
                out.append(Paragraph(
                    f"<b>{_pdf_text(' vs '.join(c['agents']))}</b> "
                    f"(severity: {_pdf_text(c['severity'])})", h2))
                out.append(Paragraph(
                    kind_tag(CALC) + _pdf_text(c["message"]), base))

                for detail in c["details"]:
                    out.append(Paragraph(
                        f"&bull; {_pdf_text(detail)}",
                        ParagraphStyle("d", parent=small, leftIndent=12,
                                       firstLineIndent=-8)))

                out.append(Paragraph(
                    kind_tag(AI) + "Why both can be valid: "
                    + _pdf_text(c["context"]), base))
                out.append(Paragraph(_pdf_text(c["resolution"]), small))
                out.append(Spacer(1, 4))

        return out

    for sec in report["sections"]:
        story.append(Paragraph(_pdf_text(sec["title"]), h1))

        for block in sec["blocks"]:
            story.extend(render_block(block))
            story.append(Spacer(1, 6))

    story.append(Spacer(1, 10))
    story.append(Paragraph(_pdf_text(report["disclaimer"]), note_style))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            18 * mm, 10 * mm,
            _pdf_safe(f"{meta['title']} | automated research report, "
                      "not investment advice")[:110])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm,
                               f"Page {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=18 * mm,
        title=_pdf_safe(meta["title"]),
        author="Market Research AI",
    )

    doc.build(story, onFirstPage=footer, onLaterPages=footer)

    return buffer.getvalue()


# ---------------------------------------------------------
# RUN THE SUPERVISOR AND BUILD THE REPORT
# ---------------------------------------------------------

def generate_report(request, ticker=None, market=None, company=None,
                    max_attempts=DEFAULT_MAX_ATTEMPTS):
    started = time.perf_counter()

    state = supervisor_graph.invoke(
        {
            "request": request,
            "inputs": {
                "ticker": ticker,
                "market": market,
                "company": company,
                "max_attempts": max_attempts,
            },
            "log": [{
                "time": datetime.now(timezone.utc).isoformat(),
                "level": "info",
                "task": None,
                "message": "Report module started the supervisor workflow.",
            }],
        },
        config={"recursion_limit": GRAPH_RECURSION_LIMIT},
    )

    status = state.get("status")

    if status in ("needs_input", "failed"):
        return make_json_safe({
            "status": status,
            "message": state.get("message"),
            "understanding": state.get("understanding"),
            "report": None,
        })

    report = build_structured_report(state, time.perf_counter() - started)

    return make_json_safe({
        "status": status,
        "message": state.get("message"),
        "understanding": state.get("understanding"),
        "report": report,
    })


# ---------------------------------------------------------
# FASTAPI ENDPOINTS
# ---------------------------------------------------------

class ReportRequest(BaseModel):
    request: str = Field(..., min_length=3, max_length=1000)
    ticker: Optional[str] = Field(None, max_length=20)
    market: Optional[str] = Field(None, max_length=10)
    company: Optional[str] = Field(None, max_length=120)
    max_attempts: int = Field(DEFAULT_MAX_ATTEMPTS, ge=1, le=5)


class ExportRequest(BaseModel):
    report: dict


@router.post("/generate")
def create_report(
    body: ReportRequest,
    current_user=Depends(get_current_user)
):
    try:
        return generate_report(
            request=body.request,
            ticker=body.ticker,
            market=body.market,
            company=body.company,
            max_attempts=body.max_attempts,
        )

    except HTTPException:
        raise

    except Exception as e:
        print("Report Generation Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to generate the research report."
        )


@router.post("/export/{file_format}")
def export_report(
    file_format: str,
    body: ExportRequest,
    current_user=Depends(get_current_user)
):
    report = body.report

    if (
        file_format not in ("pdf", "markdown")
        or not isinstance(report.get("meta"), dict)
        or not isinstance(report.get("sections"), list)
        or not isinstance(report.get("legend"), list)
        or len(report["sections"]) > 30
    ):
        raise HTTPException(
            status_code=400,
            detail="Use 'pdf' or 'markdown' with a report created by "
                   "/report/generate."
        )

    stem = re.sub(
        r"[^A-Za-z0-9_-]", "",
        str(report["meta"].get("file_stem") or "research_report")
    ) or "research_report"

    try:
        if file_format == "pdf":
            content = render_pdf(report)
            media_type = "application/pdf"
            filename = f"{stem}.pdf"
        else:
            content = render_markdown(report).encode("utf-8")
            media_type = "text/markdown; charset=utf-8"
            filename = f"{stem}.md"

    except HTTPException:
        raise

    except (KeyError, TypeError, ValueError) as e:
        print("Report Export Error:", str(e))

        raise HTTPException(
            status_code=400,
            detail="The report data is incomplete or malformed."
        )

    except Exception as e:
        print("Report Export Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to export the report."
        )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )