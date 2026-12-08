import { useState } from 'react';
import { Link } from 'react-router-dom';
import { requestPasswordReset } from '../api';
import Icon from '../components/Icon';
import PortalAuthHero from '../components/PortalAuthHero';
import { isNativeApp, hasMobileAccountHistory } from '../../controls/platform';

export default function ForgotPasswordPage() {
  const nativeApp = isNativeApp();
  const brandHome = nativeApp ? (hasMobileAccountHistory() ? '/login' : '/onboarding') : '/';
  const showSplitPortalHero = !nativeApp;

  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);
    try {
      const result = await requestPasswordReset(email);
      setMessage(result.message);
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
          <h1>Forgot password</h1>
          <p>Enter your account email to receive a password reset token.</p>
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
              />
            </div>
          </div>

          <button className="submit-btn auth-submit" type="submit" disabled={busy}>
            {busy ? 'Sending...' : <>Send reset token <Icon name="arrow" size={19} /></>}
          </button>
        </form>

        <div className="auth-trust"><Icon name="lock" size={15} /> SHA-256 protected 15-minute reset tokens</div>

        <p className="auth-switch">
          Already have a reset token? <Link to="/reset-password">Enter token</Link>
        </p>
        <p className="auth-switch auth-switch-divider">
          Remembered your password? <Link to="/login">Back to Log In</Link>
        </p>
      </section>
    </main>
  );
}
