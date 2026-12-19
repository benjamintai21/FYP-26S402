import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { getProfile, updateProfile } from '../api';
import Icon from '../components/Icon';

const AGE_BRACKETS = ['18-29', '30-44', '45-59', '60+'];
const ACTIVITY_LEVELS = [
  { id: 'sedentary', label: 'Sedentary (Desk work, minimal exercise)' },
  { id: 'light', label: 'Lightly Active (1-2 light workouts/wk)' },
  { id: 'moderate', label: 'Moderately Active (3-4 workouts or 7k+ steps/day)' },
  { id: 'very_active', label: 'Very Active (5+ intense workouts or physical job)' },
];

const DEFAULT_MEDICAL_CONDITIONS = [
  { code: 'diabetes', label: 'Diabetes (Type 1 / Type 2)', category: 'Metabolic', maxHrZone: 3, guidance: 'Steady-state aerobic pacing (Zone 2–3); caps aggressive deficit at -250 kcal/day.' },
  { code: 'hypertension', label: 'Hypertension (High Blood Pressure)', category: 'Cardiovascular', maxHrZone: 3, guidance: 'Caps automated intensity at Moderate Cardio (Zone 2–3) to avoid abrupt HR/BP spikes.' },
  { code: 'asthma', label: 'Asthma / Respiratory Sensitivity', category: 'Respiratory', maxHrZone: 3, guidance: 'Gradual warm-up and paced breathing; avoids abrupt all-out sprints.' },
  { code: 'joint_mobility', label: 'Joint, Knee, or Back Sensitivity', category: 'Musculoskeletal', maxHrZone: 3, guidance: 'Prioritizes low-impact cycling, yoga, and flat walking over high-impact intervals.' },
  { code: 'cardiac_history', label: 'Cardiac History / Heart Precaution', category: 'High Precaution', maxHrZone: 2, guidance: 'Strictly caps automated output at Active Recovery (Zone 1–2) & pauses calorie deficit.' },
  { code: 'pregnancy_postpartum', label: 'Pregnancy / Postpartum Recovery', category: 'Maternal Wellness', maxHrZone: 2, guidance: 'Conversational Zone 1–2 pacing and pauses calorie-deficit targets automatically.' },
];

export default function ProfileEditPage() {
  const { user, refreshUser } = useApp();
  const navigate = useNavigate();
  const isBusiness = user?.role === 'business';

  // Identity state
  const [displayName, setDisplayName] = useState(user?.displayName || user?.profile?.display_name || user?.name || '');
  const [fullName, setFullName] = useState(user?.name || '');
  const [businessName, setBusinessName] = useState(user?.businessName || user?.name || '');
  const [businessCategory, setBusinessCategory] = useState(user?.businessCategory || 'Fitness Studio');
  const [businessLocation, setBusinessLocation] = useState(user?.businessLocation || '');
  const [businessContact, setBusinessContact] = useState(user?.businessContact || '');
  const [businessDescription, setBusinessDescription] = useState(user?.businessDescription || '');

  // Demographic & Biometric state
  const [ageBracket, setAgeBracket] = useState(user?.ageBracket || '30-44');
  const [activityLevel, setActivityLevel] = useState(user?.activityLevel || 'moderate');
  const [weightKg, setWeightKg] = useState(user?.bodyMetrics?.weightKg ?? 70);
  const [heightCm, setHeightCm] = useState(user?.bodyMetrics?.heightCm ?? 170);
  const [sex, setSex] = useState(user?.bodyMetrics?.sex || 'other');
  const [ageYears, setAgeYears] = useState(user?.bodyMetrics?.ageYears ?? 36);
  const [calorieGoalMode, setCalorieGoalMode] = useState(user?.bodyMetrics?.calorieGoalMode || 'maintain');
  const [sleep, setSleep] = useState(user?.baseline?.sleep || 7.5);
  const [heartRate, setHeartRate] = useState(user?.baseline?.heartRate || 70);
  const [steps, setSteps] = useState(user?.baseline?.steps || 8000);
  const [fatigue, setFatigue] = useState(user?.baseline?.fatigue || 4.0);
  const [medicalConditions, setMedicalConditions] = useState(Array.isArray(user?.medicalConditions) ? user.medicalConditions : []);
  const [precautionNotes, setPrecautionNotes] = useState(user?.precautionNotes || '');
  const [conditionsCatalog, setConditionsCatalog] = useState(user?.healthPrecautionsMeta?.catalog || DEFAULT_MEDICAL_CONDITIONS);

  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    getProfile()
      .then((result) => {
        if (!active) return;
        const u = result.user || {};
        setDisplayName(u.displayName || u.display_name || u.name || '');
        setFullName(u.name || '');
        if (u.businessName || u.name) setBusinessName(u.businessName || u.name || '');
        if (u.businessCategory !== undefined) setBusinessCategory(u.businessCategory || 'Fitness Studio');
        if (u.businessLocation !== undefined) setBusinessLocation(u.businessLocation || '');
        if (u.businessContact !== undefined) setBusinessContact(u.businessContact || '');
        if (u.businessDescription !== undefined) setBusinessDescription(u.businessDescription || '');
        if (u.ageBracket) setAgeBracket(u.ageBracket);
        if (u.activityLevel) setActivityLevel(u.activityLevel);
        if (u.bodyMetrics) {
          if (u.bodyMetrics.weightKg != null) setWeightKg(u.bodyMetrics.weightKg);
          if (u.bodyMetrics.heightCm != null) setHeightCm(u.bodyMetrics.heightCm);
          if (u.bodyMetrics.sex) setSex(u.bodyMetrics.sex);
          if (u.bodyMetrics.ageYears != null) setAgeYears(u.bodyMetrics.ageYears);
          if (u.bodyMetrics.calorieGoalMode) setCalorieGoalMode(u.bodyMetrics.calorieGoalMode);
        }
        if (u.baseline) {
          if (u.baseline.sleep != null) setSleep(u.baseline.sleep);
          if (u.baseline.heartRate != null) setHeartRate(u.baseline.heartRate);
          if (u.baseline.steps != null) setSteps(u.baseline.steps);
          if (u.baseline.fatigue != null) setFatigue(u.baseline.fatigue);
        }
        if (Array.isArray(u.medicalConditions)) setMedicalConditions(u.medicalConditions);
        if (typeof u.precautionNotes === 'string') setPrecautionNotes(u.precautionNotes);
        if (Array.isArray(u.healthPrecautionsMeta?.catalog) && u.healthPrecautionsMeta.catalog.length > 0) {
          setConditionsCatalog(u.healthPrecautionsMeta.catalog);
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setMessage('');
    setBusy(true);

    try {
      const payload = isBusiness
        ? {
            displayName: businessName,
            businessName,
            businessCategory,
            businessLocation,
            businessContact,
            businessDescription,
          }
        : {
            displayName: displayName.trim(),
            name: fullName.trim(),
            ageBracket,
            activityLevel,
            bodyMetrics: {
              weightKg: parseFloat(weightKg),
              heightCm: parseFloat(heightCm),
              sex,
              ageYears: parseInt(ageYears, 10),
              calorieGoalMode,
            },
            baseline: {
              sleep: parseFloat(sleep),
              heartRate: parseInt(heartRate, 10),
              steps: parseInt(steps, 10),
              fatigue: parseFloat(fatigue),
            },
            medicalConditions,
            precautionNotes: precautionNotes.trim(),
          };

      await updateProfile(payload);
      setMessage(isBusiness ? 'Business profile updated successfully.' : 'Profile & biometric baselines updated successfully.');
      if (refreshUser) await refreshUser();
    } catch (err) {
      setError(err.message || 'Failed to update profile.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="dashboard-container narrow">
      <header className="page-header">
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem' }}>
          <Icon name="user" size={14} /> Profile Management
        </div>
        <h1>{isBusiness ? 'Edit Business Profile' : 'Edit Profile & Baselines'}</h1>
        <p className="sub-text">
          {isBusiness
            ? 'Update your organization, studio, or brand name visible to members.'
            : 'Update your display name, personal details, and biometric baselines to keep AI recommendations accurate.'}
        </p>
      </header>

      {message && <div style={{ background: '#fff7ed', border: '1px solid #f97316', color: '#9a3412', padding: '0.75rem 1rem', borderRadius: '8px', marginBottom: '1.25rem', fontWeight: 500 }}>{message}</div>}
      {error && <div className="alert-error" role="alert" style={{ marginBottom: '1.25rem' }}>{error}</div>}

      <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
        {/* Business View */}
        {isBusiness ? (
          <section className="card">
            <h2 style={{ fontSize: '1.2rem', marginBottom: '1rem' }}>Business Information</h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="businessName">Business / Brand Name</label>
                <input
                  id="businessName"
                  type="text"
                  maxLength={150}
                  required
                  value={businessName}
                  onChange={(e) => setBusinessName(e.target.value)}
                  placeholder="e.g. Apex Fitness Studio"
                />
                <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                  This is displayed to members when browsing classes, workshops, and services.
                </span>
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="businessCategory">Category / Specialty</label>
                <select
                  id="businessCategory"
                  value={businessCategory}
                  onChange={(e) => setBusinessCategory(e.target.value)}
                >
                  <option value="Fitness Studio">Fitness Studio</option>
                  <option value="Personal Training">Personal Training</option>
                  <option value="Yoga & Mindfulness">Yoga & Mindfulness</option>
                  <option value="Nutrition & Wellness">Nutrition & Wellness</option>
                  <option value="Community Club">Community Club</option>
                </select>
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="businessLocation">Studio / Operating Location</label>
                <input
                  id="businessLocation"
                  type="text"
                  maxLength={255}
                  value={businessLocation}
                  onChange={(e) => setBusinessLocation(e.target.value)}
                  placeholder="e.g. 10 Marina Blvd, Singapore"
                />
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="businessContact">Public Contact (Phone or Email)</label>
                <input
                  id="businessContact"
                  type="text"
                  maxLength={150}
                  value={businessContact}
                  onChange={(e) => setBusinessContact(e.target.value)}
                  placeholder="e.g. hello@apexfitness.sg"
                />
              </div>
              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="businessDescription">About Your Business</label>
                <textarea
                  id="businessDescription"
                  rows={4}
                  maxLength={1000}
                  value={businessDescription}
                  onChange={(e) => setBusinessDescription(e.target.value)}
                  placeholder="Describe your classes, coaching philosophy, and facilities..."
                />
              </div>
            </div>
          </section>
        ) : (
          /* Member View: Identity + Biometrics */
          <>
            {/* Account & Identity Section */}
            <section className="card">
              <h2 style={{ fontSize: '1.2rem', marginBottom: '0.5rem' }}>Personal Identity</h2>
              <p className="sub-text" style={{ fontSize: '0.85rem', marginBottom: '1rem' }}>
                Manage how your name appears in community challenges, feedback, and invoices.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="displayName">Community Display Name</label>
                  <input
                    id="displayName"
                    type="text"
                    maxLength={100}
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="e.g. RachelL_SG"
                  />
                  <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                    Visible on challenge leaderboards and public reviews. Keeps your real name private.
                  </span>
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="fullName">Full Legal Name</label>
                  <input
                    id="fullName"
                    type="text"
                    maxLength={255}
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g. Rachel Lim"
                  />
                  <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                    Used on payment receipts and account administration. Not shared publicly.
                  </span>
                </div>
              </div>
            </section>

            {/* Demographic & Fairness Calibration */}
            <section className="card">
              <h2 style={{ fontSize: '1.2rem', marginBottom: '0.5rem' }}>Demographic Calibration</h2>
              <p className="sub-text" style={{ fontSize: '0.85rem', marginBottom: '1rem' }}>
                Used by Fairlearn to audit algorithmic fairness and demographic parity across user age cohorts.
              </p>
              <div className="stats-2col-grid">
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="ageBracket">Age Bracket</label>
                  <select id="ageBracket" value={ageBracket} onChange={(e) => setAgeBracket(e.target.value)}>
                    {AGE_BRACKETS.map((a) => <option key={a} value={a}>{a}</option>)}
                  </select>
                </div>
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="activityLevel">Typical Activity Level</label>
                  <select id="activityLevel" value={activityLevel} onChange={(e) => setActivityLevel(e.target.value)}>
                    {ACTIVITY_LEVELS.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
                  </select>
                </div>
              </div>
            </section>

            {/* Body Physiology & Metabolic Goal */}
            <section className="card">
              <h2 style={{ fontSize: '1.2rem', marginBottom: '0.5rem' }}>Body Physiology & Calorie Calibration</h2>
              <p className="sub-text" style={{ fontSize: '0.85rem', marginBottom: '1rem' }}>
                Powers your Mifflin–St Jeor BMR, Karvonen heart-rate zones, and weight-calibrated exercise calorie burn (instead of a generic 70 kg average).
              </p>
              <div className="stats-2col-grid">
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="weightKg">Weight (kg)</label>
                  <input id="weightKg" type="number" step="0.1" min="30" max="250" required value={weightKg} onChange={(e) => setWeightKg(e.target.value)} />
                </div>
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="heightCm">Height (cm)</label>
                  <input id="heightCm" type="number" step="0.5" min="100" max="240" required value={heightCm} onChange={(e) => setHeightCm(e.target.value)} />
                </div>
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="ageYears">Exact Age (years)</label>
                  <input id="ageYears" type="number" min="16" max="100" required value={ageYears} onChange={(e) => setAgeYears(e.target.value)} />
                </div>
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="sex">Biological Sex (for BMR / HR equation)</label>
                  <select id="sex" value={sex} onChange={(e) => setSex(e.target.value)}>
                    <option value="other">Neutral Midpoint</option>
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                  </select>
                </div>
                <div className="form-group" style={{ margin: 0, gridColumn: '1 / -1' }}>
                  <label htmlFor="calorieGoalMode">Energy Balance Goal</label>
                  <select id="calorieGoalMode" value={calorieGoalMode} onChange={(e) => setCalorieGoalMode(e.target.value)}>
                    <option value="maintain">Maintain Weight & Recovery Balance (TDEE ± 0 kcal)</option>
                    <option value="mild_deficit">Gradual Fat Loss (-350 kcal/day, safely floored ≥ 95% BMR)</option>
                    <option value="lean_surplus">Lean Muscle & Performance (+250 kcal/day)</option>
                  </select>
                </div>
              </div>
            </section>

            {/* Biometric Baselines Section */}
            <section className="card">
              <h2 style={{ fontSize: '1.2rem', marginBottom: '0.5rem' }}>Biometric Pacing Baselines</h2>
              <p className="sub-text" style={{ fontSize: '0.85rem', marginBottom: '1.25rem' }}>
                The XGBoost and TreeSHAP pacing models evaluate your daily logs relative to these personal baselines. Update them as your fitness or recovery capacity evolves.
              </p>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
                <div className="form-group" style={{ margin: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                    <label style={{ fontWeight: 600 }}>Target Nightly Sleep</label>
                    <span style={{ fontWeight: 700, color: '#ea580c' }}>{sleep} hours</span>
                  </div>
                  <input
                    type="range"
                    min="3.0"
                    max="12.0"
                    step="0.5"
                    value={sleep}
                    onChange={(e) => setSleep(parseFloat(e.target.value))}
                  />
                  <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                    Allowed range: 3.0 to 12.0 hours. Reference benchmark: 7.0 - 8.0 hrs.
                  </span>
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                    <label style={{ fontWeight: 600 }}>Baseline Resting Heart Rate</label>
                    <span style={{ fontWeight: 700, color: '#ea580c' }}>{heartRate} bpm</span>
                  </div>
                  <input
                    type="range"
                    min="45"
                    max="110"
                    step="1"
                    value={heartRate}
                    onChange={(e) => setHeartRate(parseInt(e.target.value, 10))}
                  />
                  <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                    Normal adult resting range: 55 - 75 bpm. Update when aerobic conditioning lowers your resting HR.
                  </span>
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                    <label style={{ fontWeight: 600 }}>Baseline Daily Steps</label>
                    <span style={{ fontWeight: 700, color: '#ea580c' }}>{Number(steps).toLocaleString()} steps</span>
                  </div>
                  <input
                    type="range"
                    min="1000"
                    max="20000"
                    step="500"
                    value={steps}
                    onChange={(e) => setSteps(parseInt(e.target.value, 10))}
                  />
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                    <label style={{ fontWeight: 600 }}>Typical Baseline Fatigue</label>
                    <span style={{ fontWeight: 700, color: '#ea580c' }}>{fatigue} / 10</span>
                  </div>
                  <input
                    type="range"
                    min="1.0"
                    max="10.0"
                    step="0.5"
                    value={fatigue}
                    onChange={(e) => setFatigue(parseFloat(e.target.value))}
                  />
                  <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                    Scale of 1 (Fully Energized) to 10 (Severely Fatigued).
                  </span>
                </div>
              </div>
            </section>

            {/* Tier-1 Confidential Health Precautions & Safety Guardrails */}
            <section className="card" style={{ border: '1.5px solid #fed7aa' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.45rem' }}>
                <h2 style={{ fontSize: '1.2rem', margin: 0, display: 'inline-flex', alignItems: 'center', gap: '0.45rem' }}>
                  <Icon name="shield" size={18} /> Health Precautions &amp; Safety Guardrails
                </h2>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', background: '#0b1b34', color: '#fdba74', padding: '0.2rem 0.65rem', borderRadius: '999px', fontSize: '0.72rem', fontWeight: 700 }}>
                  <Icon name="lock" size={12} /> PDPA Tier-1 Encrypted Vault
                </span>
              </div>
              <p className="sub-text" style={{ fontSize: '0.84rem', marginBottom: '1rem' }}>
                Optional self-reported lifestyle precautions. Stored encrypted at rest (Fernet AES-128 + HMAC-SHA256) in an isolated table linked only to your pseudonym token — never visible to business partners or admins. Used strictly to apply conservative non-clinical intensity and calorie guardrails.
              </p>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.75rem', marginBottom: '1rem' }}>
                {conditionsCatalog.map((item) => {
                  const checked = medicalConditions.includes(item.code);
                  return (
                    <label
                      key={item.code}
                      style={{
                        display: 'flex',
                        alignItems: 'flex-start',
                        gap: '0.6rem',
                        padding: '0.75rem',
                        borderRadius: '10px',
                        border: checked ? '1.5px solid #f97316' : '1px solid #e2e8f0',
                        background: checked ? '#fff7ed' : '#f8fafc',
                        cursor: 'pointer',
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          setMedicalConditions((prev) => (
                            prev.includes(item.code)
                              ? prev.filter((c) => c !== item.code)
                              : [...prev, item.code]
                          ));
                        }}
                        style={{ marginTop: '0.2rem', width: 'auto' }}
                      />
                      <div style={{ fontSize: '0.83rem', lineHeight: 1.4 }}>
                        <div style={{ fontWeight: 700, color: '#0f172a' }}>{item.label}</div>
                        <div style={{ fontSize: '0.74rem', color: '#9a3412', fontWeight: 600 }}>
                          {item.category} · Max Zone {item.maxHrZone}
                        </div>
                        <div style={{ fontSize: '0.76rem', color: '#475569', marginTop: '0.2rem' }}>{item.guidance}</div>
                      </div>
                    </label>
                  );
                })}
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label htmlFor="precautionNotes">Personal Precaution Note (Optional, Encrypted)</label>
                <input
                  id="precautionNotes"
                  type="text"
                  maxLength={300}
                  value={precautionNotes}
                  onChange={(e) => setPrecautionNotes(e.target.value)}
                  placeholder="e.g. Prefer morning low-impact sessions; following doctor's glucose check routine"
                />
                <span className="sub-text" style={{ fontSize: '0.75rem' }}>
                  Non-clinical lifestyle safety guardrails only. Healthy360 does not provide medical diagnoses or prescriptions.
                </span>
              </div>
            </section>
          </>
        )}

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <button
            className="submit-btn"
            type="submit"
            disabled={busy}
            style={{ padding: '0.75rem 2rem', fontSize: '1rem', fontWeight: 600 }}
          >
            {busy ? 'Saving Changes...' : 'Save Profile & Baselines'}
          </button>
          <button
            type="button"
            className="btn-outline"
            onClick={() => navigate('/profile')}
            style={{ padding: '0.75rem 1.5rem', fontSize: '0.95rem' }}
          >
            Back to Profile
          </button>
        </div>
      </form>
    </main>
  );
}
