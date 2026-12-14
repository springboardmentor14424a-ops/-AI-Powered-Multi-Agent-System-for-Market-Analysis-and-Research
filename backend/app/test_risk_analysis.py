from app.risk_analysis_agent import calculate_historical_risk, detect_agent_conflicts, run_risk_analysis

def main():
    # Synthetic values only: used to test formulas, not live market prices.
    prices = [
        {"date":"2025-01-01","close":100},
        {"date":"2025-01-02","close":105},
        {"date":"2025-01-03","close":102},
        {"date":"2025-01-04","close":108},
        {"date":"2025-01-05","close":95},
        {"date":"2025-01-06","close":98}
    ]
    metrics = calculate_historical_risk(prices)
    assert metrics["available"] and metrics["maximum_drawdown"] < 0
    print("PASS: historical volatility and maximum drawdown")
    print("Annualized volatility:", metrics["annualized_volatility"], "%")
    print("Maximum drawdown:", metrics["maximum_drawdown"], "%")

    fundamental = {"summary":"declining profitability", "net_profit_margin":-2.5, "revenue_growth":-4}
    technical = {"trend":"bullish uptrend", "summary":"positive trend"}
    conflicts = detect_agent_conflicts(fundamental, technical)
    assert conflicts and conflicts[0]["type"] == "fundamental_vs_technical"
    print("PASS: conflicting fundamental and technical findings detected")

    result = run_risk_analysis("TEST", prices, fundamental, technical,
                               {"sentiment_summary":{"positive":1,"negative":2,"neutral":1}},
                               ["Example sector concentration risk (test input)"])
    assert result["alternative_scenarios"] and result["data_quality_issues"] == []
    print("PASS: complete risk-analysis response")
    print("Overall risk assessment:", result["overall_risk_assessment"])
    print("Risk findings:", len(result["risk_findings"]))
    print("Cross-agent conflicts:", len(result["cross_agent_conflicts"]))
    print("Data-quality issues:", len(result["data_quality_issues"]))
    print("All Module 6 tests passed. Synthetic test data only.")

if __name__ == "__main__":
    main()
