/**
 * Home page integration test: the page renders, and Analyze goes through the
 * api service layer (mocked) and renders the returned prediction.
 *
 * The service module is mocked rather than axios itself — that is the contract
 * components are written against.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Home from '../pages/Home';
import { PredictionsProvider } from '../context/PredictionsContext';
import { predictText } from '../services/api';

vi.mock('../services/api', () => ({
  predictText: vi.fn(),
  API_BASE_URL: 'http://localhost:8000/api/v1',
}));

function renderHome() {
  return render(
    <MemoryRouter>
      <PredictionsProvider>
        <Home />
      </PredictionsProvider>
    </MemoryRouter>,
  );
}

describe('Home / Analyzer page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders the analyzer with its empty state', () => {
    renderHome();

    expect(
      screen.getByRole('heading', { name: /support-ticket sentiment classifier/i }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/ticket text/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^analyze$/i })).toBeInTheDocument();
    // PRD 9.4: a helpful empty state before any prediction exists.
    expect(screen.getByText(/no analysis yet/i)).toBeInTheDocument();
  });

  it('disables Analyze until some text has been entered', async () => {
    renderHome();
    const button = screen.getByRole('button', { name: /^analyze$/i });
    expect(button).toBeDisabled();

    await userEvent.type(screen.getByLabelText(/ticket text/i), 'This is terrible.');
    expect(button).toBeEnabled();
  });

  it('calls the api service with the text and selected model, then shows the result', async () => {
    predictText.mockResolvedValue({
      kind: 'single',
      predictions: [
        {
          text: 'Your app keeps crashing!',
          label: 'Negative',
          labelId: 0,
          confidence: 0.976,
          modelUsed: 'bert',
          processingTimeMs: 142,
        },
      ],
    });

    renderHome();

    await userEvent.type(screen.getByLabelText(/ticket text/i), 'Your app keeps crashing!');
    await userEvent.click(screen.getByRole('button', { name: /^analyze$/i }));

    expect(predictText).toHaveBeenCalledWith('Your app keeps crashing!', 'bert');

    // Scope to the result card: the confidence also appears in the
    // recent-predictions list, which is correct but ambiguous for a query.
    const card = await waitFor(() => screen.getByRole('article'));
    expect(within(card).getByText('97.6%')).toBeInTheDocument();
    expect(within(card).getByText('Negative')).toBeInTheDocument();
    expect(within(card).getByText('142 ms')).toBeInTheDocument();

    // The prediction is also recorded in the session list.
    expect(screen.getByText(/recent predictions/i)).toBeInTheDocument();
  });

  it('shows a friendly error message when the API call fails', async () => {
    predictText.mockRejectedValue(
      new Error('Cannot reach the API at http://localhost:8000/api/v1.'),
    );

    renderHome();

    await userEvent.type(screen.getByLabelText(/ticket text/i), 'Anything');
    await userEvent.click(screen.getByRole('button', { name: /^analyze$/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });
    expect(screen.getByText(/cannot reach the api/i)).toBeInTheDocument();
  });
});
