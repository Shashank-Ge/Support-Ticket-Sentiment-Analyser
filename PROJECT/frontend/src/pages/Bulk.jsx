/**
 * Page 2 — Bulk Analyzer (PRD 9.2).
 *
 * CSV in (drag-drop or click-to-browse) → parsed client-side → POST /batch →
 * summary cards + donut + results table + client-side CSV export.
 *
 * Texts are sent in chunks so the progress bar reflects real progress rather
 * than an invented animation, and so a 1000-row file doesn't hit one enormous
 * request that times out.
 */
import { useCallback, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { toast } from 'sonner';
import {
  Download,
  FileSpreadsheet,
  FileUp,
  Info,
  RotateCcw,
  Table2,
  UploadCloud,
} from 'lucide-react';
import InsightsReport from '../components/InsightsReport';
import ModelSelector from '../components/ModelSelector';
import SentimentPie from '../components/charts/SentimentPie';
import {
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  PageHeader,
  SentimentPill,
  Spinner,
  StatTile,
} from '../components/ui';
import { computeSummary, getInsights, predictBatch } from '../services/api';
import { usePredictions } from '../context/PredictionsContext';
import { buildResultsCsv, downloadCsv, parseTicketCsv, timestampedFilename } from '../lib/csv';
import { duration, modelLabel, truncate } from '../lib/format';

const CHUNK_SIZE = 25;

export default function Bulk() {
  const [model, setModel] = useState('bert');
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | parsing | analyzing | done | error
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [results, setResults] = useState([]);
  const [summary, setSummary] = useState(null);
  const [elapsedMs, setElapsedMs] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [insights, setInsights] = useState(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [insightsError, setInsightsError] = useState(null);

  const inputRef = useRef(null);
  const { addRecords } = usePredictions();

  const busy = status === 'parsing' || status === 'analyzing';

  const reset = useCallback(() => {
    setFile(null);
    setStatus('idle');
    setProgress({ done: 0, total: 0 });
    setResults([]);
    setSummary(null);
    setElapsedMs(null);
    setError(null);
    setNotice(null);
    setInsights(null);
    setInsightsLoading(false);
    setInsightsError(null);
    if (inputRef.current) inputRef.current.value = '';
  }, []);

  // Fire-and-render-separately: the Insights panel never blocks or fails the
  // core batch result the page already has, since it's a secondary summary
  // call over results the user can already see and export.
  const loadInsights = useCallback(async (collectedResults) => {
    setInsights(null);
    setInsightsError(null);
    setInsightsLoading(true);
    try {
      const data = await getInsights(collectedResults);
      setInsights(data);
    } catch (err) {
      setInsightsError(err.message);
    } finally {
      setInsightsLoading(false);
    }
  }, []);

  const handleFile = useCallback(
    async (incoming) => {
      if (!incoming) return;

      if (!/\.csv$/i.test(incoming.name) && incoming.type !== 'text/csv') {
        setError('Please upload a .csv file with a single "text" column.');
        setStatus('error');
        return;
      }

      setFile(incoming);
      setError(null);
      setNotice(null);
      setResults([]);
      setSummary(null);
      setStatus('parsing');

      let texts;
      try {
        const parsed = await parseTicketCsv(incoming);
        texts = parsed.texts;
        const bits = [];
        if (parsed.warning) bits.push(parsed.warning);
        if (parsed.skipped) bits.push(`${parsed.skipped} empty row(s) skipped.`);
        if (bits.length) setNotice(bits.join(' '));
      } catch (err) {
        setError(err.message);
        setStatus('error');
        return;
      }

      // --- Analyse in chunks, reporting real progress ---
      setStatus('analyzing');
      setProgress({ done: 0, total: texts.length });
      const started = performance.now();
      const collected = [];

      try {
        for (let i = 0; i < texts.length; i += CHUNK_SIZE) {
          const chunk = texts.slice(i, i + CHUNK_SIZE);
          // Sequential by design: chunks must be ordered, and firing 40
          // parallel requests at a CPU-bound model helps nobody.
          // eslint-disable-next-line no-await-in-loop
          const res = await predictBatch(chunk, model);
          collected.push(...res.results);
          setProgress({ done: Math.min(i + chunk.length, texts.length), total: texts.length });
          setResults([...collected]);
        }

        setSummary(computeSummary(collected));
        setElapsedMs(performance.now() - started);
        setStatus('done');
        addRecords(collected, { source: 'bulk' });
        toast.success(`Classified ${collected.length} tickets`, {
          description: `${computeSummary(collected).positive_percentage}% positive · ${modelLabel(model)}`,
        });
        loadInsights(collected);
      } catch (err) {
        setError(
          `${err.message}${
            collected.length ? ` ${collected.length} row(s) completed before the failure.` : ''
          }`,
        );
        // Keep partial results visible — they are still useful.
        if (collected.length) {
          setSummary(computeSummary(collected));
          addRecords(collected, { source: 'bulk' });
          loadInsights(collected);
        }
        setStatus('error');
      }
    },
    [model, addRecords, loadInsights],
  );

  const onDrop = (e) => {
    e.preventDefault();
    setDragging(false);
    if (busy) return;
    handleFile(e.dataTransfer?.files?.[0]);
  };

  function handleExport() {
    if (!results.length) return;
    downloadCsv(buildResultsCsv(results, { model }), timestampedFilename());
    toast('Exported to CSV', { description: `${results.length} rows` });
  }

  const pctDone = progress.total ? Math.round((progress.done / progress.total) * 100) : 0;
  const avgLatency = useMemo(
    () => (elapsedMs && results.length ? elapsedMs / results.length : null),
    [elapsedMs, results.length],
  );

  return (
    <div>
      <PageHeader
        eyebrow="Bulk analysis"
        title="Analyze a CSV of tickets"
        description="Upload a CSV with one ticket per row and classify the whole file in a single pass. Results can be exported back out as CSV."
        action={
          results.length || file ? (
            <button type="button" onClick={reset} className="btn-ghost" disabled={busy}>
              <RotateCcw size={14} aria-hidden="true" />
              Start over
            </button>
          ) : null
        }
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        {/* ---- Upload ---- */}
        <Card>
          <CardHeader
            title="Upload CSV"
            subtitle="Drag and drop, or click to browse"
            icon={UploadCloud}
          />
          <div className="card-pad space-y-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                if (!busy) setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => !busy && inputRef.current?.click()}
              onKeyDown={(e) => {
                if ((e.key === 'Enter' || e.key === ' ') && !busy) {
                  e.preventDefault();
                  inputRef.current?.click();
                }
              }}
              role="button"
              tabIndex={0}
              aria-label="Upload a CSV file"
              aria-disabled={busy}
              className={[
                'flex cursor-pointer flex-col items-center justify-center rounded-token border-2 border-dashed px-6 py-10 text-center transition-all duration-200',
                busy ? 'cursor-not-allowed opacity-60' : '',
                dragging
                  ? 'scale-[1.01] border-brand-soft bg-brand-primary/10'
                  : 'border-hairline-strong bg-surface-sunken hover:border-brand-soft/60 hover:bg-surface-raised',
              ].join(' ')}
            >
              <motion.span
                animate={dragging ? { scale: 1.08 } : { scale: 1 }}
                className={`mb-3 flex h-12 w-12 items-center justify-center rounded-xl transition-colors ${
                  dragging ? 'bg-brand-primary text-white' : 'bg-surface text-ink-muted'
                }`}
              >
                <FileUp size={20} aria-hidden="true" />
              </motion.span>
              <p className="text-sm font-semibold text-ink">
                {file ? file.name : 'Drop your CSV here'}
              </p>
              <p className="mt-1 text-xs text-ink-muted">
                {file
                  ? `${(file.size / 1024).toFixed(1)} KB`
                  : 'or click to browse — up to 5,000 rows'}
              </p>
              <input
                ref={inputRef}
                type="file"
                accept=".csv,text/csv"
                className="hidden"
                onChange={(e) => handleFile(e.target.files?.[0])}
              />
            </div>

            {/* CSV format guide */}
            <div className="rounded-token border border-hairline bg-surface-sunken p-4">
              <p className="flex items-center gap-2 text-xs font-semibold text-ink">
                <Info size={13} className="text-brand-soft" aria-hidden="true" />
                Expected format
              </p>
              <pre className="tabular mt-2.5 overflow-x-auto rounded-lg bg-canvas p-3 text-[11px] leading-relaxed text-ink-muted">
                <code>{`text
"Your app crashed during checkout."
"The new feature is fantastic!"
"I can't log in, please help."`}</code>
              </pre>
              <p className="mt-2 text-[11px] leading-relaxed text-ink-faint">
                A single <code className="text-ink-muted">text</code> column header, one ticket per
                row. Quoted fields with commas are handled correctly.
              </p>
            </div>

            <div className="border-t border-hairline pt-5">
              {/* "Both" is excluded here: POST /batch rejects model="both" by
                  design (a single summary can't describe two models'
                  disagreeing predictions) -- offering it on this page just
                  produces a confusing 422 for the user. */}
              <ModelSelector value={model} onChange={setModel} disabled={busy} allowBoth={false} />
            </div>

            {/* Progress */}
            {busy ? (
              <div className="animate-fade-in rounded-token border border-hairline bg-surface-sunken p-4">
                <div className="flex items-center justify-between">
                  <p className="flex items-center gap-2 text-xs font-semibold text-ink">
                    <Spinner size={13} className="text-brand-soft" />
                    {status === 'parsing' ? 'Parsing CSV…' : 'Running inference…'}
                  </p>
                  {status === 'analyzing' ? (
                    <span className="tabular text-xs font-semibold text-ink-muted">
                      {progress.done} / {progress.total}
                    </span>
                  ) : null}
                </div>
                <div
                  className="mt-3 h-2 w-full overflow-hidden rounded-full bg-canvas"
                  role="progressbar"
                  aria-valuenow={pctDone}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <motion.div
                    className="h-full rounded-full bg-gradient-brand"
                    animate={{ width: `${status === 'parsing' ? 8 : pctDone}%` }}
                    transition={{ duration: 0.3, ease: 'easeOut' }}
                  />
                </div>
              </div>
            ) : null}

            {notice ? (
              <p className="rounded-token border border-model-tfidf/25 bg-model-tfidf/[0.07] p-3 text-xs text-ink-muted">
                {notice}
              </p>
            ) : null}

            {error ? <ErrorState message={error} compact /> : null}
          </div>
        </Card>

        {/* ---- Distribution ---- */}
        <Card>
          <CardHeader
            title="Distribution"
            subtitle={summary ? `${summary.total} tickets classified` : 'Awaiting results'}
            icon={FileSpreadsheet}
          />
          <div className="card-pad">
            <SentimentPie
              positive={summary?.positive_count ?? 0}
              negative={summary?.negative_count ?? 0}
              height={240}
            />
          </div>
        </Card>
      </div>

      {/* ---- Summary cards ---- */}
      {summary ? (
        <div className="mt-6 grid gap-4 animate-fade-in-up sm:grid-cols-2 lg:grid-cols-4">
          <StatTile
            label="Total tickets"
            value={summary.total}
            icon={Table2}
            accent="brand"
            hint={`Model: ${modelLabel(model)}`}
          />
          <StatTile
            label="% Positive"
            value={summary.positive_percentage.toFixed(1)}
            unit="%"
            accent="positive"
            hint={`${summary.positive_count} tickets`}
          />
          <StatTile
            label="% Negative"
            value={summary.negative_percentage.toFixed(1)}
            unit="%"
            accent="negative"
            hint={`${summary.negative_count} tickets`}
          />
          <StatTile
            label="Avg. latency"
            value={avgLatency ? Math.round(avgLatency) : '—'}
            unit={avgLatency ? 'ms' : ''}
            hint={elapsedMs ? `${duration(elapsedMs)} wall clock` : 'per ticket'}
          />
        </div>
      ) : null}

      {/* ---- Actionable insights ---- */}
      {summary ? (
        <InsightsReport
          insights={insights}
          loading={insightsLoading}
          error={insightsError}
          onRetry={() => loadInsights(results)}
        />
      ) : null}

      {/* ---- Results table ---- */}
      <Card className="mt-6">
        <CardHeader
          title="Results"
          subtitle={results.length ? `${results.length} rows` : 'No rows yet'}
          icon={Table2}
          action={
            results.length ? (
              <button type="button" onClick={handleExport} className="btn-ghost !py-1.5 !text-xs">
                <Download size={13} aria-hidden="true" />
                Export CSV
              </button>
            ) : null
          }
        />

        {results.length ? (
          <div className="max-h-[32rem] overflow-auto">
            <table className="w-full min-w-[640px] border-collapse text-left text-sm">
              <thead className="sticky top-0 z-10 bg-surface">
                <tr className="border-b border-hairline">
                  <th
                    scope="col"
                    className="w-14 px-5 py-3 text-xs font-semibold uppercase tracking-wider text-ink-muted sm:px-6"
                  >
                    #
                  </th>
                  <th
                    scope="col"
                    className="px-3 py-3 text-xs font-semibold uppercase tracking-wider text-ink-muted"
                  >
                    Text preview
                  </th>
                  <th
                    scope="col"
                    className="w-32 px-3 py-3 text-xs font-semibold uppercase tracking-wider text-ink-muted"
                  >
                    Sentiment
                  </th>
                  <th
                    scope="col"
                    className="w-48 px-5 py-3 text-xs font-semibold uppercase tracking-wider text-ink-muted sm:px-6"
                  >
                    Confidence
                  </th>
                </tr>
              </thead>
              <tbody>
                {results.map((r, i) => (
                  <tr
                    key={i}
                    className="border-b border-hairline/60 transition-colors last:border-0 hover:bg-surface-raised/50"
                  >
                    <td className="tabular px-5 py-3 text-xs text-ink-faint sm:px-6">{i + 1}</td>
                    <td className="max-w-md px-3 py-3">
                      {/* Full text in the title attribute, per PRD. */}
                      <span className="block truncate text-ink-muted" title={r.text}>
                        {truncate(r.text, 90)}
                      </span>
                    </td>
                    <td className="px-3 py-3">
                      <SentimentPill label={r.label} size="sm" />
                    </td>
                    <td className="px-5 py-3 sm:px-6">
                      <div className="flex items-center gap-2.5">
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-sunken">
                          <div
                            className={`h-full rounded-full ${
                              r.label === 'Positive'
                                ? 'bg-sentiment-positive'
                                : 'bg-sentiment-negative'
                            }`}
                            style={{ width: `${r.confidence * 100}%` }}
                          />
                        </div>
                        <span className="tabular w-12 shrink-0 text-right text-xs font-semibold text-ink">
                          {(r.confidence * 100).toFixed(1)}%
                        </span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            icon={Table2}
            title="No results yet"
            description="Upload a CSV above to classify a batch of tickets. Each row's sentiment and confidence will be listed here, ready to export."
          />
        )}
      </Card>
    </div>
  );
}
