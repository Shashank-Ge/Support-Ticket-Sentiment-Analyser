/**
 * CSV helpers for the Bulk Analyzer.
 *
 * Parsing uses PapaParse (handles quoted fields, embedded commas/newlines and
 * CRLF correctly — a hand-rolled split(',') breaks on the very first quoted
 * ticket containing a comma, which real support text does constantly).
 * Export is hand-built, because generating one is trivial and avoids a
 * round-trip to the backend.
 */
import Papa from 'papaparse';

// Raised from the original 1,000 so a company's real review volume (low
// thousands) fits in one upload -- classification itself already loops in
// CHUNK_SIZE-sized /batch calls regardless of total file size, and
// POST /api/v1/insights (backend/config.py's MAX_INSIGHTS_SIZE) accepts up
// to 20,000 already-classified rows in one call.
export const MAX_ROWS = 5000;

/**
 * Parse a CSV File into a list of ticket strings.
 * Expected format (PRD 9.2): a single `text` column header, one ticket per row.
 * Falls back to the first column if no `text` header is present, so a
 * headerless single-column file still works.
 *
 * @returns {Promise<{texts: string[], skipped: number, warning: string|null}>}
 */
export function parseTicketCsv(file) {
  return new Promise((resolve, reject) => {
    Papa.parse(file, {
      header: true,
      skipEmptyLines: 'greedy',
      transformHeader: (h) => String(h ?? '').trim().toLowerCase(),
      complete: (results) => {
        try {
          resolve(extractTexts(results));
        } catch (err) {
          reject(err);
        }
      },
      error: (err) => reject(new Error(`Could not read that file: ${err.message}`)),
    });
  });
}

function extractTexts(results) {
  const rows = results?.data ?? [];
  const fields = (results?.meta?.fields ?? []).filter(Boolean);

  if (!rows.length) {
    throw new Error('That CSV appears to be empty.');
  }

  let column = fields.find((f) => f === 'text');
  let warning = null;

  if (!column) {
    // Be forgiving: accept a near-miss header, else the first column.
    column = fields.find((f) => /text|ticket|review|message|comment|body/.test(f)) ?? fields[0];
    if (!column) {
      throw new Error('No usable column found. The CSV needs a single "text" column.');
    }
    warning = `No "text" column found — using the "${column}" column instead.`;
  }

  const all = rows.map((r) => String(r?.[column] ?? '').trim());
  const texts = all.filter((t) => t.length > 0);
  const skipped = all.length - texts.length;

  if (!texts.length) {
    throw new Error(`The "${column}" column has no non-empty rows.`);
  }

  let capped = texts;
  if (texts.length > MAX_ROWS) {
    capped = texts.slice(0, MAX_ROWS);
    warning = `File has ${texts.length} rows — analysing the first ${MAX_ROWS}.`;
  }

  return { texts: capped, skipped, warning };
}

/** Escape one CSV cell: wrap in quotes and double any internal quote. */
export function escapeCell(value) {
  const s = String(value ?? '');
  return `"${s.replace(/"/g, '""')}"`;
}

/** Build a CSV string from the batch results. */
export function buildResultsCsv(results, { model } = {}) {
  const header = ['#', 'text', 'sentiment', 'confidence', 'model'];
  const lines = [header.map(escapeCell).join(',')];

  results.forEach((r, i) => {
    lines.push(
      [
        i + 1,
        r.text,
        r.label,
        (r.confidence * 100).toFixed(2),
        r.modelUsed ?? model ?? '',
      ]
        .map(escapeCell)
        .join(','),
    );
  });

  return lines.join('\r\n');
}

/**
 * Trigger a client-side file download via a Blob + temporary anchor.
 * No backend round-trip needed.
 */
export function downloadCsv(csvString, filename = 'sentiment-results.csv') {
  // Prepend a BOM so Excel opens UTF-8 text correctly.
  const blob = new Blob([`﻿${csvString}`], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  // Give the browser a tick to start the download before revoking.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Timestamped filename, so repeated exports don't overwrite each other. */
export function timestampedFilename(prefix = 'sentiment-results') {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${prefix}-${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(
    d.getHours(),
  )}${pad(d.getMinutes())}.csv`;
}
