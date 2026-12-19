import { Link } from 'react-router-dom';
import { useWorkout } from '../../controls/context/WorkoutContext';
import { isNativeApp } from '../../controls/platform';
import Icon from './Icon';

export default function RecommendationCard({ recommendation, explanation, recommendationId, planLevel = 0, safetyGuardrails = null }) {
  const { openTrackerPreview } = useWorkout();
  const nativeApp = isNativeApp();

  const handleStartRecommendedSession = () => {
    const recText = recommendation || '';
    let modality = 'walking';
    let intensity = 'light';
    let duration = 30;
    let targetRpeCap = 4;

    if (recText.includes('Walk') || planLevel === 0) {
      modality = 'walking';
      intensity = 'light';
      duration = 30;
      targetRpeCap = 4;
    } else if (recText.includes('Cardio') || recText.includes('Tempo') || planLevel === 1) {
      modality = 'running';
      intensity = 'moderate';
      duration = 40;
      targetRpeCap = 7;
    } else if (recText.includes('High-Intensity') || recText.includes('Interval') || planLevel === 2) {
      modality = 'hiit';
      intensity = 'vigorous';
      duration = 25;
      targetRpeCap = 10;
    }

    openTrackerPreview(modality, intensity, {
      title: recommendation,
      targetDuration: duration,
      targetRpeCap,
      planLevel,
      recommendationId,
    });
  };

  return (
    <section className="card rec-card">
      <h2 className="rec-title">{recommendation}</h2>
      <div className="rec-explanation">
        <strong>Why this plan? </strong>
        <span>{explanation}</span>
      </div>

      {safetyGuardrails?.has_precautions && (
        <div
          style={{
            marginTop: '0.85rem',
            padding: '0.8rem 0.95rem',
            borderRadius: '10px',
            background: '#fff7ed',
            border: '1px solid #fdba74',
            fontSize: '0.84rem',
            color: '#7c2d12',
          }}
        >
          <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.35rem' }}>
            <Icon name="shield" size={15} /> Active Non-Clinical Safety Guardrail
            {safetyGuardrails.was_capped && (
              <span style={{ background: '#ea580c', color: '#ffffff', fontSize: '0.68rem', padding: '0.1rem 0.45rem', borderRadius: '999px' }}>
                INTENSITY CAPPED
              </span>
            )}
          </div>
          {safetyGuardrails.summary_notice && <div style={{ marginBottom: '0.35rem' }}>{safetyGuardrails.summary_notice}</div>}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', marginBottom: '0.35rem' }}>
            {(safetyGuardrails.active_conditions || []).map((cond) => (
              <span
                key={cond.code}
                style={{ background: '#ffffff', border: '1px solid #fed7aa', color: '#9a3412', padding: '0.15rem 0.5rem', borderRadius: '999px', fontSize: '0.74rem', fontWeight: 600 }}
              >
                {cond.label} (Max Zone {cond.maxHrZone})
              </span>
            ))}
          </div>
          <div style={{ fontSize: '0.74rem', color: '#9a3412' }}>{safetyGuardrails.non_clinical_disclaimer}</div>
        </div>
      )}

      <div style={{ marginTop: '1rem', marginBottom: '0.5rem' }}>
        {nativeApp ? (
          <button
            type="button"
            className="submit-btn"
            onClick={handleStartRecommendedSession}
            style={{
              fontWeight: 700,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.5rem',
              width: '100%',
              padding: '0.75rem 1.25rem',
            }}
          >
            <Icon name="play" size={16} /> Start Recommended Session (Pre-Filled)
          </button>
        ) : (
          <Link
            to="/log"
            className="submit-btn"
            style={{
              fontWeight: 700,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.5rem',
              width: '100%',
              padding: '0.75rem 1.25rem',
              textDecoration: 'none',
              boxSizing: 'border-box',
            }}
          >
            <Icon name="activity" size={16} /> Log or Upload Session
          </Link>
        )}
      </div>

      <div className="disclaimer-note">
        Non-Clinical Lifestyle Guidance • Based on daily physiological recovery variance
      </div>
    </section>
  );
}
