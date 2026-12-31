from pathlib import Path

p = Path("backend/app/providers/market_provider.py")
s = p.read_text(encoding="utf-8")

marker = "\n\nasync def fetch_permitted_news("
if "async def fetch_financial_statements(" in s:
    raise SystemExit("STOP: fetch_financial_statements already exists.")
if marker not in s:
    raise SystemExit("STOP: expected insertion point not found.")

addition = r'''

async def fetch_financial_statements(
    instrument: dict[str, Any], period: str
) -> dict[str, Any]:
    """Fetch provider-supplied annual or quarterly financial statements."""
    period = period.strip().lower()
    if period not in {"annual", "quarterly"}:
        raise ValueError("period must be annual or quarterly")

    retrieved_at = datetime.now(timezone.utc).isoformat()
    suffix = "Quarterly" if period == "quarterly" else ""
    modules = ",".join([
        f"incomeStatementHistory{suffix}",
        f"balanceSheetHistory{suffix}",
        f"cashflowStatementHistory{suffix}",
    ])

    def extract_rows(module: dict[str, Any], candidates: tuple[str, ...]):
        for key in candidates:
            rows = module.get(key)
            if isinstance(rows, list):
                return rows
        return []

    def normalize_row(row: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, value in row.items():
            if key in {"maxAge"}:
                continue
            if isinstance(value, dict) and ("raw" in value or "fmt" in value):
                values[key] = {
                    "raw": value.get("raw"),
                    "formatted": value.get("fmt"),
                }
            else:
                values[key] = value
        end_date = row.get("endDate") or {}
        return {
            "periodEnd": end_date.get("fmt") if isinstance(end_date, dict) else None,
            "values": values,
        }

    try:
        async with httpx.AsyncClient(
            timeout=12.0,
            headers={"User-Agent": YAHOO_UA},
            follow_redirects=False,
        ) as client:
            await client.get("https://fc.yahoo.com")
            crumb_resp = await client.get(
                "https://query1.finance.yahoo.com/v1/test/getcrumb"
            )
            if crumb_resp.status_code != 200 or not crumb_resp.text.strip():
                raise RuntimeError("Yahoo authentication handshake failed")

            crumb = crumb_resp.text.strip()
            url = (
                "https://query1.finance.yahoo.com/v10/finance/quoteSummary/"
                f"{quote(instrument['providerSymbol'])}"
                f"?modules={modules}&crumb={quote(crumb)}"
            )
            response = await client.get(
                url, headers={"Accept": "application/json"}
            )

        if response.status_code != 200:
            raise RuntimeError(
                f"Yahoo quoteSummary returned HTTP {response.status_code}"
            )

        payload = response.json()
        quote_summary = payload.get("quoteSummary") or {}
        if quote_summary.get("error"):
            raise RuntimeError("Yahoo quoteSummary reported an upstream error")

        result = (quote_summary.get("result") or [None])[0]
        if not isinstance(result, dict):
            raise RuntimeError("Yahoo returned no financial statement data")

        definitions = {
            "incomeStatement": (
                f"incomeStatementHistory{suffix}",
                ("incomeStatementHistory",),
            ),
            "balanceSheet": (
                f"balanceSheetHistory{suffix}",
                ("balanceSheetStatements", "balanceSheetHistory"),
            ),
            "cashFlow": (
                f"cashflowStatementHistory{suffix}",
                ("cashflowStatements", "cashflowStatementHistory"),
            ),
        }

        statements: dict[str, list[dict[str, Any]]] = {}
        unavailable: list[str] = []

        for name, (module_name, candidates) in definitions.items():
            module = result.get(module_name) or {}
            if not isinstance(module, dict):
                module = {}
            rows = extract_rows(module, candidates)
            statements[name] = [
                normalize_row(row) for row in rows if isinstance(row, dict)
            ]
            if not statements[name]:
                unavailable.append(name)

        if all(not rows for rows in statements.values()):
            raise RuntimeError("Yahoo returned no usable statement rows")

        currencies = [
            (row.get("values", {}).get("currencyCode"))
            for rows in statements.values()
            for row in rows
            if row.get("values", {}).get("currencyCode")
        ]

        return {
            "provider": "yahoo-finance-quoteSummary",
            "retrievedAt": retrieved_at,
            "providerSymbol": instrument["providerSymbol"],
            "currency": currencies[0] if currencies else instrument["currency"],
            "period": period,
            "statements": statements,
            "unavailableStatements": unavailable,
            "warnings": [
                f"{name} was not supplied by Yahoo Finance."
                for name in unavailable
            ],
        }

    except Exception:
        # Do not expose request URLs, cookies, crumbs or upstream response bodies.
        raise RuntimeError(
            "Financial statement retrieval failed. Yahoo Finance did not "
            "provide usable data for this instrument and period."
        ) from None
'''

p.write_text(s.replace(marker, "\n\n" + addition + marker, 1), encoding="utf-8")
print("Added fetch_financial_statements successfully.")
