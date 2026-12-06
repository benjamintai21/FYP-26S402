const MOBILE_ACCOUNT_HISTORY_KEY = 'h360_mobile_has_account';

/**
 * Returns true when running inside a native Capacitor mobile wrapper
 * (Android/iOS) rather than a standard desktop or mobile web browser.
 */
export function isNativeApp() {
  if (typeof window === 'undefined') return false;
  return (
    window.location.protocol === 'capacitor:' ||
    Boolean(window.Capacitor?.isNativePlatform?.())
  );
}

/**
 * Tracks whether this mobile app installation has previously signed in or
 * registered an account so returning users land on /login instead of /onboarding.
 */
export function hasMobileAccountHistory() {
  if (typeof window === 'undefined') return false;
  try {
    return localStorage.getItem(MOBILE_ACCOUNT_HISTORY_KEY) === '1';
  } catch {
    return false;
  }
}

export function markMobileAccountHistory() {
  if (typeof window === 'undefined') return;
  try {
    localStorage.setItem(MOBILE_ACCOUNT_HISTORY_KEY, '1');
  } catch {
    // ignore storage quota errors
  }
}
