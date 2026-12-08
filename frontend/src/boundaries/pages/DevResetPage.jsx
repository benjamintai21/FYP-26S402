import { useState } from 'react';
import { Link } from 'react-router-dom';
import { requestSimulatedReset, confirmSimulatedReset } from '../api';
import Icon from '../components/Icon';
import PortalAuthHero from '../components/PortalAuthHero';

export default function DevResetPage() {
  const [email, setEmail] = useState('');
  const [token, setToken] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const request = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setToken('');
    try {
      const result = await requestSimulatedReset(email);
      setToken(result.token);
      setMessage(result.message);
    } catch (err) {
      setError(err.message);
    }
  };

  const confirm = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    try {
      const result = await confirmSimulatedReset(email, token, password);
      setToken('');
      setPassword('');
      setMessage(result.message);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <main className="auth-split-wrap">
      <PortalAuthHero portal="member" />
      <section className="auth-card">
        <div className="auth-card-topbar">
          <Link to="/" className="auth-brand" aria-label="Healthy360 home">
            <span className="auth-brand-mark"><Icon name="activity" size={23} /></span>
            <span>Healthy<span>360</span></span>
          </Link>
          <Link to="/" className="auth-home-pill">
            &larr; Home
          </Link>
        </div>

        <div className="auth-heading">
          <span className="role-badge role-admin" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
            DEV SIMULATION ONLY
          </span>
          <h1>Development password reset</h1>
          <p>Local-only simulation. No email is sent; disabled when DEV_SIMULATED_RESET is off.</p>
        </div>

        {message && (
          <div className="auth-promo-banner" role="status">
            {message}
          </div>
        )}
        {error && <div className="alert-error" role="alert">{error}</div>}

        <form onSubmit={request}>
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
          <button className="submit-btn auth-submit" type="submit">
            Generate simulated token <Icon name="arrow" size={19} />
          </button>
        </form>

        {token && (
          <form onSubmit={confirm} style={{ marginTop: '1.5rem', paddingTop: '1.25rem', borderTop: '1px solid rgba(148, 163, 184, 0.2)' }}>
            <div className="form-group auth-field">
              <label htmlFor="reset-token">Development token</label>
              <div className="auth-input-wrap">
                <Icon name="shield" size={19} />
                <input
                  id="reset-token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  required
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
            <button className="submit-btn auth-submit" type="submit">
              Reset password <Icon name="arrow" size={19} />
            </button>
          </form>
        )}

        <div className="auth-trust"><Icon name="lock" size={15} /> Restricted to local loopback dev environments</div>

        <p className="auth-switch auth-switch-divider">
          <Link to="/login">Back to Log In</Link>
        </p>
      </section>
    </main>
  );
}
