# Testing and Evaluation (21 December 2026)

| Check | Result |
|---|---|
| Backend API tests (pytest) | 5 of 5 passed |
| Calculation check: latest close, SMA20, SMA50 | 3 of 3 passed |
| Agent completion (RELIANCE, TCS, INFY) | 12 of 12 (100%) |
| Response time, one run each | 7.6 s, 3.7 s, 6.5 s (average 5.9 s) |
| Error handling with a fake ticker | Retried 3 times; news and risk gap found and fixed |
| Source links (RELIANCE) | 19 of 20 opened; 1 site returned 403 |
| Secrets | .env not on GitHub; password and secret key read from it |
| Cost per report | No paid data or AI service used (hosting not included) |

## Limitations
- Only some API endpoints and calculations are tested.
- Link check confirms links open, not that they support each claim.
- Some financial data, such as Reliance revenue, is not available from the source.
- Report text is written by fixed rules, not an AI language model.
- The app is not yet deployed.

## Future enhancements
- Deploy with HTTPS and logging.
- Test more endpoints and calculations (RSI, MACD, ratios).
- Add an AI language model for summaries.
