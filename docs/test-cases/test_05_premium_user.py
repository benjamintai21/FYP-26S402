"""TDD Test Cases for Premium User Stories, Quotas, Plan Generators, Articles, and Subscriptions."""
from datetime import date

from controls.subscription_store_control import _article_payload, _generator_quota_payload
from conftest import create_admin_account, onboard_member, promote_to_premium, register_account
from entities.database import SessionLocal
from entities.models import EducationalArticle, User


def test_tc_prem_001_free_tier_monthly_quota_and_upgrade_gate(client):
    """TC-PREM-001 (US-REG-30): Free registered user gets 5 monthly plan generations, then receives 403 upgrade gate."""
    email, _, headers = register_account(client)
    onboard_member(client, headers)
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.4, 'heartRate': 64, 'steps': 8200, 'fatigue': 3
    })

    for idx in range(5):
        kind = 'workout' if idx % 2 == 0 else 'meal'
        resp = client.post('/api/premium/plans', headers=headers, json={'type': kind})
        assert resp.status_code == 201
        assert resp.get_json()['quota']['remaining'] == 4 - idx

    blocked = client.post('/api/premium/plans', headers=headers, json={'type': 'workout'})
    assert blocked.status_code == 403

    db = SessionLocal()
    try:
        u = db.query(User).filter_by(email=email).one()
        q = _generator_quota_payload(db, u)
        assert q['limit'] == 5 and q['used'] == 5 and q['remaining'] == 0
    finally:
        db.close()


def test_tc_prem_002_generate_and_view_personalized_workout_plan(client):
    """TC-PREM-002 (US-PREM-01, US-PREM-03): Premium user generates and views saved personalized workout plans."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    promote_to_premium(client, headers)
    client.put('/api/preferences', headers=headers, json={
        'availableMinutes': 30, 'workout': ['cycling'], 'dietary': ['balanced']
    })
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.8, 'heartRate': 60, 'steps': 9500, 'fatigue': 2
    })

    gen = client.post('/api/premium/plans', headers=headers, json={'type': 'workout', 'modality': 'cycling', 'duration': 30})
    assert gen.status_code == 201
    body = gen.get_json()
    assert body['quota']['unlimited'] is True
    assert body['plans'][0]['type'] == 'workout'
    assert body['plans'][0]['details']['modality'] == 'cycling'

    listed = client.get('/api/premium/plans', headers=headers)
    assert listed.status_code == 200 and len(listed.get_json()['plans']) >= 1


def test_tc_prem_003_generate_and_view_personalized_meal_plan(client):
    """TC-PREM-003 (US-PREM-02, US-PREM-04): Premium user generates and views saved personalized meal plans."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    promote_to_premium(client, headers)
    client.put('/api/preferences', headers=headers, json={
        'availableMinutes': 35, 'workout': ['walking'], 'dietary': ['vegetarian']
    })
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 63, 'steps': 8600, 'fatigue': 3
    })

    gen = client.post('/api/premium/plans', headers=headers, json={'type': 'meal', 'dietary': 'vegetarian'})
    assert gen.status_code == 201
    plan = gen.get_json()['plans'][0]
    assert plan['type'] == 'meal'
    assert 'vegetarian' in plan['details']['dietType'].lower()


def test_tc_prem_004_meal_plan_rejects_unsupported_medical_restrictions(client):
    """TC-PREM-004 (US-PREM-02): Meal plan generator safely blocks unsupported medical/allergy restrictions with 400."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    promote_to_premium(client, headers)
    client.put('/api/preferences', headers=headers, json={
        'availableMinutes': 30, 'workout': ['walking'], 'dietary': ['peanut allergy']
    })
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 63, 'steps': 8600, 'fatigue': 3
    })

    resp = client.post('/api/premium/plans', headers=headers, json={'type': 'meal'})
    assert resp.status_code == 400
    assert 'allergies' in resp.get_json()['error'].lower()


def test_tc_prem_005_delete_saved_generated_plan(client):
    """TC-PREM-005 (US-PREM-03): Member can delete an owned generated plan via DELETE /api/premium/plans/<id>."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    promote_to_premium(client, headers)
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 64, 'steps': 8000, 'fatigue': 3
    })
    plan_id = client.post('/api/premium/plans', headers=headers, json={'type': 'workout'}).get_json()['plans'][0]['id']

    deleted = client.delete(f'/api/premium/plans/{plan_id}', headers=headers)
    assert deleted.status_code == 200
    assert all(p['id'] != plan_id for p in client.get('/api/premium/plans', headers=headers).get_json()['plans'])


def test_tc_prem_006_view_detailed_shap_and_multiple_whatif_comparisons(client):
    """TC-PREM-006 (US-PREM-05, US-PREM-06, US-PREM-07): Premium user inspects detailed SHAP drivers and compares multiple What-If scenarios."""
    _, _, headers = register_account(client)
    onboard_member(client, headers)
    promote_to_premium(client, headers)
    client.post('/api/log-metrics', headers=headers, json={
        'date': date.today().isoformat(), 'sleep': 5.5, 'heartRate': 76, 'steps': 4500, 'fatigue': 7
    })

    latest = client.get('/api/recommendations/latest', headers=headers).get_json()['recommendation']
    assert len(latest['shap_factors']) == 4
    assert latest['explanation']

    s1 = client.post('/api/whatif', headers=headers, json={'sleep': 7.5, 'heartRate': 68, 'steps': 7500, 'fatigue': 4}).get_json()
    s2 = client.post('/api/whatif', headers=headers, json={'sleep': 8.5, 'heartRate': 58, 'steps': 11500, 'fatigue': 2}).get_json()
    assert s2['plan_level'] >= s1['plan_level']


def test_tc_prem_007_receive_personalized_goal_adjustment_insights(client):
    """TC-PREM-007 (US-PREM-08): Premium user receives tailored goal progress adjustment suggestions."""
    _, _, headers = register_account(client)
    promote_to_premium(client, headers)
    client.post('/api/goals', headers=headers, json={
        'title': '10k Steps', 'category': 'steps', 'target': 10000, 'current': 2000, 'unit': 'steps'
    })
    client.post('/api/goals', headers=headers, json={
        'title': 'Sleep 8h', 'category': 'sleep', 'target': 8, 'current': 7, 'unit': 'hours'
    })

    resp = client.get('/api/premium/goal-insights', headers=headers)
    assert resp.status_code == 200
    insights = resp.get_json()['insights']
    assert len(insights) == 2
    assert all('suggestion' in item and 'progressPercent' in item for item in insights)


def test_tc_prem_008_access_expert_reviewed_educational_articles(client):
    """TC-PREM-008 (US-PREM-09): Premium user reads approved educational articles; free users receive 403."""
    _, _, free_headers = register_account(client)
    assert client.get('/api/premium/articles', headers=free_headers).status_code == 403

    _, _, admin_headers = create_admin_account()
    created = client.post('/api/articles/submit', headers=admin_headers, json={
        'title': 'Circadian Alignment', 'category': 'sleep_science',
        'summary': 'Sleep timing habits', 'content': 'Maintain consistent wake times.',
        'authorName': 'Dr. Lim', 'authorCredentials': 'PhD Sleep Physiology',
        'publishImmediately': True,
    })
    assert created.status_code == 201

    _, _, prem_headers = register_account(client)
    promote_to_premium(client, prem_headers)
    resp = client.get('/api/premium/articles', headers=prem_headers)
    assert resp.status_code == 200
    assert any(a['title'] == 'Circadian Alignment' for a in resp.get_json()['articles'])

    art = EducationalArticle(
        article_id=1, author_id=1, title='Sample', category='sleep_science',
        summary='Sum', content_body='Body', approval_status='approved'
    )
    assert _article_payload(art)['title'] == 'Sample'


def test_tc_prem_009_view_cancel_and_renew_subscription(client):
    """TC-PREM-009 (US-PREM-10, US-PREM-11, US-PREM-12): Premium user views subscription details, cancels renewal, and renews."""
    _, _, headers = register_account(client)
    promote_to_premium(client, headers, cycle='monthly')

    view = client.get('/api/subscription', headers=headers)
    assert view.status_code == 200
    assert view.get_json()['subscription']['status'] == 'active'

    cancel = client.post('/api/subscription', headers=headers, json={'action': 'cancel'})
    assert cancel.status_code == 200
    assert cancel.get_json()['subscription']['status'] == 'cancelled'

    renew = client.post('/api/subscription', headers=headers, json={'action': 'renew', 'billing_cycle': 'monthly'})
    assert renew.status_code == 200
    assert renew.get_json()['subscription']['status'] == 'active'
    assert len(renew.get_json()['receipts']) == 2
