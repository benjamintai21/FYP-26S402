/* eslint-disable react-refresh/only-export-components */
import { createContext, useContext, useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useApp } from './AppContext';

export const MODALITIES = [
  { id: 'running', label: 'Running', icon: '🏃', met: 9.8, distance: true, defaultSpeed: 9.5, color: '#ef4444' },
  { id: 'cycling', label: 'Cycling', icon: '🚴', met: 7.5, distance: true, defaultSpeed: 20.0, color: '#f59e0b' },
  { id: 'walking', label: 'Brisk Walking', icon: '🚶', met: 3.8, distance: true, defaultSpeed: 4.8, color: '#10b981' },
  { id: 'gym', label: 'Strength / Gym', icon: '🏋️', met: 5.5, distance: false, defaultSpeed: null, color: '#6366f1' },
  { id: 'yoga', label: 'Yoga & Mobility', icon: '🧘', met: 3.0, distance: false, defaultSpeed: null, color: '#8b5cf6' },
  { id: 'hiit', label: 'HIIT & Circuit', icon: '⚡', met: 8.5, distance: false, defaultSpeed: null, color: '#ec4899' },
  { id: 'swimming', label: 'Swimming', icon: '🏊', met: 8.0, distance: true, defaultSpeed: 2.5, color: '#06b6d4' },
  { id: 'other', label: 'Other Activity', icon: '⏱️', met: 5.0, distance: false, defaultSpeed: null, color: '#64748b' },
];

export const INTENSITIES = [
  { id: 'light', label: 'Light Effort', multiplier: 0.85, tag: 'Light', maxRpe: 4 },
  { id: 'moderate', label: 'Moderate', multiplier: 1.0, tag: 'Moderate', maxRpe: 7 },
  { id: 'vigorous', label: 'Vigorous / High', multiplier: 1.25, tag: 'Vigorous', maxRpe: 10 },
];

export function calculateCalories(met, minutes, intensity = 'moderate', weightKg = 70) {
  if (!minutes || minutes <= 0) return 0;
  const intObj = INTENSITIES.find((i) => i.id === intensity) || INTENSITIES[1];
  const cal = ((met * intObj.multiplier * 3.5 * (weightKg || 70)) / 200) * minutes;
  return Math.max(1, Math.round(cal));
}

export function getKarvonenZone(hr, ageYears = 36, restingHr = 70) {
  if (!hr || hr < 45 || hr > 220) return null;
  const hrMax = Math.round(208 - 0.7 * ageYears);
  const rhr = Math.max(40, Math.min(restingHr, hrMax - 20));
  const hrr = Math.max(1, hrMax - rhr);
  const pct = Math.max(0, Math.min(1.2, (hr - rhr) / hrr));
  let zone = 1;
  let zoneName = 'Recovery / Gentle';
  if (pct >= 0.9) { zone = 5; zoneName = 'Peak Effort'; }
  else if (pct >= 0.8) { zone = 4; zoneName = 'Threshold'; }
  else if (pct >= 0.7) { zone = 3; zoneName = 'Tempo / Cardio'; }
  else if (pct >= 0.6) { zone = 2; zoneName = 'Aerobic Base'; }
  return { zone, zoneName, hrrPct: Math.round(pct * 100), avgHr: Math.round(hr), hrMax, restingHr: rhr };
}

export function calculateSmartCalories({
  modalityId = 'running',
  minutes = 0,
  intensity = 'moderate',
  weightKg = 70,
  ageYears = 36,
  sex = 'other',
  restingHr = 70,
  speedKmh = null,
  inclinePct = 0,
  avgHr = null,
  strengthVolumeKg = null,
}) {
  const w = Number(weightKg) > 0 ? Number(weightKg) : 70;
  const a = Number(ageYears) > 0 ? Number(ageYears) : 36;
  const mins = Math.max(0, Number(minutes) || 0);
  const mod = MODALITIES.find((m) => m.id === modalityId) || MODALITIES[0];
  const intObj = INTENSITIES.find((i) => i.id === intensity) || INTENSITIES[1];

  const hrVal = avgHr !== null && avgHr !== '' && Number(avgHr) >= 60 && Number(avgHr) <= 220 ? Number(avgHr) : null;
  const spdVal = speedKmh !== null && speedKmh !== '' && Number(speedKmh) >= 0.5 && Number(speedKmh) <= 55 ? Number(speedKmh) : null;
  const grade = Math.max(0, Math.min(0.3, (Number(inclinePct) || 0) / 100));
  const karvonenZone = hrVal ? getKarvonenZone(hrVal, a, restingHr) : null;

  let kcalPerMin;
  let netKcalPerMin;
  let methodUsed = 'Weight-Calibrated MET';
  let formulaSummary;

  if (hrVal) {
    let kjPerMin;
    if (sex === 'male') {
      kjPerMin = -55.0969 + 0.6309 * hrVal + 0.1988 * w + 0.2017 * a;
    } else if (sex === 'female') {
      kjPerMin = -20.4022 + 0.4472 * hrVal - 0.1263 * w + 0.074 * a;
    } else {
      const m = -55.0969 + 0.6309 * hrVal + 0.1988 * w + 0.2017 * a;
      const f = -20.4022 + 0.4472 * hrVal - 0.1263 * w + 0.074 * a;
      kjPerMin = (m + f) / 2;
    }
    kcalPerMin = Math.max(1.5, kjPerMin / 4.184);
    const restingPerMin = (3.5 * w) / 200;
    netKcalPerMin = Math.max(0.5, kcalPerMin - restingPerMin);
    methodUsed = 'Heart Rate (Keytel 2005)';
    formulaSummary = `Keytel HR: ${Math.round(hrVal)} bpm · ${w.toFixed(1)} kg · ${a}y = ${kcalPerMin.toFixed(1)} kcal/min`;
  } else if (spdVal && (modalityId === 'running' || modalityId === 'walking')) {
    const vMPerMin = (spdVal * 1000) / 60;
    const isWalk = modalityId === 'walking' && spdVal < 8.0;
    const vo2 = isWalk
      ? 0.1 * vMPerMin + 1.8 * vMPerMin * grade + 3.5
      : 0.2 * vMPerMin + 0.9 * vMPerMin * grade + 3.5;
    kcalPerMin = (vo2 * w) / 200;
    netKcalPerMin = (Math.max(0.5, vo2 - 3.5) * w) / 200;
    methodUsed = isWalk ? 'ACSM Walking VO2' : 'ACSM Running VO2';
    const incNote = grade > 0 ? ` @ ${(grade * 100).toFixed(0)}% incline` : '';
    formulaSummary = `${methodUsed}: ${spdVal.toFixed(1)} km/h${incNote} · ${w.toFixed(1)} kg = ${kcalPerMin.toFixed(1)} kcal/min`;
  } else {
    let effMet = mod.met * intObj.multiplier;
    let extra = '';
    if (modalityId === 'cycling' && spdVal) {
      if (spdVal < 16) effMet = 4.0;
      else if (spdVal < 19) effMet = 6.0;
      else if (spdVal < 22.5) effMet = 8.0;
      else if (spdVal < 26) effMet = 10.0;
      else effMet = 12.0;
      methodUsed = 'Cycling Speed MET';
      extra = ` @ ${spdVal.toFixed(1)} km/h`;
    } else if (modalityId === 'gym' && Number(strengthVolumeKg) > 0 && mins > 0) {
      const density = Number(strengthVolumeKg) / mins;
      const volFactor = Math.min(1.35, Math.max(0.85, 0.85 + (density / 500) * 0.5));
      effMet = mod.met * volFactor;
      methodUsed = 'Strength Volume Density MET';
      extra = ` (${Math.round(Number(strengthVolumeKg)).toLocaleString()} kg volume)`;
    }
    kcalPerMin = (effMet * 3.5 * w) / 200;
    netKcalPerMin = (Math.max(0.5, effMet - 1.0) * 3.5 * w) / 200;
    formulaSummary = `${methodUsed}: MET ${effMet.toFixed(1)}${extra} · ${w.toFixed(1)} kg = ${kcalPerMin.toFixed(1)} kcal/min`;
  }

  const totalCalories = mins <= 0 ? 0 : Math.max(1, Math.round(kcalPerMin * mins));
  const netCalories = mins <= 0 ? 0 : Math.max(1, Math.round(netKcalPerMin * mins));
  return {
    totalCalories,
    netCalories,
    kcalPerMin: Number(kcalPerMin.toFixed(2)),
    methodUsed,
    formulaSummary: mins > 0 ? `${formulaSummary} × ${mins >= 1 ? Math.round(mins) : mins.toFixed(1)} min = ${totalCalories} kcal` : formulaSummary,
    rateSummary: formulaSummary,
    karvonenZone,
  };
}

export function formatStopwatch(seconds) {
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  const pad = (n) => String(n).padStart(2, '0');
  if (hrs > 0) {
    return `${pad(hrs)}:${pad(mins)}:${pad(secs)}`;
  }
  return `${pad(mins)}:${pad(secs)}`;
}

const WorkoutContext = createContext(null);

export function WorkoutProvider({ children }) {
  const { user } = useApp();
  const physiology = useMemo(() => ({
    weightKg: user?.bodyMetrics?.weightKg ?? 70,
    heightCm: user?.bodyMetrics?.heightCm ?? 170,
    sex: user?.bodyMetrics?.sex ?? 'other',
    ageYears: user?.bodyMetrics?.ageYears ?? 36,
    restingHr: user?.baseline?.heartRate ?? 70,
    usingDefaults: user?.bodyMetrics?.usingDefaults ?? true,
  }), [user]);

  const [isActive, setIsActive] = useState(false);
  const [status, setStatus] = useState('idle'); // 'idle' | 'running' | 'paused' | 'finished'
  const [isMinimized, setIsMinimized] = useState(false);
  const [modalityId, setModalityId] = useState('running');
  const [intensity, setIntensity] = useState('moderate');
  const [seconds, setSeconds] = useState(0);
  const [distanceKm, setDistanceKm] = useState('');
  const [speedKmh, setSpeedKmh] = useState('');
  const [inclinePct, setInclinePct] = useState(0);
  const [avgHr, setAvgHr] = useState('');
  const [targetCalories, setTargetCalories] = useState(null);
  const [summaryData, setSummaryData] = useState(null);
  const [recMeta, setRecMeta] = useState(null);
  const [lastSavedTimestamp, setLastSavedTimestamp] = useState(0);

  const timerRef = useRef(null);

  useEffect(() => {
    if (status === 'running') {
      timerRef.current = setInterval(() => {
        setSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      clearInterval(timerRef.current);
    }
    return () => clearInterval(timerRef.current);
  }, [status]);

  const activeModality = MODALITIES.find((m) => m.id === modalityId) || MODALITIES[0];

  const liveCalorieInfo = useMemo(() => calculateSmartCalories({
    modalityId,
    minutes: seconds / 60,
    intensity,
    weightKg: physiology.weightKg,
    ageYears: physiology.ageYears,
    sex: physiology.sex,
    restingHr: physiology.restingHr,
    speedKmh: speedKmh !== '' ? speedKmh : null,
    inclinePct,
    avgHr: avgHr !== '' ? avgHr : null,
  }), [modalityId, seconds, intensity, physiology, speedKmh, inclinePct, avgHr]);

  const currentCalories = liveCalorieInfo.totalCalories;

  const currentDistance = distanceKm !== '' ? distanceKm : (() => {
    if (!activeModality.distance || seconds < 10) return null;
    const spd = speedKmh !== '' && Number(speedKmh) > 0
      ? Number(speedKmh)
      : (activeModality.defaultSpeed || 5.0);
    return (spd * (seconds / 3600)).toFixed(2);
  })();

  const applySetupOptions = (meta) => {
    setSpeedKmh(meta?.speedKmh != null ? String(meta.speedKmh) : '');
    setInclinePct(meta?.inclinePct != null ? Number(meta.inclinePct) : 0);
    setAvgHr(meta?.targetHrBpm != null ? String(meta.targetHrBpm) : '');
    setTargetCalories(meta?.targetCalories != null ? Number(meta.targetCalories) : null);
  };

  const startWorkout = useCallback((modality = 'running', initialIntensity = 'moderate', recommendationMeta = null) => {
    setModalityId(modality);
    setIntensity(initialIntensity);
    setRecMeta(recommendationMeta);
    if (recommendationMeta) applySetupOptions(recommendationMeta);
    setSeconds(0);
    setDistanceKm('');
    setIsActive(true);
    setStatus('running');
    setIsMinimized(false);
    setSummaryData(null);
  }, []);

  const openTrackerPreview = useCallback((modality = 'running', initialIntensity = 'moderate', recommendationMeta = null) => {
    setModalityId(modality);
    setIntensity(initialIntensity);
    setRecMeta(recommendationMeta);
    applySetupOptions(recommendationMeta);
    setSeconds(0);
    setDistanceKm('');
    setIsActive(true);
    setStatus('idle');
    setIsMinimized(false);
    setSummaryData(null);
  }, []);

  const pauseWorkout = useCallback(() => setStatus('paused'), []);
  const resumeWorkout = useCallback(() => setStatus('running'), []);
  const minimizeWorkout = useCallback(() => setIsMinimized(true), []);
  const maximizeWorkout = useCallback(() => setIsMinimized(false), []);

  const stopAndFinish = useCallback(() => {
    setStatus('finished');
    const mins = Math.max(1, Math.round(seconds / 60));
    const modObj = MODALITIES.find((m) => m.id === modalityId) || MODALITIES[0];
    const burnInfo = calculateSmartCalories({
      modalityId,
      minutes: mins,
      intensity,
      weightKg: physiology.weightKg,
      ageYears: physiology.ageYears,
      sex: physiology.sex,
      restingHr: physiology.restingHr,
      speedKmh: speedKmh !== '' ? speedKmh : null,
      inclinePct,
      avgHr: avgHr !== '' ? avgHr : null,
    });
    const defaultRpe = intensity === 'light' ? 3 : intensity === 'moderate' ? 6 : 8;

    setSummaryData({
      title: recMeta?.title || `${modObj.label} Workout`,
      modalityId,
      date: new Date().toISOString().slice(0, 10),
      durationMinutes: mins,
      calories: burnInfo.totalCalories,
      netCalories: burnInfo.netCalories,
      calorieMethod: burnInfo.methodUsed,
      calorieFormula: burnInfo.formulaSummary,
      distanceKm: currentDistance || '',
      avgSpeedKmh: speedKmh !== '' ? Number(speedKmh) : '',
      inclinePct: inclinePct || 0,
      avgHr: avgHr !== '' ? Number(avgHr) : '',
      intensity,
      rpeScore: defaultRpe,
      adherenceStatus: 'completed',
      recommendationId: recMeta?.recommendationId || null,
      targetDuration: recMeta?.targetDuration || null,
      targetRpeCap: recMeta?.targetRpeCap || null,
      notes: '',
      imageData: null,
    });
  }, [seconds, modalityId, intensity, physiology, speedKmh, inclinePct, avgHr, currentDistance, recMeta]);

  const discardWorkout = useCallback(() => {
    setStatus('idle');
    setIsActive(false);
    setIsMinimized(false);
    setSeconds(0);
    setSummaryData(null);
    setRecMeta(null);
    setTargetCalories(null);
  }, []);

  const completeAndSaved = useCallback(() => {
    setStatus('idle');
    setIsActive(false);
    setIsMinimized(false);
    setSeconds(0);
    setSummaryData(null);
    setRecMeta(null);
    setTargetCalories(null);
    setLastSavedTimestamp(Date.now());
  }, []);

  const value = {
    physiology,
    isActive,
    status,
    isMinimized,
    modalityId,
    activeModality,
    intensity,
    seconds,
    currentCalories,
    liveCalorieInfo,
    currentDistance,
    distanceKm,
    speedKmh,
    inclinePct,
    avgHr,
    targetCalories,
    summaryData,
    recMeta,
    lastSavedTimestamp,
    setModalityId,
    setIntensity,
    setDistanceKm,
    setSpeedKmh,
    setInclinePct,
    setAvgHr,
    setTargetCalories,
    setSummaryData,
    startWorkout,
    openTrackerPreview,
    pauseWorkout,
    resumeWorkout,
    minimizeWorkout,
    maximizeWorkout,
    stopAndFinish,
    discardWorkout,
    completeAndSaved,
  };

  return (
    <WorkoutContext.Provider value={value}>
      {children}
    </WorkoutContext.Provider>
  );
}

export const useWorkout = () => useContext(WorkoutContext);
