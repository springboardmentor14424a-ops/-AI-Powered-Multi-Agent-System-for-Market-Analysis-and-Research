import type { OhlcvBar, OhlcvValidationSummary } from '../../src/types/stockpilot.ts';

export interface RawOhlcvInput {
  date: string;
  open: number | string | null | undefined;
  high: number | string | null | undefined;
  low: number | string | null | undefined;
  close: number | string | null | undefined;
  adjClose?: number | string | null | undefined;
  volume: number | string | null | undefined;
}

export interface ValidateOhlcvOptions {
  provider: string;
  provenance: OhlcvValidationSummary['provenance'];
  retrievedAt?: string;
  priceBasis?: OhlcvValidationSummary['priceBasis'];
}

function parseIsoDate(raw: string): string | null {
  if (!raw || typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  // Match YYYY-MM-DD or ISO timestamp
  const isoMatch = /^(\d{4})-(\d{2})-(\d{2})/.exec(trimmed);
  if (isoMatch) {
    const d = new Date(`${isoMatch[1]}-${isoMatch[2]}-${isoMatch[3]}T00:00:00Z`);
    if (!Number.isNaN(d.getTime())) {
      return `${isoMatch[1]}-${isoMatch[2]}-${isoMatch[3]}`;
    }
  }
  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return null;
  const year = parsed.getUTCFullYear();
  const month = String(parsed.getUTCMonth() + 1).padStart(2, '0');
  const day = String(parsed.getUTCDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function toFiniteNumber(val: unknown): number | null {
  if (val === null || val === undefined || val === '') return null;
  const n = typeof val === 'number' ? val : Number(String(val).replace(/,/g, '').trim());
  return Number.isFinite(n) ? n : null;
}

function countWeekdaysBetween(startIso: string, endIso: string): number {
  const start = new Date(`${startIso}T00:00:00Z`);
  const end = new Date(`${endIso}T00:00:00Z`);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end < start) return 0;
  let count = 0;
  const cur = new Date(start);
  while (cur <= end) {
    const day = cur.getUTCDay();
    if (day !== 0 && day !== 6) count += 1;
    cur.setUTCDate(cur.getUTCDate() + 1);
  }
  return count;
}

export function validateAndNormalizeOhlcv(
  rawRows: RawOhlcvInput[],
  options: ValidateOhlcvOptions,
): { bars: OhlcvBar[]; summary: OhlcvValidationSummary } {
  const retrievedAt = options.retrievedAt ?? new Date().toISOString();
  const warnings: string[] = [];
  const errors: string[] = [];

  if (!Array.isArray(rawRows) || rawRows.length === 0) {
    return {
      bars: [],
      summary: {
        isValid: false,
        totalRows: 0,
        validRows: 0,
        duplicateDatesRemoved: 0,
        invalidRowsDropped: 0,
        missingSessionsEstimated: 0,
        warnings: [],
        errors: ['No OHLCV price rows were returned for the requested period.'],
        dateFrom: '',
        dateTo: '',
        priceBasis: options.priceBasis ?? 'unadjusted',
        provenance: options.provenance,
        retrievedAt,
        provider: options.provider,
        isStale: true,
      },
    };
  }

  let invalidRowsDropped = 0;
  let duplicateDatesRemoved = 0;
  let ohlcWarningsCount = 0;
  const byDate = new Map<string, OhlcvBar>();

  for (const row of rawRows) {
    const date = parseIsoDate(row.date);
    const open = toFiniteNumber(row.open);
    const high = toFiniteNumber(row.high);
    const low = toFiniteNumber(row.low);
    const close = toFiniteNumber(row.close);
    const adjClose = toFiniteNumber(row.adjClose);
    const volume = toFiniteNumber(row.volume);

    if (!date || open === null || high === null || low === null || close === null) {
      invalidRowsDropped += 1;
      continue;
    }

    if (open <= 0 || high <= 0 || low <= 0 || close <= 0) {
      invalidRowsDropped += 1;
      continue;
    }

    if (volume === null || volume < 0) {
      invalidRowsDropped += 1;
      continue;
    }
    const safeVolume = volume;

    if (high < low || high < Math.max(open, close) - 1e-6 || low > Math.min(open, close) + 1e-6) {
      ohlcWarningsCount += 1;
      // If high < low completely, drop as fatal row corruption
      if (high < low) {
        invalidRowsDropped += 1;
        continue;
      }
    }

    if (byDate.has(date)) {
      duplicateDatesRemoved += 1;
    }

    byDate.set(date, {
      date,
      open: Number(open.toFixed(4)),
      high: Number(high.toFixed(4)),
      low: Number(low.toFixed(4)),
      close: Number(close.toFixed(4)),
      ...(adjClose !== null && adjClose > 0 ? { adjClose: Number(adjClose.toFixed(4)) } : {}),
      volume: Math.round(safeVolume),
    });
  }

  const bars = Array.from(byDate.values()).sort((a, b) => a.date.localeCompare(b.date));

  if (invalidRowsDropped > 0) {
    warnings.push(`Dropped ${invalidRowsDropped} row(s) with missing, non-positive, or invalid OHLCV fields.`);
  }
  if (duplicateDatesRemoved > 0) {
    warnings.push(`Deduplicated ${duplicateDatesRemoved} duplicate trading date(s).`);
  }
  if (ohlcWarningsCount > 0) {
    warnings.push(`Detected ${ohlcWarningsCount} session(s) with minor High/Low vs Open/Close rounding spread.`);
  }

  if (bars.length === 0) {
    errors.push('All OHLCV rows failed data integrity validation.');
  }

  const dateFrom = bars[0]?.date ?? '';
  const dateTo = bars[bars.length - 1]?.date ?? '';
  const expectedWeekdays = dateFrom && dateTo ? countWeekdaysBetween(dateFrom, dateTo) : 0;
  const missingSessionsEstimated = Math.max(0, expectedWeekdays - bars.length);

  // Check staleness (> 7 calendar days since last bar relative to retrievedAt)
  let isStale = false;
  if (dateTo) {
    const lastBarMs = new Date(`${dateTo}T00:00:00Z`).getTime();
    const refMs = new Date(retrievedAt).getTime();
    const ageDays = (refMs - lastBarMs) / (1000 * 60 * 60 * 24);
    if (ageDays > 7 && options.provenance === 'provider_fetched') {
      isStale = true;
      warnings.push(`Latest trading session (${dateTo}) is ${Math.floor(ageDays)} days old.`);
    }
  }

  return {
    bars,
    summary: {
      isValid: bars.length >= 2 && errors.length === 0,
      totalRows: rawRows.length,
      validRows: bars.length,
      duplicateDatesRemoved,
      invalidRowsDropped,
      missingSessionsEstimated,
      warnings,
      errors,
      dateFrom,
      dateTo,
      priceBasis: options.priceBasis ?? (bars.some((b) => b.adjClose !== undefined) ? 'adjusted' : 'unadjusted'),
      provenance: options.provenance,
      retrievedAt,
      provider: options.provider,
      isStale,
    },
  };
}
