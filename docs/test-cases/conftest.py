"""Shared pytest configuration and fixtures for CSIT-26-S4-03 TDD Test Cases."""
import os
import sys
import uuid
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / 'backend'
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Always isolate pytest on in-memory SQLite even when VS Code/shell pre-loads .env DATABASE_URL
os.environ['DATABASE_URL'] = os.environ.get('TEST_DATABASE_URL', 'sqlite:///:memory:')
os.environ['JWT_SECRET_KEY'] = 'test-only-secret-key-at-least-32-bytes'
os.environ['DEV_SIMULATED_RESET'] = '0'

import pytest

from app import app
from controls.auth_control import create_access_token, hash_password
from entities.database import SessionLocal, init_db
from entities.models import Product, SubscriptionPlan, User


SEED_PRODUCTS = [
    dict(product_code='meal_vegetarian_starter', product_type='meal_plan',
         title='Vegetarian Starter Meal Plan',
         description='7-day vegetarian meal plan with simple recipes and grocery lists.',
         content_json={'duration_days': 7, 'diet': 'vegetarian'},
         price_cents=490, currency='SGD', is_active=True, premium_only=False),
    dict(product_code='workout_yoga_recovery', product_type='workout_plan',
         title='Yoga for Recovery & Mobility',
         description='4-week gentle yoga program focused on recovery and mobility.',
         content_json={'duration_weeks': 4, 'activity': 'yoga'},
         price_cents=390, currency='SGD', is_active=True, premium_only=False),
    dict(product_code='article_sleep_science', product_type='article',
         title='The Science of Sleep Hygiene',
         description='Expert-reviewed article on circadian rhythms and practical habits.',
         content_json={'category': 'sleep_science', 'reading_time_minutes': 8},
         price_cents=99, currency='SGD', is_active=True, premium_only=True),
    dict(product_code='subscription_premium_monthly', product_type='subscription',
         title='Healthy360 Plus (Monthly)',
         description='Monthly premium subscription.',
         content_json={'billing_period': 'monthly', 'renews_automatically': False},
         price_cents=990, currency='SGD', is_active=True, premium_only=True),
    dict(product_code='subscription_premium_annual', product_type='subscription',
         title='Healthy360 Plus (Annual)',
         description='Annual premium subscription.',
         content_json={'billing_period': 'annual', 'renews_automatically': False},
         price_cents=9500, currency='SGD', is_active=True, premium_only=True),
]


@pytest.fixture(scope='session', autouse=True)
def seed_test_database():
    """Initialize SQLite in-memory database and baseline catalog products."""
    init_db()
    db = SessionLocal()
    try:
        for data in SEED_PRODUCTS:
            if not db.query(Product).filter_by(product_code=data['product_code']).first():
                db.add(Product(**data))
        if not db.query(SubscriptionPlan).filter_by(tier_code='free').first():
            db.add(SubscriptionPlan(
                tier_code='free', plan_name='Healthy360 Core', price_monthly=0.00,
                currency='SGD', benefits_json=['Daily Recommendations', 'Basic SHAP Factors']
            ))
        if not db.query(SubscriptionPlan).filter_by(tier_code='premium').first():
            db.add(SubscriptionPlan(
                tier_code='premium', plan_name='Healthy360 Plus', price_monthly=9.90,
                currency='SGD', benefits_json=['Personalized Workout & Meal Plans', 'What-If Explorer']
            ))
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture()
def client():
    """Return a Flask test client backed by the isolated SQLite test database."""
    return app.test_client()


def register_account(client, role='registered', name='Test User'):
    """Register a unique member or business account and return (email, response_json, headers)."""
    email = f'{uuid.uuid4().hex[:10]}@example.test'
    resp = client.post('/api/register', json={
        'email': email,
        'password': 'test-password',
        'name': name,
        'role': role,
        'consent': True,
    })
    assert resp.status_code == 201, resp.get_json()
    payload = resp.get_json()
    headers = {'Authorization': f"Bearer {payload['token']}"}
    return email, payload, headers


def onboard_member(client, headers, age_bracket='30-44', activity_level='moderate'):
    """Complete mandatory member onboarding with physiology and baseline metrics."""
    resp = client.post('/api/onboarding', headers=headers, json={
        'ageBracket': age_bracket,
        'activityLevel': activity_level,
        'baseline': {'sleep': 7.5, 'heartRate': 65, 'steps': 8500, 'fatigue': 3},
        'bodyMetrics': {'weightKg': 70.0, 'heightCm': 175.0, 'sex': 'male', 'ageYears': 32, 'calorieGoalMode': 'maintain'},
    })
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def promote_to_premium(client, headers, cycle='monthly'):
    """Subscribe a member to Healthy360 Plus and return updated response JSON."""
    resp = client.post('/api/subscription', headers=headers, json={'action': 'start', 'billing_cycle': cycle})
    assert resp.status_code == 200, resp.get_json()
    return resp.get_json()


def create_admin_account():
    """Insert an active admin user directly in DB and return (user_id, email, headers)."""
    email = f'admin_{uuid.uuid4().hex[:8]}@example.test'
    db = SessionLocal()
    try:
        admin = User(
            email=email,
            password_hash=hash_password('admin-password'),
            name='System Admin',
            role='admin',
            onboarded=True,
            is_active=True,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        token = create_access_token(admin.user_id, admin.session_version)
        return admin.user_id, email, {'Authorization': f'Bearer {token}'}
    finally:
        db.close()
