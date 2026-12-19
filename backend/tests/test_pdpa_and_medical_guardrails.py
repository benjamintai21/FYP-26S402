"""Phase 22 Tests — PDPA Two-Tier Confidential Split, Encryption & Medical Precaution Guardrails."""
from app import app
from controls.auth_control import create_access_token, hash_password
from entities.database import SessionLocal
from entities.models import SensitiveHealthProfile, User, UserProfile


def _register_and_onboard(client, email='guardrail@example.com', goal_mode='mild_deficit'):
    reg = client.post('/api/register', json={
        'email': email, 'password': 'password123', 'name': 'Guardrail Tester', 'role': 'registered', 'consent': True,
    })
    assert reg.status_code == 201
    token = reg.get_json()['token']
    headers = {'Authorization': f'Bearer {token}'}
    onb = client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '30-44',
        'activityLevel': 'moderate',
        'baseline': {'sleep': 7.5, 'heartRate': 62, 'steps': 9000, 'fatigue': 3},
        'bodyMetrics': {
            'weightKg': 75.0, 'heightCm': 172.0, 'sex': 'male', 'ageYears': 35, 'calorieGoalMode': goal_mode,
        },
    })
    assert onb.status_code == 200
    return headers, reg.get_json()['user']['user_id']


def _make_admin_headers():
    db = SessionLocal()
    try:
        admin = User(
            email='pdpa_admin@example.com',
            password_hash=hash_password('adminpass123'),
            name='PDPA Admin',
            role='admin',
            onboarded=True,
        )
        db.add(admin)
        db.commit()
        token = create_access_token(admin.user_id, admin.session_version)
        return {'Authorization': f'Bearer {token}'}
    finally:
        db.close()


def test_pdpa_tier1_encryption_and_admin_leak_prevention():
    client = app.test_client()
    headers, member_uid = _register_and_onboard(client, email='vault@example.com')

    # Member stores Tier-1 medical precautions via profile PUT
    put_res = client.put('/api/profile', headers=headers, json={
        'medicalConditions': ['diabetes', 'hypertension'],
        'precautionNotes': 'Check glucose before brisk walking',
    })
    assert put_res.status_code == 200
    user_data = put_res.get_json()['user']
    assert set(user_data['medicalConditions']) == {'diabetes', 'hypertension'}
    assert user_data['precautionNotes'] == 'Check glucose before brisk walking'
    assert user_data['healthPrecautionsMeta']['encryptedAtRest'] is True
    assert user_data['healthPrecautionsMeta']['classification'] == 'confidential_tier1'

    # Raw DB blob must be encrypted (no plaintext leak) and keyed only by pseudonym_token
    db = SessionLocal()
    try:
        user_row = db.query(User).filter_by(user_id=member_uid).one()
        prof_row = db.query(UserProfile).filter_by(user_id=user_row.id).one()
        vault = db.query(SensitiveHealthProfile).filter_by(pseudonym_token=prof_row.pseudonym_token).one()
        assert vault.encrypted_conditions_blob is not None
        assert 'diabetes' not in vault.encrypted_conditions_blob
        assert 'hypertension' not in vault.encrypted_conditions_blob
        assert 'glucose' not in vault.encrypted_conditions_blob
    finally:
        db.close()

    # /api/me returns decrypted precautions for the owning member
    me_res = client.get('/api/me', headers=headers)
    assert me_res.status_code == 200
    assert set(me_res.get_json()['user']['medicalConditions']) == {'diabetes', 'hypertension'}

    # Admin user list & detail MUST strip Tier-1 confidential attributes
    admin_headers = _make_admin_headers()
    users_res = client.get('/api/admin/users', headers=admin_headers)
    assert users_res.status_code == 200
    assert users_res.get_json()['pdpaAccessTier'] == 'tier_2_non_confidential'
    for u in users_res.get_json()['users']:
        assert 'medicalConditions' not in u
        assert 'precautionNotes' not in u

    detail_res = client.get(f'/api/admin/users/{member_uid}', headers=admin_headers)
    assert detail_res.status_code == 200
    detail_user = detail_res.get_json()['user']
    assert detail_user['pdpaAccessTier'] == 'tier_2_non_confidential'
    assert 'medicalConditions' not in detail_user
    assert 'precautionNotes' not in detail_user
    assert 'healthPrecautionsMeta' not in detail_user

    # Public PDPA classification & Admin PDPA audit endpoints
    pub_cls = client.get('/api/privacy/classification')
    assert pub_cls.status_code == 200
    tier_ids = [t['tier'] for t in pub_cls.get_json()['tiers']]
    assert tier_ids == ['tier_1_confidential', 'tier_2_non_confidential']
    assert 'liveComplianceStats' not in pub_cls.get_json()

    # Non-admin blocked from /api/admin/pdpa-audit
    assert client.get('/api/admin/pdpa-audit', headers=headers).status_code == 403
    adm_pdpa = client.get('/api/admin/pdpa-audit', headers=admin_headers)
    assert adm_pdpa.status_code == 200
    assert adm_pdpa.get_json()['liveComplianceStats']['tier1EncryptedHealthVaults'] >= 1
    assert adm_pdpa.get_json()['liveComplianceStats']['kAnonymityThreshold'] == 5


def test_medical_precaution_guardrails_cap_ml_and_metabolism():
    client = app.test_client()
    headers, _ = _register_and_onboard(client, email='diabetes_user@example.com', goal_mode='mild_deficit')

    # Reject unknown medical condition codes
    bad = client.put('/api/profile', headers=headers, json={'medicalConditions': ['unknown_condition']})
    assert bad.status_code == 400

    # Peak readiness inputs without conditions should reach High-Intensity (level 2)
    peak_metrics = {'sleep': 9.0, 'heartRate': 54, 'steps': 14000, 'fatigue': 1}
    baseline_rec = client.post('/api/log-metrics', headers=headers, json=peak_metrics)
    assert baseline_rec.status_code == 200
    assert baseline_rec.get_json()['plan_level'] == 2
    assert baseline_rec.get_json()['safety_guardrails']['was_capped'] is False

    # Enable Diabetes precaution -> caps intensity at Moderate Cardio (level 1) and deficit at -250 kcal/day
    assert client.put('/api/profile', headers=headers, json={'medicalConditions': ['diabetes']}).status_code == 200
    diab_rec = client.post('/api/log-metrics', headers=headers, json=peak_metrics)
    assert diab_rec.status_code == 200
    body = diab_rec.get_json()
    assert body['raw_model_plan_level'] == 2
    assert body['plan_level'] == 1
    assert body['safety_guardrails']['was_capped'] is True
    assert body['safety_guardrails']['max_hr_zone'] == 3
    assert 'Safety Guardrail Applied' in body['explanation']

    met_diab = client.get('/api/metabolic/summary', headers=headers)
    assert met_diab.status_code == 200
    met_body = met_diab.get_json()
    assert met_body['safety_guardrails']['calorie_cap_applied'] is True
    assert met_body['safety_guardrails']['effective_goal_delta'] == -250

    # Enable Cardiac History -> strictly caps at Active Recovery (level 0) and pauses calorie deficit to 0
    assert client.put('/api/profile', headers=headers, json={'medicalConditions': ['cardiac_history']}).status_code == 200
    cardiac_rec = client.post('/api/log-metrics', headers=headers, json=peak_metrics)
    assert cardiac_rec.status_code == 200
    c_body = cardiac_rec.get_json()
    assert c_body['plan_level'] == 0
    assert c_body['safety_guardrails']['was_capped'] is True
    assert c_body['safety_guardrails']['max_hr_zone'] == 2

    met_cardiac = client.get('/api/metabolic/summary', headers=headers)
    assert met_cardiac.status_code == 200
    assert met_cardiac.get_json()['safety_guardrails']['effective_goal_delta'] == 0
    assert met_cardiac.get_json()['safety_guardrails']['disable_calorie_deficit'] is True
