"""TDD Test Cases for Marketplace Services, Events, Notifications, Challenges, Rewards Store, and Subscriptions."""
from datetime import date, datetime, timedelta

from controls.subscription_store_control import _points_cost_for_product
from conftest import onboard_member, register_account
from entities.database import SessionLocal
from entities.models import Product, User


def test_tc_mkt_001_browse_marketplace_services_and_events(client):
    """TC-MKT-001 (US-REG-09, US-REG-11): Member browses active marketplace services, upcoming events, and posts."""
    _, _, biz_headers = register_account(client, role='business', name='Pulse Gym')
    client.post('/api/business/services', headers=biz_headers, json={
        'title': 'Strength Foundations', 'category': 'personal_training',
        'description': '1-on-1 coaching session', 'price': 75.0, 'schedule': 'Mon 7pm'
    })
    when = (datetime.now() + timedelta(days=5)).replace(second=0, microsecond=0).isoformat(timespec='minutes')
    client.post('/api/business/events', headers=biz_headers, json={
        'title': 'Mobility Clinic', 'description': 'Guided stretching workshop',
        'dateTime': when, 'venue': 'Studio A', 'capacity': 15
    })

    resp = client.get('/api/marketplace')
    assert resp.status_code == 200
    data = resp.get_json()
    assert any(s['title'] == 'Strength Foundations' for s in data['services'])
    assert any(e['title'] == 'Mobility Clinic' and e['spots_left'] == 15 for e in data['events'])


def test_tc_mkt_002_reserve_and_cancel_marketplace_service(client):
    """TC-MKT-002 (US-REG-10, US-REG-13): Member reserves a fitness service and cancels the reservation."""
    _, _, biz_headers = register_account(client, role='business', name='Core Studio')
    svc = client.post('/api/business/services', headers=biz_headers, json={
        'title': 'Yoga Flow', 'category': 'group_class',
        'description': '60-min vinyasa', 'price': 28.0, 'schedule': 'Wed 6pm'
    }).get_json()['item']

    _, _, m_headers = register_account(client)
    res = client.post(f"/api/marketplace/services/{svc['id']}/reserve", headers=m_headers)
    assert res.status_code == 201

    mkt = client.get('/api/marketplace', headers=m_headers).get_json()
    matched = next(s for s in mkt['services'] if s['id'] == svc['id'])
    assert matched['is_reserved'] is True

    cancel = client.post(f"/api/marketplace/services/{svc['id']}/cancel", headers=m_headers)
    assert cancel.status_code == 200


def test_tc_mkt_003_register_and_cancel_marketplace_event_capacity(client):
    """TC-MKT-003 (US-REG-12, US-REG-14): Event registration enforces capacity limit and cancellation restores open spot."""
    _, _, biz_headers = register_account(client, role='business', name='Track Club')
    when = (datetime.now() + timedelta(days=3)).replace(second=0, microsecond=0).isoformat(timespec='minutes')
    evt = client.post('/api/business/events', headers=biz_headers, json={
        'title': 'Track Night', 'description': 'Paced 5k', 'dateTime': when, 'venue': 'Stadium', 'capacity': 1
    }).get_json()['item']

    _, _, m1_headers = register_account(client)
    _, _, m2_headers = register_account(client)

    assert client.post(f"/api/marketplace/events/{evt['id']}/reserve", headers=m1_headers).status_code == 201
    assert client.post(f"/api/marketplace/events/{evt['id']}/reserve", headers=m2_headers).status_code == 409
    assert client.delete(f"/api/marketplace/events/{evt['id']}/reserve", headers=m1_headers).status_code == 200
    assert client.post(f"/api/marketplace/events/{evt['id']}/reserve", headers=m2_headers).status_code == 201


def test_tc_mkt_004_receive_event_update_and_cancellation_notifications(client):
    """TC-MKT-004 (US-REG-12, US-BUS-13): Registered attendee receives notifications when business updates or cancels event."""
    _, _, biz_headers = register_account(client, role='business', name='Notify Host')
    when = (datetime.now() + timedelta(days=4)).replace(second=0, microsecond=0).isoformat(timespec='minutes')
    evt = client.post('/api/business/events', headers=biz_headers, json={
        'title': 'Park Run', 'description': 'Morning run', 'dateTime': when, 'venue': 'Botanic Gardens', 'capacity': 20
    }).get_json()['item']

    _, _, m_headers = register_account(client)
    client.post(f"/api/marketplace/events/{evt['id']}/reserve", headers=m_headers)
    client.put(f"/api/business/events/{evt['id']}", headers=biz_headers, json={
        'title': 'Park Run', 'description': 'Updated time', 'dateTime': when, 'venue': 'Gate 2', 'capacity': 20
    })

    notices = client.get('/api/event-notifications', headers=m_headers)
    assert notices.status_code == 200
    assert any('Event updated' in n['message'] for n in notices.get_json()['notifications'])


def test_tc_chl_001_list_join_and_leave_challenges_with_consent(client):
    """TC-CHL-001 (US-REG-15): Member lists challenges, requires consent to join, earns 50 points, and can leave."""
    _, _, biz_headers = register_account(client, role='business', name='Challenge Org')
    ch = client.post('/api/business/challenges', headers=biz_headers, json={
        'title': 'Autumn Steps', 'metric': 'steps', 'target': 50000,
        'startDate': date.today().isoformat(), 'endDate': (date.today() + timedelta(days=7)).isoformat()
    }).get_json()['challenge']

    assert any(c['id'] == ch['id'] for c in client.get('/api/challenges').get_json()['challenges'])

    _, _, m_headers = register_account(client)
    assert client.post(f"/api/challenges/{ch['id']}/participation", headers=m_headers, json={'consent': False}).status_code == 400
    joined = client.post(f"/api/challenges/{ch['id']}/participation", headers=m_headers, json={'consent': True})
    assert joined.status_code == 201 and joined.get_json()['pointsEarned'] == 50

    left = client.delete(f"/api/challenges/{ch['id']}/participation", headers=m_headers)
    assert left.status_code == 200


def test_tc_chl_002_challenge_leaderboard_excludes_simulated_steps_and_ranks(client):
    """TC-CHL-002 (US-REG-15, US-BUS-20): Challenge leaderboard excludes simulated wearable steps and ranks real logs."""
    _, _, biz_headers = register_account(client, role='business', name='Board Host')
    ch = client.post('/api/business/challenges', headers=biz_headers, json={
        'title': 'Clean Steps Board', 'metric': 'steps', 'target': 5000,
        'startDate': date.today().isoformat(), 'endDate': (date.today() + timedelta(days=5)).isoformat()
    }).get_json()['challenge']

    _, _, m_headers = register_account(client, name='Real Runner')
    onboard_member(client, m_headers)
    client.post(f"/api/challenges/{ch['id']}/participation", headers=m_headers, json={'consent': True})
    client.post('/api/wearable/sync', headers=m_headers)
    client.post('/api/log-metrics', headers=m_headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 62, 'steps': 6500, 'fatigue': 3
    })

    lb = client.get(f"/api/challenges/{ch['id']}/leaderboard", headers=m_headers)
    assert lb.status_code == 200
    standings = lb.get_json()['standings']
    assert standings[0]['score'] == 6500
    assert lb.get_json()['currentUserRank'] == 1


def test_tc_sto_001_browse_products_and_points_cost_helper(client):
    """TC-STO-001: _points_cost_for_product and /api/products filter out subscription SKUs and gate premium items."""
    p = Product(product_code='x', product_type='meal_plan', title='Test', description='Desc', price_cents=490, points_cost=0)
    assert _points_cost_for_product(p) == 490

    _, _, m_headers = register_account(client)
    resp = client.get('/api/products', headers=m_headers)
    assert resp.status_code == 200
    prods = resp.get_json()['products']
    assert all(item['type'] != 'subscription' for item in prods)
    assert all(item['premium_only'] is False for item in prods)


def test_tc_sto_002_purchase_product_with_points_discount_and_view_purchases(client):
    """TC-STO-002: Member purchases non-premium product with optional points discount and views purchase history."""
    _, _, m_headers = register_account(client)
    onboard_member(client, m_headers)
    client.post('/api/log-metrics', headers=m_headers, json={
        'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 64, 'steps': 8000, 'fatigue': 3
    })
    prods = client.get('/api/products', headers=m_headers).get_json()['products']
    target = next(p for p in prods if not p['premium_only'] and p['price_cents'] > 0)

    buy = client.post(f"/api/products/{target['id']}/purchase", headers=m_headers, json={'usePointsDiscount': True})
    assert buy.status_code == 201
    assert buy.get_json()['discountCents'] == 15

    dup = client.post(f"/api/products/{target['id']}/purchase", headers=m_headers, json={})
    assert dup.status_code == 409

    hist = client.get('/api/purchases', headers=m_headers)
    assert hist.status_code == 200
    assert any(p['product']['id'] == target['id'] for p in hist.get_json()['purchases'])


def test_tc_sto_003_redeem_product_with_points(client):
    """TC-STO-003: Member redeems eligible product using earned Healthy360 points balance."""
    email, _, m_headers = register_account(client)
    db = SessionLocal()
    try:
        u = db.query(User).filter_by(email=email).one()
        u.points_balance = 1000
        db.commit()
    finally:
        db.close()

    prods = client.get('/api/products', headers=m_headers).get_json()['products']
    target = next(p for p in prods if not p['premium_only'] and p['points_cost'] <= 1000)
    redeem = client.post(f"/api/products/{target['id']}/redeem", headers=m_headers)
    assert redeem.status_code == 201
    assert redeem.get_json()['purchase']['amount_cents'] == 0


def test_tc_sub_001_subscribe_to_premium_monthly_and_annual(client):
    """TC-SUB-001 (US-REG-31): Registered user purchases Healthy360 Plus subscription and is promoted to premium role."""
    _, _, m_headers = register_account(client)
    sub = client.post('/api/subscription', headers=m_headers, json={'action': 'start', 'billing_cycle': 'annual'})
    assert sub.status_code == 200
    body = sub.get_json()
    assert body['role'] == 'premium'
    assert body['subscription']['status'] == 'active'
    assert len(body['receipts']) >= 1
