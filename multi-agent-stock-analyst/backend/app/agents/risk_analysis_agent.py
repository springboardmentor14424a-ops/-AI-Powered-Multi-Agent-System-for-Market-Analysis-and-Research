import difflib
import re
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.market_utils import resolve_ticker
from app.agents.technical_analysis_agent import technical_agent, make_json_safe
from app.agents.fundamental_agent import fundamental_agent
from app.agents.news_sentiment_analysis import news_agent

router = APIRouter(
    prefix="/risk",
    tags=["Risk Analysis"]
)

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

CACHE_TTL_SECONDS = 300
_CACHE = {}

TRADING_DAYS = 252
SCENARIO_HORIZON_DAYS = 63          # about 3 months of trading days
STALE_PRICE_DAYS = 5                # calendar days (allows weekends/holidays)
STALE_NEWS_DAYS = 14

# General, non-data-driven risk themes per sector (Yahoo sector names).
# These are labelled as general considerations in the response.
SECTOR_RISKS = {
    "Energy": [
        "Crude oil and gas price swings directly affect revenue and margins.",
        "Government pricing, tax and export policy changes.",
        "Energy-transition pressure on long-term demand and capital spending.",
    ],
    "Technology": [
        "Currency movements (revenue mostly in foreign currency).",
        "Dependence on a few large clients and global IT spending cycles.",
        "Wage inflation and attrition squeezing margins.",
    ],
    "Financial Services": [
        "Credit quality: rising bad loans reduce profits.",
        "Interest rate changes affect margins and valuations.",
        "Tighter regulation or capital requirements (RBI, SEBI).",
    ],
    "Consumer Cyclical": [
        "Demand falls quickly when consumer spending slows.",
        "Input cost inflation and discounting pressure on margins.",
    ],
    "Consumer Defensive": [
        "Rising raw material and packaging costs.",
        "Rural demand slowdowns and competition from private labels.",
    ],
    "Healthcare": [
        "Regulatory inspections and drug approval delays.",
        "Pricing controls and patent expiries.",
    ],
    "Industrials": [
        "Order-book and government capital-spending cycles.",
        "Commodity costs and working-capital strain.",
    ],
    "Basic Materials": [
        "Global commodity price cycles and import competition.",
        "High capital intensity and environmental regulation.",
    ],
    "Utilities": [
        "Tariff regulation and delayed payments from distribution companies.",
        "High debt and sensitivity to interest rates.",
    ],
    "Communication Services": [
        "Heavy capital spending (spectrum, network rollout).",
        "Intense price competition and regulatory changes.",
    ],
    "Real Estate": [
        "Sensitivity to interest rates and housing demand.",
        "Project delays, approvals and high leverage.",
    ],
}

# Sectors where high debt/low interest coverage are normal, so those
# ratio checks are not meaningful.
LEVERAGE_EXEMPT_SECTORS = {"Financial Services"}

COMPANY_SUFFIXES = re.compile(
    r"\b(limited|ltd|inc|incorporated|corporation|corp|company|co|plc|pvt|private)\b"
)


class RiskAnalysisAgent:

    # ---------------------------------------------
    # 1. HELPERS
    # ---------------------------------------------
    @staticmethod
    def _issue(name, severity, detail, source):
        return {
            "name": name,
            "severity": severity,
            "detail": detail,
            "source": source,
        }

    @staticmethod
    def _normalize_name(name):
        text = str(name or "").lower().replace("&", " and ")
        text = re.sub(r"[^a-z0-9 ]", " ", text)
        text = COMPANY_SUFFIXES.sub(" ", text)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _safe_run(name, function, errors):
        try:
            return function()
        except Exception as e:
            errors[name] = str(e)
            print(f"Risk agent: {name} agent failed:", str(e))
            return None

    # ---------------------------------------------
    # 2. FETCH PRICE HISTORY AND COMPANY INFO
    # ---------------------------------------------
    def fetch_prices(self, yahoo_ticker, period):
        stock = yf.Ticker(yahoo_ticker)

        history = stock.history(period=period, interval="1d")

        if history.empty:
            raise ValueError("Historical stock data not found.")

        close = (
            history["Close"]
            .replace([np.inf, -np.inf], np.nan)
            .dropna()
            .sort_index()
        )

        if len(close) < 60:
            raise ValueError(
                "At least 60 trading days of price history are required."
            )

        try:
            info = stock.info or {}
        except Exception as e:
            print("Risk agent: company info unavailable:", str(e))
            info = {}

        return close, info

    # ---------------------------------------------
    # 3. HISTORICAL VOLATILITY ANALYSIS
    # ---------------------------------------------
    def analyze_volatility(self, close):
        returns = close.pct_change().dropna()

        annual = float(returns.std() * np.sqrt(TRADING_DAYS) * 100)

        if annual < 20:
            level = "Low"
        elif annual < 40:
            level = "Moderate"
        else:
            level = "High"

        rolling = (
            returns.rolling(30).std() * np.sqrt(TRADING_DAYS) * 100
        ).dropna()

        current_30d = float(rolling.iloc[-1]) if not rolling.empty else None
        average_30d = float(rolling.mean()) if not rolling.empty else None

        if current_30d is None or average_30d in (None, 0):
            trend = "Insufficient Data"
        elif current_30d > average_30d * 1.2:
            trend = "Rising"
        elif current_30d < average_30d * 0.8:
            trend = "Falling"
        else:
            trend = "Stable"

        worst_day_date = returns.idxmin()

        return {
            "annualized_volatility": round(annual, 2),
            "level": level,
            "current_30d_volatility": (
                round(current_30d, 2) if current_30d is not None else None
            ),
            "average_30d_volatility": (
                round(average_30d, 2) if average_30d is not None else None
            ),
            "trend": trend,
            "worst_day_return": round(float(returns.min() * 100), 2),
            "worst_day_date": worst_day_date.strftime("%Y-%m-%d"),
            "value_at_risk_95": round(
                float(-np.percentile(returns, 5) * 100), 2
            ),
            "excess_kurtosis": round(float(returns.kurt()), 2),
            "observations": int(len(returns)),
        }

    # ---------------------------------------------
    # 4. MAXIMUM DRAWDOWN
    # ---------------------------------------------
    def analyze_drawdown(self, close):
        running_max = close.cummax()
        drawdown = close / running_max - 1

        max_drawdown = float(drawdown.min())
        trough_date = drawdown.idxmin()
        peak_date = close.loc[:trough_date].idxmax()
        peak_price = float(close.loc[peak_date])

        after_trough = close.loc[trough_date:]
        recovered = after_trough[after_trough >= peak_price]

        recovery_date = recovered.index[0] if not recovered.empty else None

        step = max(1, -(-len(drawdown) // 150))
        sampled = drawdown.iloc[::step]

        if drawdown.index[-1] not in sampled.index:
            sampled = pd.concat([sampled, drawdown.iloc[[-1]]])

        series = [
            {
                "date": date.strftime("%Y-%m-%d"),
                "drawdown": round(float(value * 100), 2),
            }
            for date, value in sampled.items()
        ]

        return {
            "max_drawdown": round(max_drawdown * 100, 2),
            "peak_date": peak_date.strftime("%Y-%m-%d"),
            "trough_date": trough_date.strftime("%Y-%m-%d"),
            "recovery_date": (
                recovery_date.strftime("%Y-%m-%d") if recovery_date is not None
                else None
            ),
            "recovered": recovery_date is not None,
            "days_peak_to_trough": int((trough_date - peak_date).days),
            "current_drawdown": round(float(drawdown.iloc[-1] * 100), 2),
            "series": series,
        }

    # ---------------------------------------------
    # 5. RESOLVE COMPANY NAME FOR THE FUNDAMENTAL DATASET
    # ---------------------------------------------
    def resolve_company(self, ticker, info, override):
        names = (
            fundamental_agent.financial_df["Company"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        lookup = {self._normalize_name(n): n for n in names}

        candidates = [
            override,
            info.get("longName"),
            info.get("shortName"),
            ticker,
        ]

        for candidate in candidates:
            key = self._normalize_name(candidate)

            if key and key in lookup:
                return lookup[key]

        for candidate in candidates:
            key = self._normalize_name(candidate)

            if not key:
                continue

            match = difflib.get_close_matches(
                key, list(lookup.keys()), n=1, cutoff=0.88
            )

            if match:
                return lookup[match[0]]

        return None

    # ---------------------------------------------
    # 6. SIGNALS FROM EACH AGENT
    # ---------------------------------------------
    @staticmethod
    def technical_signal(technical):
        indicators = technical.get("indicators", {})

        trend = technical.get("trend")
        macd = indicators.get("macd_status")
        rsi = indicators.get("rsi_status")

        score = 0.0

        if trend == "Uptrend":
            score += 1
        elif trend == "Downtrend":
            score -= 1

        if macd == "Bullish":
            score += 1
        elif macd == "Bearish":
            score -= 1

        if rsi == "Oversold":
            score += 0.5
        elif rsi == "Overbought":
            score -= 0.5

        if score >= 1:
            signal = "Bullish"
        elif score <= -1:
            signal = "Bearish"
        else:
            signal = "Neutral"

        return {
            "signal": signal,
            "reason": (
                f"Trend: {trend}; MACD: {macd}; RSI: {rsi}."
            ),
            "mixed": (
                (trend == "Uptrend" and macd == "Bearish")
                or (trend == "Downtrend" and macd == "Bullish")
            ),
        }

    @staticmethod
    def fundamental_signal(fundamental):
        decline = fundamental["decline_probability"]

        if decline >= 60:
            signal = "Bearish"
        elif decline <= 40:
            signal = "Bullish"
        else:
            signal = "Neutral"

        return {
            "signal": signal,
            "reason": (
                f"{fundamental['model_name']} estimates a {decline:.1f}% "
                f"probability of profit decline "
                f"(financial year {fundamental['financial_year']})."
            ),
        }

    @staticmethod
    def news_signal(news):
        overall = news["overall"]

        mapping = {
            "Positive": "Bullish",
            "Negative": "Bearish",
        }

        return {
            "signal": mapping.get(overall["sentiment"], "Neutral"),
            "reason": (
                f"{overall['positive']} positive, {overall['negative']} "
                f"negative and {overall['neutral']} neutral articles "
                f"({overall['sentiment']} overall)."
            ),
        }

    # ---------------------------------------------
    # 7. FINANCIAL RISKS (fundamental data)
    # ---------------------------------------------
    def financial_risks(self, fundamental, sector):
        risks = []

        if fundamental is None:
            return risks

        metrics = fundamental.get("financial_metrics", {})
        source = "Fundamental data"

        decline = fundamental["decline_probability"]

        if decline >= 60:
            risks.append(self._issue(
                "Profit decline expected", "High",
                f"The model gives a {decline:.1f}% probability of lower "
                "net profit next year.", source))
        elif decline > 40:
            risks.append(self._issue(
                "Uncertain profit outlook", "Medium",
                f"The model's profit-decline probability is {decline:.1f}%, "
                "close to a coin flip.", source))

        net_profit = metrics.get("Net profit")

        if net_profit is not None and net_profit < 0:
            risks.append(self._issue(
                "Net loss", "High",
                "The latest financial year shows a net loss.", source))

        cash_flow = metrics.get("Cash from Operating Activity")

        if cash_flow is not None and cash_flow < 0:
            risks.append(self._issue(
                "Negative operating cash flow", "Medium",
                "Operations consumed more cash than they generated.",
                source))

        roe = metrics.get("ROE")

        if roe is not None and roe < 0:
            risks.append(self._issue(
                "Negative return on equity", "Medium",
                "The company is destroying shareholder value.", source))

        if sector in LEVERAGE_EXEMPT_SECTORS:
            risks.append(self._issue(
                "Leverage ratios not assessed", "Low",
                f"Debt-to-equity and interest coverage are not meaningful "
                f"for {sector} companies, so they were skipped.", source))
            return risks

        debt_to_equity = metrics.get("Debt_to_Equity")

        if debt_to_equity is not None:
            if debt_to_equity > 2:
                risks.append(self._issue(
                    "Very high leverage", "High",
                    f"Debt-to-equity is {debt_to_equity:.2f} (above 2).",
                    source))
            elif debt_to_equity > 1:
                risks.append(self._issue(
                    "Elevated leverage", "Medium",
                    f"Debt-to-equity is {debt_to_equity:.2f} (above 1).",
                    source))

        coverage = metrics.get("Interest_Coverage")

        if coverage is not None:
            if coverage < 1.5:
                risks.append(self._issue(
                    "Weak interest coverage", "High",
                    f"Interest coverage is {coverage:.2f}, so earnings barely "
                    "cover interest payments.", source))
            elif coverage < 3:
                risks.append(self._issue(
                    "Thin interest coverage", "Medium",
                    f"Interest coverage is {coverage:.2f} (below 3).",
                    source))

        return risks

    # ---------------------------------------------
    # 8. SECTOR RISKS
    # ---------------------------------------------
    def sector_risks(self, info):
        sector = info.get("sector")
        industry = info.get("industry")
        beta = info.get("beta")

        items = SECTOR_RISKS.get(sector, [])

        market_sensitivity = None

        if isinstance(beta, (int, float)) and np.isfinite(beta):
            if beta > 1.3:
                market_sensitivity = (
                    f"Beta is {beta:.2f}: the stock tends to move much more "
                    "than the market."
                )
            elif beta > 1.0:
                market_sensitivity = (
                    f"Beta is {beta:.2f}: slightly more volatile than the "
                    "market."
                )
            else:
                market_sensitivity = (
                    f"Beta is {beta:.2f}: not more volatile than the market."
                )

        return {
            "sector": sector,
            "industry": industry,
            "beta": round(float(beta), 2) if market_sensitivity else None,
            "market_sensitivity": market_sensitivity,
            "general_risks": items,
            "note": (
                "These are general risk themes for the sector, not "
                "findings computed from this company's data."
                if items else
                "Sector information was not available from Yahoo Finance."
            ),
        }

    # ---------------------------------------------
    # 9. NEWS-DERIVED RISKS
    # ---------------------------------------------
    def news_risks(self, news):
        risks = []

        if news is None:
            return risks

        for article in news["articles"]:
            if article["sentiment"] == "Negative":
                risks.append(self._issue(
                    article["primary_event"]
                    if article["primary_event"] != "General"
                    else "Negative news",
                    "Medium",
                    article["title"],
                    f"News ({article['source']})",
                ))

            elif (
                article["primary_event"] in ("Regulatory", "Legal")
                and article["sentiment"] != "Positive"
            ):
                risks.append(self._issue(
                    article["primary_event"],
                    "Medium",
                    article["title"],
                    f"News ({article['source']})",
                ))

        return risks[:6]

    # ---------------------------------------------
    # 10. CONFLICTS ACROSS AGENTS
    # ---------------------------------------------
    def detect_conflicts(self, signals, technical_info, news):
        conflicts = []

        labels = {
            "technical": "Technical analysis",
            "fundamental": "Fundamental analysis",
            "news": "News sentiment",
        }

        pairs = [
            ("technical", "fundamental"),
            ("technical", "news"),
            ("fundamental", "news"),
        ]

        for first, second in pairs:
            a = signals.get(first)
            b = signals.get(second)

            if not a or not b:
                continue

            if {a["signal"], b["signal"]} == {"Bullish", "Bearish"}:
                conflicts.append({
                    "agents": [labels[first], labels[second]],
                    "severity": "High",
                    "message": (
                        f"{labels[first]} is {a['signal'].lower()} but "
                        f"{labels[second]} is {b['signal'].lower()}. "
                        "The findings disagree and should not be averaged away."
                    ),
                    "details": [
                        f"{labels[first]}: {a['reason']}",
                        f"{labels[second]}: {b['reason']}",
                    ],
                })

        # Mixed signals inside the technical agent
        if technical_info and technical_info.get("mixed"):
            conflicts.append({
                "agents": [labels["technical"]],
                "severity": "Low",
                "message": (
                    "The technical trend and MACD momentum point in "
                    "opposite directions."
                ),
                "details": [technical_info["reason"]],
            })

        # Conflicting reports inside the news agent
        if news:
            for item in news.get("conflicts", []):
                conflicts.append({
                    "agents": [labels["news"]],
                    "severity": "Medium",
                    "message": item["message"],
                    "details": (
                        [f"Positive: {h}" for h in item["positive_headlines"]]
                        + [f"Negative: {h}" for h in item["negative_headlines"]]
                    ),
                })

        directional = [
            s["signal"] for s in signals.values()
            if s["signal"] != "Neutral"
        ]

        if len(signals) < 2:
            agreement = "Insufficient data"
        elif any(c["severity"] == "High" for c in conflicts):
            agreement = "Conflicting"
        elif len(directional) >= 2 and len(set(directional)) == 1:
            agreement = "Aligned"
        else:
            agreement = "Partially aligned"

        return conflicts, agreement

    # ---------------------------------------------
    # 11. MISSING AND OUTDATED INFORMATION
    # ---------------------------------------------
    def data_quality(self, close, fundamental, news, errors, company_found):
        now = datetime.now(timezone.utc)
        items = []

        # Price data
        last_price_date = close.index[-1]
        age_days = (
            now.date() - last_price_date.date()
        ).days

        if age_days > STALE_PRICE_DAYS:
            items.append({
                "agent": "Technical / price data",
                "status": "Outdated",
                "severity": "Medium",
                "message": (
                    f"The latest price is from "
                    f"{last_price_date.strftime('%Y-%m-%d')} "
                    f"({age_days} days old)."
                ),
            })
        else:
            items.append({
                "agent": "Technical / price data",
                "status": "OK",
                "severity": "Low",
                "message": (
                    f"Latest price is from "
                    f"{last_price_date.strftime('%Y-%m-%d')}."
                ),
            })

        if "technical" in errors:
            items.append({
                "agent": "Technical analysis",
                "status": "Missing",
                "severity": "High",
                "message": f"Technical analysis failed: {errors['technical']}",
            })

        # Fundamental data
        if fundamental is not None:
            year = fundamental["financial_year"]
            age = now.year - year

            if age >= 2:
                items.append({
                    "agent": "Fundamental data",
                    "status": "Outdated",
                    "severity": "High",
                    "message": (
                        f"The latest financial data is for {year}, which is "
                        f"{age} years old. The profit-decline prediction may "
                        "not reflect current conditions."
                    ),
                })
            elif age == 1:
                items.append({
                    "agent": "Fundamental data",
                    "status": "Possibly outdated",
                    "severity": "Medium",
                    "message": (
                        f"The latest financial data is for {year}. Newer "
                        "annual results may already be published."
                    ),
                })
            else:
                items.append({
                    "agent": "Fundamental data",
                    "status": "OK",
                    "severity": "Low",
                    "message": f"Financial data is for {year}.",
                })

            missing = [
                key for key, value in
                fundamental.get("financial_metrics", {}).items()
                if value is None
            ]

            if missing:
                items.append({
                    "agent": "Fundamental data",
                    "status": "Incomplete",
                    "severity": "Medium",
                    "message": (
                        "These metrics are missing for the latest year: "
                        + ", ".join(missing) + "."
                    ),
                })

        elif not company_found:
            items.append({
                "agent": "Fundamental data",
                "status": "Missing",
                "severity": "High",
                "message": (
                    "This company was not found in the fundamental dataset, "
                    "so profit-decline risk could not be assessed."
                ),
            })
        else:
            items.append({
                "agent": "Fundamental data",
                "status": "Missing",
                "severity": "High",
                "message": (
                    "Fundamental analysis failed: "
                    f"{errors.get('fundamental', 'unknown error')}"
                ),
            })

        # News data
        if news is not None:
            articles = news["articles"]

            if not articles:
                items.append({
                    "agent": "News",
                    "status": "Missing",
                    "severity": "Medium",
                    "message": "No recent news was found.",
                })
            else:
                dates = [
                    datetime.fromisoformat(a["published_at"])
                    for a in articles if a.get("published_at")
                ]

                if dates:
                    newest_age = (now - max(dates)).days

                    if newest_age > STALE_NEWS_DAYS:
                        items.append({
                            "agent": "News",
                            "status": "Outdated",
                            "severity": "Medium",
                            "message": (
                                f"The newest article is {newest_age} days "
                                "old."
                            ),
                        })
                    else:
                        items.append({
                            "agent": "News",
                            "status": "OK",
                            "severity": "Low",
                            "message": (
                                f"{len(articles)} articles; newest is "
                                f"{newest_age} day(s) old."
                            ),
                        })

                if not news["official_announcements"]:
                    items.append({
                        "agent": "News",
                        "status": "Incomplete",
                        "severity": "Low",
                        "message": (
                            "No official company announcements were "
                            "available, so news is mostly third-party."
                        ),
                    })
        else:
            items.append({
                "agent": "News",
                "status": "Missing",
                "severity": "Medium",
                "message": (
                    "News analysis failed: "
                    f"{errors.get('news', 'unknown error')}"
                ),
            })

        return items

    # ---------------------------------------------
    # 12. ALTERNATIVE SCENARIOS
    # ---------------------------------------------
    def build_scenarios(self, price, volatility, drawdown, signals,
                        fundamental, news):
        sigma = (
            volatility["annualized_volatility"] / 100
            * np.sqrt(SCENARIO_HORIZON_DAYS / TRADING_DAYS)
        )

        def level(move):
            return round(price * (1 + move), 2)

        bull_drivers = []
        bear_drivers = []

        technical = signals.get("technical")

        if technical:
            if technical["signal"] == "Bullish":
                bull_drivers.append("Current bullish technical signals continue.")
            elif technical["signal"] == "Bearish":
                bull_drivers.append(
                    "Technical weakness reverses into a new uptrend."
                )
                bear_drivers.append("The current bearish technical trend continues.")
            else:
                bear_drivers.append("Price breaks below recent support levels.")

        if fundamental is not None:
            decline = fundamental["decline_probability"]

            bull_drivers.append(
                "Profits hold up or grow instead of declining."
                if decline > 40 else
                "Profitability stays stable as the model expects."
            )

            if decline >= 40:
                bear_drivers.append(
                    f"Profit decline materialises (model estimate "
                    f"{decline:.0f}%)."
                )

        if news is not None and news["articles"]:
            positive = news["overall"]["positive"]
            negative = news["overall"]["negative"]

            if positive:
                bull_drivers.append(
                    f"Positive news flow continues ({positive} positive "
                    "articles now)."
                )

            if negative:
                bear_drivers.append(
                    f"Negative news and regulatory or legal events escalate "
                    f"({negative} negative articles now)."
                )

        if volatility["trend"] == "Rising":
            bear_drivers.append(
                "Volatility keeps rising, increasing the chance of sharp falls."
            )

        if not bull_drivers:
            bull_drivers.append("Market conditions turn favourable.")

        if not bear_drivers:
            bear_drivers.append("Market conditions turn unfavourable.")

        return [
            {
                "name": "Bull case",
                "move_percent": round(sigma * 100, 2),
                "price_low": level(sigma * 0.5),
                "price_high": level(sigma),
                "description": (
                    "A favourable move of about one standard deviation over "
                    "the next 3 months."
                ),
                "drivers": bull_drivers,
            },
            {
                "name": "Base case",
                "move_percent": 0.0,
                "price_low": level(-sigma * 0.5),
                "price_high": level(sigma * 0.5),
                "description": (
                    "Price stays within half a standard deviation of today's "
                    "level while signals remain mixed."
                ),
                "drivers": [
                    "No major change in earnings, news or market trend."
                ],
            },
            {
                "name": "Bear case",
                "move_percent": round(-sigma * 100, 2),
                "price_low": level(-sigma),
                "price_high": level(-sigma * 0.5),
                "description": (
                    "An adverse move of about one standard deviation over "
                    "the next 3 months."
                ),
                "drivers": bear_drivers,
            },
            {
                "name": "Stress case",
                "move_percent": drawdown["max_drawdown"],
                "price_low": level(drawdown["max_drawdown"] / 100),
                "price_high": level(drawdown["max_drawdown"] / 100),
                "description": (
                    "The worst peak-to-trough fall seen in the analysed "
                    "period happens again from today's price."
                ),
                "drivers": [
                    "A market-wide sell-off or company-specific shock.",
                ],
            },
        ]

    # ---------------------------------------------
    # 13. RISK SCORE AND RELIABILITY SCORE
    # ---------------------------------------------
    @staticmethod
    def risk_rating(volatility, drawdown, issues, conflicts):
        breakdown = []

        vol_points = min(volatility["annualized_volatility"] / 60, 1) * 30
        breakdown.append({
            "factor": "Volatility", "points": round(vol_points, 1), "max": 30
        })

        dd_points = min(abs(drawdown["max_drawdown"]) / 50, 1) * 25
        breakdown.append({
            "factor": "Maximum drawdown",
            "points": round(dd_points, 1), "max": 25
        })

        weights = {"High": 8, "Medium": 4, "Low": 0}
        issue_points = min(
            sum(weights[i["severity"]] for i in issues), 25
        )
        breakdown.append({
            "factor": "Financial, sector and news risks",
            "points": float(issue_points), "max": 25
        })

        conflict_weights = {"High": 10, "Medium": 3, "Low": 1}
        conflict_points = min(
            sum(conflict_weights[c["severity"]] for c in conflicts), 20
        )
        breakdown.append({
            "factor": "Conflicting findings",
            "points": float(conflict_points), "max": 20
        })

        score = round(sum(b["points"] for b in breakdown))

        if score < 25:
            level = "Low"
        elif score < 50:
            level = "Moderate"
        elif score < 75:
            level = "High"
        else:
            level = "Very High"

        return {"score": min(score, 100), "level": level,
                "breakdown": breakdown}

    @staticmethod
    def reliability(errors, quality, conflicts, volatility):
        score = 100
        deductions = []

        for agent in ("technical", "fundamental", "news"):
            if agent in errors:
                score -= 25
                deductions.append(
                    f"{agent.title()} agent result unavailable (-25)."
                )

        for item in quality:
            if item["status"] == "Missing" and item["agent"] == "Fundamental data":
                if "fundamental" not in errors:
                    score -= 25
                    deductions.append(
                        "Fundamental data missing for this company (-25)."
                    )
            elif item["status"] == "Outdated":
                score -= 12
                deductions.append(f"{item['agent']} is outdated (-12).")
            elif item["status"] in ("Possibly outdated", "Incomplete"):
                score -= 5
                deductions.append(f"{item['agent']} is {item['status'].lower()} (-5).")

        high_conflicts = [c for c in conflicts if c["severity"] == "High"]

        if high_conflicts:
            penalty = min(len(high_conflicts) * 10, 20)
            score -= penalty
            deductions.append(
                f"Agents disagree with each other (-{penalty})."
            )

        if volatility["observations"] < 120:
            score -= 5
            deductions.append("Short price history (-5).")

        score = max(score, 0)

        if score >= 75:
            level = "High"
        elif score >= 50:
            level = "Medium"
        else:
            level = "Low"

        return {"score": score, "level": level, "deductions": deductions}

    # ---------------------------------------------
    # 14. UNCERTAINTY AND LIMITATIONS
    # ---------------------------------------------
    def uncertainty(self, volatility, fundamental, news, errors, period):
        notes = [
            f"Volatility and drawdown use only the last {period} of prices. "
            "Past behaviour does not guarantee future behaviour.",
            "Scenario ranges assume normally distributed returns and no "
            "price drift. They are illustrations, not forecasts.",
            "The three agents look at different time horizons: technical "
            "signals are short-term, news is days to weeks, and fundamental "
            "data is annual.",
        ]

        if volatility["excess_kurtosis"] > 1:
            notes.append(
                f"Returns show fat tails (excess kurtosis "
                f"{volatility['excess_kurtosis']}), so extreme moves are more "
                "likely than the volatility figure suggests."
            )

        if fundamental is not None:
            notes.append(
                f"The profit-decline prediction comes from a "
                f"{fundamental['model_name']} model trained on historical "
                "annual data and cannot see events after that data."
            )

        if news is not None:
            notes.append(
                "News sentiment is classified using keywords on headlines "
                "and summaries, so sarcasm, context and mixed messages can "
                "be misread."
            )

        for agent, message in errors.items():
            notes.append(
                f"The {agent} agent could not run ({message}), so the "
                "conclusions rest on fewer sources."
            )

        notes.append(
            "This is an automated analysis for research and learning, "
            "not investment advice."
        )

        return notes

    # ---------------------------------------------
    # 15. FULL ANALYSIS
    # ---------------------------------------------
    def analyze(self, ticker, market, period, company):
        cache_key = (ticker.upper(), market.upper(), period,
                     (company or "").lower())
        cached = _CACHE.get(cache_key)

        if cached and time.time() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]

        yahoo_ticker = resolve_ticker(ticker, market)

        close, info = self.fetch_prices(yahoo_ticker, period)

        volatility = self.analyze_volatility(close)
        drawdown = self.analyze_drawdown(close)

        errors = {}

        technical = self._safe_run(
            "technical",
            lambda: technical_agent.analyze(ticker, "1y", market),
            errors,
        )

        news = self._safe_run(
            "news",
            lambda: news_agent.analyze(ticker, market, 15),
            errors,
        )

        company_name = self.resolve_company(ticker, info, company)
        fundamental = None

        if company_name:
            fundamental = self._safe_run(
                "fundamental",
                lambda: fundamental_agent.analyze_company(company_name),
                errors,
            )

        signals = {}
        technical_info = None

        if technical is not None:
            technical_info = self.technical_signal(technical)
            signals["technical"] = technical_info

        if fundamental is not None:
            signals["fundamental"] = self.fundamental_signal(fundamental)

        if news is not None and news["articles"]:
            signals["news"] = self.news_signal(news)

        sector_info = self.sector_risks(info)

        financial = self.financial_risks(fundamental, sector_info["sector"])
        news_issues = self.news_risks(news)

        conflicts, agreement = self.detect_conflicts(
            signals, technical_info, news
        )

        quality = self.data_quality(
            close, fundamental, news, errors, company_name is not None
        )

        price = float(close.iloc[-1])

        scenarios = self.build_scenarios(
            price, volatility, drawdown, signals, fundamental, news
        )

        # Volatility and drawdown findings are also listed as risks
        market_risks = []

        if volatility["level"] == "High":
            market_risks.append(self._issue(
                "High volatility", "High",
                f"Annualized volatility is {volatility['annualized_volatility']}%.",
                "Price history"))
        elif volatility["level"] == "Moderate":
            market_risks.append(self._issue(
                "Moderate volatility", "Medium",
                f"Annualized volatility is {volatility['annualized_volatility']}%.",
                "Price history"))

        if abs(drawdown["max_drawdown"]) >= 30:
            market_risks.append(self._issue(
                "Deep historical drawdown", "High",
                f"The price fell {abs(drawdown['max_drawdown'])}% from peak "
                "to trough.", "Price history"))
        elif abs(drawdown["max_drawdown"]) >= 15:
            market_risks.append(self._issue(
                "Notable historical drawdown", "Medium",
                f"The price fell {abs(drawdown['max_drawdown'])}% from peak "
                "to trough.", "Price history"))

        if drawdown["current_drawdown"] <= -15:
            market_risks.append(self._issue(
                "Currently far below peak", "Medium",
                f"The price is {abs(drawdown['current_drawdown'])}% below "
                "its high for this period.", "Price history"))

        all_issues = market_risks + financial + news_issues

        rating = self.risk_rating(
            volatility, drawdown, all_issues, conflicts
        )

        reliability = self.reliability(errors, quality, conflicts, volatility)

        limitations = self.uncertainty(
            volatility, fundamental, news, errors, period
        )

        high_count = sum(1 for i in all_issues if i["severity"] == "High")

        summary = (
            f"{yahoo_ticker} has a {rating['level'].lower()} overall risk "
            f"rating ({rating['score']}/100). Annualized volatility is "
            f"{volatility['annualized_volatility']}% and the maximum "
            f"drawdown is {drawdown['max_drawdown']}%. "
            f"Agent agreement: {agreement.lower()}. "
            f"{high_count} high-severity risk(s) found. "
            f"Reliability of this assessment is {reliability['level'].lower()} "
            f"({reliability['score']}/100)."
        )

        result = {
            "success": True,
            "ticker": yahoo_ticker,
            "company": company_name,
            "period": period,
            "source": "Yahoo Finance and project agents",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "latest_price": price,
            "summary": summary,
            "risk_rating": rating,
            "reliability": reliability,
            "volatility": volatility,
            "drawdown": drawdown,
            "agent_signals": signals,
            "agreement": agreement,
            "conflicts": conflicts,
            "market_risks": market_risks,
            "financial_risks": financial,
            "news_risks": news_issues,
            "sector": sector_info,
            "data_quality": quality,
            "scenarios": scenarios,
            "uncertainty": limitations,
        }

        result = make_json_safe(result)

        _CACHE[cache_key] = (time.time(), result)

        return result


# CREATE AGENT INSTANCE
risk_agent = RiskAnalysisAgent()


# ---------------------------------------------
# FASTAPI ENDPOINT
# ---------------------------------------------
@router.get("/analyze/{ticker}")
def analyze_risk(
    ticker: str,
    market: str = Query("NSE"),
    period: str = Query("1y"),
    company: str = Query(None),
    current_user=Depends(get_current_user)
):
    allowed_periods = ["6mo", "1y", "5y"]

    if period not in allowed_periods:
        raise HTTPException(
            status_code=400,
            detail="Invalid analysis period."
        )

    try:
        return risk_agent.analyze(
            ticker=ticker,
            market=market,
            period=period,
            company=company
        )

    except HTTPException:
        raise

    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )

    except Exception as e:
        print("Risk Analysis Error:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Unable to perform risk analysis."
        )