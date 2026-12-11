from datetime import datetime, timezone
from typing import Any, Dict, List


def generate_research_report(
    ticker: str,
    market: str,
    period: str,
    risk_tolerance: str,
    fundamental_result: Dict[str, Any],
    technical_result: Dict[str, Any],
    news_result: Dict[str, Any],
    risk_result: Dict[str, Any],
) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()

    citations: List[Dict[str, Any]] = [
        {
            "source": "Yahoo Finance Market & Fundamental Data (yfinance)",
            "url": f"https://finance.yahoo.com/quote/{fundamental_result.get('symbol') or ticker}",
            "retrieved_at": now_iso,
        }
    ]
    for art in (news_result.get("articles") or [])[:8]:
        if art.get("url"):
            citations.append(
                {
                    "title": art.get("title"),
                    "source": art.get("source") or "News",
                    "url": art.get("url"),
                    "published_at": art.get("published_at"),
                }
            )

    limitations: List[str] = list(risk_result.get("limitations") or [])
    if technical_result.get("disclaimer"):
        limitations.append(technical_result["disclaimer"])
    if fundamental_result.get("warnings"):
        limitations.extend(fundamental_result["warnings"])

    exec_summary = (
        f"Research synthesis for {ticker} ({market}, {period} horizon, {risk_tolerance} risk profile): "
        f"Fundamental view is '{fundamental_result.get('ml_verdict', 'N/A')}'; "
        f"Technical posture shows '{technical_result.get('trend_signal', 'N/A')}'; "
        f"News sentiment is '{news_result.get('overall_sentiment', 'Neutral')}'; "
        f"Overall risk rating is '{risk_result.get('risk_level', 'Moderate')}' "
        f"({risk_result.get('risk_score', 'N/A')}/100)."
    )

    md_lines = [
        f"# Equity Research Report: {ticker} ({market})",
        f"_Generated UTC: {now_iso} | Horizon: {period} | Risk Profile: {risk_tolerance}_",
        "",
        "## Executive Summary",
        exec_summary,
        "",
        "## 1. Fundamental Analysis",
        fundamental_result.get("summary") or "Fundamental summary unavailable.",
        "",
        "## 2. Technical Analysis",
        technical_result.get("summary") or "Technical summary unavailable.",
        "",
        "## 3. News & Sentiment",
        news_result.get("summary") or "News sentiment summary unavailable.",
        "",
        "## 4. Risk & Scenario Assessment",
        risk_result.get("summary") or "Risk summary unavailable.",
        "",
        "### Key Risk Factors",
        *[f"- {rf}" for rf in (risk_result.get("risk_factors") or [])],
        "",
        "## 5. Limitations & Disclaimers",
        *[f"- {lim}" for lim in dict.fromkeys(limitations)],
        "",
        "## 6. Citations & Sources",
        *[
            f"- [{c.get('title') or c.get('source')}]({c.get('url')}) ({c.get('published_at') or c.get('retrieved_at')})"
            for c in citations
        ],
    ]

    report_markdown = "\n".join(md_lines)

    return {
        "ticker": ticker,
        "market": market,
        "summary": exec_summary,
        "report_content": report_markdown,
        "limitations": list(dict.fromkeys(limitations)),
        "citations": citations,
        "generated_at": now_iso,
    }