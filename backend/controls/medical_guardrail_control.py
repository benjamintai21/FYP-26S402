"""Control Layer — Non-Clinical Medical Precaution Safety Guardrails."""

PLAN_LABELS = {
    0: 'Active Recovery: 30-Minute Light Walk',
    1: 'Moderate Cardio & Tempo Training',
    2: 'High-Intensity Interval Training',
}

NON_CLINICAL_GUARDRAIL_DISCLAIMER = (
    'Non-clinical lifestyle safety guardrail only — Healthy360 does not diagnose, treat, '
    'or prescribe medical or exercise plans. Always follow your licensed physician or specialist guidance.'
)

MEDICAL_CONDITIONS_CATALOG = {
    'diabetes': {
        'code': 'diabetes',
        'label': 'Diabetes (Type 1 / Type 2)',
        'category': 'Metabolic',
        'max_plan_level': 1,
        'max_hr_zone': 3,
        'max_hrr_pct': 75,
        'deficit_cap_kcal': -250,
        'disable_calorie_deficit': False,
        'low_impact_only': False,
        'recommended_modalities': ['walking', 'cycling', 'yoga'],
        'guidance': (
            'Steady-state aerobic pacing (Zone 2-3) supports consistent energy without abrupt intensity spikes. '
            'Follow your clinician\'s blood-glucose monitoring plan around activity and keep fast-acting carbs accessible.'
        ),
        'meal_note': (
            'Focus on high-fiber whole foods and balanced meal timing; verify carbohydrate portions with your dietitian or care team.'
        ),
    },
    'hypertension': {
        'code': 'hypertension',
        'label': 'Hypertension (High Blood Pressure)',
        'category': 'Cardiovascular',
        'max_plan_level': 1,
        'max_hr_zone': 3,
        'max_hrr_pct': 75,
        'deficit_cap_kcal': None,
        'disable_calorie_deficit': False,
        'low_impact_only': False,
        'recommended_modalities': ['walking', 'cycling', 'yoga'],
        'guidance': (
            'Automated plans are capped at Moderate Cardio (Zone 2-3) to avoid sudden blood-pressure spikes from maximal HIIT or breath-holding. '
            'Keep breathing steady and follow your physician\'s blood-pressure targets.'
        ),
        'meal_note': 'Prefer whole, minimally processed foods and moderate sodium intake per your clinician\'s guidance.',
    },
    'asthma': {
        'code': 'asthma',
        'label': 'Asthma / Respiratory Sensitivity',
        'category': 'Respiratory',
        'max_plan_level': 1,
        'max_hr_zone': 3,
        'max_hrr_pct': 78,
        'deficit_cap_kcal': None,
        'disable_calorie_deficit': False,
        'low_impact_only': False,
        'recommended_modalities': ['walking', 'cycling', 'yoga'],
        'guidance': (
            'Include a 5-10 minute gradual warm-up and paced breathing. Avoid abrupt all-out sprints; '
            'follow your clinician\'s asthma action plan and stop immediately if wheezing or chest tightness occurs.'
        ),
        'meal_note': 'Stay steadily hydrated throughout the day to support airway comfort.',
    },
    'joint_mobility': {
        'code': 'joint_mobility',
        'label': 'Joint, Knee, or Back Sensitivity',
        'category': 'Musculoskeletal',
        'max_plan_level': 1,
        'max_hr_zone': 3,
        'max_hrr_pct': 75,
        'deficit_cap_kcal': None,
        'disable_calorie_deficit': False,
        'low_impact_only': True,
        'recommended_modalities': ['cycling', 'yoga', 'walking'],
        'guidance': (
            'Low-impact movement (cycling, gentle yoga, flat walking) is prioritized over high-impact intervals to limit joint loading. '
            'Stop any movement that triggers sharp joint pain.'
        ),
        'meal_note': 'Prioritize whole foods rich in protein and micronutrients to support routine tissue recovery.',
    },
    'cardiac_history': {
        'code': 'cardiac_history',
        'label': 'Cardiac History / Heart Precaution',
        'category': 'Cardiovascular (High Precaution)',
        'max_plan_level': 0,
        'max_hr_zone': 2,
        'max_hrr_pct': 65,
        'deficit_cap_kcal': 0,
        'disable_calorie_deficit': True,
        'low_impact_only': True,
        'recommended_modalities': ['walking', 'yoga'],
        'guidance': (
            'Automated recommendations are strictly capped at light Active Recovery (Zone 1-2). '
            'Obtain explicit medical clearance from your cardiologist or doctor before increasing intensity.'
        ),
        'meal_note': 'Calorie-deficit modes are paused automatically; follow your cardiologist or dietitian\'s nutrition plan.',
    },
    'pregnancy_postpartum': {
        'code': 'pregnancy_postpartum',
        'label': 'Pregnancy / Postpartum Recovery',
        'category': 'Maternal Wellness',
        'max_plan_level': 1,
        'max_hr_zone': 2,
        'max_hrr_pct': 70,
        'deficit_cap_kcal': 0,
        'disable_calorie_deficit': True,
        'low_impact_only': True,
        'recommended_modalities': ['walking', 'yoga'],
        'guidance': (
            'Calorie-deficit targets are disabled and movement is capped at conversational Zone 1-2 intensity. '
            'Follow your obstetrician or midwife\'s personalized activity guidance.'
        ),
        'meal_note': 'Energy deficit targets are disabled to prioritize adequate daily nourishment; consult your care team.',
    },
}


def list_medical_conditions_catalog() -> list[dict]:
    """Return UI-ready catalog of supported self-reported lifestyle precaution conditions."""
    return [
        {
            'code': cfg['code'],
            'label': cfg['label'],
            'category': cfg['category'],
            'maxPlanLevel': cfg['max_plan_level'],
            'maxPlanLabel': PLAN_LABELS[cfg['max_plan_level']],
            'maxHrZone': cfg['max_hr_zone'],
            'disableCalorieDeficit': cfg['disable_calorie_deficit'],
            'lowImpactOnly': cfg['low_impact_only'],
            'guidance': cfg['guidance'],
        }
        for cfg in MEDICAL_CONDITIONS_CATALOG.values()
    ]


def validate_medical_conditions(raw_conditions) -> list[str]:
    """Validate and normalize a list of self-reported precaution condition codes."""
    if raw_conditions is None:
        return []
    if not isinstance(raw_conditions, list):
        raise ValueError('medicalConditions must be a list of condition codes')
    normalized = []
    seen = set()
    for item in raw_conditions:
        if not isinstance(item, str):
            raise ValueError('Each medical condition code must be a string')
        code = item.strip().lower()
        if not code or code == 'none':
            continue
        if code not in MEDICAL_CONDITIONS_CATALOG:
            valid = ', '.join(sorted(MEDICAL_CONDITIONS_CATALOG.keys()))
            raise ValueError(f'Unsupported medical condition "{code}". Supported: {valid}')
        if code not in seen:
            seen.add(code)
            normalized.append(code)
    return normalized


def evaluate_medical_guardrails(
    conditions: list[str] | None,
    raw_plan_level: int = 1,
    goal_mode: str = 'maintain',
    raw_goal_delta: int = 0,
) -> dict:
    """Apply deterministic non-clinical lifestyle safety caps based on self-reported precautions."""
    active_codes = [c for c in (conditions or []) if c in MEDICAL_CONDITIONS_CATALOG]
    if not active_codes:
        return {
            'has_precautions': False,
            'active_conditions': [],
            'original_plan_level': raw_plan_level,
            'adjusted_plan_level': raw_plan_level,
            'was_capped': False,
            'max_plan_level': 2,
            'max_hr_zone': None,
            'max_hrr_pct': None,
            'low_impact_only': False,
            'disable_calorie_deficit': False,
            'effective_goal_delta': raw_goal_delta,
            'calorie_cap_applied': False,
            'recommended_modalities': ['walking', 'cycling', 'yoga'],
            'summary_notice': None,
            'non_clinical_disclaimer': NON_CLINICAL_GUARDRAIL_DISCLAIMER,
        }

    configs = [MEDICAL_CONDITIONS_CATALOG[c] for c in active_codes]
    max_plan_level = min(cfg['max_plan_level'] for cfg in configs)
    max_hr_zone = min(cfg['max_hr_zone'] for cfg in configs)
    max_hrr_pct = min(cfg['max_hrr_pct'] for cfg in configs)
    low_impact_only = any(cfg['low_impact_only'] for cfg in configs)
    disable_deficit = any(cfg['disable_calorie_deficit'] for cfg in configs)

    # Intersect preferred safe modalities (fallback to walking + yoga)
    modality_sets = [set(cfg['recommended_modalities']) for cfg in configs]
    shared_modalities = set.intersection(*modality_sets) if modality_sets else {'walking', 'yoga'}
    ordered_modalities = [m for m in ('walking', 'cycling', 'yoga') if m in shared_modalities] or ['walking', 'yoga']

    adjusted_plan_level = min(raw_plan_level, max_plan_level)
    was_capped = adjusted_plan_level < raw_plan_level

    effective_goal_delta = raw_goal_delta
    calorie_cap_applied = False
    if goal_mode == 'mild_deficit' and raw_goal_delta < 0:
        if disable_deficit:
            effective_goal_delta = 0
            calorie_cap_applied = True
        else:
            caps = [cfg['deficit_cap_kcal'] for cfg in configs if cfg['deficit_cap_kcal'] is not None]
            if caps:
                strictest_cap = max(caps)  # e.g. -250 is stricter (closer to 0) than -350
                if raw_goal_delta < strictest_cap:
                    effective_goal_delta = strictest_cap
                    calorie_cap_applied = True

    labels = [cfg['label'] for cfg in configs]
    if was_capped:
        summary_notice = (
            f'Safety Guardrail Applied ({", ".join(labels)}): intensity capped from '
            f'{PLAN_LABELS[raw_plan_level]} to {PLAN_LABELS[adjusted_plan_level]} (max Heart Rate Zone {max_hr_zone}, <= {max_hrr_pct}% HRR).'
        )
    else:
        summary_notice = (
            f'Active Lifestyle Precautions ({", ".join(labels)}): recommendations stay within '
            f'max Heart Rate Zone {max_hr_zone} (<= {max_hrr_pct}% HRR).'
        )

    return {
        'has_precautions': True,
        'active_conditions': [
            {
                'code': cfg['code'],
                'label': cfg['label'],
                'category': cfg['category'],
                'maxPlanLevel': cfg['max_plan_level'],
                'maxHrZone': cfg['max_hr_zone'],
                'guidance': cfg['guidance'],
                'mealNote': cfg['meal_note'],
            }
            for cfg in configs
        ],
        'original_plan_level': raw_plan_level,
        'adjusted_plan_level': adjusted_plan_level,
        'was_capped': was_capped,
        'max_plan_level': max_plan_level,
        'max_hr_zone': max_hr_zone,
        'max_hrr_pct': max_hrr_pct,
        'low_impact_only': low_impact_only,
        'disable_calorie_deficit': disable_deficit,
        'effective_goal_delta': effective_goal_delta,
        'calorie_cap_applied': calorie_cap_applied,
        'recommended_modalities': ordered_modalities,
        'summary_notice': summary_notice,
        'non_clinical_disclaimer': NON_CLINICAL_GUARDRAIL_DISCLAIMER,
    }
