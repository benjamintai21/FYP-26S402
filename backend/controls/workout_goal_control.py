"""Control Layer — Workouts, Fitness Goals & Metabolic Calculators."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json

from entities.database import SessionLocal
from entities.models import ActivityLog, DailyLog, FitnessGoal, Recommendation, User, UserProfile
from controls.metabolic_control import calculate_daily_metabolic_summary, compute_workout_burn, solve_workout_target
from controls.pdpa_control import get_sensitive_health_record
from controls.subscription_store_control import _award_points


def goal_payload(goal):
    return {
        'id': goal.goal_id, 'title': goal.title, 'category': goal.category,
        'target': float(goal.target_value), 'current': float(goal.current_value),
        'unit': goal.unit, 'deadline': goal.deadline.isoformat() if goal.deadline else None,
        'status': goal.status,
    }


def validate_goal(data):
    if not isinstance(data, dict):
        raise ValueError('A goal object is required')
    title, unit, category = data.get('title'), data.get('unit'), data.get('category')
    if not isinstance(title, str) or not title.strip() or len(title) > 150:
        raise ValueError('A title of at most 150 characters is required')
    if not isinstance(unit, str) or not unit.strip() or len(unit) > 30:
        raise ValueError('A unit of at most 30 characters is required')
    if category not in ('steps', 'sleep', 'cardio_minutes', 'recovery_days', 'general_fitness'):
        raise ValueError('Invalid goal category')
    try:
        target = Decimal(str(data.get('target')))
        current = Decimal(str(data.get('current', 0)))
        if not target.is_finite() or not current.is_finite() or not 0 < target <= Decimal('999999.99') or not 0 <= current <= Decimal('999999.99'):
            raise ValueError('Invalid goal values')
        if target.as_tuple().exponent < -2 or current.as_tuple().exponent < -2:
            raise ValueError('Goal values may have at most two decimal places')
    except (InvalidOperation, TypeError):
        raise ValueError('Invalid goal values')
    try:
        deadline = date.fromisoformat(data['deadline']) if data.get('deadline') else None
    except (ValueError, TypeError):
        raise ValueError('Deadline must be an ISO date')
    status = data.get('status', 'active')
    if status not in ('active', 'completed', 'archived'):
        raise ValueError('Invalid goal status')
    return dict(title=title.strip(), unit=unit.strip(), category=category, target_value=target,
                current_value=current, deadline=deadline, status=status)


def goals_ctrl(user_id: str, method: str, data=None):
    values = None
    if method == 'POST':
        try:
            values = validate_goal(data)
        except ValueError as err:
            return {'error': str(err)}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if values is not None:
            goal = FitnessGoal(user_id=user.id, **values)
            db.add(goal)
            db.flush()
            if goal.status == 'completed':
                _award_points(db, user, 100, 'goal_completed', f'Completed goal: {goal.title}', f'goal_completed:{goal.goal_id}')
            db.commit()
            return {'goal': goal_payload(goal), 'pointsBalance': user.points_balance}, 201
        rows = db.query(FitnessGoal).filter_by(user_id=user.id).order_by(FitnessGoal.goal_id.desc()).all()
        return {'goals': [goal_payload(goal) for goal in rows]}, 200
    finally:
        db.close()


def goal_detail_ctrl(user_id: str, goal_id: int, method: str, data=None):
    values = None
    if method == 'PUT':
        try:
            values = validate_goal(data)
        except ValueError as err:
            return {'error': str(err)}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        goal = db.query(FitnessGoal).filter_by(goal_id=goal_id, user_id=user.id).first()
        if not goal:
            return {'error': 'Goal not found'}, 404
        if method == 'DELETE':
            db.delete(goal)
            db.commit()
            return {'message': 'Goal deleted'}, 200
        for key, value in values.items():
            setattr(goal, key, value)
        points_earned = 0
        if goal.status == 'completed':
            points_earned = _award_points(db, user, 100, 'goal_completed', f'Completed goal: {goal.title}', f'goal_completed:{goal.goal_id}')
        db.commit()
        return {'goal': goal_payload(goal), 'pointsEarned': points_earned, 'pointsBalance': user.points_balance}, 200
    finally:
        db.close()


def activities_ctrl(user_id: str, method: str, data=None):
    stored_notes = None
    pts_earned = 0
    completed_goals = []
    if method == 'POST':
        if not isinstance(data, dict):
            return {'error': 'Activity details are required'}, 400
        title, notes, duration = data.get('title'), data.get('notes', ''), data.get('duration')
        if not isinstance(title, str) or not title.strip() or len(title) > 150:
            return {'error': 'A valid title is required'}, 400
        if not isinstance(notes, str) or len(notes) > 1000:
            return {'error': 'Notes must be at most 1000 characters'}, 400
        if duration is not None and (isinstance(duration, bool) or not isinstance(duration, int) or not 0 <= duration <= 1440):
            return {'error': 'Duration must be between 0 and 1440 minutes'}, 400
        try:
            activity_date = date.fromisoformat(data.get('date', ''))
        except (TypeError, ValueError):
            return {'error': 'A valid activity date is required'}, 400

        workout_type = data.get('workout_type')
        calories = data.get('calories')
        intensity = data.get('intensity')
        distance_km = data.get('distance_km')
        image_data = data.get('image_data') or data.get('image_url')
        rpe_score = data.get('rpe_score')
        adherence_status = data.get('adherence_status')
        recommendation_id = data.get('recommendation_id')
        training_load = data.get('training_load')
        avg_speed_kmh = data.get('avg_speed_kmh')
        incline_pct = data.get('incline_pct')
        avg_hr = data.get('avg_hr')
        strength_volume_kg = data.get('strength_volume_kg')
        calorie_method = data.get('calorie_method')
        calorie_formula = data.get('calorie_formula')

        if workout_type is not None and (not isinstance(workout_type, str) or len(workout_type) > 50):
            workout_type = None
        if calories is not None:
            try:
                calories = int(calories)
                if calories < 0 or calories > 20000:
                    calories = None
            except (ValueError, TypeError):
                calories = None
        if distance_km is not None:
            try:
                distance_km = round(float(distance_km), 2)
                if distance_km < 0 or distance_km > 1000:
                    distance_km = None
            except (ValueError, TypeError):
                distance_km = None
        if avg_speed_kmh is not None:
            try:
                avg_speed_kmh = round(float(avg_speed_kmh), 2)
                if not 0.5 <= avg_speed_kmh <= 60.0:
                    avg_speed_kmh = None
            except (ValueError, TypeError):
                avg_speed_kmh = None
        if incline_pct is not None:
            try:
                incline_pct = round(float(incline_pct), 1)
                if not 0.0 <= incline_pct <= 30.0:
                    incline_pct = None
            except (ValueError, TypeError):
                incline_pct = None
        if avg_hr is not None:
            try:
                avg_hr = int(round(float(avg_hr)))
                if not 45 <= avg_hr <= 220:
                    avg_hr = None
            except (ValueError, TypeError):
                avg_hr = None
        if strength_volume_kg is not None:
            try:
                strength_volume_kg = round(float(strength_volume_kg), 1)
                if strength_volume_kg < 0 or strength_volume_kg > 100000:
                    strength_volume_kg = None
            except (ValueError, TypeError):
                strength_volume_kg = None
        if calorie_method is not None and (not isinstance(calorie_method, str) or len(calorie_method) > 80):
            calorie_method = None
        if calorie_formula is not None and (not isinstance(calorie_formula, str) or len(calorie_formula) > 300):
            calorie_formula = None
        if intensity is not None and (not isinstance(intensity, str) or len(intensity) > 30):
            intensity = None
        if image_data is not None and (not isinstance(image_data, str) or len(image_data) > 3_000_000):
            image_data = None
        if rpe_score is not None:
            try:
                rpe_score = int(rpe_score)
                if not 1 <= rpe_score <= 10:
                    rpe_score = None
            except (ValueError, TypeError):
                rpe_score = None
        if training_load is not None:
            try:
                training_load = int(training_load)
            except (ValueError, TypeError):
                training_load = None
        elif rpe_score is not None and duration:
            training_load = duration * rpe_score
        if adherence_status is not None and (not isinstance(adherence_status, str) or len(adherence_status) > 30):
            adherence_status = None
        if recommendation_id is not None:
            try:
                recommendation_id = int(recommendation_id)
            except (ValueError, TypeError):
                recommendation_id = None

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        if method == 'POST':
            if calories is None and duration and duration > 0:
                burn_info = compute_workout_burn(
                    modality=workout_type or 'other', duration_minutes=duration, intensity=intensity or 'moderate',
                    physiology=profile, speed_kmh=avg_speed_kmh, incline_pct=incline_pct or 0.0,
                    avg_hr=avg_hr, distance_km=distance_km, strength_volume_kg=strength_volume_kg,
                )
                calories = burn_info['calories_burned']
                calorie_method = calorie_method or burn_info['method_used']
                calorie_formula = calorie_formula or burn_info['formula_summary']

            has_extra = any(v is not None for v in [
                workout_type, calories, distance_km, intensity, image_data, rpe_score,
                training_load, adherence_status, recommendation_id, avg_speed_kmh,
                incline_pct, avg_hr, strength_volume_kg, calorie_method, calorie_formula,
            ])
            if has_extra:
                stored_notes = json.dumps({
                    'notes': notes.strip(), 'workout_type': workout_type, 'calories': calories,
                    'distance_km': distance_km, 'intensity': intensity, 'image_data': image_data,
                    'rpe_score': rpe_score, 'training_load': training_load,
                    'adherence_status': adherence_status, 'recommendation_id': recommendation_id,
                    'avg_speed_kmh': avg_speed_kmh, 'incline_pct': incline_pct, 'avg_hr': avg_hr,
                    'strength_volume_kg': strength_volume_kg, 'calorie_method': calorie_method,
                    'calorie_formula': calorie_formula,
                })
            else:
                stored_notes = notes.strip() or None

            act = ActivityLog(pseudonym_token=profile.pseudonym_token, activity_date=activity_date,
                              title=title.strip(), duration_minutes=duration, notes=stored_notes)
            db.add(act)
            db.flush()
            if recommendation_id and adherence_status:
                rec_row = db.query(Recommendation).filter_by(rec_id=recommendation_id).first()
                if rec_row:
                    rec_row.adherence_status = adherence_status
            pts_earned = _award_points(db, user, 25, 'workout_logged', f'Logged activity: {title.strip()}', f'activity:{act.activity_id}')
            for g in db.query(FitnessGoal).filter_by(user_id=user.id, status='active').all():
                updated = False
                if g.category == 'cardio_minutes' and duration:
                    g.current_value = Decimal(str(g.current_value or 0)) + Decimal(str(int(duration)))
                    updated = True
                elif g.category in ('recovery_days', 'general_fitness'):
                    g.current_value = Decimal(str(g.current_value or 0)) + Decimal('1')
                    updated = True
                if updated and g.current_value >= g.target_value:
                    g.status = 'completed'
                    pts_earned += _award_points(db, user, 100, 'goal_completed', f'Completed goal: {g.title}', f'goal_completed:{g.goal_id}')
                    completed_goals.append(g.title)
            db.commit()

        rows = db.query(ActivityLog).filter_by(pseudonym_token=profile.pseudonym_token).order_by(
            ActivityLog.activity_date.desc(), ActivityLog.activity_id.desc()).limit(100).all()
        result = []
        for row in rows:
            raw_notes = row.notes or ''
            clean_notes = raw_notes
            w_type = cal = dist = intens = img = rpe = load = adh = rec_id = spd = inc = a_hr = sv_kg = c_method = c_formula = None
            if raw_notes.startswith('{') and raw_notes.endswith('}'):
                try:
                    parsed = json.loads(raw_notes)
                    if isinstance(parsed, dict):
                        clean_notes = parsed.get('notes', '')
                        w_type, cal, dist, intens = parsed.get('workout_type'), parsed.get('calories'), parsed.get('distance_km'), parsed.get('intensity')
                        img = parsed.get('image_data') or parsed.get('image_url')
                        rpe, load, adh, rec_id = parsed.get('rpe_score'), parsed.get('training_load'), parsed.get('adherence_status'), parsed.get('recommendation_id')
                        spd, inc, a_hr, sv_kg = parsed.get('avg_speed_kmh'), parsed.get('incline_pct'), parsed.get('avg_hr'), parsed.get('strength_volume_kg')
                        c_method, c_formula = parsed.get('calorie_method'), parsed.get('calorie_formula')
                except (ValueError, TypeError):
                    pass
            result.append({
                'id': row.activity_id, 'date': row.activity_date.isoformat(), 'title': row.title,
                'duration': row.duration_minutes, 'notes': clean_notes, 'workout_type': w_type,
                'calories': cal, 'distance_km': dist, 'intensity': intens, 'image_data': img,
                'rpe_score': rpe, 'training_load': load, 'adherence_status': adh, 'recommendation_id': rec_id,
                'avg_speed_kmh': spd, 'incline_pct': inc, 'avg_hr': a_hr, 'strength_volume_kg': sv_kg,
                'calorie_method': c_method, 'calorie_formula': c_formula,
            })
        return {
            'activities': result, 'pointsEarned': pts_earned,
            'completedGoals': completed_goals, 'pointsBalance': int(getattr(user, 'points_balance', 0) or 0),
        }, (201 if method == 'POST' else 200)
    finally:
        db.close()


def delete_activity_ctrl(user_id: str, activity_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        activity = db.query(ActivityLog).filter_by(activity_id=activity_id, pseudonym_token=profile.pseudonym_token).first()
        if not activity:
            return {'error': 'Activity not found'}, 404
        db.delete(activity)
        db.commit()
        return {'message': 'Activity deleted'}, 200
    finally:
        db.close()


def metabolic_summary_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).first()
        if not profile:
            return {'error': 'Profile not found'}, 404
        cutoff_logs = (datetime.now().date() - timedelta(days=20)).strftime('%Y-%m-%d')
        cutoff_acts = datetime.now().date() - timedelta(days=6)
        logs = db.query(DailyLog).filter(
            DailyLog.pseudonym_token == profile.pseudonym_token, DailyLog.date >= cutoff_logs
        ).order_by(DailyLog.date.desc()).all()
        acts = db.query(ActivityLog).filter(
            ActivityLog.pseudonym_token == profile.pseudonym_token, ActivityLog.activity_date >= cutoff_acts
        ).all()
        sensitive = get_sensitive_health_record(db, profile.pseudonym_token)
        return calculate_daily_metabolic_summary(profile, logs, acts, medical_conditions=sensitive['conditions']), 200
    finally:
        db.close()


def metabolic_solve_target_ctrl(user_id: str, payload):
    payload = payload or {}
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).first()
        latest_rec = (
            db.query(Recommendation).join(DailyLog, Recommendation.log_id == DailyLog.log_id)
            .filter(DailyLog.pseudonym_token == profile.pseudonym_token, Recommendation.response_json.isnot(None))
            .order_by(Recommendation.rec_id.desc()).first()
        ) if profile else None
        plan_level = latest_rec.response_json.get('plan_level') if (latest_rec and isinstance(latest_rec.response_json, dict)) else None
        sensitive = get_sensitive_health_record(db, profile.pseudonym_token) if profile else {'conditions': []}
        return solve_workout_target(
            modality=str(payload.get('modality') or 'running'),
            target_calories=float(payload.get('target_calories') or 300),
            duration_minutes=float(payload.get('duration_minutes') or 30),
            incline_pct=float(payload.get('incline_pct') or 0.0),
            physiology=profile,
            plan_level=plan_level,
            medical_conditions=sensitive['conditions'],
        ), 200
    finally:
        db.close()
