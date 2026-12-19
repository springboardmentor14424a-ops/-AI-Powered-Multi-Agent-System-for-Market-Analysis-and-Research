from datetime import datetime, timezone
import os
import re
import numpy as np
import pandas as pd
import yfinance as yf


DEFAULT_DATA_DIR = r"C:\Users\sanst_5a1e4f1\Downloads\archive (2)"


class RiskAnalysisAgent:
    """Module 6: Risk Analysis Agent covering all 7 specification features (no LLM)."""

    SECTOR_RISK_MAP = {
        "IT": "Exposed to global enterprise tech spending cycles, currency (USD/INR) fluctuations, and client visa/outsourcing policy shifts.",
        "TECHNOLOGY": "Sensitive to valuation multiples, AI/product disruption cycles, and global enterprise capex shifts.",
        "FINANCIAL": "Sensitive to RBI/Fed interest-rate cycles, net interest margin compression, credit quality, and liquidity tightening.",
        "BANK": "Exposed to credit default cycles, deposit competition, regulatory capital rules, and rate-cut margin pressure.",
        "ENERGY": "Exposed to crude/commodity price swings, refining margin volatility, and government windfall/tariff policies.",
        "OIL": "Sensitive to global crude price shocks, geopolitical supply disruptions, and regulatory pricing controls.",
        "PHARMA": "Exposed to USFDA/regulatory inspection risks, pricing pressure in generics, and R&D approval delays.",
        "HEALTHCARE": "Sensitive to regulatory approvals, clinical trial outcomes, and reimbursement policy changes.",
        "AUTO": "Cyclical demand exposed to interest rates, raw-material/metal cost inflation, and EV transition capex.",
        "METAL": "Highly cyclical; sensitive to global commodity prices, China demand, and energy/input costs.",
        "FMCG": "Exposed to rural vs. urban demand shifts, agricultural input inflation, and competitive pricing.",
    }

    def __init__(
        self,
        name: str = "RiskAnalysisAgent",
        data_dir: str = DEFAULT_DATA_DIR,
        gb_model=None,
        gb_scaler=None,
        gb_features=None,
    ):
        self.name = name
        self.data_dir = data_dir
        self.gb_model = gb_model
        self.gb_scaler = gb_scaler
        self.gb_features = gb_features

    @staticmethod
    def normalize_symbol(raw_ticker: str) -> str:
        symbol = raw_ticker.strip().upper()
        for suffix in (".NS", ".BO"):
            if symbol.endswith(suffix):
                symbol = symbol[: -len(suffix)]
        return symbol.removeprefix("STOCK_")

    @staticmethod
    def format_yf_symbol(symbol: str, market: str | None) -> str:
        mkt = (market or "").strip().upper()
        if symbol.endswith(".NS") or symbol.endswith(".BO"):
            return symbol
        if "NSE" in mkt:
            return f"{symbol}.NS"
        if "BSE" in mkt:
            return f"{symbol}.BO"
        return symbol

    def _load_price_history(self, symbol: str, yf_sym: str) -> tuple[pd.DataFrame, str, dict]:
        """Loads static dataset first, supplementing/falling back to live yfinance OHLCV."""
        meta = {
            "source": "None",
            "static_rows": 0,
            "live_rows": 0,
            "sector": "Unknown",
            "industry": "Unknown",
            "company_name": symbol,
            "info": {},
        }

        df_static = pd.DataFrame()
        if os.path.isdir(self.data_dir):
            direct_file = os.path.join(self.data_dir, f"Stock_{symbol}.xlsx")
            if os.path.isfile(direct_file):
                try:
                    df_static = pd.read_excel(direct_file)
                except Exception:
                    df_static = pd.DataFrame()
            else:
                frames = []
                for fname in sorted(os.listdir(self.data_dir)):
                    if fname.endswith(".xlsx") and not fname.startswith("Index_"):
                        fpath = os.path.join(self.data_dir, fname)
                        try:
                            temp = pd.read_excel(fpath)
                            sym_col = "Symbol" if "Symbol" in temp.columns else ("Ticker" if "Ticker" in temp.columns else None)
                            if sym_col:
                                matched = temp[temp[sym_col].astype(str).str.strip().str.upper() == symbol]
                                if not matched.empty:
                                    frames.append(matched)
                        except Exception:
                            continue
                if frames:
                    df_static = pd.concat(frames, ignore_index=True)

        if not df_static.empty:
            df_static.columns = [str(c).strip() for c in df_static.columns]
            if "Date" in df_static.columns:
                df_static["Date"] = pd.to_datetime(df_static["Date"], errors="coerce")
                df_static = df_static.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
            meta["static_rows"] = int(len(df_static))

        df_live = pd.DataFrame()
        try:
            ticker_obj = yf.Ticker(yf_sym)
            try:
                info = ticker_obj.info or {}
                meta["info"] = info
                meta["sector"] = info.get("sector") or "Unknown"
                meta["industry"] = info.get("industry") or "Unknown"
                meta["company_name"] = info.get("longName") or info.get("shortName") or symbol
            except Exception:
                pass

            hist = ticker_obj.history(period="1y", interval="1d")
            if hist is not None and not hist.empty:
                df_live = hist.reset_index()
                df_live.columns = [str(c).strip() for c in df_live.columns]
                if "Date" in df_live.columns:
                    df_live["Date"] = pd.to_datetime(df_live["Date"], errors="coerce").dt.tz_localize(None)
                    df_live = df_live.dropna(subset=["Date"]).sort_values("Date").reset_index(drop=True)
                meta["live_rows"] = int(len(df_live))
        except Exception as exc:
            print(f"RiskAnalysisAgent yfinance warning for {yf_sym}: {exc}")

        if not df_static.empty and len(df_static) >= 30:
            meta["source"] = f"Static Dataset ({os.path.basename(self.data_dir)})" + (" + Live Metadata" if meta["live_rows"] > 0 else "")
            return df_static, meta["source"], meta
        if not df_live.empty:
            meta["source"] = "Live Market Feed (Yahoo Finance)"
            return df_live, meta["source"], meta
        if not df_static.empty:
            meta["source"] = f"Static Dataset ({os.path.basename(self.data_dir)})"
            return df_static, meta["source"], meta

        return pd.DataFrame(), "Unavailable", meta

    @staticmethod
    def _compute_volatility_analysis(df: pd.DataFrame) -> dict:
        """Subtask 1: Historical volatility analysis."""
        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() == "close"), None)
        if not close_col or df.empty:
            return {
                "available": False,
                "annualized_volatility_pct": None,
                "volatility_30d_pct": None,
                "daily_std_pct": None,
                "var_95_daily_pct": None,
                "volatility_regime": "Unknown",
                "interpretation": "Insufficient price history to compute volatility metrics.",
            }

        closes = pd.to_numeric(df[close_col], errors="coerce").dropna()
        rets = closes.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
        if len(rets) < 5:
            return {
                "available": False,
                "annualized_volatility_pct": None,
                "volatility_30d_pct": None,
                "daily_std_pct": None,
                "var_95_daily_pct": None,
                "volatility_regime": "Unknown",
                "interpretation": "Fewer than 5 return observations available.",
            }

        daily_std = float(rets.std())
        ann_vol = round(daily_std * np.sqrt(252) * 100.0, 2)
        recent_30 = rets.tail(30)
        vol_30d = round(float(recent_30.std() * np.sqrt(252) * 100.0), 2) if len(recent_30) >= 2 else ann_vol
        var_95 = round(float(np.percentile(rets, 5)) * 100.0, 2)

        if ann_vol >= 40.0:
            regime = "High Volatility"
        elif ann_vol >= 22.0:
            regime = "Moderate Volatility"
        else:
            regime = "Low Volatility"

        trend_note = (
            "Recent 30-day volatility is running hotter than its full-sample average."
            if vol_30d > ann_vol * 1.1
            else "Recent 30-day volatility is contained relative to its historical baseline."
        )

        return {
            "available": True,
            "observations": int(len(rets)),
            "annualized_volatility_pct": ann_vol,
            "volatility_30d_pct": vol_30d,
            "daily_std_pct": round(daily_std * 100.0, 2),
            "var_95_daily_pct": var_95,
            "volatility_regime": regime,
            "interpretation": (
                f"Annualized historical volatility is {ann_vol:.2f}% ({regime}), with a 95% 1-day Value-at-Risk (VaR) "
                f"of {var_95:.2f}%. {trend_note}"
            ),
        }

    @staticmethod
    def _compute_max_drawdown(df: pd.DataFrame) -> dict:
        """Subtask 2: Maximum drawdown calculation."""
        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() == "close"), None)
        if not close_col or df.empty:
            return {
                "available": False,
                "max_drawdown_pct": None,
                "current_drawdown_pct": None,
                "peak_price": None,
                "trough_price": None,
                "peak_date": "N/A",
                "trough_date": "N/A",
                "severity": "Unknown",
                "interpretation": "Insufficient price history to compute maximum drawdown.",
            }

        work = df.copy()
        work["_close"] = pd.to_numeric(work[close_col], errors="coerce")
        work = work.dropna(subset=["_close"]).reset_index(drop=True)
        if len(work) < 2:
            return {
                "available": False,
                "max_drawdown_pct": None,
                "current_drawdown_pct": None,
                "peak_price": None,
                "trough_price": None,
                "peak_date": "N/A",
                "trough_date": "N/A",
                "severity": "Unknown",
                "interpretation": "Not enough valid closing prices for drawdown calculation.",
            }

        closes = work["_close"]
        running_max = closes.cummax()
        drawdowns = (closes - running_max) / running_max.replace(0, np.nan)

        trough_idx = int(drawdowns.idxmin())
        max_dd_pct = round(float(drawdowns.iloc[trough_idx]) * 100.0, 2)
        trough_price = round(float(closes.iloc[trough_idx]), 2)

        peak_slice = closes.iloc[: trough_idx + 1]
        peak_idx = int(peak_slice.idxmax())
        peak_price = round(float(closes.iloc[peak_idx]), 2)

        current_dd_pct = round(float(drawdowns.iloc[-1]) * 100.0, 2)

        def fmt_dt(idx: int) -> str:
            if "Date" in work.columns and pd.notna(work.loc[idx, "Date"]):
                return pd.to_datetime(work.loc[idx, "Date"]).strftime("%Y-%m-%d")
            return f"Row {idx}"

        peak_date = fmt_dt(peak_idx)
        trough_date = fmt_dt(trough_idx)

        abs_dd = abs(max_dd_pct)
        if abs_dd >= 35.0:
            severity = "Severe Drawdown Risk"
        elif abs_dd >= 18.0:
            severity = "Moderate Drawdown Risk"
        else:
            severity = "Contained Drawdown"

        return {
            "available": True,
            "max_drawdown_pct": max_dd_pct,
            "current_drawdown_pct": current_dd_pct,
            "peak_price": peak_price,
            "trough_price": trough_price,
            "peak_date": peak_date,
            "trough_date": trough_date,
            "severity": severity,
            "interpretation": (
                f"Maximum peak-to-trough decline was {max_dd_pct:.2f}% (from {peak_price} on {peak_date} to "
                f"{trough_price} on {trough_date}). Current drawdown from rolling high stands at {current_dd_pct:.2f}%."
            ),
        }

    def _identify_financial_and_sector_risks(
        self,
        symbol: str,
        meta: dict,
        vol_info: dict,
        dd_info: dict,
        fundamental_data: dict | None,
        news_data: dict | None,
    ) -> list[dict]:
        """Subtask 3: Identification of financial and sector-related risks."""
        risks = []
        info = meta.get("info") or {}

        # 1. Financial / balance-sheet / profitability checks (from Fundamental agent or yfinance info)
        debt_to_eq = info.get("debtToEquity")
        profit_margin = info.get("profitMargins")
        roe = info.get("returnOnEquity")
        pe_ratio = info.get("trailingPE")

        if isinstance(debt_to_eq, (int, float)) and debt_to_eq > 120:
            risks.append({
                "type": "Financial Leverage Risk",
                "severity": "High",
                "detail": f"Elevated Debt-to-Equity ratio ({debt_to_eq:.1f}%), increasing interest-rate and refinancing sensitivity.",
            })

        if isinstance(profit_margin, (int, float)) and profit_margin < 0.06:
            risks.append({
                "type": "Profitability / Margin Risk",
                "severity": "High" if profit_margin < 0 else "Medium",
                "detail": f"Thin or negative net profit margin ({profit_margin * 100:.1f}%), leaving limited buffer against cost inflation.",
            })

        if isinstance(roe, (int, float)) and roe < 0.08:
            risks.append({
                "type": "Capital Efficiency Risk",
                "severity": "Medium",
                "detail": f"Sub-par Return on Equity ({roe * 100:.1f}%), indicating muted shareholder capital returns.",
            })

        if isinstance(pe_ratio, (int, float)) and pe_ratio > 45:
            risks.append({
                "type": "Valuation Compression Risk",
                "severity": "Medium",
                "detail": f"Rich trailing P/E multiple ({pe_ratio:.1f}x) creates downside sensitivity if earnings growth slows.",
            })

        # Also inspect Fundamental Agent payload if supplied
        if isinstance(fundamental_data, dict):
            fund_text = str(fundamental_data).lower()
            if any(k in fund_text for k in ("weak", "declining", "loss", "high debt", "negative cash")):
                risks.append({
                    "type": "Fundamental Health Warning",
                    "severity": "Medium",
                    "detail": "Fundamental analysis flagged weak profitability, cash-flow, or leverage indicators in company financials.",
                })

        # 2. Volatility & Drawdown risk triggers
        if vol_info.get("available") and (vol_info.get("annualized_volatility_pct") or 0) >= 35.0:
            risks.append({
                "type": "Price Volatility Risk",
                "severity": "High",
                "detail": f"Annualized volatility of {vol_info['annualized_volatility_pct']:.2f}% exposes positions to wide short-term swings.",
            })

        if dd_info.get("available") and abs(dd_info.get("max_drawdown_pct") or 0) >= 25.0:
            risks.append({
                "type": "Tail Drawdown Risk",
                "severity": "High",
                "detail": f"Historical max drawdown reached {dd_info['max_drawdown_pct']:.2f}%, indicating vulnerability to deep corrections.",
            })

        # 3. Sector-related risk
        sector = str(meta.get("sector") or "Unknown")
        industry = str(meta.get("industry") or "Unknown")
        matched_sector_note = None
        for key, desc in self.SECTOR_RISK_MAP.items():
            if key in sector.upper() or key in industry.upper():
                matched_sector_note = desc
                break

        if matched_sector_note:
            risks.append({
                "type": f"Sector Risk ({sector})",
                "severity": "Medium",
                "detail": matched_sector_note,
            })
        else:
            risks.append({
                "type": "Macro & Market Beta Risk",
                "severity": "Low",
                "detail": f"Subject to broader index liquidity, interest-rate shifts, and sector rotation for {symbol}.",
            })

        # 4. News-driven regulatory / legal / earnings risks
        if isinstance(news_data, dict):
            reg_items = (news_data.get("identified_events") or {}).get("regulatory") or []
            neg_count = (news_data.get("sentiment_breakdown") or {}).get("negative", 0)
            if reg_items:
                risks.append({
                    "type": "Regulatory / Legal Overhang",
                    "severity": "Medium",
                    "detail": f"{len(reg_items)} regulatory or legal headline(s) detected in recent news coverage.",
                })
            if neg_count >= 2:
                risks.append({
                    "type": "Headline Sentiment Pressure",
                    "severity": "Medium",
                    "detail": f"{neg_count} negative news headline(s) indicate near-term reputation or earnings headwinds.",
                })

        return risks

    @staticmethod
    def _detect_agent_conflicts(
        symbol: str,
        technical_data: dict | None,
        fundamental_data: dict | None,
        news_data: dict | None,
        vol_info: dict,
        dd_info: dict,
        gb_info: dict | None = None,
    ) -> list[dict]:
        """Subtask 4: Detection of conflicting findings across agents & ML model."""
        conflicts = []

        # Extract directional stance from Technical/ML agent
        tech_stance = "Unknown"
        if isinstance(technical_data, dict):
            pred = str(
                technical_data.get("prediction")
                or technical_data.get("trend")
                or technical_data.get("signal")
                or ""
            ).lower()
            prob_up = technical_data.get("probability_up") or technical_data.get("prob_up")
            if any(w in pred for w in ("up", "bull", "buy", "positive")) or (isinstance(prob_up, (int, float)) and prob_up > 0.55):
                tech_stance = "Bullish"
            elif any(w in pred for w in ("down", "bear", "sell", "negative")) or (isinstance(prob_up, (int, float)) and prob_up < 0.45):
                tech_stance = "Bearish"
            else:
                tech_stance = "Neutral"

        # Extract stance from Fundamental agent
        fund_stance = "Unknown"
        if isinstance(fundamental_data, dict):
            f_str = str(
                fundamental_data.get("overall_rating")
                or fundamental_data.get("health")
                or fundamental_data.get("summary")
                or ""
            ).lower()
            if any(w in f_str for w in ("strong", "healthy", "bullish", "good", "solid", "outperform")):
                fund_stance = "Strong"
            elif any(w in f_str for w in ("weak", "poor", "bearish", "declining", "concern", "risk", "negative")):
                fund_stance = "Weak"
            else:
                fund_stance = "Mixed"

        # Extract stance from News & Sentiment agent
        news_stance = "Unknown"
        if isinstance(news_data, dict):
            ns = str(news_data.get("overall_sentiment") or "").capitalize()
            if ns in ("Positive", "Negative", "Neutral"):
                news_stance = ns

        # Cross-agent contradiction checks
        if tech_stance == "Bullish" and fund_stance == "Weak":
            conflicts.append({
                "pair": "Technical Analysis vs. Fundamental Analysis",
                "severity": "High",
                "summary": (
                    f"Technical indicators/ML model look positive for {symbol}, but fundamental metrics flag weak "
                    f"profitability or balance-sheet strain—rally may lack fundamental support."
                ),
            })
        elif tech_stance == "Bearish" and fund_stance == "Strong":
            conflicts.append({
                "pair": "Technical Analysis vs. Fundamental Analysis",
                "severity": "Medium",
                "summary": (
                    f"Short-term technical momentum is bearish despite strong underlying fundamentals—indicates "
                    f"market pullback or sector-wide selling rather than business deterioration."
                ),
            })

        if tech_stance == "Bullish" and news_stance == "Negative":
            conflicts.append({
                "pair": "Technical Analysis vs. News Sentiment",
                "severity": "High",
                "summary": (
                    f"Price/technical momentum is positive while recent news sentiment is Negative—elevated risk of "
                    f"headline-driven reversal."
                ),
            })
        elif tech_stance == "Bearish" and news_stance == "Positive":
            conflicts.append({
                "pair": "Technical Analysis vs. News Sentiment",
                "severity": "Medium",
                "summary": (
                    f"News headlines lean Positive, yet technical trend remains Bearish—market may already be pricing in the catalysts."
                ),
            })

        if fund_stance == "Strong" and news_stance == "Negative":
            conflicts.append({
                "pair": "Fundamental Analysis vs. News Sentiment",
                "severity": "Medium",
                "summary": (
                    f"Core fundamentals remain solid, but near-term news coverage is Negative—monitor whether headlines reflect transient noise or structural risk."
                ),
            })

        if isinstance(news_data, dict):
            sb = news_data.get("sentiment_breakdown") or {}
            if sb.get("positive", 0) > 0 and sb.get("negative", 0) > 0:
                conflicts.append({
                    "pair": "Internal News Coverage Split",
                    "severity": "Low",
                    "summary": (
                        f"Media coverage itself is split ({sb['positive']} positive vs. {sb['negative']} negative headlines), "
                        f"creating mixed short-term sentiment signals."
                    ),
                })

        if tech_stance == "Bullish" and (vol_info.get("volatility_regime") == "High Volatility" or abs(dd_info.get("max_drawdown_pct") or 0) >= 30):
            conflicts.append({
                "pair": "Bullish Momentum vs. Tail Risk Profile",
                "severity": "Medium",
                "summary": (
                    f"Positive directional signal coincides with high historical volatility/drawdown, increasing stop-loss and gap risk."
                ),
            })

        # Gradient Boosting Model vs. Fundamentals / News conflict check
        gb_prob_up = gb_info.get("prob_up") if isinstance(gb_info, dict) else None
        if isinstance(gb_prob_up, (int, float)):
            if gb_prob_up >= 0.62 and (fund_stance == "Weak" or news_stance == "Negative"):
                conflicts.append({
                    "pair": "Gradient Boosting Model vs. Fundamentals / News",
                    "severity": "Medium",
                    "summary": (
                        f"Gradient Boosting classifier indicates bullish upside probability ({gb_prob_up:.1%}) for {symbol}, "
                        f"but fundamental or news signals lean cautionary/negative."
                    ),
                })
            elif gb_prob_up <= 0.38 and (fund_stance == "Strong" or news_stance == "Positive"):
                conflicts.append({
                    "pair": "Gradient Boosting Model vs. Fundamentals / News",
                    "severity": "Medium",
                    "summary": (
                        f"Gradient Boosting classifier indicates lower upside probability ({gb_prob_up:.1%}) for {symbol}, "
                        f"despite positive fundamental or news signals."
                    ),
                })

        return conflicts
    
    @staticmethod
    def _identify_missing_or_outdated_info(
        symbol: str,
        df: pd.DataFrame,
        meta: dict,
        technical_data: dict | None,
        fundamental_data: dict | None,
        news_data: dict | None,
    ) -> list[str]:
        """Subtask 5: Identification of missing or outdated information."""
        gaps = []

        if df.empty:
            gaps.append(f"No historical OHLCV price dataset found for {symbol} in static or live feeds.")
        else:
            if len(df) < 60:
                gaps.append(f"Limited historical window ({len(df)} trading days); long-cycle drawdown and volatility estimates may be understated.")
            if "Date" in df.columns:
                valid_dates = pd.to_datetime(df["Date"], errors="coerce").dropna()
                if not valid_dates.empty:
                    last_dt = valid_dates.max().to_pydatetime().replace(tzinfo=timezone.utc)
                    age_days = (datetime.now(timezone.utc) - last_dt).days
                    if age_days > 7:
                        gaps.append(
                            f"Latest price bar is from {last_dt.strftime('%Y-%m-%d')} ({age_days} days old); recent market moves may not be reflected."
                        )

        info = meta.get("info") or {}
        if not info:
            gaps.append("Live company metadata (sector, P/E, Debt-to-Equity, margins) was unavailable; sector and balance-sheet checks are partial.")
        else:
            missing_metrics = [
                label for key, label in [
                    ("debtToEquity", "Debt-to-Equity"),
                    ("profitMargins", "Profit Margin"),
                    ("returnOnEquity", "Return on Equity"),
                    ("trailingPE", "Trailing P/E"),
                ]
                if info.get(key) is None
            ]
            if missing_metrics:
                gaps.append(f"Missing live fundamental ratios: {', '.join(missing_metrics)}.")

        if technical_data is None:
            gaps.append("Technical/ML agent output was not supplied for cross-agent verification.")
        if fundamental_data is None:
            gaps.append("Fundamental agent output was not supplied for cross-agent verification.")

        if news_data is None:
            gaps.append("News & Sentiment agent output was not supplied; headline catalysts were not cross-checked.")
        else:
            total_art = (news_data.get("sentiment_breakdown") or {}).get("total_articles", 0)
            if total_art < 4:
                gaps.append(f"Sparse news sample ({total_art} article(s)); sentiment and event flags carry lower confidence.")

        return gaps

    @staticmethod
    def _build_alternative_scenarios(df: pd.DataFrame, vol_info: dict, dd_info: dict) -> list[dict]:
        """Subtask 6: Analysis of alternative scenarios (Bull / Base / Bear 30-day horizon)."""
        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() == "close"), None)
        last_price = None
        if close_col and not df.empty:
            s = pd.to_numeric(df[close_col], errors="coerce").dropna()
            if not s.empty:
                last_price = round(float(s.iloc[-1]), 2)

        ann_vol = float(vol_info.get("annualized_volatility_pct") or 25.0)
        # 30-calendar-day (~21 trading days) 1-sigma move
        sigma_30d_pct = round(ann_vol * np.sqrt(21 / 252), 2)
        max_dd_abs = abs(float(dd_info.get("max_drawdown_pct") or sigma_30d_pct * 1.5))
        bear_drop_pct = round(min(max(sigma_30d_pct * 1.35, 6.0), max(max_dd_abs, 12.0)), 2)
        bull_gain_pct = round(max(sigma_30d_pct * 1.15, 5.0), 2)

        def target_str(pct_change: float) -> str:
            if last_price is None:
                return f"{pct_change:+.2f}%"
            projected = round(last_price * (1.0 + pct_change / 100.0), 2)
            return f"{projected:,.2f} ({pct_change:+.2f}%)"

        return [
            {
                "scenario": "Bull Case (30-Day Upside)",
                "probability_est": "25%",
                "projected_move": target_str(bull_gain_pct),
                "trigger": "Positive earnings/deal catalysts hold and price breaks above recent resistance with contained volatility.",
            },
            {
                "scenario": "Base Case (30-Day Range-Bound)",
                "probability_est": "50%",
                "projected_move": f"±{sigma_30d_pct:.2f}% band" + (f" around {last_price:,.2f}" if last_price else ""),
                "trigger": "Stock trades within its normal 1-sigma statistical volatility envelope as mixed signals offset.",
            },
            {
                "scenario": "Bear Case (30-Day Downside Stress)",
                "probability_est": "25%",
                "projected_move": target_str(-bear_drop_pct),
                "trigger": "Earnings miss, sector sell-off, or unresolved cross-agent conflicts push price toward historical drawdown support.",
            },
        ]

    @staticmethod
    def _build_uncertainty_and_limitations(data_source: str, gaps: list[str], conflicts: list[dict]) -> list[str]:
        """Subtask 7: Explanation of uncertainty and limitations."""
        notes = [
            "Historical volatility and maximum drawdown measure past price dispersion and do not guarantee future downside bounds during black-swan events.",
            "Scenario ranges assume normal return distributions; real equity returns exhibit fat tails and overnight gap risk around earnings or policy announcements.",
            f"Risk synthesis relies on available data feeds ({data_source}) and rule-based cross-agent heuristics rather than audited forward guidance.",
        ]
        if conflicts:
            notes.append(
                f"Active cross-agent disagreements ({len(conflicts)} conflict(s) detected) elevate directional uncertainty and reduce signal reliability."
            )
        if gaps:
            notes.append(
                f"Data completeness caveats ({len(gaps)} gap(s) flagged) mean certain financial or real-time risks could be understated."
            )
        return notes

    def _score_gb_model(self, df: pd.DataFrame, vol_info: dict, dd_info: dict) -> dict:
        if self.gb_model is None or df.empty:
            return {"available": False, "prob_up": None, "regime": "Model Unavailable"}

        close_col = "Close" if "Close" in df.columns else next((c for c in df.columns if c.lower() == "close"), None)
        closes = pd.to_numeric(df[close_col], errors="coerce").dropna() if close_col else pd.Series(dtype=float)
        rets = closes.pct_change().replace([np.inf, -np.inf], np.nan).dropna()

        feature_pool = {
            "ret_1d": float(rets.iloc[-1]) if len(rets) >= 1 else 0.0,
            "ret_5d": float(closes.iloc[-1] / closes.iloc[-6] - 1.0) if len(closes) >= 6 else 0.0,
            "ret_20d": float(closes.iloc[-1] / closes.iloc[-21] - 1.0) if len(closes) >= 21 else 0.0,
            "vol_20d": float(rets.tail(20).std()) if len(rets) >= 2 else 0.0,
            "ann_vol_pct": float(vol_info.get("annualized_volatility_pct") or 0.0),
            "max_dd_pct": float(dd_info.get("max_drawdown_pct") or 0.0),
            "sma_20_ratio": float(closes.iloc[-1] / closes.tail(20).mean() - 1.0) if len(closes) >= 20 and closes.tail(20).mean() != 0 else 0.0,
        }

        cols = list(self.gb_features) if self.gb_features else list(feature_pool.keys())
        X = pd.DataFrame([[feature_pool.get(col, 0.0) for col in cols]], columns=cols).replace([np.inf, -np.inf], np.nan).fillna(0.0)

        try:
            X_input = self.gb_scaler.transform(X) if self.gb_scaler is not None else X
            prob_up = None
            if hasattr(self.gb_model, "predict_proba"):
                proba = self.gb_model.predict_proba(X_input)[0]
                prob_up = round(float(proba[-1]), 4)
            pred_cls = int(self.gb_model.predict(X_input)[0])

            if prob_up is not None:
                if prob_up >= 0.60:
                    regime = "GB Bullish Regime"
                elif prob_up <= 0.40:
                    regime = "GB Bearish Regime"
                else:
                    regime = "GB Neutral / Choppy Regime"
            else:
                regime = "GB Bullish Regime" if pred_cls == 1 else "GB Bearish Regime"

            return {
                "available": True,
                "prediction": pred_cls,
                "prob_up": prob_up,
                "regime": regime,
                "features_used": cols,
            }
        except Exception as exc:
            return {"available": False, "prob_up": None, "regime": f"GB Error: {exc}"}
        
    def run(
        self,
        raw_ticker: str,
        market: str | None = None,
        technical_data: dict | None = None,
        fundamental_data: dict | None = None,
        news_data: dict | None = None,
    ) -> dict:
        symbol = self.normalize_symbol(raw_ticker)
        mkt = (market or "NSE").strip().upper()
        yf_sym = self.format_yf_symbol(symbol, mkt)

        df, data_source, meta = self._load_price_history(symbol, yf_sym)
        vol_info = self._compute_volatility_analysis(df)
        dd_info = self._compute_max_drawdown(df)
        gb_info = self._score_gb_model(df, vol_info, dd_info)

        sector_fin_risks = self._identify_financial_and_sector_risks(
            symbol=symbol,
            meta=meta,
            vol_info=vol_info,
            dd_info=dd_info,
            fundamental_data=fundamental_data,
            news_data=news_data,
        )
        conflicts = self._detect_agent_conflicts(
            symbol=symbol,
            technical_data=technical_data,
            fundamental_data=fundamental_data,
            news_data=news_data,
            vol_info=vol_info,
            dd_info=dd_info,
            gb_info=gb_info,
        )
        data_gaps = self._identify_missing_or_outdated_info(
            symbol=symbol,
            df=df,
            meta=meta,
            technical_data=technical_data,
            fundamental_data=fundamental_data,
            news_data=news_data,
        )
        scenarios = self._build_alternative_scenarios(df, vol_info, dd_info)

        # Subtly tilt Bull/Base/Bear probabilities around 25% / 50% / 25% (+/- 10%) using GB prob_up
        gb_prob_up = gb_info.get("prob_up") if isinstance(gb_info, dict) else None
        if isinstance(gb_prob_up, (int, float)) and scenarios:
            tilt = max(-10.0, min(10.0, (float(gb_prob_up) - 0.5) * 20.0))
            bull_pct = round(max(5.0, min(45.0, 25.0 + tilt)), 1)
            bear_pct = round(max(5.0, min(45.0, 25.0 - tilt)), 1)
            base_pct = round(max(10.0, 100.0 - bull_pct - bear_pct), 1)

            for sc in scenarios:
                if not isinstance(sc, dict):
                    continue
                label = str(sc.get("scenario", "")).lower()
                if "bull" in label:
                    sc["probability_est"] = f"{bull_pct}%"
                    sc["gb_tilted"] = True
                elif "bear" in label:
                    sc["probability_est"] = f"{bear_pct}%"
                    sc["gb_tilted"] = True
                else:
                    sc["probability_est"] = f"{base_pct}%"
                    sc["gb_tilted"] = True

        limitations = self._build_uncertainty_and_limitations(data_source, data_gaps, conflicts)

        # Compute composite Risk Score (0 = Very Low Risk, 100 = Very High Risk)
        score = 25.0
        ann_vol = vol_info.get("annualized_volatility_pct")
        if isinstance(ann_vol, (int, float)):
            score += min(max((ann_vol - 15.0) * 0.8, 0.0), 28.0)
        max_dd = dd_info.get("max_drawdown_pct")
        if isinstance(max_dd, (int, float)):
            score += min(max((abs(max_dd) - 10.0) * 0.55, 0.0), 22.0)
        score += min(len(conflicts) * 6.0, 15.0)
        score += min(len(data_gaps) * 2.5, 10.0)
        risk_score = int(round(min(max(score, 5.0), 98.0)))

        if risk_score >= 68:
            overall_risk = "High Risk"
        elif risk_score >= 42:
            overall_risk = "Moderate Risk"
        else:
            overall_risk = "Low Risk"

        # Reliability rating based on conflicts + data completeness
        if len(conflicts) >= 2 or len(data_gaps) >= 3:
            reliability = "Low Reliability (Conflicting / Incomplete Signals)"
        elif len(conflicts) == 1 or len(data_gaps) >= 1:
            reliability = "Moderate Reliability"
        else:
            reliability = "High Reliability"

        executive_summary = (
            f"Risk evaluation for {meta['company_name']} ({symbol}) rates overall risk as {overall_risk} ({risk_score}/100) "
            f"with {reliability}. Annualized volatility is {vol_info.get('annualized_volatility_pct') or 'N/A'}% and "
            f"historical maximum drawdown is {dd_info.get('max_drawdown_pct') or 'N/A'}%, with {len(conflicts)} cross-agent "
            f"conflict(s) and {len(data_gaps)} data limitation(s) identified."
        )

        return {
            "agent": self.name,
            "ticker": symbol,
            "company_name": meta["company_name"],
            "market": mkt,
            "sector": meta["sector"],
            "industry": meta["industry"],
            "data_source": data_source,
            "overall_risk_level": overall_risk,
            "risk_score": risk_score,
            "signal_reliability": reliability,
            "executive_summary": executive_summary,
            "volatility_analysis": vol_info,
            "drawdown_analysis": dd_info,
            "financial_and_sector_risks": sector_fin_risks,
            "conflicting_findings": conflicts,
            "missing_or_outdated_info": data_gaps,
            "alternative_scenarios": scenarios,
            "uncertainty_and_limitations": limitations,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "gb_model_analysis": gb_info,
            "disclaimer": "Risk metrics and scenario projections are analytical estimates for research purposes and not financial advice.",
        }