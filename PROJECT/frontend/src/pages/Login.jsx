/**
 * Page 5 — Login (PRD 9.2, P2 good-to-have).
 *
 * Demonstrates a working auth round-trip against POST /api/v1/auth/login.
 * The JWT is stored by the api service and attached to later requests, but it
 * deliberately does NOT gate the other routes — the core endpoints are public
 * in this project, and a hard gate would only get in a demo's way.
 */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, Eye, EyeOff, Info, LogIn, LogOut, ShieldCheck } from 'lucide-react';
import { Card, ErrorState, Spinner } from '../components/ui';
import { clearToken, getToken, login } from '../services/api';

export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [signedIn, setSignedIn] = useState(() => Boolean(getToken()));

  const navigate = useNavigate();

  async function handleSubmit(e) {
    e.preventDefault();
    if (!username.trim() || !password) return;

    setLoading(true);
    setError(null);

    try {
      await login(username.trim(), password);
      setSuccess(true);
      setSignedIn(true);
      // Brief confirmation, then redirect Home per the PRD.
      setTimeout(() => navigate('/'), 900);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleSignOut() {
    clearToken();
    setSignedIn(false);
    setSuccess(false);
    setUsername('');
    setPassword('');
  }

  return (
    <div className="mx-auto flex max-w-md flex-col justify-center py-6 sm:py-12">
      <div className="mb-8 text-center">
        <span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-token bg-brand-primary shadow-token">
          <ShieldCheck size={22} className="text-white" aria-hidden="true" />
        </span>
        <h1 className="text-2xl font-bold tracking-tight text-ink">Sign in to Sentinel</h1>
        <p className="mt-2 text-sm text-ink-muted">
          Authenticate against the API to obtain a bearer token.
        </p>
      </div>

      <Card className="card-pad">
        {signedIn && !loading ? (
          <div className="animate-fade-in text-center">
            <CheckCircle2
              size={32}
              className="mx-auto mb-3 text-sentiment-positive"
              aria-hidden="true"
            />
            <p className="text-sm font-semibold text-ink">You are signed in</p>
            <p className="mt-1.5 text-sm text-ink-muted">
              A bearer token is stored and attached to subsequent API requests.
            </p>
            <div className="mt-5 flex justify-center gap-3">
              <button type="button" onClick={() => navigate('/')} className="btn-primary">
                Go to Analyzer
              </button>
              <button type="button" onClick={handleSignOut} className="btn-ghost">
                <LogOut size={14} aria-hidden="true" />
                Sign out
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="username" className="label">
                Username
              </label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="admin"
                disabled={loading}
                className="field"
                required
              />
            </div>

            <div>
              <label htmlFor="password" className="label">
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  disabled={loading}
                  className="field pr-11"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  disabled={loading}
                  className="absolute inset-y-0 right-0 flex items-center px-3.5 text-ink-faint transition-colors hover:text-ink-muted disabled:cursor-not-allowed"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  tabIndex={-1}
                >
                  {showPassword ? (
                    <EyeOff size={15} aria-hidden="true" />
                  ) : (
                    <Eye size={15} aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            {error ? <ErrorState message={error} compact /> : null}

            {success ? (
              <p className="flex items-center gap-2 rounded-token border border-sentiment-positive/25 bg-sentiment-positive/[0.08] p-3 text-sm text-sentiment-positive">
                <CheckCircle2 size={15} aria-hidden="true" />
                Signed in — redirecting…
              </p>
            ) : null}

            <button
              type="submit"
              disabled={loading || !username.trim() || !password}
              className="btn-primary w-full"
            >
              {loading ? (
                <>
                  <Spinner size={15} />
                  Signing in…
                </>
              ) : (
                <>
                  <LogIn size={15} aria-hidden="true" />
                  Sign in
                </>
              )}
            </button>
          </form>
        )}
      </Card>

      <p className="mt-5 flex items-start gap-2 rounded-token border border-hairline bg-surface-sunken p-3.5 text-xs leading-relaxed text-ink-muted">
        <Info size={14} className="mt-0.5 shrink-0 text-brand-soft" aria-hidden="true" />
        <span>
          Authentication is an optional extra in this project. The analyzer, bulk upload, dashboard
          and report all work without signing in — this page exists to demonstrate the token
          round-trip against <code className="text-ink">POST /auth/login</code>.
        </span>
      </p>
    </div>
  );
}
