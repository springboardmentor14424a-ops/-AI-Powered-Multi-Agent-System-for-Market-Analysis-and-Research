import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import type { AddressInfo } from 'node:net';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { createApiApp } from '../server/app.ts';
import { StockPilotDatabase } from '../server/db/database.ts';
import { DurableResearchTaskQueue } from '../server/services/taskManager.ts';
import { parseCsvText } from '../src/utils/datasetParser.ts';

let server: http.Server;
let baseUrl = '';
let tempDir = '';
let db: StockPilotDatabase;
let queue: DurableResearchTaskQueue;

async function jsonReq<T = any>(
  route: string,
  options: {
    method?: string;
    token?: string;
    cookie?: string;
    csrf?: string;
    body?: unknown;
  } = {},
): Promise<{ status: number; data: T; rawHeaders: Headers; text: string }> {
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.cookie) headers.Cookie = options.cookie;
  if (options.csrf) headers['X-CSRF-Token'] = options.csrf;
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';

  const resp = await fetch(`${baseUrl}${route}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  const text = await resp.text();
  let data = {} as T;
  try {
    data = JSON.parse(text) as T;
  } catch {
    // Non-JSON responses (e.g. Markdown or PDF)
  }
  return { status: resp.status, data, rawHeaders: resp.headers, text };
}

describe('End-to-End API, Relational Persistence, Auth, Ownership Isolation & Worker Recovery', () => {
  beforeAll(async () => {
    tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'stockpilot-int-'));
    db = new StockPilotDatabase({ sqlitePath: path.join(tempDir, 'integration.db') });
    await db.init();
    queue = new DurableResearchTaskQueue({
      db,
      workerId: 'int_worker_1',
      leaseSeconds: 20,
      pollIntervalMs: 5000,
    });
    const created = await createApiApp({ db, queue });
    server = http.createServer(created.app);
    await new Promise<void>((resolve) => {
      server.listen(0, '127.0.0.1', () => resolve());
    });
    const addr = server.address() as AddressInfo;
    baseUrl = `http://127.0.0.1:${addr.port}`;
  });

  afterAll(async () => {
    queue.stop();
    await new Promise<void>((resolve) => server.close(() => resolve()));
    await db.close();
    fs.rmSync(tempDir, { recursive: true, force: true });
  });

  it('enforces registration validation, password hashing, safe login errors, CSRF checks, and session revocation', async () => {
    const mismatch = await jsonReq('/api/v1/auth/register', {
      method: 'POST',
      body: {
        fullName: 'Bad User',
        email: 'bad@example.com',
        password: 'Password123!',
        confirmPassword: 'Password123X',
      },
    });
    expect(mismatch.status).toBe(422);

    const reg = await jsonReq<{ user: { uid: string; email: string }; accessToken: string; csrfToken: string }>(
      '/api/v1/auth/register',
      {
        method: 'POST',
        body: {
          fullName: 'Priya Nair',
          email: 'Priya.Nair@Example.com',
          password: 'StrongPassword!2026',
          confirmPassword: 'StrongPassword!2026',
        },
      },
    );
    expect(reg.status).toBe(201);
    expect(reg.data.user.email).toBe('priya.nair@example.com');
    expect((reg.data as any).passwordHash).toBeUndefined();

    // Verify plaintext password is never stored in relational users table
    const storedUsers = await db.queryRaw<{ password_hash: string }>(
      'SELECT password_hash FROM users WHERE normalized_email = ?',
      ['priya.nair@example.com'],
    );
    expect(storedUsers.length).toBe(1);
    expect(storedUsers[0].password_hash).toMatch(/^scrypt\$/);
    expect(storedUsers[0].password_hash).not.toContain('StrongPassword!2026');

    // Duplicate registration blocked with 409
    const dup = await jsonReq('/api/v1/auth/register', {
      method: 'POST',
      body: {
        fullName: 'Priya Clone',
        email: 'priya.nair@example.com',
        password: 'StrongPassword!2026',
        confirmPassword: 'StrongPassword!2026',
      },
    });
    expect(dup.status).toBe(409);

    // Wrong password vs nonexistent email must return identical generic 401 message (no enumeration)
    const wrongPw = await jsonReq<{ error: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: { email: 'priya.nair@example.com', password: 'WrongPassword!' },
    });
    const noUser = await jsonReq<{ error: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: { email: 'nobody@example.com', password: 'WrongPassword!' },
    });
    expect(wrongPw.status).toBe(401);
    expect(noUser.status).toBe(401);
    expect(wrongPw.data.error).toBe(noUser.data.error);

    // Login & capture HttpOnly + CSRF cookies
    const loginResp = await jsonReq<{ accessToken: string; csrfToken: string }>('/api/v1/auth/login', {
      method: 'POST',
      body: { email: 'priya.nair@example.com', password: 'StrongPassword!2026' },
    });
    expect(loginResp.status).toBe(200);
    const setCookies = loginResp.rawHeaders.getSetCookie?.() ?? [];
    const cookieHeader = setCookies.map((c) => c.split(';')[0]).join('; ');
    expect(cookieHeader).toContain('stockpilot_session=');
    expect(cookieHeader).toContain('stockpilot_csrf=');

    // Cookie-authenticated mutation without X-CSRF-Token must fail (403)
    const missingCsrf = await jsonReq('/api/v1/preferences', {
      method: 'PUT',
      cookie: cookieHeader,
      body: { preferredMarket: 'NASDAQ', defaultPeriod: '6M', theme: 'dark' },
    });
    expect(missingCsrf.status).toBe(403);

    // Cookie-authenticated mutation WITH X-CSRF-Token succeeds
    const validCsrf = await jsonReq<{ preferences: { preferredMarket: string; theme: string } }>(
      '/api/v1/preferences',
      {
        method: 'PUT',
        cookie: cookieHeader,
        csrf: loginResp.data.csrfToken,
        body: { preferredMarket: 'NASDAQ', defaultPeriod: '6M', theme: 'dark' },
      },
    );
    expect(validCsrf.status).toBe(200);
    expect(validCsrf.data.preferences.preferredMarket).toBe('NASDAQ');
    expect(validCsrf.data.preferences.theme).toBe('dark');

    // Logout revokes session server-side
    const out = await jsonReq('/api/v1/auth/logout', {
      method: 'POST',
      token: loginResp.data.accessToken,
    });
    expect(out.status).toBe(200);

    const meAfterLogout = await jsonReq('/api/v1/auth/me', {
      token: loginResp.data.accessToken,
    });
    expect(meAfterLogout.status).toBe(401);
  });

  it('isolates resources across users, executes server-side tasks, recovers stale worker leases without duplicate reports, and exports Markdown/PDF', async () => {
    const userA = await jsonReq<{ user: { uid: string }; accessToken: string }>('/api/v1/auth/register', {
      method: 'POST',
      body: {
        fullName: 'User Alpha',
        email: 'alpha.int@example.com',
        password: 'AlphaPassword!2026',
        confirmPassword: 'AlphaPassword!2026',
      },
    });
    const userB = await jsonReq<{ user: { uid: string }; accessToken: string }>('/api/v1/auth/register', {
      method: 'POST',
      body: {
        fullName: 'User Beta',
        email: 'beta.int@example.com',
        password: 'BetaPassword!2026',
        confirmPassword: 'BetaPassword!2026',
      },
    });

    const tokenA = userA.data.accessToken;
    const tokenB = userB.data.accessToken;

    // Watchlist add + duplicate prevention + cross-user delete rejection
    const wlBody = {
      ticker: 'TCS',
      companyName: 'Tata Consultancy Services Limited',
      exchange: 'NSE',
      providerSymbol: 'TCS.NS',
      currency: 'INR',
    };
    const w1 = await jsonReq<{ item: { id: string }; deduplicated: boolean }>('/api/v1/watchlist', {
      method: 'POST',
      token: tokenA,
      body: wlBody,
    });
    expect(w1.status).toBe(201);
    const w2 = await jsonReq<{ deduplicated: boolean }>('/api/v1/watchlist', {
      method: 'POST',
      token: tokenA,
      body: wlBody,
    });
    expect(w2.status).toBe(200);
    expect(w2.data.deduplicated).toBe(true);

    expect(
      (await jsonReq(`/api/v1/watchlist/${w1.data.item.id}`, { method: 'DELETE', token: tokenB })).status,
    ).toBe(404);

    // Enqueue persistent research task (demo mode, idempotency check)
    const taskReq = {
      ticker: 'TCS',
      companyName: 'Tata Consultancy Services Limited',
      exchange: 'NSE',
      providerSymbol: 'TCS.NS',
      currency: 'INR',
      period: '1Y',
      dataSourceMode: 'demo',
      idempotencyKey: 'int-idem-tcs-01',
    };
    const t1 = await jsonReq<{ taskId: string; status: string }>('/api/v1/research-tasks', {
      method: 'POST',
      token: tokenA,
      body: taskReq,
    });
    expect(t1.status).toBe(201);
    expect(t1.data.status).toBe('queued');

    const t2 = await jsonReq<{ taskId: string; deduplicated: boolean }>('/api/v1/research-tasks', {
      method: 'POST',
      token: tokenA,
      body: taskReq,
    });
    expect(t2.status).toBe(200);
    expect(t2.data.deduplicated).toBe(true);
    expect(t2.data.taskId).toBe(t1.data.taskId);

    // Simulate worker crash mid-flight BEFORE report is saved (running with expired lease)
    const expiredIso = new Date(Date.now() - 120_000).toISOString();
    await db.executeRaw(
      `UPDATE research_tasks
       SET status = 'running', lease_owner = 'crashed_worker_0', lease_expires_at = ?, attempt_count = 1
       WHERE task_id = ?`,
      [expiredIso, t1.data.taskId],
    );

    // Restarted worker recovers stale lease and executes full 4-agent workflow server-side
    const restartedWorker = new DurableResearchTaskQueue({
      db,
      workerId: 'restarted_worker_2',
      leaseSeconds: 20,
    });
    const rec = await restartedWorker.recoverAndDrain();
    expect(rec.requeued).toContain(t1.data.taskId);

    const processed = await restartedWorker.processSingleClaimedTask();
    expect(processed).toBe(true);

    // Confirm relational tables populated server-side without browser intervention
    const snapRows = await db.queryRaw('SELECT * FROM data_snapshots WHERE task_id = ?', [t1.data.taskId]);
    const agentRows = await db.queryRaw('SELECT agent_name, status FROM agent_results WHERE task_id = ?', [
      t1.data.taskId,
    ]);
    const sourceRows = await db.queryRaw('SELECT * FROM source_documents WHERE task_id = ?', [t1.data.taskId]);
    const reportRows = await db.queryRaw<{ version: number; status: string }>(
      'SELECT version, status FROM research_reports WHERE task_id = ?',
      [t1.data.taskId],
    );
    expect(snapRows.length).toBe(1);
    expect(agentRows.length).toBe(4);
    expect(sourceRows.length).toBeGreaterThan(2);
    expect(reportRows.length).toBe(1);
    expect(reportRows[0].status).toBe('final');

    // Cross-user ownership isolation for task, report, export, and delete
    expect((await jsonReq(`/api/v1/research-tasks/${t1.data.taskId}`, { token: tokenB })).status).toBe(404);
    expect((await jsonReq(`/api/v1/research-tasks/${t1.data.taskId}/report`, { token: tokenB })).status).toBe(
      404,
    );
    expect(
      (await jsonReq(`/api/v1/research-reports/${t1.data.taskId}/export?format=md`, { token: tokenB })).status,
    ).toBe(404);
    expect(
      (await jsonReq(`/api/v1/research-tasks/${t1.data.taskId}`, { method: 'DELETE', token: tokenB })).status,
    ).toBe(404);

    // Report & Export endpoints for User A
    const rpt = await jsonReq<{ report: { status: string; taskId: string } }>(
      `/api/v1/research-tasks/${t1.data.taskId}/report`,
      { token: tokenA },
    );
    expect(rpt.status).toBe(200);
    expect(rpt.data.report.taskId).toBe(t1.data.taskId);

    const mdExport = await jsonReq(`/api/v1/research-reports/${t1.data.taskId}/export?format=md`, {
      token: tokenA,
    });
    expect(mdExport.status).toBe(200);
    expect(mdExport.text).toContain('Tata Consultancy Services Limited');
    expect(mdExport.text).toContain('### Evidence-Tagged Findings');
    expect(mdExport.text).toContain('## 11. Source References');

    const pdfResp = await fetch(`${baseUrl}/api/v1/research-reports/${t1.data.taskId}/export?format=pdf`, {
      headers: { Authorization: `Bearer ${tokenA}` },
    });
    expect(pdfResp.status).toBe(200);
    const pdfBytes = Buffer.from(await pdfResp.arrayBuffer());
    expect(pdfBytes.subarray(0, 5).toString('ascii')).toBe('%PDF-');

    // Simulate crash AFTER report already exists: recovery finalizes cleanly without creating duplicate report
    await db.executeRaw(
      `UPDATE research_tasks SET status = 'running', lease_owner = 'crashed_worker_3', lease_expires_at = ? WHERE task_id = ?`,
      [expiredIso, t1.data.taskId],
    );
    const recAfterReport = await restartedWorker.recoverAndDrain();
    expect(recAfterReport.finalizedFromExistingReport).toContain(t1.data.taskId);
    const reportsAfter = await db.queryRaw('SELECT * FROM research_reports WHERE task_id = ?', [t1.data.taskId]);
    expect(reportsAfter.length).toBe(1);
  });

  it('parses CSV spreadsheet rows accurately for OHLCV import', () => {
    const csv = [
      'Date,Open,High,Low,Close,Volume',
      '2026-07-01,100.5,103.0,99.5,102.25,1500000',
      '2026-07-02,102.25,104.0,101.0,103.5,1800000',
    ].join('\n');
    const parsed = parseCsvText(csv);
    expect(parsed.length).toBe(2);
    expect(parsed[0]).toEqual({
      date: '2026-07-01',
      open: '100.5',
      high: '103.0',
      low: '99.5',
      close: '102.25',
      adjClose: undefined,
      volume: '1500000',
    });
  });
});
