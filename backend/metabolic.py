"""Deterministic, transparent metabolic & exercise physiology calculators.

All computations follow standard published non-clinical lifestyle equations:
- Mifflin-St Jeor (1990) Resting Metabolic Rate (BMR)
- Step & Activity NEAT + 14-day Exponential Moving Average (EMA) Adaptive TDEE
- ACSM Metabolic Equations for walking & running energy expenditure
- Keytel et al. (2005) heart-rate expenditure + Tanaka/Karvonen HR Reserve zones
"""

from datetime import datetime


AGE_BRACKET_MIDPOINTS = {
    '18-29': 25,
    '30-44': 36,
    '45-59': 51,
    '60+': 64,
}

MODALITY_METS = {
    'running': 9.8,
    'cycling': 7.5,
    'walking': 3.8,
    'gym': 5.5,
    'yoga': 3.0,
    'hiit': 8.5,
    'swimming': 8.0,
    'other': 5.0,
}

INTENSITY_MULTIPLIERS = {
    'light': 0.85,
    'moderate': 1.0,
    'vigorous': 1.25,
}

GOAL_ADJUSTMENTS = {
    'maintain': {'delta': 0, 'label': 'Maintain Weight & Energy'},
    'mild_deficit': {'delta': -350, 'label': 'Gradual Fat Loss (-350 kcal/day)'},
    'lean_surplus': {'delta': 250, 'label': 'Lean Muscle / Energy Gain (+250 kcal/day)'},
}

NON_CLINICAL_DISCLAIMER = (
    'Lifestyle estimation only (not medical or clinical dietary advice). '
    'Individual metabolism varies; adaptive tracking refines estimates from logged trends.'
)


def resolve_user_physiology(profile):
    """Extract physiological attributes from a UserProfile ORM object or dict with safe defaults."""
    if profile is None:
        return {
            'weight_kg': 70.0,
            'height_cm': 170.0,
            'sex': 'other',
            'age_years': 36,
            'resting_hr': 70,
            'baseline_steps': 8000,
            'calorie_goal_mode': 'maintain',
            'using_defaults': True,
        }

    is_dict = isinstance(profile, dict)
    getter = (lambda k, d=None: profile.get(k, d)) if is_dict else (lambda k, d=None: getattr(profile, k, d))

    raw_weight = getter('weight_kg')
    raw_height = getter('height_cm')
    raw_sex = (getter('sex') or 'other').lower()
    if raw_sex not in ('male', 'female', 'other'):
        raw_sex = 'other'
    age_bracket = getter('age_bracket') or '30-44'
    raw_age = getter('age_years')
    age_years = int(raw_age) if raw_age is not None else AGE_BRACKET_MIDPOINTS.get(age_bracket, 36)
    resting_hr = int(getter('baseline_resting_hr') or 70)
    baseline_steps = int(getter('baseline_steps') or 8000)
    goal_mode = getter('calorie_goal_mode') or 'maintain'
    if goal_mode not in GOAL_ADJUSTMENTS:
        goal_mode = 'maintain'

    return {
        'weight_kg': round(float(raw_weight if raw_weight is not None else 70.0), 1),
        'height_cm': round(float(raw_height if raw_height is not None else 170.0), 1),
        'sex': raw_sex,
        'age_years': age_years,
        'resting_hr': resting_hr,
        'baseline_steps': baseline_steps,
        'calorie_goal_mode': goal_mode,
        'using_defaults': raw_weight is None or raw_height is None,
    }


def calculate_bmr(weight_kg, height_cm, age_years, sex='other'):
    """Mifflin-St Jeor Resting Metabolic Rate with transparent formula breakdown."""
    sex_norm = (sex or 'other').lower()
    if sex_norm == 'male':
        s_const = 5
        s_label = '+5 (male constant)'
    elif sex_norm == 'female':
        s_const = -161
        s_label = '-161 (female constant)'
    else:
        s_const = -78
        s_label = '-78 (neutral midpoint)'

    bmr_raw = 10.0 * weight_kg + 6.25 * height_cm - 5.0 * age_years + s_const
    bmr = max(900, round(bmr_raw))
    formula = f'10({weight_kg:.1f}kg) + 6.25({height_cm:.0f}cm) - 5({age_years}y) {s_label.split()[0]} = {bmr:,} kcal/day'
    return {
        'bmr': bmr,
        'equation': 'Mifflin-St Jeor',
        'formula': formula,
        'sex_constant_note': s_label,
    }


def calculate_karvonen_zones(age_years, resting_hr):
    """Personalized heart-rate training zones via Tanaka HRmax and Karvonen Heart Rate Reserve."""
    hr_max = round(208 - 0.7 * age_years)
    rhr = max(40, min(resting_hr, hr_max - 20))
    hrr = hr_max - rhr

    zones = []
    zone_defs = [
        (1, 'Recovery / Gentle', 0.50, 0.60, '#10b981', 'Sleep-debt / Active Recovery days'),
        (2, 'Aerobic Base (Fat Burn)', 0.60, 0.70, '#3b82f6', 'Sustainable endurance & stamina'),
        (3, 'Tempo / Cardio', 0.70, 0.80, '#f59e0b', 'Cardiovascular fitness & higher burn'),
        (4, 'Threshold', 0.80, 0.90, '#ef4444', 'Vigorous interval conditioning'),
        (5, 'Peak Effort', 0.90, 1.00, '#991b1b', 'Max sprint intervals (high recovery cost)'),
    ]
    for num, name, lo, hi, color, purpose in zone_defs:
        zones.append({
            'zone': num,
            'name': name,
            'pct_range': f'{int(lo * 100)}–{int(hi * 100)}% HRR',
            'min_bpm': round(rhr + lo * hrr),
            'max_bpm': round(rhr + hi * hrr),
            'color': color,
            'purpose': purpose,
        })

    return {
        'hr_max': hr_max,
        'resting_hr': rhr,
        'hr_reserve': hrr,
        'formula': f'Target HR = {rhr} (Resting HR) + %Effort × ({hr_max} − {rhr})',
        'zones': zones,
    }


def compute_workout_burn(
    modality='running',
    duration_minutes=30,
    intensity='moderate',
    physiology=None,
    speed_kmh=None,
    incline_pct=0.0,
    avg_hr=None,
    distance_km=None,
    strength_volume_kg=None,
):
    """Estimate workout calories using the most accurate physiological model supported by inputs."""
    phys = resolve_user_physiology(physiology)
    weight = phys['weight_kg']
    age = phys['age_years']
    sex = phys['sex']
    rhr = phys['resting_hr']
    mins = max(0.0, float(duration_minutes or 0))
    if mins <= 0:
        return {
            'calories_burned': 0,
            'net_calories_burned': 0,
            'method_used': 'None (0 min)',
            'formula_summary': 'Duration is 0 minutes.',
            'karvonen_zone': None,
            'speed_kmh_used': None,
            'pace_min_per_km': None,
        }

    # Derive speed if distance & duration exist
    derived_speed = None
    if speed_kmh is not None and float(speed_kmh) > 0:
        derived_speed = float(speed_kmh)
    elif distance_km is not None and float(distance_km) > 0 and mins > 0:
        derived_speed = float(distance_km) / (mins / 60.0)

    grade = max(0.0, min(0.30, float(incline_pct or 0.0) / 100.0))

    # Determine Karvonen zone if avg_hr is supplied
    hr_info = calculate_karvonen_zones(age, rhr)
    karvonen_zone = None
    if avg_hr is not None and 45 <= float(avg_hr) <= 220:
        hr_val = float(avg_hr)
        hrr_pct = max(0.0, min(1.2, (hr_val - hr_info['resting_hr']) / max(1, hr_info['hr_reserve'])))
        matched = next(
            (z for z in hr_info['zones'] if z['min_bpm'] <= round(hr_val) <= z['max_bpm']),
            hr_info['zones'][-1] if hr_val > hr_info['hr_max'] else hr_info['zones'][0],
        )
        karvonen_zone = {
            'avg_hr': round(hr_val),
            'hrr_pct': round(hrr_pct * 100),
            'zone': matched['zone'],
            'zone_name': matched['name'],
        }

    # Method 1: Keytel et al. Heart-Rate Equation (captures personal fitness & cardiovascular response)
    if avg_hr is not None and 60 <= float(avg_hr) <= 220:
        hr = float(avg_hr)
        if sex == 'male':
            kj_per_min = -55.0969 + (0.6309 * hr) + (0.1988 * weight) + (0.2017 * age)
            sex_lbl = 'male Keytel'
        elif sex == 'female':
            kj_per_min = -20.4022 + (0.4472 * hr) - (0.1263 * weight) + (0.074 * age)
            sex_lbl = 'female Keytel'
        else:
            kj_m = -55.0969 + (0.6309 * hr) + (0.1988 * weight) + (0.2017 * age)
            kj_f = -20.4022 + (0.4472 * hr) - (0.1263 * weight) + (0.074 * age)
            kj_per_min = (kj_m + kj_f) / 2.0
            sex_lbl = 'neutral midpoint Keytel'
        kcal_per_min = max(1.5, kj_per_min / 4.184)
        total_kcal = max(1, round(kcal_per_min * mins))
        resting_kcal = round(((3.5 * weight) / 200.0) * mins)
        net_kcal = max(1, total_kcal - resting_kcal)
        formula = (
            f'Keytel HR ({sex_lbl}): {round(hr)} bpm · {weight:.1f} kg · {age}y = '
            f'{kcal_per_min:.1f} kcal/min × {mins:.0f} min = {total_kcal} kcal total ({net_kcal} net active)'
        )
        return {
            'calories_burned': total_kcal,
            'net_calories_burned': net_kcal,
            'kcal_per_min': round(kcal_per_min, 2),
            'method_used': 'Heart Rate (Keytel 2005)',
            'formula_summary': formula,
            'karvonen_zone': karvonen_zone,
            'speed_kmh_used': round(derived_speed, 2) if derived_speed else None,
            'pace_min_per_km': round(60.0 / derived_speed, 2) if derived_speed and derived_speed > 0 else None,
        }

    # Method 2: ACSM Running / Walking Physics (speed + incline grade)
    if derived_speed is not None and modality in ('running', 'walking') and 1.0 <= derived_speed <= 30.0:
        v_m_per_min = derived_speed * 1000.0 / 60.0
        if modality == 'walking' and derived_speed < 8.0:
            vo2 = (0.1 * v_m_per_min) + (1.8 * v_m_per_min * grade) + 3.5
            eq_lbl = 'ACSM Walking VO2'
        else:
            vo2 = (0.2 * v_m_per_min) + (0.9 * v_m_per_min * grade) + 3.5
            eq_lbl = 'ACSM Running VO2'
        kcal_per_min = (vo2 * weight) / 200.0
        net_kcal_per_min = (max(0.5, vo2 - 3.5) * weight) / 200.0
        total_kcal = max(1, round(kcal_per_min * mins))
        net_kcal = max(1, round(net_kcal_per_min * mins))
        grade_str = f' @ {incline_pct:.1f}% incline' if grade > 0 else ''
        formula = (
            f'{eq_lbl}: {derived_speed:.1f} km/h{grade_str} · {weight:.1f} kg -> '
            f'VO2 {vo2:.1f} mL/kg/min ({kcal_per_min:.1f} kcal/min × {mins:.0f} min) = {total_kcal} kcal ({net_kcal} net)'
        )
        return {
            'calories_burned': total_kcal,
            'net_calories_burned': net_kcal,
            'kcal_per_min': round(kcal_per_min, 2),
            'method_used': eq_lbl,
            'formula_summary': formula,
            'karvonen_zone': karvonen_zone,
            'speed_kmh_used': round(derived_speed, 2),
            'pace_min_per_km': round(60.0 / derived_speed, 2),
        }

    # Method 3: Cycling speed-scaled MET or Weight-calibrated MET (+ optional strength volume boost)
    base_met = MODALITY_METS.get(modality, 5.0)
    int_mult = INTENSITY_MULTIPLIERS.get(intensity, 1.0)
    effective_met = base_met * int_mult
    method_used = 'Weight-Calibrated MET'
    extra_note = ''

    if modality == 'cycling' and derived_speed is not None and 5.0 <= derived_speed <= 55.0:
        if derived_speed < 16:
            effective_met = 4.0
        elif derived_speed < 19:
            effective_met = 6.0
        elif derived_speed < 22.5:
            effective_met = 8.0
        elif derived_speed < 26:
            effective_met = 10.0
        else:
            effective_met = 12.0
        method_used = 'Cycling Speed MET (Compendium)'
        extra_note = f' @ {derived_speed:.1f} km/h'
    elif modality == 'gym' and strength_volume_kg is not None and float(strength_volume_kg) > 0:
        density = float(strength_volume_kg) / max(1.0, mins)
        # Active resistance density lifts effective MET between 4.5 and 7.5
        vol_factor = min(1.35, max(0.85, 0.85 + (density / 500.0) * 0.5))
        effective_met = round(base_met * vol_factor, 2)
        method_used = 'Strength Volume Density MET'
        extra_note = f' ({round(float(strength_volume_kg)):,} kg volume)'

    kcal_per_min = (effective_met * 3.5 * weight) / 200.0
    net_kcal_per_min = (max(0.5, effective_met - 1.0) * 3.5 * weight) / 200.0
    total_kcal = max(1, round(kcal_per_min * mins))
    net_kcal = max(1, round(net_kcal_per_min * mins))
    formula = (
        f'{method_used}: MET {effective_met:.1f}{extra_note} × 3.5 × {weight:.1f} kg ÷ 200 × '
        f'{mins:.0f} min = {total_kcal} kcal ({net_kcal} net active)'
    )
    return {
        'calories_burned': total_kcal,
        'net_calories_burned': net_kcal,
        'kcal_per_min': round(kcal_per_min, 2),
        'method_used': method_used,
        'formula_summary': formula,
        'karvonen_zone': karvonen_zone,
        'speed_kmh_used': round(derived_speed, 2) if derived_speed else None,
        'pace_min_per_km': round(60.0 / derived_speed, 2) if derived_speed and derived_speed > 0 else None,
    }


def _format_pace(speed_kmh):
    if not speed_kmh or speed_kmh <= 0:
        return None
    total_min = 60.0 / speed_kmh
    m = int(total_min)
    s = round((total_min - m) * 60)
    if s == 60:
        m += 1
        s = 0
    return f'{m}:{s:02d} /km'


def solve_workout_target(
    modality='running',
    target_calories=300,
    duration_minutes=30,
    incline_pct=0.0,
    physiology=None,
    plan_level=None,
):
    """Inverse metabolic solver: compute speed, pace, and HR zone needed to burn target_calories."""
    phys = resolve_user_physiology(physiology)
    weight = phys['weight_kg']
    age = phys['age_years']
    sex = phys['sex']
    rhr = phys['resting_hr']
    target_kcal = max(30, min(3000, float(target_calories or 300)))
    mins = max(5, min(240, float(duration_minutes or 30)))
    grade = max(0.0, min(0.20, float(incline_pct or 0.0) / 100.0))

    needed_kcal_per_min = target_kcal / mins
    needed_vo2 = (needed_kcal_per_min * 200.0) / weight
    needed_met = round(needed_vo2 / 3.5, 2)
    zones = calculate_karvonen_zones(age, rhr)

    # Solve Keytel equation in reverse for required average heart rate
    kj_per_min = needed_kcal_per_min * 4.184
    if sex == 'male':
        req_hr = (kj_per_min + 55.0969 - 0.1988 * weight - 0.2017 * age) / 0.6309
    elif sex == 'female':
        req_hr = (kj_per_min + 20.4022 + 0.1263 * weight - 0.074 * age) / 0.4472
    else:
        req_hr_m = (kj_per_min + 55.0969 - 0.1988 * weight - 0.2017 * age) / 0.6309
        req_hr_f = (kj_per_min + 20.4022 + 0.1263 * weight - 0.074 * age) / 0.4472
        req_hr = (req_hr_m + req_hr_f) / 2.0

    req_hr_clamped = max(zones['resting_hr'] + 15, min(zones['hr_max'], round(req_hr)))
    hrr_pct = round(((req_hr_clamped - zones['resting_hr']) / max(1, zones['hr_reserve'])) * 100)
    matched_zone = next(
        (z for z in zones['zones'] if z['min_bpm'] <= req_hr_clamped <= z['max_bpm']),
        zones['zones'][-1],
    )

    # Solve ACSM speed for walking / running
    required_speed_kmh = None
    speed_note = None
    if modality in ('running', 'walking'):
        # Try running formula first if VO2 corresponds to >= 8 km/h, else walking formula
        v_run_m_min = max(0.0, (needed_vo2 - 3.5) / (0.2 + 0.9 * grade))
        speed_run = (v_run_m_min * 60.0) / 1000.0
        v_walk_m_min = max(0.0, (needed_vo2 - 3.5) / (0.1 + 1.8 * grade))
        speed_walk = (v_walk_m_min * 60.0) / 1000.0

        if modality == 'running' and speed_run >= 7.0:
            required_speed_kmh = round(speed_run, 1)
            speed_note = f'ACSM Running @ {required_speed_kmh:.1f} km/h ({_format_pace(required_speed_kmh)})'
        else:
            required_speed_kmh = round(max(2.5, speed_walk if modality == 'walking' else speed_run), 1)
            eq_name = 'ACSM Walking' if required_speed_kmh < 8.0 else 'ACSM Running'
            speed_note = f'{eq_name} @ {required_speed_kmh:.1f} km/h ({_format_pace(required_speed_kmh)})'

    # Suggest adjusted duration if target rate exceeds comfortable Zone 4 (> 85% HRR) or if Recovery Day
    safety_notice = None
    recommended_alt = None
    if plan_level == 0 and (hrr_pct > 60 or needed_met > 6.0 or modality in ('running', 'hiit')):
        safe_hr = round(zones['resting_hr'] + 0.58 * zones['hr_reserve'])
        safe_burn = compute_workout_burn(
            modality='walking', duration_minutes=mins, physiology=phys, avg_hr=safe_hr
        )
        safe_kcal_per_min = max(3.5, safe_burn['calories_burned'] / mins)
        alt_mins = round(target_kcal / safe_kcal_per_min)
        safety_notice = (
            f"Today's AI recommendation is Active Recovery (Zone 1–2 <= 60% HRR). "
            f'Reaching {round(target_kcal)} kcal in {round(mins)} min would demand ~{needed_met:.1f} MET / {hrr_pct}% HRR ({req_hr_clamped} bpm).'
        )
        recommended_alt = f'Safer option: {alt_mins} min brisk walk at ~{safe_hr} bpm (Zone 1–2) for the same {round(target_kcal)} kcal burn.'
    elif req_hr > zones['hr_max'] * 0.92:
        safe_kcal_per_min = max(4.0, (0.80 * (needed_vo2 * weight / 200.0)))
        alt_mins = round(target_kcal / safe_kcal_per_min)
        safety_notice = (
            f'Burning {round(target_kcal)} kcal in {round(mins)} min requires very high intensity (~{needed_met:.1f} MET / {hrr_pct}% HRR).'
        )
        recommended_alt = f'More sustainable option: extend session to ~{alt_mins} min at moderate Zone 2–3 effort.'

    return {
        'modality': modality,
        'target_calories': round(target_kcal),
        'duration_minutes': round(mins),
        'incline_pct': round(float(incline_pct or 0.0), 1),
        'weight_kg': weight,
        'required_kcal_per_min': round(needed_kcal_per_min, 2),
        'required_met': needed_met,
        'required_speed_kmh': required_speed_kmh,
        'required_pace': _format_pace(required_speed_kmh),
        'speed_formula_note': speed_note,
        'target_hr_bpm': req_hr_clamped,
        'target_hrr_pct': hrr_pct,
        'target_zone': matched_zone,
        'safety_notice': safety_notice,
        'recommended_alternative': recommended_alt,
        'formula_explanation': (
            f'For {weight:.1f} kg burning {round(target_kcal)} kcal in {round(mins)} min = '
            f'{needed_kcal_per_min:.1f} kcal/min (~{needed_met:.1f} MET). '
            + (speed_note + f' · ~{req_hr_clamped} bpm ({matched_zone["name"]}).'
               if speed_note else f'Target average heart rate ~{req_hr_clamped} bpm ({matched_zone["name"]}).')
        ),
        'non_clinical_note': NON_CLINICAL_DISCLAIMER,
    }


def _ema_smooth(values, alpha=0.35):
    if not values:
        return []
    smoothed = [float(values[0])]
    for val in values[1:]:
        smoothed.append(alpha * float(val) + (1.0 - alpha) * smoothed[-1])
    return smoothed


def calculate_daily_metabolic_summary(profile, recent_logs=None, recent_activities=None):
    """Build a fully transparent metabolic + adaptive TDEE breakdown for Profile, Check-In & Dashboard."""
    phys = resolve_user_physiology(profile)
    bmr_info = calculate_bmr(phys['weight_kg'], phys['height_cm'], phys['age_years'], phys['sex'])
    bmr = bmr_info['bmr']

    # Baseline non-exercise daily movement overhead (excluding step burn & workouts so nothing double-counts)
    lifestyle_overhead = round(bmr * 0.15)

    logs = list(recent_logs or [])
    non_sim_logs = [l for l in logs if not getattr(l, 'is_simulated', False)]
    step_samples = [float(l.steps) for l in non_sim_logs[:7] if getattr(l, 'steps', None) is not None]
    avg_steps = round(sum(step_samples) / len(step_samples)) if step_samples else phys['baseline_steps']
    step_kcal = round(0.04 * (phys['weight_kg'] / 70.0) * avg_steps)

    # Average daily structured workout calories from logged activities over last 7 days
    acts = list(recent_activities or [])
    workout_total_7d = 0
    for act in acts:
        cal = None
        if isinstance(act, dict):
            cal = act.get('calories')
        else:
            notes = getattr(act, 'notes', '') or ''
            if notes.startswith('{') and notes.endswith('}'):
                try:
                    import json
                    cal = json.loads(notes).get('calories')
                except Exception:
                    cal = None
            if cal is None and getattr(act, 'duration_minutes', None):
                cal = compute_workout_burn('other', act.duration_minutes, 'moderate', phys)['calories_burned']
        if cal:
            workout_total_7d += int(cal)
    avg_daily_workout_kcal = round(workout_total_7d / 7.0) if workout_total_7d > 0 else 0

    formula_tdee = bmr + lifestyle_overhead + step_kcal + avg_daily_workout_kcal

    # 14-to-21 day Adaptive TDEE calibration using paired weight_kg + calories_intake
    paired = []
    for l in sorted(non_sim_logs, key=lambda x: getattr(x, 'date', '')):
        w = getattr(l, 'weight_kg', None)
        c = getattr(l, 'calories_intake', None)
        d_str = getattr(l, 'date', None)
        if w is not None and c is not None and d_str:
            paired.append({'date': d_str, 'weight_kg': float(w), 'calories': float(c)})

    adaptive = {
        'status': 'collecting_data',
        'paired_days': len(paired),
        'required_days': 4,
        'offset_kcal': 0,
        'observed_tdee': None,
        'trend_weight_start': None,
        'trend_weight_end': None,
        'avg_intake_kcal': round(sum(p['calories'] for p in paired) / len(paired)) if paired else None,
        'explanation': (
            f'Logged {len(paired)} of 4 minimum paired weight + calorie check-ins needed '
            'to personalize your metabolism with 14-day trend tracking.'
        ),
    }

    if len(paired) >= 4:
        try:
            d0 = datetime.strptime(paired[0]['date'], '%Y-%m-%d').date()
            d1 = datetime.strptime(paired[-1]['date'], '%Y-%m-%d').date()
            span_days = max(1, (d1 - d0).days)
        except Exception:
            span_days = len(paired)

        if span_days >= 6:
            weights_ema = _ema_smooth([p['weight_kg'] for p in paired])
            delta_w = weights_ema[-1] - weights_ema[0]
            avg_intake = sum(p['calories'] for p in paired) / len(paired)
            observed_tdee = round(avg_intake - (delta_w * 7700.0 / span_days))
            raw_offset = observed_tdee - formula_tdee
            clamped_offset = max(-350, min(350, raw_offset))
            direction = 'faster' if clamped_offset >= 0 else 'slower'
            adaptive = {
                'status': 'calibrated',
                'paired_days': len(paired),
                'span_days': span_days,
                'required_days': 4,
                'offset_kcal': clamped_offset,
                'observed_tdee': observed_tdee,
                'trend_weight_start': round(weights_ema[0], 2),
                'trend_weight_end': round(weights_ema[-1], 2),
                'avg_intake_kcal': round(avg_intake),
                'explanation': (
                    f'Across {span_days} days ({len(paired)} check-ins), smoothed weight shifted '
                    f'{delta_w:+.2f} kg on {round(avg_intake):,} avg kcal/day -> observed burn '
                    f'~{observed_tdee:,} kcal/day ({abs(clamped_offset)} kcal/day {direction} than formula baseline).'
                ),
            }

    effective_tdee = formula_tdee + adaptive['offset_kcal']
    goal_cfg = GOAL_ADJUSTMENTS[phys['calorie_goal_mode']]
    raw_target = effective_tdee + goal_cfg['delta']
    safe_floor = max(1200, round(bmr * 0.95))
    recommended_intake = max(safe_floor, raw_target)
    floor_applied = raw_target < safe_floor

    karvonen = calculate_karvonen_zones(phys['age_years'], phys['resting_hr'])

    drivers = [
        {
            'key': 'bmr',
            'label': 'Resting Metabolism (BMR)',
            'kcal': bmr,
            'detail': bmr_info['formula'],
        },
        {
            'key': 'lifestyle',
            'label': 'Daily Non-Exercise Overhead (15% BMR)',
            'kcal': lifestyle_overhead,
            'detail': 'Standing, digestion (TEF), posture & routine daily movement',
        },
        {
            'key': 'steps',
            'label': f'Walking / Steps NEAT ({avg_steps:,} steps/day)',
            'kcal': step_kcal,
            'detail': f'0.04 kcal × ({phys["weight_kg"]:.1f} / 70 kg) × {avg_steps:,} avg steps',
        },
        {
            'key': 'workouts',
            'label': 'Logged Exercise Avg (7-day mean)',
            'kcal': avg_daily_workout_kcal,
            'detail': f'{workout_total_7d:,} active workout kcal logged across last 7 days ÷ 7',
        },
    ]
    if adaptive['offset_kcal'] != 0:
        drivers.append({
            'key': 'adaptive',
            'label': 'Adaptive Metabolism Calibration',
            'kcal': adaptive['offset_kcal'],
            'detail': adaptive['explanation'],
        })
    if goal_cfg['delta'] != 0:
        drivers.append({
            'key': 'goal',
            'label': goal_cfg['label'],
            'kcal': goal_cfg['delta'],
            'detail': (
                f'Safely floored at {safe_floor:,} kcal (≥95% BMR) for non-clinical recovery.'
                if floor_applied else 'Sustainable lifestyle energy balance target.'
            ),
        })

    return {
        'physiology': phys,
        'bmr': bmr_info,
        'formula_tdee': formula_tdee,
        'effective_tdee': effective_tdee,
        'goal_mode': phys['calorie_goal_mode'],
        'goal_label': goal_cfg['label'],
        'recommended_intake_kcal': recommended_intake,
        'safe_floor_kcal': safe_floor,
        'floor_applied': floor_applied,
        'adaptive_calibration': adaptive,
        'karvonen_zones': karvonen,
        'drivers': drivers,
        'non_clinical_note': NON_CLINICAL_DISCLAIMER,
    }
