# StockPilot — Requirements Traceability Matrix

This document maps requirements from the attached specifications (*AI-Powered Multi-Agent System for Market Analysis and Research*, *Module 1: User Authentication & Research Workspace*, and *StockPilot V2.0 Implementation Specification*) to verified modules, database collections, API routes, and automated tests in this repository.

---

## 1. Authentication, User Isolation & Workspace (Module 1)

| Requirement | Implementation | Security / Validation |
| --- | --- | --- |
| User Sign-In & Verified Session | Firebase Authentication (`GoogleAuthProvider` popup) in `src/components/AuthScreen.tsx`, `src/lib/firebase.ts` | Server routes verify Firebase ID token JWT via `firebase-admin` in `server/middleware/auth.ts` (`requireAuth`). Firestore rules enforce `isVerifiedUser()`. |
| User Profile & Preferences (`NSE`, `BSE`, `NASDAQ`, `NYSE`; `1M`, `3M`, `6M`, `1Y`, `5Y`; Light/Dark theme) | `src/components/PreferencesView.tsx`, `src/services/firestoreWorkspace.ts` (`users/{uid}`) | Schema & allowed enum validation enforced in `firestore.rules` (`isValidUser`). Preferences act as defaults and can be overridden per task. |
| Deduplicated Watchlist | `src/components/WatchlistView.tsx`, `src/services/firestoreWorkspace.ts` (`watchlist/{uid}_{exchange}_{ticker}`) | Deterministic document ID prevents duplicate same-user exchange+ticker entries. `isValidWatchlistItem` validates ownership and fields. |
| User-Scoped Research History | `src/components/HistoryView.tsx`, `src/services/firestoreWorkspace.ts` (`researchTasks`) | Ownership (`userId == request.auth.uid`) verified on all reads/writes/deletes in `firestore.rules` and server-side task ownership check (`task.userId !== user.uid` -> `403`). |

> **Persistence & Auth Architecture Note:** This workspace implements persistence and authentication using **Firebase Authentication** and **Cloud Firestore** (`firebase-applet-config.json`, `firestore.rules`, `firebase-blueprint.json`), with Firebase ID token JWT verification on Express API endpoints (`/api/v1/*`).

---

## 2. Exchange-Aware Instrument Identity & Market Data Validation

| Requirement | Implementation | Verified By |
| --- | --- | --- |
| Exchange-aware search (`NSE`, `BSE`, `NASDAQ`, `NYSE`) storing ticker, exchange, providerSymbol, currency separately | `server/providers/instrumentCatalog.ts`, `GET /api/v1/instruments/search` | `DashboardView.tsx`, `WatchlistView.tsx` |
| OHLCV data normalization, positive prices, High/Low consistency, chronological sorting, duplicate date removal, staleness flagging | `server/analytics/ohlcvValidator.ts` (`validateAndNormalizeOhlcv`) | `tests/analytics.test.ts` |
| Provenance & price basis tracking (`provider_fetched`, `cached`, `user_imported`, `demo_sample`; `adjusted`/`unadjusted`) | `OhlcvValidationSummary` in `src/types/stockpilot.ts`, `server/providers/marketDataAdapter.ts` | `tests/analytics.test.ts`, `tests/workflow.test.ts` |
| Custom CSV / Excel upload & server validation | `src/utils/datasetParser.ts`, `src/components/ImportDataView.tsx`, `POST /api/v1/datasets/validate` | `src/services/firestoreWorkspace.ts` (`importedDatasets`) |

---

## 3. Deterministic Financial, Technical, Risk & ML Calculations

| Metric / Feature | Implementation | Guardrails & Tests |
| --- | --- | --- |
| `P/E`, `P/B`, `ROE` (avg equity), `Revenue Growth (YoY)`, `Net Margin`, `Debt-to-Equity`, `FCF` | `server/analytics/fundamentalMath.ts` (`computeFundamentalMetrics`) | Non-positive EPS/BVPS/Equity marked `not_meaningful`; missing inputs marked `unavailable` (never `0`). Tested in `tests/analytics.test.ts`. |
| `SMA(20/50)`, `EMA(12/26)`, `Wilder RSI(14)`, `MACD(12,26,9)`, 20-day Support/Resistance | `server/analytics/technicalMath.ts` (`buildTechnicalAnalysis`) | Explicit warm-up windows (`unavailable` when sessions insufficient). Tested in `tests/analytics.test.ts`. |
| Annualized Volatility (`252d` log-return sample stdev), Maximum Drawdown + Peak/Trough dates, `1-Day 95% Historical VaR` | `server/analytics/technicalMath.ts`, `server/agents/specialistAgents.ts` (`runRiskAgent`) | Tested in `tests/analytics.test.ts`. |
| Time-ordered Walk-Forward L2 Logistic Classifier (`>= 60` bars, 70/30 split, zero future leakage) | `server/analytics/mlBaseline.ts` (`runWalkForwardMlBaseline`) | Includes explicit `nonPredictiveNotice`. Tested in `tests/analytics.test.ts`. |

---

## 4. Multi-Agent Orchestration, Guardrails & Report Generation

| Requirement | Implementation | Guardrails & Tests |
| --- | --- | --- |
| Typed Supervisor State Graph (`queued -> running -> completed | partial | failed | cancelled`) | `server/agents/supervisorGraph.ts` (`executeSupervisorWorkflow`), `server/services/taskManager.ts` | Parallel dispatch of Fundamental/Technical/News agents, bounded retries, cooperative cancellation. Tested in `tests/workflow.test.ts`. |
| Real-time progress streaming & async task execution | `POST /api/v1/research-tasks` (`201`), `GET /api/v1/research-tasks/:taskId/stream` (SSE), `POST .../cancel` | Non-blocking task creation + idempotency key deduplication (`Idempotency-Key`). |
| Prompt-injection fencing & news quality hygiene | `server/providers/newsAdapter.ts` (SHA-256 title dedup, `http`/`https` check, staleness filter, control-char stripping), `server/agents/geminiClient.ts` | Retrieved news headlines wrapped as untrusted evidence with explicit system instruction guardrails. |
| Evidence claim tagging (`source_fact`, `calculated_metric`, `ai_interpretation`) & Cross-Agent Conflicts | `server/agents/specialistAgents.ts`, `runRiskAgent` | Conflicts surfaced explicitly without forced consensus. Tested in `tests/workflow.test.ts`. |
| Partial-report gating (fail only if essential price series missing; never fabricate missing data) | `executeSupervisorWorkflow` in `server/agents/supervisorGraph.ts` | Tested via `csv_import` partial report and <2-bar failure tests in `tests/workflow.test.ts`. |
| Persisted Report Persistence Gate & Versioned Markdown/PDF Export | `finalizeTaskAndPersistArtifacts` in `src/services/firestoreWorkspace.ts`, `src/utils/reportExport.ts` | Specialist `agentResults` and `reports/v1` written before task status transitions to `completed`/`partial`. Markdown & PDF reflect exact saved report. |

---

## 5. Verification Commands & Security Checks

- `npm test` — Runs Vitest suites (`tests/analytics.test.ts`, `tests/workflow.test.ts`).
- `npm run lint` — Runs `tsc --noEmit` across backend, shared types, and frontend.
- `npm run build` — Builds production Vite bundle (`dist/`).
- `npx eslint firestore.rules` — Validates Firestore security rules against `@firebase/eslint-plugin-security-rules`.
