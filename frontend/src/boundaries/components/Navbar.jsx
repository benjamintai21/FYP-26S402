import { useState, useEffect, useRef } from 'react';
import { NavLink, Link, useLocation, useNavigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import Icon from './Icon';
import { homeForRole, MEMBER_ROLES } from '../../controls/roles';
import { isNativeApp, hasMobileAccountHistory } from '../../controls/platform';
import { APK_DOWNLOAD_URL } from '../api';

const MEMBER_MOBILE_TABS = [
  { to: '/dashboard', label: 'Today', icon: 'home' },
  { to: '/marketplace', label: 'Explore', icon: 'compass' },
  { to: '/log', label: 'Record', icon: 'activity', center: true },
  { to: '/rewards', label: 'Rewards', icon: 'trophy' },
  { to: '/profile', label: 'You', icon: 'user' },
];

const BUSINESS_MOBILE_TABS = [
  { to: '/business', label: 'Portal', icon: 'home' },
  { to: '/marketplace', label: 'Explore', icon: 'compass' },
  { to: '/profile', label: 'Profile', icon: 'user' },
];

const ADMIN_MOBILE_TABS = [
  { to: '/admin', label: 'Admin', icon: 'shield' },
  { to: '/more', label: 'Tools', icon: 'compass' },
];

export default function Navbar() {
  const { user, logout } = useApp();
  const [logoutError, setLogoutError] = useState('');
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [apkBannerDismissed, setApkBannerDismissed] = useState(() => {
    try {
      return sessionStorage.getItem('h360_apk_banner_dismissed') === '1';
    } catch {
      return false;
    }
  });
  const menuRef = useRef(null);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const nativeApp = isNativeApp();

  const linkClass = ({ isActive }) => (isActive ? 'active' : undefined);
  const isOnboardingRoute = pathname === '/onboarding';
  const isAuthRoute = ['/login', '/business/login', '/admin/login', '/register', '/business/register', '/forgot-password', '/reset-password', '/dev-reset'].includes(pathname);
  const showMobileTabs = !isAuthRoute && pathname !== '/onboarding';
  const member = user && MEMBER_ROLES.includes(user.role);
  const portalPath = user
    ? homeForRole(user.role)
    : (nativeApp ? (hasMobileAccountHistory() ? '/login' : '/onboarding') : '/');
  const mobileTabs = member
    ? MEMBER_MOBILE_TABS
    : (user?.role === 'admin' ? ADMIN_MOBILE_TABS : BUSINESS_MOBILE_TABS);
  const showTopApkBanner = !nativeApp && !apkBannerDismissed && (!user || member);

  const dismissApkBanner = () => {
    setApkBannerDismissed(true);
    try {
      sessionStorage.setItem('h360_apk_banner_dismissed', '1');
    } catch {
      // ignore storage errors
    }
  };

  // Close dropdown on route change or click outside
  useEffect(() => {
    setUserMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setUserMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleLogout = async () => {
    setLogoutError('');
    setUserMenuOpen(false);
    try {
      await logout();
    } catch {
      setLogoutError('Signed out locally, but the server could not revoke the session.');
    }
    navigate('/');
  };

  if (isAuthRoute) {
    return null;
  }

  return (
    <>
      {showTopApkBanner && (
        <div className="apk-top-banner" role="region" aria-label="Android mobile app download">
          <div className="apk-top-banner-text">
            <strong>Better on Mobile:</strong> Download the Healthy360 Android App (.apk) for live workout recording and full tracking.
          </div>
          <div className="apk-top-banner-actions">
            <a href={APK_DOWNLOAD_URL} download="Healthy360.apk" className="apk-banner-btn">
              Download APK
            </a>
            <button
              type="button"
              className="apk-banner-close"
              onClick={dismissApkBanner}
              aria-label="Dismiss Android app banner"
            >
              ✕
            </button>
          </div>
        </div>
      )}

      <nav className="navbar">
        {/* BRAND LOGO */}
        <Link to={portalPath} className="nav-brand">
          <span className="brand-mark"><Icon name="activity" size={20} /></span>
          <span className="brand-title">Healthy<span>360</span></span>
        </Link>

        {/* DESKTOP STREAMLINED NAV LINKS (STRAVA / RUNKEEPER PATTERN) */}
        {!isOnboardingRoute && (
          <ul className="nav-links">
            {user ? (
              member ? (
                <>
                  <li><NavLink to="/dashboard" className={linkClass}>Today</NavLink></li>
                  <li><NavLink to="/marketplace" className={linkClass}>Explore</NavLink></li>
                  <li><NavLink to="/rewards" className={linkClass}>Rewards</NavLink></li>
                  {user.role === 'admin' && <li><NavLink to="/admin" className={linkClass}>Admin</NavLink></li>}
                </>
              ) : (
                <>
                  <li><NavLink to={portalPath} className={linkClass}>{user.role === 'business' ? 'Business Portal' : 'Admin Portal'}</NavLink></li>
                  {user.role === 'business' && <li><NavLink to="/marketplace" className={linkClass}>Explore</NavLink></li>}
                </>
              )
            ) : (
              <>
                <li><NavLink to="/" end className={linkClass}>Home</NavLink></li>
                <li><NavLink to="/marketplace" className={linkClass}>Explore</NavLink></li>
                <li><NavLink to="/rewards" className={linkClass}>Rewards</NavLink></li>
                <li><NavLink to="/about" className={linkClass}>About</NavLink></li>
              </>
            )}
          </ul>
        )}

        {/* DESKTOP ACTIONS & USER MENU */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginLeft: 'auto', flexShrink: 0 }}>
          {user ? (
            <>
              {/* Record / Check-in button on desktop */}
              {member && !isOnboardingRoute && (
                <Link
                  to="/log"
                  className="submit-btn desktop-only"
                  style={{
                    padding: '0.45rem 1rem',
                    fontSize: '0.88rem',
                    fontWeight: 600,
                    alignItems: 'center',
                    gap: '0.4rem',
                    borderRadius: '8px',
                    textDecoration: 'none',
                    width: 'auto',
                  }}
                >
                  <Icon name="activity" size={16} />
                  <span>{nativeApp ? 'Record' : 'Log Workout'}</span>
                </Link>
              )}

              {/* User Avatar & Dropdown Menu */}
              <div ref={menuRef} style={{ position: 'relative' }}>
                <button
                  type="button"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    background: '#142e54',
                    border: '1px solid #26487a',
                    borderRadius: '999px',
                    padding: '0.25rem 0.6rem 0.25rem 0.25rem',
                    cursor: 'pointer',
                  }}
                  onClick={() => setUserMenuOpen((prev) => !prev)}
                  aria-expanded={userMenuOpen}
                  aria-label="User account menu"
                >
                  <span
                    style={{
                      width: '32px',
                      height: '32px',
                      borderRadius: '50%',
                      background: '#f97316',
                      color: '#ffffff',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      fontWeight: 700,
                      fontSize: '0.88rem',
                      flexShrink: 0,
                    }}
                  >
                    {user.name ? user.name.charAt(0).toUpperCase() : 'U'}
                  </span>
                  <span
                    className="desktop-only"
                    style={{
                      fontSize: '0.85rem',
                      fontWeight: 600,
                      color: '#f8fafc',
                      maxWidth: '120px',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {user.displayName || user.name}
                  </span>
                  <span className={`role-badge role-${user.role} desktop-only`} style={{ fontSize: '0.68rem', padding: '0.1rem 0.4rem' }}>
                    {user.role.toUpperCase()}
                  </span>
                </button>

                {/* Dropdown Menu */}
                {userMenuOpen && (
                  <div
                    style={{
                      position: 'absolute',
                      right: 0,
                      top: '115%',
                      width: '240px',
                      background: '#ffffff',
                      borderRadius: '12px',
                      boxShadow: '0 10px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1)',
                      border: '1px solid #e2e8f0',
                      padding: '0.5rem',
                      zIndex: 100,
                    }}
                  >
                    <div style={{ padding: '0.5rem 0.75rem', borderBottom: '1px solid #f1f5f9', marginBottom: '0.35rem' }}>
                      <div style={{ fontWeight: 700, fontSize: '0.9rem', color: '#0f172a' }}>{user.name}</div>
                      <div style={{ fontSize: '0.75rem', color: '#64748b', overflow: 'hidden', textOverflow: 'ellipsis' }}>{user.email}</div>
                    </div>

                    <Link to="/profile" className="more-row" style={{ padding: '0.45rem 0.65rem', borderRadius: '6px', fontSize: '0.88rem' }}>
                      <Icon name="user" size={16} /> <span>{member ? 'Account, Goals & Plus' : 'Profile'}</span>
                    </Link>

                    {member && (
                      <Link to="/premium" className="more-row" style={{ padding: '0.45rem 0.65rem', borderRadius: '6px', fontSize: '0.88rem' }}>
                        <Icon name="sparkles" size={16} /> <span>Plus Studio</span>
                      </Link>
                    )}

                    <Link to="/more" className="more-row" style={{ padding: '0.45rem 0.65rem', borderRadius: '6px', fontSize: '0.88rem' }}>
                      <Icon name="compass" size={16} /> <span>All Tools & Info</span>
                    </Link>

                    <div style={{ borderTop: '1px solid #f1f5f9', marginTop: '0.35rem', paddingTop: '0.35rem' }}>
                      <button
                        type="button"
                        className="more-row"
                        style={{ width: '100%', background: 'transparent', border: 'none', padding: '0.45rem 0.65rem', borderRadius: '6px', fontSize: '0.88rem', color: '#dc2626', cursor: 'pointer', textAlign: 'left' }}
                        onClick={handleLogout}
                      >
                        <Icon name="logout" size={16} /> <span>Log out</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="btn-outline"
                style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', height: '38px', padding: '0 1rem', fontSize: '0.88rem', lineHeight: 1, textDecoration: 'none', whiteSpace: 'nowrap', flexShrink: 0 }}
              >
                Log In
              </Link>
              {!isOnboardingRoute && (
                <Link
                  to="/onboarding"
                  className="submit-btn"
                  style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', height: '38px', padding: '0 1rem', fontSize: '0.88rem', lineHeight: 1, textDecoration: 'none', whiteSpace: 'nowrap', width: 'auto', flexShrink: 0 }}
                >
                  Build Plan
                </Link>
              )}
            </>
          )}
        </div>
      </nav>

      {logoutError && <div className="alert-error" role="alert">{logoutError}</div>}

      {/* MOBILE 5-TAB BAR (STRAVA / RUNKEEPER ARCHITECTURE) */}
      {showMobileTabs && (
        <nav className="mobile-tabbar" aria-label="Main navigation">
          {user ? (
            mobileTabs.map((tab) => (
              <NavLink
                key={tab.to}
                to={tab.to}
                className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}${tab.center ? ' mobile-tab-center' : ''}`}
                aria-label={tab.label}
              >
                <span className="mobile-tab-icon"><Icon name={tab.icon} size={21} /></span>
                <span>{tab.label}</span>
              </NavLink>
            ))
          ) : (
            <>
              {!nativeApp && (
                <NavLink to="/" end className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}`}>
                  <span className="mobile-tab-icon"><Icon name="home" size={21} /></span>
                  <span>Home</span>
                </NavLink>
              )}
              <NavLink to="/onboarding" className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}`}>
                <span className="mobile-tab-icon"><Icon name="activity" size={21} /></span>
                <span>Build Plan</span>
              </NavLink>
              <NavLink to="/marketplace" className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}`}>
                <span className="mobile-tab-icon"><Icon name="compass" size={21} /></span>
                <span>Explore</span>
              </NavLink>
              <NavLink to="/login" className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}`}>
                <span className="mobile-tab-icon"><Icon name="user" size={21} /></span>
                <span>Log in</span>
              </NavLink>
            </>
          )}
        </nav>
      )}
    </>
  );
}
