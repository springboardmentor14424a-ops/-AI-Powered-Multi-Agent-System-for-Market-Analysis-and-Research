import cors from 'cors';
import express, { type Request, type Response } from 'express';
import { z } from 'zod';
import { GEMINI_MODEL, isGeminiConfigured } from './agents/geminiClient.ts';
import { validateAndNormalizeOhlcv } from './analytics/ohlcvValidator.ts';
import { getDatabase, type StockPilotDatabase } from './db/database.ts';
import { createRequireAuth, rateLimit, type AuthRequest } from './middleware/auth.ts';
import { normalizeTickerForExchange, searchInstruments } from './providers/instrumentCatalog.ts';
import {
  CSRF_COOKIE_NAME,
  loginLocalUser,
  registerLocalUser,
  SESSION_COOKIE_NAME,
} from './services/authService.ts';
import {
  DurableResearchTaskQueue,
  getTaskQueue,
} from './services/taskManager.ts';
import { formatReportMarkdown, formatReportPdfBuffer } from './utils/reportFormatter.ts';
import type { ConsolidatedReport, MarketCode } from '../src/types/stockpilot.ts';

const RegisterSchema = z
  .object({
    fullName: z.string().trim().min(2, 'Full name must be at least 2 characters.').max(120),
    email: z.string().trim().email('Please enter a valid email address.').max(254),
    password: z
      .string()
      .min(8, 'Password must be at least 8 characters.')
      .max(128),
    confirmPassword: z.string().min(8).max(128),
  })
  .refine((d) => d.password === d.confirmPassword, {
    message: 'Passwords do not match.',
    path: ['confirmPassword'],
  });

const LoginSchema = z.object({
  email: z.string().trim().email('Valid email is required.').max(254),
  password: z.string().min(1, 'Password is required.').max(128),
});

const PreferencesSchema = z.object({
  fullName: z.string().trim().min(2).max(120).optional(),
  preferredMarket: z.enum(['NSE', 'BSE', 'NASDAQ', 'NYSE']),
  defaultPeriod: z.enum(['1M', '3M', '6M', '1Y', '5Y']),
  theme: z.enum(['light', 'dark']).optional(),
});

const WatchlistAddSchema = z.object({
  ticker: z.string().trim().min(1).max(24),
  companyName: z.string().trim().min(1).max(160),
  exchange: z.enum(['NSE', 'BSE', 'NASDAQ', 'NYSE']),
  providerSymbol: z.string().trim().min(1).max(32).optional(),
  currency: z.string().trim().min(1).max(12).optional(),
  sector: z.string().trim().max(120).optional(),
  industry: z.string().trim().max(120).optional(),
  provider: z.string().trim().max(80).optional(),
});

const OhlcvBarSchema = z.object({
  date: z.string().min(4).max(32),
  open: z.number().positive(),
  high: z.number().positive(),
  low: z.number().positive(),
  close: z.number().positive(),
  adjClose: z.number().positive().optional(),
  volume: z.number().nonnegative(),
});

const SaveDatasetSchema = z.object({
  fileName: z.string().trim().min(1).max(180),
  ticker: z.string().trim().min(1).max(24),
  companyName: z.string().trim().min(1).max(160),
  exchange: z.enum(['NSE', 'BSE', 'NASDAQ', 'NYSE']),
  currency: z.string().trim().min(1).max(12),
  dateFrom: z.string().min(4).max(32),
  dateTo: z.string().min(4).max(32),
  validationSummary: z.any(),
  rows: z.array(OhlcvBarSchema).min(2).max(2500),
});

const CreateTaskSchema = z.object({
  ticker: z.string().trim().min(1).max(24),
  companyName: z.string().trim().min(1).max(160),
  exchange: z.enum(['NSE', 'BSE', 'NASDAQ', 'NYSE']),
  providerSymbol: z.string().trim().min(1).max(32).optional(),
  currency: z.string().trim().min(1).max(12).optional(),
  sector: z.string().trim().max(120).optional(),
  industry: z.string().trim().max(120).optional(),
  period: z.enum(['1M', '3M', '6M', '1Y', '5Y']),
  dataSourceMode: z.enum(['live', 'demo', 'csv_import']).default('live'),
  idempotencyKey: z.string().trim().min(1).max(128).optional(),
  forceRefresh: z.boolean().optional(),
  customBars: z.array(OhlcvBarSchema).max(2500).optional(),
});

function setSessionCookies(req: Request, res: Response, accessToken: string, csrfToken: string): void {
  const isSecure = req.secure || req.headers['x-forwarded-proto'] === 'https';
  res.cookie(SESSION_COOKIE_NAME, accessToken, {
    httpOnly: true,
    secure: isSecure,
    sameSite: isSecure ? 'none' : 'lax',
    path: '/',
    maxAge: 24 * 60 * 60 * 1000,
  });
  res.cookie(CSRF_COOKIE_NAME, csrfToken, {
    httpOnly: false,
    secure: isSecure,
    sameSite: isSecure ? 'none' : 'lax',
    path: '/',
    maxAge: 24 * 60 * 60 * 1000,
  });
}

function clearSessionCookies(req: Request, res: Response): void {
  const isSecure = req.secure || req.headers['x-forwarded-proto'] === 'https';
  res.clearCookie(SESSION_COOKIE_NAME, {
    httpOnly: true,
    secure: isSecure,
    sameSite: isSecure ? 'none' : 'lax',
    path: '/',
  });
  res.clearCookie(CSRF_COOKIE_NAME, {
    httpOnly: false,
    secure: isSecure,
    sameSite: isSecure ? 'none' : 'lax',
    path: '/',
  });
}

export async function createApiApp(options?: {
  db?: StockPilotDatabase;
  queue?: DurableResearchTaskQueue;
}) {
  const app = express();
  app.set('trust proxy', 1);

  const db = options?.db ?? (await getDatabase());
  await db.init();
  const queue = options?.queue ?? (await getTaskQueue());
  const requireAuth = createRequireAuth(async () => db);

  const allowedOrigins = process.env.APP_URL
    ? [process.env.APP_URL, 'http://localhost:3000', 'http://127.0.0.1:3000']
    : ['http://localhost:3000', 'http://127.0.0.1:3000'];

  app.use(
    cors({
      origin: (origin, callback) => {
        if (!origin) {
          callback(null, true);
          return;
        }
        try {
          const parsed = new URL(origin);
          const isLocal = parsed.hostname === 'localhost' || parsed.hostname === '127.0.0.1';
          const isRunApp = parsed.protocol === 'https:' && parsed.hostname.endsWith('.run.app');
          if (allowedOrigins.includes(origin) || isLocal || isRunApp) {
            callback(null, true);
            return;
          }
        } catch {
          // Reject invalid origin below
        }
        callback(null, false);
      },
      credentials: true,
    }),
  );

  // Baseline security headers
  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    next();
  });

  app.use(express.json({ limit: '4mb' }));

  // Public Health Endpoint
  app.get('/api/v1/health', (_req, res) => {
    res.json({
      status: 'ok',
      service: 'stockpilot-api',
      databaseDialect: db.dialect,
      workerId: queue.workerId,
      aiConfigured: isGeminiConfigured(),
      aiModel: GEMINI_MODEL,
      supportedMarkets: ['NSE', 'BSE', 'NASDAQ', 'NYSE'],
      timestamp: new Date().toISOString(),
    });
  });

  // --- Auth Endpoints ---

  app.post('/api/v1/auth/register', rateLimit(20, 60_000), async (req, res) => {
    const parsed = RegisterSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(422).json({
        error: parsed.error.issues[0]?.message || 'Validation failed for registration.',
        details: parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
      });
      return;
    }

    const result = await registerLocalUser(db, parsed.data);
    if (!result.ok) {
      res.status(result.status).json({ error: result.error });
      return;
    }

    setSessionCookies(req, res, result.accessToken, result.csrfToken);
    res.status(201).json({
      user: result.profile,
      accessToken: result.accessToken,
      csrfToken: result.csrfToken,
      expiresAt: result.expiresAt,
    });
  });

  app.post('/api/v1/auth/login', rateLimit(30, 60_000), async (req, res) => {
    const parsed = LoginSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(422).json({
        error: parsed.error.issues[0]?.message || 'Valid email and password are required.',
      });
      return;
    }

    const result = await loginLocalUser(db, parsed.data);
    if (!result.ok) {
      res.status(result.status).json({ error: result.error });
      return;
    }

    setSessionCookies(req, res, result.accessToken, result.csrfToken);
    res.json({
      user: result.profile,
      accessToken: result.accessToken,
      csrfToken: result.csrfToken,
      expiresAt: result.expiresAt,
    });
  });


  app.post('/api/v1/auth/logout', requireAuth, async (req: AuthRequest, res) => {
    if (req.user?.sessionId) {
      await db.revokeSession(req.user.sessionId);
    }
    clearSessionCookies(req, res);
    res.json({ ok: true });
  });

  app.get('/api/v1/auth/me', requireAuth, async (req: AuthRequest, res) => {
    const profile = await db.getUserProfile(req.user!.uid);
    if (!profile) {
      res.status(401).json({ error: 'Account not found or inactive.' });
      return;
    }
    res.json({ user: profile });
  });

  // --- Preferences ---

  app.get('/api/v1/preferences', requireAuth, async (req: AuthRequest, res) => {
    const profile = await db.getUserProfile(req.user!.uid);
    if (!profile) {
      res.status(404).json({ error: 'User profile not found.' });
      return;
    }
    res.json({ preferences: profile });
  });

  app.put('/api/v1/preferences', requireAuth, async (req: AuthRequest, res) => {
    const parsed = PreferencesSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(422).json({
        error: 'Validation failed for preferences.',
        details: parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
      });
      return;
    }

    const updated = await db.updateUserPreferences(req.user!.uid, parsed.data);
    if (!updated) {
      res.status(404).json({ error: 'User profile not found.' });
      return;
    }
    res.json({ preferences: updated });
  });

  // --- Instrument Search ---

  app.get(
    '/api/v1/instruments/search',
    requireAuth,
    rateLimit(40, 60_000),
    async (req: AuthRequest, res) => {
      try {
        const q = typeof req.query.q === 'string' ? req.query.q : '';
        const marketParam =
          typeof req.query.market === 'string' ? req.query.market.toUpperCase() : 'ALL';
        const allowedMarkets = new Set(['NSE', 'BSE', 'NASDAQ', 'NYSE', 'ALL']);
        if (!allowedMarkets.has(marketParam)) {
          res.status(422).json({
            error: 'Invalid market filter. Expected NSE, BSE, NASDAQ, NYSE, or ALL.',
          });
          return;
        }
        const result = await searchInstruments(q, marketParam as MarketCode | 'ALL');
        res.json(result);
      } catch (err) {
        console.error('Instrument search error:', err);
        res.status(500).json({ error: 'Instrument lookup failed.' });
      }
    },
  );

  // --- Watchlist ---

  app.get('/api/v1/watchlist', requireAuth, async (req: AuthRequest, res) => {
    const items = await db.listWatchlist(req.user!.uid);
    res.json({ items });
  });

  app.post('/api/v1/watchlist', requireAuth, async (req: AuthRequest, res) => {
    const parsed = WatchlistAddSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(422).json({ error: 'Invalid instrument fields for watchlist.' });
      return;
    }
    const b = parsed.data;
    const norm = normalizeTickerForExchange(b.ticker, b.exchange);
    const { item, created } = await db.addToWatchlist(req.user!.uid, {
      ticker: norm.localTicker,
      companyName: b.companyName,
      exchange: b.exchange,
      providerSymbol: b.providerSymbol || norm.providerSymbol,
      currency: b.currency || norm.currency,
      sector: b.sector,
      industry: b.industry,
      provider: b.provider || 'stockpilot-catalog',
    });
    res.status(created ? 201 : 200).json({ item, deduplicated: !created });
  });

  app.delete('/api/v1/watchlist/:savedStockId', requireAuth, async (req: AuthRequest, res) => {
    const deleted = await db.removeFromWatchlist(req.user!.uid, String(req.params.savedStockId));
    if (!deleted) {
      res.status(404).json({ error: 'Watchlist item not found.' });
      return;
    }
    res.json({ ok: true });
  });

  // --- Imported Datasets ---

  app.post(
    '/api/v1/datasets/validate',
    requireAuth,
    rateLimit(20, 60_000),
    (req: AuthRequest, res) => {
      try {
        const rows = Array.isArray(req.body?.rows) ? req.body.rows : [];
        if (rows.length === 0 || rows.length > 2500) {
          res.status(422).json({ error: 'Dataset must contain between 1 and 2,500 rows.' });
          return;
        }
        const validated = validateAndNormalizeOhlcv(rows, {
          provider: 'user-csv-import',
          provenance: 'user_imported',
        });
        res.json(validated);
      } catch (err) {
        console.error('Dataset validation error:', err);
        res.status(422).json({ error: 'Failed to validate uploaded OHLCV rows.' });
      }
    },
  );

  app.get('/api/v1/datasets', requireAuth, async (req: AuthRequest, res) => {
    const items = await db.listImportedDatasets(req.user!.uid);
    res.json({ items });
  });

  app.post('/api/v1/datasets', requireAuth, async (req: AuthRequest, res) => {
    const parsed = SaveDatasetSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(422).json({ error: 'Invalid dataset payload.' });
      return;
    }
    const saved = await db.saveImportedDataset(req.user!.uid, {
      fileName: parsed.data.fileName,
      ticker: parsed.data.ticker.toUpperCase(),
      companyName: parsed.data.companyName,
      exchange: parsed.data.exchange,
      currency: parsed.data.currency.toUpperCase(),
      rowCount: parsed.data.rows.length,
      dateFrom: parsed.data.dateFrom,
      dateTo: parsed.data.dateTo,
      validationSummary: parsed.data.validationSummary,
      rows: parsed.data.rows,
    });
    res.status(201).json({ dataset: saved });
  });

  app.delete('/api/v1/datasets/:datasetId', requireAuth, async (req: AuthRequest, res) => {
    const deleted = await db.deleteImportedDataset(req.user!.uid, String(req.params.datasetId));
    if (!deleted) {
      res.status(404).json({ error: 'Imported dataset not found.' });
      return;
    }
    res.json({ ok: true });
  });

  // --- Research Tasks & Reports ---

  app.post(
    '/api/v1/research-tasks',
    requireAuth,
    rateLimit(20, 60_000),
    async (req: AuthRequest, res) => {
      const parsed = CreateTaskSchema.safeParse(req.body);
      if (!parsed.success) {
        res.status(422).json({
          error: 'Validation failed for research request.',
          details: parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`),
        });
        return;
      }

      const body = parsed.data;
      if (body.dataSourceMode === 'csv_import' && (!body.customBars || body.customBars.length < 2)) {
        res.status(422).json({
          error: 'CSV import mode requires at least 2 validated OHLCV bars.',
        });
        return;
      }

      const headerIdem = req.get('idempotency-key')?.trim();
      const norm = normalizeTickerForExchange(body.ticker, body.exchange);
      const { task, deduplicated } = await queue.enqueueTask({
        userId: req.user!.uid,
        instrument: {
          ticker: norm.localTicker,
          companyName: body.companyName,
          exchange: body.exchange,
          providerSymbol: body.providerSymbol || norm.providerSymbol,
          currency: body.currency || norm.currency,
          sector: body.sector,
          industry: body.industry,
          provider: body.dataSourceMode === 'demo' ? 'stockpilot-offline-demo' : 'yahoo-finance',
        },
        period: body.period,
        dataSourceMode: body.dataSourceMode,
        idempotencyKey: body.idempotencyKey || headerIdem,
        customBars: body.customBars,
        forceRefresh: body.forceRefresh,
      });

      res.status(deduplicated ? 200 : 201).json({
        taskId: task.id,
        status: task.status,
        agentStatuses: task.agentStatuses,
        statusUrl: `/api/v1/research-tasks/${task.id}`,
        streamUrl: `/api/v1/research-tasks/${task.id}/stream`,
        deduplicated,
      });
    },
  );

  app.get('/api/v1/research-tasks', requireAuth, async (req: AuthRequest, res) => {
    const limit = Math.min(100, Math.max(1, Number(req.query.limit ?? 40) || 40));
    const offset = Math.max(0, Number(req.query.offset ?? 0) || 0);
    const items = await db.listTasksForUser(req.user!.uid, limit, offset);
    res.json({ items, limit, offset });
  });

  app.get('/api/v1/research-tasks/:taskId', requireAuth, async (req: AuthRequest, res) => {
    const snapshot = await queue.getTaskSnapshotForUser(String(req.params.taskId), req.user!.uid);
    if (!snapshot) {
      res.status(404).json({ error: 'Research task not found.' });
      return;
    }
    res.json(snapshot);
  });

  app.get('/api/v1/research-tasks/:taskId/stream', requireAuth, async (req: AuthRequest, res) => {
    const uid = req.user!.uid;
    const taskId = String(req.params.taskId);
    const initialSnapshot = await queue.getTaskSnapshotForUser(taskId, uid);
    if (!initialSnapshot) {
      res.status(404).json({ error: 'Research task not found.' });
      return;
    }

    res.setHeader('Content-Type', 'text/event-stream');
    res.setHeader('Cache-Control', 'no-cache');
    res.setHeader('Connection', 'keep-alive');

    const sendEvent = (eventType: string, payload: unknown) => {
      res.write(`event: ${eventType}\ndata: ${JSON.stringify(payload)}\n\n`);
    };

    sendEvent('progress', initialSnapshot);

    if (['completed', 'partial', 'failed', 'cancelled'].includes(initialSnapshot.status)) {
      res.end();
      return;
    }

    const unsubscribe = await queue.subscribeToTask(taskId, uid, (snapshot) => {
      sendEvent('progress', snapshot);
      if (['completed', 'partial', 'failed', 'cancelled'].includes(snapshot.status)) {
        unsubscribe?.();
        res.end();
      }
    });

    req.on('close', () => {
      unsubscribe?.();
    });
  });

  app.post('/api/v1/research-tasks/:taskId/cancel', requireAuth, async (req: AuthRequest, res) => {
    const cancelled = await queue.cancelTaskForUser(String(req.params.taskId), req.user!.uid);
    if (!cancelled) {
      res.status(404).json({ error: 'Research task not found.' });
      return;
    }
    res.json({
      taskId: cancelled.id,
      status: cancelled.status,
    });
  });

  app.delete('/api/v1/research-tasks/:taskId', requireAuth, async (req: AuthRequest, res) => {
    const deleted = await db.softDeleteTask(String(req.params.taskId), req.user!.uid);
    if (!deleted) {
      res.status(404).json({ error: 'Research task not found.' });
      return;
    }
    res.json({ ok: true });
  });

  app.get('/api/v1/research-tasks/:taskId/report', requireAuth, async (req: AuthRequest, res) => {
    const reportRow = await db.getLatestReportForTaskUser(String(req.params.taskId), req.user!.uid);
    if (!reportRow) {
      res.status(404).json({ error: 'Research report not found.' });
      return;
    }
    res.json({
      reportId: reportRow.reportId,
      version: reportRow.version,
      status: reportRow.status,
      createdAt: reportRow.createdAt,
      report: reportRow.reportData,
    });
  });

  app.get('/api/v1/research-reports/:reportId/export', requireAuth, async (req: AuthRequest, res) => {
    const reportRow = await db.getReportByIdOrTaskIdForUser(
      String(req.params.reportId),
      req.user!.uid,
    );
    if (!reportRow) {
      res.status(404).json({ error: 'Research report not found.' });
      return;
    }

    const report: ConsolidatedReport = reportRow.reportData;
    const format = typeof req.query.format === 'string' ? req.query.format.toLowerCase() : 'json';

    if (format === 'md' || format === 'markdown') {
      const md = formatReportMarkdown(report);
      res.setHeader('Content-Type', 'text/markdown; charset=utf-8');
      res.setHeader(
        'Content-Disposition',
        `attachment; filename="StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_v${report.version}.md"`,
      );
      res.send(md);
      return;
    }

    if (format === 'pdf') {
      const pdfBuf = formatReportPdfBuffer(report);
      res.setHeader('Content-Type', 'application/pdf');
      res.setHeader(
        'Content-Disposition',
        `attachment; filename="StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_v${report.version}.pdf"`,
      );
      res.send(pdfBuf);
      return;
    }

    if (format === 'json') {
      res.json(report);
      return;
    }

    res.status(422).json({ error: 'Unsupported export format. Use format=md, format=pdf, or format=json.' });
  });

  return { app, db, queue };
}
