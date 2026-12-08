import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import Icon from '../components/Icon';
import PortalAuthHero from '../components/PortalAuthHero';
import { homeForRole, MEMBER_ROLES } from '../../controls/roles';
import { isNativeApp, hasMobileAccountHistory } from '../../controls/platform';

const PORTAL_META = {
  member: {
    badge: null,
    badgeClass: '',
    title: 'Welcome back',
    subtitleWeb: 'Sign in to access your personalized wellness plan.',
    subtitleNative: 'Sign in to your Healthy360 member account.',
    submitLabel: 'Continue',
    trustNote: 'Your health data stays private',
    showRegister: true,
    registerTo: '/register',
    registerLabel: 'Create an account',
    showReset: true,
  },
  business: {
    badge: 'PARTNER PORTAL',
    badgeClass: 'role-badge role-business',
    title: 'Business Partner Sign In',
    subtitleWeb: 'Manage your studio services, workshops, challenges, and cohort analytics.',
    subtitleNative: '',
    submitLabel: 'Sign in to Partner Portal',
    trustNote: 'Web Partner Portal · k-anonymous analytics enforced',
    showRegister: true,
    registerTo: '/business/register',
    registerLabel: 'Register a business account',
    showReset: true,
  },
  admin: {
    badge: 'SYSTEM ADMINISTRATION',
    badgeClass: 'role-badge role-admin',
    title: 'System Admin Console',
    subtitleWeb: 'Authorized web governance, fairness auditing, and platform moderation.',
    subtitleNative: '',
    submitLabel: 'Sign in to Admin Console',
    trustNote: 'Restricted web governance access',
    showRegister: false,
    registerTo: '',
    registerLabel: '',
    showReset: false,
  },
};

export default function LogInPage({ portal = 'member' }) {
  const { login, loading } = useApp();
  const navigate = useNavigate();
  const nativeApp = isNativeApp();
  const activePortal = PORTAL_META[portal] ? portal : 'member';
  const meta = PORTAL_META[activePortal];
  const brandHome = nativeApp ? (hasMobileAccountHistory() ? '/login' : '/onboarding') : '/';

  const [form, setForm] = useState({ email: '', password: '' });
  const [error, setError] = useState(null);
  const [showPassword, setShowPassword] = useState(false);

  if (nativeApp && activePortal !== 'member') {
    return <Navigate to="/login" replace />;
  }

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      const result = await login({ ...form, profile: activePortal });
      if (MEMBER_ROLES.includes(result.user.role) && !result.user.onboarded) {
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
      {showSplitPortalHero && <PortalAuthHero portal={activePortal} />}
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
          {meta.badge && (
            <span className={meta.badgeClass} style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
              {meta.badge}
            </span>
          )}
          <h1>{meta.title}</h1>
          <p>{nativeApp ? meta.subtitleNative : meta.subtitleWeb}</p>
        </div>
        {error && <div className="alert-error" role="alert">{error}</div>}
        <form onSubmit={handleSubmit}>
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
              <input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" placeholder="Enter your password" required value={form.password} onChange={handleChange} />
              <button
                type="button"
                className="password-toggle"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                onClick={() => setShowPassword((visible) => !visible)}
              >
                <Icon name={showPassword ? 'eyeOff' : 'eye'} size={19} />
              </button>
            </div>
          </div>
          <button type="submit" className="submit-btn auth-submit" disabled={loading}>
            {loading ? 'Signing in...' : <>{meta.submitLabel} <Icon name="arrow" size={19} /></>}
          </button>
        </form>
        <div className="auth-trust"><Icon name="lock" size={15} /> {meta.trustNote}</div>

        {meta.showRegister && (
          <p className="auth-switch">
            {activePortal === 'business' ? 'New wellness partner?' : 'New to Healthy360?'}{' '}
            <Link to={meta.registerTo}>{meta.registerLabel}</Link>
          </p>
        )}
        {meta.showReset && (
          <>
            <p className="auth-switch"><Link to="/forgot-password">Forgot password?</Link></p>
            {!nativeApp && <p className="auth-switch"><Link to="/dev-reset">Development password reset</Link></p>}
          </>
        )}

        {nativeApp && activePortal === 'member' && (
          <p className="auth-switch">
            First time here? <Link to="/onboarding">Start personalized onboarding</Link>
          </p>
        )}
        {!nativeApp && activePortal === 'member' && (
          <p className="auth-switch auth-switch-divider">
            Fitness partner or sponsor? <Link to="/business/login">Business Partner Portal</Link>
          </p>
        )}
        {!nativeApp && activePortal === 'business' && (
          <p className="auth-switch auth-switch-divider">
            Looking for member sign in? <Link to="/login">Consumer Login</Link>
          </p>
        )}
        {!nativeApp && activePortal === 'admin' && (
          <p className="auth-switch auth-switch-divider">
            <Link to="/">Return to Healthy360 Home</Link>
          </p>
        )}
      </section>
    </main>
  );
}
