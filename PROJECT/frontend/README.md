# Frontend — Support-Ticket Sentiment Classifier

React 18 + Vite dashboard for the BERT vs TF-IDF sentiment API. Dark-theme
SaaS-style UI implementing PRD section 9.

## Running

```bash
npm install
npm run dev      # http://localhost:3000  (port fixed: the backend's CORS allow-list expects it)
npm run build    # production build to dist/
npm test         # Vitest + React Testing Library
```

The API base URL is read from `VITE_API_BASE_URL` (see `.env`), defaulting to
`http://localhost:8000/api/v1`. Nothing is hardcoded in components.

## Routes

| Route | Page | What it does |
|---|---|---|
| `/` | Analyzer | Textarea + model selector → `POST /predict`; result card with sentiment, confidence bar, latency; last 5 predictions |
| `/bulk` | Bulk Analyzer | CSV drag-drop → `POST /batch` in chunks; summary cards, donut, results table, CSV export |
| `/dashboard` | Dashboard | Session activity analytics + live model-comparison cards from `GET /metrics` |
| `/report` | Evaluation Report | Metrics table, grouped bar chart, improvement deltas, methodology |
| `/login` | Login | `POST /auth/login`, stores the bearer token |

## Architecture notes

- **`src/design/tokens.js`** is the single source of truth for every colour,
  radius and shadow. Both `tailwind.config.js` and the Recharts theme
  (`src/lib/chartTheme.js`) import it, so no component contains a hex code.
- **`src/services/api.js`** owns every network call. Components never import
  axios. It also normalises response shapes and translates HTTP status codes
  into user-facing messages (PRD 8.3 / 9.4).
- **`src/context/PredictionsContext.jsx`** holds session predictions
  (localStorage-backed) and derives the dashboard aggregates.

### Data provenance

The PRD defines no history-listing endpoint — `/predict` and `/batch` are
stateless — so the Dashboard's activity charts aggregate predictions made in
this browser and are labelled **"this session"** in the UI rather than claiming
to be server-side all-time history. Model-quality figures come from the real
`GET /metrics`. If that endpoint is unreachable, the PRD's reference values are
shown behind a visible *"Reference values — API offline"* badge so placeholder
numbers are never mistaken for measured results.

### Testing

Uses **Vitest** rather than Jest. It is Vite-native, so it shares the existing
`vite.config.js` transform pipeline and needs no separate Babel/ESM
configuration — with Vite + ESM, Jest requires extra plumbing for no benefit
here. The API surface is Jest-compatible (`describe`/`it`/`expect`) and it runs
alongside React Testing Library 14 unchanged.
