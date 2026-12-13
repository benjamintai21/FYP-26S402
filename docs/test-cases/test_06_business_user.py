"""TDD Test Cases for Business User Portal, Offerings, Events, Posts, Challenges, Storefront, and K-Anonymity Analytics."""
from datetime import date, datetime, timedelta

from controls.marketplace_business_control import business_payload, validate_business_item
from conftest import register_account
from entities.models import BusinessService


def test_tc_bus_001_view_and_update_extended_business_profile(client):
    """TC-BUS-001 (US-BUS-04, US-BUS-05): Business user views and updates organization name, category, location, contact, and description."""
    _, _, biz_headers = register_account(client, role='business', name='Initial Studio')
    put = client.put('/api/profile', headers=biz_headers, json={
        'businessName': 'HarbourFit Wellness',
        'businessCategory': 'Functional Fitness & Recovery',
        'businessLocation': 'Singapore CBD',
        'businessContact': 'hello@harbourfit.sg',
        'businessDescription': 'Small-group mobility and conditioning studio.',
    })
    assert put.status_code == 200
    user = put.get_json()['user']
    assert user['businessName'] == 'HarbourFit Wellness'
    assert user['businessCategory'] == 'Functional Fitness & Recovery'

    got = client.get('/api/profile', headers=biz_headers)
    assert got.status_code == 200
    assert got.get_json()['user']['businessLocation'] == 'Singapore CBD'


def test_tc_bus_002_validate_and_payload_helpers_for_business_items():
    """TC-BUS-002: Unit test validate_business_item and business_payload for services, events, and posts."""
    parsed = validate_business_item('services', {
        'title': 'Strength Class', 'category': 'group_class',
        'description': '45-min circuit', 'price': 32.5, 'schedule': 'Tue 7pm',
    })
    assert parsed['title'] == 'Strength Class'
    svc = BusinessService(service_id=10, business_user_id=1, is_active=True, **parsed)
    payload = business_payload('services', svc)
    assert payload['id'] == 10 and payload['price'] == 32.5


def test_tc_bus_003_publish_view_edit_and_delete_service(client):
    """TC-BUS-003 (US-BUS-06, US-BUS-07, US-BUS-08, US-BUS-09): Business user publishes, views, edits, and deletes a fitness service."""
    _, _, biz_headers = register_account(client, role='business', name='Service Hub')
    created = client.post('/api/business/services', headers=biz_headers, json={
        'title': 'Mobility Coaching', 'category': 'personal_training',
        'description': 'Guided mobility assessment', 'price': 65.0, 'schedule': 'Mon 6pm',
    })
    assert created.status_code == 201
    svc_id = created.get_json()['item']['id']

    listed = client.get('/api/business/services', headers=biz_headers)
    assert any(s['id'] == svc_id for s in listed.get_json()['items'])

    updated = client.put(f'/api/business/services/{svc_id}', headers=biz_headers, json={
        'title': 'Mobility Coaching Pro', 'category': 'personal_training',
        'description': 'Updated 60-min mobility session', 'price': 70.0, 'schedule': 'Mon/Wed 6pm',
    })
    assert updated.status_code == 200
    assert updated.get_json()['item']['price'] == 70.0

    deleted = client.delete(f'/api/business/services/{svc_id}', headers=biz_headers)
    assert deleted.status_code == 200
    assert all(s['id'] != svc_id for s in client.get('/api/business/services', headers=biz_headers).get_json()['items'])


def test_tc_bus_004_create_list_update_cancel_event_and_view_registrations(client):
    """TC-BUS-004 (US-BUS-10, US-BUS-11, US-BUS-12, US-BUS-13): Business user creates, lists, updates, inspects attendees, and cancels an event."""
    _, _, biz_headers = register_account(client, role='business', name='Event Host')
    when = (datetime.now() + timedelta(days=5)).replace(second=0, microsecond=0).isoformat(timespec='minutes')
    evt = client.post('/api/business/events', headers=biz_headers, json={
        'title': 'Community 5K', 'description': 'All-pace walk/run',
        'dateTime': when, 'venue': 'Marina Barrage', 'capacity': 30,
    })
    assert evt.status_code == 201
    evt_id = evt.get_json()['item']['id']

    _, _, m_headers = register_account(client, name='Attendee One')
    client.post(f'/api/marketplace/events/{evt_id}/reserve', headers=m_headers)

    regs = client.get(f'/api/business/events/{evt_id}/registrations', headers=biz_headers)
    assert regs.status_code == 200 and regs.get_json()['count'] == 1

    upd = client.put(f'/api/business/events/{evt_id}', headers=biz_headers, json={
        'title': 'Community 5K', 'description': 'Venue moved to Gate A',
        'dateTime': when, 'venue': 'Marina Barrage Gate A', 'capacity': 30,
    })
    assert upd.status_code == 200

    cancel = client.delete(f'/api/business/events/{evt_id}', headers=biz_headers)
    assert cancel.status_code == 200
    notices = client.get('/api/event-notifications', headers=m_headers).get_json()['notifications']
    assert any('Event cancelled' in n['message'] for n in notices)


def test_tc_bus_005_create_view_edit_and_delete_post(client):
    """TC-BUS-005 (US-BUS-14, US-BUS-15, US-BUS-16, US-BUS-17): Business user creates, views, edits, and deletes community posts."""
    _, _, biz_headers = register_account(client, role='business', name='Post Org')
    created = client.post('/api/business/posts', headers=biz_headers, json={
        'title': 'Hydration Reminder', 'body': 'Drink water steadily throughout the day.', 'type': 'tip',
    })
    assert created.status_code == 201
    post_id = created.get_json()['item']['id']

    assert any(p['id'] == post_id for p in client.get('/api/business/posts', headers=biz_headers).get_json()['items'])

    edited = client.put(f'/api/business/posts/{post_id}', headers=biz_headers, json={
        'title': 'Hydration Reminder v2', 'body': 'Steady hydration supports recovery.', 'type': 'tip',
    })
    assert edited.status_code == 200 and edited.get_json()['item']['title'] == 'Hydration Reminder v2'

    deleted = client.delete(f'/api/business/posts/{post_id}', headers=biz_headers)
    assert deleted.status_code == 200


def test_tc_bus_006_create_challenge_and_view_standings(client):
    """TC-BUS-006 (US-BUS-18, US-BUS-19): Business user creates a multi-metric challenge and views standings."""
    _, _, biz_headers = register_account(client, role='business', name='Challenge Studio')
    created = client.post('/api/business/challenges', headers=biz_headers, json={
        'title': '10-Workout Month', 'metric': 'workouts', 'target': 10,
        'startDate': date.today().isoformat(), 'endDate': (date.today() + timedelta(days=14)).isoformat(),
    })
    assert created.status_code == 201
    ch_id = created.get_json()['challenge']['id']

    listed = client.get('/api/business/challenges', headers=biz_headers)
    assert any(c['id'] == ch_id for c in listed.get_json()['challenges'])

    lb = client.get(f'/api/challenges/{ch_id}/leaderboard')
    assert lb.status_code == 200 and 'standings' in lb.get_json()


def test_tc_bus_007_cohort_k_anonymity_suppression_below_five(client):
    """TC-BUS-007 (US-BUS-20): Cohort analytics suppress metrics when opted-in contributors < 5."""
    _, _, biz_headers = register_account(client, role='business', name='Small Cohort Org')
    cohort = client.post('/api/business/cohort', headers=biz_headers).get_json()['cohort']

    for _ in range(4):
        _, _, m_headers = register_account(client)
        client.post(f"/api/cohorts/{cohort['id']}/participation", headers=m_headers, json={'consent': True})
        client.post('/api/log-metrics', headers=m_headers, json={
            'date': date.today().isoformat(), 'sleep': 7.2, 'heartRate': 66, 'steps': 7500, 'fatigue': 4
        })

    analytics = client.get('/api/business/analytics', headers=biz_headers)
    assert analytics.status_code == 200
    assert analytics.get_json()['metrics']['steps'] is None
    assert analytics.get_json()['metrics']['sleep'] is None


def test_tc_bus_008_cohort_analytics_aggregates_five_or_more_opted_in(client):
    """TC-BUS-008 (US-BUS-20): Cohort analytics publish aggregate trends once >= 5 non-simulated contributors opt in."""
    _, _, biz_headers = register_account(client, role='business', name='Valid Cohort Org')
    cohort = client.post('/api/business/cohort', headers=biz_headers).get_json()['cohort']

    for idx in range(5):
        _, _, m_headers = register_account(client)
        client.post(f"/api/cohorts/{cohort['id']}/participation", headers=m_headers, json={'consent': True})
        client.post('/api/log-metrics', headers=m_headers, json={
            'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 65, 'steps': 8000 + idx * 100, 'fatigue': 3
        })

    analytics = client.get('/api/business/analytics', headers=biz_headers)
    assert analytics.status_code == 200
    body = analytics.get_json()
    assert body['metrics']['steps']['contributors'] == 5
    assert body['metrics']['sleep']['contributors'] == 5
    assert len(body['stepsTrend']) >= 1


def test_tc_bus_009_export_cohort_analytics_csv_and_pdf(client):
    """TC-BUS-009 (US-BUS-20): Business user exports cohort analytics in CSV and PDF formats with non-clinical notice."""
    _, _, biz_headers = register_account(client, role='business', name='Export Org')
    cohort = client.post('/api/business/cohort', headers=biz_headers).get_json()['cohort']
    for _ in range(5):
        _, _, m_headers = register_account(client)
        client.post(f"/api/cohorts/{cohort['id']}/participation", headers=m_headers, json={'consent': True})
        client.post('/api/log-metrics', headers=m_headers, json={
            'date': date.today().isoformat(), 'sleep': 7.5, 'heartRate': 64, 'steps': 9000, 'fatigue': 3
        })

    csv_resp = client.get('/api/business/analytics/export/csv', headers=biz_headers)
    assert csv_resp.status_code == 200
    assert 'text/csv' in csv_resp.content_type
    assert 'Average Steps' in csv_resp.get_data(as_text=True)

    pdf_resp = client.get('/api/business/analytics/export/pdf', headers=biz_headers)
    assert pdf_resp.status_code == 200
    assert 'application/pdf' in pdf_resp.content_type
    assert pdf_resp.data[:4] == b'%PDF'


def test_tc_bus_010_publish_and_delete_partner_storefront_products(client):
    """TC-BUS-010: Business partner publishes sponsored perks/programs to Rewards storefront and removes them."""
    _, _, biz_headers = register_account(client, role='business', name='Partner Brand')
    created = client.post('/api/business/products', headers=biz_headers, json={
        'type': 'partner_perk',
        'title': '20% Off Electrolyte Pack',
        'description': 'Hydration voucher for active members',
        'price': 5.0,
        'redeemCode': 'HYDRATE20',
    })
    assert created.status_code == 201
    prod_id = created.get_json()['item']['id']

    listed = client.get('/api/business/products', headers=biz_headers)
    assert any(p['id'] == prod_id for p in listed.get_json()['items'])

    deleted = client.delete(f'/api/business/products/{prod_id}', headers=biz_headers)
    assert deleted.status_code == 200


def test_tc_bus_011_submit_educational_article_for_review(client):
    """TC-BUS-011: Business user submits an educational article for admin moderation (starts in pending status)."""
    _, _, biz_headers = register_account(client, role='business', name='Wellness Coach')
    resp = client.post('/api/articles/submit', headers=biz_headers, json={
        'title': 'Zone 2 Endurance Guide',
        'category': 'cardio_training',
        'summary': 'Building an aerobic base safely.',
        'content': 'Keep effort conversational during aerobic base days.',
        'authorName': 'Coach Rachel',
        'authorCredentials': 'Certified Strength Coach',
        'references': ['ACSM Guidelines'],
    })
    assert resp.status_code == 201
    assert resp.get_json()['article']['status'] == 'pending'


def test_tc_bus_012_business_overview_and_product_update(client):
    """TC-BUS-012: Business portal overview KPI counts and PUT /api/business/products/<id> item editing."""
    _, _, biz_headers = register_account(client, role='business', name='Overview Partner')
    created = client.post('/api/business/products', headers=biz_headers, json={
        'type': 'partner_perk',
        'title': 'Starter Foam Roller Perk',
        'description': 'Original perk description',
        'price': 10.0,
        'redeemCode': 'FOAM10',
    })
    assert created.status_code == 201
    prod_id = created.get_json()['item']['id']

    updated = client.put(f'/api/business/products/{prod_id}', headers=biz_headers, json={
        'type': 'partner_program',
        'title': 'Pro Mobility & Recovery Pack',
        'description': 'Updated 4-session guided mobility program.',
        'price': 29.5,
        'redeemCode': 'MOBILITY29',
    })
    assert updated.status_code == 200
    item = updated.get_json()['item']
    assert item['title'] == 'Pro Mobility & Recovery Pack'
    assert item['type'] == 'partner_program'
    assert item['price'] == 29.5

    overview = client.get('/api/business/overview', headers=biz_headers)
    assert overview.status_code == 200
    counts = overview.get_json()['counts']
    assert counts['products'] >= 1
    for key in ('services', 'events', 'posts', 'products', 'challenges', 'cohortMembers'):
        assert key in counts
