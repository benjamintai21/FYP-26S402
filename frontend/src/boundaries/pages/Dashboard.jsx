import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { useWorkout } from '../../controls/context/WorkoutContext';
import { isNativeApp } from '../../controls/platform';
import ShapBreakdown from '../components/ShapBreakdown';
import WhatIfExplorer from '../components/WhatIfExplorer';
import { getPremiumPlans, APK_DOWNLOAD_URL, submitFeedback } from '../api';
import Icon from '../components/Icon';

const Trends = lazy(() => import('../components/Trends'));

export default function Dashboard() {
  const { user, latest, history, error, rewardToast, clearRewardToast, updateRecommendationAdherence, importSampleWearable } = useApp();
  const { openTrackerPreview } = useWorkout();
  const navigate = useNavigate();
  const location = useLocation();
  const nativeApp = isNativeApp();

  // Tabbed view state: 'plan' | 'explain' | 'trends' | 'feedback'
  const [activeTab, setActiveTab] = useState('plan');
  const [adherenceMsg, setAdherenceMsg] = useState('');
  const [syncingWearable, setSyncingWearable] = useState(false);
  const [freeQuota, setFreeQuota] = useState(null);
  const [navToast, setNavToast] = useState(() => location.state?.toast || '');

  useEffect(() => {
    if (location.state?.toast) {
      navigate(location.pathname, { replace: true, state: {} });
    }
  }, [location.state, location.pathname, navigate]);

  useEffect(() => {
    if (!navToast) return undefined;
    const timer = setTimeout(() => setNavToast(''), 5000);
    return () => clearTimeout(timer);
  }, [navToast]);

  useEffect(() => {
    if (user?.role === 'registered') {
      getPremiumPlans()
        .then((res) => { if (res?.quota) setFreeQuota(res.quota); })
        .catch(() => {});
    }
  }, [user?.role]);

  const handleStartRecommendedSession = () => {
    if (!latest) return;
    const recText = latest.recommendation || '';
    let modality = 'walking';
    let intensity = 'light';
    let duration = 30;
    let targetRpeCap = 4;

    if (recText.includes('Walk') || latest.plan_level === 0) {
      modality = 'walking';
      intensity = 'light';
      duration = 30;
      targetRpeCap = 4;
    } else if (recText.includes('Cardio') || recText.includes('Tempo') || latest.plan_level === 1) {
      modality = 'running';
      intensity = 'moderate';
      duration = 40;
      targetRpeCap = 7;
    } else if (recText.includes('High-Intensity') || recText.includes('Interval') || latest.plan_level === 2) {
      modality = 'hiit';
      intensity = 'vigorous';
      duration = 25;
      targetRpeCap = 10;
    }

    openTrackerPreview(modality, intensity, {
      title: latest.recommendation,
      targetDuration: duration,
      targetRpeCap,
      planLevel: latest.plan_level,
      recommendationId: latest.recommendation_id,
    });
  };

  // Format today's date
  const todayFormatted = new Date().toLocaleDateString('en-SG', {
    weekday: 'long',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });

  const handleQuickAdherence = async (status) => {
    if (!latest?.recommendation_id) return;
    try {
      await submitFeedback({
        recommendation_id: latest.recommendation_id,
        adherence: status,
      });
      updateRecommendationAdherence(latest.recommendation_id, status);
      setAdherenceMsg(`Recorded as "${status.charAt(0).toUpperCase() + status.slice(1)}"!`);
      setTimeout(() => setAdherenceMsg(''), 3000);
    } catch {
      updateRecommendationAdherence(latest.recommendation_id, status);
      setAdherenceMsg(`Marked as "${status}"`);
      setTimeout(() => setAdherenceMsg(''), 3000);
    }
  };

  const handleQuickWearableSync = async () => {
    setSyncingWearable(true);
    try {
      await importSampleWearable();
    } finally {
      setSyncingWearable(false);
    }
  };

  const todayIso = new Date().toISOString().slice(0, 10);
  const checkedInToday = history.some((entry) => entry.date === todayIso);
  const streakDays = (() => {
    const dates = new Set(history.map((e) => e.date).filter(Boolean));
    let count = 0;
    const d = new Date();
    if (!dates.has(d.toISOString().slice(0, 10))) {
      d.setDate(d.getDate() - 1);
    }
    while (dates.has(d.toISOString().slice(0, 10))) {
      count += 1;
      d.setDate(d.getDate() - 1);
    }
    return count;
  })();

  return (
    <main className="dashboard-container" id="dashboard" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {error && <div className="alert-error" role="alert">{error}</div>}
      {navToast && (
        <div
          role="status"
          style={{
            background: '#ecfdf5',
            border: '1.5px solid #10b981',
            color: '#065f46',
            padding: '0.85rem 1rem',
            borderRadius: '12px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '0.75rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.92rem', fontWeight: 600 }}>
            <Icon name="check" size={18} />
            <span>{navToast}</span>
          </div>
          <button type="button" className="btn-outline btn-sm" onClick={() => setNavToast('')}>✕</button>
        </div>
      )}
      {rewardToast && (
        <div style={{ background: '#fff7ed', border: '1.5px solid #f97316', color: '#9a3412', padding: '0.85rem 1rem', borderRadius: '12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div style={{ fontSize: '0.92rem', fontWeight: 600 }}>
            🏆 <strong>+{rewardToast.pointsEarned} Healthy360 Points earned!</strong>
            {rewardToast.completedGoals?.length > 0 && (
              <span> · Goal completed: {rewardToast.completedGoals.join(', ')}</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <Link to="/rewards" className="btn-outline btn-sm" style={{ background: '#ffffff', borderColor: '#f97316', color: '#9a3412' }}>
              Redeem Rewards
            </Link>
            <button type="button" className="btn-outline btn-sm" onClick={clearRewardToast}>✕</button>
          </div>
        </div>
      )}
      {history.some((entry) => entry.is_simulated) && (
        <div style={{ background: '#f0f4fa', border: '1px solid #c5d4ea', color: '#0f2342', padding: '0.65rem 1rem', borderRadius: '8px', fontSize: '0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Icon name="info" size={16} /> Trends include simulated sample wearable logs (excluded from PDPA challenge metrics).
        </div>
      )}

      {/* HEADER GREETING */}
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h1 style={{ fontSize: '2rem', margin: '0 0 0.25rem 0' }}>Hi, {user.name}</h1>
          <p className="sub-text" style={{ margin: 0, fontSize: '1rem' }}>
            {todayFormatted} · Daily adaptive lifestyle guidance grounded in verifiable biometric drivers.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <Link
            to="/rewards"
            className="btn-outline"
            style={{ padding: '0.5rem 0.9rem', fontSize: '0.88rem', display: 'inline-flex', alignItems: 'center', gap: '0.4rem', borderColor: '#f97316', color: '#9a3412', background: '#fff7ed', fontWeight: 700, textDecoration: 'none' }}
          >
            <Icon name="trophy" size={15} />
            {(user?.points_balance ?? 0).toLocaleString()} pts
          </Link>
          {nativeApp && (
            <button
              type="button"
              className="btn-outline"
              style={{ padding: '0.5rem 1rem', fontSize: '0.88rem', display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}
              onClick={handleQuickWearableSync}
              disabled={syncingWearable}
            >
              <Icon name="refresh" size={15} />
              {syncingWearable ? 'Syncing...' : 'Sync Wearable'}
            </button>
          )}
          <Link to="/checkin" className="submit-btn" style={{ padding: '0.5rem 1.15rem', fontSize: '0.88rem', display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
            <Icon name="sliders" size={15} />
            Daily Check-In
          </Link>
        </div>
      </header>

      {/* COMPACT STREAK & TODAY'S HABIT CHECKLIST */}
      <section className="card" style={{ padding: '1rem 1.25rem', background: '#ffffff', border: '1px solid #d1fae5' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', background: '#fef3c7', color: '#92400e', padding: '0.25rem 0.65rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 700 }}>
              <Icon name="flame" size={14} /> {streakDays}-Day Streak
            </span>
            <span style={{ fontSize: '0.88rem', fontWeight: 600, color: '#0f172a' }}>Today’s Habit Checklist</span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.82rem' }}>
            <Link to="/checkin" style={{ textDecoration: 'none', padding: '0.3rem 0.65rem', borderRadius: '999px', background: checkedInToday ? '#fff7ed' : '#ffffff', border: `1px solid ${checkedInToday ? '#f97316' : '#cbd5e1'}`, color: checkedInToday ? '#9a3412' : '#334155', fontWeight: 600 }}>
              {checkedInToday ? '✓ Check-In Done' : '○ Daily Check-In (+15 pts)'}
            </Link>
            <Link to="/log" style={{ textDecoration: 'none', padding: '0.3rem 0.65rem', borderRadius: '999px', background: '#ffffff', border: '1px solid #cbd5e1', color: '#334155', fontWeight: 600 }}>
              ○ Log Workout (+25 pts)
            </Link>
            <Link to="/profile?tab=goals" style={{ textDecoration: 'none', padding: '0.3rem 0.65rem', borderRadius: '999px', background: '#ffffff', border: '1px solid #cbd5e1', color: '#334155', fontWeight: 600 }}>
              ○ Goals (+100 pts)
            </Link>
          </div>
        </div>
      </section>

      {/* EMPTY STATE IF NO RECOMMENDATION YET */}
      {!latest ? (
        <section className="card" style={{ textAlign: 'center', padding: '3.5rem 1.5rem', maxWidth: '640px', margin: '0 auto', width: '100%' }}>
          <div style={{ width: '64px', height: '64px', borderRadius: '50%', background: '#fff7ed', color: '#ea580c', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 1.25rem auto' }}>
            <Icon name="calendar" size={32} />
          </div>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fef3c7', color: '#92400e', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 700, marginBottom: '0.75rem' }}>
            CHECK-IN REQUIRED FOR TODAY
          </div>
          <h2 style={{ fontSize: '1.75rem', marginBottom: '0.5rem' }}>No Plan Generated Yet for Today</h2>
          <p className="sub-text" style={{ maxWidth: '480px', margin: '0 auto 1.75rem auto', lineHeight: 1.5 }}>
            {nativeApp
              ? 'Complete your quick 30-second biometric check-in or sync your wearable band to run today’s XGBoost machine learning model.'
              : 'Complete your quick 30-second biometric check-in or import historical CSV/JSON logs to run today’s XGBoost machine learning model.'}
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            <Link to="/checkin" className="submit-btn" style={{ padding: '0.75rem 2rem', fontSize: '1rem', fontWeight: 600 }}>
              Start Today’s Check-In
            </Link>
            {nativeApp && (
              <button type="button" className="btn-outline" onClick={handleQuickWearableSync} disabled={syncingWearable} style={{ padding: '0.75rem 1.5rem', fontSize: '1rem' }}>
                {syncingWearable ? 'Syncing...' : 'Sync Wearable Device'}
              </button>
            )}
          </div>
        </section>
      ) : (
        /* PROMINENT TODAY'S RECOMMENDATION HERO CARD */
        <>
          <section className="card hero-rec-card" style={{ border: '2px solid #f97316', background: '#ffffff', position: 'relative' }}>
            {/* Top Date & Category Badge */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.75rem' }}>
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.25rem 0.65rem', borderRadius: '999px', fontSize: '0.76rem', fontWeight: 700, letterSpacing: '0.02em', maxWidth: '100%' }}>
                <Icon name="calendar" size={14} /> TODAY · {todayFormatted.toUpperCase()}
              </div>
              <div style={{ fontSize: '0.76rem', color: '#6b7280' }}>
                XGBoost Latency: {latest.latency_ms || 12}ms
              </div>
            </div>

            {/* Recommendation Title */}
            <h2 className="rec-hero-title" style={{ fontSize: '1.85rem', color: '#111827', margin: '0 0 0.4rem 0' }}>
              {latest.recommendation}
            </h2>

            {/* Plain English Rationale */}
            <p className="rec-hero-desc" style={{ fontSize: '1.05rem', lineHeight: '1.55', color: '#374151', margin: '0 0 1.15rem 0' }}>
              {latest.explanation}
            </p>

            {latest.safety_guardrails?.has_precautions && (
              <div
                style={{
                  background: '#fff7ed',
                  border: '1px solid #fdba74',
                  borderRadius: '10px',
                  padding: '0.8rem 0.95rem',
                  marginBottom: '1.15rem',
                  color: '#7c2d12',
                  fontSize: '0.86rem',
                }}
              >
                <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap', marginBottom: '0.35rem' }}>
                  <Icon name="shield" size={16} /> Active Lifestyle Precaution Guardrail
                  {latest.safety_guardrails.was_capped && (
                    <span style={{ background: '#ea580c', color: '#ffffff', fontSize: '0.68rem', padding: '0.12rem 0.5rem', borderRadius: '999px' }}>
                      INTENSITY CAPPED
                    </span>
                  )}
                </div>
                {latest.safety_guardrails.summary_notice && (
                  <div style={{ marginBottom: '0.4rem' }}>{latest.safety_guardrails.summary_notice}</div>
                )}
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', marginBottom: '0.35rem' }}>
                  {(latest.safety_guardrails.active_conditions || []).map((cond) => (
                    <span
                      key={cond.code}
                      style={{ background: '#ffffff', border: '1px solid #fed7aa', color: '#9a3412', padding: '0.15rem 0.55rem', borderRadius: '999px', fontSize: '0.75rem', fontWeight: 600 }}
                    >
                      {cond.label} · Max Zone {cond.maxHrZone}
                    </span>
                  ))}
                </div>
                <div style={{ fontSize: '0.75rem', color: '#9a3412' }}>
                  {latest.safety_guardrails.non_clinical_disclaimer}
                </div>
              </div>
            )}

            {/* Today's Checked-in Biometrics Snapshot */}
            <div className="biometrics-stat-grid" style={{ background: '#f9fafb', padding: '0.75rem', borderRadius: '10px', border: '1px solid #e5e7eb', marginBottom: '1.15rem' }}>
              <div style={{ padding: '0.25rem' }}>
                <span style={{ fontSize: '0.7rem', color: '#6b7280', textTransform: 'uppercase', fontWeight: 600, display: 'block' }}>Sleep Logged</span>
                <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#111827', marginTop: '0.15rem' }}>
                  {latest.metrics?.sleep != null ? `${latest.metrics.sleep} hrs` : '7.0 hrs (imputed)'}
                </div>
              </div>
              <div style={{ padding: '0.25rem' }}>
                <span style={{ fontSize: '0.7rem', color: '#6b7280', textTransform: 'uppercase', fontWeight: 600, display: 'block' }}>Resting HR</span>
                <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#111827', marginTop: '0.15rem' }}>
                  {latest.metrics?.heartRate != null ? `${latest.metrics.heartRate} bpm` : '70 bpm'}
                </div>
              </div>
              <div style={{ padding: '0.25rem' }}>
                <span style={{ fontSize: '0.7rem', color: '#6b7280', textTransform: 'uppercase', fontWeight: 600, display: 'block' }}>Daily Steps</span>
                <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#111827', marginTop: '0.15rem' }}>
                  {latest.metrics?.steps != null ? Number(latest.metrics.steps).toLocaleString() : '8,000'}
                </div>
              </div>
              <div style={{ padding: '0.25rem' }}>
                <span style={{ fontSize: '0.7rem', color: '#6b7280', textTransform: 'uppercase', fontWeight: 600, display: 'block' }}>Fatigue Level</span>
                <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#111827', marginTop: '0.15rem' }}>
                  {latest.metrics?.fatigue != null ? `${latest.metrics.fatigue} / 10` : '4.0 / 10'}
                </div>
              </div>
            </div>

            {/* One-Tap Closed-Loop Start Session Pre-Fill (Mobile) or Log/Upload Link (Web) */}
            <div style={{ marginBottom: '1.15rem' }}>
              {nativeApp ? (
                <button
                  type="button"
                  className="submit-btn mobile-w-full"
                  onClick={handleStartRecommendedSession}
                  style={{
                    background: '#f97316',
                    color: '#ffffff',
                    fontSize: '1rem',
                    fontWeight: 700,
                    padding: '0.8rem 1.4rem',
                    width: '100%',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '0.5rem',
                    borderRadius: '12px',
                    boxShadow: '0 4px 14px rgba(16, 185, 129, 0.35)',
                  }}
                >
                  <Icon name="play" size={18} /> Start Recommended Session (Pre-Filled)
                </button>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                  <Link
                    to="/log"
                    className="submit-btn mobile-w-full"
                    style={{
                      background: '#f97316',
                      color: '#ffffff',
                      fontSize: '1rem',
                      fontWeight: 700,
                      padding: '0.8rem 1.4rem',
                      width: '100%',
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '0.5rem',
                      borderRadius: '12px',
                      textDecoration: 'none',
                      boxSizing: 'border-box',
                    }}
                  >
                    <Icon name="activity" size={18} /> Log or Upload Today’s Session
                  </Link>
                  <span style={{ fontSize: '0.78rem', color: '#64748b', textAlign: 'center' }}>
                    Live session recording is available on the Healthy360 Android App (<a href={APK_DOWNLOAD_URL} download="Healthy360.apk" style={{ color: '#ea580c', fontWeight: 600 }}>Download APK</a>).
                  </span>
                </div>
              )}
            </div>

            {/* Adherence Quick Tracker */}
            <div className="rec-adherence-container" style={{ borderTop: '1px solid #e5e7eb', paddingTop: '0.9rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.65rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: '#374151' }}>Did you complete today's plan?</span>
                {adherenceMsg && <span style={{ color: '#ea580c', fontSize: '0.82rem', fontWeight: 700 }}>✓ {adherenceMsg}</span>}
                <Link to="/feedback" style={{ fontSize: '0.8rem', color: '#ea580c', fontWeight: 600, textDecoration: 'underline' }}>
                  Rate & share feedback
                </Link>
              </div>
              <div className="rec-adherence-btns" style={{ display: 'flex', gap: '0.4rem' }}>
                <button
                  type="button"
                  className="rec-adherence-btn"
                  style={{
                    padding: '0.45rem 0.85rem',
                    borderRadius: '8px',
                    border: `1px solid ${latest.adherence === 'completed' ? '#f97316' : '#d1d5db'}`,
                    background: latest.adherence === 'completed' ? '#fff7ed' : '#ffffff',
                    color: latest.adherence === 'completed' ? '#9a3412' : '#374151',
                    fontWeight: 600,
                    fontSize: '0.82rem',
                    cursor: 'pointer',
                  }}
                  onClick={() => handleQuickAdherence('completed')}
                >
                  ✓ Completed
                </button>
                <button
                  type="button"
                  className="rec-adherence-btn"
                  style={{
                    padding: '0.45rem 0.85rem',
                    borderRadius: '8px',
                    border: `1px solid ${latest.adherence === 'modified' ? '#f97316' : '#d1d5db'}`,
                    background: latest.adherence === 'modified' ? '#fff7ed' : '#ffffff',
                    color: latest.adherence === 'modified' ? '#9a3412' : '#374151',
                    fontWeight: 600,
                    fontSize: '0.82rem',
                    cursor: 'pointer',
                  }}
                  onClick={() => handleQuickAdherence('modified')}
                >
                  ~ Modified
                </button>
                <button
                  type="button"
                  className="rec-adherence-btn"
                  style={{
                    padding: '0.45rem 0.85rem',
                    borderRadius: '8px',
                    border: `1px solid ${latest.adherence === 'skipped' ? '#ef4444' : '#d1d5db'}`,
                    background: latest.adherence === 'skipped' ? '#fef2f2' : '#ffffff',
                    color: latest.adherence === 'skipped' ? '#991b1b' : '#374151',
                    fontWeight: 600,
                    fontSize: '0.82rem',
                    cursor: 'pointer',
                  }}
                  onClick={() => handleQuickAdherence('skipped')}
                >
                  ✕ Skipped / Rest
                </button>
              </div>
            </div>
          </section>

          {/* USER-FRIENDLY TABS: INSTEAD OF SHOWING EVERYTHING AT ONCE */}
          <div>
            <div className="scroll-tabs" style={{ borderBottom: '2px solid #e5e7eb', marginBottom: '1.25rem' }}>
              {[
                { id: 'plan', label: "Today's Guidance & Recourse", icon: 'compass' },
                { id: 'explain', label: 'Why This Plan? (SHAP Explainability)', icon: 'chart' },
                { id: 'trends', label: '7 & 30-Day Trends', icon: 'activity' },
              ].map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    style={{
                      padding: '0.75rem 1.25rem',
                      border: 'none',
                      background: 'transparent',
                      borderBottom: isActive ? '3px solid #f97316' : '3px solid transparent',
                      color: isActive ? '#9a3412' : '#6b7280',
                      fontWeight: isActive ? 700 : 500,
                      cursor: 'pointer',
                      fontSize: '0.95rem',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '0.5rem',
                      whiteSpace: 'nowrap',
                      marginBottom: '-2px',
                    }}
                    onClick={() => setActiveTab(tab.id)}
                  >
                    <Icon name={tab.icon} size={16} />
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {/* TAB 1: TODAY'S GUIDANCE & RECOURSE */}
            {activeTab === 'plan' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
                {latest.what_if && (
                  <section className="card" style={{ background: '#fff7ed', border: '1px solid #fed7aa' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: '#9a3412', fontWeight: 700, fontSize: '0.95rem', marginBottom: '0.4rem' }}>
                      <Icon name="compass" size={18} /> What-If Recourse Lever for Tomorrow
                    </div>
                    <p style={{ margin: 0, fontSize: '0.95rem', color: '#c2410c', lineHeight: 1.5 }}>
                      {latest.what_if}
                    </p>
                    <div style={{ marginTop: '0.75rem' }}>
                      <Link to="/explorer" className="btn-outline" style={{ background: '#ffffff', fontSize: '0.85rem', padding: '0.4rem 0.85rem' }}>
                        Simulate Custom What-If Scenarios →
                      </Link>
                    </div>
                  </section>
                )}

                {/* Shortcuts & Generators */}
                <div className="responsive-card-grid">
                  <div className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                    <div>
                      <h3 style={{ fontSize: '1.15rem', marginBottom: '0.35rem' }}>Log a Workout Session</h3>
                      <p className="sub-text" style={{ fontSize: '0.85rem', margin: 0 }}>
                        Record duration, workout type, and notes for running, gym, cycling, or yoga.
                      </p>
                    </div>
                    <div style={{ marginTop: '1rem' }}>
                      <Link to="/log" className="btn-outline" style={{ display: 'block', textAlign: 'center' }}>
                        Log Workout in Activity Log
                      </Link>
                    </div>
                  </div>

                  <div className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', border: user.role === 'premium' ? '1.5px solid #f97316' : '1px solid #e5e7eb' }}>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                        <h3 style={{ fontSize: '1.15rem', margin: 0 }}>Tailored Workout Generator</h3>
                        {user.role === 'premium' ? (
                          <span style={{ background: '#fff7ed', color: '#ea580c', fontSize: '0.72rem', fontWeight: 700, padding: '0.15rem 0.5rem', borderRadius: '999px' }}>
                            PLUS UNLOCKED
                          </span>
                        ) : (
                          <span style={{ background: freeQuota && freeQuota.remaining === 0 ? '#fef2f2' : '#f0f4fa', color: freeQuota && freeQuota.remaining === 0 ? '#b91c1c' : '#0b1b34', fontSize: '0.72rem', fontWeight: 700, padding: '0.15rem 0.5rem', borderRadius: '999px' }}>
                            {freeQuota ? `${freeQuota.remaining}/${freeQuota.limit} FREE LEFT` : '2 FREE / MO'}
                          </span>
                        )}
                      </div>
                      <p className="sub-text" style={{ fontSize: '0.85rem', margin: 0 }}>
                        Generate a 30-min walking, cycling, or yoga routine specifically calibrated for {latest.recommendation}.
                      </p>
                      {user.role === 'registered' && freeQuota && (
                        <p style={{ fontSize: '0.8rem', fontWeight: 600, margin: '0.5rem 0 0 0', color: freeQuota.remaining > 0 ? '#0f2342' : '#b91c1c' }}>
                          {freeQuota.remaining > 0
                            ? `Free Tier Quota: ${freeQuota.remaining} of ${freeQuota.limit} generations remaining this month.`
                            : `Monthly free quota reached (${freeQuota.used}/${freeQuota.limit}). Upgrade for unlimited plans.`}
                        </p>
                      )}
                    </div>
                    <div style={{ marginTop: '1rem' }}>
                      {user.role === 'premium' || !freeQuota || freeQuota.remaining > 0 ? (
                        <Link to="/premium" className="submit-btn" style={{ display: 'block', textAlign: 'center' }}>
                          {user.role === 'premium' ? 'Generate Custom Workout' : 'Try AI Plan Generator'}
                        </Link>
                      ) : (
                        <Link to="/subscription" className="btn-outline" style={{ display: 'block', textAlign: 'center' }}>
                          Upgrade to Plus for Unlimited
                        </Link>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* TAB 2: WHY THIS PLAN? (SHAP EXPLAINABILITY) */}
            {activeTab === 'explain' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
                <ShapBreakdown factors={latest.shap_factors} />

                {user.role === 'premium' && (
                  <section className="card">
                    <h3 style={{ fontSize: '1.15rem', marginBottom: '0.5rem' }}>Detailed TreeSHAP Attribution Breakdown</h3>
                    <p className="sub-text" style={{ fontSize: '0.9rem', marginBottom: '1rem' }}>{latest.explanation}</p>
                    <ul style={{ paddingLeft: '1.25rem', lineHeight: 1.8, fontSize: '0.95rem' }}>
                      {Array.isArray(latest.shap_factors) && latest.shap_factors.map((factor) => (
                        <li key={factor.key || factor.feature}>
                          <strong>{factor.feature}</strong>: logged as {String(factor.value)}, tree attribution {factor.impact >= 0 ? `+${factor.impact}%` : `${factor.impact}%`}
                        </li>
                      ))}
                    </ul>
                    <p className="sub-text" style={{ fontSize: '0.8rem', marginTop: '1rem', borderTop: '1px solid #e5e7eb', paddingTop: '0.75rem' }}>
                      Attributions describe this model output’s local gradient weights, not medical causality.
                    </p>
                  </section>
                )}

                <WhatIfExplorer whatIf={latest.what_if} />
              </div>
            )}

            {/* TAB 3: 7 & 30-DAY TRENDS */}
            {activeTab === 'trends' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
                <Suspense fallback={<section className="card"><p className="sub-text">Loading trends...</p></section>}>
                  <Trends history={history} />
                </Suspense>
              </div>
            )}
          </div>
        </>
      )}
    </main>
  );
}
