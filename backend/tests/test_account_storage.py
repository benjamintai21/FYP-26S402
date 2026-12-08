import uuid
import time
from datetime import date, timedelta

import pytest

from app import app
from database import SessionLocal
from models import DailyLog, Feedback, Recommendation, User, UserProfile, SubscriptionPlan, UserSubscription, Consent, BusinessEvent, EventRegistration
from auth import create_access_token


def register(client, role='registered'):
    email = f'{uuid.uuid4()}@example.test'
    response = client.post('/api/register', json={
        'email': email, 'password': 'test-password', 'name': 'Test User', 'role': role, 'consent': True
    })
    assert response.status_code == 201
    return email, response.get_json()


def test_accounts_and_pseudonymized_logs_are_isolated():
    client = app.test_client()
    email, first = register(client)
    _, second = register(client)

    login = client.post('/api/login', json={'email': email, 'password': 'test-password'})
    assert login.status_code == 200
    headers = {'Authorization': f"Bearer {login.get_json()['token']}"}
    assert client.get('/api/me', headers=headers).get_json()['user']['user_id'] == first['user']['user_id']

    metrics = {'date': date.today().isoformat(), 'sleep': 7, 'heartRate': '', 'steps': 6000, 'fatigue': 4}
    response = client.post('/api/log-metrics', json=metrics, headers=headers)
    assert response.status_code == 200
    latest = client.get('/api/recommendations/latest', headers=headers).get_json()['recommendation']
    assert latest['recommendation_id'] == response.get_json()['recommendation_id']
    assert latest['recommendation']
    assert latest['metrics']['steps'] == 6000
    assert client.get('/api/recommendations/latest', headers={'Authorization': f"Bearer {second['token']}"}).get_json()['recommendation'] is None
    assert client.get('/api/trends', headers=headers).get_json()['logs'] == [{
        'date': metrics['date'], 'sleep': 7, 'heartRate': None, 'steps': 6000, 'fatigue': 4,
        'source': 'manual', 'is_simulated': False,
    }]
    other_headers = {'Authorization': f"Bearer {second['token']}"}
    assert client.get('/api/trends', headers=other_headers).get_json()['logs'] == []
    feedback = {'recommendation_id': latest['recommendation_id'], 'adherence': 'completed', 'comment': 'Helpful'}
    assert client.post('/api/feedback', headers=other_headers, json=feedback).status_code == 404
    assert client.post('/api/feedback', headers=headers, json=feedback).status_code == 201
    assert client.get('/api/recommendations/latest', headers=headers).get_json()['recommendation']['adherence'] == 'completed'

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=first['user']['user_id']).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        log = db.query(DailyLog).filter_by(pseudonym_token=profile.pseudonym_token).one()
        assert log.pseudonym_token != user.user_id
        assert log.was_imputed
        assert db.query(Feedback).filter_by(user_id=user.id, rec_id=latest['recommendation_id']).one().comment_text == 'Helpful'
    finally:
        db.close()


@pytest.mark.parametrize('role,profile', [
    ('registered', 'member'), ('premium', 'member'), ('business', 'business')
])
def test_login_uses_stored_role_and_checks_selected_profile(role, profile):
    client = app.test_client()
    email, registered = register(client, 'business' if role == 'business' else 'registered')
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
        user.role = role
        db.commit()
    finally:
        db.close()

    credentials = {'email': email, 'password': 'test-password'}
    response = client.post('/api/login', json={**credentials, 'profile': profile})
    assert response.status_code == 200
    assert response.get_json()['user']['role'] == role
    headers = {'Authorization': f"Bearer {response.get_json()['token']}"}
    assert client.get('/api/me', headers=headers).get_json()['user']['role'] == role
    wrong_profile = 'business' if profile != 'business' else 'member'
    assert client.post('/api/login', json={**credentials, 'profile': wrong_profile}).status_code == 401
    expected = 200 if role in ('registered', 'premium') else 403
    assert client.get('/api/trends', headers=headers).status_code == expected
    if expected == 403:
        assert client.post('/api/log-metrics', json={}, headers=headers).status_code == 403
        assert client.post('/api/whatif', json={}, headers=headers).status_code == 403


@pytest.mark.parametrize('role', ['admin', 'premium', 'unknown'])
def test_registration_cannot_grant_privileged_roles(role):
    client = app.test_client()
    response = client.post('/api/register', json={
        'email': f'{uuid.uuid4()}@example.test', 'password': 'test-password',
        'name': 'Test User', 'role': role,
    })
    assert response.status_code == 400


def test_role_and_active_status_are_checked_for_existing_tokens():
    client = app.test_client()
    _, registered = register(client)
    headers = {'Authorization': f"Bearer {registered['token']}"}
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
        user.role = 'business'
        db.commit()
        assert client.get('/api/trends', headers=headers).status_code == 403
        user.is_active = False
        db.commit()
        assert client.get('/api/me', headers=headers).status_code == 401
    finally:
        db.close()


def test_admin_login_is_not_available():
    client = app.test_client()
    email, registered = register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
        user.role = 'admin'
        db.commit()
    finally:
        db.close()
    assert client.post('/api/login', json={'email': email, 'password': 'test-password'}).status_code == 401


def test_member_baseline_persists_and_imported_logs_are_labeled():
    client = app.test_client()
    _, registered = register(client)
    headers = {'Authorization': f"Bearer {registered['token']}"}
    profile = {'ageBracket': '30-44', 'activityLevel': 'light', 'baseline': {
        'sleep': 7.5, 'heartRate': 65, 'steps': 8500, 'fatigue': 3,
    }}
    assert client.post('/api/onboarding', json=profile, headers=headers).status_code == 200
    me = client.get('/api/me', headers=headers).get_json()['user']
    assert me['onboarded'] is True
    assert me['baseline'] == profile['baseline']
    today = date.today().isoformat()
    resp = client.post('/api/import-logs', headers=headers, json={'logs': [
        {'date': today, 'sleep': 7.2, 'heartRate': 68, 'steps': 9200, 'fatigue': 3.5},
    ]})
    assert resp.status_code == 200
    assert resp.get_json()['imported'] == 1
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
        stored_profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        log = db.query(DailyLog).filter_by(pseudonym_token=stored_profile.pseudonym_token).one()
        assert log.source == 'import'
        assert log.is_simulated is False
        assert log.fatigue == 3.5
        assert db.query(Recommendation).filter_by(log_id=log.log_id).count() == 1
    finally:
        db.close()


def test_import_logs_supports_csv_idempotency_and_validation():
    client = app.test_client()
    _, registered = register(client)
    headers = {'Authorization': f"Bearer {registered['token']}"}
    assert client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '30-44', 'activityLevel': 'light', 'baseline': {
            'sleep': 7.5, 'heartRate': 65, 'steps': 8500, 'fatigue': 3,
        },
    }).status_code == 200
    today = date.today().isoformat()
    csv_body = f"date,sleep,heartRate,steps,fatigue\n{today},7.4,66,10100,3.0\n2026-01-01,6.2,75,4300,5.5\n"
    first = client.post('/api/import-logs', headers=headers, data=csv_body, content_type='text/csv')
    assert first.status_code == 200
    body = first.get_json()
    assert body['imported'] == 2
    assert body['skipped'] == 0

    # Re-importing the same CSV updates in place rather than duplicating.
    again = client.post('/api/import-logs', headers=headers, data=csv_body, content_type='text/csv')
    assert again.get_json()['updated'] == 2
    assert again.get_json()['imported'] == 0

    # A malformed body is rejected, and a bad row is skipped, not fatal.
    assert client.post('/api/import-logs', headers=headers, json={'logs': 'not-a-list'}).status_code == 400
    mixed = client.post('/api/import-logs', headers=headers, json={'logs': [
        {'date': today, 'sleep': 'abc', 'heartRate': 70, 'steps': 5000, 'fatigue': 4},
        {'date': '2026-02-01', 'sleep': 7.0, 'heartRate': 70, 'steps': 5000, 'fatigue': 4},
    ]})
    assert mixed.status_code == 200
    assert mixed.get_json()['skipped'] == 1
    assert mixed.get_json()['imported'] == 1

    # Imported logs must never be flagged simulated (PDPA exclusion guardrail).
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        logs = db.query(DailyLog).filter_by(pseudonym_token=profile.pseudonym_token).all()
        assert len(logs) == 3
        assert all(log.source == 'import' for log in logs)
        assert all(log.is_simulated is False for log in logs)
    finally:
        db.close()


def test_simulated_business_reset_is_disabled_by_default_and_token_is_single_use(monkeypatch):
    monkeypatch.delenv('DEV_SIMULATED_RESET', raising=False)
    client = app.test_client()
    email, _ = register(client, 'business')
    assert client.post('/api/dev/password-reset', json={'email': email}).status_code == 404
    monkeypatch.setenv('DEV_SIMULATED_RESET', '1')
    response = client.post('/api/dev/password-reset', json={'email': email})
    assert response.status_code == 200
    token = response.get_json()['token']
    payload = {'email': email, 'token': token, 'password': 'new-password'}
    assert client.post('/api/dev/password-reset/confirm', json=payload).status_code == 200
    assert client.post('/api/dev/password-reset/confirm', json=payload).status_code == 400
    assert client.post('/api/login', json={'email': email, 'password': 'new-password', 'profile': 'business'}).status_code == 200


@pytest.mark.parametrize('role', ['registered', 'premium'])
def test_simulated_member_reset_is_local_only_and_revokes_sessions(monkeypatch, role):
    monkeypatch.delenv('DEV_SIMULATED_RESET', raising=False)
    client = app.test_client()
    email, registered = register(client)
    if role == 'premium':
        db = SessionLocal()
        try:
            user = db.query(User).filter_by(user_id=registered['user']['user_id']).one()
            user.role = role
            db.commit()
        finally:
            db.close()
    assert client.post('/api/dev/password-reset', json={'email': email}).status_code == 404
    monkeypatch.setenv('DEV_SIMULATED_RESET', '1')
    assert client.post('/api/dev/password-reset', json={'email': email},
                       environ_base={'REMOTE_ADDR': '192.0.2.1'}).status_code == 404
    response = client.post('/api/dev/password-reset', json={'email': email})
    assert response.status_code == 200
    payload = {'email': email, 'token': response.get_json()['token'], 'password': 'new-password'}
    assert client.post('/api/dev/password-reset/confirm', json=payload,
                       environ_base={'REMOTE_ADDR': '192.0.2.1'}).status_code == 404
    assert client.post('/api/dev/password-reset/confirm', json={**payload, 'token': 'invalid'}).status_code == 400
    assert client.post('/api/dev/password-reset/confirm', json=payload).status_code == 200
    assert client.post('/api/dev/password-reset/confirm', json=payload).status_code == 400
    assert client.get('/api/me', headers={'Authorization': f"Bearer {registered['token']}"}).status_code == 401
    assert client.post('/api/login', json={'email': email, 'password': 'new-password', 'profile': 'member'}).status_code == 200


def test_goals_and_preferences_are_private_and_persisted():
    client = app.test_client()
    _, first = register(client)
    _, second = register(client)
    headers = {'Authorization': f"Bearer {first['token']}"}
    other = {'Authorization': f"Bearer {second['token']}"}
    preferences = {'workout': ['Walking'], 'dietary': ['Vegetarian'], 'availableMinutes': 30}
    assert client.put('/api/preferences', json=preferences, headers=headers).get_json() == preferences
    assert client.get('/api/preferences', headers=other).get_json()['workout'] == []
    goal = {'title': 'Walk more', 'category': 'steps', 'target': 8000, 'current': 2000, 'unit': 'steps'}
    created = client.post('/api/goals', json=goal, headers=headers)
    assert created.status_code == 201
    goal_id = created.get_json()['goal']['id']
    assert client.get('/api/goals', headers=other).get_json()['goals'] == []
    assert client.delete(f'/api/goals/{goal_id}', headers=other).status_code == 404
    goal['current'] = 3000
    assert client.put(f'/api/goals/{goal_id}', json=goal, headers=headers).get_json()['goal']['current'] == 3000
    assert client.delete(f'/api/goals/{goal_id}', headers=headers).status_code == 200
    assert client.get('/api/goals', headers=headers).get_json()['goals'] == []
    goal['target'] = -1
    assert client.post('/api/goals', json=goal, headers=headers).status_code == 400


def test_logout_revokes_only_current_session_and_password_change_revokes_others():
    client = app.test_client()
    email, first = register(client)
    second = client.post('/api/login', json={'email': email, 'password': 'test-password'}).get_json()
    first_headers = {'Authorization': f"Bearer {first['token']}"}
    second_headers = {'Authorization': f"Bearer {second['token']}"}
    assert client.post('/api/logout', headers=first_headers).status_code == 200
    assert client.get('/api/me', headers=first_headers).status_code == 401
    assert client.get('/api/me', headers=second_headers).status_code == 200
    changed = client.post('/api/change-password', headers=second_headers, json={
        'currentPassword': 'test-password', 'newPassword': 'another-password',
    })
    assert changed.status_code == 200
    assert client.get('/api/me', headers=second_headers).status_code == 401
    new_headers = {'Authorization': f"Bearer {changed.get_json()['token']}"}
    assert client.get('/api/me', headers=new_headers).status_code == 200


def test_business_offerings_are_owned_and_event_changes_notify_attendees():
    client = app.test_client()
    _, business = register(client, 'business')
    _, other_business = register(client, 'business')
    _, member = register(client)
    owner_headers = {'Authorization': f"Bearer {business['token']}"}
    other_headers = {'Authorization': f"Bearer {other_business['token']}"}
    member_headers = {'Authorization': f"Bearer {member['token']}"}
    event = {'title': 'Walk together', 'description': 'A group walk', 'dateTime': '2099-01-01T10:00',
             'venue': 'Park', 'capacity': 1}
    response = client.post('/api/business/events', json=event, headers=owner_headers)
    assert response.status_code == 201
    item_id = response.get_json()['item']['id']
    assert client.put(f'/api/business/events/{item_id}', json=event, headers=other_headers).status_code == 404
    assert any(item['id'] == item_id for item in client.get('/api/marketplace').get_json()['events'])
    assert client.post(f'/api/marketplace/events/{item_id}/reserve', headers=member_headers).status_code == 201
    _, another_member = register(client)
    another_headers = {'Authorization': f"Bearer {another_member['token']}"}
    assert client.post(f'/api/marketplace/events/{item_id}/reserve', headers=another_headers).status_code == 409
    event['venue'] = 'Community park'
    assert client.put(f'/api/business/events/{item_id}', json=event, headers=owner_headers).status_code == 200
    assert client.get('/api/event-notifications', headers=member_headers).get_json()['notifications'][0]['event']['venue'] == 'Community park'
    assert client.delete(f'/api/business/events/{item_id}', headers=owner_headers).status_code == 200
    notices = client.get('/api/event-notifications', headers=member_headers).get_json()['notifications']
    assert notices[0]['event']['status'] == 'cancelled'
    assert client.post('/api/business/events', json=event, headers=member_headers).status_code == 403


def test_subscription_purchase_promotes_to_premium():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}
    db = SessionLocal()
    try:
        if not db.query(SubscriptionPlan).filter_by(tier_code='premium').first():
            db.add(SubscriptionPlan(tier_code='premium', plan_name='Test premium', price_monthly=9.90,
                                    currency='SGD', benefits_json=['benefit1'], is_active=True))
            db.commit()
    finally:
        db.close()
    # Start = purchase subscription -> promotes to premium
    started = client.post('/api/subscription', json={'action': 'start'}, headers=headers)
    assert started.status_code == 200
    assert started.get_json()['mode'] == 'subscription_purchase'
    assert started.get_json()['role'] == 'premium'
    assert client.get('/api/me', headers=headers).get_json()['user']['role'] == 'premium'
    # Verify a purchase was recorded
    purchases = client.get('/api/purchases', headers=headers).get_json()['purchases']
    assert len(purchases) == 1
    assert purchases[0]['product']['code'] == 'subscription_premium_monthly'
    # Cancel future renewal (no payment)
    cancelled = client.post('/api/subscription', json={'action': 'cancel'}, headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.get_json()['subscription']['status'] == 'cancelled'
    # Still premium until renewal date passes
    assert client.get('/api/me', headers=headers).get_json()['user']['role'] == 'premium'
    # Renew = purchase again -> extends access
    renewed = client.post('/api/subscription', json={'action': 'renew'}, headers=headers)
    assert renewed.status_code == 200
    assert renewed.get_json()['subscription']['status'] == 'active'
    # Verify another purchase recorded
    purchases = client.get('/api/purchases', headers=headers).get_json()['purchases']
    assert len(purchases) == 2
    # Expire subscription -> role drops to registered
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=member['user']['user_id']).one()
        subscription = db.query(UserSubscription).filter_by(user_id=user.id).one()
        subscription.renewal_date = date(2000, 1, 1)
        db.commit()
    finally:
        db.close()
    assert client.get('/api/me', headers=headers).get_json()['user']['role'] == 'registered'


def test_premium_plan_access_and_unsupported_restrictions():
    from app import FREE_MONTHLY_GENERATOR_QUOTA
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}
    free_get = client.get('/api/premium/plans', headers=headers)
    assert free_get.status_code == 200
    assert free_get.get_json()['quota'] == {
        'limit': FREE_MONTHLY_GENERATOR_QUOTA,
        'used': 0,
        'remaining': FREE_MONTHLY_GENERATOR_QUOTA,
        'unlimited': False,
    }
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=member['user']['user_id']).one()
        user.role = 'premium'
        db.commit()
    finally:
        db.close()
    prefs = {'workout': ['Walking'], 'dietary': ['nut allergy'], 'availableMinutes': 15}
    assert client.put('/api/preferences', json=prefs, headers=headers).status_code == 200
    assert client.post('/api/log-metrics', headers=headers, json={
        'sleep': 7, 'heartRate': 70, 'steps': 8000, 'fatigue': 4,
    }).status_code == 200
    assert client.post('/api/premium/plans', json={'type': 'meal'}, headers=headers).status_code == 400
    workout = client.post('/api/premium/plans', json={'type': 'workout'}, headers=headers)
    assert workout.status_code == 201
    assert workout.get_json()['plans'][0]['details']['minutes'] == 15
    prefs['dietary'] = ['vegan']
    client.put('/api/preferences', json=prefs, headers=headers)
    assert client.post('/api/premium/plans', json={'type': 'meal'}, headers=headers).status_code == 201
    assert client.get('/api/articles', headers=headers).get_json()['articles'] == []


def test_premium_plans_use_own_latest_recovery_state_and_preferences():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=member['user']['user_id']).one()
        user.role = 'premium'
        db.commit()
    finally:
        db.close()
    _, other = register(client)
    other_headers = {'Authorization': f"Bearer {other['token']}"}
    assert client.post('/api/log-metrics', headers=other_headers, json={
        'sleep': 8.5, 'heartRate': 58, 'steps': 12000, 'fatigue': 2,
    }).status_code == 200
    assert client.post('/api/premium/plans', headers=headers, json={'type': 'workout'}).status_code == 409
    prefs = {'workout': ['cycling'], 'dietary': ['vegan'], 'availableMinutes': 15}
    assert client.put('/api/preferences', headers=headers, json=prefs).status_code == 200
    tired = client.post('/api/log-metrics', headers=headers, json={
        'sleep': 5.5, 'heartRate': 80, 'steps': 6000, 'fatigue': 7,
    }).get_json()
    recovery = client.post('/api/premium/plans', headers=headers, json={'type': 'workout'}).get_json()['plans'][0]
    meal = client.post('/api/premium/plans', headers=headers, json={'type': 'meal'}).get_json()['plans'][0]
    assert recovery['details']['recoveryLevel'] == tired['plan_level'] == 0
    assert recovery['details']['recommendationId'] == tired['recommendation_id']
    assert recovery['details']['minutes'] <= 15
    assert 'cycling' in ' '.join(recovery['details']['items']).lower()
    assert meal['details']['recoveryLevel'] == 0
    assert meal['details']['preferences'] == ['vegan']
    fit = client.post('/api/log-metrics', headers=headers, json={
        'sleep': 8.5, 'heartRate': 58, 'steps': 12000, 'fatigue': 2,
    }).get_json()
    active = client.post('/api/premium/plans', headers=headers, json={'type': 'workout'}).get_json()['plans'][0]
    active_meal = client.post('/api/premium/plans', headers=headers, json={'type': 'meal'}).get_json()['plans'][0]
    assert active['details']['recoveryLevel'] == fit['plan_level'] == 2
    assert active['details']['recommendationId'] == fit['recommendation_id']
    assert active['details']['items'] != recovery['details']['items']
    assert active_meal['details']['recoveryLevel'] == 2
    assert active_meal['details']['items'] != meal['details']['items']


def test_challenge_requires_consent_and_excludes_simulated_steps():
    client = app.test_client()
    _, business = register(client, 'business')
    _, member = register(client)
    owner = {'Authorization': f"Bearer {business['token']}"}
    member_headers = {'Authorization': f"Bearer {member['token']}"}
    today = date.today().isoformat()
    challenge = client.post('/api/business/challenges', headers=owner, json={
        'title': 'Walk', 'target': 10000, 'startDate': today, 'endDate': today,
    }).get_json()['challenge']
    path = f"/api/challenges/{challenge['id']}"
    assert client.post(f'{path}/participation', headers=member_headers, json={}).status_code == 400
    assert client.post(f'{path}/participation', headers=member_headers, json={'consent': True}).status_code == 201
    assert client.post('/api/simulated-wearable-sync', headers=member_headers).status_code == 201
    standings = client.get(f'{path}/leaderboard').get_json()['standings']
    assert standings[0]['score'] == 0
    assert set(standings[0]) == {'participant', 'score'}
    assert client.delete(f'{path}/participation', headers=member_headers).status_code == 200
    assert client.get(f'{path}/leaderboard').get_json()['standings'] == []


def test_business_analytics_suppresses_groups_below_five_and_allows_withdrawal():
    client = app.test_client()
    _, business = register(client, 'business')
    owner = {'Authorization': f"Bearer {business['token']}"}
    cohort = client.post('/api/business/cohort', headers=owner).get_json()['cohort']
    members = []
    for index in range(5):
        _, account = register(client)
        headers = {'Authorization': f"Bearer {account['token']}"}
        members.append(headers)
        assert client.post(f"/api/cohorts/{cohort['id']}/participation", headers=headers, json={'consent': True}).status_code == 200
        assert client.post('/api/log-metrics', headers=headers, json={
            'sleep': 7, 'heartRate': 70, 'steps': 6000 + index * 100, 'fatigue': 4,
        }).status_code == 200
        if index == 3:
            assert client.get('/api/business/analytics', headers=owner).get_json()['metrics']['steps'] is None
    result = client.get('/api/business/analytics', headers=owner).get_json()
    assert result['metrics']['steps']['contributors'] == 5
    assert result['metrics']['steps']['average'] == 6200
    assert client.delete(f"/api/cohorts/{cohort['id']}/participation", headers=members[0]).status_code == 200
    assert client.get('/api/business/analytics', headers=owner).get_json()['metrics']['steps'] is None


def test_feedback_is_private_unless_user_opts_in():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}
    comment = str(uuid.uuid4())
    assert client.post('/api/feedback', headers=headers, json={'comment': comment, 'public': False}).status_code == 201
    assert all(item['comment'] != comment for item in client.get('/api/public-feedback').get_json()['feedback'])
    assert client.post('/api/feedback', headers=headers, json={'comment': comment, 'clarity': 5, 'public': True}).status_code == 201
    public = client.get('/api/public-feedback').get_json()['feedback']
    assert any(item['comment'] == comment and 'user_id' not in item for item in public)
    assert client.get('/api/feedback/public').get_json()['feedback'] == public


def test_registration_consent_and_activity_logs():
    client = app.test_client()
    payload = {'email': f'{uuid.uuid4()}@example.test', 'password': 'test-password', 'name': 'Test'}
    assert client.post('/api/register', json=payload).status_code == 400
    _, first = register(client)
    _, second = register(client)
    first_headers = {'Authorization': f"Bearer {first['token']}"}
    second_headers = {'Authorization': f"Bearer {second['token']}"}
    activity = {'title': 'Evening walk', 'date': date.today().isoformat(), 'duration': 20, 'notes': ''}
    response = client.post('/api/activities', json=activity, headers=first_headers)
    assert response.status_code == 201
    activity_id = response.get_json()['activities'][0]['id']
    assert client.get('/api/activities', headers=second_headers).get_json()['activities'] == []
    assert client.delete(f'/api/activities/{activity_id}', headers=second_headers).status_code == 404
    assert client.delete(f'/api/activities/{activity_id}', headers=first_headers).status_code == 200
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=first['user']['user_id']).one()
        assert db.query(Consent).filter_by(user_id=user.id, consent_type='pdpa_lifestyle_processing', is_granted=True).count() == 1
    finally:
        db.close()


def test_authenticated_checkin_completes_within_two_seconds():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}
    started = time.perf_counter()
    response = client.post('/api/log-metrics', headers=headers, json={
        'sleep': 7, 'heartRate': 70, 'steps': 8000, 'fatigue': 4,
    })
    assert response.status_code == 200
    assert time.perf_counter() - started <= 2.0


def test_products_catalog_respects_role_and_purchase_flow_is_isolated():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}

    # Registered member sees only non-premium-only products
    catalog = client.get('/api/products', headers=headers)
    assert catalog.status_code == 200
    products = catalog.get_json()['products']
    assert products
    assert all(not p['premium_only'] for p in products)
    assert all(p['currency'] == 'SGD' for p in products)
    assert all(isinstance(p['content'], dict) for p in products)

    # Purchase the first available product
    target = products[0]
    purchase = client.post(f"/api/products/{target['id']}/purchase", headers=headers)
    assert purchase.status_code == 201
    assert purchase.get_json()['purchase']['product_id'] == target['id']
    assert purchase.get_json()['purchase']['amount_cents'] == target['price_cents']

    # Duplicate purchase is rejected with 409
    duplicate = client.post(f"/api/products/{target['id']}/purchase", headers=headers)
    assert duplicate.status_code == 409

    # Purchases history lists the owned product with its content
    history = client.get('/api/purchases', headers=headers)
    assert history.status_code == 200
    purchases = history.get_json()['purchases']
    assert len(purchases) == 1
    assert purchases[0]['product']['id'] == target['id']
    assert purchases[0]['product']['title'] == target['title']
    assert purchases[0]['product']['content'] == target['content']

    # A second member cannot see the first member's purchases
    _, other = register(client)
    other_headers = {'Authorization': f"Bearer {other['token']}"}
    assert client.get('/api/purchases', headers=other_headers).get_json()['purchases'] == []


def test_premium_only_products_require_premium_role():
    client = app.test_client()
    _, member = register(client)
    member_headers = {'Authorization': f"Bearer {member['token']}"}

    # First, purchase a premium subscription to become a premium user
    sub = client.post('/api/subscription', json={'action': 'start'}, headers=member_headers)
    assert sub.status_code == 200
    assert sub.get_json()['role'] == 'premium'
    assert client.get('/api/me', headers=member_headers).get_json()['user']['role'] == 'premium'

    premium_catalog = client.get('/api/products', headers=member_headers).get_json()['products']
    premium_only = [p for p in premium_catalog if p['premium_only']]
    assert premium_only, 'Expected premium-only products in seed catalog'

    # Premium member can buy a premium-only product
    ok = client.post(f"/api/products/{premium_only[0]['id']}/purchase", headers=member_headers)
    assert ok.status_code == 201

    # A registered member cannot buy a premium-only product
    _, registered_member = register(client)
    reg_headers = {'Authorization': f"Bearer {registered_member['token']}"}
    blocked = client.post(f"/api/products/{premium_only[0]['id']}/purchase", headers=reg_headers)
    assert blocked.status_code == 403


def test_public_plans_and_pricing():
    client = app.test_client()
    res = client.get('/api/plans/public')
    assert res.status_code == 200
    data = res.get_json()
    assert 'plans' in data
    tier_codes = [p['tierCode'] for p in data['plans']]
    assert 'free' in tier_codes or 'premium' in tier_codes


def test_admin_suspend_user_and_moderate_feedback():
    client = app.test_client()
    _, member = register(client)
    member_headers = {'Authorization': f"Bearer {member['token']}"}

    # Submit feedback from member
    fb_res = client.post('/api/feedback', headers=member_headers, json={'clarity': 5, 'trust': 5, 'comment': 'Great', 'public': False})
    assert fb_res.status_code == 201

    # Create admin user & token
    _, admin_reg = register(client)
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter_by(user_id=admin_reg['user']['user_id']).one()
        admin_user.role = 'admin'
        db.commit()
        admin_token = create_access_token(admin_user.user_id, admin_user.session_version)
        admin_headers = {'Authorization': f"Bearer {admin_token}"}

        # Admin gets feedback list
        fb_list = client.get('/api/admin/feedback', headers=admin_headers)
        assert fb_list.status_code == 200
        items = fb_list.get_json()['feedback']
        target_fb = next(f for f in items if f['user']['id'] == member['user']['user_id'])
        assert target_fb['isPublic'] is False

        # Admin toggles feedback visibility to public
        vis_res = client.patch(f"/api/admin/feedback/{target_fb['id']}/visibility", headers=admin_headers, json={'isPublic': True})
        assert vis_res.status_code == 200
        assert vis_res.get_json()['feedback']['isPublic'] is True

        # Now public endpoint shows it
        pub_fb = client.get('/api/feedback/public').get_json()['feedback']
        assert any(f['id'] == target_fb['id'] for f in pub_fb)

        # Admin suspends member
        suspend_res = client.patch(f"/api/admin/users/{member['user']['user_id']}/status", headers=admin_headers, json={'is_active': False})
        assert suspend_res.status_code == 200
        assert suspend_res.get_json()['user']['is_active'] is False

        # Suspended member cannot call authenticated endpoints
        assert client.get('/api/me', headers=member_headers).status_code == 401

        # Admin reactivates member
        reactivate = client.patch(f"/api/admin/users/{member['user']['user_id']}/status", headers=admin_headers, json={'is_active': True})
        assert reactivate.status_code == 200
        assert reactivate.get_json()['user']['is_active'] is True
    finally:
        db.close()


def test_business_profile_and_event_registrations():
    client = app.test_client()
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}

    # Update business profile
    update_res = client.put('/api/profile', headers=biz_headers, json={'businessName': 'FitPro Academy'})
    assert update_res.status_code == 200
    assert update_res.get_json()['user']['businessName'] == 'FitPro Academy'

    # Create event
    event_payload = {
        'title': 'Outdoor Boot Camp',
        'description': 'High energy fitness training session.',
        'venue': 'Marina Bay Sands',
        'capacity': 25,
        'dateTime': f"{(date.today() + timedelta(days=30)).isoformat()}T08:00",
    }
    create_evt = client.post('/api/business/events', headers=biz_headers, json=event_payload)
    assert create_evt.status_code == 201
    event_id = create_evt.get_json()['item']['id']

    # Registered member reserves the event
    _, member = register(client)
    member_headers = {'Authorization': f"Bearer {member['token']}"}
    reserve_res = client.post(f'/api/marketplace/events/{event_id}/reserve', headers=member_headers)
    assert reserve_res.status_code == 201

    # Business user views event registrations
    reg_list_res = client.get(f'/api/business/events/{event_id}/registrations', headers=biz_headers)
    assert reg_list_res.status_code == 200
    reg_data = reg_list_res.get_json()
    assert reg_data['count'] == 1
    assert reg_data['registrations'][0]['user']['name'] == 'Test User'

    # Check that GET /api/marketplace reflects is_reserved=True and spots_left
    market_res = client.get('/api/marketplace', headers=member_headers)
    assert market_res.status_code == 200
    events = market_res.get_json()['events']
    assert any(e['id'] == event_id and e['is_reserved'] is True and e['spots_left'] == 24 for e in events)

    # Member cancels reservation
    cancel_res = client.post(f'/api/marketplace/events/{event_id}/cancel', headers=member_headers)
    assert cancel_res.status_code == 200

    # Marketplace now reflects is_reserved=False and spots_left restored to 25
    market_after = client.get('/api/marketplace', headers=member_headers)
    events_after = market_after.get_json()['events']
    assert any(e['id'] == event_id and e['is_reserved'] is False and e['spots_left'] == 25 for e in events_after)


def test_subscription_purchase_supports_annual_cycle_and_self_heals():
    client = app.test_client()
    _, member = register(client)
    member_headers = {'Authorization': f"Bearer {member['token']}"}

    # Test annual cycle purchase with self-healing
    sub = client.post('/api/subscription', json={'action': 'start', 'billing_cycle': 'annual'}, headers=member_headers)
    assert sub.status_code == 200
    data = sub.get_json()
    assert data['role'] == 'premium'
    assert data['subscription']['status'] == 'active'
    assert len(data['receipts']) >= 1
    assert data['receipts'][0]['amount_cents'] == 9500
    assert 'REC-' in data['receipts'][0]['receipt_no']

    # Check that me endpoint reflects premium
    assert client.get('/api/me', headers=member_headers).get_json()['user']['role'] == 'premium'


def test_onboarding_assessment_uses_ml_model_and_persists_goals():
    client = app.test_client()

    # 1. Test public ML assessment without auth (Pre-signup assessment)
    quiz_payload = {
        'objective': 'Build sustainable daily energy & beat mid-day crashes',
        'motivation': 'I want more vibrant energy for family and work',
        'goals': {
            'dailySteps': 8500,
            'sleepHours': 7.5,
            'workoutType': 'Walking & Cardio',
            'availableMinutes': 40
        },
        'ratings': {
            'energyLevel': 4,
            'stressLevel': 2,
            'habitConsistency': 4,
            'recoveryQuality': 4
        },
        'ageBracket': '30-44',
        'activityLevel': 'moderate',
        'baseline': {
            'sleep': 7.5,
            'heartRate': 65,
            'steps': 8500,
            'fatigue': 3.0
        }
    }

    assess_res = client.post('/api/onboarding/assess', json=quiz_payload)
    assert assess_res.status_code == 200
    plan = assess_res.get_json()
    assert 'recommendation' in plan
    assert 'plan_level' in plan
    assert 'explanation' in plan
    assert 'shap_factors' in plan
    assert 'what_if' in plan
    assert 'personalized_profile' in plan
    assert plan['personalized_profile']['objective'] == quiz_payload['objective']
    assert len(plan['personalized_profile']['roadmap']) == 3
    assert plan['calibrated_baseline']['steps'] == 8500

    # 2. Test saving onboarding with questionnaire preferences for an authenticated user
    _, member = register(client)
    member_headers = {'Authorization': f"Bearer {member['token']}"}

    save_payload = {
        'ageBracket': '30-44',
        'activityLevel': 'moderate',
        'baseline': {
            'sleep': 7.5,
            'heartRate': 65,
            'steps': 8500,
            'fatigue': 3.0
        },
        'goals': quiz_payload['goals']
    }

    save_res = client.post('/api/onboarding', headers=member_headers, json=save_payload)
    assert save_res.status_code == 200
    user_data = save_res.get_json()['user']
    assert user_data['onboarded'] is True
    assert user_data['baseline']['steps'] == 8500

    # Verify auto-created goals
    goals_res = client.get('/api/goals', headers=member_headers)
    assert goals_res.status_code == 200
    goals = goals_res.get_json()['goals']
    assert len(goals) >= 1
    assert any(g['title'] == 'Daily Step Target' for g in goals)


def test_member_profile_update_supports_baselines_and_demographics():
    client = app.test_client()
    _, member = register(client)
    headers = {'Authorization': f"Bearer {member['token']}"}

    # Initial onboarding
    client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '18-29',
        'activityLevel': 'light',
        'baseline': {'sleep': 7.0, 'heartRate': 75, 'steps': 6000, 'fatigue': 5.0}
    })

    # Update profile with new display name, age bracket, and improved baselines
    update_payload = {
        'displayName': 'AeroRunnerSG',
        'name': 'Jason Tan',
        'ageBracket': '30-44',
        'activityLevel': 'very_active',
        'baseline': {
            'sleep': 8.0,
            'heartRate': 58,
            'steps': 11000,
            'fatigue': 2.5
        }
    }
    update_res = client.put('/api/profile', headers=headers, json=update_payload)
    assert update_res.status_code == 200
    updated_user = update_res.get_json()['user']

    assert updated_user['displayName'] == 'AeroRunnerSG'
    assert updated_user['name'] == 'Jason Tan'
    assert updated_user['ageBracket'] == '30-44'
    assert updated_user['activityLevel'] == 'very_active'
    assert updated_user['baseline']['sleep'] == 8.0
    assert updated_user['baseline']['heartRate'] == 58
    assert updated_user['baseline']['steps'] == 11000
    assert updated_user['baseline']['fatigue'] == 2.5

    # Verify GET /api/profile reflects the changes
    get_res = client.get('/api/profile', headers=headers)
    assert get_res.status_code == 200
    profile_data = get_res.get_json()['user']
    assert profile_data['displayName'] == 'AeroRunnerSG'
    assert profile_data['baseline']['heartRate'] == 58

    # Verify invalid values are rejected
    bad_res = client.put('/api/profile', headers=headers, json={'ageBracket': 'invalid_bracket'})
    assert bad_res.status_code == 400

    bad_hr = client.put('/api/profile', headers=headers, json={'baseline': {'heartRate': 200}})
    assert bad_hr.status_code == 400


def test_activity_logs_support_workout_type_calories_and_intensity():
    client = app.test_client()
    _, registered = register(client)
    headers = {'Authorization': f"Bearer {registered['token']}"}

    payload = {
        'title': 'Morning Marina Run',
        'date': date.today().isoformat(),
        'duration': 45,
        'notes': 'Felt great in Zone 3 pacing.',
        'workout_type': 'running',
        'calories': 420,
        'distance_km': 6.25,
        'intensity': 'vigorous',
    }
    res = client.post('/api/activities', json=payload, headers=headers)
    assert res.status_code == 201
    activities = res.get_json()['activities']
    assert len(activities) == 1
    act = activities[0]
    assert act['title'] == 'Morning Marina Run'
    assert act['duration'] == 45
    assert act['notes'] == 'Felt great in Zone 3 pacing.'
    assert act['workout_type'] == 'running'
    assert act['calories'] == 420
    assert act['distance_km'] == 6.25
    assert act['intensity'] == 'vigorous'

    # Verify GET returns unpacked metadata
    get_res = client.get('/api/activities', headers=headers)
    assert get_res.status_code == 200
    get_act = get_res.get_json()['activities'][0]
    assert get_act['workout_type'] == 'running'
    assert get_act['calories'] == 420
    assert get_act['distance_km'] == 6.25
    assert get_act['intensity'] == 'vigorous'


def test_logged_workout_strain_feeds_back_into_next_day_shap_prediction():
    client = app.test_client()
    _, registered = register(client)
    headers = {'Authorization': f"Bearer {registered['token']}"}

    # 1. User completes and logs a high-strain session (45 min @ RPE 8)
    activity_payload = {
        'title': 'High-Intensity Interval Session',
        'date': date.today().isoformat(),
        'duration': 45,
        'rpe_score': 8,
        'training_load': 360,
        'workout_type': 'hiit',
        'intensity': 'vigorous',
        'adherence_status': 'completed',
        'notes': 'All-out sprints on track.',
    }
    act_res = client.post('/api/activities', json=activity_payload, headers=headers)
    assert act_res.status_code == 201

    # 2. User checks in next morning with borderline/compromised recovery (5.5 hrs sleep)
    metrics_payload = {
        'sleep': 5.5,
        'heartRate': 76,
        'steps': 4500,
        'fatigue': 6.0,
    }
    log_res = client.post('/api/log-metrics', json=metrics_payload, headers=headers)
    assert log_res.status_code == 200
    data = log_res.get_json()

    # Closed-loop verification:
    # Model recommends Active Recovery
    assert data['plan_level'] == 0
    assert 'Active Recovery' in data['recommendation']

    # SHAP factors contain yesterday_training_load
    factor_keys = [f['key'] for f in data['shap_factors']]
    assert 'yesterday_training_load' in factor_keys

    # SHAP factor sum still normalizes to 100%
    total_shap = sum(abs(f['impact']) for f in data['shap_factors'])
    assert total_shap == pytest.approx(100.0, abs=0.5)

    # Explanation text references yesterday's high-strain session
    assert "yesterday's high-strain session (45 min @ RPE 8)" in data['explanation']


def test_admin_search_three_state_status_and_plan_management():
    client = app.test_client()
    _, target = register(client)
    target_uid = target['user']['user_id']
    target_email = target['user']['email']

    _, admin_reg = register(client)
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter_by(user_id=admin_reg['user']['user_id']).one()
        admin_user.role = 'admin'
        db.commit()
        admin_token = create_access_token(admin_user.user_id, admin_user.session_version)
        admin_headers = {'Authorization': f"Bearer {admin_token}"}

        # 1. Search by email substring
        search_res = client.get(f'/api/admin/users?q={target_email}', headers=admin_headers)
        assert search_res.status_code == 200
        found = search_res.get_json()['users']
        assert len(found) == 1
        assert found[0]['user_id'] == target_uid
        assert found[0]['account_status'] == 'active'

        # 2. Suspend -> Deactivate -> Activate lifecycle
        susp = client.patch(f'/api/admin/users/{target_uid}/status', headers=admin_headers, json={'status': 'suspended'})
        assert susp.status_code == 200
        assert susp.get_json()['user']['account_status'] == 'suspended'
        assert susp.get_json()['user']['is_active'] is False

        deact = client.patch(f'/api/admin/users/{target_uid}/status', headers=admin_headers, json={'status': 'deactivated'})
        assert deact.status_code == 200
        assert deact.get_json()['user']['account_status'] == 'deactivated'
        assert deact.get_json()['user']['is_active'] is False

        act = client.patch(f'/api/admin/users/{target_uid}/status', headers=admin_headers, json={'status': 'active'})
        assert act.status_code == 200
        assert act.get_json()['user']['account_status'] == 'active'
        assert act.get_json()['user']['is_active'] is True

        # 3. Admin updates subscription plan metadata (monthly & annual)
        plan_res = client.put('/api/admin/plans', headers=admin_headers, json={
            'tier_code': 'premium',
            'plan_name': 'Healthy360 Plus Pro',
            'price_monthly': 12.50,
            'price_annual': 120.00,
            'currency': 'SGD',
            'benefits': ['Unlimited AI Plans', 'Priority Insights'],
            'is_active': True,
        })
        assert plan_res.status_code == 200
        updated_plan = plan_res.get_json()['plan']
        assert updated_plan['planName'] == 'Healthy360 Plus Pro'
        assert updated_plan['priceMonthly'] == 12.50
        assert updated_plan['priceAnnual'] == 120.00
        assert updated_plan['benefits'] == ['Unlimited AI Plans', 'Priority Insights']

        # Public landing endpoint and subscription purchase reflect the updated annual price
        pub_plans = client.get('/api/plans/public').get_json()['plans']
        prem_pub = next(p for p in pub_plans if p['tierCode'] == 'premium')
        assert prem_pub['priceAnnual'] == 120.00
        assert prem_pub['annualPrice'] == 120.00
        assert prem_pub['annualSavings'] == 'Save 20%'

        _, buyer = register(client)
        buyer_headers = {'Authorization': f"Bearer {buyer['token']}"}
        sub_get = client.get('/api/subscription', headers=buyer_headers)
        assert sub_get.status_code == 200
        assert sub_get.get_json()['annualPrice'] == 120.00
        sub_buy = client.post('/api/subscription', headers=buyer_headers, json={'action': 'start', 'billing_cycle': 'annual'})
        assert sub_buy.status_code == 200
        assert sub_buy.get_json()['receipts'][0]['amount_cents'] == 12000
    finally:
        client.put('/api/admin/plans', headers=admin_headers, json={
            'tier_code': 'premium',
            'plan_name': 'Healthy360 Plus',
            'price_monthly': 9.90,
            'price_annual': 95.00,
            'currency': 'SGD',
            'benefits': ['Personalized Workout & Meal Plans', 'What-If Explorer'],
            'is_active': True,
        })
        db.close()


def test_business_extended_profile_and_free_tier_quota():
    client = app.test_client()

    # 1. Business extended profile fields
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}
    upd = client.put('/api/profile', headers=biz_headers, json={
        'businessName': 'Apex Wellness SG',
        'businessCategory': 'Yoga & Mindfulness',
        'businessLocation': '10 Marina Blvd, Singapore',
        'businessContact': 'hello@apexwellness.sg',
        'businessDescription': 'Boutique studio specializing in recovery yoga.',
    })
    assert upd.status_code == 200
    u = upd.get_json()['user']
    assert u['businessName'] == 'Apex Wellness SG'
    assert u['businessCategory'] == 'Yoga & Mindfulness'
    assert u['businessLocation'] == '10 Marina Blvd, Singapore'
    assert u['businessContact'] == 'hello@apexwellness.sg'
    assert u['businessDescription'] == 'Boutique studio specializing in recovery yoga.'

    # 2. Free-tier generator monthly quota
    from app import FREE_MONTHLY_GENERATOR_QUOTA
    _, reg = register(client)
    reg_headers = {'Authorization': f"Bearer {reg['token']}"}
    assert client.post('/api/log-metrics', headers=reg_headers, json={
        'sleep': 7.5, 'heartRate': 68, 'steps': 8000, 'fatigue': 4,
    }).status_code == 200

    for i in range(FREE_MONTHLY_GENERATOR_QUOTA):
        res = client.post('/api/premium/plans', headers=reg_headers, json={'type': 'workout' if i % 2 == 0 else 'meal'})
        assert res.status_code == 201
        assert res.get_json()['quota']['remaining'] == FREE_MONTHLY_GENERATOR_QUOTA - (i + 1)

    over = client.post('/api/premium/plans', headers=reg_headers, json={'type': 'workout'})
    assert over.status_code == 403
    assert 'limit reached' in over.get_json()['error'].lower()


def test_professional_article_submission_approval_and_byline():
    client = app.test_client()
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}

    # Business professional submits an evidence-based article
    sub = client.post('/api/articles/submit', headers=biz_headers, json={
        'title': 'HRV-Guided Recovery Pacing',
        'authorName': 'Dr. Marcus Tan, DPT',
        'authorCredentials': 'Registered Sports Physiotherapist',
        'category': 'recovery_pacing',
        'readTimeMinutes': 7,
        'summary': 'Using heart rate variability trends to pace weekly training.',
        'content': 'Full evidence-based guide on parasympathetic recovery...',
        'references': ['Plews et al. (2013). Training adaptation and HRV. Sports Med.'],
    })
    assert sub.status_code == 201
    art = sub.get_json()['article']
    assert art['status'] == 'pending'
    assert art['authorName'] == 'Dr. Marcus Tan, DPT'

    # Premium user cannot see pending article yet
    _, prem = register(client)
    prem_headers = {'Authorization': f"Bearer {prem['token']}"}
    db = SessionLocal()
    try:
        prem_u = db.query(User).filter_by(user_id=prem['user']['user_id']).one()
        prem_u.role = 'premium'
        _, admin_reg = register(client)
        admin_u = db.query(User).filter_by(user_id=admin_reg['user']['user_id']).one()
        admin_u.role = 'admin'
        db.commit()
        admin_token = create_access_token(admin_u.user_id, admin_u.session_version)
        admin_headers = {'Authorization': f"Bearer {admin_token}"}
    finally:
        db.close()

    assert client.get('/api/articles', headers=prem_headers).get_json()['articles'] == []

    # Admin reviews and approves
    queue = client.get('/api/admin/articles', headers=admin_headers)
    assert queue.status_code == 200
    assert len(queue.get_json()['articles']) == 1

    approve = client.patch(f"/api/admin/articles/{art['id']}/status", headers=admin_headers, json={'status': 'approved'})
    assert approve.status_code == 200
    assert approve.get_json()['article']['status'] == 'approved'

    # Premium user now sees approved article with author credentials & references
    live = client.get('/api/articles', headers=prem_headers).get_json()['articles']
    assert len(live) == 1
    assert live[0]['authorCredentials'] == 'Registered Sports Physiotherapist'
    assert live[0]['references'] == ['Plews et al. (2013). Training adaptation and HRV. Sports Med.']


def test_partner_storefront_perks_and_business_publishing():
    client = app.test_client()
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}

    # Business partner publishes a free sponsored perk to the Store
    pub = client.post('/api/business/products', headers=biz_headers, json={
        'type': 'partner_perk',
        'title': '15% Off Recovery Cryo & Massage',
        'description': 'Partner sponsor perk for Healthy360 members.',
        'price': 0,
        'redeemCode': 'H360-CRYO15',
        'locations': 'Tanjong Pagar Studio',
    })
    assert pub.status_code == 201
    item = pub.get_json()['item']
    assert item['isSponsored'] is True
    assert item['content']['redeemCode'] == 'H360-CRYO15'

    # Registered member sees the partner perk in Store catalog and can claim it
    _, reg = register(client)
    reg_headers = {'Authorization': f"Bearer {reg['token']}"}
    catalog = client.get('/api/products', headers=reg_headers).get_json()['products']
    perk = next((p for p in catalog if p['id'] == item['id']), None)
    assert perk is not None
    assert perk['is_sponsored'] is True

    claim = client.post(f"/api/products/{perk['id']}/purchase", headers=reg_headers)
    assert claim.status_code == 201

    # Business removes the perk
    rem = client.delete(f"/api/business/products/{item['id']}", headers=biz_headers)
    assert rem.status_code == 200


def test_points_earning_and_perk_redemption():
    client = app.test_client()
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}
    today = date.today().isoformat()
    ch = client.post('/api/business/challenges', headers=biz_headers, json={
        'title': 'Points Step Sprint', 'target': 5000, 'startDate': today, 'endDate': today,
    }).get_json()['challenge']

    _, reg = register(client)
    reg_headers = {'Authorization': f"Bearer {reg['token']}"}

    # 1. Join challenge (+50 pts)
    join_res = client.post(f"/api/challenges/{ch['id']}/participation", headers=reg_headers, json={'consent': True})
    assert join_res.status_code == 201
    assert join_res.get_json()['pointsEarned'] == 50
    assert join_res.get_json()['pointsBalance'] == 50

    # 2. Complete a fitness goal (+100 pts)
    goal_res = client.post('/api/goals', headers=reg_headers, json={
        'title': 'Hit 8k Steps', 'category': 'steps', 'target': 8000, 'current': 8000,
        'unit': 'steps', 'deadline': today, 'status': 'completed',
    })
    assert goal_res.status_code == 201
    assert goal_res.get_json()['pointsBalance'] == 150

    # 3. Log a workout activity (+25 pts)
    act_res = client.post('/api/activities', headers=reg_headers, json={
        'title': 'Evening Walk', 'date': today, 'duration': 30, 'notes': 'Good pace',
    })
    assert act_res.status_code == 201

    pts = client.get('/api/points', headers=reg_headers).get_json()
    assert pts['pointsBalance'] == 175
    assert len(pts['transactions']) == 3

    # 4. Redeem a sponsor perk (50 pts)
    catalog = client.get('/api/products', headers=reg_headers).get_json()['products']
    perk = next(p for p in catalog if p['code'] == 'sponsor_purefuel_recovery')
    redeem = client.post(f"/api/products/{perk['id']}/redeem", headers=reg_headers)
    assert redeem.status_code == 201
    assert redeem.get_json()['pointsSpent'] == 50
    assert redeem.get_json()['pointsBalance'] == 125

    # 5. Purchase a paid item using points discount
    paid = next(p for p in catalog if p['price_cents'] > 0 and not p['premium_only'])
    disc = client.post(f"/api/products/{paid['id']}/purchase", headers=reg_headers, json={'usePointsDiscount': True})
    assert disc.status_code == 201
    assert disc.get_json()['discountCents'] == 125
    assert disc.get_json()['pointsBalance'] == 0


def test_multi_type_challenges_and_checkin_goal_points_sync():
    client = app.test_client()
    _, biz = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz['token']}"}
    today = date.today().isoformat()

    # 1. Business creates an Active Minutes challenge (non-step challenge)
    ch_res = client.post('/api/business/challenges', headers=biz_headers, json={
        'title': '30-Min Active Burst',
        'metric': 'active_minutes',
        'target': 30,
        'startDate': today,
        'endDate': today,
    })
    assert ch_res.status_code == 201
    ch = ch_res.get_json()['challenge']
    assert ch['metric'] == 'active_minutes'

    _, reg = register(client)
    reg_headers = {'Authorization': f"Bearer {reg['token']}"}

    # 2. Member sets active daily steps & sleep goals
    goal_res = client.post('/api/goals', headers=reg_headers, json={
        'title': 'Walk 8k Today', 'category': 'steps', 'target': 8000, 'current': 0,
        'unit': 'steps', 'deadline': today, 'status': 'active',
    })
    assert goal_res.status_code == 201
    goal_id = goal_res.get_json()['goal']['id']

    sleep_goal_res = client.post('/api/goals', headers=reg_headers, json={
        'title': 'Sleep 7.5 Hours', 'category': 'sleep', 'target': 7.5, 'current': 0,
        'unit': 'hours', 'deadline': today, 'status': 'active',
    })
    assert sleep_goal_res.status_code == 201

    # 3. Member submits a daily check-in with 9000 steps & 8.0h sleep -> +15 + 100 + 100 = 215 pts
    ci_res = client.post('/api/log-metrics', headers=reg_headers, json={
        'sleep': 8.0, 'heartRate': 68, 'steps': 9000, 'fatigue': 4,
    })
    assert ci_res.status_code == 200
    ci_data = ci_res.get_json()
    assert ci_data['pointsEarned'] == 215
    assert ci_data['pointsBalance'] == 215
    assert 'Walk 8k Today' in ci_data['completedGoals']
    assert 'Sleep 7.5 Hours' in ci_data['completedGoals']

    # Verify goal is marked completed in /api/goals
    goals_list = client.get('/api/goals', headers=reg_headers).get_json()['goals']
    updated_goal = next(g for g in goals_list if g['id'] == goal_id)
    assert updated_goal['status'] == 'completed'
    assert updated_goal['current'] == 9000

    # 4. Member joins Active Minutes challenge (+50 pts) and logs a 40-min workout (+25 pts)
    join_res = client.post(f"/api/challenges/{ch['id']}/participation", headers=reg_headers, json={'consent': True})
    assert join_res.status_code == 201
    assert join_res.get_json()['pointsBalance'] == 265

    client.post('/api/activities', headers=reg_headers, json={
        'title': 'Tempo Run', 'date': today, 'duration': 40, 'notes': 'Strong run',
    })

    # 5. Viewing leaderboard scores 40 active_minutes >= 30 target -> awards +150 completion bonus!
    lb = client.get(f"/api/challenges/{ch['id']}/leaderboard", headers=reg_headers).get_json()
    assert lb['standings'][0]['score'] == 40
    assert lb['currentUserRank'] == 1

    pts = client.get('/api/points', headers=reg_headers).get_json()
    assert pts['pointsBalance'] == 440  # 215 + 50 + 25 + 150


def test_metabolic_profile_adaptive_tdee_and_activity_precision():
    client = app.test_client()
    _, reg = register(client)
    headers = {'Authorization': f"Bearer {reg['token']}"}

    # 1. Update body physiology (80 kg, 180 cm, male, 30 yrs, mild deficit)
    prof_res = client.put('/api/profile', headers=headers, json={
        'bodyMetrics': {
            'weightKg': 80.0,
            'heightCm': 180.0,
            'sex': 'male',
            'ageYears': 30,
            'calorieGoalMode': 'mild_deficit',
        },
        'baseline': {'heartRate': 62, 'steps': 9000, 'sleep': 7.5, 'fatigue': 4},
    })
    assert prof_res.status_code == 200
    bm = prof_res.get_json()['user']['bodyMetrics']
    assert bm['weightKg'] == 80.0
    assert bm['heightCm'] == 180.0
    assert bm['sex'] == 'male'
    assert bm['ageYears'] == 30
    assert bm['calorieGoalMode'] == 'mild_deficit'
    assert bm['usingDefaults'] is False

    # 2. Seed paired check-ins across 10 days (80.0 kg -> 79.4 kg on 2200 kcal/day)
    base_day = date.today() - timedelta(days=10)
    weights = [80.0, 79.8, 79.6, 79.4]
    offsets = [0, 3, 7, 10]
    for w, off in zip(weights, offsets):
        d = (base_day + timedelta(days=off)).isoformat()
        ci = client.post('/api/log-metrics', headers=headers, json={
            'date': d, 'sleep': 7.5, 'heartRate': 62, 'steps': 9000, 'fatigue': 4,
            'weightKg': w, 'calorieIntake': 2200,
        })
        assert ci.status_code == 200

    # 3. Verify explainable metabolic summary & adaptive TDEE calibration
    meta_res = client.get('/api/metabolic/summary', headers=headers)
    assert meta_res.status_code == 200
    meta = meta_res.get_json()
    assert meta['physiology']['weight_kg'] == 79.4
    assert meta['bmr']['bmr'] == 1774  # 10*79.4 + 6.25*180 - 5*30 + 5
    assert meta['adaptive_calibration']['status'] == 'calibrated'
    assert meta['adaptive_calibration']['paired_days'] == 4
    assert len(meta['drivers']) >= 4
    assert len(meta['karvonen_zones']['zones']) == 5
    assert meta['karvonen_zones']['resting_hr'] == 62

    # 4. Activity auto-computation using ACSM speed + Keytel HR on 80 kg profile
    act_res = client.post('/api/activities', headers=headers, json={
        'title': 'Track Tempo Run',
        'date': date.today().isoformat(),
        'duration': 30,
        'workout_type': 'running',
        'avg_speed_kmh': 10.0,
        'incline_pct': 1.0,
    })
    assert act_res.status_code == 201
    act = act_res.get_json()['activities'][0]
    assert act['calories'] > 300
    assert act['calorie_method'] == 'ACSM Running VO2'
    assert 'ACSM Running VO2' in act['calorie_formula']

    # Keytel HR overrides when avg_hr is supplied
    hr_act = client.post('/api/activities', headers=headers, json={
        'title': 'Zone 3 Treadmill',
        'date': date.today().isoformat(),
        'duration': 30,
        'workout_type': 'running',
        'avg_hr': 152,
    })
    assert hr_act.status_code == 201
    hr_entry = hr_act.get_json()['activities'][0]
    assert hr_entry['calorie_method'] == 'Heart Rate (Keytel 2005)'
    assert 'Keytel HR' in hr_entry['calorie_formula']


def test_metabolic_target_solver_and_recovery_guardrail():
    client = app.test_client()
    _, reg = register(client)
    headers = {'Authorization': f"Bearer {reg['token']}"}

    client.put('/api/profile', headers=headers, json={
        'bodyMetrics': {'weightKg': 75.0, 'heightCm': 175.0, 'sex': 'male', 'ageYears': 32},
        'baseline': {'heartRate': 65},
    })

    # Log fatigued state -> Active Recovery recommendation (plan_level == 0)
    ci = client.post('/api/log-metrics', headers=headers, json={
        'sleep': 4.5, 'heartRate': 82, 'steps': 3000, 'fatigue': 9,
    })
    assert ci.status_code == 200
    assert ci.get_json()['plan_level'] == 0

    solve = client.post('/api/metabolic/solve-target', headers=headers, json={
        'modality': 'running',
        'target_calories': 400,
        'duration_minutes': 30,
        'incline_pct': 0,
    })
    assert solve.status_code == 200
    data = solve.get_json()
    assert data['required_speed_kmh'] > 8.0
    assert data['required_pace'] is not None
    assert data['target_hr_bpm'] >= 110
    assert data['safety_notice'] is not None
    assert 'Active Recovery' in data['safety_notice']
    assert 'formula_explanation' in data


def test_onboarding_body_metrics_assess_and_persist():
    client = app.test_client()

    # 1. Pre-signup onboarding assessment accepts bodyMetrics and returns metabolic_preview
    assess = client.post('/api/onboarding/assess', json={
        'ageBracket': '18-29',
        'activityLevel': 'moderate',
        'baseline': {'sleep': 7.5, 'heartRate': 64, 'steps': 8500, 'fatigue': 4},
        'bodyMetrics': {'weightKg': 68.0, 'heightCm': 172.0, 'sex': 'female', 'ageYears': 26, 'calorieGoalMode': 'mild_deficit'},
    })
    assert assess.status_code == 200
    assess_data = assess.get_json()
    assert assess_data['calibrated_baseline']['bodyMetrics']['weightKg'] == 68.0
    assert assess_data['metabolic_preview']['bmr']['bmr'] == 1464  # 10*68 + 6.25*172 - 5*26 - 161

    # 2. Newly registered member starts with onboarded=False and saves bodyMetrics via /api/onboarding
    _, reg = register(client)
    assert reg['user']['onboarded'] is False
    headers = {'Authorization': f"Bearer {reg['token']}"}
    onb = client.post('/api/onboarding', headers=headers, json={
        'ageBracket': '18-29',
        'activityLevel': 'moderate',
        'baseline': {'sleep': 7.5, 'heartRate': 64, 'steps': 8500, 'fatigue': 4},
        'bodyMetrics': {'weightKg': 68.0, 'heightCm': 172.0, 'sex': 'female', 'ageYears': 26, 'calorieGoalMode': 'mild_deficit'},
    })
    assert onb.status_code == 200
    u = onb.get_json()['user']
    assert u['onboarded'] is True
    assert u['bodyMetrics']['weightKg'] == 68.0
    assert u['bodyMetrics']['heightCm'] == 172.0
    assert u['bodyMetrics']['sex'] == 'female'
    assert u['bodyMetrics']['ageYears'] == 26
    assert u['bodyMetrics']['calorieGoalMode'] == 'mild_deficit'


def test_web_only_admin_and_business_login_restrictions():
    client = app.test_client()

    # Member can register and log in on both web and mobile
    member_email, _ = register(client, role='registered')
    mobile_member = client.post(
        '/api/login',
        headers={'X-App-Platform': 'mobile'},
        json={'email': member_email, 'password': 'test-password', 'profile': 'member'},
    )
    assert mobile_member.status_code == 200

    # Business cannot register or log in from mobile app
    mobile_biz_reg = client.post(
        '/api/register',
        headers={'X-App-Platform': 'mobile'},
        json={
            'email': f'{uuid.uuid4()}@example.test',
            'password': 'test-password',
            'name': 'Mobile Biz',
            'role': 'business',
            'consent': True,
        },
    )
    assert mobile_biz_reg.status_code == 403

    biz_email, _ = register(client, role='business')
    assert client.post(
        '/api/login',
        headers={'X-App-Platform': 'web'},
        json={'email': biz_email, 'password': 'test-password', 'profile': 'business'},
    ).status_code == 200
    assert client.post(
        '/api/login',
        headers={'X-App-Platform': 'mobile'},
        json={'email': biz_email, 'password': 'test-password', 'profile': 'business'},
    ).status_code == 403

    # Admin can log in via /api/admin/login on web only, while /api/login still blocks admin
    admin_email, admin_reg = register(client)
    db = SessionLocal()
    try:
        u = db.query(User).filter_by(user_id=admin_reg['user']['user_id']).one()
        u.role = 'admin'
        db.commit()
    finally:
        db.close()

    assert client.post('/api/login', json={'email': admin_email, 'password': 'test-password'}).status_code == 401
    assert client.post(
        '/api/admin/login',
        headers={'X-App-Platform': 'mobile'},
        json={'email': admin_email, 'password': 'test-password'},
    ).status_code == 403
    web_admin = client.post(
        '/api/admin/login',
        headers={'X-App-Platform': 'web'},
        json={'email': admin_email, 'password': 'test-password'},
    )
    assert web_admin.status_code == 200
    assert web_admin.get_json()['user']['role'] == 'admin'

    # APK download endpoint responds cleanly (200 if compiled APK exists, 404 otherwise)
    apk_res = client.get('/api/download/apk')
    assert apk_res.status_code in (200, 404)
    apk_res.close()

    # CORS preflight allows X-App-Platform header
    preflight = client.options(
        '/api/feedback/public',
        headers={
            'Origin': 'http://localhost:5173',
            'Access-Control-Request-Method': 'GET',
            'Access-Control-Request-Headers': 'x-app-platform',
        },
    )
    assert preflight.status_code == 200
    assert 'x-app-platform' in (preflight.headers.get('Access-Control-Allow-Headers') or '').lower()


def test_audit_logs_fairlearn_and_business_product_edit():
    client = app.test_client()

    # 1. Create admin + two member cohorts across different age brackets
    admin_email, admin_reg = register(client)
    db = SessionLocal()
    try:
        u = db.query(User).filter_by(user_id=admin_reg['user']['user_id']).one()
        u.role = 'admin'
        db.commit()
    finally:
        db.close()

    # Trigger auth_event logs (admin login + failed login)
    assert client.post('/api/admin/login', json={'email': admin_email, 'password': 'wrong'}).status_code == 401
    admin_login = client.post('/api/admin/login', headers={'X-App-Platform': 'web'}, json={'email': admin_email, 'password': 'test-password'})
    assert admin_login.status_code == 200
    admin_headers = {'Authorization': f"Bearer {admin_login.get_json()['token']}"}

    for idx, bracket in enumerate(('18-29', '45-59')):
        _, m_reg = register(client)
        m_headers = {'Authorization': f"Bearer {m_reg['token']}"}
        assert client.post('/api/onboarding', headers=m_headers, json={
            'ageBracket': bracket,
            'activityLevel': 'moderate',
            'baseline': {'sleep': 7.0, 'heartRate': 68, 'steps': 7500, 'fatigue': 4},
            'bodyMetrics': {'weightKg': 70.0, 'heightCm': 172.0, 'sex': 'male', 'ageYears': 26 + idx * 22, 'calorieGoalMode': 'maintain'},
        }).status_code == 200
        for d in range(5):
            payload = {'date': f'2026-12-0{d + 1}', 'sleep': 7.5 if d % 2 == 0 else 5.0, 'heartRate': 64 if d % 2 == 0 else 82, 'fatigue': 3 if d % 2 == 0 else 8}
            if d > 0:
                payload['steps'] = 8500 if d % 2 == 0 else 2500
            # d == 0 omits steps to trigger median imputation + WARN audit row
            res = client.post('/api/log-metrics', headers=m_headers, json=payload)
            assert res.status_code == 200

    # 2. Verify real Fairlearn audit executes cleanly (not 503) and stores integer FK + history
    audit_res = client.get('/api/admin/fairness-audit?dimension=age_bracket', headers=admin_headers)
    assert audit_res.status_code == 200
    audit_body = audit_res.get_json()
    assert audit_body['sampleSize'] >= 10
    assert audit_body['parityStatus'] in ('PASS', 'REVIEW_NEEDED')
    assert '18-29' in audit_body['subgroupMetrics'] and '45-59' in audit_body['subgroupMetrics']
    assert 'active_recovery' in audit_body['subgroupMetrics']['18-29']

    hist_res = client.get('/api/admin/fairness-audit/history', headers=admin_headers)
    assert hist_res.status_code == 200
    assert any(item['auditId'] == audit_body['auditId'] for item in hist_res.get_json()['audits'])

    # 3. Verify SystemAuditLog contains auth_event, inference, imputation, and admin_action with resolved labels
    for ev in ('auth_event', 'inference', 'imputation', 'admin_action'):
        logs_res = client.get(f'/api/admin/logs?event={ev}', headers=admin_headers)
        assert logs_res.status_code == 200
        rows = logs_res.get_json()['logs']
        assert len(rows) >= 1, f'Expected audit rows for event={ev}'
        assert all(isinstance(r.get('actorLabel'), str) for r in rows)

    # 4. Verify Business PUT /api/business/products/<id> and GET /api/business/overview
    _, biz_reg = register(client, role='business')
    biz_headers = {'Authorization': f"Bearer {biz_reg['token']}"}
    created_prod = client.post('/api/business/products', headers=biz_headers, json={
        'type': 'partner_perk', 'title': 'Trial Pass', 'description': '1-day studio pass',
        'price': 0, 'redeemCode': 'TRIAL1', 'locations': 'Orchard',
    })
    assert created_prod.status_code == 201
    prod_id = created_prod.get_json()['item']['id']

    updated_prod = client.put(f'/api/business/products/{prod_id}', headers=biz_headers, json={
        'type': 'partner_program', 'title': 'Updated 7-Day Pass', 'description': '7-day studio access',
        'price': 19.5, 'redeemCode': 'PASS7', 'validUntil': '2027-03-01', 'locations': 'Marina Bay',
    })
    assert updated_prod.status_code == 200
    assert updated_prod.get_json()['item']['title'] == 'Updated 7-Day Pass'
    assert updated_prod.get_json()['item']['price'] == 19.5
    assert updated_prod.get_json()['item']['content']['redeemCode'] == 'PASS7'

    overview = client.get('/api/business/overview', headers=biz_headers)
    assert overview.status_code == 200
    assert overview.get_json()['counts']['products'] == 1














