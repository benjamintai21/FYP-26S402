"""TDD Test Cases for Biometrics, XAI Recommendations, Trends, Workouts, Goals, and Preferences."""
from datetime import date, timedelta

from controls.recommendation_control import _parse_import_rows
from controls.subscription_store_control import _award_points
from controls.workout_goal_control import goal_payload, validate_goal
from conftest import onboard_member, register_account
from entities.database import SessionLocal
from entities.models import DailyLog, FitnessGoal, User, UserProfile


def test_tc_xai_001_log_metrics_creates_pseudonymized_log_and_recommendation(client):
    """TC-XAI-001 (US-REG-16, US-REG-27, US-REG-28): Logging biometrics stores pseudonymized row, awards points, and runs XGBoost+SHAP."""
    email, payload, headers = register_account(client)
    onboard_member(client, headers)

    resp = client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(),
        'sleep': 7.8,
        'heartRate': 62,
        'steps': 9500,
        'fatigue': 3,
        'weightKg': 70.2,
        'calorieIntake': 2100,
    })
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['recommendation']
    assert len(body['shap_factors']) == 4
    assert body['latency_ms'] < 2000
    assert body['pointsEarned'] >= 15

    db = SessionLocal()
    try:
        u = db.query(User).filter_by(email=email).one()
        prof = db.query(UserProfile).filter_by(user_id=u.id).one()
        log = db.query(DailyLog).filter_by(pseudonym_token=prof.pseudonym_token).order_by(DailyLog.log_id.desc()).first()
        assert log.pseudonym_token != u.user_id
        assert log.weight_kg == 70.2
        assert log.calories_intake == 2100
    finally:
        db.close()


def test_tc_xai_002_latest_recommendation_retrieval(client):
    """TC-XAI-002 (US-REG-27, US-REG-28): Member retrieves latest saved recommendation with SHAP factors and metrics."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    assert client.get('/api/recommendations/latest', headers=headers).get_json()['recommendation'] is None

    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 6.5, 'heartRate': 72, 'steps': 5500, 'fatigue': 6
    })
    latest = client.get('/api/recommendations/latest', headers=headers)
    assert latest.status_code == 200
    rec = latest.get_json()['recommendation']
    assert rec is not None
    assert rec['adherence'] == 'pending'
    assert rec['metrics']['sleep'] == 6.5


def test_tc_xai_003_view_7_and_30_day_trends(client):
    """TC-XAI-003 (US-REG-08): Member retrieves 30-day biometric logs from /api/trends for 7/30-day charts."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    d1 = (date.today() - timedelta(days=2)).isoformat()
    d2 = date.today().isoformat()
    client.post('/api/log-metrics', headers=headers, json={'date': d1, 'sleep': 6.8, 'heartRate': 69, 'steps': 6200, 'fatigue': 5})
    client.post('/api/log-metrics', headers=headers, json={'date': d2, 'sleep': 7.5, 'heartRate': 63, 'steps': 9200, 'fatigue': 3})

    trends = client.get('/api/trends', headers=headers)
    assert trends.status_code == 200
    dates = [row['date'] for row in trends.get_json()['logs']]
    assert d1 in dates and d2 in dates


def test_tc_xai_004_whatif_scenario_comparison(client):
    """TC-XAI-004 (US-REG-29, US-PREM-06): Member simulates What-If biometric changes to compare recommendations."""
    _, _, headers = register_account(client)
    low = client.post('/api/whatif', headers=headers, json={'sleep': 4.5, 'heartRate': 82, 'steps': 2500, 'fatigue': 8})
    high = client.post('/api/whatif', headers=headers, json={'sleep': 8.5, 'heartRate': 56, 'steps': 12500, 'fatigue': 2})
    assert low.status_code == 200 and high.status_code == 200
    assert high.get_json()['plan_level'] > low.get_json()['plan_level']


def test_tc_xai_005_submit_feedback_and_adherence_privacy(client):
    """TC-XAI-005 (US-REG-07): Member submits clarity/trust ratings and adherence status on recommendation."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    rec = client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.2, 'heartRate': 66, 'steps': 7800, 'fatigue': 4
    }).get_json()

    fb = client.post('/api/feedback', headers=headers, json={
        'recommendation_id': rec['recommendation_id'],
        'adherence': 'completed',
        'clarity': 5,
        'trust': 4,
        'comment': 'Very easy to follow.',
        'public': False,
    })
    assert fb.status_code == 201
    latest = client.get('/api/recommendations/latest', headers=headers).get_json()['recommendation']
    assert latest['adherence'] == 'completed'


def test_tc_act_001_log_live_workout_with_rpe_and_closed_loop_feedback(client):
    """TC-ACT-001 (US-REG-17, US-REG-18, US-REG-19): Recording live workout calculates physiological burn, awards points, and feeds back into next-day XAI."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    rec = client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 62, 'steps': 8000, 'fatigue': 3
    }).get_json()

    act = client.post('/api/activities', headers=headers, json={
        'date': date.today().isoformat(),
        'title': 'Tempo Run',
        'duration': 45,
        'workout_type': 'running',
        'intensity': 'vigorous',
        'avg_hr': 162,
        'rpe_score': 8,
        'adherence_status': 'completed',
        'recommendation_id': rec['recommendation_id'],
        'notes': 'Felt strong on final km',
    })
    assert act.status_code == 201
    act_body = act.get_json()
    assert act_body['pointsEarned'] >= 25
    logged = act_body['activities'][0]
    assert logged['calories'] > 0
    assert logged['training_load'] == 360
    assert 'Keytel' in logged['calorie_method']

    next_rec = client.post('/api/log-metrics', headers=headers, json={
        'date': (date.today() + timedelta(days=1)).isoformat(),
        'sleep': 6.0, 'heartRate': 72, 'steps': 5000, 'fatigue': 5
    }).get_json()
    keys = [f['key'] for f in next_rec['shap_factors']]
    assert 'yesterday_training_load' in keys


def test_tc_act_002_view_and_delete_workout_history(client):
    """TC-ACT-002 (US-REG-20): Member views workout history and deletes an entry."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    created = client.post('/api/activities', headers=headers, json={
        'date': date.today().isoformat(), 'title': 'Morning Mobility', 'duration': 20, 'workout_type': 'yoga'
    }).get_json()
    act_id = created['activities'][0]['id']

    listed = client.get('/api/activities', headers=headers)
    assert listed.status_code == 200
    assert any(a['id'] == act_id for a in listed.get_json()['activities'])

    deleted = client.delete(f'/api/activities/{act_id}', headers=headers)
    assert deleted.status_code == 200
    assert all(a['id'] != act_id for a in client.get('/api/activities', headers=headers).get_json()['activities'])


def test_tc_act_003_simulated_wearable_sync_flagged_is_simulated(client):
    """TC-ACT-003 (US-REG-21): Simulated wearable sync marks DailyLog.is_simulated=True for PDPA isolation."""
    email, _, headers = register_account(client)
    onboard_member(client, headers)
    resp = client.post('/api/wearable/sync', headers=headers)
    assert resp.status_code == 201
    trends = client.get('/api/trends', headers=headers).get_json()['logs']
    assert any(row['is_simulated'] is True and row['source'] == 'wearable_sync' for row in trends)


def test_tc_act_004_import_logs_csv_and_json_idempotent(client):
    """TC-ACT-004 (US-REG-21): Import logs parses CSV/JSON via _parse_import_rows and upserts idempotently."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    csv_body = "date,sleep,heartRate,steps,fatigue\n2026-11-20,7.5,64,8200,3\n2026-11-21,bad,64,8200,3\n"
    r1 = client.post('/api/import-logs', headers=headers, data=csv_body, content_type='text/csv')
    assert r1.status_code == 200
    b1 = r1.get_json()
    assert b1['imported'] == 1 and b1['skipped'] == 1

    r2 = client.post('/api/import-logs', headers=headers, json=[
        {'date': '2026-11-20', 'sleep': 8.0, 'heartRate': 60, 'steps': 9500, 'fatigue': 2}
    ])
    assert r2.status_code == 200
    assert r2.get_json()['updated'] == 1


def test_tc_goal_001_validate_goal_and_goal_payload_unit():
    """TC-GOAL-001: Unit test validate_goal and goal_payload validation rules."""
    valid = validate_goal({
        'title': 'Daily 10k Steps', 'category': 'steps', 'target': 10000, 'current': 2500,
        'unit': 'steps', 'deadline': date.today().isoformat(), 'status': 'active',
    })
    assert valid['title'] == 'Daily 10k Steps'

    g = FitnessGoal(goal_id=99, user_id=1, **valid)
    payload = goal_payload(g)
    assert payload['id'] == 99 and payload['target'] == 10000.0

    import pytest
    with pytest.raises(ValueError):
        validate_goal({'title': '', 'category': 'invalid', 'target': -1, 'unit': 'steps'})


def test_tc_goal_002_create_update_and_delete_fitness_goals(client):
    """TC-GOAL-002 (US-REG-22, US-REG-23, US-REG-24): Registered user creates, updates, completes (earning points), and deletes goals."""
    _, _, headers = register_account(client)
    create = client.post('/api/goals', headers=headers, json={
        'title': 'Weekly Cardio', 'category': 'cardio_minutes', 'target': 150, 'current': 30, 'unit': 'min'
    })
    assert create.status_code == 201
    goal_id = create.get_json()['goal']['id']

    update = client.put(f'/api/goals/{goal_id}', headers=headers, json={
        'title': 'Weekly Cardio', 'category': 'cardio_minutes', 'target': 150, 'current': 150, 'unit': 'min', 'status': 'completed'
    })
    assert update.status_code == 200
    assert update.get_json()['pointsEarned'] == 100

    delete = client.delete(f'/api/goals/{goal_id}', headers=headers)
    assert delete.status_code == 200
    assert client.get('/api/goals', headers=headers).get_json()['goals'] == []


def test_tc_pref_001_set_workout_dietary_and_time_preferences(client):
    """TC-PREF-001 (US-REG-25, US-REG-26): Member sets and retrieves workout preferences, dietary styles, and available minutes."""
    _, _, headers = register_account(client)
    put = client.put('/api/preferences', headers=headers, json={
        'availableMinutes': 30,
        'workout': ['walking', 'yoga'],
        'dietary': ['vegetarian'],
    })
    assert put.status_code == 200
    get = client.get('/api/preferences', headers=headers)
    assert get.status_code == 200
    body = get.get_json()
    assert body['availableMinutes'] == 30
    assert body['workout'] == ['walking', 'yoga']


def test_tc_pts_001_get_points_ledger_and_balance(client):
    """TC-PTS-001: _award_points enforces reference_key idempotency and /api/points returns ledger transactions."""
    email, _, headers = register_account(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).one()
        first = _award_points(db, user, 40, 'bonus', 'First award', reference_key='unit:key:1')
        db.flush()
        dup = _award_points(db, user, 40, 'bonus', 'Duplicate award', reference_key='unit:key:1')
        db.commit()
        assert first == 40 and dup == 0
    finally:
        db.close()

    pts = client.get('/api/points', headers=headers)
    assert pts.status_code == 200
    assert pts.get_json()['pointsBalance'] == 40
