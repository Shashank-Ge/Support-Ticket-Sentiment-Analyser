/**
 * Unit tests for the pure logic in the service/lib layer — the parts most
 * likely to break silently if the backend's response shape drifts.
 */
import { describe, expect, it, vi } from 'vitest';
import {
  client,
  computeSummary,
  normalizeLabel,
  normalizePrediction,
  predictText,
  toApiError,
} from '../services/api';
import { buildResultsCsv, escapeCell } from '../lib/csv';
import { buildLast7Days, computeStats } from '../context/PredictionsContext';

describe('normalizeLabel', () => {
  it('normalises casing from the backend', () => {
    expect(normalizeLabel('positive')).toBe('Positive');
    expect(normalizeLabel('NEGATIVE')).toBe('Negative');
    expect(normalizeLabel('Positive')).toBe('Positive');
  });

  it('falls back to label_id when the label is missing (0=Neg, 1=Pos)', () => {
    expect(normalizeLabel(undefined, 1)).toBe('Positive');
    expect(normalizeLabel(undefined, 0)).toBe('Negative');
  });
});

describe('normalizePrediction', () => {
  it('maps the documented /predict response shape', () => {
    const result = normalizePrediction({
      text: 'Your app keeps crashing!',
      label: 'Negative',
      label_id: 0,
      confidence: 0.976,
      model_used: 'bert',
      processing_time_ms: 142,
    });

    expect(result).toMatchObject({
      text: 'Your app keeps crashing!',
      label: 'Negative',
      confidence: 0.976,
      modelUsed: 'bert',
      processingTimeMs: 142,
    });
  });

  it('accepts a confidence already expressed as a percentage', () => {
    expect(normalizePrediction({ label: 'Positive', confidence: 97.6 }).confidence).toBeCloseTo(
      0.976,
    );
  });

  it('clamps nonsense confidence values instead of rendering NaN', () => {
    expect(normalizePrediction({ label: 'Positive', confidence: null }).confidence).toBe(0);
  });
});

describe('computeSummary', () => {
  it('derives the PRD summary block from a result list', () => {
    const summary = computeSummary([
      { label: 'Positive' },
      { label: 'Positive' },
      { label: 'Negative' },
    ]);

    expect(summary).toEqual({
      total: 3,
      positive_count: 2,
      negative_count: 1,
      positive_percentage: 66.7,
      negative_percentage: 33.3,
    });
  });

  it('does not divide by zero on an empty list', () => {
    expect(computeSummary([])).toMatchObject({ total: 0, positive_percentage: 0 });
  });
});

describe('toApiError', () => {
  it('reports an unreachable backend as a network error, not a crash', () => {
    const err = toApiError({ message: 'Network Error' });
    expect(err.isNetworkError).toBe(true);
    expect(err.message).toMatch(/backend is running/i);
  });

  it('maps documented status codes to friendly copy', () => {
    expect(toApiError({ response: { status: 503, data: {} } }).message).toMatch(/still loading/i);
    expect(toApiError({ response: { status: 429, data: {} } }).message).toMatch(/rate limit/i);
  });

  it('never leaks a non-string FastAPI validation body into the UI', () => {
    const err = toApiError({
      response: { status: 422, data: { detail: [{ loc: ['body', 'text'], msg: 'required' }] } },
    });
    expect(typeof err.message).toBe('string');
    expect(err.message).toMatch(/invalid/i);
  });
});

describe('predictText response shapes', () => {
  it('maps a single-model response to one prediction', async () => {
    vi.spyOn(client, 'post').mockResolvedValue({
      data: {
        text: 'Great service',
        label: 'Positive',
        label_id: 1,
        confidence: 0.93,
        model_used: 'bert',
        processing_time_ms: 120,
      },
    });

    const result = await predictText('Great service', 'bert');
    expect(result.kind).toBe('single');
    expect(result.predictions).toHaveLength(1);
    expect(result.predictions[0].label).toBe('Positive');
  });

  it("maps the backend's `both` ComparisonResponse into one prediction per model", async () => {
    // The real shape: text at the top level, models keyed under `predictions`,
    // and each inner block carrying NO text and NO model name.
    vi.spyOn(client, 'post').mockResolvedValue({
      data: {
        text: 'I cannot log in',
        predictions: {
          bert: { label: 'Negative', label_id: 0, confidence: 0.97, processing_time_ms: 140 },
          tfidf: { label: 'Negative', label_id: 0, confidence: 0.81, processing_time_ms: 3 },
        },
        agreement: true,
      },
    });

    const result = await predictText('I cannot log in', 'both');

    expect(result.kind).toBe('comparison');
    expect(result.agreement).toBe(true);
    expect(result.predictions).toHaveLength(2);

    // The model name comes from the map key, the text from the top level.
    expect(result.predictions.map((p) => p.modelUsed)).toEqual(['bert', 'tfidf']);
    expect(result.predictions.every((p) => p.text === 'I cannot log in')).toBe(true);
    expect(result.predictions[0].confidence).toBeCloseTo(0.97);
  });
});

describe('CSV export', () => {
  it('escapes quotes and commas so a ticket cannot break the file', () => {
    expect(escapeCell('He said "hi", loudly')).toBe('"He said ""hi"", loudly"');
  });

  it('builds a header plus one row per result', () => {
    const csv = buildResultsCsv(
      [{ text: 'Great, thanks!', label: 'Positive', confidence: 0.9812, modelUsed: 'bert' }],
      { model: 'bert' },
    );
    const lines = csv.split('\r\n');
    expect(lines[0]).toBe('"#","text","sentiment","confidence","model"');
    expect(lines[1]).toBe('"1","Great, thanks!","Positive","98.12","bert"');
  });
});

describe('session aggregates', () => {
  it('always returns a full 7-day window, including zero days', () => {
    const days = buildLast7Days([]);
    expect(days).toHaveLength(7);
    expect(days.every((d) => d.Positive === 0 && d.Negative === 0)).toBe(true);
  });

  it('buckets today’s records and averages confidence', () => {
    const now = new Date().toISOString();
    const stats = computeStats([
      { label: 'Positive', confidence: 0.9, at: now, processingTimeMs: 100 },
      { label: 'Negative', confidence: 0.7, at: now, processingTimeMs: 200 },
    ]);

    expect(stats.total).toBe(2);
    expect(stats.positive).toBe(1);
    expect(stats.avgConfidence).toBeCloseTo(0.8);
    expect(stats.avgLatencyMs).toBe(150);
    expect(stats.byDay.at(-1)).toMatchObject({ Positive: 1, Negative: 1 });
  });
});
