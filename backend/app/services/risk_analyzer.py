import logging
import math
from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

logger = logging.getLogger("stock_research.risk_agent")


class RiskAnalysisEngine:
    """
    Module 6: Risk Analysis Agent
    Examines potential risks and evaluates the reliability of combined research findings:
    1. Historical volatility analysis (annualized, 20D rolling, downside deviation, VaR 95%, CVaR, Sharpe).
    2. Maximum drawdown calculation (peak-to-trough %, peak/trough dates, current drawdown, recovery status).
    3. Identification of financial and sector-related risks.
    4. Detection of conflicting findings across Fundamental, Technical, and News/Sentiment agents.
    5. Identification of missing, incomplete, synthetic, or outdated information.
    6. Analysis of alternative scenarios (Bull, Base, Bear / Stress cases).
    7. Explanation of uncertainty, limitations, and overall research reliability score.
    """

    SECTOR_RISK_CATALOG: Dict[str, List[Dict[str, str]]] = {
        "technology": [
            {
                "title": "IT Spending & Enterprise Capex Cyclicality",
                "severity": "Medium",
                "description": "Enterprise software, cloud, and IT services demand is sensitive to global CIO budget tightening and macro slowdowns.",
            },
            {
                "title": "Rapid AI / Platform Obsolescence & Pricing Pressure",
                "severity": "Medium",
                "description": "Fast-evolving AI architectures and intense cloud competition can compress margins if R&D execution lags.",
            },
        ],
        "banking": [
            {
                "title": "Net Interest Margin (NIM) & Rate Cycle Sensitivity",
                "severity": "High",
                "description": "Central bank policy rate shifts and deposit competition directly impact net interest spreads and funding costs.",
            },
            {
                "title": "Credit Quality & NPA Cycle Risk",
                "severity": "Medium",
                "description": "Economic downturns or unsecured retail/corporate credit stress can elevate provisions and non-performing assets.",
            },
        ],
        "automotive": [
            {
                "title": "EV Transition Capex & Supply-Chain Disruptions",
                "severity": "High",
                "description": "Heavy capital investment in electrification, battery sourcing, and semiconductor supply bottlenecks pressure free cash flow.",
            },
            {
                "title": "Cyclical Consumer Demand & Commodity Input Costs",
                "severity": "Medium",
                "description": "Steel, aluminum, and financing rate fluctuations affect vehicle affordability and operating margins.",
            },
        ],
        "energy": [
            {
                "title": "Commodity & Refining Margin Volatility",
                "severity": "High",
                "description": "Crude oil, natural gas, and petrochemical spread swings create earnings cyclicality outside management control.",
            },
            {
                "title": "Energy Transition & Regulatory Policy Exposure",
                "severity": "Medium",
                "description": "Carbon regulations, windfall taxes, and renewable transition capex can alter long-term capital returns.",
            },
        ],
        "telecom": [
            {
                "title": "Spectrum & 5G Capital Intensity",
                "severity": "High",
                "description": "High ongoing spectrum auction obligations and network capex keep leverage elevated and delay FCF expansion.",
            },
            {
                "title": "ARPU & Tariff Regulatory Sensitivity",
                "severity": "Medium",
                "description": "Competitive pricing and telecom regulatory rulings directly affect average revenue per user (ARPU).",
            },
        ],
        "consumer": [
            {
                "title": "Raw Material Inflation & Rural/Urban Demand Shifts",
                "severity": "Medium",
                "description": "Agricultural/packaging input inflation and discretionary spending slowdowns can squeeze volume growth.",
            },
        ],
        "infrastructure": [
            {
                "title": "Project Execution Delays & Working Capital Intensity",
                "severity": "High",
                "description": "EPC order books face permitting delays, fixed-price raw material risk, and long receivable cycles.",
            },
        ],
        "communication": [
            {
                "title": "Ad-Spend Cyclicality & Antitrust / Content Regulation",
                "severity": "Medium",
                "description": "Digital advertising budgets track macro sentiment while platform regulators scrutinize market dominance.",
            },
        ],
    }

    @classmethod
    def analyze(
        cls,
        ticker: str,
        market: str = "NSE",
        period: str = "6 Months",
        interval: str = "1d",
        current_price: Optional[float] = None,
        db: Optional[Session] = None,
        custom_ohlcv: Optional[Dict[str, Any]] = None,
        custom_profile: Optional[Dict[str, Any]] = None,
        custom_fundamental: Optional[Dict[str, Any]] = None,
        custom_technical: Optional[Dict[str, Any]] = None,
        custom_sentiment: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from app.services.market_data_service import market_service, MASTER_EQUITY_CATALOG
        from app.services.fundamental_analyzer import FundamentalAnalysisEngine
        from app.services.technical_analyzer import TechnicalAnalysisEngine
        from app.services.news_sentiment_analyzer import NewsSentimentAnalysisEngine

        clean_ticker = ticker.strip().upper()
        clean_market = market.strip().upper()

        matched = next((s for s in MASTER_EQUITY_CATALOG if s["ticker"] == clean_ticker), None)
        ohlcv = (
            custom_ohlcv
            if custom_ohlcv is not None
            else market_service.get_historical_ohlcv(
                ticker=clean_ticker, market=clean_market, period=period, interval=interval, db=db
            )
        )
        profile = (
            custom_profile
            if custom_profile is not None
            else market_service.get_company_profile(clean_ticker, clean_market, db=db)
        )

        points: List[Dict[str, Any]] = ohlcv.get("points") or []
        resolved_price = (
            current_price
            if current_price is not None and current_price > 0
            else (
                float(points[-1]["close"])
                if points
                else float(ohlcv.get("current_price") or (matched["base_price"] if matched else 150.0))
            )
        )
        currency = ohlcv.get("currency") or profile.get("currency") or (
            "INR" if clean_market in ["NSE", "BSE"] else "USD"
        )
        curr_sym = "₹" if currency == "INR" else "$"

        fundamental = (
            custom_fundamental
            if custom_fundamental is not None
            else FundamentalAnalysisEngine.analyze(
                ticker=clean_ticker, market=clean_market, current_price=resolved_price, db=db, custom_profile=profile
            )
        )
        technical = (
            custom_technical
            if custom_technical is not None
            else TechnicalAnalysisEngine.analyze(
                ticker=clean_ticker, market=clean_market, period=period, interval=interval, db=db, custom_ohlcv=ohlcv
            )
        )
        sentiment = (
            custom_sentiment
            if custom_sentiment is not None
            else NewsSentimentAnalysisEngine.analyze(
                ticker=clean_ticker, market=clean_market, company_name=profile.get("name"), db=db
            )
        )

        # 1. Historical Volatility Analysis
        beta_val = cls._resolve_beta(clean_ticker, profile, matched)
        volatility_analysis = cls._compute_volatility_analysis(
            points=points,
            current_price=resolved_price,
            market=clean_market,
            interval=interval,
            beta=beta_val,
        )

        # 2. Maximum Drawdown Calculation
        drawdown_analysis = cls._compute_maximum_drawdown(points=points, current_price=resolved_price)

        # 3. Financial & Sector-Related Risks
        financial_and_sector_risks = cls._identify_financial_and_sector_risks(
            ticker=clean_ticker,
            market=clean_market,
            sector=profile.get("sector") or (matched.get("sector") if matched else "Equities"),
            fundamental=fundamental,
            curr_sym=curr_sym,
        )

        # 4. Detection of Conflicting Findings Across Agents
        conflicting_findings = cls._detect_cross_agent_conflicts(
            ticker=clean_ticker,
            fundamental=fundamental,
            technical=technical,
            sentiment=sentiment,
        )

        # 5. Identification of Missing or Outdated Information
        missing_and_outdated = cls._identify_missing_and_outdated_info(
            ohlcv=ohlcv,
            points=points,
            fundamental=fundamental,
            technical=technical,
            sentiment=sentiment,
            profile=profile,
        )

        # 6. Alternative Scenarios Analysis (Bull / Base / Bear)
        alternative_scenarios = cls._build_alternative_scenarios(
            ticker=clean_ticker,
            current_price=resolved_price,
            curr_sym=curr_sym,
            volatility_analysis=volatility_analysis,
            drawdown_analysis=drawdown_analysis,
            fundamental=fundamental,
            technical=technical,
        )

        # 7. Overall Risk Rating, Reliability Score, Uncertainty & Limitations
        risk_rating, risk_score = cls._compute_overall_risk_rating(
            volatility_analysis=volatility_analysis,
            drawdown_analysis=drawdown_analysis,
            financial_and_sector_risks=financial_and_sector_risks,
            conflicting_findings=conflicting_findings,
        )
        reliability_assessment, uncertainty_and_limitations = cls._evaluate_reliability_and_limitations(
            ticker=clean_ticker,
            market=clean_market,
            period=period,
            volatility_analysis=volatility_analysis,
            conflicting_findings=conflicting_findings,
            missing_and_outdated=missing_and_outdated,
            ohlcv=ohlcv,
        )

        stop_loss = cls._compute_stop_loss(
            current_price=resolved_price,
            volatility_analysis=volatility_analysis,
            drawdown_analysis=drawdown_analysis,
        )

        benchmark = "S&P 500" if clean_market in ["NASDAQ", "NYSE"] else "NIFTY 50"
        ann_vol = volatility_analysis.get("annualized_volatility_pct")
        max_dd = drawdown_analysis.get("max_drawdown_pct")
        rel_score = reliability_assessment["reliability_score_pct"]

        summary = (
            f"Risk assessment for {clean_ticker} ({clean_market}) is {risk_rating} "
            f"(Risk Score: {risk_score}/100, Beta: {beta_val} vs {benchmark}). "
            f"Annualized historical volatility stands at {ann_vol if ann_vol is not None else 'N/A'}% "
            f"with a historical maximum drawdown of {max_dd if max_dd is not None else 'N/A'}%. "
            f"Detected {len(conflicting_findings)} cross-agent conflict(s) and "
            f"{len(missing_and_outdated['items'])} data gap/freshness flag(s); "
            f"overall research reliability is {reliability_assessment['reliability_rating']} ({rel_score}%)."
        )

        return {
            "agent_name": "Risk Management Agent",
            "ticker": clean_ticker,
            "market": clean_market,
            "company_name": profile.get("name", clean_ticker),
            "period": period,
            "currency": currency,
            "currency_symbol": curr_sym,
            "current_price": round(resolved_price, 2),
            "risk_rating": risk_rating,
            "risk_score": risk_score,
            "beta": f"{beta_val} (vs {benchmark})",
            "beta_numeric": beta_val,
            "var_95_1day": f"{volatility_analysis['var_95_1day_amount']}",
            "recommended_stop_loss": f"{stop_loss}",
            "max_expected_drawdown": f"{max_dd}%" if max_dd is not None else "N/A",
            "sharpe_ratio_estimate": f"{volatility_analysis['sharpe_ratio_estimate']}",
            "summary": summary,
            "volatility_analysis": volatility_analysis,
            "drawdown_analysis": drawdown_analysis,
            "financial_and_sector_risks": financial_and_sector_risks,
            "conflicting_findings": conflicting_findings,
            "missing_and_outdated_info": missing_and_outdated,
            "alternative_scenarios": alternative_scenarios,
            "reliability_assessment": reliability_assessment,
            "uncertainty_and_limitations": uncertainty_and_limitations,
            "analyzed_at": datetime.utcnow().isoformat() + "Z",
        }

    # ------------------------------------------------------------------
    # 1. Historical Volatility Analysis
    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_beta(ticker: str, profile: Dict[str, Any], matched: Optional[Dict[str, Any]]) -> float:
        raw_beta = profile.get("beta")
        if isinstance(raw_beta, (int, float)) and raw_beta > 0:
            return round(float(raw_beta), 2)
        if matched and matched.get("beta"):
            return round(float(matched["beta"]), 2)
        if ticker in ["TATAMOTORS", "NVDA", "TSLA"]:
            return 1.28
        if ticker in ["TCS", "ITC", "HDFCBANK"]:
            return 0.85
        return 1.0

    @classmethod
    def _compute_volatility_analysis(
        cls,
        points: List[Dict[str, Any]],
        current_price: float,
        market: str,
        interval: str,
        beta: float,
    ) -> Dict[str, Any]:
        annual_factor = 52 if interval == "1wk" else 252
        risk_free_rate = 0.04 if market in ["NASDAQ", "NYSE"] else 0.065

        if len(points) < 3:
            fallback_var = round(current_price * 0.025, 2)
            return {
                "data_points": len(points),
                "annualized_volatility_pct": None,
                "rolling_20d_volatility_pct": None,
                "downside_volatility_pct": None,
                "daily_volatility_pct": None,
                "var_95_1day_pct": None,
                "var_95_1day_amount": fallback_var,
                "cvar_95_1day_pct": None,
                "sharpe_ratio_estimate": "N/A",
                "beta": beta,
                "volatility_regime": "Unavailable",
                "narrative": "Insufficient historical bars (<3) to compute historical volatility.",
            }

        closes = [float(p["close"]) for p in points if p.get("close")]
        returns = [
            (closes[i] - closes[i - 1]) / closes[i - 1]
            for i in range(1, len(closes))
            if closes[i - 1] > 0
        ]

        if len(returns) < 2:
            fallback_var = round(current_price * 0.025, 2)
            return {
                "data_points": len(closes),
                "annualized_volatility_pct": None,
                "rolling_20d_volatility_pct": None,
                "downside_volatility_pct": None,
                "daily_volatility_pct": None,
                "var_95_1day_pct": None,
                "var_95_1day_amount": fallback_var,
                "cvar_95_1day_pct": None,
                "sharpe_ratio_estimate": "N/A",
                "beta": beta,
                "volatility_regime": "Unavailable",
                "narrative": "Insufficient valid return observations to compute historical volatility.",
            }

        mean_r = sum(returns) / len(returns)
        variance = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
        daily_std = math.sqrt(variance)
        ann_vol_pct = round(daily_std * math.sqrt(annual_factor) * 100, 2)

        # Rolling 20-bar annualized volatility
        rolling_20d = None
        if len(returns) >= 20:
            r20 = returns[-20:]
            m20 = sum(r20) / len(r20)
            v20 = sum((r - m20) ** 2 for r in r20) / (len(r20) - 1)
            rolling_20d = round(math.sqrt(v20) * math.sqrt(annual_factor) * 100, 2)

        # Downside deviation (only negative returns relative to 0)
        neg_returns = [r for r in returns if r < 0]
        if len(neg_returns) >= 2:
            down_var = sum(r ** 2 for r in neg_returns) / len(returns)
            downside_vol_pct = round(math.sqrt(down_var) * math.sqrt(annual_factor) * 100, 2)
        else:
            downside_vol_pct = round(ann_vol_pct * 0.65, 2)

        # 1-day 95% Value at Risk (parametric + empirical tail check)
        var_95_pct = round(max(0.5, (1.645 * daily_std - mean_r) * 100), 2)
        var_95_amt = round(current_price * (var_95_pct / 100.0), 2)

        # Conditional VaR (Expected Shortfall beyond worst 5%)
        sorted_r = sorted(returns)
        tail_count = max(1, int(len(sorted_r) * 0.05))
        tail_avg = sum(sorted_r[:tail_count]) / tail_count
        cvar_95_pct = round(abs(min(tail_avg, -daily_std * 1.645)) * 100, 2)

        # Annualized Sharpe estimate
        ann_return = mean_r * annual_factor
        ann_vol_dec = max(daily_std * math.sqrt(annual_factor), 0.01)
        sharpe = round((ann_return - risk_free_rate) / ann_vol_dec, 2)

        if ann_vol_pct < 20.0:
            regime = "Low"
        elif ann_vol_pct <= 35.0:
            regime = "Moderate"
        else:
            regime = "Elevated"

        narrative = (
            f"Annualized historical volatility is {ann_vol_pct}% ({regime} regime), "
            f"with a 1-day 95% Value-at-Risk of -{var_95_pct}% and downside deviation of {downside_vol_pct}%."
        )

        return {
            "data_points": len(closes),
            "annualized_volatility_pct": ann_vol_pct,
            "rolling_20d_volatility_pct": rolling_20d,
            "downside_volatility_pct": downside_vol_pct,
            "daily_volatility_pct": round(daily_std * 100, 2),
            "var_95_1day_pct": var_95_pct,
            "var_95_1day_amount": var_95_amt,
            "cvar_95_1day_pct": cvar_95_pct,
            "sharpe_ratio_estimate": sharpe,
            "beta": beta,
            "volatility_regime": regime,
            "narrative": narrative,
        }

    # ------------------------------------------------------------------
    # 2. Maximum Drawdown Calculation
    # ------------------------------------------------------------------
    @staticmethod
    def _compute_maximum_drawdown(
        points: List[Dict[str, Any]], current_price: float
    ) -> Dict[str, Any]:
        if len(points) < 2:
            return {
                "max_drawdown_pct": None,
                "current_drawdown_pct": None,
                "peak_price": None,
                "peak_date": None,
                "trough_price": None,
                "trough_date": None,
                "recovery_status": "Unavailable",
                "drawdown_duration_bars": 0,
                "drawdown_series": [],
                "narrative": "Insufficient historical prices (<2) to compute peak-to-trough drawdown.",
            }

        running_peak = float(points[0]["close"])
        running_peak_date = points[0]["date"]
        running_peak_idx = 0

        max_dd_pct = 0.0
        best_peak_price = running_peak
        best_peak_date = running_peak_date
        best_trough_price = running_peak
        best_trough_date = running_peak_date
        max_dd_duration = 0

        drawdown_series: List[Dict[str, Any]] = []

        for idx, pt in enumerate(points):
            c = float(pt["close"])
            d_str = pt["date"]
            disp_d = pt.get("display_date") or d_str

            if c > running_peak:
                running_peak = c
                running_peak_date = d_str
                running_peak_idx = idx

            dd_pct = ((c - running_peak) / running_peak) * 100.0 if running_peak > 0 else 0.0
            dd_pct_rounded = round(dd_pct, 2)

            if dd_pct < max_dd_pct:
                max_dd_pct = dd_pct
                best_peak_price = running_peak
                best_peak_date = running_peak_date
                best_trough_price = c
                best_trough_date = d_str
                max_dd_duration = idx - running_peak_idx

            drawdown_series.append({
                "date": d_str,
                "display_date": disp_d,
                "close": round(c, 2),
                "drawdown_pct": dd_pct_rounded,
            })

        latest_close = float(points[-1]["close"])
        current_dd_pct = round(((latest_close - running_peak) / running_peak) * 100.0, 2) if running_peak > 0 else 0.0

        if current_dd_pct >= -0.2:
            recovery_status = "At / Near Period Peak"
        elif current_dd_pct > max_dd_pct * 0.5:
            recovery_status = "Partially Recovered"
        else:
            recovery_status = "In Drawdown"

        max_dd_rounded = round(max_dd_pct, 2)
        narrative = (
            f"Maximum peak-to-trough drawdown over the observed window was {max_dd_rounded}% "
            f"(from peak {round(best_peak_price, 2)} on {best_peak_date} to trough {round(best_trough_price, 2)} on {best_trough_date}). "
            f"Current drawdown from period peak is {current_dd_pct}% ({recovery_status})."
        )

        return {
            "max_drawdown_pct": max_dd_rounded,
            "current_drawdown_pct": current_dd_pct,
            "peak_price": round(best_peak_price, 2),
            "peak_date": best_peak_date,
            "trough_price": round(best_trough_price, 2),
            "trough_date": best_trough_date,
            "recovery_status": recovery_status,
            "drawdown_duration_bars": max_dd_duration,
            "drawdown_series": drawdown_series,
            "narrative": narrative,
        }

    # ------------------------------------------------------------------
    # 3. Financial & Sector-Related Risks
    # ------------------------------------------------------------------
    @classmethod
    def _identify_financial_and_sector_risks(
        cls,
        ticker: str,
        market: str,
        sector: str,
        fundamental: Dict[str, Any],
        curr_sym: str,
    ) -> Dict[str, Any]:
        financial_risks: List[Dict[str, str]] = []

        rev_earn = fundamental.get("revenue_and_earnings") or {}
        prof = fundamental.get("profitability") or {}
        debt = fundamental.get("debt_and_stability") or {}
        val = fundamental.get("valuation_ratios") or {}

        # Declining profitability / earnings
        margin_trend = prof.get("margin_trend")
        net_margin = prof.get("net_margin_pct")
        yoy_earn = rev_earn.get("latest_yoy_earnings_growth_pct")
        yoy_rev = rev_earn.get("latest_yoy_revenue_growth_pct")

        if margin_trend == "Compressing":
            financial_risks.append({
                "category": "Declining Profitability",
                "severity": "High",
                "description": (
                    f"Net profit margin is compressing (currently {net_margin if net_margin is not None else 'N/A'}%), "
                    f"indicating rising cost pressures or weaker pricing power."
                ),
            })
        if yoy_earn is not None and yoy_earn < 0:
            financial_risks.append({
                "category": "Earnings Contraction",
                "severity": "High",
                "description": f"Year-over-year net earnings declined by {yoy_earn}%, raising valuation and cash-flow risk.",
            })
        elif net_margin is not None and net_margin < 5.0:
            financial_risks.append({
                "category": "Thin Profit Margins",
                "severity": "Medium",
                "description": f"Net margin of {net_margin}% provides limited buffer against cost shocks or revenue dips.",
            })

        if yoy_rev is not None and yoy_rev < 0:
            financial_risks.append({
                "category": "Revenue Contraction",
                "severity": "High",
                "description": f"Top-line revenue contracted ({yoy_rev}% YoY), signaling demand headwinds.",
            })

        # Leverage & liquidity
        dte = debt.get("debt_to_equity_numeric")
        curr_ratio = debt.get("current_ratio")
        if dte is not None and dte > 1.0:
            financial_risks.append({
                "category": "Elevated Leverage",
                "severity": "High" if dte > 1.5 else "Medium",
                "description": f"Debt-to-Equity ratio is {dte} ({debt.get('stability_rating', 'Leveraged')}), increasing interest sensitivity.",
            })
        if curr_ratio is not None and curr_ratio < 1.1:
            financial_risks.append({
                "category": "Tight Short-Term Liquidity",
                "severity": "High" if curr_ratio < 0.9 else "Medium",
                "description": f"Current ratio of {curr_ratio}x leaves minimal working-capital cushion for short-term obligations.",
            })

        # Cash flow risk
        ocf_status = prof.get("operating_cash_flow_status")
        if ocf_status == "Negative Cash Burn":
            financial_risks.append({
                "category": "Negative Operating Cash Flow",
                "severity": "High",
                "description": "Company is burning cash from operations, increasing reliance on external financing.",
            })

        # Valuation stretch
        pe_num = val.get("pe_numeric")
        if fundamental.get("valuation_status") == "Stretched" or (pe_num is not None and pe_num > 40):
            financial_risks.append({
                "category": "Valuation Compression Risk",
                "severity": "Medium",
                "description": (
                    f"Stock trades at {fundamental.get('pe_ratio', 'N/A')} P/E "
                    f"({fundamental.get('valuation_status', 'Stretched')}), leaving less margin of safety if growth slows."
                ),
            })

        if not financial_risks:
            financial_risks.append({
                "category": "Baseline Earnings & Valuation Risk",
                "severity": "Low",
                "description": (
                    f"No acute balance-sheet distress detected; primary fundamental risk is maintaining current margin "
                    f"and growth expectations priced into {fundamental.get('pe_ratio', 'current')} P/E."
                ),
            })

        # Sector risks
        sec_lower = (sector or "").lower()
        sector_risks: List[Dict[str, str]] = []
        for key, items in cls.SECTOR_RISK_CATALOG.items():
            if key in sec_lower:
                sector_risks.extend(items)
                break
        if not sector_risks:
            sector_risks.append({
                "category": f"{sector} Cyclicality",
                "severity": "Medium",
                "description": f"Operating performance within {sector} remains exposed to competitive intensity and macro demand shifts.",
            })
        else:
            sector_risks = [
                {"category": r["title"], "severity": r["severity"], "description": r["description"]}
                for r in sector_risks
            ]

        # Macro / currency / regulatory market overlay
        if market in ["NSE", "BSE"]:
            sector_risks.append({
                "category": "Indian Macro, INR & FII Flow Risk",
                "severity": "Medium",
                "description": "Foreign institutional (FII) flow reversals, RBI liquidity stance, and INR/USD moves can amplify equity swings.",
            })
        else:
            sector_risks.append({
                "category": "US Rate Policy & Regulatory Risk",
                "severity": "Medium",
                "description": "Federal Reserve rate expectations, Treasury yields, and US/global regulatory rulings affect growth multiples.",
            })

        return {
            "sector": sector,
            "financial_risks": financial_risks,
            "sector_risks": sector_risks,
            "total_risks_identified": len(financial_risks) + len(sector_risks),
        }

    # ------------------------------------------------------------------
    # 4. Detection of Conflicting Findings Across Agents
    # ------------------------------------------------------------------
    @staticmethod
    def _detect_cross_agent_conflicts(
        ticker: str,
        fundamental: Dict[str, Any],
        technical: Dict[str, Any],
        sentiment: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        conflicts: List[Dict[str, Any]] = []

        tech_signal = technical.get("overall_signal", "Mixed Signals")
        tech_positive = tech_signal == "Upward Trend"
        tech_negative = tech_signal == "Downward Trend"

        prof = fundamental.get("profitability") or {}
        rev_earn = fundamental.get("revenue_and_earnings") or {}
        debt = fundamental.get("debt_and_stability") or {}
        fund_health = fundamental.get("health", "Stable & Solid")
        fund_val = fundamental.get("valuation_status", "Fairly Valued")

        declining_profitability = (
            prof.get("margin_trend") == "Compressing"
            or (rev_earn.get("latest_yoy_earnings_growth_pct") is not None and rev_earn["latest_yoy_earnings_growth_pct"] < 0)
            or (prof.get("net_margin_pct") is not None and prof["net_margin_pct"] < 5.0)
        )
        weak_fundamentals = (
            declining_profitability
            or fund_health == "Leveraged / Watch"
            or fund_val == "Stretched"
            or prof.get("operating_cash_flow_status") == "Negative Cash Burn"
        )
        strong_fundamentals = (
            fund_val == "Undervalued"
            or (fund_health in ["Exceptional", "Stable & Solid"] and not declining_profitability and fund_val != "Stretched")
        )

        # Case 1 (Core Example): Positive Technical vs. Declining Profitability / Weak Fundamentals
        if tech_positive and declining_profitability:
            conflicts.append({
                "id": "TECH_VS_FUND_PROFITABILITY",
                "title": "Technical Momentum vs. Declining Profitability",
                "severity": "High",
                "agents_involved": ["Technical Agent", "Fundamental Agent"],
                "description": (
                    f"Technical analysis on {ticker} shows an Upward Trend, but Fundamental analysis identifies "
                    f"declining profitability (margin trend: {prof.get('margin_trend', 'N/A')}, "
                    f"YoY earnings growth: {rev_earn.get('latest_yoy_earnings_growth_pct', 'N/A')}%). "
                    f"Price momentum may outpace deteriorating earnings durability."
                ),
            })
        elif tech_positive and weak_fundamentals:
            conflicts.append({
                "id": "TECH_VS_FUND_VALUATION",
                "title": "Bullish Technicals vs. Fundamental Risk / Stretched Valuation",
                "severity": "Medium",
                "agents_involved": ["Technical Agent", "Fundamental Agent"],
                "description": (
                    f"Technical analysis signals an Upward Trend on {ticker}, whereas Fundamental analysis flags "
                    f"'{fund_val}' valuation and '{fund_health}' balance-sheet/cash-flow metrics "
                    f"(D/E: {debt.get('debt_to_equity', 'N/A')})."
                ),
            })

        # Case 2: Bearish Technical vs. Undervalued / Strong Fundamentals
        if tech_negative and strong_fundamentals:
            conflicts.append({
                "id": "FUND_VS_TECH_DOWNTREND",
                "title": "Solid Fundamentals vs. Downward Technical Trend",
                "severity": "Medium",
                "agents_involved": ["Fundamental Agent", "Technical Agent"],
                "description": (
                    f"Fundamental analysis views {ticker} as '{fund_val}' with '{fund_health}' fundamentals, "
                    f"but Technical indicators register a Downward Trend—signaling potential near-term timing or falling-knife risk."
                ),
            })

        # Case 3: Sentiment vs. Technical or Fundamental
        sent_overall = sentiment.get("overall_sentiment", "Neutral")
        if sent_overall == "Positive" and (tech_negative or declining_profitability):
            against = "Downward Technical Trend" if tech_negative else "declining fundamental profitability"
            conflicts.append({
                "id": "SENTIMENT_VS_HARD_DATA",
                "title": "Optimistic News Sentiment vs. Cautionary Signals",
                "severity": "Medium",
                "agents_involved": ["News & Sentiment Agent", "Technical Agent" if tech_negative else "Fundamental Agent"],
                "description": (
                    f"News & Sentiment Agent registers a Positive tone ({sentiment.get('sentiment_score', 'N/A')}), "
                    f"conflicting with {against}."
                ),
            })
        elif sent_overall == "Negative" and (tech_positive or fund_val == "Undervalued"):
            conflicts.append({
                "id": "NEGATIVE_NEWS_VS_BULLISH_MODELS",
                "title": "Negative News Sentiment vs. Constructive Price/Valuation Models",
                "severity": "Medium",
                "agents_involved": ["News & Sentiment Agent", "Technical Agent" if tech_positive else "Fundamental Agent"],
                "description": (
                    f"News & Sentiment Agent flags a Negative headline tone ({sentiment.get('sentiment_score', 'N/A')}) "
                    f"that could undermine constructive technical or valuation readings."
                ),
            })

        # Case 4: Internal contradictions flagged by News & Sentiment Agent
        news_conflicts = sentiment.get("conflicts_and_uncertainties") or []
        if news_conflicts:
            conflicts.append({
                "id": "INTERNAL_NEWS_CONFLICTS",
                "title": "Conflicting or Unverified News Coverage",
                "severity": "Low" if len(news_conflicts) == 1 else "Medium",
                "agents_involved": ["News & Sentiment Agent"],
                "description": (
                    f"News & Sentiment Agent identified {len(news_conflicts)} conflicting or unconfirmed media signal(s) "
                    f"(e.g., {news_conflicts[0].get('type', 'Divergence')})."
                ),
            })

        return conflicts

    # ------------------------------------------------------------------
    # 5. Missing or Outdated Information Detection
    # ------------------------------------------------------------------
    @staticmethod
    def _identify_missing_and_outdated_info(
        ohlcv: Dict[str, Any],
        points: List[Dict[str, Any]],
        fundamental: Dict[str, Any],
        technical: Dict[str, Any],
        sentiment: Dict[str, Any],
        profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        items: List[Dict[str, str]] = []

        # OHLCV coverage & freshness
        if len(points) < 20:
            items.append({
                "area": "Market Price History",
                "status": "Missing / Insufficient",
                "detail": f"Only {len(points)} price bar(s) available; minimum 20–50 bars needed for stable volatility and moving-average estimates.",
            })
        elif len(points) < 200:
            items.append({
                "area": "Long-Term Price Indicators",
                "status": "Partial",
                "detail": f"Series has {len(points)} bars; 200-bar long-term averages (SMA 200 / EMA 200) cannot be computed.",
            })

        if points:
            last_date_str = points[-1].get("date")
            try:
                last_dt = datetime.strptime(last_date_str, "%Y-%m-%d")
                age_days = (datetime.utcnow() - last_dt).days
                if age_days > 7:
                    items.append({
                        "area": "Market Price Freshness",
                        "status": "Outdated",
                        "detail": f"Latest OHLCV bar is dated {last_date_str} ({age_days} days old), so intraday/recent shocks may be missing.",
                    })
            except Exception:
                items.append({
                    "area": "Market Price Dates",
                    "status": "Uncertain",
                    "detail": "Latest OHLCV date format could not be verified for recency.",
                })

        ohlcv_source = ohlcv.get("data_source", "")
        if "Calibrated" in ohlcv_source:
            items.append({
                "area": "Market Data Feed",
                "status": "Fallback / Non-Live",
                "detail": f"OHLCV feed used '{ohlcv_source}' rather than a live exchange feed.",
            })

        val_report = ohlcv.get("validation") or {}
        if val_report.get("quality_score", 100.0) < 100.0:
            items.append({
                "area": "OHLCV Data Integrity",
                "status": "Repaired Anomalies",
                "detail": (
                    f"Data validation score is {val_report.get('quality_score')}% "
                    f"({val_report.get('missing_values_handled', 0)} missing, "
                    f"{val_report.get('duplicate_dates_removed', 0)} duplicates, "
                    f"{val_report.get('inconsistencies_corrected', 0)} bound fixes)."
                ),
            })

        # Fundamental completeness & inconsistencies
        audit = fundamental.get("data_quality_audit") or {}
        if audit.get("has_missing_data") or not audit.get("is_consistent", True):
            items.append({
                "area": "Financial Statements",
                "status": "Missing / Inconsistent",
                "detail": (
                    f"Fundamental completeness is {audit.get('completeness_score_pct', 0)}% with "
                    f"{len(audit.get('missing_fields', []))} missing field(s) and "
                    f"{len(audit.get('inconsistencies_found', []))} accounting inconsistency issue(s)."
                ),
            })
        if fundamental.get("valuation_status") == "Insufficient Data":
            items.append({
                "area": "Valuation Multiples",
                "status": "Missing",
                "detail": "Required EPS or profile inputs are missing, preventing reliable P/E valuation.",
            })

        # News & announcements uncertainty
        news_conflicts = sentiment.get("conflicts_and_uncertainties") or []
        uncertain_news = [c for c in news_conflicts if "Uncertain" in c.get("type", "")]
        if uncertain_news:
            items.append({
                "area": "News & Announcements",
                "status": "Uncertain / Unverified",
                "detail": f"{len(uncertain_news)} news item(s) flagged for speculative phrasing or missing publication date/URL.",
            })
        if (sentiment.get("total_items_analyzed") or 0) == 0:
            items.append({
                "area": "News Coverage",
                "status": "Missing",
                "detail": "No recent news or official announcements were retrieved for sentiment validation.",
            })

        if not profile.get("sector") or not profile.get("market_cap"):
            items.append({
                "area": "Company Profile Metadata",
                "status": "Incomplete",
                "detail": "Sector or market capitalization metadata is missing from the company profile.",
            })

        return {
            "has_gaps": len(items) > 0,
            "gap_count": len(items),
            "items": items,
            "summary": (
                "All primary market, fundamental, and sentiment inputs are present and current."
                if not items
                else f"Identified {len(items)} missing, fallback, uncertain, or outdated information signal(s)."
            ),
        }

    # ------------------------------------------------------------------
    # 6. Alternative Scenarios Analysis
    # ------------------------------------------------------------------
    @staticmethod
    def _build_alternative_scenarios(
        ticker: str,
        current_price: float,
        curr_sym: str,
        volatility_analysis: Dict[str, Any],
        drawdown_analysis: Dict[str, Any],
        fundamental: Dict[str, Any],
        technical: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        ann_vol = volatility_analysis.get("annualized_volatility_pct") or 24.0
        half_yr_sigma = max(0.06, min(0.32, (ann_vol / 100.0) * math.sqrt(0.5)))

        dcf_raw = fundamental.get("dcf_fair_value")
        try:
            dcf_val = float(dcf_raw) if dcf_raw and dcf_raw != "N/A" else current_price * 1.10
        except (ValueError, TypeError):
            dcf_val = current_price * 1.10

        tech_sig = technical.get("overall_signal", "Mixed Signals")
        bull_prob = 35 if tech_sig == "Upward Trend" else 25
        bear_prob = 35 if tech_sig == "Downward Trend" else 25
        base_prob = 100 - bull_prob - bear_prob

        bull_target = round(max(current_price * (1.0 + half_yr_sigma * 1.15), dcf_val * 1.06), 2)
        base_target = round((current_price * 1.04 + dcf_val) / 2.0, 2)
        max_dd_abs = abs(drawdown_analysis.get("max_drawdown_pct") or (half_yr_sigma * 100)) / 100.0
        bear_drop = max(half_yr_sigma * 0.95, min(0.35, max_dd_abs * 1.05))
        bear_target = round(current_price * (1.0 - bear_drop), 2)

        def _pct(target: float) -> str:
            diff = round(((target - current_price) / current_price) * 100, 1) if current_price > 0 else 0.0
            return f"{'+' if diff >= 0 else ''}{diff}%"

        return [
            {
                "scenario": "Bull Case",
                "probability_pct": bull_prob,
                "target_price": bull_target,
                "target_display": f"{curr_sym}{bull_target:,.2f}",
                "implied_return": _pct(bull_target),
                "drivers": (
                    f"Margin expansion, earnings beat above consensus, and sustained breakout above technical resistance for {ticker}."
                ),
            },
            {
                "scenario": "Base Case",
                "probability_pct": base_prob,
                "target_price": base_target,
                "target_display": f"{curr_sym}{base_target:,.2f}",
                "implied_return": _pct(base_target),
                "drivers": (
                    f"In-line revenue/earnings trajectory and range-bound valuation near DCF estimate ({curr_sym}{round(dcf_val, 2)})."
                ),
            },
            {
                "scenario": "Bear / Stress Case",
                "probability_pct": bear_prob,
                "target_price": bear_target,
                "target_display": f"{curr_sym}{bear_target:,.2f}",
                "implied_return": _pct(bear_target),
                "drivers": (
                    f"Profitability compression, regulatory or sector headwinds, and volatility-driven retest of historical drawdown bounds."
                ),
            },
        ]

    # ------------------------------------------------------------------
    # 7. Overall Risk Rating, Reliability & Uncertainty/Limitations
    # ------------------------------------------------------------------
    @staticmethod
    def _compute_overall_risk_rating(
        volatility_analysis: Dict[str, Any],
        drawdown_analysis: Dict[str, Any],
        financial_and_sector_risks: Dict[str, Any],
        conflicting_findings: List[Dict[str, Any]],
    ) -> tuple[str, int]:
        score = 35
        ann_vol = volatility_analysis.get("annualized_volatility_pct")
        beta = volatility_analysis.get("beta") or 1.0
        max_dd = abs(drawdown_analysis.get("max_drawdown_pct") or 0.0)

        if ann_vol is not None:
            if ann_vol > 35:
                score += 20
            elif ann_vol >= 20:
                score += 10
        if beta > 1.2:
            score += 12
        elif beta >= 0.95:
            score += 5
        if max_dd > 20:
            score += 15
        elif max_dd > 10:
            score += 8

        high_fin = sum(
            1
            for r in financial_and_sector_risks.get("financial_risks", [])
            if r.get("severity") == "High"
        )
        score += high_fin * 8
        score += sum(8 if c.get("severity") == "High" else 4 for c in conflicting_findings)

        score = max(15, min(95, score))
        rating = "Low" if score < 42 else ("Moderate" if score <= 66 else "Elevated")
        return rating, score

    @staticmethod
    def _evaluate_reliability_and_limitations(
        ticker: str,
        market: str,
        period: str,
        volatility_analysis: Dict[str, Any],
        conflicting_findings: List[Dict[str, Any]],
        missing_and_outdated: Dict[str, Any],
        ohlcv: Dict[str, Any],
    ) -> tuple[Dict[str, Any], List[str]]:
        rel_score = 96.0

        for c in conflicting_findings:
            sev = c.get("severity")
            rel_score -= 10.0 if sev == "High" else (5.0 if sev == "Medium" else 2.5)

        for gap in missing_and_outdated.get("items", []):
            status = gap.get("status", "")
            if "Missing" in status or "Outdated" in status:
                rel_score -= 9.0
            elif "Fallback" in status or "Uncertain" in status:
                rel_score -= 6.0
            else:
                rel_score -= 3.5

        ann_vol = volatility_analysis.get("annualized_volatility_pct")
        if ann_vol is not None and ann_vol > 35:
            rel_score -= 6.0

        rel_score = round(max(20.0, min(98.0, rel_score)), 1)
        if rel_score >= 80:
            rel_rating = "High Reliability"
        elif rel_score >= 58:
            rel_rating = "Moderate Reliability"
        else:
            rel_rating = "Low Reliability / High Uncertainty"

        limitations = [
            f"Historical volatility ({ann_vol if ann_vol is not None else 'N/A'}%) and maximum drawdown reflect past {period} trading behavior on {market} and do not guarantee future downside bounds.",
            "Alternative scenarios and Value-at-Risk (VaR) assume normal-to-historical return distributions and can underestimate sudden tail events or gap openings.",
            f"Data provenance check: OHLCV source is '{ohlcv.get('data_source', 'Unknown')}'; calibrated/model inputs are used when live exchange or regulatory APIs are unavailable.",
        ]
        if conflicting_findings:
            limitations.append(
                f"Cross-agent disagreement ({len(conflicting_findings)} conflict(s) detected) lowers composite conviction—investors should verify conflicting fundamentals vs. price action before acting."
            )
        if missing_and_outdated.get("has_gaps"):
            limitations.append(
                f"{missing_and_outdated['gap_count']} missing, partial, unverified, or outdated data item(s) reduce analytical precision."
            )

        return (
            {
                "reliability_score_pct": rel_score,
                "reliability_rating": rel_rating,
                "conflict_count": len(conflicting_findings),
                "data_gap_count": missing_and_outdated.get("gap_count", 0),
                "explanation": (
                    f"Combined multi-agent research for {ticker} carries a {rel_rating} rating ({rel_score}%), "
                    f"accounting for {len(conflicting_findings)} inter-agent conflict(s) and "
                    f"{missing_and_outdated.get('gap_count', 0)} data completeness/freshness flag(s)."
                ),
            },
            limitations,
        )

    @staticmethod
    def _compute_stop_loss(
        current_price: float,
        volatility_analysis: Dict[str, Any],
        drawdown_analysis: Dict[str, Any],
    ) -> float:
        daily_vol_pct = volatility_analysis.get("daily_volatility_pct") or 2.0
        # 2.5x daily volatility stop band, clamped between 4% and 12%
        stop_pct = max(0.04, min(0.12, (daily_vol_pct * 2.5) / 100.0))
        return round(current_price * (1.0 - stop_pct), 2)
