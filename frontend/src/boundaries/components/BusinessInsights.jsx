import { useCallback, useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  createChallenge,
  enableCohort,
  exportBusinessAnalyticsCsv,
  exportBusinessAnalyticsPdf,
  getBusinessAnalytics,
  getBusinessChallenges,
  getBusinessCohort,
  getLeaderboard,
} from '../api';
import Icon from './Icon';

const METRIC_META = {
  steps: { label: 'Daily Steps', unit: 'steps', color: '#f97316' },
  active_minutes: { label: 'Active Minutes', unit: 'mins', color: '#0b1b34' },
  workouts: { label: 'Workout Sessions', unit: 'sessions', color: '#ea580c' },
  sleep_consistency: { label: 'Sleep Consistency (7h+)', unit: 'nights', color: '#1e3a5f' },
};

function getMetricInfo(metric) {
  return METRIC_META[metric] || METRIC_META.steps;
}

export default function BusinessInsights({ mode = 'all', onUpdateCounts }) {
  const [challenges, setChallenges] = useState([]);
  const [form, setForm] = useState({ title: '', metric: 'steps', target: '', startDate: '', endDate: '' });
  const [cohort, setCohort] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [leaderboard, setLeaderboard] = useState(null);
  const [selectedChallengeId, setSelectedChallengeId] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const loadAnalytics = useCallback(async () => {
    setAnalyticsLoading(true);
    try {
      const data = await getBusinessAnalytics();
      setAnalytics(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setAnalyticsLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([getBusinessChallenges(), getBusinessCohort()])
      .then(([challengeData, cohortData]) => {
        if (!active) return;
        setChallenges(challengeData.challenges || []);
        const c = cohortData.cohort || null;
        setCohort(c);
        if (c && (mode === 'analytics' || mode === 'all')) {
          loadAnalytics();
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => { active = false; };
  }, [mode, loadAnalytics]);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    try {
      await createChallenge({ ...form, target: Number(form.target) });
      const res = await getBusinessChallenges();
      setChallenges(res.challenges || []);
      setForm({ title: '', metric: 'steps', target: '', startDate: '', endDate: '' });
      setMessage('Challenge created and published to community members.');
      if (onUpdateCounts) onUpdateCounts();
    } catch (err) {
      setError(err.message);
    }
  };

  const enable = async () => {
    setError('');
    setMessage('');
    try {
      const res = await enableCohort();
      setCohort(res.cohort);
      setMessage('Opt-in wellness cohort enabled.');
      await loadAnalytics();
      if (onUpdateCounts) onUpdateCounts();
    } catch (err) {
      setError(err.message);
    }
  };

  const showStandings = async (id) => {
    setError('');
    setSelectedChallengeId(id);
    try {
      setLeaderboard(await getLeaderboard(id));
    } catch (err) {
      setError(err.message);
    }
  };

  const triggerDownload = (blob, filename) => {
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    window.URL.revokeObjectURL(url);
    document.body.removeChild(a);
  };

  const exportCsv = async () => {
    try {
      const blob = await exportBusinessAnalyticsCsv();
      triggerDownload(blob, `cohort_analytics_${new Date().toISOString().split('T')[0]}.csv`);
    } catch (err) {
      setError(err.message);
    }
  };

  const exportPdf = async () => {
    try {
      const blob = await exportBusinessAnalyticsPdf();
      triggerDownload(blob, `cohort_analytics_${new Date().toISOString().split('T')[0]}.pdf`);
    } catch (err) {
      setError(err.message);
    }
  };

  const showChallenges = mode === 'all' || mode === 'challenges';
  const showAnalyticsSection = mode === 'all' || mode === 'analytics';
  const cohortMemberCount = Number(cohort?.memberCount || 0);
  const kMet = cohortMemberCount >= 5;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && <div className="alert-info" role="status">{message}</div>}

      {showChallenges && (
        <div className="content-grid">
          <section className="card">
            <h2>Launch Community Challenge</h2>
            <p className="sub-text">
              Members opt in with pseudonymous leaderboard tokens. Simulated wearable entries are excluded automatically.
            </p>
            <form onSubmit={submit}>
              <div className="form-group">
                <label htmlFor="challenge-title">Challenge title</label>
                <input
                  id="challenge-title"
                  required
                  maxLength={150}
                  placeholder="e.g. 30-Day Consistency Sprint"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
              </div>
              <div className="form-group">
                <label htmlFor="challenge-metric">Challenge metric</label>
                <select
                  id="challenge-metric"
                  value={form.metric}
                  onChange={(e) => setForm({ ...form, metric: e.target.value })}
                >
                  <option value="steps">Daily Steps</option>
                  <option value="active_minutes">Active Minutes</option>
                  <option value="workouts">Workout Sessions</option>
                  <option value="sleep_consistency">Sleep Consistency (7h+ nights)</option>
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="challenge-target">
                  Target ({getMetricInfo(form.metric).unit})
                </label>
                <input
                  id="challenge-target"
                  type="number"
                  min="1"
                  max="2000000000"
                  required
                  placeholder={form.metric === 'steps' ? '100000' : form.metric === 'active_minutes' ? '300' : '15'}
                  value={form.target}
                  onChange={(e) => setForm({ ...form, target: e.target.value })}
                />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                <div className="form-group">
                  <label htmlFor="challenge-start">Start date</label>
                  <input
                    id="challenge-start"
                    type="date"
                    required
                    value={form.startDate}
                    onChange={(e) => setForm({ ...form, startDate: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="challenge-end">End date</label>
                  <input
                    id="challenge-end"
                    type="date"
                    required
                    value={form.endDate}
                    onChange={(e) => setForm({ ...form, endDate: e.target.value })}
                  />
                </div>
              </div>
              <button type="submit" className="submit-btn">Create Challenge</button>
            </form>
          </section>

          <section className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
              <h2 style={{ margin: 0 }}>Active Challenges ({challenges.length})</h2>
            </div>
            {challenges.length === 0 ? (
              <p className="sub-text">No challenges published yet. Create one to engage your members.</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
                {challenges.map((item) => {
                  const m = getMetricInfo(item.metric);
                  const isSelected = selectedChallengeId === item.id;
                  return (
                    <div
                      key={item.id}
                      className="business-item-card"
                      style={isSelected ? { borderColor: '#f97316', background: '#fff7ed' } : undefined}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.5rem', flexWrap: 'wrap' }}>
                        <strong style={{ fontSize: '1rem', color: '#0f172a' }}>{item.title}</strong>
                        <span
                          style={{
                            fontSize: '0.74rem',
                            padding: '0.18rem 0.55rem',
                            borderRadius: '999px',
                            background: '#fff7ed',
                            color: m.color,
                            fontWeight: 700,
                          }}
                        >
                          {m.label}
                        </span>
                      </div>
                      <span className="sub-text" style={{ fontSize: '0.84rem', display: 'block', marginTop: '0.25rem' }}>
                        {item.startDate} to {item.endDate} · Target: <strong>{Number(item.target).toLocaleString()} {m.unit}</strong>
                      </span>
                      <div style={{ marginTop: '0.6rem' }}>
                        <button type="button" className="btn-outline btn-sm" onClick={() => showStandings(item.id)}>
                          {isSelected ? 'Refreshing Standings...' : 'View Standings'}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {leaderboard && (() => {
              const lbMeta = getMetricInfo(leaderboard.challenge.metric);
              const targetVal = Number(leaderboard.challenge.target || 1);
              return (
                <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid #e2e8f0' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                    <h3 style={{ margin: 0 }}>{leaderboard.challenge.title} — Standings</h3>
                    <span className="sub-text" style={{ fontSize: '0.8rem' }}>
                      Goal: {targetVal.toLocaleString()} {lbMeta.unit}
                    </span>
                  </div>
                  <p className="sub-text" style={{ margin: '0.25rem 0 0.75rem', fontSize: '0.82rem' }}>{leaderboard.note}</p>
                  {leaderboard.standings.length === 0 ? (
                    <p className="sub-text">No opted-in participants yet.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.55rem' }}>
                      {leaderboard.standings.map((row, idx) => {
                        const pct = Math.min(100, Math.round((Number(row.score || 0) / Math.max(1, targetVal)) * 100));
                        const medalBg = idx === 0 ? '#fef3c7' : idx === 1 ? '#f1f5f9' : idx === 2 ? '#ffedd5' : '#f8fafc';
                        const medalColor = idx === 0 ? '#b45309' : idx === 1 ? '#475569' : idx === 2 ? '#c2410c' : '#64748b';
                        return (
                          <div
                            key={`${row.participant}-${idx}`}
                            style={{
                              padding: '0.65rem 0.85rem',
                              border: '1px solid #e2e8f0',
                              borderRadius: '10px',
                              background: '#ffffff',
                            }}
                          >
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem' }}>
                                <span
                                  style={{
                                    width: '26px',
                                    height: '26px',
                                    borderRadius: '50%',
                                    display: 'grid',
                                    placeItems: 'center',
                                    fontSize: '0.76rem',
                                    fontWeight: 700,
                                    background: medalBg,
                                    color: medalColor,
                                  }}
                                >
                                  #{idx + 1}
                                </span>
                                <strong style={{ color: '#0f172a', fontSize: '0.92rem' }}>{row.participant}</strong>
                              </div>
                              <strong style={{ color: lbMeta.color, fontSize: '0.9rem' }}>
                                {Number(row.score || 0).toLocaleString()} {lbMeta.unit}
                              </strong>
                            </div>
                            <div style={{ height: '6px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
                              <div style={{ width: `${pct}%`, height: '100%', background: lbMeta.color, borderRadius: '999px' }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })()}
          </section>
        </div>
      )}

      {showAnalyticsSection && (
        <section className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
            <div>
              <h2 style={{ margin: '0 0 0.3rem' }}>Opt-In Cohort Activity Analytics</h2>
              <p className="sub-text" style={{ margin: 0, maxWidth: '640px' }}>
                Privacy-preserving aggregate insights across opted-in members. Simulated wearable entries are excluded, and metrics remain suppressed whenever fewer than 5 distinct members contribute.
              </p>
            </div>
            {cohort ? (
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button type="button" className="btn-outline btn-sm" onClick={loadAnalytics} disabled={analyticsLoading}>
                  {analyticsLoading ? 'Refreshing...' : 'Refresh Analytics'}
                </button>
                <button type="button" className="btn-outline btn-sm" onClick={exportCsv}>Export CSV</button>
                <button type="button" className="submit-btn btn-sm" style={{ width: 'auto' }} onClick={exportPdf}>Export PDF</button>
              </div>
            ) : (
              <button type="button" className="submit-btn" style={{ width: 'auto' }} onClick={enable}>
                Enable Opt-In Cohort
              </button>
            )}
          </div>

          {cohort && (
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '0.75rem',
                padding: '0.85rem 1rem',
                borderRadius: '12px',
                background: kMet ? '#f0fdf4' : '#fffbeb',
                border: `1px solid ${kMet ? '#bbf7d0' : '#fde68a'}`,
                marginBottom: '1.15rem',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                <Icon name="shield" size={18} />
                <div>
                  <strong style={{ color: '#0f172a', fontSize: '0.92rem' }}>{cohort.name} (Cohort #{cohort.id})</strong>
                  <div className="sub-text" style={{ fontSize: '0.82rem' }}>
                    {kMet
                      ? `PDPA k-anonymity threshold satisfied (${cohortMemberCount} opted-in members).`
                      : `Requires at least 5 opted-in contributors to unlock aggregate metrics (${cohortMemberCount} / 5 joined).`}
                  </div>
                </div>
              </div>
              <span
                style={{
                  padding: '0.25rem 0.65rem',
                  borderRadius: '999px',
                  fontSize: '0.76rem',
                  fontWeight: 700,
                  background: kMet ? '#dcfce7' : '#fef3c7',
                  color: kMet ? '#166534' : '#92400e',
                }}
              >
                {kMet ? 'UNLOCKED (k >= 5)' : `SUPPRESSED (${cohortMemberCount}/5)`}
              </span>
            </div>
          )}

          {analytics && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '0.85rem', marginBottom: '1.25rem' }}>
                {[
                  { key: 'steps', title: 'Average Daily Steps', unit: 'steps/day' },
                  { key: 'sleep', title: 'Average Sleep Duration', unit: 'hrs/night' },
                ].map(({ key, title, unit }) => {
                  const metricData = analytics.metrics?.[key];
                  return (
                    <div className="portal-kpi-card" key={key}>
                      <span className="portal-kpi-label">{title}</span>
                      {metricData ? (
                        <>
                          <strong className="portal-kpi-value">{metricData.average} <span style={{ fontSize: '0.85rem', fontWeight: 500, color: '#64748b' }}>{unit}</span></strong>
                          <span className="sub-text" style={{ fontSize: '0.78rem' }}>{metricData.contributors} opted-in contributors</span>
                        </>
                      ) : (
                        <>
                          <strong className="portal-kpi-value" style={{ fontSize: '1.05rem', color: '#94a3b8' }}>Suppressed (&lt; 5)</strong>
                          <span className="sub-text" style={{ fontSize: '0.78rem' }}>Protected by k-anonymity gate</span>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>

              <div>
                <h3 style={{ margin: '0 0 0.6rem' }}>30-Day Cohort Daily Step Trend</h3>
                {!analytics.stepsTrend || analytics.stepsTrend.length === 0 ? (
                  <p className="sub-text">
                    No single calendar day currently meets the minimum 5-contributor threshold for trend plotting.
                  </p>
                ) : (
                  <div style={{ width: '100%', height: 260, background: '#f8fafc', borderRadius: '12px', padding: '0.75rem 0.5rem 0.25rem', border: '1px solid #e2e8f0' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.stepsTrend} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} />
                        <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
                        <Tooltip
                          formatter={(value) => [`${Number(value).toLocaleString()} avg steps`, 'Cohort Avg']}
                          labelFormatter={(label, payload) => {
                            const contributors = payload?.[0]?.payload?.contributors;
                            return contributors ? `${label} (${contributors} contributors)` : label;
                          }}
                        />
                        <Bar dataKey="averageSteps" fill="#f97316" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
              <p className="sub-text" style={{ marginTop: '0.85rem', fontSize: '0.8rem' }}>{analytics.note}</p>
            </>
          )}
        </section>
      )}
    </div>
  );
}
