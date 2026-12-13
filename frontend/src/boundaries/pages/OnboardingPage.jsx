import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useApp } from '../../controls/context/AppContext';
import { isNativeApp } from '../../controls/platform';
import { assessOnboarding, getPublicPlans, saveOnboarding, updateSubscription } from '../api';
import Icon from '../components/Icon';

const OBJECTIVES = [
  {
    id: 'energy',
    title: 'Build Sustainable Energy',
    desc: 'Eliminate afternoon energy crashes and maintain alert focus throughout the day.',
    icon: 'activity',
  },
  {
    id: 'pacing',
    title: 'Optimize Workout Pacing',
    desc: 'Prevent overtraining with data-backed exertion guidance so every workout counts.',
    icon: 'compass',
  },
  {
    id: 'sleep',
    title: 'Improve Sleep & Recovery',
    desc: 'Balance exertion with deep rest, lowering resting heart rate and waking up restored.',
    icon: 'sparkles',
  },
  {
    id: 'habits',
    title: 'Build Daily Habit Consistency',
    desc: 'Hit consistent step and active-minute goals without extreme or unsustainable diets.',
    icon: 'target',
  },
  {
    id: 'fatigue',
    title: 'Manage Fatigue & Stress',
    desc: 'Understand how nervous system stress impacts recovery and pace yourself effectively.',
    icon: 'shield',
  },
];

const MOTIVATIONS = [
  'I want vibrant, sustained energy for my family, work, and personal hobbies.',
  'I have hit a fitness plateau and need smarter recovery pacing, not just more fatigue.',
  'I feel burnt out from chronic work stress and want balance between output and rest.',
  'I want transparent, explainable data guidance instead of generic fitness advice.',
];

const WORKOUT_TYPES = [
  'Walking & Light Aerobic',
  'Strength & Calisthenics',
  'Yoga & Flexibility',
  'Cycling & Outdoor Cardio',
];

const AGE_BRACKETS = ['18-29', '30-44', '45-59', '60+'];
const ACTIVITY_LEVELS = [
  { id: 'sedentary', label: 'Sedentary (Desk work, minimal exercise)' },
  { id: 'light', label: 'Lightly Active (1-2 light walks or sessions/wk)' },
  { id: 'moderate', label: 'Moderately Active (3-4 workouts or 7k+ steps/day)' },
  { id: 'very_active', label: 'Very Active (5+ intense workouts or physical job)' },
];

const CORE_PLAN_FEATURES = [
  'Daily XGBoost pacing & recovery recommendations',
  'TreeSHAP driver breakdown & plain-English rationale',
  'Daily check-ins, workout logging & fitness goals',
  '2 free AI workout or meal plans per month',
];

const PLUS_PLAN_FEATURES = [
  'Everything in Healthy360 Core',
  'Unlimited workout & meal plan generators',
  'Multi-scenario What-If recourse explorer',
  'AI goal insights & expert wellness library',
];

export default function OnboardingPage() {
  const { user, register, login, refreshUser, completeOnboarding } = useApp();
  const navigate = useNavigate();
  const nativeApp = isNativeApp();

  // Phase: 'questionnaire' | 'generating' | 'results'
  const [phase, setPhase] = useState('questionnaire');
  const [step, setStep] = useState(1);

  // Questionnaire Data
  const [objective, setObjective] = useState(OBJECTIVES[0].title);
  const [dailyStepsGoal, setDailyStepsGoal] = useState(8000);
  const [sleepHoursGoal, setSleepHoursGoal] = useState(7.5);
  const [workoutType, setWorkoutType] = useState(WORKOUT_TYPES[0]);
  const [availableMinutes, setAvailableMinutes] = useState(30);

  const [motivation, setMotivation] = useState(MOTIVATIONS[0]);
  const [customMotivation, setCustomMotivation] = useState('');

  const [ageBracket, setAgeBracket] = useState(user?.ageBracket || '30-44');
  const [activityLevel, setActivityLevel] = useState(user?.activityLevel || 'moderate');
  const [weightKg, setWeightKg] = useState(user?.bodyMetrics?.weightKg ?? 70);
  const [heightCm, setHeightCm] = useState(user?.bodyMetrics?.heightCm ?? 170);
  const [sex, setSex] = useState(user?.bodyMetrics?.sex || 'other');
  const [ageYears, setAgeYears] = useState(user?.bodyMetrics?.ageYears ?? 36);
  const [calorieGoalMode, setCalorieGoalMode] = useState(user?.bodyMetrics?.calorieGoalMode || 'maintain');
  const [baselineSleep, setBaselineSleep] = useState(7.0);
  const [baselineHeartRate, setBaselineHeartRate] = useState(70);
  const [baselineSteps, setBaselineSteps] = useState(7500);

  // Scale of 1 to 5 metrics
  const [energyRating, setEnergyRating] = useState(3);
  const [stressRating, setStressRating] = useState(3);
  const [consistencyRating, setConsistencyRating] = useState(3);
  const [recoveryRating, setRecoveryRating] = useState(3);

  // Generation & Results state
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generationStageText, setGenerationStageText] = useState('Calibrating XGBoost pacing engine...');
  const [planResult, setPlanResult] = useState(null);
  const [error, setError] = useState(null);

  // Unlock / Checkout modal & inputs
  const [unlockMode, setUnlockMode] = useState('free'); // 'free' or 'plus'
  const [showLoggedInCheckout, setShowLoggedInCheckout] = useState(false);
  const [billingCycle, setBillingCycle] = useState('annual');
  const [plusPlanPricing, setPlusPlanPricing] = useState({
    monthly: 9.90,
    annual: 95.00,
    savings: 'Save 20%',
    currency: 'SGD',
  });

  useEffect(() => {
    let active = true;
    getPublicPlans()
      .then((res) => {
        if (!active) return;
        const p = (res?.plans || []).find((item) => item.tierCode === 'premium');
        if (p) {
          setPlusPlanPricing({
            monthly: p.priceMonthly ?? 9.90,
            annual: p.priceAnnual ?? p.annualPrice ?? 95.00,
            savings: p.annualSavings || '',
            currency: p.currency || 'SGD',
          });
        }
      })
      .catch(() => {});
    return () => { active = false; };
  }, []);
  const [regName, setRegName] = useState(user?.name || '');
  const [regEmail, setRegEmail] = useState(user?.email || '');
  const [regPassword, setRegPassword] = useState('');
  const [regConsent, setRegConsent] = useState(false);
  const [authAction] = useState('register'); // 'register' or 'login'
  const [paymentMethod, setPaymentMethod] = useState('card');
  const [cardNumber, setCardNumber] = useState('4242 •••• •••• 4242');
  const [cardExpiry, setCardExpiry] = useState('12/28');
  const [cardCvc, setCardCvc] = useState('888');
  const [paymentSuccessInfo, setPaymentSuccessInfo] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [unlockError, setUnlockError] = useState('');

  // Step navigation
  const nextStep = () => {
    setError(null);
    if (step < 5) {
      setStep(step + 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else {
      triggerPlanGeneration();
    }
  };

  const prevStep = () => {
    setError(null);
    if (step > 1) {
      setStep(step - 1);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  // Trigger Plan Generation with Machine Learning
  const triggerPlanGeneration = async () => {
    setPhase('generating');
    setGenerationProgress(10);
    setGenerationStageText('Calibrating XGBoost pacing engine to your baseline...');
    setError(null);

    // Compute derived fatigue from 1-5 ratings
    const derivedFatigue = Math.round(
      Math.min(Math.max((6.0 - energyRating) * 0.9 + stressRating * 0.9 + (6.0 - recoveryRating) * 0.4, 1.0), 10.0) * 10
    ) / 10;

    const payload = {
      objective,
      motivation: customMotivation.trim() || motivation,
      goals: {
        dailySteps: Number(dailyStepsGoal),
        sleepHours: Number(sleepHoursGoal),
        workoutType,
        availableMinutes: Number(availableMinutes),
      },
      ratings: {
        energyLevel: Number(energyRating),
        stressLevel: Number(stressRating),
        habitConsistency: Number(consistencyRating),
        recoveryQuality: Number(recoveryRating),
      },
      ageBracket,
      activityLevel,
      bodyMetrics: {
        weightKg: Number(weightKg),
        heightCm: Number(heightCm),
        sex,
        ageYears: Number(ageYears),
        calorieGoalMode,
      },
      baseline: {
        sleep: Number(baselineSleep),
        heartRate: Number(baselineHeartRate),
        steps: Number(baselineSteps),
        fatigue: derivedFatigue,
      },
    };

    try {
      // Step interval animation for realistic feedback
      const timer1 = setTimeout(() => {
        setGenerationProgress(38);
        setGenerationStageText('Computing TreeSHAP impact attributions across sleep & heart rate...');
      }, 600);

      const timer2 = setTimeout(() => {
        setGenerationProgress(72);
        setGenerationStageText('Running Counterfactual recourse simulation for recovery pacing...');
      }, 1300);

      const timer3 = setTimeout(() => {
        setGenerationProgress(95);
        setGenerationStageText('Synthesizing your custom 7-day adaptive lifestyle protocol...');
      }, 1900);

      // Call the actual machine learning backend API
      const result = await assessOnboarding(payload);

      // Save baseline object to localStorage so if the user clicks external links or reloads, their quiz is saved
      localStorage.setItem('h360_pending_baseline', JSON.stringify({
        ageBracket,
        activityLevel,
        baseline: payload.baseline,
        goals: payload.goals,
      }));

      setTimeout(() => {
        setPlanResult(result);
        setGenerationProgress(100);
        setPhase('results');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }, 2300);

      return () => {
        clearTimeout(timer1);
        clearTimeout(timer2);
        clearTimeout(timer3);
      };
    } catch (err) {
      setError(err.message || 'Could not generate model plan. Please try again.');
      setPhase('questionnaire');
    }
  };

  const buildBaselinePayload = () => ({
    ageBracket,
    activityLevel,
    bodyMetrics: planResult?.calibrated_baseline?.bodyMetrics || {
      weightKg: Number(weightKg),
      heightCm: Number(heightCm),
      sex,
      ageYears: Number(ageYears),
      calorieGoalMode,
    },
    baseline: planResult?.calibrated_baseline || {
      sleep: Number(baselineSleep),
      heartRate: Number(baselineHeartRate),
      steps: Number(baselineSteps),
      fatigue: 4.0,
    },
    goals: {
      dailySteps: Number(dailyStepsGoal),
      sleepHours: Number(sleepHoursGoal),
      workoutType,
      availableMinutes: Number(availableMinutes),
    },
  });

  // Handle plan unlock / registration
  const handleUnlockPlan = async (e) => {
    e.preventDefault();
    setUnlockError('');
    setSubmitting(true);

    try {
      const baselinePayload = buildBaselinePayload();

      if (!user) {
        if (authAction === 'register') {
          if (!regName.trim() || !regEmail.trim() || !regPassword) {
            throw new Error('Please enter your name, email, and password.');
          }
          if (!regConsent) {
            throw new Error('You must accept the PDPA data processing consent to proceed.');
          }
          await register({
            name: regName.trim(),
            email: regEmail.trim(),
            password: regPassword,
            role: 'registered',
            consent: true,
          });
        } else {
          if (!regEmail.trim() || !regPassword) {
            throw new Error('Please enter your email and password.');
          }
          await login({
            email: regEmail.trim(),
            password: regPassword,
          });
        }
      }

      // If user chose Plus unlock
      if (unlockMode === 'plus') {
        await updateSubscription('start', billingCycle);
      }

      // Save onboarding baseline to persist data
      if (completeOnboarding) {
        await completeOnboarding(baselinePayload);
      } else {
        await saveOnboarding(baselinePayload);
      }

      if (refreshUser) {
        await refreshUser();
      }

      localStorage.removeItem('h360_pending_baseline');
      if (unlockMode === 'plus') {
        setPaymentSuccessInfo({ billingCycle });
      } else {
        navigate('/dashboard', {
          replace: true,
          state: { toast: 'Welcome to Healthy360! Your Core Plan is ready.' },
        });
      }
    } catch (err) {
      setUnlockError(err.message || 'Failed to complete setup. Please check your inputs.');
    } finally {
      setSubmitting(false);
    }
  };

  // If already logged in, save baseline with Core or save and upgrade to Plus
  const handleLoggedInSave = async (upgradeToPlus = false) => {
    setUnlockError('');
    if (upgradeToPlus && paymentMethod === 'card') {
      if (!cardNumber.trim() || !cardExpiry.trim() || !cardCvc.trim()) {
        setUnlockError('Please fill in your card number, expiry, and CVC.');
        return;
      }
    }
    setSubmitting(true);
    try {
      const baselinePayload = buildBaselinePayload();
      await completeOnboarding(baselinePayload);
      if (upgradeToPlus) {
        await updateSubscription('start', billingCycle);
      }
      if (refreshUser) await refreshUser();
      localStorage.removeItem('h360_pending_baseline');
      setShowLoggedInCheckout(false);
      if (upgradeToPlus) {
        setPaymentSuccessInfo({ billingCycle });
      } else {
        navigate('/dashboard', {
          replace: true,
          state: { toast: 'Your personalized Core Plan has been saved.' },
        });
      }
    } catch (err) {
      setUnlockError(err.message || 'Could not save your profile.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="dashboard-container" style={{ maxWidth: '820px', minHeight: '80vh', padding: '1.5rem 1rem' }}>
      {/* PAYMENT SUCCESS MODAL */}
      {paymentSuccessInfo && (
        <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="onboarding-payment-success-title">
          <div className="modal" style={{ maxWidth: '460px', textAlign: 'center' }}>
            <div style={{ width: '64px', height: '64px', borderRadius: '50%', background: '#dcfce7', color: '#16a34a', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 1.25rem auto' }}>
              <Icon name="check" size={34} />
            </div>
            <h2 id="onboarding-payment-success-title" style={{ marginBottom: '0.5rem' }}>
              Payment Successful!
            </h2>
            <p className="sub-text" style={{ marginBottom: '1.25rem' }}>
              Your Healthy360 Plus ({paymentSuccessInfo.billingCycle === 'annual' ? 'Annual' : 'Monthly'}) subscription is now active and your personalized plan is saved.
            </p>
            <button
              type="button"
              className="submit-btn"
              style={{ width: '100%' }}
              onClick={() => {
                setPaymentSuccessInfo(null);
                navigate('/dashboard', {
                  replace: true,
                  state: { toast: 'Payment successful! Healthy360 Plus is now active.' },
                });
              }}
            >
              Go to Home Screen
            </button>
          </div>
        </div>
      )}

      {/* PHASE 2: GENERATING ANIMATION */}
      {phase === 'generating' && (
        <div style={{ textAlign: 'center', padding: '4rem 1rem', maxWidth: '580px', margin: '0 auto' }}>
          <div style={{ position: 'relative', width: '120px', height: '120px', margin: '0 auto 2rem auto', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <div style={{ width: '100%', height: '100%', borderRadius: '50%', border: '6px solid #e5e7eb', borderTopColor: '#f97316', animation: 'spin 1.2s linear infinite' }} />
            <span style={{ position: 'absolute', fontSize: '1.4rem', fontWeight: 700, color: '#111827' }}>
              {generationProgress}%
            </span>
          </div>

          <h2 style={{ fontSize: '1.8rem', marginBottom: '0.75rem' }}>Generating Your Personalized Plan</h2>
          <p className="sub-text" style={{ fontSize: '1.05rem', minHeight: '3rem', color: '#4b5563' }}>
            {generationStageText}
          </p>

          <div style={{ background: '#f3f4f6', borderRadius: '999px', height: '10px', width: '100%', overflow: 'hidden', margin: '1.5rem 0' }}>
            <div
              style={{
                background: '#f97316',
                height: '100%',
                width: `${generationProgress}%`,
                transition: 'width 0.4s ease',
              }}
            />
          </div>

          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.35rem 0.85rem', borderRadius: '999px', fontSize: '0.82rem', fontWeight: 600 }}>
            <Icon name="shield" size={15} /> Non-clinical XGBoost Classifier + TreeSHAP Explainability
          </div>
        </div>
      )}

      {/* PHASE 1: QUESTIONNAIRE */}
      {phase === 'questionnaire' && (
        <div>
          {/* Header & Stepper */}
          <header style={{ textAlign: 'center', marginBottom: '2rem' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.25rem 0.75rem', borderRadius: '999px', fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.5rem' }}>
              <Icon name="sparkles" size={14} /> Personalized AI Health Calibration
            </div>
            {user && !user.onboarded && (
              <div style={{ background: '#fff7ed', border: '1px solid #fed7aa', color: '#166534', padding: '0.6rem 1rem', borderRadius: '10px', fontSize: '0.85rem', fontWeight: 600, maxWidth: '580px', margin: '0.35rem auto 0.75rem auto' }}>
                Welcome{user.name ? `, ${user.name}` : ''}! Complete this quick 5-step lifestyle &amp; physiology setup to unlock your personalized dashboard.
              </div>
            )}
            <h1 style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>
              {step === 1 && 'What are you trying to achieve?'}
              {step === 2 && 'What are your core targets?'}
              {step === 3 && 'Why is this important to you?'}
              {step === 4 && 'Your biometric baseline'}
              {step === 5 && 'Rate your current daily state'}
            </h1>
            <p className="sub-text" style={{ fontSize: '1rem', margin: 0 }}>
              {step === 1 && 'Select your primary wellness and energy focus for today.'}
              {step === 2 && 'Set targets for steps, sleep, and workout preferences.'}
              {step === 3 && 'Connecting with your deeper motivation helps reinforce habit adherence.'}
              {step === 4 && 'Provide your typical daily numbers to calibrate the XGBoost model.'}
              {step === 5 && 'On a scale of 1 to 5, assess your energy, stress, and recovery.'}
            </p>

            {/* Stepper Progress Bar */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem', marginTop: '1.5rem' }}>
              {[1, 2, 3, 4, 5].map((s) => (
                <div
                  key={s}
                  style={{
                    height: '6px',
                    width: '50px',
                    borderRadius: '999px',
                    background: s <= step ? '#f97316' : '#e5e7eb',
                    transition: 'background 0.2s ease',
                  }}
                />
              ))}
            </div>
            <div style={{ fontSize: '0.8rem', color: '#6b7280', marginTop: '0.4rem', fontWeight: 500 }}>
              Step {step} of 5
            </div>
            {nativeApp && !user && (
              <div style={{ marginTop: '0.85rem' }}>
                <Link
                  to="/login"
                  className="btn-outline"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', padding: '0.45rem 1rem', fontSize: '0.85rem', textDecoration: 'none' }}
                >
                  I already have an account →
                </Link>
              </div>
            )}
          </header>

          {error && <div className="alert-error" role="alert" style={{ marginBottom: '1.5rem' }}>{error}</div>}

          {/* STEP 1: OBJECTIVE */}
          {step === 1 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
              {OBJECTIVES.map((item) => {
                const isSelected = objective === item.title;
                return (
                  <div
                    key={item.id}
                    onClick={() => setObjective(item.title)}
                    style={{
                      padding: '1.25rem',
                      borderRadius: '12px',
                      border: `2px solid ${isSelected ? '#f97316' : '#e5e7eb'}`,
                      background: isSelected ? '#fff7ed' : '#ffffff',
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '1rem',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <div style={{ width: '42px', height: '42px', borderRadius: '10px', background: isSelected ? '#f97316' : '#f3f4f6', color: isSelected ? '#ffffff' : '#374151', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                      <Icon name={item.icon} size={22} />
                    </div>
                    <div style={{ flex: 1 }}>
                      <h3 style={{ margin: '0 0 0.2rem 0', fontSize: '1.05rem', color: '#111827' }}>{item.title}</h3>
                      <p className="sub-text" style={{ margin: 0, fontSize: '0.9rem' }}>{item.desc}</p>
                    </div>
                    <div style={{ width: '22px', height: '22px', borderRadius: '50%', border: `2px solid ${isSelected ? '#f97316' : '#d1d5db'}`, background: isSelected ? '#f97316' : '#ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ffffff' }}>
                      {isSelected && <Icon name="check" size={14} />}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* STEP 2: TARGET GOALS */}
          {step === 2 && (
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
              <div>
                <label style={{ display: 'block', fontWeight: 600, marginBottom: '0.5rem' }}>
                  Daily Step Target: <span style={{ color: '#ea580c' }}>{Number(dailyStepsGoal).toLocaleString()} steps</span>
                </label>
                <div className="stats-2col-grid">
                  {[6000, 8000, 10000, 12000].map((s) => (
                    <button
                      key={s}
                      type="button"
                      style={{
                        padding: '0.65rem',
                        borderRadius: '8px',
                        border: `1.5px solid ${dailyStepsGoal === s ? '#f97316' : '#d1d5db'}`,
                        background: dailyStepsGoal === s ? '#fff7ed' : '#ffffff',
                        color: dailyStepsGoal === s ? '#9a3412' : '#374151',
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                      onClick={() => setDailyStepsGoal(s)}
                    >
                      {s.toLocaleString()} steps
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontWeight: 600, marginBottom: '0.5rem' }}>
                  Nightly Sleep Target: <span style={{ color: '#ea580c' }}>{sleepHoursGoal} hours</span>
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                  {[6.5, 7.0, 7.5, 8.0, 8.5].map((h) => (
                    <button
                      key={h}
                      type="button"
                      style={{
                        flex: '1 1 calc(33.333% - 0.5rem)',
                        minWidth: '70px',
                        padding: '0.65rem',
                        borderRadius: '8px',
                        border: `1.5px solid ${sleepHoursGoal === h ? '#f97316' : '#d1d5db'}`,
                        background: sleepHoursGoal === h ? '#fff7ed' : '#ffffff',
                        color: sleepHoursGoal === h ? '#9a3412' : '#374151',
                        fontWeight: 600,
                        cursor: 'pointer',
                        textAlign: 'center',
                      }}
                      onClick={() => setSleepHoursGoal(h)}
                    >
                      {h} hrs
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontWeight: 600, marginBottom: '0.5rem' }}>
                  Primary Movement Style
                </label>
                <div className="stats-2col-grid">
                  {WORKOUT_TYPES.map((t) => (
                    <button
                      key={t}
                      type="button"
                      style={{
                        padding: '0.65rem',
                        borderRadius: '8px',
                        border: `1.5px solid ${workoutType === t ? '#f97316' : '#d1d5db'}`,
                        background: workoutType === t ? '#fff7ed' : '#ffffff',
                        color: workoutType === t ? '#9a3412' : '#374151',
                        fontWeight: 600,
                        cursor: 'pointer',
                        fontSize: '0.9rem',
                      }}
                      onClick={() => setWorkoutType(t)}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontWeight: 600, marginBottom: '0.5rem' }}>
                  Available Active Minutes Per Day: <span style={{ color: '#ea580c' }}>{availableMinutes} mins</span>
                </label>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  {[20, 30, 45, 60].map((m) => (
                    <button
                      key={m}
                      type="button"
                      style={{
                        flex: 1,
                        padding: '0.65rem',
                        borderRadius: '8px',
                        border: `1.5px solid ${availableMinutes === m ? '#f97316' : '#d1d5db'}`,
                        background: availableMinutes === m ? '#fff7ed' : '#ffffff',
                        color: availableMinutes === m ? '#9a3412' : '#374151',
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                      onClick={() => setAvailableMinutes(m)}
                    >
                      {m}m
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* STEP 3: MOTIVATION */}
          {step === 3 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {MOTIVATIONS.map((m, idx) => {
                const isSelected = motivation === m;
                return (
                  <div
                    key={idx}
                    onClick={() => setMotivation(m)}
                    style={{
                      padding: '1.25rem',
                      borderRadius: '12px',
                      border: `2px solid ${isSelected ? '#f97316' : '#e5e7eb'}`,
                      background: isSelected ? '#fff7ed' : '#ffffff',
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '1rem',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <div style={{ width: '22px', height: '22px', borderRadius: '50%', border: `2px solid ${isSelected ? '#f97316' : '#d1d5db'}`, background: isSelected ? '#f97316' : '#ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ffffff', flexShrink: 0 }}>
                      {isSelected && <Icon name="check" size={14} />}
                    </div>
                    <p style={{ margin: 0, fontSize: '0.95rem', fontWeight: 500, color: '#1f2937' }}>{m}</p>
                  </div>
                );
              })}

              <div className="card" style={{ marginTop: '0.5rem' }}>
                <label style={{ display: 'block', fontWeight: 600, marginBottom: '0.4rem', fontSize: '0.9rem' }}>
                  Anything specific driving your motivation right now? (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Preparing for a 10km charity walk, or recovering from high work burnout..."
                  value={customMotivation}
                  onChange={(e) => setCustomMotivation(e.target.value)}
                />
              </div>
            </div>
          )}

          {/* STEP 4: BIOMETRIC BASELINE */}
          {step === 4 && (
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div className="stats-2col-grid">
                <div className="form-group" style={{ margin: 0 }}>
                  <label htmlFor="ageBracket">Age Bracket (Fairness Audited)</label>
                  <select
                    id="ageBracket"
                    value={ageBracket}
                    onChange={(e) => {
                      const br = e.target.value;
                      setAgeBracket(br);
                      const mid = { '18-29': 25, '30-44': 36, '45-59': 51, '60+': 64 }[br];
                      if (mid) setAgeYears(mid);
                    }}
                  >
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

              {/* Body Physiology & Metabolic Goal */}
              <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '1rem' }}>
                <div style={{ fontWeight: 700, fontSize: '0.9rem', color: '#0f172a', marginBottom: '0.2rem' }}>
                  Body Physiology &amp; Calorie Calibration
                </div>
                <p className="sub-text" style={{ fontSize: '0.78rem', margin: '0 0 0.85rem 0' }}>
                  Used for transparent Mifflin–St Jeor BMR, weight-calibrated workout calorie burn, and Karvonen heart-rate zones.
                </p>
                <div className="stats-2col-grid">
                  <div className="form-group" style={{ margin: 0 }}>
                    <label htmlFor="onb-weight">Weight (kg)</label>
                    <input
                      id="onb-weight"
                      type="number"
                      step="0.1"
                      min="30"
                      max="250"
                      required
                      value={weightKg}
                      onChange={(e) => setWeightKg(e.target.value)}
                    />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label htmlFor="onb-height">Height (cm)</label>
                    <input
                      id="onb-height"
                      type="number"
                      step="0.5"
                      min="100"
                      max="240"
                      required
                      value={heightCm}
                      onChange={(e) => setHeightCm(e.target.value)}
                    />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label htmlFor="onb-age">Exact Age (years)</label>
                    <input
                      id="onb-age"
                      type="number"
                      min="16"
                      max="100"
                      required
                      value={ageYears}
                      onChange={(e) => {
                        const val = Number(e.target.value);
                        setAgeYears(e.target.value);
                        if (val >= 16 && val < 30) setAgeBracket('18-29');
                        else if (val >= 30 && val < 45) setAgeBracket('30-44');
                        else if (val >= 45 && val < 60) setAgeBracket('45-59');
                        else if (val >= 60) setAgeBracket('60+');
                      }}
                    />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label htmlFor="onb-sex">Biological Sex (for BMR / HR)</label>
                    <select id="onb-sex" value={sex} onChange={(e) => setSex(e.target.value)}>
                      <option value="other">Neutral Midpoint</option>
                      <option value="female">Female</option>
                      <option value="male">Male</option>
                    </select>
                  </div>
                  <div className="form-group" style={{ margin: 0, gridColumn: '1 / -1' }}>
                    <label htmlFor="onb-goal-mode">Energy Balance Goal</label>
                    <select id="onb-goal-mode" value={calorieGoalMode} onChange={(e) => setCalorieGoalMode(e.target.value)}>
                      <option value="maintain">Maintain Weight &amp; Energy Balance (TDEE ± 0 kcal)</option>
                      <option value="mild_deficit">Gradual Fat Loss (-350 kcal/day, safely floored ≥ 95% BMR)</option>
                      <option value="lean_surplus">Lean Muscle &amp; Performance (+250 kcal/day)</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                  <label style={{ fontWeight: 600 }}>Typical Nightly Sleep</label>
                  <span style={{ fontWeight: 700, color: '#ea580c' }}>{baselineSleep} hours</span>
                </div>
                <input
                  type="range"
                  min="3.0"
                  max="12.0"
                  step="0.5"
                  value={baselineSleep}
                  onChange={(e) => setBaselineSleep(parseFloat(e.target.value))}
                />
                <span className="sub-text" style={{ fontSize: '0.75rem' }}>Reference average: 7.0 - 8.0 hours</span>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                  <label style={{ fontWeight: 600 }}>Resting Heart Rate</label>
                  <span style={{ fontWeight: 700, color: '#ea580c' }}>{baselineHeartRate} bpm</span>
                </div>
                <input
                  type="range"
                  min="45"
                  max="110"
                  step="1"
                  value={baselineHeartRate}
                  onChange={(e) => setBaselineHeartRate(parseInt(e.target.value, 10))}
                />
                <span className="sub-text" style={{ fontSize: '0.75rem' }}>Typical adult resting range: 60 - 80 bpm</span>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.35rem' }}>
                  <label style={{ fontWeight: 600 }}>Typical Daily Steps</label>
                  <span style={{ fontWeight: 700, color: '#ea580c' }}>{Number(baselineSteps).toLocaleString()} steps</span>
                </div>
                <input
                  type="range"
                  min="1000"
                  max="20000"
                  step="500"
                  value={baselineSteps}
                  onChange={(e) => setBaselineSteps(parseInt(e.target.value, 10))}
                />
              </div>
            </div>
          )}

          {/* STEP 5: SCALE OF 1 TO 5 */}
          {step === 5 && (
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: '1.75rem' }}>
              {/* Energy Rating */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                  <label style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                    1. Daily Energy Level (1 = Exhausted, 5 = Peak Energy)
                  </label>
                  <span style={{ background: '#fff7ed', color: '#9a3412', padding: '0.15rem 0.5rem', borderRadius: '6px', fontWeight: 700, fontSize: '0.85rem' }}>
                    {energyRating}/5
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.4rem' }}>
                  {[1, 2, 3, 4, 5].map((val) => (
                    <button
                      key={val}
                      type="button"
                      style={{
                        padding: '0.65rem 0',
                        borderRadius: '8px',
                        border: `1.5px solid ${energyRating === val ? '#f97316' : '#d1d5db'}`,
                        background: energyRating === val ? '#f97316' : '#ffffff',
                        color: energyRating === val ? '#ffffff' : '#374151',
                        fontWeight: 700,
                        cursor: 'pointer',
                        fontSize: '1rem',
                      }}
                      onClick={() => setEnergyRating(val)}
                    >
                      {val}
                    </button>
                  ))}
                </div>
              </div>

              {/* Stress Rating */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                  <label style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                    2. Work & Life Stress (1 = Relaxed, 5 = High Chronic Stress)
                  </label>
                  <span style={{ background: '#fff7ed', color: '#9a3412', padding: '0.15rem 0.5rem', borderRadius: '6px', fontWeight: 700, fontSize: '0.85rem' }}>
                    {stressRating}/5
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.4rem' }}>
                  {[1, 2, 3, 4, 5].map((val) => (
                    <button
                      key={val}
                      type="button"
                      style={{
                        padding: '0.65rem 0',
                        borderRadius: '8px',
                        border: `1.5px solid ${stressRating === val ? '#f97316' : '#d1d5db'}`,
                        background: stressRating === val ? '#f97316' : '#ffffff',
                        color: stressRating === val ? '#ffffff' : '#374151',
                        fontWeight: 700,
                        cursor: 'pointer',
                        fontSize: '1rem',
                      }}
                      onClick={() => setStressRating(val)}
                    >
                      {val}
                    </button>
                  ))}
                </div>
              </div>

              {/* Habit Consistency */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                  <label style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                    3. Habit Consistency (1 = Hard to Maintain, 5 = Highly Consistent)
                  </label>
                  <span style={{ background: '#fff7ed', color: '#9a3412', padding: '0.15rem 0.5rem', borderRadius: '6px', fontWeight: 700, fontSize: '0.85rem' }}>
                    {consistencyRating}/5
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.4rem' }}>
                  {[1, 2, 3, 4, 5].map((val) => (
                    <button
                      key={val}
                      type="button"
                      style={{
                        padding: '0.65rem 0',
                        borderRadius: '8px',
                        border: `1.5px solid ${consistencyRating === val ? '#f97316' : '#d1d5db'}`,
                        background: consistencyRating === val ? '#f97316' : '#ffffff',
                        color: consistencyRating === val ? '#ffffff' : '#374151',
                        fontWeight: 700,
                        cursor: 'pointer',
                        fontSize: '1rem',
                      }}
                      onClick={() => setConsistencyRating(val)}
                    >
                      {val}
                    </button>
                  ))}
                </div>
              </div>

              {/* Recovery Quality */}
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                  <label style={{ fontWeight: 600, fontSize: '0.95rem' }}>
                    4. Morning Physical Recovery (1 = Stiff / Tired, 5 = Fully Restored)
                  </label>
                  <span style={{ background: '#fff7ed', color: '#9a3412', padding: '0.15rem 0.5rem', borderRadius: '6px', fontWeight: 700, fontSize: '0.85rem' }}>
                    {recoveryRating}/5
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '0.4rem' }}>
                  {[1, 2, 3, 4, 5].map((val) => (
                    <button
                      key={val}
                      type="button"
                      style={{
                        padding: '0.65rem 0',
                        borderRadius: '8px',
                        border: `1.5px solid ${recoveryRating === val ? '#f97316' : '#d1d5db'}`,
                        background: recoveryRating === val ? '#f97316' : '#ffffff',
                        color: recoveryRating === val ? '#ffffff' : '#374151',
                        fontWeight: 700,
                        cursor: 'pointer',
                        fontSize: '1rem',
                      }}
                      onClick={() => setRecoveryRating(val)}
                    >
                      {val}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Navigation Controls */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', flexWrap: 'wrap', marginTop: '2rem' }}>
            {step > 1 ? (
              <button
                type="button"
                className="btn-outline"
                style={{ padding: '0.7rem 1.5rem', fontSize: '0.95rem', minHeight: '46px' }}
                onClick={prevStep}
              >
                &larr; Back
              </button>
            ) : <div />}

            <button
              type="button"
              className="submit-btn"
              style={{ width: 'auto', minWidth: '150px', padding: '0.75rem 2rem', fontSize: '1rem', fontWeight: 600, minHeight: '46px' }}
              onClick={nextStep}
            >
              {step === 5 ? 'Generate My Personalized Plan' : 'Continue'}
            </button>
          </div>
        </div>
      )}

      {/* PHASE 3: RESULTS & UNLOCK GATE */}
      {phase === 'results' && planResult && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2rem' }}>
          {/* Top Banner */}
          <header style={{ textAlign: 'center', maxWidth: '680px', margin: '0 auto' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fff7ed', color: '#9a3412', padding: '0.35rem 0.85rem', borderRadius: '999px', fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.5rem' }}>
              <Icon name="check" size={16} /> Plan Generated with XGBoost & TreeSHAP
            </div>
            <h1 style={{ fontSize: '2.1rem', marginBottom: '0.5rem' }}>
              Your Personalized Health Blueprint
            </h1>
            <p className="sub-text" style={{ fontSize: '1rem', margin: 0 }}>
              Calibrated for <strong>{objective}</strong>. Here is your evidence-based pacing tier and habit guidance.
            </p>
          </header>

          {/* ML RECOMMENDATION BLUEPRINT CARD */}
          <div className="card" style={{ border: '2px solid #f97316', background: '#ffffff', padding: '1.75rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '1rem' }}>
              <div>
                <span className="role-badge role-premium" style={{ display: 'inline-block', marginBottom: '0.4rem' }}>
                  CALIBRATED TIER {planResult.plan_level}
                </span>
                <h2 style={{ margin: 0, fontSize: '1.6rem', color: '#111827' }}>
                  {planResult.recommendation}
                </h2>
              </div>
              <div style={{ background: '#f3f4f6', padding: '0.35rem 0.75rem', borderRadius: '8px', fontSize: '0.8rem', color: '#4b5563' }}>
                Inference latency: {planResult.latency_ms}ms
              </div>
            </div>

            <p style={{ fontSize: '1.05rem', lineHeight: '1.6', color: '#374151', marginBottom: '1.25rem' }}>
              {planResult.explanation}
            </p>

            {/* TreeSHAP Attributions Breakdown */}
            <div style={{ background: '#f9fafb', borderRadius: '10px', padding: '1.25rem', marginBottom: '1.5rem', border: '1px solid #e5e7eb' }}>
              <h3 style={{ fontSize: '1rem', margin: '0 0 0.75rem 0', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <Icon name="chart" size={18} /> Model Explainability (TreeSHAP Attributions)
              </h3>
              <p className="sub-text" style={{ fontSize: '0.85rem', margin: '0 0 1rem 0' }}>
                Shows the exact percentage impact each biometric factor contributed toward today’s pacing guidance.
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
                {(Array.isArray(planResult.shap_factors)
                  ? planResult.shap_factors.map((item, idx) => ({
                      id: item.key || idx,
                      label: item.feature || (item.key === 'heartRate' ? 'Resting HR' : item.key) || `Factor ${idx + 1}`,
                      impact: Number(item.impact ?? item.pct ?? 0),
                    }))
                  : Object.entries(planResult.shap_factors || {}).map(([feature, pct]) => ({
                      id: feature,
                      label: feature === 'heartRate' ? 'Resting HR' : feature,
                      impact: Number(typeof pct === 'object' && pct !== null ? (pct.impact ?? 0) : pct),
                    }))
                ).map((item) => {
                  const pct = Number.isFinite(item.impact) ? item.impact : 0;
                  return (
                    <div key={item.id} style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', fontSize: '0.88rem' }}>
                      <span style={{ width: '130px', flexShrink: 0, fontWeight: 600, textTransform: 'capitalize' }}>
                        {item.label}
                      </span>
                      <div style={{ flex: 1, background: '#e5e7eb', height: '10px', borderRadius: '999px', overflow: 'hidden' }}>
                        <div
                          style={{
                            width: `${Math.min(Math.abs(pct) * 1.5, 100)}%`,
                            height: '100%',
                            background: pct >= 0 ? '#0b1b34' : '#f97316',
                            borderRadius: '999px',
                          }}
                        />
                      </div>
                      <span style={{ width: '58px', flexShrink: 0, textAlign: 'right', fontWeight: 600, color: pct >= 0 ? '#0b1b34' : '#ea580c' }}>
                        {pct >= 0 ? `+${pct}%` : `${pct}%`}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Counterfactual Habit Lever */}
            {planResult.what_if && (
              <div style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '10px', padding: '1rem 1.25rem', marginBottom: '1.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontWeight: 600, color: '#9a3412', marginBottom: '0.25rem' }}>
                  <Icon name="compass" size={18} /> Key What-If Recourse Lever
                </div>
                <p style={{ margin: 0, fontSize: '0.92rem', color: '#c2410c', lineHeight: 1.5 }}>
                  {planResult.what_if}
                </p>
              </div>
            )}

            {/* Personalized Metabolic Blueprint Preview */}
            {planResult.metabolic_preview && (
              <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '1.15rem', marginBottom: '1.5rem' }}>
                <h3 style={{ fontSize: '1rem', margin: '0 0 0.35rem 0', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <Icon name="flame" size={18} /> Explainable Metabolic &amp; Calorie Baseline
                </h3>
                <p className="sub-text" style={{ fontSize: '0.82rem', margin: '0 0 0.85rem 0' }}>
                  {planResult.metabolic_preview.bmr.formula}
                </p>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(155px, 1fr))', gap: '0.65rem' }}>
                  <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '0.65rem' }}>
                    <span style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>Resting BMR</span>
                    <div style={{ fontSize: '1.15rem', fontWeight: 800 }}>{planResult.metabolic_preview.bmr.bmr.toLocaleString()} kcal</div>
                  </div>
                  <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '0.65rem' }}>
                    <span style={{ fontSize: '0.7rem', color: '#64748b', fontWeight: 700, textTransform: 'uppercase' }}>Estimated TDEE</span>
                    <div style={{ fontSize: '1.15rem', fontWeight: 800 }}>{planResult.metabolic_preview.effective_tdee.toLocaleString()} kcal</div>
                  </div>
                  <div style={{ background: '#fff7ed', border: '1px solid #f97316', borderRadius: '8px', padding: '0.65rem' }}>
                    <span style={{ fontSize: '0.7rem', color: '#9a3412', fontWeight: 700, textTransform: 'uppercase' }}>Daily Intake Target</span>
                    <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#c2410c' }}>{planResult.metabolic_preview.recommended_intake_kcal.toLocaleString()} kcal</div>
                  </div>
                </div>
              </div>
            )}

            {/* Tailored 7-Day Roadmap */}
            {planResult.personalized_profile?.roadmap && (
              <div>
                <h3 style={{ fontSize: '1.05rem', margin: '0 0 0.75rem 0' }}>Your 7-Day Adaptive Progression</h3>
                <div className="responsive-card-grid" style={{ gap: '0.75rem' }}>
                  {planResult.personalized_profile.roadmap.map((r, i) => (
                    <div key={i} style={{ background: '#f9fafb', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '0.85rem' }}>
                      <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#ea580c', textTransform: 'uppercase', marginBottom: '0.2rem' }}>
                        {r.day} · {r.focus}
                      </div>
                      <p style={{ margin: 0, fontSize: '0.85rem', color: '#374151', lineHeight: 1.4 }}>
                        {r.action}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* UNLOCK GATE / PLAN SELECTION SECTION */}
          {user ? (
            user.role === 'premium' ? (
              /* Logged-in user already has Healthy360 Plus */
              <div className="card" style={{ textAlign: 'center', padding: '2rem' }}>
                <div style={{ width: '56px', height: '56px', borderRadius: '50%', background: '#fff7ed', color: '#ea580c', display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 1rem auto' }}>
                  <Icon name="check" size={28} />
                </div>
                <h2 style={{ fontSize: '1.5rem', marginBottom: '0.5rem' }}>Your Personalized Plan Is Ready</h2>
                <p className="sub-text" style={{ maxWidth: '520px', margin: '0 auto 1.5rem auto' }}>
                  Save your calibrated health baseline to update your daily check-ins, trends, and Plus generators.
                </p>
                {unlockError && <div className="alert-error" role="alert" style={{ marginBottom: '1rem' }}>{unlockError}</div>}
                <button
                  type="button"
                  className="submit-btn"
                  style={{ padding: '0.8rem 2rem', fontSize: '1.05rem', fontWeight: 600 }}
                  onClick={() => handleLoggedInSave(false)}
                  disabled={submitting}
                >
                  {submitting ? 'Saving...' : 'Save Profile & Go to Dashboard'}
                </button>
              </div>
            ) : (
              /* Logged-in Core user: compare Core vs Plus and save with chosen plan */
              <div className="card" style={{ padding: '2rem' }}>
                <div style={{ textAlign: 'center', maxWidth: '620px', margin: '0 auto 1.5rem auto' }}>
                  <span className="role-badge role-registered" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
                    CHOOSE YOUR PLAN
                  </span>
                  <h2 style={{ fontSize: '1.6rem', margin: '0 0 0.5rem 0' }}>Choose a Plan to Save Your Profile</h2>
                  <p className="sub-text" style={{ margin: 0 }}>
                    Save your calibrated health baseline with our free Core Plan, or save and upgrade to Healthy360 Plus to unlock unlimited planning tools.
                  </p>

                  {/* Billing cycle toggle for Plus comparison */}
                  <div style={{ display: 'inline-flex', background: '#f3f4f6', padding: '0.3rem', borderRadius: '999px', border: '1px solid #e5e7eb', marginTop: '1.15rem' }}>
                    <button
                      type="button"
                      style={{
                        padding: '0.4rem 1rem',
                        borderRadius: '999px',
                        border: 'none',
                        background: billingCycle === 'monthly' ? '#ffffff' : 'transparent',
                        color: billingCycle === 'monthly' ? '#111827' : '#6b7280',
                        fontWeight: 600,
                        fontSize: '0.85rem',
                        cursor: 'pointer',
                      }}
                      onClick={() => setBillingCycle('monthly')}
                    >
                      Monthly ({plusPlanPricing.currency} ${plusPlanPricing.monthly.toFixed(2)}/mo)
                    </button>
                    <button
                      type="button"
                      style={{
                        padding: '0.4rem 1rem',
                        borderRadius: '999px',
                        border: 'none',
                        background: billingCycle === 'annual' ? '#ffffff' : 'transparent',
                        color: billingCycle === 'annual' ? '#111827' : '#6b7280',
                        fontWeight: 600,
                        fontSize: '0.85rem',
                        cursor: 'pointer',
                      }}
                      onClick={() => setBillingCycle('annual')}
                    >
                      Annual ({plusPlanPricing.currency} ${plusPlanPricing.annual.toFixed(2)}/yr · {plusPlanPricing.savings || 'Save 20%'})
                    </button>
                  </div>
                </div>

                {unlockError && <div className="alert-error" role="alert" style={{ marginBottom: '1.25rem' }}>{unlockError}</div>}

                <div className="responsive-card-grid" style={{ gap: '1.25rem', alignItems: 'stretch' }}>
                  {/* Core Plan Option */}
                  <div style={{ border: '1px solid #e5e7eb', borderRadius: '14px', padding: '1.4rem', display: 'flex', flexDirection: 'column', justifyContent: 'space-between', background: '#ffffff' }}>
                    <div>
                      <span className="role-badge role-registered" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
                        CORE PLAN
                      </span>
                      <h3 style={{ margin: '0 0 0.25rem 0', fontSize: '1.25rem' }}>Healthy360 Core</h3>
                      <div style={{ fontSize: '1.6rem', fontWeight: 800, marginBottom: '0.85rem' }}>
                        {plusPlanPricing.currency} $0 <span style={{ fontSize: '0.85rem', fontWeight: 500, color: '#6b7280' }}>/ free forever</span>
                      </div>
                      <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 1.25rem 0', display: 'flex', flexDirection: 'column', gap: '0.55rem', fontSize: '0.88rem', color: '#374151' }}>
                        {CORE_PLAN_FEATURES.map((feat) => (
                          <li key={feat} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
                            <span style={{ color: '#f97316', marginTop: '2px' }}><Icon name="check" size={15} /></span>
                            <span>{feat}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                    <button
                      type="button"
                      className="btn-outline"
                      style={{ width: '100%', padding: '0.75rem', fontWeight: 600 }}
                      onClick={() => handleLoggedInSave(false)}
                      disabled={submitting}
                    >
                      {submitting ? 'Saving...' : 'Save Baseline with Core Plan'}
                    </button>
                  </div>

                  {/* Plus Plan Option */}
                  <div style={{ border: '2px solid #f97316', borderRadius: '14px', padding: '1.4rem', display: 'flex', flexDirection: 'column', justifyContent: 'space-between', background: '#ffffff', position: 'relative' }}>
                    <div style={{ position: 'absolute', top: '-11px', right: '16px', background: '#f97316', color: '#ffffff', fontSize: '0.7rem', fontWeight: 700, padding: '0.15rem 0.6rem', borderRadius: '999px' }}>
                      RECOMMENDED
                    </div>
                    <div>
                      <span className="role-badge role-premium" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
                        HEALTHY360 PLUS
                      </span>
                      <h3 style={{ margin: '0 0 0.25rem 0', fontSize: '1.25rem' }}>Healthy360 Plus</h3>
                      <div style={{ fontSize: '1.6rem', fontWeight: 800, marginBottom: '0.85rem' }}>
                        {plusPlanPricing.currency} ${(billingCycle === 'annual' ? plusPlanPricing.annual : plusPlanPricing.monthly).toFixed(2)}{' '}
                        <span style={{ fontSize: '0.85rem', fontWeight: 500, color: '#6b7280' }}>
                          {billingCycle === 'annual' ? '/ year' : '/ month'}
                        </span>
                      </div>
                      <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 1rem 0', display: 'flex', flexDirection: 'column', gap: '0.55rem', fontSize: '0.88rem', color: '#374151' }}>
                        {PLUS_PLAN_FEATURES.map((feat) => (
                          <li key={feat} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.45rem' }}>
                            <span style={{ color: '#f97316', marginTop: '2px' }}><Icon name="check" size={15} /></span>
                            <span>{feat}</span>
                          </li>
                        ))}
                      </ul>
                      <div style={{ fontSize: '0.76rem', color: '#9a3412', background: '#fff7ed', padding: '0.45rem 0.65rem', borderRadius: '8px', marginBottom: '1rem' }}>
                        Simulated checkout · Cancel renewal anytime
                      </div>
                    </div>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{ width: '100%', padding: '0.75rem', fontWeight: 700 }}
                      onClick={() => { setUnlockError(''); setShowLoggedInCheckout(true); }}
                      disabled={submitting}
                    >
                      Save Baseline &amp; Upgrade to Plus
                    </button>
                  </div>
                </div>

                {showLoggedInCheckout && (
                  <div className="modal-overlay" onClick={() => !submitting && setShowLoggedInCheckout(false)}>
                    <div className="modal" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '460px' }}>
                      <h2 style={{ margin: '0 0 0.35rem 0' }}>Healthy360 Plus Checkout</h2>
                      <p className="sub-text" style={{ margin: '0 0 1rem 0' }}>
                        Complete simulated payment to save your calibrated baseline and unlock Healthy360 Plus.
                      </p>

                      {unlockError && <div className="alert-error" role="alert" style={{ marginBottom: '1rem' }}>{unlockError}</div>}

                      <div style={{ background: '#f0f4fa', border: '1px solid #c5d4ea', borderRadius: '10px', padding: '0.85rem 1rem', marginBottom: '1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <strong style={{ color: '#0b1b34' }}>Healthy360 Plus ({billingCycle === 'annual' ? 'Annual' : 'Monthly'})</strong>
                          <div className="sub-text" style={{ fontSize: '0.78rem' }}>Simulated billing · Cancel anytime</div>
                        </div>
                        <strong style={{ fontSize: '1.15rem', color: '#ea580c' }}>
                          {plusPlanPricing.currency} ${(billingCycle === 'annual' ? plusPlanPricing.annual : plusPlanPricing.monthly).toFixed(2)}
                        </strong>
                      </div>

                      <div style={{ marginBottom: '1rem' }}>
                        <label style={{ fontSize: '0.85rem', fontWeight: 600, display: 'block', marginBottom: '0.45rem' }}>
                          Payment Method (Simulated Sandbox)
                        </label>
                        <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem' }}>
                          <button
                            type="button"
                            style={{
                              flex: 1,
                              padding: '0.55rem',
                              borderRadius: '8px',
                              border: `1.5px solid ${paymentMethod === 'card' ? '#f97316' : '#cbd5e1'}`,
                              background: paymentMethod === 'card' ? '#fff7ed' : '#ffffff',
                              color: paymentMethod === 'card' ? '#9a3412' : '#334155',
                              fontWeight: 600,
                              cursor: 'pointer',
                            }}
                            onClick={() => setPaymentMethod('card')}
                          >
                            Credit Card
                          </button>
                          <button
                            type="button"
                            style={{
                              flex: 1,
                              padding: '0.55rem',
                              borderRadius: '8px',
                              border: `1.5px solid ${paymentMethod === 'paynow' ? '#f97316' : '#cbd5e1'}`,
                              background: paymentMethod === 'paynow' ? '#fff7ed' : '#ffffff',
                              color: paymentMethod === 'paynow' ? '#9a3412' : '#334155',
                              fontWeight: 600,
                              cursor: 'pointer',
                            }}
                            onClick={() => setPaymentMethod('paynow')}
                          >
                            PayNow QR
                          </button>
                        </div>

                        {paymentMethod === 'card' ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                            <input
                              type="text"
                              value={cardNumber}
                              onChange={(e) => setCardNumber(e.target.value)}
                              placeholder="Card Number (e.g. 4242 4242 4242 4242)"
                              style={{ width: '100%', boxSizing: 'border-box', padding: '0.65rem 0.8rem', border: '1px solid #cbd5e1', borderRadius: '8px', fontSize: '0.92rem' }}
                            />
                            <div style={{ display: 'flex', gap: '0.6rem' }}>
                              <input
                                type="text"
                                value={cardExpiry}
                                onChange={(e) => setCardExpiry(e.target.value)}
                                placeholder="MM/YY"
                                style={{ flex: 1, minWidth: 0, width: '100%', boxSizing: 'border-box', padding: '0.65rem 0.8rem', border: '1px solid #cbd5e1', borderRadius: '8px', fontSize: '0.92rem' }}
                              />
                              <input
                                type="text"
                                value={cardCvc}
                                onChange={(e) => setCardCvc(e.target.value)}
                                placeholder="CVC"
                                style={{ flex: 1, minWidth: 0, width: '100%', boxSizing: 'border-box', padding: '0.65rem 0.8rem', border: '1px solid #cbd5e1', borderRadius: '8px', fontSize: '0.92rem' }}
                              />
                            </div>
                          </div>
                        ) : (
                          <div style={{ textAlign: 'center', padding: '0.65rem' }}>
                            <div style={{ display: 'inline-block', padding: '0.6rem', background: '#ffffff', border: '1px solid #cbd5e1', borderRadius: '8px' }}>
                              <div style={{ width: '90px', height: '90px', background: '#0b1b34', color: '#ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.75rem', fontWeight: 'bold', borderRadius: '4px' }}>
                                PAYNOW QR
                              </div>
                            </div>
                          </div>
                        )}
                      </div>

                      <div style={{ display: 'flex', gap: '0.65rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn-outline"
                          style={{ flex: 1 }}
                          onClick={() => setShowLoggedInCheckout(false)}
                          disabled={submitting}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          className="submit-btn"
                          style={{ flex: 2 }}
                          onClick={() => handleLoggedInSave(true)}
                          disabled={submitting}
                        >
                          {submitting ? 'Processing Upgrade...' : 'Pay & Save Baseline'}
                        </button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )
          ) : (
            /* Unregistered User Gate */
            <div className="card" style={{ border: '2px solid #0b1b34', padding: '2rem' }}>
              <div style={{ textAlign: 'center', maxWidth: '600px', margin: '0 auto 1.5rem auto' }}>
                <span className="role-badge role-registered" style={{ display: 'inline-block', marginBottom: '0.5rem' }}>
                  CHOOSE YOUR PLAN
                </span>
                <h2 style={{ fontSize: '1.6rem', marginBottom: '0.5rem' }}>
                  Save Your Plan &amp; Create Your Account
                </h2>
                <p className="sub-text" style={{ margin: 0 }}>
                  Start free with the Core Plan or unlock unlimited workout and meal generators with Healthy360 Plus.
                </p>
              </div>

              {/* Compact Core vs Plus feature comparison */}
              <div className="responsive-card-grid" style={{ gap: '1rem', marginBottom: '1.5rem' }}>
                <div style={{ background: '#f9fafb', border: `1.5px solid ${unlockMode === 'free' ? '#0b1b34' : '#e5e7eb'}`, borderRadius: '10px', padding: '1rem', cursor: 'pointer' }} onClick={() => setUnlockMode('free')}>
                  <div style={{ fontWeight: 700, fontSize: '0.95rem', marginBottom: '0.35rem' }}>Core Plan · {plusPlanPricing.currency} $0</div>
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.8rem', color: '#4b5563' }}>
                    {CORE_PLAN_FEATURES.map((feat) => (
                      <li key={feat}>✓ {feat}</li>
                    ))}
                  </ul>
                </div>
                <div style={{ background: '#fff7ed', border: `1.5px solid ${unlockMode === 'plus' ? '#f97316' : '#fed7aa'}`, borderRadius: '10px', padding: '1rem', cursor: 'pointer' }} onClick={() => setUnlockMode('plus')}>
                  <div style={{ fontWeight: 700, fontSize: '0.95rem', color: '#9a3412', marginBottom: '0.35rem' }}>
                    Plus Plan · {plusPlanPricing.currency} ${plusPlanPricing.monthly.toFixed(2)}/mo
                  </div>
                  <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'flex', flexDirection: 'column', gap: '0.35rem', fontSize: '0.8rem', color: '#9a3412' }}>
                    {PLUS_PLAN_FEATURES.map((feat) => (
                      <li key={feat}>✓ {feat}</li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Mode Toggle: Free vs Plus */}
              <div style={{ display: 'flex', background: '#f3f4f6', padding: '0.35rem', borderRadius: '12px', gap: '0.5rem', maxWidth: '500px', margin: '0 auto 1.5rem auto' }}>
                <button
                  type="button"
                  style={{
                    flex: 1,
                    padding: '0.65rem',
                    borderRadius: '8px',
                    border: 'none',
                    background: unlockMode === 'free' ? '#ffffff' : 'transparent',
                    color: unlockMode === 'free' ? '#111827' : '#6b7280',
                    fontWeight: 700,
                    cursor: 'pointer',
                    boxShadow: unlockMode === 'free' ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                  }}
                  onClick={() => setUnlockMode('free')}
                >
                  Register Free (Core Plan)
                </button>
                <button
                  type="button"
                  style={{
                    flex: 1,
                    padding: '0.65rem',
                    borderRadius: '8px',
                    border: 'none',
                    background: unlockMode === 'plus' ? '#ffffff' : 'transparent',
                    color: unlockMode === 'plus' ? '#111827' : '#6b7280',
                    fontWeight: 700,
                    cursor: 'pointer',
                    boxShadow: unlockMode === 'plus' ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '0.4rem',
                  }}
                  onClick={() => setUnlockMode('plus')}
                >
                  <span>Plus Plan</span>
                  <span style={{ background: '#fff7ed', color: '#ea580c', fontSize: '0.72rem', padding: '0.1rem 0.4rem', borderRadius: '6px' }}>
                    ALL TOOLS
                  </span>
                </button>
              </div>

              {unlockError && <div className="alert-error" role="alert" style={{ marginBottom: '1.25rem' }}>{unlockError}</div>}

              <form onSubmit={handleUnlockPlan} style={{ maxWidth: '520px', margin: '0 auto' }}>
                {/* Billing cycle picker if Plus */}
                {unlockMode === 'plus' && (
                  <div style={{ background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                      <span style={{ fontWeight: 600, color: '#9a3412', fontSize: '0.95rem' }}>Select Plus Billing Cycle</span>
                      <span style={{ background: '#f97316', color: '#ffffff', fontSize: '0.72rem', fontWeight: 700, padding: '0.15rem 0.5rem', borderRadius: '999px' }}>
                        14-DAY MONEY BACK GUARANTEE
                      </span>
                    </div>
                    <div style={{ display: 'flex', gap: '0.5rem' }}>
                      <button
                        type="button"
                        style={{
                          flex: 1,
                          padding: '0.55rem',
                          borderRadius: '8px',
                          border: `1.5px solid ${billingCycle === 'annual' ? '#f97316' : '#d1d5db'}`,
                          background: billingCycle === 'annual' ? '#ffffff' : 'transparent',
                          color: billingCycle === 'annual' ? '#9a3412' : '#4b5563',
                          fontWeight: 700,
                          cursor: 'pointer',
                          fontSize: '0.85rem',
                        }}
                        onClick={() => setBillingCycle('annual')}
                      >
                        Annual {plusPlanPricing.currency} ${plusPlanPricing.annual.toFixed(2)}/yr{plusPlanPricing.savings ? ` (${plusPlanPricing.savings})` : ''}
                      </button>
                      <button
                        type="button"
                        style={{
                          flex: 1,
                          padding: '0.55rem',
                          borderRadius: '8px',
                          border: `1.5px solid ${billingCycle === 'monthly' ? '#f97316' : '#d1d5db'}`,
                          background: billingCycle === 'monthly' ? '#ffffff' : 'transparent',
                          color: billingCycle === 'monthly' ? '#9a3412' : '#4b5563',
                          fontWeight: 700,
                          cursor: 'pointer',
                          fontSize: '0.85rem',
                        }}
                        onClick={() => setBillingCycle('monthly')}
                      >
                        Monthly {plusPlanPricing.currency} ${plusPlanPricing.monthly.toFixed(2)}/mo
                      </button>
                    </div>
                  </div>
                )}

                {/* Account details */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem', marginBottom: '1.25rem' }}>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label style={{ fontSize: '0.85rem', fontWeight: 600 }}>Your Full Name</label>
                    <input
                      type="text"
                      required
                      value={regName}
                      onChange={(e) => setRegName(e.target.value)}
                      placeholder="e.g. Jason Tan"
                    />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label style={{ fontSize: '0.85rem', fontWeight: 600 }}>Email Address</label>
                    <input
                      type="email"
                      required
                      value={regEmail}
                      onChange={(e) => setRegEmail(e.target.value)}
                      placeholder="name@example.sg"
                    />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label style={{ fontSize: '0.85rem', fontWeight: 600 }}>Create Password</label>
                    <input
                      type="password"
                      required
                      value={regPassword}
                      onChange={(e) => setRegPassword(e.target.value)}
                      placeholder="Minimum 6 characters"
                    />
                  </div>
                  <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', fontSize: '0.8rem', cursor: 'pointer', lineHeight: 1.4, marginTop: '0.2rem' }}>
                    <input
                      type="checkbox"
                      checked={regConsent}
                      onChange={(e) => setRegConsent(e.target.checked)}
                      required
                      style={{ marginTop: '0.15rem' }}
                    />
                    <span>
                      I consent under the Singapore PDPA to the processing of my biometrics for personalized lifestyle guidance and understand this is not medical advice.
                    </span>
                  </label>
                </div>

                {/* Payment simulated fields if Plus */}
                {unlockMode === 'plus' && (
                  <div style={{ background: '#f9fafb', border: '1px solid #e5e7eb', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                    <label style={{ fontSize: '0.85rem', fontWeight: 600, display: 'block', marginBottom: '0.4rem' }}>
                      Payment Method (Simulated Sandbox)
                    </label>
                    <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.65rem' }}>
                      <button
                        type="button"
                        style={{
                          flex: 1,
                          padding: '0.5rem',
                          borderRadius: '6px',
                          border: `1px solid ${paymentMethod === 'card' ? '#f97316' : '#d1d5db'}`,
                          background: paymentMethod === 'card' ? '#fff7ed' : '#ffffff',
                          color: paymentMethod === 'card' ? '#9a3412' : '#374151',
                          fontWeight: 600,
                          fontSize: '0.82rem',
                          cursor: 'pointer',
                        }}
                        onClick={() => setPaymentMethod('card')}
                      >
                        Credit Card
                      </button>
                      <button
                        type="button"
                        style={{
                          flex: 1,
                          padding: '0.5rem',
                          borderRadius: '6px',
                          border: `1px solid ${paymentMethod === 'paynow' ? '#f97316' : '#d1d5db'}`,
                          background: paymentMethod === 'paynow' ? '#fff7ed' : '#ffffff',
                          color: paymentMethod === 'paynow' ? '#9a3412' : '#374151',
                          fontWeight: 600,
                          fontSize: '0.82rem',
                          cursor: 'pointer',
                        }}
                        onClick={() => setPaymentMethod('paynow')}
                      >
                        PayNow QR
                      </button>
                    </div>

                    {paymentMethod === 'card' ? (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                        <input
                          type="text"
                          value={cardNumber}
                          onChange={(e) => setCardNumber(e.target.value)}
                          placeholder="Card Number"
                          style={{ width: '100%', boxSizing: 'border-box' }}
                        />
                        <div style={{ display: 'flex', gap: '0.5rem' }}>
                          <input
                            type="text"
                            value={cardExpiry}
                            onChange={(e) => setCardExpiry(e.target.value)}
                            placeholder="MM/YY"
                            style={{ flex: 1, minWidth: 0, width: '100%', boxSizing: 'border-box' }}
                          />
                          <input
                            type="text"
                            value={cardCvc}
                            onChange={(e) => setCardCvc(e.target.value)}
                            placeholder="CVC"
                            style={{ flex: 1, minWidth: 0, width: '100%', boxSizing: 'border-box' }}
                          />
                        </div>
                      </div>
                    ) : (
                      <div style={{ textAlign: 'center', padding: '0.5rem' }}>
                        <div style={{ display: 'inline-block', padding: '0.5rem', background: '#ffffff', border: '1px solid #d1d5db', borderRadius: '6px' }}>
                          <div style={{ width: '80px', height: '80px', background: '#111827', color: '#ffffff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '0.7rem', fontWeight: 'bold' }}>
                            PAYNOW QR
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <button
                  type="submit"
                  className="submit-btn"
                  style={{ width: '100%', padding: '0.85rem', fontSize: '1.05rem', fontWeight: 600 }}
                  disabled={submitting}
                >
                  {submitting
                    ? 'Setting Up Your Profile...'
                    : unlockMode === 'plus'
                    ? `Purchase Plus (${plusPlanPricing.currency} $${(billingCycle === 'annual' ? plusPlanPricing.annual : plusPlanPricing.monthly).toFixed(2)}) & Unlock Protocol`
                    : 'Register Free & Unlock My Protocol'}
                </button>

                <p style={{ textAlign: 'center', fontSize: '0.8rem', color: '#6b7280', marginTop: '0.75rem' }}>
                  Already have an account? <Link to="/login" style={{ textDecoration: 'underline' }}>Log in here</Link> to save to your existing profile.
                </p>
              </form>
            </div>
          )}
        </div>
      )}
    </main>
  );
}
