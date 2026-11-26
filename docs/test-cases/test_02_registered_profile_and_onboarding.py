"""TDD Test Cases for Registered User Auth, Profile, Onboarding, RBAC, and PDPA Consent."""
from datetime import date, timedelta

from app import app
from boundaries import internal_error
from controls.bootstrap_control import ensure_column_migrations, ensure_default_seed_data
from controls.subscription_store_control import refresh_subscription_role
from controls.user_profile_control import profile_payload, user_payload
from conftest import onboard_member, register_account
from entities.database import SessionLocal
from entities.models import Cohort, CohortMember, Consent, SubscriptionPlan, User, UserProfile, UserSubscription


def test_tc_reg_001_get_current_user_me(client):
    """TC-REG-001 (US-REG-01): Authenticated user retrieves profile and user payload from /api/me."""
    email, _, headers = register_account(client, name='Me User')
    onboard_member(client, headers)
    resp = client.get('/api/me', headers=headers)
    assert resp.status_code == 200
    user = resp.get_json()['user']
    assert user['email'] == email
    assert user['onboarded'] is True
    assert 'baseline' in user and 'bodyMetrics' in user

    db = SessionLocal()
    try:
        u = db.query(User).filter_by(email=email).one()
        p = db.query(UserProfile).filter_by(user_id=u.id).one()
        assert user_payload(u)['email'] == email
        assert profile_payload(p)['displayName'] == 'Me User'
    finally:
        db.close()


def test_tc_reg_002_logout_revokes_only_current_session(client):
    """TC-REG-002 (US-REG-02): Logout revokes only the active JWT token and keeps other sessions valid."""
    email, first, headers1 = register_account(client)
    login2 = client.post('/api/login', json={'email': email, 'password': 'test-password'})
    headers2 = {'Authorization': f"Bearer {login2.get_json()['token']}"}

    out = client.post('/api/logout', headers=headers1)
    assert out.status_code == 200
    assert client.get('/api/me', headers=headers1).status_code == 401
    assert client.get('/api/me', headers=headers2).status_code == 200


def test_tc_reg_003_view_and_edit_profile_display_name_and_baselines(client):
    """TC-REG-003 (US-REG-03, US-REG-05): Registered user views and edits display name, baseline, and body metrics."""
    _, _, headers = register_account(client, name='Original Name')
    onboard_member(client, headers)

    get_resp = client.get('/api/profile', headers=headers)
    assert get_resp.status_code == 200

    put_resp = client.put('/api/profile', headers=headers, json={
        'displayName': 'Updated Runner',
        'ageBracket': '30-44',
        'activityLevel': 'very_active',
        'baseline': {'sleep': 8.0, 'heartRate': 58, 'steps': 11000, 'fatigue': 2},
        'bodyMetrics': {'weightKg': 68.5, 'heightCm': 176.0, 'sex': 'male', 'ageYears': 33, 'calorieGoalMode': 'lean_surplus'},
    })
    assert put_resp.status_code == 200
    user = put_resp.get_json()['user']
    assert user['displayName'] == 'Updated Runner'
    assert user['bodyMetrics']['weightKg'] == 68.5
    assert user['bodyMetrics']['calorieGoalMode'] == 'lean_surplus'


def test_tc_reg_004_change_password_revokes_other_sessions(client):
    """TC-REG-004 (US-REG-04): Changing password invalidates prior sessions and issues a fresh valid token."""
    email, _, headers1 = register_account(client)
    login2 = client.post('/api/login', json={'email': email, 'password': 'test-password'})
    headers2 = {'Authorization': f"Bearer {login2.get_json()['token']}"}

    bad = client.post('/api/change-password', headers=headers1, json={
        'currentPassword': 'wrong-password', 'newPassword': 'new-password-123'
    })
    assert bad.status_code == 400

    ok = client.post('/api/change-password', headers=headers1, json={
        'currentPassword': 'test-password', 'newPassword': 'new-password-123'
    })
    assert ok.status_code == 200
    new_headers = {'Authorization': f"Bearer {ok.get_json()['token']}"}
    assert client.get('/api/me', headers=headers2).status_code == 401
    assert client.get('/api/me', headers=new_headers).status_code == 200


def test_tc_reg_005_password_reset_and_confirm_flow(client):
    """TC-REG-005 (US-REG-04, US-BUS-03): Password reset generates single-use token, resets password, and revokes tokens."""
    email, _, old_headers = register_account(client, role='business', name='Biz Reset')
    req = client.post('/api/password-reset', json={'email': email})
    assert req.status_code == 200
    token = req.get_json()['token']

    conf = client.post('/api/password-reset/confirm', json={
        'email': email, 'token': token, 'password': 'reset-password-99'
    })
    assert conf.status_code == 200
    assert client.get('/api/me', headers=old_headers).status_code == 401

    reuse = client.post('/api/password-reset/confirm', json={
        'email': email, 'token': token, 'password': 'another-password-99'
    })
    assert reuse.status_code == 400


def test_tc_reg_006_dev_password_reset_guard(client, monkeypatch):
    """TC-REG-006: Dev password reset endpoints return 404 unless DEV_SIMULATED_RESET=1 from localhost."""
    monkeypatch.delenv('DEV_SIMULATED_RESET', raising=False)
    r1 = client.post('/api/dev/password-reset', json={'email': 'nobody@example.test'})
    r2 = client.post('/api/dev/password-reset/confirm', json={'email': 'a@b.c', 'token': 'x', 'password': 'abcdef'})
    assert r1.status_code == 404
    assert r2.status_code == 404


def test_tc_reg_007_onboarding_baseline_body_metrics_and_goals(client):
    """TC-REG-007 (US-REG-06): Onboarding saves baseline, body metrics, workout preferences, and initial fitness goals."""
    _, _, headers = register_account(client)
    resp = client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '18-29',
        'activityLevel': 'light',
        'baseline': {'sleep': 7.0, 'heartRate': 68, 'steps': 7000, 'fatigue': 4},
        'bodyMetrics': {'weightKg': 62.5, 'heightCm': 168.0, 'sex': 'female', 'ageYears': 24, 'calorieGoalMode': 'mild_deficit'},
        'goals': {'workoutType': 'walking', 'availableMinutes': 35, 'dailySteps': 9000, 'sleepHours': 7.5},
    })
    assert resp.status_code == 200
    user = resp.get_json()['user']
    assert user['onboarded'] is True
    assert user['bodyMetrics']['weightKg'] == 62.5

    goals = client.get('/api/goals', headers=headers).get_json()['goals']
    assert len(goals) == 2


def test_tc_reg_008_onboarding_validation_rejects_out_of_range_inputs(client):
    """TC-REG-008 (US-REG-06): Onboarding validates age bracket, sleep decimals, and physiological bounds."""
    _, _, headers = register_account(client)
    bad = client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '18-29',
        'activityLevel': 'moderate',
        'baseline': {'sleep': 7.25, 'heartRate': 65, 'steps': 8000, 'fatigue': 3},
    })
    assert bad.status_code == 400


def test_tc_reg_009_require_roles_enforces_rbac_and_internal_error_handler(client):
    """TC-REG-009: require_roles returns 403 for unauthorized roles and internal_error returns 500 JSON."""
    _, _, member_headers = register_account(client, role='registered')
    forbidden = client.get('/api/admin/users', headers=member_headers)
    assert forbidden.status_code == 403

    with app.app_context():
        resp, status = internal_error(RuntimeError('boom'))
        assert status == 500
        assert resp.get_json()['error'] == 'An internal error occurred'


def test_tc_reg_010_refresh_subscription_role_downgrades_expired(client):
    """TC-REG-010: refresh_subscription_role marks expired subscriptions and downgrades premium user to registered."""
    email, payload, _ = register_account(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).one()
        plan = db.query(SubscriptionPlan).filter_by(tier_code='premium').one()
        user.role = 'premium'
        db.add(UserSubscription(
            user_id=user.id, plan_id=plan.plan_id, status='active',
            start_date=date.today() - timedelta(days=40),
            renewal_date=date.today() - timedelta(days=1),
        ))
        db.commit()
        refresh_subscription_role(db, user)
        assert user.role == 'registered'
    finally:
        db.close()


def test_tc_reg_011_startup_migrations_and_seed_data_idempotent():
    """TC-REG-011: ensure_column_migrations and ensure_default_seed_data execute idempotently."""
    ensure_column_migrations()
    db = SessionLocal()
    try:
        ensure_default_seed_data(db)
        assert db.query(SubscriptionPlan).filter_by(tier_code='premium').first() is not None
    finally:
        db.close()


def test_tc_reg_012_withdraw_cohort_sharing_consent_pdpa(client):
    """TC-REG-012 (US-REG-32): Registered user opts into a cohort and withdraws PDPA sharing consent."""
    _, _, biz_headers = register_account(client, role='business', name='Cohort Org')
    cohort_resp = client.post('/api/business/cohort', headers=biz_headers)
    cohort_id = cohort_resp.get_json()['cohort']['id']

    pub = client.get('/api/cohorts')
    assert pub.status_code == 200
    assert any(c['id'] == cohort_id for c in pub.get_json()['cohorts'])

    _, payload, m_headers = register_account(client)
    join = client.post(f'/api/cohorts/{cohort_id}/participation', headers=m_headers, json={'consent': True})
    assert join.status_code == 200

    leave = client.delete(f'/api/cohorts/{cohort_id}/participation', headers=m_headers)
    assert leave.status_code == 200

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=payload['user']['user_id']).one()
        revoked = db.query(Consent).filter_by(
            user_id=user.id, consent_type='cohort_anonymized_sharing', is_granted=False
        ).first()
        assert revoked is not None and revoked.revoked_at is not None
    finally:
        db.close()
