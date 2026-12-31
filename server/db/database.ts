import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { Pool } from 'pg';
import type {
  AgentName,
  AgentStatus,
  AgentStructuredOutput,
  AnalysisPeriod,
  ConsolidatedReport,
  DataSourceMode,
  ImportedDatasetRecord,
  Instrument,
  MarketCode,
  OhlcvBar,
  OhlcvValidationSummary,
  ResearchTaskRecord,
  TaskStatus,
  ThemeMode,
  UserProfile,
  WatchlistItem,
} from '../../src/types/stockpilot.ts';

export interface DbUserRow {
  userId: string;
  fullName: string;
  normalizedEmail: string;
  passwordHash: string;
  authProvider: 'local';
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface DbSessionRow {
  sessionId: string;
  userId: string;
  expiresAt: string;
  revokedAt: string | null;
  createdAt: string;
}

export interface DbTaskRecord extends ResearchTaskRecord {
  instrumentId: string;
  customBars?: OhlcvBar[];
  forceRefresh: boolean;
  attemptCount: number;
  maxAttempts: number;
  leaseOwner: string | null;
  leaseExpiresAt: string | null;
  nextRetryAt: string | null;
  lastErrorCategory: string | null;
  startedAt: string | null;
  deletedAt: string | null;
}

export interface DbReportRecord {
  reportId: string;
  taskId: string;
  version: number;
  status: 'draft' | 'final' | 'partial' | 'superseded';
  title: string;
  summary: string;
  limitations: string[];
  reportData: ConsolidatedReport;
  createdAt: string;
}

export interface DbTaskEventRow {
  eventId: string;
  taskId: string;
  eventType: string;
  statusFrom: string | null;
  statusTo: string | null;
  message: string;
  metadata: Record<string, unknown>;
  createdAt: string;
}

interface SqlDriver {
  dialect: 'sqlite' | 'postgres';
  exec(sql: string): Promise<void>;
  get<T = Record<string, unknown>>(sql: string, params?: unknown[]): Promise<T | undefined>;
  all<T = Record<string, unknown>>(sql: string, params?: unknown[]): Promise<T[]>;
  run(sql: string, params?: unknown[]): Promise<{ changes: number }>;
  close(): Promise<void>;
}

function toPgPlaceholders(sql: string): string {
  let idx = 0;
  return sql.replace(/\?/g, () => {
    idx += 1;
    return `$${idx}`;
  });
}

class SqliteDriver implements SqlDriver {
  dialect: 'sqlite' = 'sqlite';
  private db: DatabaseSync;

  constructor(dbPath: string) {
    if (dbPath !== ':memory:') {
      fs.mkdirSync(path.dirname(dbPath), { recursive: true });
    }
    this.db = new DatabaseSync(dbPath);
    this.db.exec('PRAGMA journal_mode = WAL;');
    this.db.exec('PRAGMA foreign_keys = ON;');
    this.db.exec('PRAGMA busy_timeout = 5000;');
  }

  async exec(sql: string): Promise<void> {
    this.db.exec(sql);
  }

  async get<T = Record<string, unknown>>(sql: string, params: unknown[] = []): Promise<T | undefined> {
    const stmt = this.db.prepare(sql);
    return stmt.get(...(params as any[])) as T | undefined;
  }

  async all<T = Record<string, unknown>>(sql: string, params: unknown[] = []): Promise<T[]> {
    const stmt = this.db.prepare(sql);
    return stmt.all(...(params as any[])) as T[];
  }

  async run(sql: string, params: unknown[] = []): Promise<{ changes: number }> {
    const stmt = this.db.prepare(sql);
    const info = stmt.run(...(params as any[]));
    return { changes: Number(info.changes ?? 0) };
  }

  async close(): Promise<void> {
    this.db.close();
  }
}

class PostgresDriver implements SqlDriver {
  dialect: 'postgres' = 'postgres';
  private pool: Pool;

  constructor(connectionString: string) {
    this.pool = new Pool({ connectionString });
  }

  async exec(sql: string): Promise<void> {
    await this.pool.query(sql);
  }

  async get<T = Record<string, unknown>>(sql: string, params: unknown[] = []): Promise<T | undefined> {
    const res = await this.pool.query(toPgPlaceholders(sql), params);
    return res.rows[0] as T | undefined;
  }

  async all<T = Record<string, unknown>>(sql: string, params: unknown[] = []): Promise<T[]> {
    const res = await this.pool.query(toPgPlaceholders(sql), params);
    return res.rows as T[];
  }

  async run(sql: string, params: unknown[] = []): Promise<{ changes: number }> {
    const res = await this.pool.query(toPgPlaceholders(sql), params);
    return { changes: res.rowCount ?? 0 };
  }

  async close(): Promise<void> {
    await this.pool.end();
  }
}

export class StockPilotDatabase {
  private driver: SqlDriver;
  private initialized = false;

  constructor(options?: { databaseUrl?: string; sqlitePath?: string }) {
    const rawDbUrl = (options?.databaseUrl ?? process.env.DATABASE_URL ?? '').trim();
    const hasPlaceholder = rawDbUrl.includes('YOUR_POSTGRES_PASSWORD');
    const pgUrl = rawDbUrl.startsWith('postgresql+psycopg://')
      ? `postgresql://${rawDbUrl.slice('postgresql+psycopg://'.length)}`
      : rawDbUrl;
    if (!hasPlaceholder && (pgUrl.startsWith('postgres://') || pgUrl.startsWith('postgresql://'))) {
      this.driver = new PostgresDriver(pgUrl);
    } else {
      const sqlitePath =
        options?.sqlitePath ??
        process.env.STOCKPILOT_DB_PATH ??
        path.resolve(process.cwd(), '.stockpilot', 'stockpilot.db');
      this.driver = new SqliteDriver(sqlitePath);
    }
  }

  get dialect(): 'sqlite' | 'postgres' {
    return this.driver.dialect;
  }

  async init(): Promise<void> {
    if (this.initialized) return;

    const ddl = `
      CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY,
        full_name TEXT NOT NULL,
        normalized_email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        auth_provider TEXT NOT NULL DEFAULT 'local',
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS user_sessions (
        session_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL,
        revoked_at TEXT,
        created_at TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions(user_id);

      CREATE TABLE IF NOT EXISTS user_preferences (
        user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
        preferred_market TEXT NOT NULL DEFAULT 'NSE',
        default_analysis_period TEXT NOT NULL DEFAULT '1Y',
        theme TEXT NOT NULL DEFAULT 'light',
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS instruments (
        instrument_id TEXT PRIMARY KEY,
        canonical_name TEXT NOT NULL,
        exchange_code TEXT NOT NULL,
        ticker TEXT NOT NULL,
        provider_symbol TEXT NOT NULL,
        currency TEXT NOT NULL,
        sector TEXT,
        industry TEXT,
        provider TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (exchange_code, ticker, provider)
      );
      CREATE INDEX IF NOT EXISTS idx_instruments_exch_ticker ON instruments(exchange_code, ticker);

      CREATE TABLE IF NOT EXISTS saved_stocks (
        saved_stock_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id) ON DELETE RESTRICT,
        created_at TEXT NOT NULL,
        UNIQUE (user_id, instrument_id)
      );
      CREATE INDEX IF NOT EXISTS idx_saved_stocks_user_id ON saved_stocks(user_id);

      CREATE TABLE IF NOT EXISTS research_tasks (
        task_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE RESTRICT,
        instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id) ON DELETE RESTRICT,
        requested_period TEXT NOT NULL,
        data_source_mode TEXT NOT NULL,
        status TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        agent_statuses_json TEXT NOT NULL,
        custom_bars_json TEXT,
        force_refresh INTEGER NOT NULL DEFAULT 0,
        attempt_count INTEGER NOT NULL DEFAULT 0,
        max_attempts INTEGER NOT NULL DEFAULT 3,
        lease_owner TEXT,
        lease_expires_at TEXT,
        next_retry_at TEXT,
        last_error_category TEXT,
        error_summary TEXT NOT NULL DEFAULT '',
        duration_ms INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        started_at TEXT,
        completed_at TEXT,
        updated_at TEXT NOT NULL,
        deleted_at TEXT,
        UNIQUE (user_id, idempotency_key)
      );
      CREATE INDEX IF NOT EXISTS idx_research_tasks_user_id ON research_tasks(user_id);
      CREATE INDEX IF NOT EXISTS idx_research_tasks_status_created ON research_tasks(status, created_at);

      CREATE TABLE IF NOT EXISTS task_events (
        event_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
        event_type TEXT NOT NULL,
        status_from TEXT,
        status_to TEXT,
        message TEXT NOT NULL,
        metadata_json TEXT NOT NULL,
        created_at TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_task_events_task_id ON task_events(task_id, created_at);

      CREATE TABLE IF NOT EXISTS agent_results (
        result_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES research_tasks(task_id) ON DELETE RESTRICT,
        agent_name TEXT NOT NULL,
        status TEXT NOT NULL,
        schema_version TEXT NOT NULL DEFAULT 'v1',
        output_json TEXT NOT NULL,
        error_category TEXT,
        error_message TEXT,
        started_at TEXT NOT NULL,
        completed_at TEXT,
        UNIQUE (task_id, agent_name)
      );
      CREATE INDEX IF NOT EXISTS idx_agent_results_task_id ON agent_results(task_id);

      CREATE TABLE IF NOT EXISTS source_documents (
        source_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES research_tasks(task_id) ON DELETE RESTRICT,
        source_type TEXT NOT NULL,
        title TEXT NOT NULL,
        publisher TEXT NOT NULL,
        source_url TEXT,
        published_at TEXT,
        retrieved_at TEXT NOT NULL,
        content_hash TEXT,
        metadata_json TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_source_documents_task_id ON source_documents(task_id);
      CREATE INDEX IF NOT EXISTS idx_source_documents_published_at ON source_documents(published_at);

      CREATE TABLE IF NOT EXISTS data_snapshots (
        snapshot_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES research_tasks(task_id) ON DELETE RESTRICT,
        provider TEXT NOT NULL,
        instrument_id TEXT NOT NULL REFERENCES instruments(instrument_id) ON DELETE RESTRICT,
        retrieved_at TEXT NOT NULL,
        data_type TEXT NOT NULL,
        currency TEXT NOT NULL,
        interval TEXT NOT NULL,
        date_range TEXT NOT NULL,
        adjusted_basis TEXT NOT NULL,
        storage_hash TEXT NOT NULL,
        validation_summary_json TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_data_snapshots_task_id ON data_snapshots(task_id);

      CREATE TABLE IF NOT EXISTS research_reports (
        report_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES research_tasks(task_id) ON DELETE RESTRICT,
        version INTEGER NOT NULL,
        status TEXT NOT NULL,
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        limitations_json TEXT NOT NULL,
        report_content_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (task_id, version)
      );
      CREATE INDEX IF NOT EXISTS idx_research_reports_task_id ON research_reports(task_id);

      CREATE TABLE IF NOT EXISTS imported_datasets (
        dataset_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        file_name TEXT NOT NULL,
        ticker TEXT NOT NULL,
        company_name TEXT NOT NULL,
        exchange TEXT NOT NULL,
        currency TEXT NOT NULL,
        row_count INTEGER NOT NULL,
        date_from TEXT NOT NULL,
        date_to TEXT NOT NULL,
        validation_summary_json TEXT NOT NULL,
        rows_json TEXT NOT NULL,
        created_at TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_imported_datasets_user_id ON imported_datasets(user_id);
    `;

    const statements = ddl
      .split(';')
      .map((s) => s.trim())
      .filter(Boolean);
    for (const stmt of statements) {
      await this.driver.exec(stmt);
    }
    this.initialized = true;
  }

  async close(): Promise<void> {
    await this.driver.close();
  }

  // --- Users & Sessions ---

  async findUserByEmail(normalizedEmail: string): Promise<DbUserRow | null> {
    const row = await this.driver.get<any>(
      'SELECT user_id, full_name, normalized_email, password_hash, auth_provider, is_active, created_at, updated_at FROM users WHERE normalized_email = ?',
      [normalizedEmail],
    );
    return row ? this.mapUserRow(row) : null;
  }

  async findUserById(userId: string): Promise<DbUserRow | null> {
    const row = await this.driver.get<any>(
      'SELECT user_id, full_name, normalized_email, password_hash, auth_provider, is_active, created_at, updated_at FROM users WHERE user_id = ?',
      [userId],
    );
    return row ? this.mapUserRow(row) : null;
  }

  async createUser(params: {
    userId?: string;
    fullName: string;
    normalizedEmail: string;
    passwordHash: string;
    authProvider?: 'local';
  }): Promise<DbUserRow> {
    const now = new Date().toISOString();
    const userId = params.userId ?? `usr_${crypto.randomUUID().replace(/-/g, '').slice(0, 20)}`;
    const authProvider = params.authProvider ?? 'local';

    await this.driver.run(
      `INSERT INTO users (user_id, full_name, normalized_email, password_hash, auth_provider, is_active, created_at, updated_at)
       VALUES (?, ?, ?, ?, ?, 1, ?, ?)`,
      [userId, params.fullName, params.normalizedEmail, params.passwordHash, authProvider, now, now],
    );

    await this.driver.run(
      `INSERT INTO user_preferences (user_id, preferred_market, default_analysis_period, theme, updated_at)
       VALUES (?, 'NSE', '1Y', 'light', ?)`,
      [userId, now],
    );

    return {
      userId,
      fullName: params.fullName,
      normalizedEmail: params.normalizedEmail,
      passwordHash: params.passwordHash,
      authProvider,
      isActive: true,
      createdAt: now,
      updatedAt: now,
    };
  }

  async createSession(params: { sessionId: string; userId: string; expiresAt: string }): Promise<DbSessionRow> {
    const now = new Date().toISOString();
    await this.driver.run(
      `INSERT INTO user_sessions (session_id, user_id, expires_at, revoked_at, created_at)
       VALUES (?, ?, ?, NULL, ?)`,
      [params.sessionId, params.userId, params.expiresAt, now],
    );
    return {
      sessionId: params.sessionId,
      userId: params.userId,
      expiresAt: params.expiresAt,
      revokedAt: null,
      createdAt: now,
    };
  }

  async getSession(sessionId: string): Promise<DbSessionRow | null> {
    const row = await this.driver.get<any>(
      'SELECT session_id, user_id, expires_at, revoked_at, created_at FROM user_sessions WHERE session_id = ?',
      [sessionId],
    );
    if (!row) return null;
    return {
      sessionId: String(row.session_id),
      userId: String(row.user_id),
      expiresAt: String(row.expires_at),
      revokedAt: row.revoked_at ? String(row.revoked_at) : null,
      createdAt: String(row.created_at),
    };
  }

  async revokeSession(sessionId: string): Promise<void> {
    await this.driver.run(
      'UPDATE user_sessions SET revoked_at = COALESCE(revoked_at, ?) WHERE session_id = ?',
      [new Date().toISOString(), sessionId],
    );
  }

  async getUserProfile(userId: string): Promise<UserProfile | null> {
    const row = await this.driver.get<any>(
      `SELECT u.user_id, u.full_name, u.normalized_email, u.created_at,
              COALESCE(p.preferred_market, 'NSE') AS preferred_market,
              COALESCE(p.default_analysis_period, '1Y') AS default_analysis_period,
              COALESCE(p.theme, 'light') AS theme,
              COALESCE(p.updated_at, u.updated_at) AS updated_at
       FROM users u
       LEFT JOIN user_preferences p ON p.user_id = u.user_id
       WHERE u.user_id = ?`,
      [userId],
    );
    if (!row) return null;
    return {
      uid: String(row.user_id),
      fullName: String(row.full_name),
      email: String(row.normalized_email),
      preferredMarket: String(row.preferred_market) as MarketCode,
      defaultPeriod: String(row.default_analysis_period) as AnalysisPeriod,
      theme: (String(row.theme) === 'dark' ? 'dark' : 'light') as ThemeMode,
      createdAt: String(row.created_at),
      updatedAt: String(row.updated_at),
    };
  }

  async updateUserPreferences(
    userId: string,
    updates: {
      fullName?: string;
      preferredMarket: MarketCode;
      defaultPeriod: AnalysisPeriod;
      theme?: ThemeMode;
    },
  ): Promise<UserProfile | null> {
    const now = new Date().toISOString();
    if (updates.fullName && updates.fullName.trim().length > 0) {
      await this.driver.run('UPDATE users SET full_name = ?, updated_at = ? WHERE user_id = ?', [
        updates.fullName.trim().slice(0, 120),
        now,
        userId,
      ]);
    }
    const existing = await this.driver.get<any>(
      'SELECT theme FROM user_preferences WHERE user_id = ?',
      [userId],
    );
    const nextTheme = updates.theme ?? (existing?.theme === 'dark' ? 'dark' : 'light');
    if (existing) {
      await this.driver.run(
        `UPDATE user_preferences
         SET preferred_market = ?, default_analysis_period = ?, theme = ?, updated_at = ?
         WHERE user_id = ?`,
        [updates.preferredMarket, updates.defaultPeriod, nextTheme, now, userId],
      );
    } else {
      await this.driver.run(
        `INSERT INTO user_preferences (user_id, preferred_market, default_analysis_period, theme, updated_at)
         VALUES (?, ?, ?, ?, ?)`,
        [userId, updates.preferredMarket, updates.defaultPeriod, nextTheme, now],
      );
    }
    return this.getUserProfile(userId);
  }

  // --- Instruments & Watchlist ---

  async upsertInstrument(inst: Instrument): Promise<{ instrumentId: string } & Instrument> {
    const existing = await this.driver.get<any>(
      `SELECT instrument_id, canonical_name, exchange_code, ticker, provider_symbol, currency, sector, industry, provider
       FROM instruments WHERE exchange_code = ? AND ticker = ? AND provider = ?`,
      [inst.exchange, inst.ticker, inst.provider],
    );
    if (existing) {
      return {
        instrumentId: String(existing.instrument_id),
        ticker: String(existing.ticker),
        companyName: String(existing.canonical_name),
        exchange: String(existing.exchange_code) as MarketCode,
        providerSymbol: String(existing.provider_symbol),
        currency: String(existing.currency),
        sector: existing.sector ? String(existing.sector) : undefined,
        industry: existing.industry ? String(existing.industry) : undefined,
        provider: String(existing.provider),
      };
    }

    const instrumentId = `inst_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    const now = new Date().toISOString();
    await this.driver.run(
      `INSERT INTO instruments (instrument_id, canonical_name, exchange_code, ticker, provider_symbol, currency, sector, industry, provider, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        instrumentId,
        inst.companyName.slice(0, 160),
        inst.exchange,
        inst.ticker,
        inst.providerSymbol,
        inst.currency,
        inst.sector ?? null,
        inst.industry ?? null,
        inst.provider,
        now,
      ],
    );
    return { instrumentId, ...inst };
  }

  async listWatchlist(userId: string): Promise<WatchlistItem[]> {
    const rows = await this.driver.all<any>(
      `SELECT s.saved_stock_id, s.user_id, s.created_at,
              i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM saved_stocks s
       JOIN instruments i ON i.instrument_id = s.instrument_id
       WHERE s.user_id = ?
       ORDER BY s.created_at DESC
       LIMIT 100`,
      [userId],
    );
    return rows.map((r) => ({
      id: String(r.saved_stock_id),
      userId: String(r.user_id),
      ticker: String(r.ticker),
      companyName: String(r.canonical_name),
      exchange: String(r.exchange_code) as MarketCode,
      providerSymbol: String(r.provider_symbol),
      currency: String(r.currency),
      createdAt: String(r.created_at),
    }));
  }

  async addToWatchlist(userId: string, inst: Instrument): Promise<{ item: WatchlistItem; created: boolean }> {
    const canonical = await this.upsertInstrument(inst);
    const existing = await this.driver.get<any>(
      `SELECT s.saved_stock_id, s.user_id, s.created_at,
              i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM saved_stocks s
       JOIN instruments i ON i.instrument_id = s.instrument_id
       WHERE s.user_id = ? AND i.exchange_code = ? AND i.ticker = ?`,
      [userId, canonical.exchange, canonical.ticker],
    );
    if (existing) {
      return {
        created: false,
        item: {
          id: String(existing.saved_stock_id),
          userId: String(existing.user_id),
          ticker: String(existing.ticker),
          companyName: String(existing.canonical_name),
          exchange: String(existing.exchange_code) as MarketCode,
          providerSymbol: String(existing.provider_symbol),
          currency: String(existing.currency),
          createdAt: String(existing.created_at),
        },
      };
    }

    const savedStockId = `stk_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    const now = new Date().toISOString();
    await this.driver.run(
      `INSERT INTO saved_stocks (saved_stock_id, user_id, instrument_id, created_at)
       VALUES (?, ?, ?, ?)`,
      [savedStockId, userId, canonical.instrumentId, now],
    );
    return {
      created: true,
      item: {
        id: savedStockId,
        userId,
        ticker: canonical.ticker,
        companyName: canonical.companyName,
        exchange: canonical.exchange,
        providerSymbol: canonical.providerSymbol,
        currency: canonical.currency,
        createdAt: now,
      },
    };
  }

  async removeFromWatchlist(userId: string, savedStockId: string): Promise<boolean> {
    const res = await this.driver.run(
      'DELETE FROM saved_stocks WHERE saved_stock_id = ? AND user_id = ?',
      [savedStockId, userId],
    );
    return res.changes > 0;
  }

  // --- Imported Datasets ---

  async saveImportedDataset(
    userId: string,
    dataset: Omit<ImportedDatasetRecord, 'id' | 'userId' | 'createdAt'>,
  ): Promise<ImportedDatasetRecord> {
    const id = `ds_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    const now = new Date().toISOString();
    const rows = dataset.rows.slice(0, 2500);
    await this.driver.run(
      `INSERT INTO imported_datasets (dataset_id, user_id, file_name, ticker, company_name, exchange, currency, row_count, date_from, date_to, validation_summary_json, rows_json, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        id,
        userId,
        dataset.fileName.slice(0, 180),
        dataset.ticker,
        dataset.companyName.slice(0, 160),
        dataset.exchange,
        dataset.currency,
        rows.length,
        dataset.dateFrom,
        dataset.dateTo,
        JSON.stringify(dataset.validationSummary),
        JSON.stringify(rows),
        now,
      ],
    );
    return {
      id,
      userId,
      fileName: dataset.fileName.slice(0, 180),
      ticker: dataset.ticker,
      companyName: dataset.companyName.slice(0, 160),
      exchange: dataset.exchange,
      currency: dataset.currency,
      rowCount: rows.length,
      dateFrom: dataset.dateFrom,
      dateTo: dataset.dateTo,
      validationSummary: dataset.validationSummary,
      rows,
      createdAt: now,
    };
  }

  async listImportedDatasets(userId: string): Promise<ImportedDatasetRecord[]> {
    const rows = await this.driver.all<any>(
      `SELECT dataset_id, user_id, file_name, ticker, company_name, exchange, currency, row_count, date_from, date_to, validation_summary_json, rows_json, created_at
       FROM imported_datasets WHERE user_id = ? ORDER BY created_at DESC LIMIT 50`,
      [userId],
    );
    return rows.map((r) => ({
      id: String(r.dataset_id),
      userId: String(r.user_id),
      fileName: String(r.file_name),
      ticker: String(r.ticker),
      companyName: String(r.company_name),
      exchange: String(r.exchange) as MarketCode,
      currency: String(r.currency),
      rowCount: Number(r.row_count),
      dateFrom: String(r.date_from),
      dateTo: String(r.date_to),
      validationSummary: JSON.parse(String(r.validation_summary_json)) as OhlcvValidationSummary,
      rows: JSON.parse(String(r.rows_json)) as OhlcvBar[],
      createdAt: String(r.created_at),
    }));
  }

  async deleteImportedDataset(userId: string, datasetId: string): Promise<boolean> {
    const res = await this.driver.run(
      'DELETE FROM imported_datasets WHERE dataset_id = ? AND user_id = ?',
      [datasetId, userId],
    );
    return res.changes > 0;
  }

  // --- Research Tasks, Queue & Audit Artifacts ---

  async createOrGetTask(params: {
    userId: string;
    instrument: Instrument;
    period: AnalysisPeriod;
    dataSourceMode: DataSourceMode;
    idempotencyKey: string;
    customBars?: OhlcvBar[];
    forceRefresh?: boolean;
    maxAttempts?: number;
  }): Promise<{ task: DbTaskRecord; deduplicated: boolean }> {
    const existing = await this.driver.get<any>(
      `SELECT t.*, i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM research_tasks t
       JOIN instruments i ON i.instrument_id = t.instrument_id
       WHERE t.user_id = ? AND t.idempotency_key = ?`,
      [params.userId, params.idempotencyKey],
    );
    if (existing) {
      return { task: this.mapTaskRow(existing), deduplicated: true };
    }

    const inst = await this.upsertInstrument(params.instrument);
    const taskId = `task_${crypto.randomUUID().replace(/-/g, '').slice(0, 20)}`;
    const now = new Date().toISOString();
    const initialStatuses: Record<AgentName | 'report', AgentStatus> = {
      fundamental: 'pending',
      technical: 'pending',
      news: 'pending',
      risk: 'pending',
      report: 'pending',
    };

    await this.driver.run(
      `INSERT INTO research_tasks (
         task_id, user_id, instrument_id, requested_period, data_source_mode, status, idempotency_key,
         agent_statuses_json, custom_bars_json, force_refresh, attempt_count, max_attempts,
         error_summary, duration_ms, created_at, updated_at
       ) VALUES (?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, 0, ?, '', 0, ?, ?)`,
      [
        taskId,
        params.userId,
        inst.instrumentId,
        params.period,
        params.dataSourceMode,
        params.idempotencyKey,
        JSON.stringify(initialStatuses),
        params.customBars ? JSON.stringify(params.customBars) : null,
        params.forceRefresh ? 1 : 0,
        params.maxAttempts ?? 3,
        now,
        now,
      ],
    );

    await this.appendTaskEvent({
      taskId,
      eventType: 'task_queued',
      statusFrom: null,
      statusTo: 'queued',
      message: 'Research task persisted and queued for background worker execution.',
      metadata: {
        exchange: inst.exchange,
        ticker: inst.ticker,
        period: params.period,
        mode: params.dataSourceMode,
      },
    });

    const created = (await this.getTaskForUser(taskId, params.userId))!;
    return { task: created, deduplicated: false };
  }

  async getTaskForUser(taskId: string, userId: string): Promise<DbTaskRecord | null> {
    const row = await this.driver.get<any>(
      `SELECT t.*, i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM research_tasks t
       JOIN instruments i ON i.instrument_id = t.instrument_id
       WHERE t.task_id = ? AND t.user_id = ? AND t.deleted_at IS NULL`,
      [taskId, userId],
    );
    return row ? this.mapTaskRow(row) : null;
  }

  async getTaskByIdInternal(taskId: string): Promise<DbTaskRecord | null> {
    const row = await this.driver.get<any>(
      `SELECT t.*, i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM research_tasks t
       JOIN instruments i ON i.instrument_id = t.instrument_id
       WHERE t.task_id = ?`,
      [taskId],
    );
    return row ? this.mapTaskRow(row) : null;
  }

  async listTasksForUser(userId: string, limit = 40, offset = 0): Promise<ResearchTaskRecord[]> {
    const rows = await this.driver.all<any>(
      `SELECT t.*, i.ticker, i.canonical_name, i.exchange_code, i.provider_symbol, i.currency
       FROM research_tasks t
       JOIN instruments i ON i.instrument_id = t.instrument_id
       WHERE t.user_id = ? AND t.deleted_at IS NULL
       ORDER BY t.created_at DESC
       LIMIT ? OFFSET ?`,
      [userId, limit, offset],
    );
    return rows.map((r) => this.mapTaskRow(r));
  }

  async softDeleteTask(taskId: string, userId: string): Promise<boolean> {
    const now = new Date().toISOString();
    const res = await this.driver.run(
      'UPDATE research_tasks SET deleted_at = ?, updated_at = ? WHERE task_id = ? AND user_id = ? AND deleted_at IS NULL',
      [now, now, taskId, userId],
    );
    return res.changes > 0;
  }

  async claimNextEligibleTask(workerId: string, leaseSeconds = 30): Promise<DbTaskRecord | null> {
    const now = new Date();
    const nowIso = now.toISOString();
    const leaseExpiresIso = new Date(now.getTime() + leaseSeconds * 1000).toISOString();

    if (this.dialect === 'postgres') {
      const row = await this.driver.get<any>(
        `WITH next_task AS (
           SELECT task_id FROM research_tasks
           WHERE status = 'queued'
             AND deleted_at IS NULL
             AND (next_retry_at IS NULL OR next_retry_at <= ?)
           ORDER BY created_at ASC
           FOR UPDATE SKIP LOCKED
           LIMIT 1
         )
         UPDATE research_tasks t
         SET status = 'running',
             lease_owner = ?,
             lease_expires_at = ?,
             attempt_count = attempt_count + 1,
             started_at = COALESCE(started_at, ?),
             updated_at = ?
         FROM next_task
         WHERE t.task_id = next_task.task_id
         RETURNING t.task_id`,
        [nowIso, workerId, leaseExpiresIso, nowIso, nowIso],
      );
      if (!row?.task_id) return null;
      return this.getTaskByIdInternal(String(row.task_id));
    }

    // SQLite atomic conditional claim
    const candidate = await this.driver.get<{ task_id: string }>(
      `SELECT task_id FROM research_tasks
       WHERE status = 'queued'
         AND deleted_at IS NULL
         AND (next_retry_at IS NULL OR next_retry_at <= ?)
       ORDER BY created_at ASC
       LIMIT 1`,
      [nowIso],
    );
    if (!candidate) return null;

    const updated = await this.driver.run(
      `UPDATE research_tasks
       SET status = 'running',
           lease_owner = ?,
           lease_expires_at = ?,
           attempt_count = attempt_count + 1,
           started_at = COALESCE(started_at, ?),
           updated_at = ?
       WHERE task_id = ? AND status = 'queued'`,
      [workerId, leaseExpiresIso, nowIso, nowIso, candidate.task_id],
    );
    if (updated.changes === 0) return null;

    await this.appendTaskEvent({
      taskId: candidate.task_id,
      eventType: 'task_claimed',
      statusFrom: 'queued',
      statusTo: 'running',
      message: `Worker ${workerId} claimed task lease until ${leaseExpiresIso}.`,
      metadata: { workerId, leaseExpiresIso },
    });

    return this.getTaskByIdInternal(candidate.task_id);
  }

  async renewTaskLease(taskId: string, workerId: string, leaseSeconds = 30): Promise<boolean> {
    const now = new Date();
    const leaseExpiresIso = new Date(now.getTime() + leaseSeconds * 1000).toISOString();
    const res = await this.driver.run(
      `UPDATE research_tasks
       SET lease_expires_at = ?, updated_at = ?
       WHERE task_id = ? AND status = 'running' AND lease_owner = ?`,
      [leaseExpiresIso, now.toISOString(), taskId, workerId],
    );
    return res.changes > 0;
  }

  async recoverStaleTasks(options?: { currentWorkerId?: string; forceRecoverForeign?: boolean }): Promise<{
    requeued: string[];
    finalizedFromExistingReport: string[];
    failedExhausted: string[];
  }> {
    const nowIso = new Date().toISOString();
    const staleRows = await this.driver.all<any>(
      `SELECT task_id, lease_owner, lease_expires_at, attempt_count, max_attempts
       FROM research_tasks
       WHERE status = 'running'`,
    );

    const requeued: string[] = [];
    const finalizedFromExistingReport: string[] = [];
    const failedExhausted: string[] = [];

    for (const row of staleRows) {
      const taskId = String(row.task_id);
      const leaseExp = row.lease_expires_at ? String(row.lease_expires_at) : '';
      const isExpired = !leaseExp || leaseExp <= nowIso;
      const isForeignOnBoot =
        Boolean(options?.forceRecoverForeign) &&
        Boolean(options?.currentWorkerId) &&
        String(row.lease_owner ?? '') !== options!.currentWorkerId;

      if (!isExpired && !isForeignOnBoot) continue;

      // If a report was already persisted before crash, finalize cleanly without re-running or duplicating!
      const existingReport = await this.getLatestReportForTaskInternal(taskId);
      if (existingReport) {
        const terminalStatus: TaskStatus =
          existingReport.status === 'final' ? 'completed' : 'partial';
        await this.driver.run(
          `UPDATE research_tasks
           SET status = ?, lease_owner = NULL, lease_expires_at = NULL, completed_at = COALESCE(completed_at, ?), updated_at = ?
           WHERE task_id = ? AND status = 'running'`,
          [terminalStatus, nowIso, nowIso, taskId],
        );
        await this.appendTaskEvent({
          taskId,
          eventType: 'lease_recovered_report_present',
          statusFrom: 'running',
          statusTo: terminalStatus,
          message: `Recovered crashed task cleanly using existing persisted report v${existingReport.version}.`,
          metadata: { reportId: existingReport.reportId },
        });
        finalizedFromExistingReport.push(taskId);
        continue;
      }

      const attempts = Number(row.attempt_count ?? 0);
      const maxAttempts = Number(row.max_attempts ?? 3);
      if (attempts < maxAttempts) {
        await this.driver.run(
          `UPDATE research_tasks
           SET status = 'queued',
               lease_owner = NULL,
               lease_expires_at = NULL,
               next_retry_at = ?,
               last_error_category = 'worker_lease_expired',
               error_summary = 'Previous worker lease expired; automatically requeued for recovery.',
               updated_at = ?
           WHERE task_id = ? AND status = 'running'`,
          [nowIso, nowIso, taskId],
        );
        await this.appendTaskEvent({
          taskId,
          eventType: 'lease_recovered_requeued',
          statusFrom: 'running',
          statusTo: 'queued',
          message: `Expired worker lease recovered (attempt ${attempts}/${maxAttempts}); requeued for execution.`,
          metadata: { attempts, maxAttempts },
        });
        requeued.push(taskId);
      } else {
        await this.driver.run(
          `UPDATE research_tasks
           SET status = 'failed',
               lease_owner = NULL,
               lease_expires_at = NULL,
               last_error_category = 'max_attempts_exhausted',
               error_summary = 'Task failed after exhausting maximum worker recovery attempts.',
               completed_at = ?,
               updated_at = ?
           WHERE task_id = ? AND status = 'running'`,
          [nowIso, nowIso, taskId],
        );
        await this.appendTaskEvent({
          taskId,
          eventType: 'lease_recovery_exhausted',
          statusFrom: 'running',
          statusTo: 'failed',
          message: `Task exceeded max recovery attempts (${maxAttempts}) and was marked failed.`,
          metadata: { attempts, maxAttempts },
        });
        failedExhausted.push(taskId);
      }
    }

    return { requeued, finalizedFromExistingReport, failedExhausted };
  }

  async updateTaskProgress(
    taskId: string,
    agentStatuses: Record<AgentName | 'report', AgentStatus>,
    message: string,
  ): Promise<void> {
    await this.driver.run(
      'UPDATE research_tasks SET agent_statuses_json = ?, updated_at = ? WHERE task_id = ?',
      [JSON.stringify(agentStatuses), new Date().toISOString(), taskId],
    );
    await this.appendTaskEvent({
      taskId,
      eventType: 'agent_progress',
      statusFrom: 'running',
      statusTo: 'running',
      message,
      metadata: { agentStatuses },
    });
  }

  async saveAgentResult(taskId: string, result: AgentStructuredOutput): Promise<void> {
    const compact = { ...result };
    delete compact.chartSeries;
    const now = new Date().toISOString();
    const existing = await this.driver.get<{ result_id: string }>(
      'SELECT result_id FROM agent_results WHERE task_id = ? AND agent_name = ?',
      [taskId, result.agentName],
    );

    if (existing) {
      await this.driver.run(
        `UPDATE agent_results
         SET status = ?, output_json = ?, error_message = ?, completed_at = ?
         WHERE result_id = ?`,
        [result.status, JSON.stringify(compact), result.errorMessage ?? null, now, existing.result_id],
      );
    } else {
      const resultId = `res_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
      await this.driver.run(
        `INSERT INTO agent_results (result_id, task_id, agent_name, status, schema_version, output_json, error_category, error_message, started_at, completed_at)
         VALUES (?, ?, ?, ?, 'v1', ?, ?, ?, ?, ?)`,
        [
          resultId,
          taskId,
          result.agentName,
          result.status,
          JSON.stringify(compact),
          result.status === 'failed' ? 'agent_execution_error' : null,
          result.errorMessage ?? null,
          now,
          now,
        ],
      );
    }
  }

  async listAgentResults(taskId: string): Promise<Partial<Record<AgentName, AgentStructuredOutput>>> {
    const rows = await this.driver.all<any>(
      'SELECT agent_name, output_json FROM agent_results WHERE task_id = ?',
      [taskId],
    );
    const out: Partial<Record<AgentName, AgentStructuredOutput>> = {};
    for (const r of rows) {
      const name = String(r.agent_name) as AgentName;
      out[name] = JSON.parse(String(r.output_json)) as AgentStructuredOutput;
    }
    return out;
  }

  async saveDataSnapshot(params: {
    taskId: string;
    instrumentId: string;
    provider: string;
    retrievedAt: string;
    dataType: string;
    currency: string;
    interval: string;
    dateRange: string;
    adjustedBasis: string;
    storageHash: string;
    validationSummary: unknown;
  }): Promise<void> {
    const snapshotId = `snap_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    await this.driver.run(
      `INSERT INTO data_snapshots (snapshot_id, task_id, provider, instrument_id, retrieved_at, data_type, currency, interval, date_range, adjusted_basis, storage_hash, validation_summary_json)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        snapshotId,
        params.taskId,
        params.provider,
        params.instrumentId,
        params.retrievedAt,
        params.dataType,
        params.currency,
        params.interval,
        params.dateRange,
        params.adjustedBasis,
        params.storageHash,
        JSON.stringify(params.validationSummary),
      ],
    );
  }

  async replaceSourceDocuments(taskId: string, sources: ConsolidatedReport['sources']): Promise<void> {
    await this.driver.run('DELETE FROM source_documents WHERE task_id = ?', [taskId]);
    for (const s of sources) {
      const sourceId = `src_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
      await this.driver.run(
        `INSERT INTO source_documents (source_id, task_id, source_type, title, publisher, source_url, published_at, retrieved_at, content_hash, metadata_json)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        [
          sourceId,
          taskId,
          s.sourceType,
          s.title.slice(0, 260),
          s.provider.slice(0, 120),
          s.url ?? null,
          s.publishedAt ?? null,
          s.retrievedAt,
          s.contentHash ?? null,
          JSON.stringify({}),
        ],
      );
    }
  }

  async saveReportVersion(report: ConsolidatedReport): Promise<DbReportRecord> {
    const existing = await this.driver.get<any>(
      'SELECT * FROM research_reports WHERE task_id = ? AND version = ?',
      [report.taskId, report.version],
    );
    if (existing) {
      return this.mapReportRow(existing);
    }

    const reportId = `rpt_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    const now = new Date().toISOString();
    await this.driver.run(
      `INSERT INTO research_reports (report_id, task_id, version, status, title, summary, limitations_json, report_content_json, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        reportId,
        report.taskId,
        report.version,
        report.status,
        report.title.slice(0, 240),
        report.executiveSummary.slice(0, 6000),
        JSON.stringify(report.uncertaintyAndLimitations),
        JSON.stringify(report),
        now,
      ],
    );
    return {
      reportId,
      taskId: report.taskId,
      version: report.version,
      status: report.status,
      title: report.title,
      summary: report.executiveSummary,
      limitations: report.uncertaintyAndLimitations,
      reportData: report,
      createdAt: now,
    };
  }

  async finalizeTaskStatus(params: {
    taskId: string;
    status: TaskStatus;
    agentStatuses: Record<AgentName | 'report', AgentStatus>;
    errorSummary: string;
    durationMs: number;
    errorCategory?: string | null;
  }): Promise<void> {
    const now = new Date().toISOString();
    await this.driver.run(
      `UPDATE research_tasks
       SET status = ?,
           agent_statuses_json = ?,
           error_summary = ?,
           last_error_category = ?,
           duration_ms = ?,
           lease_owner = NULL,
           lease_expires_at = NULL,
           completed_at = ?,
           updated_at = ?
       WHERE task_id = ?`,
      [
        params.status,
        JSON.stringify(params.agentStatuses),
        (params.errorSummary || '').slice(0, 1000),
        params.errorCategory ?? null,
        Math.max(0, Math.round(params.durationMs)),
        now,
        now,
        params.taskId,
      ],
    );
    await this.appendTaskEvent({
      taskId: params.taskId,
      eventType: 'task_finalized',
      statusFrom: 'running',
      statusTo: params.status,
      message: `Task finalized with status: ${params.status}.`,
      metadata: { durationMs: params.durationMs, errorSummary: params.errorSummary },
    });
  }

  async requestTaskCancellation(taskId: string, userId: string): Promise<DbTaskRecord | null> {
    const task = await this.getTaskForUser(taskId, userId);
    if (!task) return null;
    if (['completed', 'partial', 'failed', 'cancelled'].includes(task.status)) {
      return task;
    }
    const now = new Date().toISOString();
    await this.driver.run(
      `UPDATE research_tasks
       SET status = 'cancelled',
           lease_owner = NULL,
           lease_expires_at = NULL,
           error_summary = 'Cancelled by authenticated user.',
           completed_at = ?,
           updated_at = ?
       WHERE task_id = ? AND user_id = ? AND status IN ('queued', 'running')`,
      [now, now, taskId, userId],
    );
    await this.appendTaskEvent({
      taskId,
      eventType: 'task_cancelled',
      statusFrom: task.status,
      statusTo: 'cancelled',
      message: 'Cancellation requested by user.',
      metadata: {},
    });
    return this.getTaskForUser(taskId, userId);
  }

  async getLatestReportForTaskUser(taskId: string, userId: string): Promise<DbReportRecord | null> {
    const row = await this.driver.get<any>(
      `SELECT r.*
       FROM research_reports r
       JOIN research_tasks t ON t.task_id = r.task_id
       WHERE r.task_id = ? AND t.user_id = ? AND t.deleted_at IS NULL
       ORDER BY r.version DESC
       LIMIT 1`,
      [taskId, userId],
    );
    return row ? this.mapReportRow(row) : null;
  }

  async getReportByIdOrTaskIdForUser(id: string, userId: string): Promise<DbReportRecord | null> {
    const byReportId = await this.driver.get<any>(
      `SELECT r.*
       FROM research_reports r
       JOIN research_tasks t ON t.task_id = r.task_id
       WHERE r.report_id = ? AND t.user_id = ? AND t.deleted_at IS NULL
       LIMIT 1`,
      [id, userId],
    );
    if (byReportId) return this.mapReportRow(byReportId);
    return this.getLatestReportForTaskUser(id, userId);
  }

  async getLatestReportForTaskInternal(taskId: string): Promise<DbReportRecord | null> {
    const row = await this.driver.get<any>(
      'SELECT * FROM research_reports WHERE task_id = ? ORDER BY version DESC LIMIT 1',
      [taskId],
    );
    return row ? this.mapReportRow(row) : null;
  }

  async appendTaskEvent(params: {
    taskId: string;
    eventType: string;
    statusFrom: string | null;
    statusTo: string | null;
    message: string;
    metadata: Record<string, unknown>;
  }): Promise<void> {
    const eventId = `evt_${crypto.randomUUID().replace(/-/g, '').slice(0, 18)}`;
    await this.driver.run(
      `INSERT INTO task_events (event_id, task_id, event_type, status_from, status_to, message, metadata_json, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
      [
        eventId,
        params.taskId,
        params.eventType,
        params.statusFrom,
        params.statusTo,
        params.message.slice(0, 1000),
        JSON.stringify(params.metadata ?? {}),
        new Date().toISOString(),
      ],
    );
  }

  async listTaskEvents(taskId: string, limit = 40): Promise<DbTaskEventRow[]> {
    const rows = await this.driver.all<any>(
      'SELECT * FROM task_events WHERE task_id = ? ORDER BY created_at ASC LIMIT ?',
      [taskId, limit],
    );
    return rows.map((r) => ({
      eventId: String(r.event_id),
      taskId: String(r.task_id),
      eventType: String(r.event_type),
      statusFrom: r.status_from ? String(r.status_from) : null,
      statusTo: r.status_to ? String(r.status_to) : null,
      message: String(r.message),
      metadata: JSON.parse(String(r.metadata_json || '{}')),
      createdAt: String(r.created_at),
    }));
  }

  async queryRaw<T = Record<string, unknown>>(sql: string, params: unknown[] = []): Promise<T[]> {
    return this.driver.all<T>(sql, params);
  }

  async executeRaw(sql: string, params: unknown[] = []): Promise<{ changes: number }> {
    return this.driver.run(sql, params);
  }

  // --- Row Mappers ---

  private mapUserRow(r: any): DbUserRow {
    return {
      userId: String(r.user_id),
      fullName: String(r.full_name),
      normalizedEmail: String(r.normalized_email),
      passwordHash: String(r.password_hash),
      authProvider: 'local',
      isActive: Boolean(Number(r.is_active ?? 1)),
      createdAt: String(r.created_at),
      updatedAt: String(r.updated_at),
    };
  }

  private mapTaskRow(r: any): DbTaskRecord {
    return {
      id: String(r.task_id),
      userId: String(r.user_id),
      instrumentId: String(r.instrument_id),
      ticker: String(r.ticker),
      companyName: String(r.canonical_name),
      exchange: String(r.exchange_code) as MarketCode,
      providerSymbol: String(r.provider_symbol),
      currency: String(r.currency),
      period: String(r.requested_period) as AnalysisPeriod,
      dataSourceMode: String(r.data_source_mode) as DataSourceMode,
      status: String(r.status) as TaskStatus,
      idempotencyKey: String(r.idempotency_key),
      agentStatuses: JSON.parse(String(r.agent_statuses_json)),
      customBars: r.custom_bars_json ? (JSON.parse(String(r.custom_bars_json)) as OhlcvBar[]) : undefined,
      forceRefresh: Boolean(Number(r.force_refresh ?? 0)),
      attemptCount: Number(r.attempt_count ?? 0),
      maxAttempts: Number(r.max_attempts ?? 3),
      leaseOwner: r.lease_owner ? String(r.lease_owner) : null,
      leaseExpiresAt: r.lease_expires_at ? String(r.lease_expires_at) : null,
      nextRetryAt: r.next_retry_at ? String(r.next_retry_at) : null,
      lastErrorCategory: r.last_error_category ? String(r.last_error_category) : null,
      errorSummary: String(r.error_summary ?? ''),
      durationMs: Number(r.duration_ms ?? 0),
      createdAt: String(r.created_at),
      startedAt: r.started_at ? String(r.started_at) : null,
      updatedAt: String(r.updated_at),
      completedAt: r.completed_at ? String(r.completed_at) : undefined,
      deletedAt: r.deleted_at ? String(r.deleted_at) : null,
    };
  }

  private mapReportRow(r: any): DbReportRecord {
    return {
      reportId: String(r.report_id),
      taskId: String(r.task_id),
      version: Number(r.version),
      status: String(r.status) as DbReportRecord['status'],
      title: String(r.title),
      summary: String(r.summary),
      limitations: JSON.parse(String(r.limitations_json || '[]')),
      reportData: JSON.parse(String(r.report_content_json)) as ConsolidatedReport,
      createdAt: String(r.created_at),
    };
  }
}

let defaultDb: StockPilotDatabase | null = null;

export async function getDatabase(): Promise<StockPilotDatabase> {
  if (!defaultDb) {
    defaultDb = new StockPilotDatabase();
    await defaultDb.init();
  }
  return defaultDb;
}
