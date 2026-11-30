/**
 * The result card is the single most important thing on screen, so its colour
 * coding is worth pinning down: a Positive result must never render in the
 * negative colour, and vice versa.
 */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ResultCard from '../components/ResultCard';

const base = {
  text: 'The new update fixed all my issues.',
  confidence: 0.934,
  modelUsed: 'bert',
  processingTimeMs: 142,
};

describe('ResultCard', () => {
  it('renders a Positive result in the positive sentiment colour', () => {
    const { container } = render(<ResultCard prediction={{ ...base, label: 'Positive' }} />);

    expect(screen.getByText('Positive')).toBeInTheDocument();
    expect(container.querySelector('.bg-sentiment-positive')).toBeTruthy();
    expect(container.querySelector('.bg-sentiment-negative')).toBeNull();
  });

  it('renders a Negative result in the negative sentiment colour', () => {
    const { container } = render(
      <ResultCard prediction={{ ...base, label: 'Negative', confidence: 0.976 }} />,
    );

    expect(screen.getByText('Negative')).toBeInTheDocument();
    expect(container.querySelector('.bg-sentiment-negative')).toBeTruthy();
    expect(container.querySelector('.bg-sentiment-positive')).toBeNull();
  });

  it('shows confidence as a percentage and the processing time in ms', () => {
    render(<ResultCard prediction={{ ...base, label: 'Positive' }} />);

    expect(screen.getByText('93.4%')).toBeInTheDocument();
    expect(screen.getByText('142 ms')).toBeInTheDocument();
    // The bar is a real progressbar, so the value is exposed assistively too.
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '93.4');
  });
});
