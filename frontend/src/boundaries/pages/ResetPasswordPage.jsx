import { useState, useEffect } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { confirmPasswordReset } from '../api';
import Icon from '../components/Icon';
import PortalAuthHero from '../components/PortalAuthHero';
import { isNativeApp, hasMobileAccountHistory } from '../../controls/platform';

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const nativeApp = isNativeApp();
  const brandHome = nativeApp ? (hasMobileAccountHistory() ? '/login' : '/onboarding') : '/';
  const showSplitPortalHero = !nativeApp;

  const [email, setEmail] = useState(searchParams.get('email') || '');
  const [token, setToken] = useState(searchParams.get('token') || '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const emailParam = searchParams.get('email');
    const tokenParam = searchParams.get('token');
    if (emailParam) setEmail(emailParam);
    if (tokenParam) setToken(tokenParam);
  }, [searchParams]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const result = await confirmPasswordReset(email, token, password);
      setMessage(result.message);
      setPassword('');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className={showSplitPortalHero ? 'auth-split-wrap' : 'auth-wrap'}>
      {showSplitPortalHero && <PortalAuthHero portal="member" />}
      <section className="auth-card">
        <div className="auth-card-topbar">
          <Link to={brandHome} className="auth-brand" aria-label="Healthy360 home">
            <span className="auth-brand-mark"><Icon name="activity" size={23} /></span>
            <span>Healthy<span>360</span></span>
          </Link>
          {!nativeApp && (
            <Link to="/" className="auth-home-pill">
              &larr; Home
            </Link>
          )}
        </div>

        <div className="auth-heading">
          <h1>Reset password</h1>
          <p>Enter your reset token and choose a new password.</p>
        </div>

        {message && (
          <div className="auth-promo-banner" role="status">
            {message}
          </div>
        )}
        {error && <div className="alert-error" role="alert">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group auth-field">
            <label htmlFor="reset-email">Account email</label>
            <div className="auth-input-wrap">
              <Icon name="mail" size={19} />
              <input
                id="reset-email"
                type="email"
                autoComplete="email"
                inputMode="email"
                placeholder="you@example.com"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                readOnly={!!searchParams.get('email')}
              />
            </div>
          </div>

          <div className="form-group auth-field">
            <label htmlFor="reset-token">Reset token</label>
            <div className="auth-input-wrap">
              <Icon name="shield" size={19} />
              <input
                id="reset-token"
                placeholder="Paste your reset token"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                readOnly={!!searchParams.get('token')}
              />
            </div>
          </div>

          <div className="form-group auth-field">
            <label htmlFor="reset-password">New password</label>
            <div className="auth-input-wrap">
              <Icon name="lock" size={19} />
              <input
                id="reset-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                placeholder="At least 6 characters"
                minLength={6}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="password-toggle"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                onClick={() => setShowPassword((visible) => !visible)}
              >
                <Icon name={showPassword ? 'eyeOff' : 'eye'} size={19} />
              </button>
            </div>
            <span className="hint-text">Minimum 6 characters</span>
          </div>

          <button className="submit-btn auth-submit" type="submit" disabled={busy}>
            {busy ? 'Resetting...' : <>Reset password <Icon name="arrow" size={19} /></>}
          </button>
        </form>

        <div className="auth-trust"><Icon name="lock" size={15} /> Other active sessions will be signed out</div>

        <p className="auth-switch auth-switch-divider">
          Ready to sign in? <Link to="/login">Back to Log In</Link>
        </p>
      </section>
    </main>
  );
}
