import { isNativeApp } from '../controls/platform';

const getConfiguredMobileBase = () => (
  (import.meta.env.VITE_API_BASE).replace(/\/+$/, '')
);

const getApiCandidates = () => {
  if (typeof window === 'undefined') return ['http://localhost:5000/api'];
  const isCapacitor = isNativeApp();
  if (isCapacitor && /Android/i.test(navigator.userAgent)) {
    // Priority: USB adb reverse (localhost) -> configured Wi-Fi IP (.env.local VITE_API_BASE) -> Emulator (10.0.2.2)
    return Array.from(new Set([
      'http://localhost:5000/api',
      getConfiguredMobileBase(),
      'http://10.0.2.2:5000/api',
    ]));
  }
  if (window.location.hostname === '10.0.2.2') {
    return ['http://10.0.2.2:5000/api'];
  }
  if (window.location.hostname && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1' && !isCapacitor) {
    return [`http://${window.location.hostname}:5000/api`];
  }
  return ['http://localhost:5000/api'];
};

const API_CANDIDATES = getApiCandidates();
let activeApiBase = API_CANDIDATES[0];
export const API_BASE = activeApiBase;
export const APK_DOWNLOAD_URL = `${API_BASE}/download/apk`;

const fetchWithFallback = async (path, options) => {
  const ordered = [activeApiBase, ...API_CANDIDATES.filter((base) => base !== activeApiBase)];
  let lastErr;
  for (const base of ordered) {
    try {
      const res = await fetch(`${base}${path}`, options);
      activeApiBase = base;
      return res;
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr;
};

const getToken = () => localStorage.getItem('h360_token');

const apiCall = async (url, options = {}) => {
  const token = getToken();
  const headers = {
    'X-App-Platform': isNativeApp() ? 'mobile' : 'web',
    ...options.headers,
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  if (!options.responseType) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetchWithFallback(url, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `HTTP ${res.status}`);
  }
  if (options.responseType === 'blob') {
    return res.blob();
  }
  return res.json();
};

export async function registerUser(email, password, name, role, consent) {
  const data = await apiCall('/register', {
    method: 'POST',
    body: JSON.stringify({ email, password, name, role, consent }),
  });
  if (data.token) localStorage.setItem('h360_token', data.token);
  return data;
}

export async function loginUser(email, password, profile) {
  const data = await apiCall('/login', {
    method: 'POST',
    body: JSON.stringify({ email, password, profile }),
  });
  if (data.token) localStorage.setItem('h360_token', data.token);
  return data;
}

export async function loginAdmin(email, password) {
  const data = await apiCall('/admin/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
  if (data.token) localStorage.setItem('h360_token', data.token);
  return data;
}

export async function logoutUser() {
  try {
    await apiCall('/logout', { method: 'POST' });
  } finally {
    localStorage.removeItem('h360_token');
  }
}

export async function getMe() {
  return apiCall('/me', { method: 'GET' });
}

export async function saveOnboarding(profile) {
  return apiCall('/onboarding', { method: 'POST', body: JSON.stringify(profile) });
}

export async function assessOnboarding(payload) {
  return apiCall('/onboarding/assess', { method: 'POST', body: JSON.stringify(payload) });
}

export async function changePassword(currentPassword, newPassword) {
  const result = await apiCall('/change-password', {
    method: 'POST', body: JSON.stringify({ currentPassword, newPassword }),
  });
  localStorage.setItem('h360_token', result.token);
  return result;
}

export async function syncSampleWearable() {
  return apiCall('/wearable/sync', { method: 'POST' });
}

export async function importLogs(logs) {
  return apiCall('/import-logs', {
    method: 'POST',
    body: JSON.stringify({ logs }),
  });
}

export async function importLogsCsv(csvText) {
  const token = getToken();
  const res = await fetchWithFallback('/import-logs', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'text/csv',
      'X-App-Platform': isNativeApp() ? 'mobile' : 'web',
    },
    body: csvText,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function requestSimulatedReset(email) {
  return apiCall('/dev/password-reset', { method: 'POST', body: JSON.stringify({ email }) });
}

export async function confirmSimulatedReset(email, token, password) {
  return apiCall('/dev/password-reset/confirm', {
    method: 'POST', body: JSON.stringify({ email, token, password }),
  });
}

export async function requestPasswordReset(email) {
  return apiCall('/password-reset', { method: 'POST', body: JSON.stringify({ email }) });
}

export async function confirmPasswordReset(email, token, password) {
  return apiCall('/password-reset/confirm', {
    method: 'POST', body: JSON.stringify({ email, token, password }),
  });
}

export const getPreferences = () => apiCall('/preferences', { method: 'GET' });
export const savePreferences = (preferences) => apiCall('/preferences', {
  method: 'PUT', body: JSON.stringify(preferences),
});
export const getProfile = () => apiCall('/profile', { method: 'GET' });
export const updateProfile = (profile) => apiCall('/profile', {
  method: 'PUT', body: JSON.stringify(profile),
});
export const getGoals = () => apiCall('/goals', { method: 'GET' });
export const saveGoal = (goal, id) => apiCall(id ? `/goals/${id}` : '/goals', {
  method: id ? 'PUT' : 'POST', body: JSON.stringify(goal),
});
export const deleteGoal = (id) => apiCall(`/goals/${id}`, { method: 'DELETE' });
export const getBusinessItems = (resource) => apiCall(`/business/${resource}`, { method: 'GET' });
export const saveBusinessItem = (resource, item, id) => apiCall(id ? `/business/${resource}/${id}` : `/business/${resource}`, {
  method: id ? 'PUT' : 'POST', body: JSON.stringify(item),
});
export const deleteBusinessItem = (resource, id) => apiCall(`/business/${resource}/${id}`, { method: 'DELETE' });
export const getMarketplace = () => apiCall('/marketplace', { method: 'GET' });
export const reserveOffering = (resource, id) => apiCall(`/marketplace/${resource}/${id}/reserve`, { method: 'POST' });
export const cancelOfferingReservation = (resource, id) => apiCall(`/marketplace/${resource}/${id}/cancel`, { method: 'POST' });
export const getEventNotifications = () => apiCall('/event-notifications', { method: 'GET' });
export const getPublicFeedback = () => apiCall('/feedback/public', { method: 'GET' });
export const submitFeedback = (feedback) => apiCall('/feedback', { method: 'POST', body: JSON.stringify(feedback) });
export const getSubscription = () => apiCall('/subscription', { method: 'GET' });
export const getPublicPlans = () => apiCall('/plans/public', { method: 'GET' });
export const updateSubscription = (action, billingCycle = 'monthly') => apiCall('/subscription', { method: 'POST', body: JSON.stringify({ action, billing_cycle: billingCycle }) });
export const getPremiumPlans = () => apiCall('/premium/plans', { method: 'GET' });
export const generatePremiumPlan = (type, options = {}) => apiCall('/premium/plans', { method: 'POST', body: JSON.stringify({ type, ...options }) });
export const deletePremiumPlan = (planId) => apiCall(`/premium/plans/${planId}`, { method: 'DELETE' });
export const getPremiumArticles = () => apiCall('/articles', { method: 'GET' });
export const getGoalInsights = () => apiCall('/premium/goal-insights', { method: 'GET' });
export const getProducts = () => apiCall('/products', { method: 'GET' });
export const purchaseProduct = (productId, options = {}) => apiCall(`/products/${productId}/purchase`, { method: 'POST', body: JSON.stringify(options) });
export const redeemProductWithPoints = (productId) => apiCall(`/products/${productId}/redeem`, { method: 'POST' });
export const getPoints = () => apiCall('/points', { method: 'GET' });
export const getPurchases = () => apiCall('/purchases', { method: 'GET' });
export const getChallenges = () => apiCall('/challenges', { method: 'GET' });
export const getBusinessChallenges = () => apiCall('/business/challenges', { method: 'GET' });
export const createChallenge = (challenge) => apiCall('/business/challenges', { method: 'POST', body: JSON.stringify(challenge) });
export const getLeaderboard = (id) => apiCall(`/challenges/${id}/leaderboard`, { method: 'GET' });
export const joinChallenge = (id) => apiCall(`/challenges/${id}/participation`, { method: 'POST', body: JSON.stringify({ consent: true }) });
export const leaveChallenge = (id) => apiCall(`/challenges/${id}/participation`, { method: 'DELETE' });
export const getCohorts = () => apiCall('/cohorts', { method: 'GET' });
export const enableCohort = () => apiCall('/business/cohort', { method: 'POST' });
export const getBusinessCohort = () => apiCall('/business/cohort', { method: 'GET' });
export const getBusinessAnalytics = () => apiCall('/business/analytics', { method: 'GET' });
export const exportBusinessAnalyticsCsv = () => apiCall('/business/analytics/export/csv', { method: 'GET', responseType: 'blob' });
export const exportBusinessAnalyticsPdf = () => apiCall('/business/analytics/export/pdf', { method: 'GET', responseType: 'blob' });
export const joinCohort = (id) => apiCall(`/cohorts/${id}/participation`, { method: 'POST', body: JSON.stringify({ consent: true }) });
export const leaveCohort = (id) => apiCall(`/cohorts/${id}/participation`, { method: 'DELETE' });
export const getActivities = () => apiCall('/activities', { method: 'GET' });
export const saveActivity = (activity) => apiCall('/activities', { method: 'POST', body: JSON.stringify(activity) });
export const deleteActivity = (id) => apiCall(`/activities/${id}`, { method: 'DELETE' });
export const getMetabolicSummary = () => apiCall('/metabolic/summary', { method: 'GET' });
export const solveWorkoutTarget = (payload) => apiCall('/metabolic/solve-target', { method: 'POST', body: JSON.stringify(payload) });
export const getBusinessEventRegistrations = (eventId) => apiCall(`/business/events/${eventId}/registrations`, { method: 'GET' });
export const getBusinessOverview = () => apiCall('/business/overview', { method: 'GET' });
export const getBusinessProducts = () => apiCall('/business/products', { method: 'GET' });
export const createBusinessProduct = (data) => apiCall('/business/products', { method: 'POST', body: JSON.stringify(data) });
export const updateBusinessProduct = (id, data) => apiCall(`/business/products/${id}`, { method: 'PUT', body: JSON.stringify(data) });
export const deleteBusinessProduct = (id) => apiCall(`/business/products/${id}`, { method: 'DELETE' });

export const getAdminUsers = (page = 1, perPage = 20, role, q = '') => {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (role) params.set('role', role);
  if (q && q.trim()) params.set('q', q.trim());
  return apiCall(`/admin/users?${params.toString()}`, { method: 'GET' });
};
export const getAdminUserDetail = (userId) => apiCall(`/admin/users/${userId}`, { method: 'GET' });
export const patchAdminUserStatus = (userId, statusOrActive) => {
  const body = typeof statusOrActive === 'string'
    ? { status: statusOrActive }
    : { is_active: statusOrActive };
  return apiCall(`/admin/users/${userId}/status`, { method: 'PATCH', body: JSON.stringify(body) });
};
export const getAdminFeedback = (page = 1, perPage = 50) => apiCall(`/admin/feedback?page=${page}&per_page=${perPage}`, { method: 'GET' });
export const patchAdminFeedbackVisibility = (feedbackId, isPublic) => apiCall(`/admin/feedback/${feedbackId}/visibility`, { method: 'PATCH', body: JSON.stringify({ isPublic }) });
export const getAdminArticles = () => apiCall('/admin/articles', { method: 'GET' });
export const submitArticle = (data) => apiCall('/articles/submit', { method: 'POST', body: JSON.stringify(data) });
export const patchAdminArticleStatus = (articleId, status) => apiCall(`/admin/articles/${articleId}/status`, { method: 'PATCH', body: JSON.stringify({ status }) });
export const putAdminPlans = (data) => apiCall('/admin/plans', { method: 'PUT', body: JSON.stringify(data) });
export const getAdminFairnessAudit = (dimension = 'age_bracket') => apiCall(`/admin/fairness-audit?dimension=${dimension}`, { method: 'GET' });
export const getAdminFairnessHistory = () => apiCall('/admin/fairness-audit/history', { method: 'GET' });
export const getAdminPdpaAudit = () => apiCall('/admin/pdpa-audit', { method: 'GET' });
export const getPrivacyClassification = () => apiCall('/privacy/classification', { method: 'GET' });
export const getAdminLogs = (page = 1, perPage = 50, level, event) => {
  const params = new URLSearchParams({ page: String(page), per_page: String(perPage) });
  if (level) params.set('level', level);
  if (event) params.set('event', event);
  return apiCall(`/admin/logs?${params.toString()}`, { method: 'GET' });
};

export async function logMetrics(metrics) {
  return apiCall('/log-metrics', {
    method: 'POST',
    body: JSON.stringify(metrics),
  });
}

export async function getTrends() {
  return apiCall('/trends', { method: 'GET' });
}

export async function getLatestRecommendation() {
  return apiCall('/recommendations/latest', { method: 'GET' });
}

export async function fetchRecommendation(metrics) {
  return apiCall('/recommendation', {
    method: 'POST',
    body: JSON.stringify(metrics),
  });
}

export async function fetchWhatIf(metrics) {
  return apiCall('/whatif', {
    method: 'POST',
    body: JSON.stringify(metrics),
  });
}