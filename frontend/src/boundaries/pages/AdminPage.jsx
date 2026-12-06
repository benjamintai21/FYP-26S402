import { useEffect, useState } from 'react';
import { useApp } from '../../controls/context/AppContext';
import { getAdminUsers, getAdminUserDetail, patchAdminUserStatus, getAdminFeedback, patchAdminFeedbackVisibility, getAdminArticles, submitArticle, patchAdminArticleStatus, getPublicPlans, putAdminPlans, getAdminFairnessAudit, getAdminLogs } from '../api';

const STATUS_STYLE = {
  active: { color: '#16a34a', label: 'Active' },
  suspended: { color: '#d97706', label: 'Suspended' },
  deactivated: { color: '#dc2626', label: 'Deactivated' },
};

export default function AdminPage() {
  const { user } = useApp();
  const [tab, setTab] = useState('users');
  const [users, setUsers] = useState([]);
  const [userPage, setUserPage] = useState(1);
  const [userRoleFilter, setUserRoleFilter] = useState('');
  const [userSearch, setUserSearch] = useState('');
  const [totalUsers, setTotalUsers] = useState(0);
  const [userDetail, setUserDetail] = useState(null);
  const [feedback, setFeedback] = useState([]);
  const [feedbackPage, setFeedbackPage] = useState(1);
  const [totalFeedback, setTotalFeedback] = useState(0);
  const [fairnessAudit, setFairnessAudit] = useState(null);
  const [fairnessDim, setFairnessDim] = useState('age_bracket');
  const [logs, setLogs] = useState([]);
  const [logPage, setLogPage] = useState(1);
  const [logLevelFilter, setLogLevelFilter] = useState('');
  const [logEventFilter, setLogEventFilter] = useState('');
  const [totalLogs, setTotalLogs] = useState(0);
  const [plans, setPlans] = useState([]);
  const [planDrafts, setPlanDrafts] = useState({});
  const [articles, setArticles] = useState([]);
  const [articleForm, setArticleForm] = useState({
    title: '',
    authorName: '',
    authorCredentials: '',
    category: 'recovery_pacing',
    readTimeMinutes: 6,
    summary: '',
    content: '',
    referencesText: '',
    publishImmediately: true,
  });
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const fetchUsers = async () => {
    try {
      const data = await getAdminUsers(userPage, 20, userRoleFilter, userSearch);
      setUsers(data.users);
      setTotalUsers(data.total);
    } catch (err) { setError(err.message); }
  };

  const fetchFeedback = async () => {
    try {
      const data = await getAdminFeedback(feedbackPage, 50);
      setFeedback(data.feedback);
      setTotalFeedback(data.total);
    } catch (err) { setError(err.message); }
  };

  const fetchFairnessAudit = async () => {
    try {
      const data = await getAdminFairnessAudit(fairnessDim);
      setFairnessAudit(data);
      setMessage('Fairness audit completed.');
    } catch (err) { setError(err.message); }
  };

  const fetchLogs = async () => {
    try {
      const data = await getAdminLogs(logPage, 50, logLevelFilter, logEventFilter);
      setLogs(data.logs);
      setTotalLogs(data.total);
    } catch (err) { setError(err.message); }
  };

  const fetchPlans = async () => {
    try {
      const data = await getPublicPlans();
      const loaded = data.plans || [];
      setPlans(loaded);
      const drafts = {};
      loaded.forEach((p) => {
        drafts[p.tierCode] = {
          planName: p.planName || '',
          priceMonthly: String(p.priceMonthly ?? '0'),
          priceAnnual: String(p.priceAnnual ?? p.annualPrice ?? (p.tierCode === 'premium' ? '95' : '0')),
          currency: p.currency || 'SGD',
          benefitsText: Array.isArray(p.benefits) ? p.benefits.join('\n') : '',
          isActive: p.isActive !== false,
        };
      });
      setPlanDrafts(drafts);
    } catch (err) { setError(err.message); }
  };

  const fetchArticles = async () => {
    try {
      const data = await getAdminArticles();
      setArticles(data.articles || []);
    } catch (err) { setError(err.message); }
  };

  useEffect(() => {
    if (tab === 'users') fetchUsers();
    if (tab === 'feedback') fetchFeedback();
    if (tab === 'articles') fetchArticles();
    if (tab === 'plans') fetchPlans();
    if (tab === 'fairness') fetchFairnessAudit();
    if (tab === 'logs') fetchLogs();
  }, [tab, userPage, userRoleFilter, userSearch, feedbackPage, fairnessDim, logPage, logLevelFilter, logEventFilter]);

  const viewUserDetail = async (userId) => {
    try {
      const data = await getAdminUserDetail(userId);
      setUserDetail(data.user);
    } catch (err) { setError(err.message); }
  };

  const setAccountStatus = async (userId, targetStatus) => {
    try {
      setError('');
      const res = await patchAdminUserStatus(userId, targetStatus);
      setMessage(res.message);
      const isActive = targetStatus === 'active';
      setUsers((prev) => prev.map((u) => (u.user_id === userId ? { ...u, is_active: isActive, account_status: targetStatus } : u)));
      if (userDetail && userDetail.user_id === userId) {
        setUserDetail((prev) => ({ ...prev, is_active: isActive, account_status: targetStatus }));
      }
    } catch (err) { setError(err.message); }
  };

  const toggleFeedbackVisibility = async (feedbackId, currentVisibility) => {
    try {
      const res = await patchAdminFeedbackVisibility(feedbackId, !currentVisibility);
      setMessage(res.message);
      setFeedback((prev) => prev.map((f) => (f.id === feedbackId ? { ...f, isPublic: !currentVisibility } : f)));
    } catch (err) { setError(err.message); }
  };

  const updateArticleStatus = async (articleId, status) => {
    try {
      setError('');
      await patchAdminArticleStatus(articleId, status);
      setMessage(`Article ${status}.`);
      fetchArticles();
    } catch (err) { setError(err.message); }
  };

  const handlePublishArticle = async (e) => {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      const references = articleForm.referencesText.split('\n').map((s) => s.trim()).filter(Boolean);
      await submitArticle({
        title: articleForm.title,
        authorName: articleForm.authorName,
        authorCredentials: articleForm.authorCredentials,
        category: articleForm.category,
        readTimeMinutes: Number(articleForm.readTimeMinutes),
        summary: articleForm.summary,
        content: articleForm.content,
        references,
        publishImmediately: articleForm.publishImmediately,
      });
      setMessage('Article saved.');
      setArticleForm({
        title: '',
        authorName: '',
        authorCredentials: '',
        category: 'recovery_pacing',
        readTimeMinutes: 6,
        summary: '',
        content: '',
        referencesText: '',
        publishImmediately: true,
      });
      fetchArticles();
    } catch (err) { setError(err.message); }
  };

  const updatePlan = async (tierCode) => {
    try {
      setError('');
      setMessage('');
      const draft = planDrafts[tierCode];
      if (!draft) return;
      const benefits = draft.benefitsText.split('\n').map((s) => s.trim()).filter(Boolean);
      await putAdminPlans({
        tier_code: tierCode,
        plan_name: draft.planName,
        price_monthly: Number(draft.priceMonthly),
        price_annual: Number(draft.priceAnnual || 0),
        currency: draft.currency,
        benefits,
        is_active: draft.isActive,
      });
      setMessage(`Plan "${tierCode}" updated.`);
      fetchPlans();
    } catch (err) { setError(err.message); }
  };

  return (
    <main className="dashboard-container">
      <header className="page-header"><h1>Admin Governance</h1><p>Welcome, {user.name}. System administration and audit tools.</p></header>
      <div className="form-group" style={{ marginBottom: '1rem' }}>
        <label htmlFor="admin-tab">Section</label>
        <select id="admin-tab" value={tab} onChange={(e) => { setTab(e.target.value); setError(''); setMessage(''); }}>
          <option value="users">User & Content Governance</option>
          <option value="feedback">Feedback Review</option>
          <option value="articles">Expert Articles</option>
          <option value="plans">Subscription Plans</option>
          <option value="fairness">Fairness Audit</option>
          <option value="logs">Audit Logs</option>
        </select>
      </div>
      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && <p role="status" style={{ color: '#16a34a' }}>{message}</p>}

      {tab === 'users' && (
        <div>
          <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
            <div className="form-group" style={{ flex: 2, minWidth: '220px', marginBottom: 0 }}>
              <label htmlFor="user-search">Search users</label>
              <input
                id="user-search"
                type="search"
                placeholder="Search by name, email, or ID..."
                value={userSearch}
                onChange={(e) => { setUserSearch(e.target.value); setUserPage(1); }}
              />
            </div>
            <div className="form-group" style={{ flex: 1, minWidth: '160px', marginBottom: 0 }}>
              <label htmlFor="role-filter">Filter by role</label>
              <select id="role-filter" value={userRoleFilter} onChange={(e) => { setUserRoleFilter(e.target.value); setUserPage(1); }}>
                <option value="">All</option>
                <option value="registered">Registered</option>
                <option value="premium">Premium</option>
                <option value="business">Business</option>
                <option value="admin">Admin</option>
              </select>
            </div>
          </div>
          <table className="admin-table">
            <thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {users.map((u) => {
                const acctStatus = u.account_status || (u.is_active !== false ? 'active' : 'suspended');
                const styleInfo = STATUS_STYLE[acctStatus] || STATUS_STYLE.active;
                return (
                  <tr key={u.user_id || u.id}>
                    <td>{u.id || (u.user_id ? u.user_id.slice(0, 8) : '-')}</td><td>{u.name}</td><td>{u.email}</td>
                    <td><span className={`role-badge role-${u.role}`}>{u.role}</span></td>
                    <td>
                      <span style={{ color: styleInfo.color, fontWeight: 600 }}>
                        {styleInfo.label}
                      </span>
                    </td>
                    <td style={{ display: 'flex', gap: '0.4rem', alignItems: 'center', flexWrap: 'wrap' }}>
                      <button className="btn-outline" style={{ padding: '0.25rem 0.5rem' }} onClick={() => viewUserDetail(u.user_id || u.id)}>View</button>
                      {u.role !== 'admin' && (
                        <>
                          {acctStatus !== 'active' && (
                            <button
                              className="btn-outline"
                              style={{ padding: '0.25rem 0.5rem', borderColor: '#16a34a', color: '#16a34a' }}
                              onClick={() => setAccountStatus(u.user_id || u.id, 'active')}
                            >
                              Activate
                            </button>
                          )}
                          {acctStatus !== 'suspended' && (
                            <button
                              className="btn-outline"
                              style={{ padding: '0.25rem 0.5rem', borderColor: '#d97706', color: '#d97706' }}
                              onClick={() => setAccountStatus(u.user_id || u.id, 'suspended')}
                            >
                              Suspend
                            </button>
                          )}
                          {acctStatus !== 'deactivated' && (
                            <button
                              className="btn-outline"
                              style={{ padding: '0.25rem 0.5rem', borderColor: '#dc2626', color: '#dc2626' }}
                              onClick={() => setAccountStatus(u.user_id || u.id, 'deactivated')}
                            >
                              Deactivate
                            </button>
                          )}
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {totalUsers > 20 && (
            <div className="pagination">
              <button className="btn-outline" onClick={() => setUserPage(p => Math.max(1, p - 1))} disabled={userPage === 1}>Previous</button>
              <span>Page {userPage} of {Math.ceil(totalUsers / 20)}</span>
              <button className="btn-outline" onClick={() => setUserPage(p => p + 1)} disabled={userPage >= Math.ceil(totalUsers / 20)}>Next</button>
            </div>
          )}
        </div>
      )}

      {tab === 'feedback' && (
        <div>
          <table className="admin-table">
            <thead><tr><th>ID</th><th>User</th><th>Clarity</th><th>Trust</th><th>Comment</th><th>Public Visibility</th><th>Actions</th></tr></thead>
            <tbody>
              {feedback.map((f) => <tr key={f.id}>
                <td>{f.id}</td><td>{f.user.name} ({f.user.email})</td>
                <td>{f.clarity}</td><td>{f.trust}</td>
                <td style={{ maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.comment || ''}</td>
                <td>
                  <span style={{ color: f.isPublic ? '#16a34a' : '#6b7280', fontWeight: 600 }}>
                    {f.isPublic ? 'Public' : 'Hidden'}
                  </span>
                </td>
                <td>
                  <button
                    className="btn-outline"
                    style={{ padding: '0.25rem 0.5rem' }}
                    onClick={() => toggleFeedbackVisibility(f.id, f.isPublic)}
                  >
                    {f.isPublic ? 'Hide' : 'Feature Publicly'}
                  </button>
                </td>
              </tr>)}
            </tbody>
          </table>
          {totalFeedback > 50 && (
            <div className="pagination">
              <button className="btn-outline" onClick={() => setFeedbackPage(p => Math.max(1, p - 1))} disabled={feedbackPage === 1}>Previous</button>
              <span>Page {feedbackPage} of {Math.ceil(totalFeedback / 50)}</span>
              <button className="btn-outline" onClick={() => setFeedbackPage(p => p + 1)} disabled={feedbackPage >= Math.ceil(totalFeedback / 50)}>Next</button>
            </div>
          )}
        </div>
      )}

      {tab === 'articles' && (
        <div className="content-grid">
          <section className="card">
            <h2>Publish Professional Article</h2>
            <form onSubmit={handlePublishArticle}>
              <div className="form-group">
                <label htmlFor="art-title">Title</label>
                <input id="art-title" required maxLength={200} value={articleForm.title} onChange={(e) => setArticleForm({ ...articleForm, title: e.target.value })} placeholder="e.g. HRV-Guided Training Loads" />
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <div className="form-group" style={{ flex: 1, minWidth: '160px' }}>
                  <label htmlFor="art-author">Author Name & Title</label>
                  <input id="art-author" required maxLength={120} value={articleForm.authorName} onChange={(e) => setArticleForm({ ...articleForm, authorName: e.target.value })} placeholder="Dr. Marcus Tan, DPT" />
                </div>
                <div className="form-group" style={{ flex: 1, minWidth: '180px' }}>
                  <label htmlFor="art-creds">Credentials</label>
                  <input id="art-creds" maxLength={200} value={articleForm.authorCredentials} onChange={(e) => setArticleForm({ ...articleForm, authorCredentials: e.target.value })} placeholder="Registered Sports Physiotherapist" />
                </div>
              </div>
              <div style={{ display: 'flex', gap: '0.75rem' }}>
                <div className="form-group" style={{ flex: 2 }}>
                  <label htmlFor="art-cat">Category</label>
                  <select id="art-cat" value={articleForm.category} onChange={(e) => setArticleForm({ ...articleForm, category: e.target.value })}>
                    <option value="sleep_science">Sleep Science</option>
                    <option value="recovery_pacing">Recovery Pacing</option>
                    <option value="nutrition_habits">Nutrition Habits</option>
                    <option value="cardio_training">Cardio Training</option>
                  </select>
                </div>
                <div className="form-group" style={{ flex: 1 }}>
                  <label htmlFor="art-time">Read Time (min)</label>
                  <input id="art-time" type="number" min="1" max="60" value={articleForm.readTimeMinutes} onChange={(e) => setArticleForm({ ...articleForm, readTimeMinutes: e.target.value })} />
                </div>
              </div>
              <div className="form-group">
                <label htmlFor="art-summary">Summary</label>
                <input id="art-summary" required maxLength={500} value={articleForm.summary} onChange={(e) => setArticleForm({ ...articleForm, summary: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="art-body">Full Article Body</label>
                <textarea id="art-body" required rows={5} value={articleForm.content} onChange={(e) => setArticleForm({ ...articleForm, content: e.target.value })} />
              </div>
              <div className="form-group">
                <label htmlFor="art-refs">Scientific References (one per line)</label>
                <textarea id="art-refs" rows={3} value={articleForm.referencesText} onChange={(e) => setArticleForm({ ...articleForm, referencesText: e.target.value })} placeholder="Author (Year). Study Title. Journal." />
              </div>
              <div className="form-group" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <input id="art-pub" type="checkbox" style={{ width: 'auto' }} checked={articleForm.publishImmediately} onChange={(e) => setArticleForm({ ...articleForm, publishImmediately: e.target.checked })} />
                <label htmlFor="art-pub" style={{ margin: 0 }}>Approve & Publish Immediately</label>
              </div>
              <button type="submit" className="submit-btn">Submit Article</button>
            </form>
          </section>

          <section className="card">
            <h2>Editorial Review Queue ({articles.length})</h2>
            {articles.length === 0 ? (
              <p className="sub-text">No articles submitted yet.</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
                {articles.map((art) => (
                  <div key={art.id} style={{ border: '1px solid #e2e8f0', borderRadius: '10px', padding: '0.85rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <strong style={{ fontSize: '0.98rem' }}>{art.title}</strong>
                      <span style={{
                        fontSize: '0.72rem',
                        fontWeight: 700,
                        textTransform: 'uppercase',
                        padding: '0.15rem 0.55rem',
                        borderRadius: '999px',
                        background: art.status === 'approved' ? '#ecfdf5' : art.status === 'rejected' ? '#fef2f2' : '#fef3c7',
                        color: art.status === 'approved' ? '#065f46' : art.status === 'rejected' ? '#b91c1c' : '#92400e',
                      }}>
                        {art.status}
                      </span>
                    </div>
                    <div style={{ fontSize: '0.8rem', color: '#475569', margin: '0.25rem 0' }}>
                      By {art.authorName} · {art.authorCredentials} · {art.readTimeMinutes} min
                    </div>
                    <p className="sub-text" style={{ fontSize: '0.82rem', margin: '0.25rem 0 0.6rem 0' }}>{art.summary}</p>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      {art.status !== 'approved' && (
                        <button type="button" className="btn-outline btn-sm" style={{ borderColor: '#16a34a', color: '#16a34a' }} onClick={() => updateArticleStatus(art.id, 'approved')}>
                          Approve
                        </button>
                      )}
                      {art.status !== 'rejected' && (
                        <button type="button" className="btn-outline btn-sm" style={{ borderColor: '#dc2626', color: '#dc2626' }} onClick={() => updateArticleStatus(art.id, 'rejected')}>
                          Reject
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === 'plans' && (
        <div className="content-grid">
          {plans.length === 0 && <p className="sub-text">No subscription plans found.</p>}
          {plans.map((p) => {
            const draft = planDrafts[p.tierCode] || {};
            const updateDraft = (field, value) => {
              setPlanDrafts((prev) => ({
                ...prev,
                [p.tierCode]: { ...prev[p.tierCode], [field]: value },
              }));
            };
            return (
              <section className="card" key={p.tierCode}>
                <h2 style={{ marginBottom: '0.75rem' }}>Plan: {p.tierCode.toUpperCase()}</h2>
                <div className="form-group">
                  <label htmlFor={`plan-name-${p.tierCode}`}>Plan Name</label>
                  <input
                    id={`plan-name-${p.tierCode}`}
                    value={draft.planName || ''}
                    onChange={(e) => updateDraft('planName', e.target.value)}
                  />
                </div>
                <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <div className="form-group" style={{ flex: 2, minWidth: '140px' }}>
                    <label htmlFor={`plan-price-${p.tierCode}`}>Monthly Price</label>
                    <input
                      id={`plan-price-${p.tierCode}`}
                      type="number"
                      min="0"
                      step="0.01"
                      value={draft.priceMonthly ?? '0'}
                      onChange={(e) => updateDraft('priceMonthly', e.target.value)}
                    />
                  </div>
                  <div className="form-group" style={{ flex: 2, minWidth: '140px' }}>
                    <label htmlFor={`plan-annual-${p.tierCode}`}>Yearly (Annual) Price</label>
                    <input
                      id={`plan-annual-${p.tierCode}`}
                      type="number"
                      min="0"
                      step="0.01"
                      value={draft.priceAnnual ?? '0'}
                      onChange={(e) => updateDraft('priceAnnual', e.target.value)}
                    />
                  </div>
                  <div className="form-group" style={{ flex: 1, minWidth: '90px' }}>
                    <label htmlFor={`plan-curr-${p.tierCode}`}>Currency</label>
                    <input
                      id={`plan-curr-${p.tierCode}`}
                      maxLength={3}
                      value={draft.currency || 'SGD'}
                      onChange={(e) => updateDraft('currency', e.target.value.toUpperCase())}
                    />
                  </div>
                </div>
                {Number(draft.priceMonthly) > 0 && Number(draft.priceAnnual) > 0 && (
                  <p className="sub-text" style={{ fontSize: '0.8rem', margin: '-0.35rem 0 0.85rem 0' }}>
                    Effective yearly rate: {draft.currency || 'SGD'} {(Number(draft.priceAnnual) / 12).toFixed(2)}/mo
                    {Number(draft.priceAnnual) < Number(draft.priceMonthly) * 12 &&
                      ` (Save ${Math.round((1 - Number(draft.priceAnnual) / (Number(draft.priceMonthly) * 12)) * 100)}% vs 12 months)`}
                  </p>
                )}
                <div className="form-group">
                  <label htmlFor={`plan-benefits-${p.tierCode}`}>Benefits (one per line)</label>
                  <textarea
                    id={`plan-benefits-${p.tierCode}`}
                    rows={4}
                    value={draft.benefitsText || ''}
                    onChange={(e) => updateDraft('benefitsText', e.target.value)}
                  />
                </div>
                <div className="form-group" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <input
                    id={`plan-active-${p.tierCode}`}
                    type="checkbox"
                    style={{ width: 'auto' }}
                    checked={Boolean(draft.isActive)}
                    onChange={(e) => updateDraft('isActive', e.target.checked)}
                  />
                  <label htmlFor={`plan-active-${p.tierCode}`} style={{ margin: 0 }}>Plan Active</label>
                </div>
                <button type="button" className="submit-btn" onClick={() => updatePlan(p.tierCode)}>
                  Save {p.tierCode} Plan
                </button>
              </section>
            );
          })}
        </div>
      )}

      {tab === 'fairness' && (
        <div>
          <div className="form-group">
            <label htmlFor="fairness-dim">Subgroup dimension</label>
            <select id="fairness-dim" value={fairnessDim} onChange={(e) => { setFairnessDim(e.target.value); setError(''); setMessage(''); }}>
              <option value="age_bracket">Age Bracket</option>
              <option value="activity_tier">Activity Tier</option>
            </select>
            <button className="submit-btn" onClick={fetchFairnessAudit}>Run Fairness Audit</button>
          </div>
          {fairnessAudit && (
            <div className="card" style={{ marginTop: '1rem' }}>
              <h3>Fairness Audit Results</h3>
              <p className="sub-text">Dimension: {fairnessAudit.dimension} · Sample size: {fairnessAudit.sampleSize}</p>
              <div className="form-group">
                <strong>Demographic Parity Difference:</strong> {fairnessAudit.demographicParityDifference.toFixed(4)}
              </div>
              <div className="form-group">
                <strong>Disparate Impact Ratio:</strong> {fairnessAudit.disparateImpactRatio.toFixed(4)}
              </div>
              <h4>Subgroup Metrics</h4>
              <table className="admin-table">
                <thead><tr><th>Subgroup</th><th>Count</th><th>Accuracy</th><th>Positive Rate</th></tr></thead>
                <tbody>
                  {Object.entries(fairnessAudit.subgroupMetrics).map(([key, val]) => <tr key={key}>
                    <td>{key}</td><td>{val.count}</td><td>{val.accuracy.toFixed(4)}</td><td>{val.positive_rate.toFixed(4)}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'logs' && (
        <div>
          <div className="form-group" style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: '150px' }}>
              <label htmlFor="log-level">Level</label>
              <select id="log-level" value={logLevelFilter} onChange={(e) => { setLogLevelFilter(e.target.value); setLogPage(1); }}>
                <option value="">All</option>
                <option value="INFO">INFO</option>
                <option value="WARN">WARN</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>
            <div style={{ flex: 1, minWidth: '150px' }}>
              <label htmlFor="log-event">Event</label>
              <select id="log-event" value={logEventFilter} onChange={(e) => { setLogEventFilter(e.target.value); setLogPage(1); }}>
                <option value="">All</option>
                <option value="inference">Inference</option>
                <option value="imputation">Imputation</option>
                <option value="api_error">API Error</option>
                <option value="auth_event">Auth Event</option>
                <option value="admin_action">Admin Action</option>
              </select>
            </div>
          </div>
          <table className="admin-table">
            <thead><tr><th>ID</th><th>Actor</th><th>Level</th><th>Event</th><th>Endpoint</th><th>Latency (ms)</th><th>Message</th><th>Created</th></tr></thead>
            <tbody>
              {logs.map((log) => <tr key={log.id}>
                <td>{log.id}</td><td>{log.actor || 'system'}</td>
                <td><span className={`log-level log-${log.level.toLowerCase()}`}>{log.level}</span></td>
                <td>{log.event}</td><td>{log.endpoint || '-'}</td>
                <td>{log.latencyMs || '-'}</td>
                <td style={{ maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{log.message || ''}</td>
                <td>{new Date(log.createdAt).toLocaleString()}</td>
              </tr>)}
            </tbody>
          </table>
          {totalLogs > 50 && (
            <div className="pagination">
              <button className="btn-outline" onClick={() => setLogPage(p => Math.max(1, p - 1))} disabled={logPage === 1}>Previous</button>
              <span>Page {logPage} of {Math.ceil(totalLogs / 50)}</span>
              <button className="btn-outline" onClick={() => setLogPage(p => p + 1)} disabled={logPage >= Math.ceil(totalLogs / 50)}>Next</button>
            </div>
          )}
        </div>
      )}

      {userDetail && (
        <div className="modal-overlay" onClick={() => setUserDetail(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>User Detail: {userDetail.name} ({userDetail.id})</h2>
            <button className="btn-outline" onClick={() => setUserDetail(null)}>Close</button>
            <div className="content-grid">
              <div className="card">
                <h3>Account</h3>
                <p><strong>Email:</strong> {userDetail.email}</p>
                <p><strong>Role:</strong> {userDetail.role}</p>
                <p>
                  <strong>Status:</strong>{' '}
                  {(() => {
                    const detailStatus = userDetail.account_status || (userDetail.is_active !== false ? 'active' : 'suspended');
                    const info = STATUS_STYLE[detailStatus] || STATUS_STYLE.active;
                    return (
                      <span style={{ color: info.color, fontWeight: 600 }}>
                        {info.label}
                      </span>
                    );
                  })()}
                </p>
                {userDetail.role !== 'admin' && (() => {
                  const detailStatus = userDetail.account_status || (userDetail.is_active !== false ? 'active' : 'suspended');
                  return (
                    <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                      {detailStatus !== 'active' && (
                        <button
                          className="btn-outline"
                          style={{ borderColor: '#16a34a', color: '#16a34a' }}
                          onClick={() => setAccountStatus(userDetail.user_id, 'active')}
                        >
                          Activate Account
                        </button>
                      )}
                      {detailStatus !== 'suspended' && (
                        <button
                          className="btn-outline"
                          style={{ borderColor: '#d97706', color: '#d97706' }}
                          onClick={() => setAccountStatus(userDetail.user_id, 'suspended')}
                        >
                          Suspend Account
                        </button>
                      )}
                      {detailStatus !== 'deactivated' && (
                        <button
                          className="btn-outline"
                          style={{ borderColor: '#dc2626', color: '#dc2626' }}
                          onClick={() => setAccountStatus(userDetail.user_id, 'deactivated')}
                        >
                          Deactivate Account
                        </button>
                      )}
                    </div>
                  );
                })()}
                {userDetail.created_at && <p><strong>Created:</strong> {new Date(userDetail.created_at).toLocaleString()}</p>}
                <p><strong>PDPA Consent:</strong> {userDetail.pdpa_consent_at ? new Date(userDetail.pdpa_consent_at).toLocaleString() : 'Granted upon registration'}</p>
              </div>
              {userDetail.profile && (
                <div className="card">
                  <h3>Profile</h3>
                  <p><strong>Age Bracket:</strong> {userDetail.profile.age_bracket}</p>
                  <p><strong>Activity Tier:</strong> {userDetail.profile.activity_tier}</p>
                  <p><strong>Fitness Level:</strong> {userDetail.profile.fitness_level}</p>
                  <p><strong>Sleep Baseline:</strong> {userDetail.profile.sleep_baseline} hrs</p>
                  <p><strong>Steps Baseline:</strong> {userDetail.profile.steps_baseline}</p>
                  <p><strong>Updated:</strong> {userDetail.profile.updated_at ? new Date(userDetail.profile.updated_at).toLocaleString() : 'N/A'}</p>
                </div>
              )}
              {userDetail.subscriptions && userDetail.subscriptions.length > 0 && (
                <div className="card">
                  <h3>Subscriptions</h3>
                  {userDetail.subscriptions.map((s) => <div key={s.plan} className="form-group">
                    <strong>{s.plan}</strong>
                    <span>{s.status} · Started: {new Date(s.startDate).toLocaleDateString()}</span>
                    {s.renewalDate && <span>Renews: {new Date(s.renewalDate).toLocaleDateString()}</span>}
                    {s.cancelledAt && <span className="alert-error">Cancelled: {new Date(s.cancelledAt).toLocaleDateString()}</span>}
                  </div>)}
                </div>
              )}
              {userDetail.recentFeedback && userDetail.recentFeedback.length > 0 && (
                <div className="card">
                  <h3>Recent Feedback</h3>
                  {userDetail.recentFeedback.map((f) => <div key={f.id} className="form-group">
                    <strong>Clarity: {f.clarity} · Trust: {f.trust}</strong>
                    <p>{f.comment || 'No comment'}</p>
                    <small>{f.isPublic ? 'Public' : 'Private'} · {new Date(f.createdAt).toLocaleString()}</small>
                  </div>)}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </main>
  );
}