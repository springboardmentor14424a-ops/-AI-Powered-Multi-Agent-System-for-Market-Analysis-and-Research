import Papa from 'papaparse';
import { readSheet } from 'read-excel-file/browser';
import type { RawOhlcvInput } from '../../server/analytics/ohlcvValidator.ts';

function normalizeHeader(h: string): string {
  return h.toLowerCase().replace(/[^a-z0-9]/g, '');
}

function formatCellDate(rawDate: unknown): string {
  if (rawDate instanceof Date && !Number.isNaN(rawDate.getTime())) {
    return rawDate.toISOString().slice(0, 10);
  }
  if (typeof rawDate === 'number') {
    // Handle Excel serial date number
    const excelEpoch = new Date(Date.UTC(1899, 11, 30));
    const d = new Date(excelEpoch.getTime() + rawDate * 86400_000);
    return d.toISOString().slice(0, 10);
  }
  if (rawDate !== undefined && rawDate !== null) {
    return String(rawDate);
  }
  return '';
}

function mapRowToRawOhlcv(row: Record<string, unknown>): RawOhlcvInput {
  const entries = Object.entries(row);
  const findVal = (candidates: string[]): unknown => {
    for (const [k, v] of entries) {
      const norm = normalizeHeader(k);
      if (candidates.includes(norm)) return v;
    }
    return undefined;
  };

  const rawDate = findVal(['date', 'timestamp', 'tradingdate', 'time', 'day']);
  return {
    date: formatCellDate(rawDate),
    open: findVal(['open', 'openprice', 'o']) as string | number | undefined,
    high: findVal(['high', 'highprice', 'h']) as string | number | undefined,
    low: findVal(['low', 'lowprice', 'l']) as string | number | undefined,
    close: findVal(['close', 'closeprice', 'c', 'last']) as string | number | undefined,
    adjClose: findVal(['adjclose', 'adjustedclose', 'adj']) as string | number | undefined,
    volume: findVal(['volume', 'vol', 'v', 'shares']) as string | number | undefined,
  };
}

export function parseCsvText(text: string): RawOhlcvInput[] {
  const parsed = Papa.parse<Record<string, unknown>>(text, {
    header: true,
    skipEmptyLines: true,
  });
  return parsed.data.map(mapRowToRawOhlcv);
}

export async function parseOhlcvSpreadsheetFile(file: File): Promise<RawOhlcvInput[]> {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? '';
  if (ext === 'csv' || ext === 'txt') {
    const text = await file.text();
    return parseCsvText(text);
  }

  if (ext === 'xlsx') {
    const sheetRows = await readSheet(file);
    if (!sheetRows || sheetRows.length < 2) {
      throw new Error('Excel workbook must contain a header row and at least one data row.');
    }
    const headers = sheetRows[0].map((cell) => String(cell ?? '').trim());
    const records: RawOhlcvInput[] = [];
    for (let r = 1; r < sheetRows.length; r += 1) {
      const rowCells = sheetRows[r];
      if (!rowCells || rowCells.every((c) => c === null || c === undefined || c === '')) {
        continue;
      }
      const rowObj: Record<string, unknown> = {};
      headers.forEach((h, idx) => {
        if (h) rowObj[h] = rowCells[idx];
      });
      records.push(mapRowToRawOhlcv(rowObj));
    }
    return records;
  }

  if (ext === 'xls') {
    throw new Error('Legacy .xls format is unsupported; please save as .xlsx or .csv.');
  }

  throw new Error('Unsupported file type. Please upload a .csv or .xlsx file.');
}
