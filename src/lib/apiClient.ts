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
  MarketHistoryResponse,
  FinancialStatementsResponse,
  ResearchTaskRecord,
  TaskStatus,
  ThemeMode,
  UserProfile,
  WatchlistItem,
} from '../types/stockpilot.ts';

let memoryAccessToken: string | null = null;
let memoryCsrfToken: string | null = null;

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const parts = document.cookie.split(';');
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(`${name}=`)) {
      return decodeURIComponent(trimmed.slice(name.length + 1));
    }
  }
  return null;
}

function getCsrfToken(): string | null {
  return readCookie('stockpilot_csrf') || memoryCsrfToken;
}

export function clearInMemorySession(): void {
  memoryAccessToken = null;
  memoryCsrfToken = null;
}

export async function parseApiError(resp: Response, fallback: string): Promise<string> {
  try {
    const data = (await resp.json()) as {
      error?: string;
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof data.error === 'string' && data.error) return data.error;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    if (Array.isArray(data.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  } catch {
    // Non-JSON error body
  }
  return fallback;
}

export async function authFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const method = (init.method ?? 'GET').toUpperCase();

  if (memoryAccessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${memoryAccessToken}`);
  }
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has('X-CSRF-Token')) {
      headers.set('X-CSRF-Token', csrf);
    }
  }
  if (typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  return fetch(input, {
    ...init,
    headers,
    credentials: 'include',
  });
}

interface AuthSessionResponse {
  user: UserProfile;
  accessToken: string;
  csrfToken: string;
  expiresAt: string;
}

export async function registerWithEmail(payload: {
  fullName: string;
  email: string;
  password: string;
  confirmPassword: string;
}): Promise<UserProfile> {
  const resp = await authFetch('/api/v1/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Registration failed.'));
  }
  const data = (await resp.json()) as AuthSessionResponse;
  memoryAccessToken = data.accessToken;
  memoryCsrfToken = data.csrfToken;
  return data.user;
}

export async function loginWithEmail(payload: {
  email: string;
  password: string;
}): Promise<UserProfile> {
  const resp = await authFetch('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Invalid email or password.'));
  }
  const data = (await resp.json()) as AuthSessionResponse;
  memoryAccessToken = data.accessToken;
  memoryCsrfToken = data.csrfToken;
  return data.user;
}


export async function fetchCurrentUser(): Promise<UserProfile | null> {
  try {
    const resp = await authFetch('/api/v1/auth/me');
    if (!resp.ok) return null;
    const data = (await resp.json()) as { user: UserProfile };
    return data.user;
  } catch {
    return null;
  }
}

export async function logoutSession(): Promise<void> {
  try {
    await authFetch('/api/v1/auth/logout', { method: 'POST' });
  } finally {
    clearInMemorySession();
  }
}

export async function updatePreferencesApi(updates: {
  fullName?: string;
  preferredMarket: MarketCode;
  defaultPeriod: AnalysisPeriod;
  theme?: ThemeMode;
}): Promise<UserProfile> {
  const resp = await authFetch('/api/v1/preferences', {
    method: 'PUT',
    body: JSON.stringify(updates),
  });
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Failed to save preferences.'));
  }
  const data = (await resp.json()) as { preferences: UserProfile };
  return data.preferences;
}

export async function listWatchlistApi(): Promise<WatchlistItem[]> {
  const resp = await authFetch('/api/v1/watchlist');
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to load watchlist.'));
  const data = (await resp.json()) as { items: WatchlistItem[] };
  return data.items;
}

export async function addWatchlistApi(instrument: Instrument): Promise<WatchlistItem> {
  const resp = await authFetch('/api/v1/watchlist', {
    method: 'POST',
    body: JSON.stringify(instrument),
  });
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to add instrument to watchlist.'));
  const data = (await resp.json()) as { item: WatchlistItem };
  return data.item;
}

export async function removeWatchlistApi(savedStockId: string): Promise<void> {
  const resp = await authFetch(`/api/v1/watchlist/${encodeURIComponent(savedStockId)}`, {
    method: 'DELETE',
  });
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to remove watchlist item.'));
}

export async function fetchWatchlistMarketHistoryApi(
  savedStockId: string,
  period: AnalysisPeriod,
): Promise<MarketHistoryResponse> {
  const resp = await authFetch(
    `/api/v1/watchlist/${encodeURIComponent(savedStockId)}/market-history?period=${encodeURIComponent(period)}`,
  );
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Failed to load market history.'));
  }
  return (await resp.json()) as MarketHistoryResponse;
}

export async function fetchWatchlistFinancialStatementsApi(
  savedStockId: string,
  period: 'annual' | 'quarterly',
): Promise<FinancialStatementsResponse> {
  const resp = await authFetch(
    `/api/v1/watchlist/${encodeURIComponent(savedStockId)}/financial-statements?period=${encodeURIComponent(period)}`,
  );
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Failed to load financial statements.'));
  }
  return (await resp.json()) as FinancialStatementsResponse;
}

export async function listHistoryApi(limit = 40, offset = 0): Promise<ResearchTaskRecord[]> {
  const resp = await authFetch(`/api/v1/research-tasks?limit=${limit}&offset=${offset}`);
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to load research history.'));
  const data = (await resp.json()) as { items: ResearchTaskRecord[] };
  return data.items;
}

export async function deleteHistoryTaskApi(taskId: string): Promise<void> {
  const resp = await authFetch(`/api/v1/research-tasks/${encodeURIComponent(taskId)}`, {
    method: 'DELETE',
  });
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to delete research task.'));
}

export interface TaskSnapshotPayload {
  taskId: string;
  status: TaskStatus;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  errorSummary: string;
  durationMs: number;
  events: Array<{ timestamp: string; message: string }>;
  agentResults: Partial<Record<AgentName, AgentStructuredOutput>>;
  report: ConsolidatedReport | null;
}

export async function fetchTaskSnapshotApi(taskId: string): Promise<TaskSnapshotPayload> {
  const resp = await authFetch(`/api/v1/research-tasks/${encodeURIComponent(taskId)}`);
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to load task status.'));
  return (await resp.json()) as TaskSnapshotPayload;
}

export async function loadTaskReportApi(taskId: string): Promise<ConsolidatedReport | null> {
  const resp = await authFetch(`/api/v1/research-tasks/${encodeURIComponent(taskId)}/report`);
  if (!resp.ok) return null;
  const data = (await resp.json()) as { report: ConsolidatedReport };
  return data.report;
}

export async function createResearchTaskApi(params: {
  instrument: Instrument;
  period: AnalysisPeriod;
  dataSourceMode: DataSourceMode;
  idempotencyKey: string;
  customBars?: ImportedDatasetRecord['rows'];
}): Promise<{
  taskId: string;
  status: TaskStatus;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  deduplicated: boolean;
}> {
  const resp = await authFetch('/api/v1/research-tasks', {
    method: 'POST',
    body: JSON.stringify({
      ticker: params.instrument.ticker,
      companyName: params.instrument.companyName,
      exchange: params.instrument.exchange,
      providerSymbol: params.instrument.providerSymbol,
      currency: params.instrument.currency,
      sector: params.instrument.sector,
      industry: params.instrument.industry,
      period: params.period,
      dataSourceMode: params.dataSourceMode,
      idempotencyKey: params.idempotencyKey,
      customBars: params.customBars,
    }),
  });
  if (!resp.ok) {
    throw new Error(await parseApiError(resp, 'Failed to launch research task.'));
  }
  return (await resp.json()) as {
    taskId: string;
    status: TaskStatus;
    agentStatuses: Record<AgentName | 'report', AgentStatus>;
    deduplicated: boolean;
  };
}

export async function listDatasetsApi(): Promise<ImportedDatasetRecord[]> {
  const resp = await authFetch('/api/v1/datasets');
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to load datasets.'));
  const data = (await resp.json()) as { items: ImportedDatasetRecord[] };
  return data.items;
}

export async function saveDatasetApi(
  dataset: Omit<ImportedDatasetRecord, 'id' | 'userId' | 'createdAt'>,
): Promise<ImportedDatasetRecord> {
  const resp = await authFetch('/api/v1/datasets', {
    method: 'POST',
    body: JSON.stringify(dataset),
  });
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to save dataset.'));
  const data = (await resp.json()) as { dataset: ImportedDatasetRecord };
  return data.dataset;
}

export async function deleteDatasetApi(datasetId: string): Promise<void> {
  const resp = await authFetch(`/api/v1/datasets/${encodeURIComponent(datasetId)}`, {
    method: 'DELETE',
  });
  if (!resp.ok) throw new Error(await parseApiError(resp, 'Failed to delete dataset.'));
}

export async function downloadExportedReportApi(
  reportIdOrTaskId: string,
  format: 'md' | 'pdf',
  fallbackFilename: string,
): Promise<boolean> {
  const resp = await authFetch(
    `/api/v1/research-reports/${encodeURIComponent(reportIdOrTaskId)}/export?format=${format}`,
  );
  if (!resp.ok) return false;
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  return true;
}
