"""
Fundamental Analysis Agent.
Analyzes company revenue, profit, EPS, debt, and key financial ratios.
Identifies strengths & weaknesses and generates a comprehensive financial health report
using Google Gemini API (with deterministic quantitative financial heuristics fallback).
"""

from typing import Dict, Any, List, Optional
import logging
from app.services.ratio_service import fetch_and_calculate_real_financial_ratios
from app.schemas.agent_schemas import (
    FundamentalAnalysisResponse,
    FundamentalRatios,
)
from app.services.gemini_service import generate_gemini_content, generate_gemini_json

logger = logging.getLogger(__name__)


def _extract_ratio_value(ratios_container: Dict[str, Any], key: str) -> Optional[float]:
    """
    Supports both ratio_service's nested {'value': x, 'display': ...} format
    and flat {'pe_ratio': x} format.
    """
    val = ratios_container.get(key)
    if isinstance(val, dict):
        val = val.get("value")
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def run_fundamental_analysis(symbol: str) -> FundamentalAnalysisResponse:
    """
    Executes fundamental analysis for a given stock symbol.
    """
    raw_data = fetch_and_calculate_real_financial_ratios(symbol)

    ratios_container = raw_data.get("financial_ratios") or raw_data.get("ratios") or {}
    raw_metrics = raw_data.get("raw_financials") or raw_data.get("raw_metrics") or {}
    company_name = raw_data.get("company_name") or symbol
    current_price = raw_data.get("price") if raw_data.get("price") is not None else raw_data.get("current_price")

    pe = _extract_ratio_value(ratios_container, "pe_ratio")
    eps = _extract_ratio_value(ratios_container, "eps")
    roe = _extract_ratio_value(ratios_container, "roe")
    de = _extract_ratio_value(ratios_container, "debt_to_equity")
    cr = _extract_ratio_value(ratios_container, "current_ratio")
    npm = _extract_ratio_value(ratios_container, "net_profit_margin")
    roa = _extract_ratio_value(ratios_container, "roa")

    revenue = raw_metrics.get("total_revenue")
    net_income = raw_metrics.get("net_income")
    total_debt = raw_metrics.get("total_debt")
    total_assets = raw_metrics.get("total_assets")
    total_equity = raw_metrics.get("total_shareholder_equity")

    # Assess Strengths and Weaknesses from real financial data
    strengths: List[str] = []
    weaknesses: List[str] = []
    score = 50.0  # Base neutral score

    # 1. ROE (Profitability vs Equity)
    if roe is not None:
        if roe >= 20.0:
            strengths.append(f"Exceptional Return on Equity (ROE: {roe:.1f}%), demonstrating superior capital efficiency and shareholder value creation.")
            score += 12
        elif roe >= 10.0:
            strengths.append(f"Healthy Return on Equity (ROE: {roe:.1f}%), indicating solid return generation on shareholder capital.")
            score += 7
        elif roe >= 0.0 and roe < 8.0:
            weaknesses.append(f"Modest Return on Equity (ROE: {roe:.1f}%), trailing top-quartile capital efficiency benchmarks.")
            score -= 5
        elif roe < 0.0:
            weaknesses.append(f"Negative Return on Equity (ROE: {roe:.1f}%), indicating net capital erosion.")
            score -= 10

    # 2. Current Ratio (Short-Term Liquidity)
    if cr is not None:
        if cr >= 1.5:
            strengths.append(f"Strong short-term liquidity cushion with Current Ratio of {cr:.2f}x.")
            score += 8
        elif cr >= 1.2:
            strengths.append(f"Adequate working capital coverage with Current Ratio of {cr:.2f}x.")
            score += 4
        elif cr >= 1.0:
            weaknesses.append(f"Tight working capital buffer (Current Ratio: {cr:.2f}x), leaving limited margin above short-term liabilities.")
            score -= 2
        else:
            weaknesses.append(f"Short-term liquidity pressure; Current Ratio of {cr:.2f}x indicates current liabilities exceed current assets.")
            score -= 10

    # 3. Debt-to-Equity (Leverage & Solvency)
    if de is not None:
        if de <= 0.5:
            strengths.append(f"Conservative balance sheet leverage with low Debt-to-Equity ratio ({de:.2f}x).")
            score += 10
        elif de <= 1.0:
            strengths.append(f"Manageable debt profile with balanced Debt-to-Equity ratio ({de:.2f}x).")
            score += 5
        elif de <= 2.0:
            weaknesses.append(f"Moderate financial leverage (Debt-to-Equity: {de:.2f}x) increases interest rate and refinancing sensitivity.")
            score -= 4
        else:
            weaknesses.append(f"Elevated debt burden; Debt-to-Equity of {de:.2f}x heightens long-term solvency risk.")
            score -= 10

    # 4. Net Profit Margin (Earnings Quality)
    if npm is not None:
        if npm >= 15.0:
            strengths.append(f"High net profitability with a {npm:.1f}% Net Profit Margin, reflecting strong pricing power and cost control.")
            score += 10
        elif npm >= 8.0:
            strengths.append(f"Solid Net Profit Margin of {npm:.1f}% supporting consistent bottom-line earnings.")
            score += 5
        elif npm >= 0.0:
            weaknesses.append(f"Thin Net Profit Margin ({npm:.1f}%), making bottom-line earnings vulnerable to cost inflation.")
            score -= 5
        else:
            weaknesses.append(f"Operating at a net loss with negative Net Profit Margin ({npm:.1f}%).")
            score -= 12

    # 5. EPS (Earnings Power)
    if eps is not None:
        if eps > 0:
            strengths.append(f"Positive earnings generation delivering ${eps:.2f} Earnings Per Share.")
            score += 6
        else:
            weaknesses.append(f"Negative Earnings Per Share (${eps:.2f}), reflecting unprofitable core operations.")
            score -= 10

    # 6. ROA (Asset Utilization)
    if roa is not None:
        if roa >= 8.0:
            strengths.append(f"Strong asset efficiency generating {roa:.1f}% Return on Assets (ROA).")
            score += 6
        elif roa < 3.0:
            weaknesses.append(f"Low asset productivity with Return on Assets at {roa:.1f}%.")
            score -= 5

    # 7. P/E Valuation
    if pe is not None:
        if 0 < pe <= 18.0:
            strengths.append(f"Attractive earnings valuation trading at {pe:.1f}x P/E ratio.")
            score += 5
        elif pe > 30.0:
            weaknesses.append(f"Elevated valuation multiple (P/E: {pe:.1f}x) prices in aggressive future earnings growth.")
            score -= 5
    elif eps is not None and eps <= 0:
        weaknesses.append("P/E ratio is non-meaningful due to negative or zero trailing EPS.")

    # Revenue / Debt scale note if edge case left either side empty
    if not strengths and revenue and net_income and net_income > 0:
        strengths.append(f"Profitable revenue scale generating ${net_income / 1e9:.2f}B net income on ${revenue / 1e9:.2f}B revenue.")
    if not weaknesses and total_debt and total_equity and total_debt > 0:
        weaknesses.append(f"Monitor ${total_debt / 1e9:.2f}B total debt obligations relative to market interest rate shifts.")

    # Clamp score
    financial_health_score = max(5.0, min(95.0, round(score, 1)))

    # Generate Health Summary
    if financial_health_score >= 70:
        health_tier = "Strong"
        summary_verdict = f"{company_name} demonstrates resilient balance sheet fundamentals, solid profitability, and sustainable operational efficiency."
    elif financial_health_score >= 45:
        health_tier = "Moderate"
        summary_verdict = f"{company_name} displays balanced fundamentals with stable core metrics, counterbalanced by moderate leverage or valuation pressures."
    else:
        health_tier = "Vulnerable"
        summary_verdict = f"{company_name} faces fundamental headwinds regarding profitability, debt obligations, or working capital liquidity."

    rev_str = f"${revenue:,.0f}" if revenue is not None else "N/A"
    net_inc_str = f"${net_income:,.0f}" if net_income is not None else "N/A"
    debt_str = f"${total_debt:,.0f}" if total_debt is not None else "N/A"
    assets_str = f"${total_assets:,.0f}" if total_assets is not None else "N/A"
    equity_str = f"${total_equity:,.0f}" if total_equity is not None else "N/A"
    price_str = f"${current_price:.2f}" if current_price is not None else "N/A"
    eps_str = f"${eps:.2f}" if eps is not None else "N/A"
    roe_str = f"{roe:.1f}%" if roe is not None else "N/A"
    de_str = f"{de:.2f}x" if de is not None else "N/A"
    cr_str = f"{cr:.2f}x" if cr is not None else "N/A"
    npm_str = f"{npm:.1f}%" if npm is not None else "N/A"
    roa_str = f"{roa:.1f}%" if roa is not None else "N/A"
    pe_str = f"{pe:.1f}x" if pe is not None else "N/A"

    # Optional Gemini AI enhancement for Strengths, Weaknesses, and Health Report
    json_prompt = f"""
You are a Chartered Financial Analyst (CFA). Analyze the REAL verified financial metrics below for {company_name} ({symbol}) and return a JSON object with:
- "strengths": list of 3-5 concise, specific financial strength statements referencing exact figures below
- "weaknesses": list of 2-4 concise, specific financial weakness or risk statements referencing exact figures below
- "report": a clean, professional multi-section Markdown financial health report covering:
  1. Executive Summary
  2. Profitability & Operational Efficiency
  3. Balance Sheet Liquidity & Solvency
  4. Valuation Context & Forward Outlook

Verified Financial Data:
- Current Price: {price_str}
- Total Revenue: {rev_str}
- Net Income: {net_inc_str}
- Total Assets: {assets_str}
- Shareholder Equity: {equity_str}
- Total Debt: {debt_str}
- P/E Ratio: {pe_str}
- EPS: {eps_str}
- ROE: {roe_str}
- Debt-to-Equity: {de_str}
- Current Ratio: {cr_str}
- Net Profit Margin: {npm_str}
- ROA: {roa_str}
- Baseline Quantitative Score: {financial_health_score}/100 ({health_tier})

Rule: Never invent numbers outside the metrics provided above. Keep bullets crisp and institutional.
"""
    system_instruction = "You are a Wall Street Chartered Financial Analyst (CFA) specializing in fundamental corporate balance sheet analysis."

    ai_json = generate_gemini_json(prompt=json_prompt, system_instruction=system_instruction)
    ai_report: Optional[str] = None

    if isinstance(ai_json, dict):
        if isinstance(ai_json.get("strengths"), list) and ai_json["strengths"]:
            strengths = [str(s).strip() for s in ai_json["strengths"] if str(s).strip()]
        if isinstance(ai_json.get("weaknesses"), list) and ai_json["weaknesses"]:
            weaknesses = [str(w).strip() for w in ai_json["weaknesses"] if str(w).strip()]
        if isinstance(ai_json.get("report"), str) and ai_json["report"].strip():
            ai_report = ai_json["report"].strip()

    if not ai_report:
        ai_report = generate_gemini_content(
            prompt=f"""
Provide a concise executive financial health report for {company_name} ({symbol}) based on:
Price: {price_str}, Revenue: {rev_str}, Net Income: {net_inc_str}, Debt: {debt_str},
P/E: {pe_str}, EPS: {eps_str}, ROE: {roe_str}, D/E: {de_str}, Current Ratio: {cr_str}, Net Margin: {npm_str}, ROA: {roa_str},
Health Score: {financial_health_score}/100 ({health_tier}).
Strengths: {strengths}
Weaknesses: {weaknesses}
Format into: 1. Executive Summary, 2. Profitability & Efficiency, 3. Liquidity & Solvency, 4. Valuation & Outlook.
""",
            system_instruction=system_instruction,
        )

    if not ai_report:
        strengths_block = "\n".join(f"* {s}" for s in strengths) if strengths else "* Capital position remains stable."
        weaknesses_block = "\n".join(f"* {w}" for w in weaknesses) if weaknesses else "* No critical balance sheet risks detected."
        ai_report = f"""### Executive Financial Health Report: {company_name} ({symbol})

**Overall Health Classification:** {health_tier} ({financial_health_score}/100)

**1. Executive Summary**
{summary_verdict}

**2. Profitability & Operational Efficiency**
- Net Profit Margin: {npm_str}
- Return on Equity (ROE): {roe_str}
- Return on Assets (ROA): {roa_str}
- Diluted EPS: {eps_str}

**3. Balance Sheet Liquidity & Solvency**
- Current Ratio: {cr_str}
- Debt-to-Equity: {de_str}
- Total Reported Debt: {debt_str}

**4. Key Strengths**
{strengths_block}

**5. Key Risks & Watchpoints**
{weaknesses_block}
"""

    return FundamentalAnalysisResponse(
        symbol=symbol,
        company_name=company_name,
        current_price=current_price,
        revenue=revenue,
        net_income=net_income,
        eps=eps,
        total_debt=total_debt,
        ratios=FundamentalRatios(
            pe_ratio=pe,
            eps=eps,
            roe=roe,
            debt_to_equity=de,
            current_ratio=cr,
            net_profit_margin=npm,
            roa=roa,
        ),
        strengths=strengths,
        weaknesses=weaknesses,
        financial_health_score=financial_health_score,
        financial_health_summary=summary_verdict,
        ai_generated_report=ai_report,
    )
