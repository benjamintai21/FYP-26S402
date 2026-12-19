"""Control Layer — Onboarding, User Profile & Preferences Controllers."""
from decimal import Decimal

from entities.database import SessionLocal
from entities.models import FitnessGoal, User, UserPreference, UserProfile
from controls.bootstrap_control import MEMBER_ROLES
from controls.medical_guardrail_control import list_medical_conditions_catalog, validate_medical_conditions
from controls.metabolic_control import calculate_daily_metabolic_summary, resolve_user_physiology
from controls.ml.service import InvalidMetricError, RecommendationService
from controls.pdpa_control import get_sensitive_health_record, upsert_sensitive_health_record

_shared_rec_service = None


def _get_rec_service():
    global _shared_rec_service
    if _shared_rec_service is None:
        _shared_rec_service = RecommendationService()
    return _shared_rec_service


def user_payload(user):
    status = getattr(user, 'account_status', None) or ('active' if user.is_active else 'suspended')
    payload = {
        'user_id': user.user_id, 'email': user.email, 'name': user.name,
        'onboarded': user.onboarded, 'role': user.role, 'is_active': user.is_active,
        'account_status': status,
        'points_balance': getattr(user, 'points_balance', 0) or 0,
    }
    if user.role == 'business':
        bp = getattr(user, 'business_profile_json', None) or {}
        if not isinstance(bp, dict):
            bp = {}
        payload.update({
            'businessName': user.name,
            'businessCategory': bp.get('category', ''),
            'businessDescription': bp.get('description', ''),
            'businessLocation': bp.get('location', ''),
            'businessContact': bp.get('contact', ''),
        })
    return payload


def profile_payload(profile, include_confidential=False, db=None):
    phys = resolve_user_physiology(profile)
    payload = {
        'ageBracket': profile.age_bracket,
        'activityLevel': profile.activity_tier,
        'displayName': profile.display_name,
        'baseline': {
            'sleep': float(profile.target_sleep_hours), 'heartRate': profile.baseline_resting_hr,
            'steps': profile.baseline_steps, 'fatigue': profile.baseline_fatigue,
        },
        'bodyMetrics': {
            'weightKg': phys['weight_kg'],
            'heightCm': phys['height_cm'],
            'sex': phys['sex'],
            'ageYears': phys['age_years'],
            'calorieGoalMode': phys['calorie_goal_mode'],
            'usingDefaults': phys['using_defaults'],
        },
    }
    if include_confidential and db is not None:
        sensitive = get_sensitive_health_record(db, profile.pseudonym_token)
        payload['medicalConditions'] = sensitive['conditions']
        payload['precautionNotes'] = sensitive['precautionNotes']
        payload['clinicianCleared'] = sensitive['clinicianCleared']
        payload['healthPrecautionsMeta'] = {
            'encryptedAtRest': sensitive['encryptedAtRest'],
            'classification': sensitive['classification'],
            'updatedAt': sensitive['updatedAt'],
            'catalog': list_medical_conditions_catalog(),
        }
    return payload


def assess_onboarding_ctrl(data, rec_service=None):
    if not isinstance(data, dict):
        return {'error': 'Assessment data must be a JSON object'}, 400

    objective = data.get('objective', 'Build sustainable daily energy & beat mid-day crashes')
    motivation = data.get('motivation', 'Feel more energetic and build healthy routines')
    goals = data.get('goals') if isinstance(data.get('goals'), dict) else {}
    ratings = data.get('ratings') if isinstance(data.get('ratings'), dict) else {}
    age_bracket = data.get('ageBracket', '30-44')
    activity_level = data.get('activityLevel', 'moderate')
    baseline = data.get('baseline') if isinstance(data.get('baseline'), dict) else {}
    body_metrics = data.get('bodyMetrics') if isinstance(data.get('bodyMetrics'), dict) else {}

    sleep = baseline.get('sleep')
    if sleep is None:
        sleep = goals.get('sleepHours', 7.0)
    try:
        sleep = float(sleep)
    except (TypeError, ValueError):
        sleep = 7.0
    sleep = round(min(max(sleep, 3.0), 12.0), 1)

    heart_rate = baseline.get('heartRate')
    try:
        heart_rate = float(heart_rate) if heart_rate is not None else 72.0
    except (TypeError, ValueError):
        heart_rate = 72.0
    heart_rate = int(min(max(heart_rate, 45.0), 110.0))

    steps = baseline.get('steps')
    if steps is None:
        steps = goals.get('dailySteps', 7500)
    try:
        steps = float(steps)
    except (TypeError, ValueError):
        steps = 7500.0
    steps = int(min(max(steps, 1000.0), 20000.0))

    fatigue = baseline.get('fatigue')
    if fatigue is None:
        energy = float(ratings.get('energyLevel', 3))
        stress = float(ratings.get('stressLevel', 3))
        recovery = float(ratings.get('recoveryQuality', 3))
        fatigue = (6.0 - energy) * 0.9 + stress * 0.9 + (6.0 - recovery) * 0.4
    try:
        fatigue = float(fatigue)
    except (TypeError, ValueError):
        fatigue = 5.0
    fatigue = round(min(max(fatigue, 1.0), 10.0), 1)

    try:
        medical_conditions = validate_medical_conditions(data.get('medicalConditions'))
    except ValueError as err:
        return {'error': str(err)}, 400

    clean_metrics = {'sleep': sleep, 'heartRate': heart_rate, 'steps': steps, 'fatigue': fatigue}
    svc = rec_service or _get_rec_service()
    try:
        ml_result = svc.recommend(clean_metrics, medical_conditions=medical_conditions)
    except InvalidMetricError as err:
        return {'error': str(err)}, 400

    plan_class = ml_result['plan_level']

    try:
        w_kg = round(min(max(float(body_metrics.get('weightKg', 70.0)), 30.0), 250.0), 1)
    except (TypeError, ValueError):
        w_kg = 70.0
    try:
        h_cm = round(min(max(float(body_metrics.get('heightCm', 170.0)), 100.0), 240.0), 1)
    except (TypeError, ValueError):
        h_cm = 170.0
    sex_val = str(body_metrics.get('sex') or 'other').strip().lower()
    if sex_val not in ('male', 'female', 'other'):
        sex_val = 'other'
    try:
        age_yrs = int(body_metrics['ageYears']) if body_metrics.get('ageYears') is not None else None
        if age_yrs is not None:
            age_yrs = min(max(age_yrs, 16), 100)
    except (TypeError, ValueError):
        age_yrs = None
    goal_mode = str(body_metrics.get('calorieGoalMode') or 'maintain').strip()
    if goal_mode not in ('maintain', 'mild_deficit', 'lean_surplus'):
        goal_mode = 'maintain'

    metabolic_preview = calculate_daily_metabolic_summary({
        'weight_kg': w_kg, 'height_cm': h_cm, 'sex': sex_val, 'age_years': age_yrs,
        'age_bracket': age_bracket, 'baseline_resting_hr': heart_rate,
        'baseline_steps': steps, 'calorie_goal_mode': goal_mode,
    }, medical_conditions=medical_conditions)

    roadmaps = {
        0: [
            {'day': 'Days 1-2', 'focus': 'Restorative Pacing', 'action': f'Prioritize your {sleep}h sleep target and gentle mobility walking.'},
            {'day': 'Days 3-4', 'focus': 'Parasympathetic Reset', 'action': 'Light stretching, breathwork, and reducing physical strain.'},
            {'day': 'Days 5-7', 'focus': 'Readiness Re-check', 'action': 'Daily 20-30 min walk; monitor resting HR stabilization below 72 bpm.'},
        ],
        1: [
            {'day': 'Days 1-2', 'focus': 'Aerobic Foundation', 'action': f'Maintain {steps:,} daily steps with moderate-effort walking or cycling.'},
            {'day': 'Days 3-4', 'focus': 'Steady-State Tempo', 'action': '30-45 min Zone 2 aerobic pacing + posture mobility drills.'},
            {'day': 'Days 5-7', 'focus': 'Consistency Pacing', 'action': 'Active recovery day followed by endurance progression.'},
        ],
        2: [
            {'day': 'Days 1-2', 'focus': 'Progressive Conditioning', 'action': 'High-intensity intervals or strength circuit calibrated to low fatigue score.'},
            {'day': 'Days 3-4', 'focus': 'Recovery Balancing', 'action': f'Enforce {sleep}h restorative sleep to sustain training adaptations.'},
            {'day': 'Days 5-7', 'focus': 'Peak Output', 'action': f'Full-body conditioning target with {steps:,} step baseline.'},
        ],
    }

    return {
        'project_id': 'CSIT-26-S4-03',
        **ml_result,
        'calibrated_baseline': {
            'sleep': sleep, 'heartRate': heart_rate, 'steps': steps, 'fatigue': fatigue,
            'ageBracket': age_bracket, 'activityLevel': activity_level,
            'bodyMetrics': {
                'weightKg': w_kg, 'heightCm': h_cm, 'sex': sex_val,
                'ageYears': metabolic_preview['physiology']['age_years'], 'calorieGoalMode': goal_mode,
            },
        },
        'metabolic_preview': metabolic_preview,
        'personalized_profile': {
            'objective': objective, 'motivation': motivation, 'goals': goals,
            'ratings': ratings, 'roadmap': roadmaps.get(plan_class, roadmaps[1]),
        },
    }, 200


def _parse_body_metrics(bm_input):
    parsed_bm = {}
    if bm_input is None:
        return parsed_bm, None
    if not isinstance(bm_input, dict):
        return None, ('Body metrics must be an object', 400)
    if 'weightKg' in bm_input and bm_input['weightKg'] is not None:
        try:
            w_val = float(bm_input['weightKg'])
            if not 30.0 <= w_val <= 250.0:
                return None, ('Weight must be between 30.0 and 250.0 kg', 400)
            parsed_bm['weight_kg'] = round(w_val, 1)
        except (TypeError, ValueError):
            return None, ('Weight must be a valid number', 400)
    if 'heightCm' in bm_input and bm_input['heightCm'] is not None:
        try:
            h_val = float(bm_input['heightCm'])
            if not 100.0 <= h_val <= 240.0:
                return None, ('Height must be between 100 and 240 cm', 400)
            parsed_bm['height_cm'] = round(h_val, 1)
        except (TypeError, ValueError):
            return None, ('Height must be a valid number', 400)
    if 'sex' in bm_input and bm_input['sex'] is not None:
        s_val = str(bm_input['sex']).strip().lower()
        if s_val not in ('male', 'female', 'other'):
            return None, ('Sex must be male, female, or other', 400)
        parsed_bm['sex'] = s_val
    if 'ageYears' in bm_input and bm_input['ageYears'] is not None:
        try:
            a_val = int(bm_input['ageYears'])
            if not 16 <= a_val <= 100:
                return None, ('Age must be between 16 and 100 years', 400)
            parsed_bm['age_years'] = a_val
        except (TypeError, ValueError):
            return None, ('Age must be a whole number', 400)
    if 'calorieGoalMode' in bm_input and bm_input['calorieGoalMode'] is not None:
        m_val = str(bm_input['calorieGoalMode']).strip()
        if m_val not in ('maintain', 'mild_deficit', 'lean_surplus'):
            return None, ('Invalid calorie goal mode', 400)
        parsed_bm['calorie_goal_mode'] = m_val
    return parsed_bm, None


def complete_onboarding_ctrl(user_id: str, data):
    if not isinstance(data, dict) or not isinstance(data.get('baseline'), dict):
        return {'error': 'A profile and baseline are required'}, 400
    age, activity = data.get('ageBracket'), data.get('activityLevel')
    if age not in ('18-29', '30-44', '45-59', '60+') or activity not in ('sedentary', 'light', 'moderate', 'very_active'):
        return {'error': 'Invalid age bracket or activity level'}, 400
    baseline = data['baseline']
    ranges = {'sleep': (3, 12), 'heartRate': (45, 110), 'steps': (1000, 20000), 'fatigue': (1, 10)}
    for key, (low, high) in ranges.items():
        value = baseline.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            return {'error': f'Invalid baseline {key}'}, 400
    for key in ('heartRate', 'steps'):
        if int(baseline[key]) != baseline[key]:
            return {'error': f'{key} must be a whole number'}, 400
    if Decimal(str(baseline['sleep'])).as_tuple().exponent < -1:
        return {'error': 'Sleep may have at most one decimal place'}, 400

    parsed_bm, bm_err = _parse_body_metrics(data.get('bodyMetrics'))
    if bm_err:
        return {'error': bm_err[0]}, bm_err[1]

    has_medical_payload = 'medicalConditions' in data or 'precautionNotes' in data or 'clinicianCleared' in data
    parsed_conditions = None
    if 'medicalConditions' in data:
        try:
            parsed_conditions = validate_medical_conditions(data.get('medicalConditions'))
        except ValueError as err:
            return {'error': str(err)}, 400

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        profile.age_bracket = age
        profile.activity_tier = activity
        profile.target_sleep_hours = baseline['sleep']
        profile.baseline_resting_hr = baseline['heartRate']
        profile.baseline_steps = baseline['steps']
        profile.baseline_fatigue = baseline['fatigue']
        for attr, val in parsed_bm.items():
            setattr(profile, attr, val)
        user.onboarded = True

        if has_medical_payload:
            current_sens = get_sensitive_health_record(db, profile.pseudonym_token)
            upsert_sensitive_health_record(
                db,
                profile.pseudonym_token,
                parsed_conditions if parsed_conditions is not None else current_sens['conditions'],
                precaution_notes=str(data.get('precautionNotes', current_sens['precautionNotes']) or ''),
                clinician_cleared=bool(data.get('clinicianCleared', current_sens['clinicianCleared'])),
            )

        goals_data = data.get('goals')
        if isinstance(goals_data, dict):
            prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
            if not prefs:
                prefs = UserPreference(user_id=user.id)
                db.add(prefs)
            if 'workoutType' in goals_data and isinstance(goals_data['workoutType'], str):
                prefs.workout_preferences_json = [goals_data['workoutType']]
            if 'availableMinutes' in goals_data and isinstance(goals_data['availableMinutes'], (int, float)):
                prefs.available_minutes_per_day = int(goals_data['availableMinutes'])

            if db.query(FitnessGoal).filter_by(user_id=user.id).count() == 0:
                if 'dailySteps' in goals_data and isinstance(goals_data['dailySteps'], (int, float)):
                    db.add(FitnessGoal(
                        user_id=user.id, title='Daily Step Target', category='steps',
                        target_value=float(goals_data['dailySteps']), current_value=0, unit='steps', status='active',
                    ))
                if 'sleepHours' in goals_data and isinstance(goals_data['sleepHours'], (int, float)):
                    db.add(FitnessGoal(
                        user_id=user.id, title='Nightly Sleep Target', category='sleep',
                        target_value=float(goals_data['sleepHours']), current_value=0, unit='hours', status='active',
                    ))

        db.commit()
        return {'user': {**user_payload(user), **profile_payload(profile, include_confidential=True, db=db)}}, 200
    finally:
        db.close()


def profile_ctrl(user_id: str, method: str, data=None):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile_obj = db.query(UserProfile).filter_by(user_id=user.id).first()

        if method == 'PUT':
            if not isinstance(data, dict):
                return {'error': 'Profile data must be an object'}, 400
            if profile_obj and 'displayName' in data and isinstance(data['displayName'], str) and data['displayName'].strip():
                profile_obj.display_name = data['displayName'].strip()[:100]
            if 'name' in data and isinstance(data['name'], str) and data['name'].strip():
                user.name = data['name'].strip()[:255]

            if user.role == 'business':
                if 'businessName' in data and isinstance(data['businessName'], str) and data['businessName'].strip():
                    user.name = data['businessName'].strip()[:255]
                bp = dict(user.business_profile_json or {}) if isinstance(user.business_profile_json, dict) else {}
                for json_key, payload_key, limit in (
                    ('category', 'businessCategory', 100), ('description', 'businessDescription', 1000),
                    ('location', 'businessLocation', 255), ('contact', 'businessContact', 150),
                ):
                    if payload_key in data and isinstance(data[payload_key], str):
                        bp[json_key] = data[payload_key].strip()[:limit]
                user.business_profile_json = bp

            if user.role in MEMBER_ROLES and profile_obj:
                if 'ageBracket' in data:
                    if data['ageBracket'] not in ('18-29', '30-44', '45-59', '60+'):
                        return {'error': 'Invalid age bracket'}, 400
                    profile_obj.age_bracket = data['ageBracket']
                if 'activityLevel' in data:
                    if data['activityLevel'] not in ('sedentary', 'light', 'moderate', 'very_active'):
                        return {'error': 'Invalid activity level'}, 400
                    profile_obj.activity_tier = data['activityLevel']
                if 'baseline' in data and isinstance(data['baseline'], dict):
                    baseline = data['baseline']
                    if 'sleep' in baseline and baseline['sleep'] is not None:
                        try:
                            val = float(baseline['sleep'])
                            if not 3.0 <= val <= 12.0:
                                return {'error': 'Sleep must be between 3.0 and 12.0 hours'}, 400
                            profile_obj.target_sleep_hours = round(val, 1)
                        except (TypeError, ValueError):
                            return {'error': 'Sleep must be a valid number'}, 400
                    if 'heartRate' in baseline and baseline['heartRate'] is not None:
                        try:
                            val = int(baseline['heartRate'])
                            if not 45 <= val <= 110:
                                return {'error': 'Resting heart rate must be between 45 and 110 bpm'}, 400
                            profile_obj.baseline_resting_hr = val
                        except (TypeError, ValueError):
                            return {'error': 'Heart rate must be a whole number'}, 400
                    if 'steps' in baseline and baseline['steps'] is not None:
                        try:
                            val = int(baseline['steps'])
                            if not 1000 <= val <= 20000:
                                return {'error': 'Steps must be between 1,000 and 20,000'}, 400
                            profile_obj.baseline_steps = val
                        except (TypeError, ValueError):
                            return {'error': 'Steps must be a whole number'}, 400
                    if 'fatigue' in baseline and baseline['fatigue'] is not None:
                        try:
                            val = float(baseline['fatigue'])
                            if not 1.0 <= val <= 10.0:
                                return {'error': 'Fatigue must be between 1.0 and 10.0'}, 400
                            profile_obj.baseline_fatigue = round(val, 1)
                        except (TypeError, ValueError):
                            return {'error': 'Fatigue must be a valid number'}, 400

                if 'bodyMetrics' in data:
                    parsed_bm, bm_err = _parse_body_metrics(data['bodyMetrics'])
                    if bm_err:
                        return {'error': bm_err[0]}, bm_err[1]
                    for attr, val in parsed_bm.items():
                        setattr(profile_obj, attr, val)

                if any(k in data for k in ('medicalConditions', 'precautionNotes', 'clinicianCleared')):
                    current_sens = get_sensitive_health_record(db, profile_obj.pseudonym_token)
                    next_conditions = current_sens['conditions']
                    if 'medicalConditions' in data:
                        try:
                            next_conditions = validate_medical_conditions(data.get('medicalConditions'))
                        except ValueError as err:
                            return {'error': str(err)}, 400
                    next_notes = (
                        str(data['precautionNotes']) if 'precautionNotes' in data and data['precautionNotes'] is not None
                        else current_sens['precautionNotes']
                    )
                    next_cleared = (
                        bool(data['clinicianCleared']) if 'clinicianCleared' in data
                        else current_sens['clinicianCleared']
                    )
                    upsert_sensitive_health_record(
                        db, profile_obj.pseudonym_token, next_conditions, next_notes, next_cleared
                    )

            db.commit()

        result = user_payload(user)
        if profile_obj and user.role in MEMBER_ROLES:
            result.update(profile_payload(profile_obj, include_confidential=True, db=db))
        if user.role == 'business':
            result['businessName'] = user.name
        return {'user': result}, 200
    finally:
        db.close()


def preferences_ctrl(user_id: str, method: str, data=None):
    if method == 'PUT':
        if not isinstance(data, dict):
            return {'error': 'Preferences must be an object'}, 400
        minutes = data.get('availableMinutes')
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 <= minutes <= 1440:
            return {'error': 'Available minutes must be between 0 and 1440'}, 400
        for key in ('workout', 'dietary'):
            values = data.get(key)
            if not isinstance(values, list) or len(values) > 30 or any(
                not isinstance(item, str) or not item.strip() or len(item) > 100 for item in values
            ):
                return {'error': f'{key} must be a list of preferences'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
        if method == 'PUT':
            if not prefs:
                prefs = UserPreference(user_id=user.id)
                db.add(prefs)
            prefs.available_minutes_per_day = data['availableMinutes']
            prefs.workout_preferences_json = [value.strip() for value in data['workout']]
            prefs.dietary_preferences_json = [value.strip() for value in data['dietary']]
            db.commit()
        workout_val = prefs.workout_preferences_json if prefs else []
        dietary_val = prefs.dietary_preferences_json if prefs else []
        return {
            'availableMinutes': prefs.available_minutes_per_day if prefs else 45,
            'workout': workout_val if isinstance(workout_val, list) else ([workout_val] if isinstance(workout_val, str) and workout_val else []),
            'dietary': dietary_val if isinstance(dietary_val, list) else ([dietary_val] if isinstance(dietary_val, str) and dietary_val else []),
        }, 200
    finally:
        db.close()
