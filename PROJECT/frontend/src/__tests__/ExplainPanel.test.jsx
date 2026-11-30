/**
 * ExplainPanel (PRD stretch goal S1 attention, S2 LIME): collapsed by
 * default, fetches lazily on open, and offers both tabs only for BERT.
 */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ExplainPanel from '../components/ExplainPanel';
import { explainAttention, explainLime } from '../services/api';

vi.mock('../services/api', () => ({
  explainAttention: vi.fn(),
  explainLime: vi.fn(),
}));

describe('ExplainPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('is collapsed by default and fetches nothing until opened', () => {
    render(<ExplainPanel text="Great service" label="Positive" modelUsed="bert" />);

    expect(screen.getByText(/why this result/i)).toBeInTheDocument();
    expect(explainAttention).not.toHaveBeenCalled();
    expect(explainLime).not.toHaveBeenCalled();
  });

  it('offers both Attention and LIME tabs for a BERT prediction, fetching on open', async () => {
    explainAttention.mockResolvedValue({
      label: 'Positive',
      label_id: 1,
      confidence: 0.98,
      tokens: [
        { token: '[CLS]', weight: 1 },
        { token: 'great', weight: 0.9 },
        { token: 'service', weight: 0.6 },
        { token: '[SEP]', weight: 0 },
      ],
    });

    render(<ExplainPanel text="great service" label="Positive" modelUsed="bert" />);
    await userEvent.click(screen.getByText(/why this result/i));

    expect(await screen.findByRole('button', { name: /attention/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /lime/i })).toBeInTheDocument();

    await waitFor(() => expect(explainAttention).toHaveBeenCalledWith('great service'));
    expect(await screen.findByText('great')).toBeInTheDocument();
  });

  it('only offers the LIME tab for a TF-IDF prediction (no attention mechanism)', async () => {
    explainLime.mockResolvedValue({
      label: 'Negative',
      label_id: 0,
      confidence: 0.81,
      top_features: [{ word: 'terrible', weight: 0.7 }],
    });

    render(<ExplainPanel text="terrible experience" label="Negative" modelUsed="tfidf" />);
    await userEvent.click(screen.getByText(/why this result/i));

    expect(screen.queryByRole('button', { name: /attention/i })).not.toBeInTheDocument();
    await waitFor(() => expect(explainLime).toHaveBeenCalledWith('terrible experience', 'tfidf'));
    expect(await screen.findByText('terrible')).toBeInTheDocument();
  });

  it('shows a retry option when the explanation request fails', async () => {
    explainLime.mockRejectedValue(new Error('Explanation failed: timeout'));

    render(<ExplainPanel text="slow app" label="Negative" modelUsed="tfidf" />);
    await userEvent.click(screen.getByText(/why this result/i));

    expect(await screen.findByText(/explanation failed/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument();
  });

  it('caches a tab after the first fetch -- reopening does not re-request', async () => {
    explainLime.mockResolvedValue({
      label: 'Positive',
      label_id: 1,
      confidence: 0.9,
      top_features: [{ word: 'fast', weight: 0.5 }],
    });

    render(<ExplainPanel text="fast response" label="Positive" modelUsed="tfidf" />);
    const toggle = screen.getByText(/why this result/i);

    await userEvent.click(toggle); // open -> fetch
    await screen.findByText('fast');
    await userEvent.click(toggle); // close
    await userEvent.click(toggle); // reopen -> should reuse cache

    expect(explainLime).toHaveBeenCalledTimes(1);
  });
});
