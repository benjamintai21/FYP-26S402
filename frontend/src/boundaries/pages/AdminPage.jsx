/* eslint-disable react-hooks/set-state-in-effect, react-hooks/exhaustive-deps */
import { useEffect, useState } from 'react';
import { useApp } from '../../controls/context/AppContext';
import { getAdminUsers, getAdminUserDetail, patchAdminUserStatus, getAdminFeedback, patchAdminFeedbackVisibility, getAdminArticles, submitArticle, patchAdminArticleStatus, getPublicPlans, putAdminPlans, getAdminFairnessAudit, getAdminFairnessHistory, getAdminLogs, getAdminPdpaAudit } from '../api';
import Icon from '../components/Icon';
import PdpaDataSplitInspector from '../components/PdpaDataSplitInspector';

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
  const [fairnessHistory, setFairnessHistory] = useState([]);
  const [fairnessDim, setFairnessDim] = useState('age_bracket');
  const [fairnessLoading, setFairnessLoading] = useState(false);
  const [logs, setLogs] = useState([]);
  const [pdpaAudit, setPdpaAudit] = useState(null);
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

  const fetchFairnessHistory = async () => {
    try {
      const data = await getAdminFairnessHistory();
      setFairnessHistory(data.audits || []);
    } catch { /* non-blocking */ }
  };

  const fetchFairnessAudit = async () => {
    setError('');
    setMessage('');
    setFairnessLoading(true);
    try {
      const data = await getAdminFairnessAudit(fairnessDim);
      setFairnessAudit(data);
      setMessage(`Fairlearn audit completed (${data.parityStatus === 'PASS' ? 'Parity threshold passed' : 'Review recommended'}).`);
      fetchFairnessHistory();
    } catch (err) { setError(err.message); }
    finally { setFairnessLoading(false); }
  };

  const fetchLogs = async () => {
    try {
      const data = await getAdminLogs(logPage, 50, logLevelFilter, logEventFilter);
      setLogs(data.logs);
      setTotalLogs(data.total);
    } catch (err) { setError(err.message); }
  };

  const fetchPdpaAudit = async () => {
    try {
      const data = await getAdminPdpaAudit();
      setPdpaAudit(data);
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
    if (tab === 'fairness') {
      fetchFairnessHistory();
      fetchFairnessAudit();
    }
    if (tab === 'logs') fetchLogs();
    if (tab === 'pdpa') fetchPdpaAudit();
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
      {/* System Admin Governance Hero Header */}
      <section className="portal-workspace-hero portal-hero-admin">
        <div className="portal-workspace-hero-main">
          <div>
            <span className="portal-hero-badge admin">SYSTEM GOVERNANCE</span>
            <h1 style={{ margin: '0.35rem 0 0.35rem', fontSize: '1.85rem', color: '#0f172a' }}>
              Platform Administration &amp; Fairness
            </h1>
            <p className="sub-text" style={{ margin: 0, maxWidth: '640px' }}>
              Signed in as <strong>{user.name}</strong>. Manage RBAC accounts, moderate feedback &amp; expert articles, update Core/Plus pricing, and audit Fairlearn parity.
            </p>
          </div>
          <div className="portal-workspace-actions">
            <button type="button" className="btn-outline" onClick={() => { setTab('plans'); setError(''); setMessage(''); }}>
              Pricing &amp; Plans
            </button>
            <button type="button" className="submit-btn" style={{ width: 'auto' }} onClick={() => { setTab('fairness'); setError(''); setMessage(''); }}>
              Fairness Audit →
            </button>
          </div>
        </div>
        <div className="portal-workspace-meta">
          <span><Icon name="shield" size={14} /> Fairlearn Audited</span>
          <span>•</span>
          <span><Icon name="clock" size={14} /> Latency Ceiling ≤ 2.0s</span>
          <span>•</span>
          <span>PDPA &amp; Non-Clinical Guardrails Active</span>
        </div>
      </section>

      {/* Section Pill Tabs */}
      <div className="portal-pill-tabs" role="tablist" aria-label="Admin sections">
        {[
          { id: 'users', label: 'Users & RBAC', icon: 'user' },
          { id: 'feedback', label: 'Feedback Review', icon: 'check' },
          { id: 'articles', label: 'Expert Articles', icon: 'book' },
          { id: 'plans', label: 'Subscription Plans', icon: 'credit-card' },
          { id: 'fairness', label: 'Fairness Audit', icon: 'sliders' },
          { id: 'pdpa', label: 'PDPA Data Split', icon: 'lock' },
          { id: 'logs', label: 'Audit Logs', icon: 'activity' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`portal-pill-tab ${tab === t.id ? 'active' : ''}`}
            onClick={() => { setTab(t.id); setError(''); setMessage(''); }}
          >
            <Icon name={t.icon} size={15} /> {t.label}
          </button>
        ))}
      </div>

      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && <div className="alert-info" role="status">{message}</div>}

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
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', gap: '1rem', flexWrap: 'wrap' }}>
              <div style={{ flex: 1, minWidth: '240px' }}>
                <h2 style={{ margin: '0 0 0.35rem' }}>Fairlearn Algorithmic Fairness Audit</h2>
                <p className="sub-text" style={{ margin: 0 }}>
                  Evaluates active plan progression parity (Moderate / HIIT vs. Active Recovery) across demographic and fitness subgroups against Fairlearn&apos;s Four-Fifths rule (Disparate Impact Ratio &ge; 0.80, Demographic Parity Diff &le; 0.15).
                </p>
              </div>
              <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'flex-end', flexWrap: 'wrap' }}>
                <div className="form-group" style={{ marginBottom: 0, minWidth: '180px' }}>
                  <label htmlFor="fairness-dim">Subgroup dimension</label>
                  <select id="fairness-dim" value={fairnessDim} onChange={(e) => { setFairnessDim(e.target.value); setError(''); setMessage(''); }}>
                    <option value="age_bracket">Age Bracket</option>
                    <option value="activity_tier">Activity Tier</option>
                  </select>
                </div>
                <button className="submit-btn" style={{ width: 'auto' }} onClick={fetchFairnessAudit} disabled={fairnessLoading}>
                  {fairnessLoading ? 'Running Audit...' : 'Run Fairness Audit'}
                </button>
              </div>
            </div>
          </div>

          {fairnessAudit && (
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
                <div>
                  <h3 style={{ margin: 0 }}>Latest Audit Results ({fairnessAudit.dimension})</h3>
                  <p className="sub-text" style={{ margin: '0.2rem 0 0' }}>
                    Audit #{fairnessAudit.auditId} · Sample size: {fairnessAudit.sampleSize} recommendations
                    {fairnessAudit.overallAccuracy !== undefined ? ` · Biometric Reference Agreement: ${(fairnessAudit.overallAccuracy * 100).toFixed(1)}%` : ''}
                  </p>
                </div>
                <span style={{
                  padding: '0.35rem 0.75rem',
                  borderRadius: '999px',
                  fontSize: '0.82rem',
                  fontWeight: 700,
                  background: (fairnessAudit.parityStatus || (fairnessAudit.disparateImpactRatio >= 0.8 ? 'PASS' : 'REVIEW_NEEDED')) === 'PASS' ? '#dcfce7' : '#fef3c7',
                  color: (fairnessAudit.parityStatus || (fairnessAudit.disparateImpactRatio >= 0.8 ? 'PASS' : 'REVIEW_NEEDED')) === 'PASS' ? '#166534' : '#92400e',
                }}>
                  {(fairnessAudit.parityStatus || (fairnessAudit.disparateImpactRatio >= 0.8 ? 'PASS' : 'REVIEW_NEEDED')) === 'PASS' ? 'PARITY PASS (DIR >= 0.80)' : 'REVIEW NEEDED'}
                </span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.85rem', marginBottom: '1.25rem' }}>
                <div className="portal-kpi-card">
                  <span className="portal-kpi-label">Disparate Impact Ratio</span>
                  <strong className="portal-kpi-value">{fairnessAudit.disparateImpactRatio.toFixed(4)}</strong>
                  <span className="sub-text" style={{ fontSize: '0.78rem' }}>Target &ge; 0.8000</span>
                </div>
                <div className="portal-kpi-card">
                  <span className="portal-kpi-label">Demographic Parity Diff</span>
                  <strong className="portal-kpi-value">{fairnessAudit.demographicParityDifference.toFixed(4)}</strong>
                  <span className="sub-text" style={{ fontSize: '0.78rem' }}>Target &le; 0.1500</span>
                </div>
                <div className="portal-kpi-card">
                  <span className="portal-kpi-label">Subgroups Evaluated</span>
                  <strong className="portal-kpi-value">{Object.keys(fairnessAudit.subgroupMetrics || {}).length}</strong>
                  <span className="sub-text" style={{ fontSize: '0.78rem' }}>{fairnessAudit.sampleSize} total inferences</span>
                </div>
              </div>

              <h4 style={{ margin: '0 0 0.6rem' }}>Subgroup Breakdown</h4>
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>Subgroup</th>
                    <th>Count</th>
                    <th>Agreement</th>
                    <th>Active Plan Rate</th>
                    <th>Plan Distribution (Recovery / Moderate / HIIT)</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(fairnessAudit.subgroupMetrics || {}).map(([key, val]) => (
                    <tr key={key}>
                      <td><strong>{key}</strong></td>
                      <td>{val.count}</td>
                      <td>{(Number(val.accuracy || 0) * 100).toFixed(1)}%</td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                          <div style={{ flex: 1, minWidth: '80px', height: '8px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
                            <div style={{ width: `${Math.round(Number(val.positive_rate || 0) * 100)}%`, height: '100%', background: '#0f766e', borderRadius: '999px' }} />
                          </div>
                          <span>{(Number(val.positive_rate || 0) * 100).toFixed(1)}%</span>
                        </div>
                      </td>
                      <td>
                        {val.active_recovery !== undefined
                          ? `${val.active_recovery} / ${val.moderate_cardio} / ${val.high_intensity}`
                          : `${val.count} samples`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {fairnessHistory.length > 0 && (
            <div className="card">
              <h3 style={{ margin: '0 0 0.75rem' }}>Audit Run History</h3>
              <table className="admin-table">
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Dimension</th>
                    <th>Samples</th>
                    <th>DPD</th>
                    <th>DIR</th>
                    <th>Status</th>
                    <th>Timestamp</th>
                  </tr>
                </thead>
                <tbody>
                  {fairnessHistory.map((item) => (
                    <tr key={item.auditId}>
                      <td>#{item.auditId}</td>
                      <td>{item.dimension}</td>
                      <td>{item.sampleSize}</td>
                      <td>{Number(item.demographicParityDifference).toFixed(4)}</td>
                      <td>{Number(item.disparateImpactRatio).toFixed(4)}</td>
                      <td>
                        <span style={{
                          padding: '0.15rem 0.5rem',
                          borderRadius: '999px',
                          fontSize: '0.75rem',
                          fontWeight: 700,
                          background: item.parityStatus === 'PASS' ? '#dcfce7' : '#fef3c7',
                          color: item.parityStatus === 'PASS' ? '#166534' : '#92400e',
                        }}>
                          {item.parityStatus}
                        </span>
                      </td>
                      <td>{item.createdAt ? new Date(item.createdAt).toLocaleString() : '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'pdpa' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>PDPA Confidential vs. Non-Confidential Governance</h2>
              <p className="sub-text" style={{ margin: '0.2rem 0 0' }}>
                Live verification of Tier-1 encrypted vault isolation, pseudonymization boundaries, and k-anonymity controls.
              </p>
            </div>
            <button type="button" className="btn-outline btn-sm" onClick={fetchPdpaAudit}>Refresh PDPA Audit</button>
          </div>
          {pdpaAudit ? (
            <PdpaDataSplitInspector data={pdpaAudit} showLiveStats />
          ) : (
            <div className="card"><p className="sub-text" style={{ margin: 0 }}>Loading PDPA classification audit...</p></div>
          )}
        </div>
      )}

      {tab === 'logs' && (
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>System Audit &amp; Error Logs</h2>
              <p className="sub-text" style={{ margin: '0.2rem 0 0' }}>
                Live audit trail covering XGBoost inference, median imputation, authentication events, admin actions, and API errors ({totalLogs} matching rows).
              </p>
            </div>
            <button type="button" className="btn-outline btn-sm" onClick={fetchLogs}>Refresh Logs</button>
          </div>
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
              {logs.length === 0 && (
                <tr><td colSpan={8} style={{ textAlign: 'center', color: '#64748b', padding: '1.25rem' }}>No audit log entries match the selected filters.</td></tr>
              )}
              {logs.map((log) => <tr key={log.id}>
                <td>{log.id}</td><td>{log.actorLabel || log.actor || 'system'}</td>
                <td><span className={`log-level log-${log.level.toLowerCase()}`}>{log.level}</span></td>
                <td>{log.event}</td><td>{log.endpoint || '-'}</td>
                <td>{log.latencyMs ?? '-'}</td>
                <td style={{ maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={log.message || ''}>{log.message || ''}</td>
                <td>{log.createdAt ? new Date(log.createdAt).toLocaleString() : '-'}</td>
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
                <p style={{ fontSize: '0.82rem', color: '#475569', background: '#f8fafc', padding: '0.5rem 0.65rem', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                  <strong>PDPA Tier Guard:</strong> Viewing Tier-2 Non-Confidential operational metadata only. Tier-1 encrypted health precautions remain owner-only.
                </p>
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