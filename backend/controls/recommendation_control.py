"""Control Layer — Biometric Logging, XAI Recommendations, Trends, What-If, Feedback & Ingestion."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal
import io
import json

from entities.database import SessionLocal
from entities.models import ActivityLog, DailyLog, Feedback, FitnessGoal, Recommendation, User, UserProfile
from controls.audit_control import add_audit_log, record_audit_log
from controls.bootstrap_control import DEFAULT_METRICS
from controls.ml.config import SHORT_PLANS
from controls.ml.service import InvalidMetricError, RecommendationService
from controls.pdpa_control import get_sensitive_health_record
from controls.subscription_store_control import _award_points

recommendation_service = RecommendationService()


def public_feedback_ctrl():
    db = SessionLocal()
    try:
        rows = db.query(Feedback).filter_by(is_public_featured=True).order_by(Feedback.feedback_id.desc()).limit(50).all()
        return {'feedback': [{'id': row.feedback_id, 'clarity': row.clarity_score, 'trust': row.trust_score, 'comment': row.comment_text} for row in rows]}, 200
    finally:
        db.close()


def submit_feedback_ctrl(user_id: str, data):
    if not isinstance(data, dict):
        return {'error': 'Feedback must be an object'}, 400
    for key in ('clarity', 'trust'):
        score = data.get(key)
        if score is not None and (isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5):
            return {'error': f'{key} must be between 1 and 5'}, 400
    comment = data.get('comment', '')
    public = data.get('public', False)
    rec_id = data.get('recommendation_id')
    adherence = data.get('adherence')
    if not isinstance(comment, str) or len(comment) > 1000 or not isinstance(public, bool):
        return {'error': 'Invalid feedback'}, 400
    if rec_id is not None and (isinstance(rec_id, bool) or not isinstance(rec_id, int) or rec_id < 1):
        return {'error': 'Invalid recommendation ID'}, 400
    if adherence is not None and (adherence not in ('completed', 'skipped') or rec_id is None):
        return {'error': 'Invalid adherence selection'}, 400
    has_feedback = bool(data.get('clarity') or data.get('trust') or comment.strip())
    if not has_feedback and (adherence is None or public):
        return {'error': 'Provide feedback before submitting'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if rec_id is not None:
            recommendation = db.query(Recommendation).join(DailyLog).join(
                UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
            ).filter(Recommendation.rec_id == rec_id, UserProfile.user_id == user.id).first()
            if not recommendation:
                return {'error': 'Recommendation not found'}, 404
            if adherence is not None:
                recommendation.adherence_status = adherence
        if has_feedback:
            db.add(Feedback(user_id=user.id, rec_id=rec_id, clarity_score=data.get('clarity'), trust_score=data.get('trust'),
                            comment_text=comment.strip() or None, is_public_featured=public))
        db.commit()
        return {'message': 'Feedback saved'}, 201
    finally:
        db.close()


def simulated_wearable_sync_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        sample = {
            'sleep': profile.target_sleep_hours or 7.0,
            'heartRate': profile.baseline_resting_hr or 70,
            'steps': profile.baseline_steps or 7500,
            'fatigue': profile.baseline_fatigue or 4,
        }
        sensitive = get_sensitive_health_record(db, profile.pseudonym_token)
        result = recommendation_service.recommend(sample, medical_conditions=sensitive['conditions'])
        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token,
            date=datetime.now().date().isoformat(),
            source='wearable_sync', is_simulated=True,
            sleep=sample['sleep'], heart_rate=sample['heartRate'],
            steps=sample['steps'], fatigue=sample['fatigue'],
            was_imputed=bool(result['imputed_features']),
        )
        db.add(log_entry)
        db.flush()
        db.add(Recommendation(
            log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
            confidence_score=None, shap_factors_json=result['shap_factors'],
            rationale_text=result['explanation'], what_if_text=result['what_if'],
            response_json=result, adherence_status='pending',
            inference_latency_ms=round(result['latency_ms']),
        ))
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='inference',
            endpoint='/api/wearable/sync', latency_ms=round(result['latency_ms']),
            message=f'Simulated wearable sync generated {SHORT_PLANS[result["plan_level"]]}',
            metadata_json={'plan_level': result['plan_level'], 'is_simulated': True},
        )
        db.commit()
        return {'message': 'Simulated wearable data imported; no device was connected.'}, 201
    finally:
        db.close()


def _parse_import_rows(req, raw):
    is_csv = req.mimetype == 'text/csv' or raw.lstrip()[:4].lower() == 'date'
    if is_csv:
        reader = csv.DictReader(io.StringIO(raw))
        rows = []
        for row in reader:
            normalized = {}
            for key, value in row.items():
                if key is None:
                    continue
                k = key.strip().lower()
                if k == 'heart_rate':
                    k = 'heartrate'
                normalized[k] = (value or '').strip()
            rows.append({
                'date': normalized.get('date', ''),
                'sleep': normalized.get('sleep', ''),
                'heartRate': normalized.get('heartrate', ''),
                'steps': normalized.get('steps', ''),
                'fatigue': normalized.get('fatigue', ''),
            })
        return rows

    payload = req.get_json(silent=True)
    if isinstance(payload, dict) and isinstance(payload.get('logs'), list):
        return payload['logs']
    if isinstance(payload, list):
        return payload
    return None


def import_logs_ctrl(user_id: str, req, logger=None):
    db = SessionLocal()
    try:
        profile = (
            db.query(UserProfile).join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == user_id).first()
        )
        if not profile:
            return {'error': 'User not found'}, 404

        raw = req.get_data(as_text=True)
        rows = _parse_import_rows(req, raw)
        if rows is None:
            return {'error': 'Provide a JSON array of logs or a CSV body with header date,sleep,heartRate,steps,fatigue'}, 400
        if not rows:
            return {'error': 'No log rows to import'}, 400
        if len(rows) > 500:
            return {'error': 'Import is limited to 500 rows per request'}, 400

        sensitive = get_sensitive_health_record(db, profile.pseudonym_token)
        imported = updated = skipped = imputed_rows = 0
        errors = []
        total_latency = 0.0
        today = datetime.now().strftime('%Y-%m-%d')

        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                skipped += 1
                errors.append({'row': index + 1, 'error': 'row is not an object'})
                continue
            metrics = {key: row.get(key) for key in ('sleep', 'heartRate', 'steps', 'fatigue') if row.get(key) not in (None, '')}
            if not metrics:
                skipped += 1
                errors.append({'row': index + 1, 'error': 'no metrics provided'})
                continue
            log_date = row.get('date') or today
            if not isinstance(log_date, str) or len(log_date) < 10:
                skipped += 1
                errors.append({'row': index + 1, 'error': f'invalid date {log_date!r}'})
                continue
            try:
                result = recommendation_service.recommend(metrics, medical_conditions=sensitive['conditions'])
                total_latency += float(result.get('latency_ms') or 0.0)
                if result.get('imputed_features'):
                    imputed_rows += 1
            except InvalidMetricError as err:
                skipped += 1
                errors.append({'row': index + 1, 'error': str(err)})
                continue

            existing = db.query(DailyLog).filter(
                DailyLog.pseudonym_token == profile.pseudonym_token, DailyLog.date == log_date[:10]
            ).first()
            if existing:
                existing.sleep = metrics.get('sleep')
                existing.heart_rate = metrics.get('heartRate')
                existing.steps = metrics.get('steps')
                existing.fatigue = metrics.get('fatigue')
                existing.source = 'import'
                existing.is_simulated = False
                existing.was_imputed = bool(result['imputed_features'])
                rec = db.query(Recommendation).filter_by(log_id=existing.log_id).first()
                if rec:
                    rec.predicted_plan = SHORT_PLANS[result['plan_level']]
                    rec.shap_factors_json = result['shap_factors']
                    rec.rationale_text = result['explanation']
                    rec.what_if_text = result['what_if']
                    rec.response_json = result
                    rec.inference_latency_ms = round(result['latency_ms'])
                else:
                    db.add(Recommendation(
                        log_id=existing.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
                        confidence_score=None, shap_factors_json=result['shap_factors'],
                        rationale_text=result['explanation'], what_if_text=result['what_if'],
                        response_json=result, adherence_status='pending',
                        inference_latency_ms=round(result['latency_ms']),
                    ))
                updated += 1
            else:
                log_entry = DailyLog(
                    pseudonym_token=profile.pseudonym_token, date=log_date[:10],
                    was_imputed=bool(result['imputed_features']),
                    sleep=float(metrics['sleep']) if metrics.get('sleep') not in (None, '') else None,
                    heart_rate=float(metrics['heartRate']) if metrics.get('heartRate') not in (None, '') else None,
                    steps=float(metrics['steps']) if metrics.get('steps') not in (None, '') else None,
                    fatigue=float(metrics['fatigue']) if metrics.get('fatigue') not in (None, '') else None,
                    source='import', is_simulated=False,
                )
                db.add(log_entry)
                db.flush()
                db.add(Recommendation(
                    log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
                    confidence_score=None, shap_factors_json=result['shap_factors'],
                    rationale_text=result['explanation'], what_if_text=result['what_if'],
                    response_json=result, adherence_status='pending',
                    inference_latency_ms=round(result['latency_ms']),
                ))
                imported += 1

        user_pk = profile.user_id
        if imported or updated:
            avg_lat = total_latency / max(1, imported + updated)
            add_audit_log(
                db, actor_pk=user_pk, log_level='INFO', event_type='inference',
                endpoint='/api/import-logs', latency_ms=round(avg_lat),
                message=f'Batch import inferred {imported} new / {updated} updated logs ({skipped} skipped)',
                metadata_json={'imported': imported, 'updated': updated, 'skipped': skipped, 'imputed_rows': imputed_rows},
            )
            if imputed_rows > 0:
                add_audit_log(
                    db, actor_pk=user_pk, log_level='WARN', event_type='imputation',
                    endpoint='/api/import-logs', latency_ms=round(avg_lat),
                    message=f'Batch import applied median imputation on {imputed_rows} log row(s)',
                    metadata_json={'imputed_rows': imputed_rows},
                )

        db.commit()
        return {'project_id': 'CSIT-26-S4-03', 'imported': imported, 'updated': updated, 'skipped': skipped, 'errors': errors}, 200
    except Exception as err:
        db.rollback()
        if logger:
            logger.exception('Could not import logs')
        record_audit_log(
            actor_user_id=user_id, log_level='ERROR', event_type='api_error',
            endpoint='/api/import-logs', message=f'Import exception: {type(err).__name__}: {err}',
        )
        return {'error': 'Could not import logs'}, 500
    finally:
        db.close()


def log_metrics_ctrl(user_id: str, payload, logger=None):
    db = SessionLocal()
    try:
        if not isinstance(payload, dict):
            return {'error': 'Request body must be a JSON object'}, 400

        profile = (
            db.query(UserProfile).join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == user_id).first()
        )
        if not profile:
            return {'error': 'User not found'}, 404

        yesterday_workout = None
        last_activity = (
            db.query(ActivityLog).filter_by(pseudonym_token=profile.pseudonym_token)
            .order_by(ActivityLog.activity_date.desc(), ActivityLog.activity_id.desc()).first()
        )
        if last_activity and last_activity.notes and last_activity.notes.startswith('{'):
            try:
                parsed_act = json.loads(last_activity.notes)
                if isinstance(parsed_act, dict) and ('rpe_score' in parsed_act or 'training_load' in parsed_act):
                    rpe_val = parsed_act.get('rpe_score', 6) or 6
                    dur_val = last_activity.duration_minutes or 30
                    yesterday_workout = {
                        'title': last_activity.title, 'duration_minutes': dur_val, 'rpe_score': rpe_val,
                        'training_load': parsed_act.get('training_load') or (dur_val * rpe_val),
                        'workout_type': parsed_act.get('workout_type', 'workout'),
                        'adherence_status': parsed_act.get('adherence_status', 'completed'),
                    }
            except Exception:
                pass

        sensitive = get_sensitive_health_record(db, profile.pseudonym_token)
        try:
            result = recommendation_service.recommend(
                payload, yesterday_workout=yesterday_workout, medical_conditions=sensitive['conditions']
            )
        except InvalidMetricError as err:
            return {'error': str(err)}, 400

        opt_weight = None
        if payload.get('weightKg') not in (None, ''):
            try:
                w_val = round(float(payload['weightKg']), 1)
                if not 30.0 <= w_val <= 250.0:
                    return {'error': 'Weight must be between 30.0 and 250.0 kg'}, 400
                opt_weight = w_val
                profile.weight_kg = w_val
            except (TypeError, ValueError):
                return {'error': 'Weight must be a valid number'}, 400

        opt_calories = None
        if payload.get('calorieIntake') not in (None, ''):
            try:
                c_val = int(round(float(payload['calorieIntake'])))
                if not 500 <= c_val <= 10000:
                    return {'error': 'Daily calorie intake must be between 500 and 10,000 kcal'}, 400
                opt_calories = c_val
            except (TypeError, ValueError):
                return {'error': 'Daily calorie intake must be a whole number'}, 400

        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token,
            date=payload.get('date', datetime.now().strftime('%Y-%m-%d')),
            was_imputed=bool(result['imputed_features']),
            sleep=float(payload['sleep']) if payload.get('sleep') not in (None, '') else None,
            heart_rate=float(payload['heartRate']) if payload.get('heartRate') not in (None, '') else None,
            steps=float(payload['steps']) if payload.get('steps') not in (None, '') else None,
            fatigue=float(payload['fatigue']) if payload.get('fatigue') not in (None, '') else None,
            weight_kg=opt_weight, calories_intake=opt_calories,
        )
        db.add(log_entry)
        db.flush()
        recommendation = Recommendation(
            log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
            confidence_score=None, shap_factors_json=result['shap_factors'],
            rationale_text=result['explanation'], what_if_text=result['what_if'],
            response_json=result, inference_latency_ms=round(result['latency_ms']),
        )
        db.add(recommendation)
        db.flush()
        recommendation_id = recommendation.rec_id

        user_obj = db.query(User).filter_by(id=profile.user_id).one()
        add_audit_log(
            db, actor_pk=user_obj.id, log_level='INFO', event_type='inference',
            endpoint='/api/log-metrics', latency_ms=round(result['latency_ms']),
            message=f'XGBoost inference -> {SHORT_PLANS[result["plan_level"]]} ({round(result["latency_ms"], 1)} ms)',
            metadata_json={'plan_level': result['plan_level'], 'was_imputed': bool(result['imputed_features'])},
        )
        if result['imputed_features']:
            add_audit_log(
                db, actor_pk=user_obj.id, log_level='WARN', event_type='imputation',
                endpoint='/api/log-metrics', latency_ms=round(result['latency_ms']),
                message=f'Median imputation applied for {", ".join(result["imputed_features"])}',
                metadata_json={'imputed_features': result['imputed_features']},
            )
        pts_earned = _award_points(db, user_obj, 15, 'daily_checkin', f'Daily check-in ({log_entry.date})', f'checkin:{log_entry.date}')
        completed_goals = []
        goals_updated = 0
        for g in db.query(FitnessGoal).filter_by(user_id=user_obj.id, status='active').all():
            updated = False
            if g.category == 'steps' and log_entry.steps is not None:
                g.current_value = Decimal(str(int(log_entry.steps)))
                updated = True
            elif g.category in ('sleep', 'sleep_hours') and log_entry.sleep is not None:
                g.current_value = Decimal(str(round(float(log_entry.sleep), 1)))
                updated = True
            if updated:
                goals_updated += 1
                if g.current_value >= g.target_value:
                    g.status = 'completed'
                    pts_earned += _award_points(db, user_obj, 100, 'goal_completed', f'Completed goal: {g.title}', f'goal_completed:{g.goal_id}')
                    completed_goals.append(g.title)

        db.commit()
        return {
            'project_id': 'CSIT-26-S4-03', **result, 'recommendation_id': recommendation_id,
            'adherence': 'pending', 'pointsEarned': pts_earned,
            'pointsBalance': int(getattr(user_obj, 'points_balance', 0) or 0),
            'goalsUpdated': goals_updated, 'completedGoals': completed_goals,
        }, 200
    except Exception as err:
        db.rollback()
        if logger:
            logger.exception('Could not save daily metrics')
        record_audit_log(
            actor_user_id=user_id, log_level='ERROR', event_type='api_error',
            endpoint='/api/log-metrics', message=f'Log metrics exception: {type(err).__name__}: {err}',
        )
        return {'error': 'Could not save daily metrics'}, 500
    finally:
        db.close()


def latest_recommendation_ctrl(user_id: str):
    db = SessionLocal()
    try:
        row = db.query(Recommendation).join(DailyLog, Recommendation.log_id == DailyLog.log_id).join(
            UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
        ).join(User, UserProfile.user_id == User.id).filter(
            User.user_id == user_id, Recommendation.response_json.isnot(None)
        ).order_by(Recommendation.rec_id.desc()).first()
        if not row:
            return {'recommendation': None}, 200
        result = row.response_json
        metrics = {factor['key']: factor['value'] for factor in result['shap_factors']}
        return {'recommendation': {**result, 'metrics': metrics, 'recommendation_id': row.rec_id, 'adherence': row.adherence_status}}, 200
    finally:
        db.close()


def get_trends_ctrl(user_id: str):
    db = SessionLocal()
    try:
        cutoff = (datetime.now().date() - timedelta(days=29)).strftime('%Y-%m-%d')
        logs = (
            db.query(DailyLog).join(UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token)
            .join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == user_id, DailyLog.date >= cutoff)
            .order_by(DailyLog.date.desc()).all()
        )
        logs_payload = []
        for log in logs:
            entry = {
                'date': log.date, 'sleep': log.sleep, 'heartRate': log.heart_rate,
                'steps': log.steps, 'fatigue': log.fatigue, 'source': log.source, 'is_simulated': log.is_simulated,
            }
            if log.weight_kg is not None:
                entry['weightKg'] = log.weight_kg
            if log.calories_intake is not None:
                entry['calorieIntake'] = log.calories_intake
            logs_payload.append(entry)
        return {'logs': logs_payload}, 200
    finally:
        db.close()


def what_if_ctrl(payload):
    if not isinstance(payload, dict):
        return {'error': 'Request body must be a JSON object'}, 400
    raw_conds = payload.get('medicalConditions') if isinstance(payload.get('medicalConditions'), list) else None
    try:
        result = recommendation_service.recommend(payload, medical_conditions=raw_conds)
    except InvalidMetricError as err:
        return {'error': str(err)}, 400
    return {'project_id': 'CSIT-26-S4-03', **result}, 200


def public_recommendation_ctrl(method: str, payload=None):
    data = DEFAULT_METRICS if method == 'GET' else payload
    if method == 'POST' and not isinstance(data, dict):
        return {'error': 'Request body must be a JSON object'}, 400
    try:
        result = recommendation_service.recommend(data)
    except InvalidMetricError as err:
        return {'error': str(err)}, 400
    return {'project_id': 'CSIT-26-S4-03', **result}, 200
