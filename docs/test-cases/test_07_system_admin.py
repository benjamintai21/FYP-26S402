"""TDD Test Cases for System Admin Governance, Account Lifecycle, Content Moderation, Plans, Fairness, and Logs."""

from conftest import create_admin_account, onboard_member, register_account
from entities.database import SessionLocal
from entities.models import SystemAuditLog


def test_tc_adm_001_admin_login_logout_and_password_change(client):
    """TC-ADM-001 (US-ADM-01, US-ADM-02, US-ADM-03): Admin authenticates with bearer token, changes password, and logs out."""
    _, _, admin_headers = create_admin_account()
    me = client.get('/api/me', headers=admin_headers)
    assert me.status_code == 200 and me.get_json()['user']['role'] == 'admin'

    pw = client.post('/api/change-password', headers=admin_headers, json={
        'currentPassword': 'admin-password', 'newPassword': 'new-admin-password-1'
    })
    assert pw.status_code == 200
    fresh_headers = {'Authorization': f"Bearer {pw.get_json()['token']}"}

    out = client.post('/api/logout', headers=fresh_headers)
    assert out.status_code == 200
    assert client.get('/api/me', headers=fresh_headers).status_code == 401


def test_tc_adm_002_search_user_accounts_by_query_and_role(client):
    """TC-ADM-002 (US-ADM-04): System Admin searches and filters user accounts by keyword and role."""
    _, _, admin_headers = create_admin_account()
    email, _, _ = register_account(client, name='Searchable Clara')

    resp = client.get('/api/admin/users?q=Clara&role=registered', headers=admin_headers)
    assert resp.status_code == 200
    users = resp.get_json()['users']
    assert any(u['email'] == email for u in users)


def test_tc_adm_003_view_user_account_details(client):
    """TC-ADM-003 (US-ADM-05): System Admin inspects detailed user profile, subscriptions, and recent feedback."""
    _, _, admin_headers = create_admin_account()
    _, payload, m_headers = register_account(client, name='Detail Target')
    onboard_member(client, m_headers)
    uid = payload['user']['user_id']

    resp = client.get(f'/api/admin/users/{uid}', headers=admin_headers)
    assert resp.status_code == 200
    user = resp.get_json()['user']
    assert user['user_id'] == uid
    assert 'subscriptions' in user and 'recentFeedback' in user


def test_tc_adm_004_activate_suspend_and_deactivate_user_account(client):
    """TC-ADM-004 (US-ADM-06, US-ADM-07, US-ADM-08): System Admin suspends, deactivates, and reactivates accounts, invalidating sessions."""
    _, _, admin_headers = create_admin_account()
    email, payload, m_headers = register_account(client, name='Status Target')
    uid = payload['user']['user_id']

    susp = client.patch(f'/api/admin/users/{uid}/status', headers=admin_headers, json={'status': 'suspended'})
    assert susp.status_code == 200 and susp.get_json()['user']['account_status'] == 'suspended'
    assert client.get('/api/me', headers=m_headers).status_code == 401

    deact = client.patch(f'/api/admin/users/{uid}/status', headers=admin_headers, json={'status': 'deactivated'})
    assert deact.status_code == 200 and deact.get_json()['user']['account_status'] == 'deactivated'

    act = client.patch(f'/api/admin/users/{uid}/status', headers=admin_headers, json={'status': 'active'})
    assert act.status_code == 200 and act.get_json()['user']['is_active'] is True


def test_tc_adm_005_view_and_moderate_user_feedback_visibility(client):
    """TC-ADM-005 (US-ADM-09): System Admin views all feedback and toggles public visibility."""
    _, _, admin_headers = create_admin_account()
    _, _, m_headers = register_account(client)
    client.post('/api/feedback', headers=m_headers, json={
        'clarity': 5, 'trust': 5, 'comment': 'Moderated review', 'public': False
    })

    fb_list = client.get('/api/admin/feedback', headers=admin_headers)
    assert fb_list.status_code == 200
    item = next(f for f in fb_list.get_json()['feedback'] if f['comment'] == 'Moderated review')
    assert item['isPublic'] is False

    toggle = client.patch(f"/api/admin/feedback/{item['id']}/visibility", headers=admin_headers, json={'isPublic': True})
    assert toggle.status_code == 200 and toggle.get_json()['feedback']['isPublic'] is True


def test_tc_adm_006_manage_subscription_plan_pricing_and_benefits(client):
    """TC-ADM-006 (US-ADM-10): System Admin updates subscription plan name, pricing, and benefits."""
    _, _, admin_headers = create_admin_account()
    upd = client.put('/api/admin/plans', headers=admin_headers, json={
        'tier_code': 'premium',
        'plan_name': 'Healthy360 Plus',
        'price_monthly': 12.00,
        'price_annual': 108.00,
        'currency': 'SGD',
        'benefits': ['Personalized Workout & Meal Plans', 'What-If Explorer', 'Priority Insights'],
        'is_active': True,
    })
    assert upd.status_code == 200
    assert upd.get_json()['plan']['priceAnnual'] == 108.00
    assert 'Priority Insights' in upd.get_json()['plan']['benefits']

    pub = client.get('/api/plans/public').get_json()['plans']
    prem = next(p for p in pub if p['tierCode'] == 'premium')
    assert prem['priceMonthly'] == 12.00
    assert prem['priceAnnual'] == 108.00
    assert prem['annualPrice'] == 108.00
    assert prem['annualSavings'] == 'Save 25%'


def test_tc_adm_007_review_and_approve_or_reject_articles(client):
    """TC-ADM-007: System Admin lists submitted articles and approves or rejects them."""
    _, _, biz_headers = register_account(client, role='business', name='Author Biz')
    sub = client.post('/api/articles/submit', headers=biz_headers, json={
        'title': 'Sleep Architecture 101', 'category': 'sleep_science',
        'summary': 'REM & deep sleep cycles', 'content': 'Consistent bedtimes protect deep sleep.',
        'authorName': 'Coach Sam',
    }).get_json()['article']

    _, _, admin_headers = create_admin_account()
    listed = client.get('/api/admin/articles', headers=admin_headers)
    assert listed.status_code == 200 and any(a['id'] == sub['id'] for a in listed.get_json()['articles'])

    approved = client.patch(f"/api/admin/articles/{sub['id']}/status", headers=admin_headers, json={'status': 'approved'})
    assert approved.status_code == 200 and approved.get_json()['article']['status'] == 'approved'


def test_tc_adm_008_run_algorithmic_fairness_audit(client, monkeypatch):
    """TC-ADM-008: System Admin runs algorithmic fairness audit across age brackets (handles 503 fallback and 200 audit)."""
    from controls import admin_control

    _, _, admin_headers = create_admin_account()
    for bracket in ('18-29', '45-59'):
        _, _, m_headers = register_account(client)
        onboard_member(client, m_headers, age_bracket=bracket)
        for i in range(5):
            client.post('/api/log-metrics', headers=m_headers, json={
                'date': f'2026-11-0{i + 1}', 'sleep': 7.5, 'heartRate': 64, 'steps': 8500, 'fatigue': 3
            })

    if not admin_control.FAIRLEARN_AVAILABLE:
        unavailable = client.get('/api/admin/fairness-audit?dimension=age_bracket', headers=admin_headers)
        assert unavailable.status_code == 503

    monkeypatch.setattr(admin_control, 'FAIRLEARN_AVAILABLE', True)
    monkeypatch.setattr(admin_control, 'demographic_parity_difference', lambda yt, yp, sensitive_features=None: 0.05, raising=False)
    monkeypatch.setattr(admin_control, 'disparate_impact_ratio', lambda yt, yp, sensitive_features=None: 0.95, raising=False)

    audit = client.get('/api/admin/fairness-audit?dimension=age_bracket', headers=admin_headers)
    assert audit.status_code == 200
    body = audit.get_json()
    assert body['sampleSize'] >= 10
    assert 'demographicParityDifference' in body and 'disparateImpactRatio' in body


def test_tc_adm_009_view_system_audit_and_error_logs(client):
    """TC-ADM-009 (US-ADM-11): System Admin views and filters system audit and error logs."""
    db = SessionLocal()
    try:
        db.add(SystemAuditLog(
            actor_user_id='system', log_level='ERROR', event_type='api_error',
            endpoint='/api/test-error', latency_ms=12, message='Simulated audit error entry'
        ))
        db.commit()
    finally:
        db.close()

    _, _, admin_headers = create_admin_account()
    resp = client.get('/api/admin/logs?level=ERROR&event=api_error', headers=admin_headers)
    assert resp.status_code == 200
    logs = resp.get_json()['logs']
    assert any(l['message'] == 'Simulated audit error entry' for l in logs)


def test_tc_adm_010_fairness_audit_history_and_reference_tier(client):
    """TC-ADM-010: Verify _biometric_reference_tier scoring and GET /api/admin/fairness-audit/history retrieval."""
    from controls.admin_control import _biometric_reference_tier
    from entities.models import DailyLog, FairnessAudit

    assert _biometric_reference_tier(DailyLog(sleep=4.8, heart_rate=86, fatigue=9, steps=2000)) == 0
    assert _biometric_reference_tier(DailyLog(sleep=7.0, heart_rate=70, fatigue=5, steps=7500)) == 1
    assert _biometric_reference_tier(DailyLog(sleep=8.5, heart_rate=56, fatigue=2, steps=12000)) == 2

    db = SessionLocal()
    try:
        if db.query(FairnessAudit).count() == 0:
            db.add(FairnessAudit(
                subgroup_dimension='age_bracket', demographic_parity_diff=0.04,
                disparate_impact_ratio=0.96, subgroup_metrics_json={'18-29': {'count': 5}}, sample_size=10,
            ))
            db.commit()
    finally:
        db.close()

    _, _, admin_headers = create_admin_account()
    hist = client.get('/api/admin/fairness-audit/history', headers=admin_headers)
    assert hist.status_code == 200
    audits = hist.get_json()['audits']
    assert isinstance(audits, list) and len(audits) >= 1
    assert 'dimension' in audits[0] and 'parityStatus' in audits[0]


def test_tc_adm_011_audit_control_and_unhandled_exception_handler(client):
    """TC-ADM-011: Verify audit_control helpers (resolve_user_pk, add_audit_log, record_audit_log) and Flask error handler."""
    from werkzeug.exceptions import NotFound
    from app import app, handle_unhandled_exception
    from controls.audit_control import add_audit_log, record_audit_log, resolve_user_pk

    admin_uid, _, _ = create_admin_account()
    db = SessionLocal()
    try:
        resolved_pk = resolve_user_pk(db, admin_uid)
        assert isinstance(resolved_pk, int) and resolve_user_pk(db, resolved_pk) == resolved_pk
        assert resolve_user_pk(db, None) is None
        add_audit_log(
            db, actor_user_id=admin_uid, log_level='INFO', event_type='admin_action',
            endpoint='/api/admin/test-audit', message='Unit add_audit_log check',
        )
        db.commit()
    finally:
        db.close()

    record_audit_log(
        actor_pk=resolved_pk, log_level='WARN', event_type='imputation',
        endpoint='/api/log-metrics', latency_ms=25, message='Unit record_audit_log check',
    )

    with app.test_request_context('/api/boom'):
        resp, status = handle_unhandled_exception(RuntimeError('Simulated boom'))
        assert status == 500 and resp.get_json()['error'] == 'Internal server error'
        http_err = handle_unhandled_exception(NotFound('Missing resource'))
        assert http_err.code == 404

    db = SessionLocal()
    try:
        msgs = {row.message for row in db.query(SystemAuditLog).all()}
        assert 'Unit add_audit_log check' in msgs
        assert 'Unit record_audit_log check' in msgs
        assert any('Simulated boom' in m for m in msgs)
    finally:
        db.close()
