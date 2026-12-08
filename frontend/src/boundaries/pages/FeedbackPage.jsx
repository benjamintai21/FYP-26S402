import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { submitFeedback } from '../api';
import Icon from '../components/Icon';

function Likert({ label, value, onChange }) {
  return (
    <div className="form-group" style={{ marginBottom: '1rem' }}>
      <label style={{ fontSize: '0.88rem', fontWeight: 600, display: 'block', marginBottom: '0.4rem' }}>{label}</label>
      <div style={{ display: 'flex', gap: '0.5rem' }}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            style={{
              flex: 1,
              padding: '0.5rem',
              borderRadius: '8px',
              border: `1.5px solid ${n === value ? '#f97316' : '#d1d5db'}`,
              background: n === value ? '#f97316' : '#ffffff',
              color: n === value ? '#ffffff' : '#374151',
              fontWeight: 700,
              cursor: 'pointer',
            }}
            onClick={() => onChange(n)}
          >
            {n}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function FeedbackPage() {
  const { latest, updateRecommendationAdherence } = useApp();

  const [adhered, setAdhered] = useState(
    latest?.adherence === 'completed'
      ? 'completed'
      : latest?.adherence === 'modified'
      ? 'modified'
      : latest?.adherence === 'skipped'
      ? 'skipped'
      : null
  );
  const [clarity, setClarity] = useState(null);
  const [trust, setTrust] = useState(null);
  const [comment, setComment] = useState('');
  const [publish, setPublish] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    setError('');
    setMessage('');
    setSubmitting(true);
    try {
      const result = await submitFeedback({
        clarity,
        trust,
        comment,
        public: publish,
        recommendation_id: latest?.recommendation_id || null,
        adherence: adhered,
      });
      if (latest?.recommendation_id && adhered !== null) {
        updateRecommendationAdherence(latest.recommendation_id, adhered);
      }
      setMessage(result.message || 'Thank you! Your feedback helps us improve explainability.');
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="dashboard-container narrow" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <header className="page-header" style={{ marginBottom: 0 }}>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem' }}>
          <Icon name="shield" size={14} /> Explainability & Trust
        </div>
        <h1 style={{ margin: 0, fontSize: '2rem' }}>Share Feedback</h1>
        <p className="sub-text">
          Help us evaluate whether AI pacing rationales are clear, trustworthy, and actionable.
        </p>
      </header>

      {latest ? (
        <div style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '10px', padding: '0.85rem 1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
          <div>
            <span style={{ fontSize: '0.75rem', color: '#166534', fontWeight: 700, textTransform: 'uppercase' }}>Latest Plan</span>
            <div style={{ fontWeight: 700, color: '#0f172a', fontSize: '0.98rem' }}>{latest.recommendation}</div>
          </div>
          <Link to="/dashboard" className="btn-outline btn-sm" style={{ background: '#ffffff' }}>
            Back to Dashboard →
          </Link>
        </div>
      ) : (
        <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '0.85rem 1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
          <span className="sub-text" style={{ margin: 0, fontSize: '0.88rem' }}>
            You can share general feedback anytime, or run a check-in first to rate today’s plan.
          </span>
          <Link to="/checkin" className="btn-outline btn-sm" style={{ background: '#ffffff' }}>
            Daily Check-In →
          </Link>
        </div>
      )}

      <section className="card">
        <div className="card-header" style={{ marginBottom: '1.25rem' }}>
          <h2 style={{ fontSize: '1.2rem', margin: 0 }}>Rate Your Experience</h2>
          <span className="sub-text">Your responses guide future model transparency and pacing quality</span>
        </div>

        {latest && (
          <div style={{ marginBottom: '1.25rem' }}>
            <label style={{ fontSize: '0.88rem', fontWeight: 600, display: 'block', marginBottom: '0.4rem' }}>
              Did you follow today’s pacing guidance?
            </label>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              {[
                { id: 'completed', label: '✓ Completed' },
                { id: 'modified', label: '~ Modified' },
                { id: 'skipped', label: '✕ Skipped' },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  style={{
                    flex: 1,
                    minWidth: '100px',
                    padding: '0.55rem',
                    borderRadius: '8px',
                    border: `1.5px solid ${adhered === opt.id ? '#f97316' : '#d1d5db'}`,
                    background: adhered === opt.id ? '#fff7ed' : '#ffffff',
                    color: adhered === opt.id ? '#9a3412' : '#374151',
                    fontWeight: 600,
                    cursor: 'pointer',
                    fontSize: '0.9rem',
                  }}
                  onClick={() => setAdhered(opt.id)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        )}

        <Likert label="The explanation and SHAP factors were clear (1 = Unclear, 5 = Very Clear)" value={clarity} onChange={setClarity} />
        <Likert label="I trust this pacing recommendation (1 = Low Trust, 5 = High Trust)" value={trust} onChange={setTrust} />

        <div className="form-group" style={{ marginBottom: '1rem' }}>
          <label htmlFor="feedback-comment" style={{ fontSize: '0.88rem', fontWeight: 600 }}>Comment or observation (optional)</label>
          <textarea
            id="feedback-comment"
            maxLength={1000}
            rows={3}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="e.g. The recommendation matched my energy level well today..."
          />
        </div>

        <label className="consent" style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', fontSize: '0.85rem', marginBottom: '1.25rem', cursor: 'pointer', lineHeight: 1.4 }}>
          <input type="checkbox" checked={publish} onChange={(e) => setPublish(e.target.checked)} style={{ marginTop: '0.2rem' }} />
          <span>Share this review publicly on the Healthy360 landing page anonymously (no personal health metrics will be shared).</span>
        </label>

        {message && <div style={{ background: '#fff7ed', border: '1px solid #f97316', color: '#9a3412', padding: '0.75rem', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.9rem' }}>{message}</div>}
        {error && <div className="alert-error" role="alert" style={{ marginBottom: '1rem' }}>{error}</div>}

        <button type="button" className="submit-btn" onClick={submit} disabled={submitting} style={{ padding: '0.65rem 1.75rem', fontSize: '0.95rem' }}>
          {submitting ? 'Submitting Feedback...' : 'Submit Feedback'}
        </button>
      </section>
    </main>
  );
}
