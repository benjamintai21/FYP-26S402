import { useState } from 'react';
import { METRIC_FIELDS } from '../../entities/constants';

export default function MetricForm({
  onSubmit,
  loading,
  initial = { sleep: 6.5, heartRate: 72, steps: 7500, fatigue: 5 },
  initialWeight = '',
  recommendedIntake = null,
  loadingMessage = 'Analyzing with XAI Engine...',
  title = 'Daily Health Check-In',
  subtitle = 'Record your daily biometric signals',
  submitLabel = 'Generate Personalized Plan',
}) {
  const [metrics, setMetrics] = useState({
    ...initial,
    weightKg: initialWeight !== '' && initialWeight != null ? String(initialWeight) : '',
    calorieIntake: '',
  });

  const handleChange = (e) => {
    const { name, value } = e.target;
    setMetrics((prev) => ({ ...prev, [name]: parseFloat(value) }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    const payload = {
      sleep: metrics.sleep,
      heartRate: metrics.heartRate,
      steps: metrics.steps,
      fatigue: metrics.fatigue,
    };
    if (metrics.weightKg !== '' && !Number.isNaN(Number(metrics.weightKg))) {
      payload.weightKg = Number(metrics.weightKg);
    }
    if (metrics.calorieIntake !== '' && !Number.isNaN(Number(metrics.calorieIntake))) {
      payload.calorieIntake = Number(metrics.calorieIntake);
    }
    onSubmit(payload);
  };

  return (
    <section className="card form-card">
      <div className="card-header">
        <h2>{title}</h2>
        <span className="sub-text">{subtitle}</span>
      </div>
      <form onSubmit={handleSubmit}>
        {METRIC_FIELDS.map((f) => (
          <div className="form-group" key={f.name}>
            <label htmlFor={f.name}>
              {f.label}:{' '}
              <strong>
                {f.name === 'steps' ? metrics.steps.toLocaleString() : metrics[f.name]} {f.unit}
              </strong>
            </label>
            <input
              id={f.name}
              type="range"
              name={f.name}
              min={f.min}
              max={f.max}
              step={f.step}
              value={metrics[f.name]}
              onChange={handleChange}
            />
          </div>
        ))}

        {/* Optional Adaptive Metabolism Inputs */}
        <div
          style={{
            marginTop: '1rem',
            marginBottom: '1.1rem',
            padding: '0.85rem 1rem',
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: '10px',
          }}
        >
          <div style={{ fontSize: '0.82rem', fontWeight: 700, color: '#0f172a', marginBottom: '0.2rem' }}>
            Optional: Weight & Calorie Intake (For Adaptive Metabolism)
          </div>
          <p className="sub-text" style={{ fontSize: '0.76rem', margin: '0 0 0.75rem 0' }}>
            Logging body weight and daily calories alongside check-ins lets Healthy360 calibrate your true personal metabolism over 7–14 days.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.75rem' }}>
            <div className="form-group" style={{ margin: 0 }}>
              <label htmlFor="checkin-weight" style={{ fontSize: '0.82rem' }}>Body Weight (kg)</label>
              <input
                id="checkin-weight"
                type="number"
                step="0.1"
                min="30"
                max="250"
                placeholder="e.g. 70.5"
                value={metrics.weightKg}
                onChange={(e) => setMetrics((prev) => ({ ...prev, weightKg: e.target.value }))}
              />
            </div>
            <div className="form-group" style={{ margin: 0 }}>
              <label htmlFor="checkin-calories" style={{ fontSize: '0.82rem' }}>
                Daily Calorie Intake (kcal)
              </label>
              <input
                id="checkin-calories"
                type="number"
                min="500"
                max="10000"
                placeholder={recommendedIntake ? `Target: ~${recommendedIntake}` : 'e.g. 2100'}
                value={metrics.calorieIntake}
                onChange={(e) => setMetrics((prev) => ({ ...prev, calorieIntake: e.target.value }))}
              />
            </div>
          </div>
        </div>

        <button type="submit" className="submit-btn" disabled={loading}>
          {loading ? loadingMessage : submitLabel}
        </button>
      </form>
    </section>
  );
}
