"""TDD Test Cases for Unregistered User Stories, Auth, and Database Helpers."""
import uuid

from controls.auth_control import create_access_token, hash_password, verify_password, verify_token
from entities.database import get_db, init_db
from entities.models import User


def test_tc_auth_001_password_hashing_and_verification():
    """TC-AUTH-001: Verify auth.hash_password and auth.verify_password reject wrong passwords and accept matching ones."""
    hashed = hash_password('Healthy360!Pass')
    assert hashed != 'Healthy360!Pass'
    assert verify_password('Healthy360!Pass', hashed) is True
    assert verify_password('WrongPassword', hashed) is False


def test_tc_auth_002_jwt_token_creation_and_verification():
    """TC-AUTH-002: Verify auth.create_access_token and auth.verify_token encode/decode sub, jti, ver claims."""
    uid = str(uuid.uuid4())
    token = create_access_token(uid, 2)
    claims = verify_token(token)
    assert claims is not None
    assert claims['sub'] == uid
    assert claims['ver'] == 2
    assert isinstance(claims['jti'], str)
    assert verify_token('invalid.jwt.token') is None


def test_tc_db_001_init_db_and_get_db_session():
    """TC-DB-001: Verify database.init_db and database.get_db yield a working session and close cleanly."""
    init_db()
    gen = get_db()
    session = next(gen)
    assert session is not None
    assert session.query(User).count() >= 0
    try:
        next(gen)
    except StopIteration:
        pass


def test_tc_unreg_001_pre_signup_onboarding_assessment(client):
    """TC-UNREG-001 (US-UNREG-01): Unregistered user completes pre-signup assessment backed by XGBoost + TreeSHAP."""
    resp = client.post('/api/onboarding/assess', json={
        'objective': 'Build sustainable daily energy',
        'motivation': 'Improve sleep consistency',
        'ageBracket': '30-44',
        'activityLevel': 'moderate',
        'goals': {'dailySteps': 9000, 'sleepHours': 7.5},
        'ratings': {'energyLevel': 4, 'stressLevel': 2, 'recoveryQuality': 4},
        'baseline': {'sleep': 7.5, 'heartRate': 64, 'steps': 9000, 'fatigue': 3},
        'bodyMetrics': {'weightKg': 68.0, 'heightCm': 172.0, 'sex': 'female', 'ageYears': 31, 'calorieGoalMode': 'maintain'},
    })
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['project_id'] == 'CSIT-26-S4-03'
    assert body['recommendation']
    assert len(body['shap_factors']) == 4
    assert 'metabolic_preview' in body
    assert len(body['personalized_profile']['roadmap']) == 3


def test_tc_unreg_002_register_member_and_business_accounts(client):
    """TC-UNREG-002 (US-UNREG-02, US-BUS-01): Register new member and business accounts with PDPA consent."""
    m_email = f'member_{uuid.uuid4().hex[:8]}@example.test'
    m_resp = client.post('/api/register', json={
        'email': m_email, 'password': 'password123', 'name': 'Alice Member', 'role': 'registered', 'consent': True
    })
    assert m_resp.status_code == 201
    assert m_resp.get_json()['user']['role'] == 'registered'

    b_email = f'biz_{uuid.uuid4().hex[:8]}@example.test'
    b_resp = client.post('/api/register', json={
        'email': b_email, 'password': 'password123', 'name': 'HarbourFit Studio', 'role': 'business', 'consent': True
    })
    assert b_resp.status_code == 201
    assert b_resp.get_json()['user']['role'] == 'business'

    dup_resp = client.post('/api/register', json={
        'email': m_email, 'password': 'password123', 'name': 'Duplicate', 'role': 'registered', 'consent': True
    })
    assert dup_resp.status_code == 409


def test_tc_unreg_003_register_rejects_privileged_roles_and_missing_consent(client):
    """TC-UNREG-003 (US-UNREG-02): Registration rejects privileged roles (admin/premium) and missing PDPA consent."""
    for role in ('admin', 'premium'):
        resp = client.post('/api/register', json={
            'email': f'{uuid.uuid4().hex[:8]}@example.test', 'password': 'password123',
            'name': 'Privileged Attempt', 'role': role, 'consent': True
        })
        assert resp.status_code == 400

    no_consent = client.post('/api/register', json={
        'email': f'{uuid.uuid4().hex[:8]}@example.test', 'password': 'password123',
        'name': 'No Consent', 'role': 'registered', 'consent': False
    })
    assert no_consent.status_code == 400


def test_tc_unreg_004_login_role_check_and_admin_block(client, seed_test_database):
    """TC-UNREG-004 (US-REG-01, US-BUS-02): Login enforces stored role matching and blocks admin from public login."""
    from conftest import create_admin_account, register_account

    m_email, _, _ = register_account(client, role='registered', name='Member One')
    ok = client.post('/api/login', json={'email': m_email, 'password': 'test-password', 'profile': 'member'})
    assert ok.status_code == 200
    wrong_profile = client.post('/api/login', json={'email': m_email, 'password': 'test-password', 'profile': 'business'})
    assert wrong_profile.status_code == 401

    _, admin_email, _ = create_admin_account()
    admin_login = client.post('/api/login', json={'email': admin_email, 'password': 'admin-password'})
    assert admin_login.status_code == 401


def test_tc_unreg_005_view_public_feedback(client):
    """TC-UNREG-005 (US-UNREG-04): Unregistered user can view opted-in public feedback only."""
    from conftest import register_account

    _, payload, headers = register_account(client)
    client.post('/api/feedback', headers=headers, json={
        'clarity': 5, 'trust': 5, 'comment': 'Clear daily guidance!', 'public': True
    })
    client.post('/api/feedback', headers=headers, json={
        'clarity': 4, 'trust': 4, 'comment': 'Private feedback item', 'public': False
    })

    resp = client.get('/api/feedback/public')
    assert resp.status_code == 200
    comments = [f['comment'] for f in resp.get_json()['feedback']]
    assert 'Clear daily guidance!' in comments
    assert 'Private feedback item' not in comments


def test_tc_unreg_006_view_public_plans_and_pricing(client):
    """TC-UNREG-006 (US-UNREG-05, US-UNREG-06): Unregistered user can compare Core vs Plus plans and monthly/annual pricing."""
    resp = client.get('/api/plans/public')
    assert resp.status_code == 200
    plans = resp.get_json()['plans']
    tiers = {p['tierCode']: p for p in plans}
    assert 'free' in tiers and 'premium' in tiers
    assert tiers['premium']['annualPrice'] == 95.0
    assert 'Save 20%' in tiers['premium']['annualSavings']


def test_tc_unreg_007_public_recommendation_and_privacy_non_clinical_contract(client):
    """TC-UNREG-007 (US-UNREG-03, US-UNREG-07): Public /api/recommendation returns non-clinical lifestyle features."""
    get_resp = client.get('/api/recommendation')
    assert get_resp.status_code == 200
    post_resp = client.post('/api/recommendation', json={'sleep': 7.0, 'heartRate': 68, 'steps': 8000, 'fatigue': 4})
    assert post_resp.status_code == 200
    body = post_resp.get_json()
    assert body['project_id'] == 'CSIT-26-S4-03'
    combined = (body['explanation'] + ' ' + body['what_if']).lower()
    assert 'diagnos' not in combined and 'prescri' not in combined


def test_tc_auth_003_admin_portal_login_and_apk_download(client, monkeypatch):
    """TC-AUTH-003: Admin web portal login enforces platform guard and /api/download/apk serves Android APK safely."""
    from pathlib import Path
    from conftest import create_admin_account
    from boundaries import auth_boundary

    _, admin_email, _ = create_admin_account()
    mobile_blocked = client.post(
        '/api/admin/login',
        headers={'X-App-Platform': 'mobile'},
        json={'email': admin_email, 'password': 'admin-password'},
    )
    assert mobile_blocked.status_code == 403

    bad_pw = client.post(
        '/api/admin/login',
        headers={'X-App-Platform': 'web'},
        json={'email': admin_email, 'password': 'wrong-password'},
    )
    assert bad_pw.status_code == 401

    web_ok = client.post(
        '/api/admin/login',
        headers={'X-App-Platform': 'web'},
        json={'email': admin_email, 'password': 'admin-password'},
    )
    assert web_ok.status_code == 200
    assert web_ok.get_json()['user']['role'] == 'admin' and web_ok.get_json()['token']

    apk_resp = client.get('/api/download/apk')
    assert apk_resp.status_code in (200, 404)
    if apk_resp.status_code == 200:
        assert 'Healthy360.apk' in apk_resp.headers.get('Content-Disposition', '')
    apk_resp.close()

    # Verify clean 404 when no APK file exists
    monkeypatch.setattr(Path, 'is_file', lambda self: False)
    missing_resp = client.get('/api/download/apk')
    assert missing_resp.status_code == 404
    assert auth_boundary.download_android_apk is not None


def test_tc_sub_002_dynamic_annual_pricing_and_optional_user_helpers(client):
    """TC-SUB-002: Verify dynamic annual pricing helpers and optional Bearer user resolver."""
    from conftest import register_account
    from controls.marketplace_business_control import _resolve_optional_user
    from controls.subscription_store_control import _annual_savings_label, _resolve_plan_annual_price
    from entities.database import SessionLocal
    from entities.models import SubscriptionPlan

    assert _annual_savings_label(9.90, 95.0) == 'Save 20%'
    assert _annual_savings_label(0.0, 0.0) is None

    _, reg_payload, headers = register_account(client)
    db = SessionLocal()
    try:
        prem_plan = db.query(SubscriptionPlan).filter_by(tier_code='premium').first()
        free_plan = db.query(SubscriptionPlan).filter_by(tier_code='free').first()
        assert _resolve_plan_annual_price(db, prem_plan) == 95.0
        assert _resolve_plan_annual_price(db, free_plan) == 0.0

        assert _resolve_optional_user(db, '', verify_token) is None
        assert _resolve_optional_user(db, 'Bearer bad.token', verify_token) is None
        resolved = _resolve_optional_user(db, headers['Authorization'], verify_token)
        assert resolved is not None and resolved.user_id == reg_payload['user']['user_id']
    finally:
        db.close()
