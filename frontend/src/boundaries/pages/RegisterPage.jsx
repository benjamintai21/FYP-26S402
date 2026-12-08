import { useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { updateSubscription } from '../api';
import Icon from '../components/Icon';
import PortalAuthHero from '../components/PortalAuthHero';
import { homeForRole, MEMBER_ROLES } from '../../controls/roles';
import { isNativeApp } from '../../controls/platform';

export default function RegisterPage({ portal = 'member' }) {
  const { register, refreshUser, loading } = useApp();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const nativeApp = isNativeApp();
  const isBusinessPortal = portal === 'business';
  const intendedPlan = searchParams.get('plan');
  const intendedCycle = searchParams.get('cycle') || 'monthly';

  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    role: isBusinessPortal ? 'business' : 'registered',
    consent: false,
  });
  const [error, setError] = useState(null);
  const [showPassword, setShowPassword] = useState(false);

  if (nativeApp && isBusinessPortal) {
    return <Navigate to="/register" replace />;
  }

  const handleChange = (e) => {
    const { name, value, type, checked } = e.target;
    setForm({ ...form, [name]: type === 'checkbox' ? checked : value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (form.password.length < 6) {
      setError('Password must be at least 6 characters');
      return;
    }
    try {
      const result = await register(form);
      if (intendedPlan === 'premium' && result.user.role === 'registered') {
        try {
          await updateSubscription('start', intendedCycle);
          await refreshUser();
        } catch {
          // If subscription fails, they remain registered and can retry in subscription page
        }
      }

      // Always enforce interactive onboarding for every newly registered member
      localStorage.removeItem('h360_pending_baseline');
      if (MEMBER_ROLES.includes(result.user.role)) {
        navigate('/onboarding', { replace: true });
        return;
      }

      navigate(homeForRole(result.user.role), { replace: true });
    } catch (err) {
      setError(err.message);
    }
  };

  const showSplitPortalHero = !nativeApp;

  return (
    <main className={showSplitPortalHero ? 'auth-split-wrap' : 'auth-wrap'}>
      {showSplitPortalHero && <PortalAuthHero portal={isBusinessPortal ? 'business' : 'member'} />}
      <section className="auth-card">
        <div className="auth-card-topbar">
          <Link to={nativeApp ? '/login' : '/'} className="auth-brand" aria-label="Healthy360 home">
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
          {isBusinessPortal && (
            <span className="role-badge role-business" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
              PARTNER REGISTRATION
            </span>
          )}
          <h1>{isBusinessPortal ? 'Register a Business Partner' : 'Create your account'}</h1>
          <p>
            {isBusinessPortal
              ? 'Create a gym, trainer, or wellness sponsor account for the web portal.'
              : 'Create your member account to begin personalized onboarding.'}
          </p>
        </div>
        {!isBusinessPortal && intendedPlan === 'premium' && (
          <div className="auth-promo-banner">
            <strong>Healthy360 Plus ({intendedCycle === 'annual' ? 'Annual Plan · Save 20%' : 'Monthly Plan'}) Selected</strong>: Create your account below to activate your premium access and continue directly to lifestyle onboarding.
          </div>
        )}
        {error && <div className="alert-error" role="alert">{error}</div>}
        <form onSubmit={handleSubmit}>
          <div className="form-group auth-field">
            <label htmlFor="name">Your name</label>
            <div className="auth-input-wrap">
              <Icon name="user" size={19} />
              <input id="name" name="name" autoComplete="name" placeholder="How should we greet you?" required value={form.name} onChange={handleChange} />
            </div>
          </div>
          <div className="form-group auth-field">
            <label htmlFor="email">Email address</label>
            <div className="auth-input-wrap">
              <Icon name="mail" size={19} />
              <input id="email" name="email" type="email" autoComplete="email" inputMode="email" placeholder="you@example.com" required value={form.email} onChange={handleChange} />
            </div>
          </div>
          <div className="form-group auth-field">
            <label htmlFor="password">Password</label>
            <div className="auth-input-wrap">
              <Icon name="lock" size={19} />
              <input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="new-password" placeholder="At least 6 characters" minLength={6} required value={form.password} onChange={handleChange} />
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
          <label className="consent">
            <input type="checkbox" name="consent" required checked={form.consent} onChange={handleChange} />
            <span>{form.role === 'registered' ? (
              <>I consent to Healthy360 collecting and processing my lifestyle data under the <Link to="/privacy" target="_blank" rel="noopener noreferrer">PDPA Terms & Privacy Policy</Link>. I understand this is non-clinical guidance.</>
            ) : (
              <>I consent to Healthy360 processing my account information under the <Link to="/privacy" target="_blank" rel="noopener noreferrer">Privacy Policy</Link> to provide business access.</>
            )}</span>
          </label>
          <button type="submit" className="submit-btn auth-submit" disabled={loading}>
            {loading ? 'Creating your account...' : <>Create account <Icon name="arrow" size={19} /></>}
          </button>
        </form>
        <div className="auth-trust"><Icon name="lock" size={15} /> Private by design. Non-clinical guidance.</div>
        <p className="auth-switch">
          Already have an account? <Link to={isBusinessPortal ? '/business/login' : '/login'}>Sign in</Link>
        </p>
        {!nativeApp && !isBusinessPortal && (
          <p className="auth-switch auth-switch-divider">
            Registering a gym or wellness studio? <Link to="/business/register">Partner Sign Up</Link>
          </p>
        )}
        {!nativeApp && isBusinessPortal && (
          <p className="auth-switch auth-switch-divider">
            Signing up as an individual user? <Link to="/register">Member Sign Up</Link>
          </p>
        )}
      </section>
    </main>
  );
}