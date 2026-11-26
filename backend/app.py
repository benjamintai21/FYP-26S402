import csv
import io
import json
import logging
import hashlib
import hmac
import os
import secrets
import uuid
from functools import wraps
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from sqlalchemy import func, inspect, or_, text
from sqlalchemy.exc import IntegrityError
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

try:
    from fairlearn.metrics import demographic_parity_difference, disparate_impact_ratio
    from sklearn.metrics import accuracy_score
    FAIRLEARN_AVAILABLE = True
except ImportError:
    FAIRLEARN_AVAILABLE = False

from ml.service import InvalidMetricError, RecommendationService
from database import engine, init_db, SessionLocal
from models import User, UserProfile, DailyLog, Recommendation, UserPreference, FitnessGoal, RevokedToken, BusinessService, BusinessEvent, BusinessPost, EventRegistration, ServiceReservation, EventNotification, Feedback, SubscriptionPlan, UserSubscription, GeneratedPlan, EducationalArticle, Challenge, ChallengeEntry, Cohort, CohortMember, Consent, ActivityLog, Product, Purchase, PointTransaction, SystemAuditLog, FairnessAudit
from ml.config import SHORT_PLANS
from auth import hash_password, verify_password, create_access_token, verify_token
from metabolic import (
    resolve_user_physiology,
    compute_workout_burn,
    solve_workout_target,
    calculate_daily_metabolic_summary,
)

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}}, allow_headers=["Content-Type", "Authorization"], methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
service = RecommendationService()

DEFAULT_METRICS = {"sleep": 6.5, "heartRate": 72, "steps": 7500, "fatigue": 5}
MEMBER_ROLES = ('registered', 'premium')
PROFILE_ROLES = {'member': MEMBER_ROLES, 'business': ('business',)}


@app.errorhandler(500)
def internal_error(_error):
    return jsonify({'error': 'An internal error occurred'}), 500


def _award_points(db, user, amount, source_type, description, reference_key=None):
    """Award or deduct Healthy360 points idempotently when reference_key is provided."""
    if reference_key:
        existing = db.query(PointTransaction).filter_by(user_id=user.id, reference_key=reference_key).first()
        if existing:
            return 0
    user.points_balance = max(0, int(getattr(user, 'points_balance', 0) or 0) + int(amount))
    db.add(PointTransaction(
        user_id=user.id,
        amount=int(amount),
        source_type=source_type,
        reference_key=reference_key,
        description=description[:255],
    ))
    return int(amount)


def _points_cost_for_product(p):
    explicit = int(getattr(p, 'points_cost', 0) or 0)
    if explicit > 0:
        return explicit
    return max(50, int(p.price_cents or 0))


def user_payload(user):
    status = getattr(user, 'account_status', None) or ('active' if user.is_active else 'suspended')
    payload = {
        'user_id': user.user_id, 'email': user.email, 'name': user.name,
        'onboarded': user.onboarded, 'role': user.role, 'is_active': user.is_active,
        'account_status': status,
        'points_balance': getattr(user, 'points_balance', 0) or 0,
    }
    if user.role == 'business':
        bp = getattr(user, 'business_profile_json', None) or {}
        if not isinstance(bp, dict):
            bp = {}
        payload.update({
            'businessName': user.name,
            'businessCategory': bp.get('category', ''),
            'businessDescription': bp.get('description', ''),
            'businessLocation': bp.get('location', ''),
            'businessContact': bp.get('contact', ''),
        })
    return payload


def profile_payload(profile):
    phys = resolve_user_physiology(profile)
    return {
        'ageBracket': profile.age_bracket,
        'activityLevel': profile.activity_tier,
        'displayName': profile.display_name,
        'baseline': {
            'sleep': float(profile.target_sleep_hours), 'heartRate': profile.baseline_resting_hr,
            'steps': profile.baseline_steps, 'fatigue': profile.baseline_fatigue,
        },
        'bodyMetrics': {
            'weightKg': phys['weight_kg'],
            'heightCm': phys['height_cm'],
            'sex': phys['sex'],
            'ageYears': phys['age_years'],
            'calorieGoalMode': phys['calorie_goal_mode'],
            'usingDefaults': phys['using_defaults'],
        },
    }


def refresh_subscription_role(db, user):
    if user.role not in MEMBER_ROLES:
        return
    subscription = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).first()
    if subscription:
        eligible = subscription.status in ('active', 'cancelled') and subscription.renewal_date >= date.today()
        role = 'premium' if eligible else 'registered'
        changed = False
        if not eligible and subscription.status != 'expired':
            subscription.status = 'expired'
            changed = True
        if user.role != role:
            user.role = role
            changed = True
        if changed:
            db.commit()


def goal_payload(goal):
    return {
        'id': goal.goal_id, 'title': goal.title, 'category': goal.category,
        'target': float(goal.target_value), 'current': float(goal.current_value),
        'unit': goal.unit, 'deadline': goal.deadline.isoformat() if goal.deadline else None,
        'status': goal.status,
    }


def validate_goal(data):
    if not isinstance(data, dict):
        raise ValueError('A goal object is required')
    title, unit, category = data.get('title'), data.get('unit'), data.get('category')
    if not isinstance(title, str) or not title.strip() or len(title) > 150:
        raise ValueError('A title of at most 150 characters is required')
    if not isinstance(unit, str) or not unit.strip() or len(unit) > 30:
        raise ValueError('A unit of at most 30 characters is required')
    if category not in ('steps', 'sleep', 'cardio_minutes', 'recovery_days', 'general_fitness'):
        raise ValueError('Invalid goal category')
    try:
        target = Decimal(str(data.get('target')))
        current = Decimal(str(data.get('current', 0)))
        if not target.is_finite() or not current.is_finite() or not 0 < target <= Decimal('999999.99') or not 0 <= current <= Decimal('999999.99'):
            raise ValueError('Invalid goal values')
        if target.as_tuple().exponent < -2 or current.as_tuple().exponent < -2:
            raise ValueError('Goal values may have at most two decimal places')
    except (InvalidOperation, TypeError):
        raise ValueError('Invalid goal values')
    try:
        deadline = date.fromisoformat(data['deadline']) if data.get('deadline') else None
    except (ValueError, TypeError):
        raise ValueError('Deadline must be an ISO date')
    status = data.get('status', 'active')
    if status not in ('active', 'completed', 'archived'):
        raise ValueError('Invalid goal status')
    return dict(title=title.strip(), unit=unit.strip(), category=category, target_value=target,
                current_value=current, deadline=deadline, status=status)


def business_payload(resource, item):
    if resource == 'services':
        return {'id': item.service_id, 'title': item.title, 'category': item.category,
                'description': item.description, 'price': float(item.price),
                'schedule': item.schedule_info, 'active': item.is_active}
    if resource == 'events':
        return {'id': item.event_id, 'title': item.title, 'description': item.description,
                'dateTime': item.event_datetime.isoformat(timespec='minutes'), 'venue': item.venue,
                'capacity': item.capacity, 'status': item.status}
    return {'id': item.post_id, 'title': item.title, 'body': item.body, 'type': item.post_type,
            'expiresAt': item.expires_at.isoformat(timespec='minutes') if item.expires_at else None}


def validate_business_item(resource, data):
    if not isinstance(data, dict):
        raise ValueError('An item object is required')
    title = data.get('title')
    if not isinstance(title, str) or not title.strip() or len(title) > (180 if resource == 'posts' else 150):
        raise ValueError('A valid title is required')
    content_key = 'body' if resource == 'posts' else 'description'
    content = data.get(content_key)
    if not isinstance(content, str) or not content.strip() or len(content) > 5000:
        raise ValueError('Description must contain 1 to 5000 characters')
    if resource == 'services':
        category, schedule = data.get('category'), data.get('schedule')
        if category not in ('personal_training', 'group_class', 'gym_membership', 'wellness_program'):
            raise ValueError('Invalid service category')
        if not isinstance(schedule, str) or not schedule.strip() or len(schedule) > 255:
            raise ValueError('A valid schedule is required')
        try:
            price = Decimal(str(data.get('price')))
            if not price.is_finite() or not 0 <= price <= Decimal('999999.99') or price.as_tuple().exponent < -2:
                raise ValueError('Invalid price')
        except (InvalidOperation, TypeError):
            raise ValueError('Invalid price')
        return {'title': title.strip(), 'description': content.strip(), 'category': category,
                'schedule_info': schedule.strip(), 'price': price}
    if resource == 'events':
        venue, capacity = data.get('venue'), data.get('capacity')
        if not isinstance(venue, str) or not venue.strip() or len(venue) > 255:
            raise ValueError('A valid venue is required')
        if isinstance(capacity, bool) or not isinstance(capacity, int) or not 1 <= capacity <= 100000:
            raise ValueError('Invalid capacity')
        try:
            event_date = datetime.fromisoformat(data.get('dateTime', ''))
            if event_date.tzinfo is not None:
                raise ValueError('Time zones are not supported')
        except (TypeError, ValueError):
            raise ValueError('A valid local date and time is required')
        return {'title': title.strip(), 'description': content.strip(), 'venue': venue.strip(),
                'capacity': capacity, 'event_datetime': event_date}
    if data.get('type') not in ('tip', 'promotion', 'announcement'):
        raise ValueError('Invalid post type')
    expires = data.get('expiresAt')
    try:
        expires_at = datetime.fromisoformat(expires) if expires else None
        if expires_at and expires_at.tzinfo is not None:
            raise ValueError('Time zones are not supported')
    except (TypeError, ValueError):
        raise ValueError('Invalid expiry date')
    return {'title': title.strip(), 'body': content.strip(), 'post_type': data['type'], 'expires_at': expires_at}


DEFAULT_SUBSCRIPTION_PLANS = [
    {
        'tier_code': 'free',
        'plan_name': 'Healthy360 Core',
        'price_monthly': Decimal('0.00'),
        'currency': 'SGD',
        'benefits_json': [
            'Daily XGBoost Activity & Recovery Recommendations',
            'Basic SHAP Feature Attribution & Plain-English Rationale',
            'Daily Biometric Check-In & Wearable Sync',
            'Fitness Goal Tracking',
        ],
        'is_active': True,
    },
    {
        'tier_code': 'premium',
        'plan_name': 'Healthy360 Plus',
        'price_monthly': Decimal('9.90'),
        'currency': 'SGD',
        'benefits_json': [
            'Everything in Healthy360 Core',
            'Personalized Structured Workout & Meal Plan Generators',
            'Multi-Scenario What-If Recourse Comparisons',
            'AI-Driven Goal Adjustment Suggestions',
            'Expert-Reviewed Wellness & Recovery Library',
        ],
        'is_active': True,
    },
]

DEFAULT_PRODUCTS = [
    {
        'product_code': 'meal_vegetarian_starter',
        'product_type': 'meal_plan',
        'title': 'Vegetarian Starter Meal Plan',
        'description': '7-day vegetarian meal plan with simple recipes and grocery lists.',
        'content_json': {
            'duration_days': 7,
            'diet': 'vegetarian',
            'meals_per_day': 3,
            'includes_recipes': True,
            'includes_grocery_list': True,
            'days': [
                {'day': 1, 'breakfast': 'Rolled oats with chia seeds, banana, and almond milk', 'lunch': 'Mediterranean quinoa bowl with cucumbers, olives, and feta', 'dinner': 'Lentil stew with spinach and brown rice'},
                {'day': 2, 'breakfast': 'Greek yogurt with berries and crushed walnuts', 'lunch': 'Whole grain avocado and chickpea wrap', 'dinner': 'Tofu vegetable stir-fry with tamari and jasmine rice'},
                {'day': 3, 'breakfast': 'Spelt toast with nut butter and sliced apple', 'lunch': 'Roasted butternut squash and black bean salad', 'dinner': 'Vegetarian chili with sweet potato and kidney beans'},
                {'day': 4, 'breakfast': 'Green smoothie bowl with flaxseeds and hemp hearts', 'lunch': 'Hummus, falafel, and tabouli plate', 'dinner': 'Baked eggplant parmigiana with side salad'},
                {'day': 5, 'breakfast': 'Overnight oats with shredded coconut and mango', 'lunch': 'Warm edamame and brown rice bowl with sesame dressing', 'dinner': 'Creamy coconut chickpea curry with turmeric'},
                {'day': 6, 'breakfast': 'Warm berry porridge with pumpkin seeds', 'lunch': 'Caprese whole grain sandwich with basil pesto', 'dinner': 'Zucchini noodles with marinara and grilled tempeh'},
                {'day': 7, 'breakfast': 'Fluffy banana oat pancakes with cinnamon', 'lunch': 'Hearty minestrone soup with crusty sourdough', 'dinner': 'Stuffed bell peppers with spiced quinoa and corn'},
            ],
            'notes': 'General meal ideas only. Verify every ingredient and label against your own allergies and dietary needs; this is not nutritional or medical advice.',
        },
        'price_cents': 490,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'meal_vegan_starter',
        'product_type': 'meal_plan',
        'title': 'Vegan Starter Meal Plan',
        'description': '7-day vegan meal plan with plant-based recipes and grocery lists.',
        'content_json': {
            'duration_days': 7,
            'diet': 'vegan',
            'meals_per_day': 3,
            'includes_recipes': True,
            'includes_grocery_list': True,
            'days': [
                {'day': 1, 'breakfast': 'Tofu scramble with turmeric, spinach, and sourdough', 'lunch': 'Rainbow chopped salad with tahini goddess dressing', 'dinner': 'Black bean sweet potato enchiladas'},
                {'day': 2, 'breakfast': 'Steel cut oats with maple, pecans, and blueberries', 'lunch': 'Peanut soba noodle salad with crisp red cabbage', 'dinner': 'Red lentil dahl with brown basmati rice'},
                {'day': 3, 'breakfast': 'Chia seed pudding with fresh raspberries and cocoa nibs', 'lunch': 'Smashed chickpea "tuna" salad sandwich', 'dinner': 'Crispy baked tempeh bowl with steamed bok choy'},
                {'day': 4, 'breakfast': 'Spinach, spirulina, and frozen pineapple smoothie', 'lunch': 'Lentil shepherd’s pie slice with steamed peas', 'dinner': 'Mushroom risotto with nutritional yeast and thyme'},
                {'day': 5, 'breakfast': 'Avocado toast with hemp seeds and cherry tomatoes', 'lunch': 'Moroccan spiced chickpea stew with couscous', 'dinner': 'Cauliflower walnut bolognese over whole grain pasta'},
                {'day': 6, 'breakfast': 'Buckwheat waffles with almond butter and strawberries', 'lunch': 'Tempeh BLT wrap with chipotle tahini sauce', 'dinner': 'Thai green curry with tofu and bamboo shoots'},
                {'day': 7, 'breakfast': 'Warm spiced oatmeal with baked cinnamon pears', 'lunch': 'Quinoa black bean burrito bowl with guacamole', 'dinner': 'Golden turmeric lentil soup with warm pita'},
            ],
            'notes': 'General meal ideas only. Verify every ingredient and label against your own allergies and dietary needs; this is not nutritional or medical advice.',
        },
        'price_cents': 490,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'workout_walking_beginner',
        'product_type': 'workout_plan',
        'title': 'Walking for Wellness (Beginner)',
        'description': '4-week progressive walking program with pacing guidance.',
        'content_json': {
            'duration_weeks': 4,
            'activity': 'walking',
            'sessions_per_week': 3,
            'includes_pacing_guide': True,
            'weeks': [
                {'week': 1, 'sessions': ['Session 1: 15 min gentle brisk walk at conversational pace', 'Session 2: 20 min easy scenic walk, posture focus', 'Session 3: 20 min brisk interval (2 min fast / 2 min easy)']},
                {'week': 2, 'sessions': ['Session 1: 25 min steady brisk walk', 'Session 2: 20 min gentle recovery walk on flat terrain', 'Session 3: 25 min varied pace walk']},
                {'week': 3, 'sessions': ['Session 1: 30 min continuous brisk walk', 'Session 2: 25 min interval walk (3 min brisk / 2 min recovery)', 'Session 3: 30 min steady trail or park walk']},
                {'week': 4, 'sessions': ['Session 1: 35 min endurance walk', 'Session 2: 30 min brisk walk with incline / stairs', 'Session 3: 40 min celebratory wellness walk']},
            ],
            'notes': 'General lifestyle ideas, not a medical or exercise prescription. Choose a comfortable pace and stop if uncomfortable.',
        },
        'price_cents': 390,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'workout_yoga_recovery',
        'product_type': 'workout_plan',
        'title': 'Yoga for Recovery & Mobility',
        'description': '4-week gentle yoga program focused on recovery and mobility.',
        'content_json': {
            'duration_weeks': 4,
            'activity': 'yoga',
            'sessions_per_week': 3,
            'includes_breathing_guide': True,
            'weeks': [
                {'week': 1, 'sessions': ['Session 1: 20 min Spine & Neck Decompression (Cat/Cow, Child’s Pose)', 'Session 2: 25 min Hip Opening Gentle Flow (Pigeon, Low Lunge)', 'Session 3: 15 min Evening Restorative Supine Stretch']},
                {'week': 2, 'sessions': ['Session 1: 25 min Hamstring & Calf Release (Forward Folds, Down Dog)', 'Session 2: 30 min Thoracic Spine & Shoulder Mobility', 'Session 3: 20 min Deep Breathwork & Supported Savasana']},
                {'week': 3, 'sessions': ['Session 1: 30 min Full Body Circulation Flow (Gentle Sun Salutations)', 'Session 2: 25 min Lower Back Care & Core Stability', 'Session 3: 25 min Restorative Leg-Up-The-Wall Flow']},
                {'week': 4, 'sessions': ['Session 1: 35 min Total Body Mobility & Balance', 'Session 2: 30 min Deep Fascial Stretch & Joint Lubrication', 'Session 3: 25 min Mindful Relaxation & Breath Integration']},
            ],
            'notes': 'General lifestyle ideas, not a medical or exercise prescription. Choose a comfortable pace and stop if uncomfortable.',
        },
        'price_cents': 390,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'article_sleep_science',
        'product_type': 'article',
        'title': 'The Science of Sleep Hygiene',
        'description': 'Expert-reviewed article on circadian rhythms, sleep pressure, and practical habits for better sleep.',
        'content_json': {
            'category': 'sleep_science',
            'authorName': 'Dr. Evelyn Chua, PhD',
            'authorCredentials': 'Circadian & Sleep Neuroscientist · Clinical Sleep Researcher',
            'reading_time_minutes': 8,
            'is_premium_only': True,
            'summary': 'Keeping a regular bedtime trains your body clock and improves how refreshed you feel.',
            'sections': [
                {'heading': '1. The Two-Process Model of Sleep', 'body': 'Sleep is governed by Process C (your circadian clock set by light exposure) and Process S (sleep pressure driven by adenosine accumulation). Syncing both produces deep, restorative rest.'},
                {'heading': '2. Light Timing as an Anchor', 'body': 'Viewing 10-15 minutes of natural sunlight within an hour of waking resets the suprachiasmatic nucleus, advancing melatonin release by 14-16 hours.'},
                {'heading': '3. Temperature & Melatonin', 'body': 'Core body temperature must drop by ~1°C (2°F) to initiate sleep. A cool bedroom (18-20°C / 65-68°F) and a warm shower 90 minutes before bed facilitate this vasodilation.'},
                {'heading': '4. Actionable Evening Routine', 'body': 'Avoid caffeine within 8 hours of sleep, dim ambient lights 2 hours prior, and replace high-arousal screens with light reading or gentle breathwork.'},
            ],
            'references': [
                'Borbély, A. A. et al. (2016). The two-process model of sleep regulation: a reappraisal. Journal of Sleep Research, 25(2), 131–143.',
                'Harding, E. C., Franks, N. P., & Wisden, W. (2019). The temperature dependence of sleep. Frontiers in Neuroscience, 13, 336.',
            ],
        },
        'price_cents': 99,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': True,
    },
    {
        'product_code': 'article_recovery_pacing',
        'product_type': 'article',
        'title': 'Active Recovery: Why Light Movement Matters',
        'description': 'Expert-reviewed article on active recovery principles and gentle movement for rest days.',
        'content_json': {
            'category': 'recovery_pacing',
            'authorName': 'Dr. Marcus Tan, DPT',
            'authorCredentials': 'Registered Sports Physiotherapist · MSc Exercise Physiology',
            'reading_time_minutes': 6,
            'is_premium_only': True,
            'summary': 'Gentle activity on rest days supports circulation and can ease muscle soreness.',
            'sections': [
                {'heading': '1. Active vs. Passive Rest', 'body': 'Passive rest means lying still; active recovery involves low-intensity movement (below 50% max HR). Active recovery accelerates metabolic waste clearance through gentle muscular contractions.'},
                {'heading': '2. Lymphatic Circulation', 'body': 'Unlike the circulatory system, the lymphatic system has no central pump. Muscular contractions from walking or gentle mobility are necessary to clear fluid accumulation.'},
                {'heading': '3. Autonomic Down-Regulation', 'body': 'Engaging in gentle, non-competitive movement stimulates parasympathetic vagal tone, lowering resting heart rate and elevating Heart Rate Variability (HRV).'},
            ],
            'references': [
                'Dupuy, O. et al. (2018). An evidence-based approach for choosing post-exercise recovery techniques. Frontiers in Physiology, 9, 403.',
                'Stanley, J., Peake, J. M., & Buchheit, M. (2013). Cardiac parasympathetic reactivation following exercise. Sports Medicine, 43(12), 1259–1277.',
            ],
        },
        'price_cents': 99,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': True,
    },
    {
        'product_code': 'article_nutrition_habits',
        'product_type': 'article',
        'title': 'Hydration & Steady Energy',
        'description': 'Expert-reviewed article on hydration timing and consistent energy through the day.',
        'content_json': {
            'category': 'nutrition_habits',
            'reading_time_minutes': 5,
            'is_premium_only': True,
            'summary': 'Small, consistent sips through the day beat one large intake before bed.',
            'sections': [
                {'heading': '1. Cellular Dehydration & Fatigue', 'body': 'Even a 1.5% drop in body water volume impairs concentration, elevates perceived effort, and triggers false hunger signals.'},
                {'heading': '2. Electrolyte Balance', 'body': 'Water alone without sodium, potassium, and magnesium can dilute extracellular osmolarity. Include whole foods rich in minerals to optimize hydration.'},
                {'heading': '3. Practical Hydration Rule', 'body': 'Aim for 500ml upon waking, followed by 250ml every 2 hours until dinner. Taper fluids 90 minutes before bed to protect uninterrupted sleep.'},
            ],
        },
        'price_cents': 99,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': True,
    },
    {
        'product_code': 'sponsor_purefuel_recovery',
        'product_type': 'partner_perk',
        'sponsor_name': 'PureFuel SG',
        'is_sponsored': True,
        'title': '20% Off Recovery Smoothies & Protein Bowls',
        'description': 'Complimentary partner voucher from PureFuel SG for post-workout protein bowls and cold-pressed recovery smoothies.',
        'content_json': {
            'sponsorName': 'PureFuel SG',
            'partnerBadge': 'OFFICIAL NUTRITION SPONSOR',
            'redeemCode': 'H360-PURE20',
            'validUntil': '2026-12-31',
            'locations': 'Marina Bay Link Mall, Orchard Central, Bugis+',
            'terms': 'Show this voucher pass at checkout or apply code online. Valid once per member.',
        },
        'price_cents': 0,
        'points_cost': 50,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'sponsor_activesg_gear',
        'product_type': 'partner_perk',
        'sponsor_name': 'ActiveSG Partner Store',
        'is_sponsored': True,
        'title': 'SGD $10 Off Running Shoes & Fitness Gear',
        'description': 'Partner reward voucher redeemable for SGD $10 off running footwear, mats, or recovery gear at participating outlets.',
        'content_json': {
            'sponsorName': 'ActiveSG Partner Store',
            'partnerBadge': 'FITNESS GEAR REWARD',
            'redeemCode': 'H360-GEAR10',
            'validUntil': '2026-12-31',
            'locations': 'Kallang Wave Mall, Tampines Hub, Jurong East',
            'terms': 'Minimum spend SGD $50. Present voucher pass at cashier.',
        },
        'price_cents': 0,
        'points_cost': 120,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'sponsor_nutribar_pack',
        'product_type': 'partner_perk',
        'sponsor_name': 'NutriBar Singapore',
        'is_sponsored': True,
        'title': 'Free Electrolyte & Hydration Recovery Pack',
        'description': 'Complimentary 3-sachet electrolyte hydration pack sponsored by NutriBar Singapore.',
        'content_json': {
            'sponsorName': 'NutriBar Singapore',
            'partnerBadge': 'HYDRATION SPONSOR PERK',
            'redeemCode': 'H360-HYDRATE',
            'validUntil': '2026-12-31',
            'locations': 'Raffles Place, Suntec City, VivoCity',
            'terms': 'Valid for 1 complimentary pack per member while stocks last.',
        },
        'price_cents': 0,
        'points_cost': 75,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'partner_apex_mobility',
        'product_type': 'partner_program',
        'sponsor_name': 'Apex Physiotherapy & Rehab',
        'is_sponsored': False,
        'title': '4-Week Desk-to-Runners Mobility Pass',
        'description': 'Partner-authored hip, ankle, and thoracic mobility blueprint by Apex Physiotherapy & Rehab.',
        'content_json': {
            'sponsorName': 'Apex Physiotherapy & Rehab',
            'partnerBadge': 'VERIFIED PARTNER PROGRAM',
            'weeks': [
                {'week': 1, 'sessions': ['Ankle Dorsiflexion & Calf Release (12 min)', 'Hip Flexor & Glute Activation (15 min)']},
                {'week': 2, 'sessions': ['Thoracic Spine Rotation Flow (15 min)', 'Single-Leg Balance & Knee Stability (15 min)']},
                {'week': 3, 'sessions': ['Dynamic Hamstring & Piriformis Mobility (18 min)', 'Core Anti-Rotation & Stride Prep (18 min)']},
                {'week': 4, 'sessions': ['Full-Body Runner Warm-Up & Cool-Down Routine (20 min)']},
            ],
            'notes': 'Partner-authored general mobility program; non-clinical wellness support.',
        },
        'price_cents': 790,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': False,
    },
    {
        'product_code': 'subscription_premium_monthly',
        'product_type': 'subscription',
        'title': 'Healthy360 Plus (Monthly)',
        'description': 'Monthly premium subscription unlocking personalized plan generators, multi-scenario What-If comparisons, AI goal adjustments, and the expert-reviewed library.',
        'content_json': {
            'billing_period': 'monthly',
            'days': 30,
            'renews_automatically': True,
            'notes': 'Non-clinical lifestyle content only. Not medical advice.',
        },
        'price_cents': 990,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': True,
    },
    {
        'product_code': 'subscription_premium_annual',
        'product_type': 'subscription',
        'title': 'Healthy360 Plus (Annual - Save 20%)',
        'description': 'Annual premium subscription unlocking all premium tools, recovery generators, and expert libraries with 20% savings.',
        'content_json': {
            'billing_period': 'annual',
            'days': 365,
            'renews_automatically': True,
            'notes': 'Non-clinical lifestyle content only. Not medical advice.',
        },
        'price_cents': 9500,
        'currency': 'SGD',
        'is_active': True,
        'premium_only': True,
    },
]


def ensure_default_seed_data(db):
    """Ensure baseline plans and products are available in any database environment."""
    try:
        for plan_spec in DEFAULT_SUBSCRIPTION_PLANS:
            existing_plan = db.query(SubscriptionPlan).filter_by(tier_code=plan_spec['tier_code']).first()
            if not existing_plan:
                db.add(SubscriptionPlan(**plan_spec))
        db.flush()

        for prod_spec in DEFAULT_PRODUCTS:
            existing_prod = db.query(Product).filter_by(product_code=prod_spec['product_code']).first()
            if not existing_prod:
                db.add(Product(**prod_spec))
            elif not existing_prod.is_active:
                existing_prod.is_active = True

        # Seed diverse non-step challenges if a business partner account exists and fewer than 2 challenges exist
        biz_host = db.query(User).filter_by(role='business', is_active=True).first()
        if biz_host and db.query(Challenge).count() < 2:
            today_d = date.today()
            end_d = today_d + timedelta(days=14)
            default_challenges = [
                {'title': '300 Active Minutes Sprint', 'metric_type': 'active_minutes', 'target_value': 300},
                {'title': '10-Workout Consistency Club', 'metric_type': 'workouts', 'target_value': 10},
                {'title': '7-Night Restorative Sleep Reset', 'metric_type': 'sleep_consistency', 'target_value': 7},
            ]
            for ch_spec in default_challenges:
                exists_ch = db.query(Challenge).filter_by(title=ch_spec['title']).first()
                if not exists_ch:
                    db.add(Challenge(
                        business_user_id=biz_host.id,
                        title=ch_spec['title'],
                        metric_type=ch_spec['metric_type'],
                        target_value=ch_spec['target_value'],
                        start_date=today_d,
                        end_date=end_d,
                    ))
        db.commit()
    except Exception:
        db.rollback()
        app.logger.exception('Could not ensure default seed data')


def ensure_column_migrations():
    """Safely add additive columns on existing databases without breaking startup."""
    steps = [
        ('users', [
            ('account_status', "ALTER TABLE users ADD COLUMN account_status ENUM('active','suspended','deactivated') NOT NULL DEFAULT 'active' AFTER is_active" if engine.dialect.name == 'mysql' else "ALTER TABLE users ADD COLUMN account_status VARCHAR(20) NOT NULL DEFAULT 'active'"),
            ('business_profile_json', "ALTER TABLE users ADD COLUMN business_profile_json JSON NULL" if engine.dialect.name == 'mysql' else "ALTER TABLE users ADD COLUMN business_profile_json TEXT NULL"),
            ('points_balance', "ALTER TABLE users ADD COLUMN points_balance INT NOT NULL DEFAULT 0"),
        ]),
        ('educational_articles', [
            ('author_name', "ALTER TABLE educational_articles ADD COLUMN author_name VARCHAR(120) NOT NULL DEFAULT 'Dr. Tan Wei Ming'"),
            ('author_credentials', "ALTER TABLE educational_articles ADD COLUMN author_credentials VARCHAR(200) NOT NULL DEFAULT 'MSc Sports & Exercise Science'"),
            ('read_time_minutes', "ALTER TABLE educational_articles ADD COLUMN read_time_minutes INT NOT NULL DEFAULT 6"),
            ('references_json', f"ALTER TABLE educational_articles ADD COLUMN references_json {'JSON NULL' if engine.dialect.name == 'mysql' else 'TEXT NULL'}"),
        ]),
        ('products', [
            ('business_user_id', "ALTER TABLE products ADD COLUMN business_user_id INT NULL"),
            ('sponsor_name', "ALTER TABLE products ADD COLUMN sponsor_name VARCHAR(150) NULL"),
            ('is_sponsored', "ALTER TABLE products ADD COLUMN is_sponsored BOOLEAN NOT NULL DEFAULT 0"),
            ('points_cost', "ALTER TABLE products ADD COLUMN points_cost INT NOT NULL DEFAULT 0"),
        ]),
        ('user_profiles', [
            ('weight_kg', "ALTER TABLE user_profiles ADD COLUMN weight_kg DOUBLE NULL DEFAULT 70.0"),
            ('height_cm', "ALTER TABLE user_profiles ADD COLUMN height_cm DOUBLE NULL DEFAULT 170.0"),
            ('sex', "ALTER TABLE user_profiles ADD COLUMN sex VARCHAR(16) NULL DEFAULT 'other'"),
            ('age_years', "ALTER TABLE user_profiles ADD COLUMN age_years INT NULL"),
            ('calorie_goal_mode', "ALTER TABLE user_profiles ADD COLUMN calorie_goal_mode VARCHAR(20) NULL DEFAULT 'maintain'"),
        ]),
        ('daily_logs', [
            ('weight_kg', "ALTER TABLE daily_logs ADD COLUMN weight_kg DOUBLE NULL"),
            ('calories_intake', "ALTER TABLE daily_logs ADD COLUMN calories_intake INT NULL"),
        ]),
    ]
    for table_name, col_defs in steps:
        try:
            existing = {col['name'] for col in inspect(engine).get_columns(table_name)}
            missing = [(col, ddl) for col, ddl in col_defs if col not in existing]
            if missing:
                with engine.begin() as conn:
                    for _, ddl in missing:
                        conn.execute(text(ddl))
        except Exception as exc:
            app.logger.warning('Skipping auto-migration for %s (run database/migrate_all.sql as MySQL admin if needed): %s', table_name, exc)
    try:
        PointTransaction.__table__.create(bind=engine, checkfirst=True)
    except Exception as exc:
        app.logger.warning('Could not verify point_transactions table: %s', exc)


@app.before_request
def startup():
    if not hasattr(app, 'db_initialized'):
        init_db()
        ensure_column_migrations()
        db = SessionLocal()
        try:
            ensure_default_seed_data(db)
        finally:
            db.close()
        app.db_initialized = True


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        token_data = verify_token(token)
        if not token_data:
            return jsonify({'error': 'Unauthorized'}), 401
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.user_id == token_data['sub']).first()
            revoked = db.query(RevokedToken).filter_by(token_id=token_data['jti']).first()
            if not user or not user.is_active or user.session_version != token_data['ver'] or revoked:
                return jsonify({'error': 'Unauthorized'}), 401
            refresh_subscription_role(db, user)
            request.user_id = user.user_id
            request.user_role = user.role
            request.token_data = token_data
        finally:
            db.close()
        return f(*args, **kwargs)
    return decorated


def require_roles(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if request.user_role not in roles:
                return jsonify({'error': 'Forbidden'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


@app.route('/api/register', methods=['POST'])
def register():
    db = SessionLocal()
    try:
        data = request.get_json()
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key].strip() for key in ('email', 'password', 'name')):
            return jsonify({'error': 'Missing email, password, or name'}), 400
        if len(data['password']) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        role = data.get('role', 'registered')
        if role not in ('registered', 'business'):
            return jsonify({'error': 'Invalid registration role'}), 400
        if data.get('consent') is not True:
            return jsonify({'error': 'Consent is required'}), 400

        existing = db.query(User).filter(User.email == data['email']).first()
        if existing:
            return jsonify({'error': 'Email already registered'}), 409

        user = User(
            email=data['email'],
            password_hash=hash_password(data['password']),
            name=data['name'],
            role=role,
        )
        db.add(user)
        db.flush()
        db.add(UserProfile(user_id=user.id, display_name=data['name'][:100]))
        db.add(Consent(user_id=user.id, consent_type='pdpa_lifestyle_processing' if role == 'registered' else 'business_account_processing',
                       policy_version='v1.0', is_granted=True))
        db.commit()
        db.refresh(user)

        token = create_access_token(user.user_id, user.session_version)
        return jsonify({
            'token': token,
            'user': user_payload(user)
        }), 201
    except Exception:
        db.rollback()
        app.logger.exception('Registration failed')
        return jsonify({'error': 'Could not create account'}), 500
    finally:
        db.close()


@app.route('/api/login', methods=['POST'])
def login():
    db = SessionLocal()
    try:
        data = request.get_json()
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('email', 'password')):
            return jsonify({'error': 'Missing email or password'}), 400
        profile = data.get('profile')
        if profile is not None and (not isinstance(profile, str) or profile not in PROFILE_ROLES):
            return jsonify({'error': 'Invalid account type'}), 400

        user = db.query(User).filter(User.email == data['email']).first()
        if (not user or not user.is_active or user.role not in (*MEMBER_ROLES, 'business')
                or not verify_password(data['password'], user.password_hash)
                or (profile is not None and user.role not in PROFILE_ROLES[profile])):
            return jsonify({'error': 'Invalid email, password, or account type'}), 401

        refresh_subscription_role(db, user)
        token = create_access_token(user.user_id, user.session_version)
        result = user_payload(user)
        if user.role in MEMBER_ROLES:
            profile_row = db.query(UserProfile).filter_by(user_id=user.id).one()
            result.update(profile_payload(profile_row))
        return jsonify({
            'token': token,
            'user': result
        }), 200
    except Exception:
        app.logger.exception('Login failed')
        return jsonify({'error': 'Could not sign in'}), 500
    finally:
        db.close()


@app.route('/api/me', methods=['GET'])
@require_auth
def get_user():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == request.user_id).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        result = user_payload(user)
        if user.role in MEMBER_ROLES:
            profile = db.query(UserProfile).filter_by(user_id=user.id).first()
            if not profile:
                app.logger.error('Profile missing for account')
                return jsonify({'error': 'Account profile unavailable'}), 500
            result.update(profile_payload(profile))
        return jsonify({'user': result}), 200
    finally:
        db.close()


@app.route('/api/logout', methods=['POST'])
@require_auth
def logout():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        db.add(RevokedToken(
            token_id=request.token_data['jti'], user_id=user.id,
            expires_at=datetime.fromtimestamp(request.token_data['exp'], timezone.utc).replace(tzinfo=None),
        ))
        db.commit()
        return jsonify({'message': 'Logged out'}), 200
    finally:
        db.close()


@app.route('/api/onboarding/assess', methods=['POST'])
def onboarding_assess():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Assessment data must be a JSON object'}), 400

    objective = data.get('objective', 'Build sustainable daily energy & beat mid-day crashes')
    motivation = data.get('motivation', 'Feel more energetic and build healthy routines')
    goals = data.get('goals') if isinstance(data.get('goals'), dict) else {}
    ratings = data.get('ratings') if isinstance(data.get('ratings'), dict) else {}
    age_bracket = data.get('ageBracket', '30-44')
    activity_level = data.get('activityLevel', 'moderate')
    baseline = data.get('baseline') if isinstance(data.get('baseline'), dict) else {}
    body_metrics = data.get('bodyMetrics') if isinstance(data.get('bodyMetrics'), dict) else {}

    # Extract or infer baseline metrics for the ML model
    sleep = baseline.get('sleep')
    if sleep is None:
        sleep = goals.get('sleepHours', 7.0)
    try:
        sleep = float(sleep)
    except (TypeError, ValueError):
        sleep = 7.0
    sleep = round(min(max(sleep, 3.0), 12.0), 1)

    heart_rate = baseline.get('heartRate')
    try:
        heart_rate = float(heart_rate) if heart_rate is not None else 72.0
    except (TypeError, ValueError):
        heart_rate = 72.0
    heart_rate = int(min(max(heart_rate, 45.0), 110.0))

    steps = baseline.get('steps')
    if steps is None:
        steps = goals.get('dailySteps', 7500)
    try:
        steps = float(steps)
    except (TypeError, ValueError):
        steps = 7500.0
    steps = int(min(max(steps, 1000.0), 20000.0))

    fatigue = baseline.get('fatigue')
    if fatigue is None:
        energy = float(ratings.get('energyLevel', 3))
        stress = float(ratings.get('stressLevel', 3))
        recovery = float(ratings.get('recoveryQuality', 3))
        fatigue = (6.0 - energy) * 0.9 + stress * 0.9 + (6.0 - recovery) * 0.4
    try:
        fatigue = float(fatigue)
    except (TypeError, ValueError):
        fatigue = 5.0
    fatigue = round(min(max(fatigue, 1.0), 10.0), 1)

    clean_metrics = {
        'sleep': sleep,
        'heartRate': heart_rate,
        'steps': steps,
        'fatigue': fatigue
    }

    try:
        ml_result = service.recommend(clean_metrics)
    except InvalidMetricError as err:
        return jsonify({'error': str(err)}), 400

    plan_class = ml_result['plan_level']

    try:
        w_kg = round(min(max(float(body_metrics.get('weightKg', 70.0)), 30.0), 250.0), 1)
    except (TypeError, ValueError):
        w_kg = 70.0
    try:
        h_cm = round(min(max(float(body_metrics.get('heightCm', 170.0)), 100.0), 240.0), 1)
    except (TypeError, ValueError):
        h_cm = 170.0
    sex_val = str(body_metrics.get('sex') or 'other').strip().lower()
    if sex_val not in ('male', 'female', 'other'):
        sex_val = 'other'
    try:
        age_yrs = int(body_metrics['ageYears']) if body_metrics.get('ageYears') is not None else None
        if age_yrs is not None:
            age_yrs = min(max(age_yrs, 16), 100)
    except (TypeError, ValueError):
        age_yrs = None
    goal_mode = str(body_metrics.get('calorieGoalMode') or 'maintain').strip()
    if goal_mode not in ('maintain', 'mild_deficit', 'lean_surplus'):
        goal_mode = 'maintain'

    metabolic_preview = calculate_daily_metabolic_summary({
        'weight_kg': w_kg,
        'height_cm': h_cm,
        'sex': sex_val,
        'age_years': age_yrs,
        'age_bracket': age_bracket,
        'baseline_resting_hr': heart_rate,
        'baseline_steps': steps,
        'calorie_goal_mode': goal_mode,
    })

    roadmaps = {
        0: [
            {"day": "Days 1-2", "focus": "Restorative Pacing", "action": f"Prioritize your {sleep}h sleep target and gentle mobility walking."},
            {"day": "Days 3-4", "focus": "Parasympathetic Reset", "action": "Light stretching, breathwork, and reducing physical strain."},
            {"day": "Days 5-7", "focus": "Readiness Re-check", "action": "Daily 20-30 min walk; monitor resting HR stabilization below 72 bpm."}
        ],
        1: [
            {"day": "Days 1-2", "focus": "Aerobic Foundation", "action": f"Maintain {steps:,} daily steps with moderate-effort walking or cycling."},
            {"day": "Days 3-4", "focus": "Steady-State Tempo", "action": "30-45 min Zone 2 aerobic pacing + posture mobility drills."},
            {"day": "Days 5-7", "focus": "Consistency Pacing", "action": "Active recovery day followed by endurance progression."}
        ],
        2: [
            {"day": "Days 1-2", "focus": "Progressive Conditioning", "action": "High-intensity intervals or strength circuit calibrated to low fatigue score."},
            {"day": "Days 3-4", "focus": "Recovery Balancing", "action": f"Enforce {sleep}h restorative sleep to sustain training adaptations."},
            {"day": "Days 5-7", "focus": "Peak Output", "action": f"Full-body conditioning target with {steps:,} step baseline."}
        ]
    }

    response_payload = {
        'project_id': 'CSIT-26-S4-03',
        **ml_result,
        'calibrated_baseline': {
            'sleep': sleep,
            'heartRate': heart_rate,
            'steps': steps,
            'fatigue': fatigue,
            'ageBracket': age_bracket,
            'activityLevel': activity_level,
            'bodyMetrics': {
                'weightKg': w_kg,
                'heightCm': h_cm,
                'sex': sex_val,
                'ageYears': metabolic_preview['physiology']['age_years'],
                'calorieGoalMode': goal_mode,
            },
        },
        'metabolic_preview': metabolic_preview,
        'personalized_profile': {
            'objective': objective,
            'motivation': motivation,
            'goals': goals,
            'ratings': ratings,
            'roadmap': roadmaps.get(plan_class, roadmaps[1])
        }
    }
    return jsonify(response_payload), 200


@app.route('/api/onboarding', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def onboarding():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('baseline'), dict):
        return jsonify({'error': 'A profile and baseline are required'}), 400
    age = data.get('ageBracket')
    activity = data.get('activityLevel')
    if age not in ('18-29', '30-44', '45-59', '60+') or activity not in ('sedentary', 'light', 'moderate', 'very_active'):
        return jsonify({'error': 'Invalid age bracket or activity level'}), 400
    baseline = data['baseline']
    ranges = {'sleep': (3, 12), 'heartRate': (45, 110), 'steps': (1000, 20000), 'fatigue': (1, 10)}
    for key, (low, high) in ranges.items():
        value = baseline.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            return jsonify({'error': f'Invalid baseline {key}'}), 400
    for key in ('heartRate', 'steps'):
        if int(baseline[key]) != baseline[key]:
            return jsonify({'error': f'{key} must be a whole number'}), 400
    if Decimal(str(baseline['sleep'])).as_tuple().exponent < -1:
        return jsonify({'error': 'Sleep may have at most one decimal place'}), 400

    bm_input = data.get('bodyMetrics')
    parsed_bm = {}
    if bm_input is not None:
        if not isinstance(bm_input, dict):
            return jsonify({'error': 'Body metrics must be an object'}), 400
        if 'weightKg' in bm_input and bm_input['weightKg'] is not None:
            try:
                w_val = float(bm_input['weightKg'])
                if not 30.0 <= w_val <= 250.0:
                    return jsonify({'error': 'Weight must be between 30.0 and 250.0 kg'}), 400
                parsed_bm['weight_kg'] = round(w_val, 1)
            except (TypeError, ValueError):
                return jsonify({'error': 'Weight must be a valid number'}), 400
        if 'heightCm' in bm_input and bm_input['heightCm'] is not None:
            try:
                h_val = float(bm_input['heightCm'])
                if not 100.0 <= h_val <= 240.0:
                    return jsonify({'error': 'Height must be between 100 and 240 cm'}), 400
                parsed_bm['height_cm'] = round(h_val, 1)
            except (TypeError, ValueError):
                return jsonify({'error': 'Height must be a valid number'}), 400
        if 'sex' in bm_input and bm_input['sex'] is not None:
            s_val = str(bm_input['sex']).strip().lower()
            if s_val not in ('male', 'female', 'other'):
                return jsonify({'error': 'Sex must be male, female, or other'}), 400
            parsed_bm['sex'] = s_val
        if 'ageYears' in bm_input and bm_input['ageYears'] is not None:
            try:
                a_val = int(bm_input['ageYears'])
                if not 16 <= a_val <= 100:
                    return jsonify({'error': 'Age must be between 16 and 100 years'}), 400
                parsed_bm['age_years'] = a_val
            except (TypeError, ValueError):
                return jsonify({'error': 'Age must be a whole number'}), 400
        if 'calorieGoalMode' in bm_input and bm_input['calorieGoalMode'] is not None:
            m_val = str(bm_input['calorieGoalMode']).strip()
            if m_val not in ('maintain', 'mild_deficit', 'lean_surplus'):
                return jsonify({'error': 'Invalid calorie goal mode'}), 400
            parsed_bm['calorie_goal_mode'] = m_val

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        profile.age_bracket = age
        profile.activity_tier = activity
        profile.target_sleep_hours = baseline['sleep']
        profile.baseline_resting_hr = baseline['heartRate']
        profile.baseline_steps = baseline['steps']
        profile.baseline_fatigue = baseline['fatigue']
        for attr, val in parsed_bm.items():
            setattr(profile, attr, val)
        user.onboarded = True

        # Optional: persist preferences and goals if passed from the interactive questionnaire
        goals_data = data.get('goals')
        if isinstance(goals_data, dict):
            prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
            if not prefs:
                prefs = UserPreference(user_id=user.id)
                db.add(prefs)
            if 'workoutType' in goals_data and isinstance(goals_data['workoutType'], str):
                prefs.workout_preferences_json = [goals_data['workoutType']]
            if 'availableMinutes' in goals_data and isinstance(goals_data['availableMinutes'], (int, float)):
                prefs.available_minutes_per_day = int(goals_data['availableMinutes'])

            existing_goals = db.query(FitnessGoal).filter_by(user_id=user.id).count()
            if existing_goals == 0:
                if 'dailySteps' in goals_data and isinstance(goals_data['dailySteps'], (int, float)):
                    db.add(FitnessGoal(
                        user_id=user.id,
                        title='Daily Step Target',
                        category='steps',
                        target_value=float(goals_data['dailySteps']),
                        current_value=0,
                        unit='steps',
                        status='active'
                    ))
                if 'sleepHours' in goals_data and isinstance(goals_data['sleepHours'], (int, float)):
                    db.add(FitnessGoal(
                        user_id=user.id,
                        title='Nightly Sleep Target',
                        category='sleep',
                        target_value=float(goals_data['sleepHours']),
                        current_value=0,
                        unit='hours',
                        status='active'
                    ))

        db.commit()
        return jsonify({'user': {**user_payload(user), **profile_payload(profile)}}), 200
    finally:
        db.close()


@app.route('/api/profile', methods=['GET', 'PUT'])
@require_auth
@require_roles(*MEMBER_ROLES, 'business')
def profile():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile_obj = db.query(UserProfile).filter_by(user_id=user.id).first()

        if request.method == 'PUT':
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({'error': 'Profile data must be an object'}), 400

            # Update display name
            if profile_obj and 'displayName' in data and isinstance(data['displayName'], str) and data['displayName'].strip():
                profile_obj.display_name = data['displayName'].strip()[:100]

            # Update full name
            if 'name' in data and isinstance(data['name'], str) and data['name'].strip():
                user.name = data['name'].strip()[:255]

            # Business-specific: update business name and extended profile details
            if user.role == 'business':
                if 'businessName' in data and isinstance(data['businessName'], str) and data['businessName'].strip():
                    user.name = data['businessName'].strip()[:255]
                bp = dict(user.business_profile_json or {}) if isinstance(user.business_profile_json, dict) else {}
                for json_key, payload_key, limit in (
                    ('category', 'businessCategory', 100),
                    ('description', 'businessDescription', 1000),
                    ('location', 'businessLocation', 255),
                    ('contact', 'businessContact', 150),
                ):
                    if payload_key in data and isinstance(data[payload_key], str):
                        bp[json_key] = data[payload_key].strip()[:limit]
                user.business_profile_json = bp

            # Member-specific baseline and demographic updates
            if user.role in MEMBER_ROLES and profile_obj:
                if 'ageBracket' in data:
                    age = data['ageBracket']
                    if age not in ('18-29', '30-44', '45-59', '60+'):
                        return jsonify({'error': 'Invalid age bracket'}), 400
                    profile_obj.age_bracket = age

                if 'activityLevel' in data:
                    activity = data['activityLevel']
                    if activity not in ('sedentary', 'light', 'moderate', 'very_active'):
                        return jsonify({'error': 'Invalid activity level'}), 400
                    profile_obj.activity_tier = activity

                if 'baseline' in data and isinstance(data['baseline'], dict):
                    baseline = data['baseline']
                    if 'sleep' in baseline and baseline['sleep'] is not None:
                        try:
                            val = float(baseline['sleep'])
                            if not 3.0 <= val <= 12.0:
                                return jsonify({'error': 'Sleep must be between 3.0 and 12.0 hours'}), 400
                            profile_obj.target_sleep_hours = round(val, 1)
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Sleep must be a valid number'}), 400

                    if 'heartRate' in baseline and baseline['heartRate'] is not None:
                        try:
                            val = int(baseline['heartRate'])
                            if not 45 <= val <= 110:
                                return jsonify({'error': 'Resting heart rate must be between 45 and 110 bpm'}), 400
                            profile_obj.baseline_resting_hr = val
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Heart rate must be a whole number'}), 400

                    if 'steps' in baseline and baseline['steps'] is not None:
                        try:
                            val = int(baseline['steps'])
                            if not 1000 <= val <= 20000:
                                return jsonify({'error': 'Steps must be between 1,000 and 20,000'}), 400
                            profile_obj.baseline_steps = val
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Steps must be a whole number'}), 400

                    if 'fatigue' in baseline and baseline['fatigue'] is not None:
                        try:
                            val = float(baseline['fatigue'])
                            if not 1.0 <= val <= 10.0:
                                return jsonify({'error': 'Fatigue must be between 1.0 and 10.0'}), 400
                            profile_obj.baseline_fatigue = round(val, 1)
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Fatigue must be a valid number'}), 400

                if 'bodyMetrics' in data and isinstance(data['bodyMetrics'], dict):
                    bm = data['bodyMetrics']
                    if 'weightKg' in bm and bm['weightKg'] is not None:
                        try:
                            val = float(bm['weightKg'])
                            if not 30.0 <= val <= 250.0:
                                return jsonify({'error': 'Weight must be between 30.0 and 250.0 kg'}), 400
                            profile_obj.weight_kg = round(val, 1)
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Weight must be a valid number'}), 400

                    if 'heightCm' in bm and bm['heightCm'] is not None:
                        try:
                            val = float(bm['heightCm'])
                            if not 100.0 <= val <= 240.0:
                                return jsonify({'error': 'Height must be between 100 and 240 cm'}), 400
                            profile_obj.height_cm = round(val, 1)
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Height must be a valid number'}), 400

                    if 'sex' in bm and bm['sex'] is not None:
                        sex_val = str(bm['sex']).strip().lower()
                        if sex_val not in ('male', 'female', 'other'):
                            return jsonify({'error': 'Sex must be male, female, or other'}), 400
                        profile_obj.sex = sex_val

                    if 'ageYears' in bm and bm['ageYears'] is not None:
                        try:
                            age_val = int(bm['ageYears'])
                            if not 16 <= age_val <= 100:
                                return jsonify({'error': 'Age must be between 16 and 100 years'}), 400
                            profile_obj.age_years = age_val
                        except (TypeError, ValueError):
                            return jsonify({'error': 'Age must be a whole number'}), 400

                    if 'calorieGoalMode' in bm and bm['calorieGoalMode'] is not None:
                        mode_val = str(bm['calorieGoalMode']).strip()
                        if mode_val not in ('maintain', 'mild_deficit', 'lean_surplus'):
                            return jsonify({'error': 'Invalid calorie goal mode'}), 400
                        profile_obj.calorie_goal_mode = mode_val

            db.commit()

        result = user_payload(user)
        if profile_obj and user.role in MEMBER_ROLES:
            result.update(profile_payload(profile_obj))
        if user.role == 'business':
            result['businessName'] = user.name
        return jsonify({'user': result}), 200
    finally:
        db.close()


@app.route('/api/change-password', methods=['POST'])
@require_auth
def change_password():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('currentPassword', 'newPassword')):
        return jsonify({'error': 'Current and new passwords are required'}), 400
    if len(data['newPassword']) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if not verify_password(data['currentPassword'], user.password_hash):
            return jsonify({'error': 'Current password is incorrect'}), 400
        user.password_hash = hash_password(data['newPassword'])
        user.session_version += 1
        db.commit()
        return jsonify({'message': 'Password changed. Other sessions were signed out.',
                        'token': create_access_token(user.user_id, user.session_version)}), 200
    finally:
        db.close()


@app.route('/api/preferences', methods=['GET', 'PUT'])
@require_auth
@require_roles(*MEMBER_ROLES)
def preferences():
    data = request.get_json(silent=True) if request.method == 'PUT' else None
    if request.method == 'PUT':
        if not isinstance(data, dict):
            return jsonify({'error': 'Preferences must be an object'}), 400
        minutes = data.get('availableMinutes')
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 <= minutes <= 1440:
            return jsonify({'error': 'Available minutes must be between 0 and 1440'}), 400
        for key in ('workout', 'dietary'):
            values = data.get(key)
            if not isinstance(values, list) or len(values) > 30 or any(
                not isinstance(item, str) or not item.strip() or len(item) > 100 for item in values
            ):
                return jsonify({'error': f'{key} must be a list of preferences'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
        if request.method == 'PUT':
            if not prefs:
                prefs = UserPreference(user_id=user.id)
                db.add(prefs)
            prefs.available_minutes_per_day = data['availableMinutes']
            prefs.workout_preferences_json = [value.strip() for value in data['workout']]
            prefs.dietary_preferences_json = [value.strip() for value in data['dietary']]
            db.commit()
        workout_val = prefs.workout_preferences_json if prefs else []
        dietary_val = prefs.dietary_preferences_json if prefs else []
        return jsonify({
            'availableMinutes': prefs.available_minutes_per_day if prefs else 45,
            'workout': workout_val if isinstance(workout_val, list) else ([workout_val] if isinstance(workout_val, str) and workout_val else []),
            'dietary': dietary_val if isinstance(dietary_val, list) else ([dietary_val] if isinstance(dietary_val, str) and dietary_val else []),
        }), 200
    finally:
        db.close()


@app.route('/api/activities', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def activities():
    data = request.get_json(silent=True) if request.method == 'POST' else None
    stored_notes = None
    pts_earned = 0
    completed_goals = []
    if request.method == 'POST':
        if not isinstance(data, dict):
            return jsonify({'error': 'Activity details are required'}), 400
        title, notes, duration = data.get('title'), data.get('notes', ''), data.get('duration')
        if not isinstance(title, str) or not title.strip() or len(title) > 150:
            return jsonify({'error': 'A valid title is required'}), 400
        if not isinstance(notes, str) or len(notes) > 1000:
            return jsonify({'error': 'Notes must be at most 1000 characters'}), 400
        if duration is not None and (isinstance(duration, bool) or not isinstance(duration, int) or not 0 <= duration <= 1440):
            return jsonify({'error': 'Duration must be between 0 and 1440 minutes'}), 400
        try:
            activity_date = date.fromisoformat(data.get('date', ''))
        except (TypeError, ValueError):
            return jsonify({'error': 'A valid activity date is required'}), 400

        workout_type = data.get('workout_type')
        calories = data.get('calories')
        intensity = data.get('intensity')
        distance_km = data.get('distance_km')
        image_data = data.get('image_data') or data.get('image_url')
        rpe_score = data.get('rpe_score')
        adherence_status = data.get('adherence_status')
        recommendation_id = data.get('recommendation_id')
        training_load = data.get('training_load')
        avg_speed_kmh = data.get('avg_speed_kmh')
        incline_pct = data.get('incline_pct')
        avg_hr = data.get('avg_hr')
        strength_volume_kg = data.get('strength_volume_kg')
        calorie_method = data.get('calorie_method')
        calorie_formula = data.get('calorie_formula')

        if workout_type is not None and (not isinstance(workout_type, str) or len(workout_type) > 50):
            workout_type = None
        if calories is not None:
            try:
                calories = int(calories)
                if calories < 0 or calories > 20000:
                    calories = None
            except (ValueError, TypeError):
                calories = None
        if distance_km is not None:
            try:
                distance_km = round(float(distance_km), 2)
                if distance_km < 0 or distance_km > 1000:
                    distance_km = None
            except (ValueError, TypeError):
                distance_km = None
        if avg_speed_kmh is not None:
            try:
                avg_speed_kmh = round(float(avg_speed_kmh), 2)
                if not 0.5 <= avg_speed_kmh <= 60.0:
                    avg_speed_kmh = None
            except (ValueError, TypeError):
                avg_speed_kmh = None
        if incline_pct is not None:
            try:
                incline_pct = round(float(incline_pct), 1)
                if not 0.0 <= incline_pct <= 30.0:
                    incline_pct = None
            except (ValueError, TypeError):
                incline_pct = None
        if avg_hr is not None:
            try:
                avg_hr = int(round(float(avg_hr)))
                if not 45 <= avg_hr <= 220:
                    avg_hr = None
            except (ValueError, TypeError):
                avg_hr = None
        if strength_volume_kg is not None:
            try:
                strength_volume_kg = round(float(strength_volume_kg), 1)
                if strength_volume_kg < 0 or strength_volume_kg > 100000:
                    strength_volume_kg = None
            except (ValueError, TypeError):
                strength_volume_kg = None
        if calorie_method is not None and (not isinstance(calorie_method, str) or len(calorie_method) > 80):
            calorie_method = None
        if calorie_formula is not None and (not isinstance(calorie_formula, str) or len(calorie_formula) > 300):
            calorie_formula = None
        if intensity is not None and (not isinstance(intensity, str) or len(intensity) > 30):
            intensity = None
        if image_data is not None and (not isinstance(image_data, str) or len(image_data) > 3_000_000):
            image_data = None
        if rpe_score is not None:
            try:
                rpe_score = int(rpe_score)
                if not 1 <= rpe_score <= 10:
                    rpe_score = None
            except (ValueError, TypeError):
                rpe_score = None
        if training_load is not None:
            try:
                training_load = int(training_load)
            except (ValueError, TypeError):
                training_load = None
        elif rpe_score is not None and duration:
            training_load = duration * rpe_score
        if adherence_status is not None and (not isinstance(adherence_status, str) or len(adherence_status) > 30):
            adherence_status = None
        if recommendation_id is not None:
            try:
                recommendation_id = int(recommendation_id)
            except (ValueError, TypeError):
                recommendation_id = None

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        if request.method == 'POST':
            # Auto-compute transparent calories using user's real physiology when calories not explicitly supplied
            if calories is None and duration and duration > 0:
                burn_info = compute_workout_burn(
                    modality=workout_type or 'other',
                    duration_minutes=duration,
                    intensity=intensity or 'moderate',
                    physiology=profile,
                    speed_kmh=avg_speed_kmh,
                    incline_pct=incline_pct or 0.0,
                    avg_hr=avg_hr,
                    distance_km=distance_km,
                    strength_volume_kg=strength_volume_kg,
                )
                calories = burn_info['calories_burned']
                calorie_method = calorie_method or burn_info['method_used']
                calorie_formula = calorie_formula or burn_info['formula_summary']

            has_extra = any(v is not None for v in [
                workout_type, calories, distance_km, intensity, image_data, rpe_score,
                training_load, adherence_status, recommendation_id, avg_speed_kmh,
                incline_pct, avg_hr, strength_volume_kg, calorie_method, calorie_formula,
            ])
            if has_extra:
                stored_notes = json.dumps({
                    'notes': notes.strip(),
                    'workout_type': workout_type,
                    'calories': calories,
                    'distance_km': distance_km,
                    'intensity': intensity,
                    'image_data': image_data,
                    'rpe_score': rpe_score,
                    'training_load': training_load,
                    'adherence_status': adherence_status,
                    'recommendation_id': recommendation_id,
                    'avg_speed_kmh': avg_speed_kmh,
                    'incline_pct': incline_pct,
                    'avg_hr': avg_hr,
                    'strength_volume_kg': strength_volume_kg,
                    'calorie_method': calorie_method,
                    'calorie_formula': calorie_formula,
                })
            else:
                stored_notes = notes.strip() or None

            act = ActivityLog(pseudonym_token=profile.pseudonym_token, activity_date=activity_date,
                              title=title.strip(), duration_minutes=duration, notes=stored_notes)
            db.add(act)
            db.flush()
            if recommendation_id and adherence_status:
                rec_row = db.query(Recommendation).filter_by(rec_id=recommendation_id).first()
                if rec_row:
                    rec_row.adherence_status = adherence_status
            pts_earned = _award_points(db, user, 25, 'workout_logged', f'Logged activity: {title.strip()}', f'activity:{act.activity_id}')
            completed_goals = []
            for g in db.query(FitnessGoal).filter_by(user_id=user.id, status='active').all():
                updated = False
                if g.category == 'cardio_minutes' and duration:
                    g.current_value = Decimal(str(g.current_value or 0)) + Decimal(str(int(duration)))
                    updated = True
                elif g.category in ('recovery_days', 'general_fitness'):
                    g.current_value = Decimal(str(g.current_value or 0)) + Decimal('1')
                    updated = True
                if updated and g.current_value >= g.target_value:
                    g.status = 'completed'
                    pts_earned += _award_points(db, user, 100, 'goal_completed', f'Completed goal: {g.title}', f'goal_completed:{g.goal_id}')
                    completed_goals.append(g.title)
            db.commit()
        rows = db.query(ActivityLog).filter_by(pseudonym_token=profile.pseudonym_token).order_by(
            ActivityLog.activity_date.desc(), ActivityLog.activity_id.desc()).limit(100).all()
        result = []
        for row in rows:
            raw_notes = row.notes or ''
            clean_notes = raw_notes
            w_type, cal, dist, intens, img = None, None, None, None, None
            rpe, load, adh, rec_id = None, None, None, None
            spd, inc, a_hr, sv_kg, c_method, c_formula = None, None, None, None, None, None
            if raw_notes.startswith('{') and raw_notes.endswith('}'):
                try:
                    parsed = json.loads(raw_notes)
                    if isinstance(parsed, dict):
                        clean_notes = parsed.get('notes', '')
                        w_type = parsed.get('workout_type')
                        cal = parsed.get('calories')
                        dist = parsed.get('distance_km')
                        intens = parsed.get('intensity')
                        img = parsed.get('image_data') or parsed.get('image_url')
                        rpe = parsed.get('rpe_score')
                        load = parsed.get('training_load')
                        adh = parsed.get('adherence_status')
                        rec_id = parsed.get('recommendation_id')
                        spd = parsed.get('avg_speed_kmh')
                        inc = parsed.get('incline_pct')
                        a_hr = parsed.get('avg_hr')
                        sv_kg = parsed.get('strength_volume_kg')
                        c_method = parsed.get('calorie_method')
                        c_formula = parsed.get('calorie_formula')
                except (ValueError, TypeError):
                    pass
            result.append({
                'id': row.activity_id,
                'date': row.activity_date.isoformat(),
                'title': row.title,
                'duration': row.duration_minutes,
                'notes': clean_notes,
                'workout_type': w_type,
                'calories': cal,
                'distance_km': dist,
                'intensity': intens,
                'image_data': img,
                'rpe_score': rpe,
                'training_load': load,
                'adherence_status': adh,
                'recommendation_id': rec_id,
                'avg_speed_kmh': spd,
                'incline_pct': inc,
                'avg_hr': a_hr,
                'strength_volume_kg': sv_kg,
                'calorie_method': c_method,
                'calorie_formula': c_formula,
            })
        return jsonify({
            'activities': result,
            'pointsEarned': pts_earned,
            'completedGoals': completed_goals,
            'pointsBalance': int(getattr(user, 'points_balance', 0) or 0),
        }), 201 if request.method == 'POST' else 200
    finally:
        db.close()


@app.route('/api/activities/<int:activity_id>', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def delete_activity(activity_id):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        activity = db.query(ActivityLog).filter_by(activity_id=activity_id, pseudonym_token=profile.pseudonym_token).first()
        if not activity:
            return jsonify({'error': 'Activity not found'}), 404
        db.delete(activity)
        db.commit()
        return jsonify({'message': 'Activity deleted'}), 200
    finally:
        db.close()


@app.route('/api/subscription', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def subscription():
    data = request.get_json(silent=True) if request.method == 'POST' else None
    if request.method == 'POST' and (not isinstance(data, dict) or data.get('action') not in ('start', 'cancel', 'renew')):
        return jsonify({'error': 'Invalid subscription action'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).with_for_update().one()
        plan = db.query(SubscriptionPlan).filter_by(tier_code='premium', is_active=True).first()
        if not plan:
            ensure_default_seed_data(db)
            plan = db.query(SubscriptionPlan).filter_by(tier_code='premium', is_active=True).first()
        if not plan:
            return jsonify({'error': 'Premium plan is not configured'}), 503

        current = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).first()
        today = date.today()
        if request.method == 'POST':
            action = data['action']
            cycle = data.get('billing_cycle', 'monthly') if isinstance(data, dict) else 'monthly'
            duration_days = 365 if cycle == 'annual' else 30
            charge = False

            if action == 'start':
                if current and current.renewal_date >= today and current.status in ('active', 'cancelled'):
                    return jsonify({'error': 'You already have an active subscription'}), 409
                current = UserSubscription(user_id=user.id, plan_id=plan.plan_id, status='active',
                                           start_date=today, renewal_date=today + timedelta(days=duration_days))
                db.add(current)
                charge = True
            elif action == 'cancel':
                if not current or current.status != 'active' or current.renewal_date < today:
                    return jsonify({'error': 'No active subscription to cancel'}), 409
                current.status = 'cancelled'
                current.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
            else:
                if not current:
                    return jsonify({'error': 'Purchase a subscription first'}), 409
                current.renewal_date = max(today, current.renewal_date) + timedelta(days=duration_days)
                current.status = 'active'
                current.cancelled_at = None
                charge = True

            if charge:
                prod_code = 'subscription_premium_annual' if cycle == 'annual' else 'subscription_premium_monthly'
                sub_product = db.query(Product).filter_by(product_code=prod_code, is_active=True).first()
                if not sub_product:
                    ensure_default_seed_data(db)
                    sub_product = db.query(Product).filter_by(product_code=prod_code, is_active=True).first()
                if not sub_product:
                    # Self-heal product row if completely missing in DB
                    sub_product = Product(
                        product_code=prod_code,
                        product_type='subscription',
                        title='Healthy360 Plus (Annual)' if cycle == 'annual' else 'Healthy360 Plus (Monthly)',
                        description='Monthly or annual premium subscription unlocking personalized plan generators and AI insights.',
                        content_json={'billing_period': cycle},
                        price_cents=9500 if cycle == 'annual' else 990,
                        currency='SGD',
                        is_active=True,
                        premium_only=True,
                    )
                    db.add(sub_product)
                    db.flush()

                payment = Purchase(user_id=user.id, product_id=sub_product.product_id,
                                   amount_cents=sub_product.price_cents, currency=sub_product.currency,
                                   status='completed')
                db.add(payment)
                db.flush()
                user.role = 'premium'
            db.commit()

        # Fetch recent subscription receipts
        sub_product_ids = [p.product_id for p in db.query(Product.product_id).filter_by(product_type='subscription').all()]
        past_purchases = []
        if sub_product_ids:
            records = db.query(Purchase).filter(
                Purchase.user_id == user.id,
                Purchase.product_id.in_(sub_product_ids),
                Purchase.status == 'completed'
            ).order_by(Purchase.purchased_at.desc()).limit(10).all()
            past_purchases = [{
                'id': rec.purchase_id,
                'amount_cents': rec.amount_cents,
                'currency': rec.currency,
                'purchased_at': rec.purchased_at.isoformat() if rec.purchased_at else None,
                'receipt_no': f'REC-{rec.purchase_id:06d}',
            } for rec in records]

        return jsonify({
            'mode': 'subscription_purchase',
            'plan': plan.plan_name,
            'referencePrice': float(plan.price_monthly),
            'annualPrice': 95.0,
            'annualSavings': 'Save 20%',
            'currency': plan.currency,
            'benefits': plan.benefits_json,
            'paymentMethod': 'simulated',
            'subscription': None if not current else {
                'status': current.status,
                'startDate': current.start_date.isoformat(),
                'accessUntil': current.renewal_date.isoformat(),
            },
            'role': user.role,
            'receipts': past_purchases,
        }), 200
    finally:
        db.close()


WORKOUT_TEMPLATES = {
    'walking': {
        0: [
            {
                'title': 'Mindful Nasal Recovery Walk',
                'summary': 'Nasal-breathing recovery walk to stimulate parasympathetic restoration.',
                'warmup': '3 min gentle ankle rolls, knee hugs, and slow arm swings.',
                'main': 'Leisurely pace in Zone 1 (90-110 bpm). Inhale 4s through nose, exhale 6s through nose.',
                'cooldown': '3 min standing calf stretch and gentle hamstring stretch.',
                'hr_zone': 'Zone 1 (< 110 bpm)',
                'intensity': 'Light / Restorative',
                'focus': 'Recovery & Circulation'
            },
            {
                'title': 'Post-Meal Glycemic Clearing Stroll',
                'summary': 'Gentle rhythmic walk to clear glucose and enhance digestion without elevating cortisol.',
                'warmup': '2 min marching in place with relaxed shoulders.',
                'main': 'Continuous easy stroll with loose posture and relaxed arm rhythm.',
                'cooldown': '3 min quadriceps stretch and thoracic spine openers.',
                'hr_zone': 'Zone 1 (< 110 bpm)',
                'intensity': 'Light / Restorative',
                'focus': 'Metabolic Recovery'
            },
            {
                'title': 'Sunshine & Circadian Recovery Stroll',
                'summary': 'Low-cadence outdoor stroll to reset natural circadian rhythms and loosen stiff joints.',
                'warmup': '3 min neck rolls, hip circles, and deep diaphragmatic breaths.',
                'main': 'Gentle 95-100 steps/min cadence on flat grass or paved path.',
                'cooldown': '3 min chest opener and gentle forward fold.',
                'hr_zone': 'Zone 1 (< 110 bpm)',
                'intensity': 'Light / Restorative',
                'focus': 'Circadian Rhythm & Mobility'
            }
        ],
        1: [
            {
                'title': 'Aerobic Zone 2 Power Walk',
                'summary': 'Steady-state brisk walk building aerobic base and cardiovascular endurance.',
                'warmup': '4 min dynamic warm-up: high knees, butt kicks, and torso twists.',
                'main': 'Brisk conversational pace (115-125 steps/min) in Heart Rate Zone 2.',
                'cooldown': '3 min decelerating pace and calf wall stretch.',
                'hr_zone': 'Zone 2 (115-135 bpm)',
                'intensity': 'Moderate / Aerobic Base',
                'focus': 'Cardiovascular Endurance'
            },
            {
                'title': 'Incline & Terrain Pacing Walk',
                'summary': 'Varied terrain walking workout to engage posterior chain and glutes.',
                'warmup': '3 min flat walking warm-up with calf raises.',
                'main': 'Rolling hill or 4% treadmill incline intervals (3 min incline, 2 min flat recovery x 4 sets).',
                'cooldown': '4 min flat recovery and hip flexor kneeling stretch.',
                'hr_zone': 'Zone 2 (120-138 bpm)',
                'intensity': 'Moderate / Aerobic Base',
                'focus': 'Posterior Chain & Stamina'
            },
            {
                'title': 'Postural Alignment Cadence Walk',
                'summary': 'Core-activated brisk walk emphasizing scapular retraction and arm drive.',
                'warmup': '3 min shoulder dislocates, chest expands, and lateral leg swings.',
                'main': 'Continuous brisk stride focusing on tall spinal posture and rhythmic breathing.',
                'cooldown': '3 min doorway pec stretch and seated hamstring stretch.',
                'hr_zone': 'Zone 2 (115-135 bpm)',
                'intensity': 'Moderate / Aerobic Base',
                'focus': 'Postural Core & Aerobic'
            }
        ],
        2: [
            {
                'title': 'High-Energy Power Interval Surges',
                'summary': 'High-tempo walking intervals alternating brisk surges with active recovery.',
                'warmup': '5 min dynamic walking drills: high knee marches and walking lunges.',
                'main': 'Surge intervals: 2 min fast power walk (135+ SPM, Zone 3) followed by 1 min recovery walk x 6 rounds.',
                'cooldown': '4 min easy stroll and full lower body stretches.',
                'hr_zone': 'Zone 3/4 (135-155 bpm)',
                'intensity': 'High Energy / Peak Output',
                'focus': 'Anaerobic Threshold & Caloric Burn'
            },
            {
                'title': 'Fast-Cadence Outdoor Tempo Walk',
                'summary': 'Sustained rapid cadence walk testing cardiovascular speed and leg turnover.',
                'warmup': '4 min walking heel-to-toe rolls and dynamic quad stretches.',
                'main': 'Sustained fast pace targeting 130-140 steps/min with active 90-degree arm swing.',
                'cooldown': '5 min gradual slow stroll and standing hamstring/calf stretches.',
                'hr_zone': 'Zone 3 (130-148 bpm)',
                'intensity': 'High Energy / Peak Output',
                'focus': 'Cadence Speed & Aerobic Power'
            }
        ]
    },
    'cycling': {
        0: [
            {
                'title': 'Low-Cadence Recovery Flush',
                'summary': 'Low-resistance gentle spin to circulate blood and clear metabolic byproducts.',
                'warmup': '5 min zero-resistance gentle pedaling at 75 RPM.',
                'main': 'Smooth effortless spinning in Zone 1 (< 110 bpm) with rhythmic breathing.',
                'cooldown': '3 min ultra-slow pedal down and standing quad stretch.',
                'hr_zone': 'Zone 1 (< 110 bpm)',
                'intensity': 'Light / Restorative',
                'focus': 'Lactic Flush & Joint Decompression'
            },
            {
                'title': 'Smooth Ergonomic Fluidity Spin',
                'summary': 'Easy seated cruise alternating upright and light drop handlebar positions.',
                'warmup': '4 min easy pedaling focusing on smooth circular pedal strokes.',
                'main': 'Continuous gentle cadence (75-80 RPM) with minimal knee stress.',
                'cooldown': '3 min slow spin and off-bike hamstring stretch.',
                'hr_zone': 'Zone 1 (< 110 bpm)',
                'intensity': 'Light / Restorative',
                'focus': 'Low-Impact Circulation'
            }
        ],
        1: [
            {
                'title': 'Aerobic Base Cadence Spin',
                'summary': 'Consistent steady-state aerobic spin to build mitochondrial density.',
                'warmup': '5 min gradual gear build-up to 85 RPM.',
                'main': 'Steady Zone 2 pedaling at 85-90 RPM with light to moderate resistance.',
                'cooldown': '4 min low-gear spin down and calf stretch.',
                'hr_zone': 'Zone 2 (120-140 bpm)',
                'intensity': 'Moderate / Aerobic Base',
                'focus': 'Aerobic Efficiency'
            },
            {
                'title': 'Cadence Shift Intervals',
                'summary': 'Pedaling efficiency intervals alternating moderate and fast spin rates.',
                'warmup': '5 min progressive cadence warm-up.',
                'main': 'Intervals: 3 min steady at 80 RPM, 2 min fast spin at 95 RPM x 4 cycles.',
                'cooldown': '4 min easy recovery spin.',
                'hr_zone': 'Zone 2/3 (125-142 bpm)',
                'intensity': 'Moderate / Aerobic Base',
                'focus': 'Neuromuscular Pedaling Speed'
            }
        ],
        2: [
            {
                'title': 'High-Cadence Surge Pyramid',
                'summary': 'Short high-intensity power surges alternating with aerobic recovery.',
                'warmup': '5 min cadence build to 90 RPM.',
                'main': 'Pyramid surges: 45 sec surge at 105+ RPM, 75 sec active recovery spin x 8 sets.',
                'cooldown': '5 min gentle flush spin and glute stretch.',
                'hr_zone': 'Zone 3/4 (140-160 bpm)',
                'intensity': 'High Energy / Peak Output',
                'focus': 'Peak Power & Anaerobic Capacity'
            },
            {
                'title': 'Simulated Hill Climb Power Intervals',
                'summary': 'High-resistance seated and standing climbs to build muscular endurance.',
                'warmup': '5 min flat spinning warm-up.',
                'main': 'Resistance climb: 3 min heavy climb at 65-70 RPM, 2 min fast flat spin x 4 rounds.',
                'cooldown': '5 min easy spin and full lower body stretches.',
                'hr_zone': 'Zone 3/4 (138-158 bpm)',
                'intensity': 'High Energy / Peak Output',
                'focus': 'Muscular Endurance & Power'
            }
        ]
    },
    'yoga': {
        0: [
            {
                'title': 'Restorative Yin & Decompression Flow',
                'summary': 'Deep passive stretches held with slow diaphragmatic breaths to relieve fatigue.',
                'warmup': '3 min Cat-Cow spinal flexion and Child’s Pose breathing.',
                'main': 'Restorative holds (2 min each): Reclined Pigeon, Seated Forward Fold, Supported Bridge, Supine Twist.',
                'cooldown': '4 min Savasana with 4-7-8 relaxation breathing.',
                'hr_zone': 'Restorative (< 95 bpm)',
                'intensity': 'Gentle / Restorative',
                'focus': 'Parasympathetic Nervous System Reset'
            },
            {
                'title': 'Lower Back & Hip Opening Decompression',
                'summary': 'Low-impact mat routine to release tight hip flexors and lower lumbar tension.',
                'warmup': '3 min gentle pelvic tilts and knee-to-chest hugs.',
                'main': 'Floor sequence: Low Lunge with knee on mat, Downward Dog pedal, Figure-4 hip stretch.',
                'cooldown': '4 min Legs-Up-The-Wall pose to drain metabolic fluid.',
                'hr_zone': 'Restorative (< 95 bpm)',
                'intensity': 'Gentle / Restorative',
                'focus': 'Lumbar & Hip Mobility'
            }
        ],
        1: [
            {
                'title': 'Vinyasa Balance & Core Flow',
                'summary': 'Flowing standing sequence connecting breath with functional joint stability.',
                'warmup': '4 min Sun Salutation A (Surya Namaskar) warm-up cycles.',
                'main': 'Standing sequence: Warrior II, Extended Side Angle, Chair Pose, Tree Pose balance.',
                'cooldown': '4 min Seated Forward Fold and Savasana.',
                'hr_zone': 'Zone 1/2 (100-120 bpm)',
                'intensity': 'Moderate / Functional Flow',
                'focus': 'Balance & Core Stability'
            },
            {
                'title': 'Athletic Mobility & Hip Opening',
                'summary': 'Targeted yoga flow for runners, walkers, and cyclists to open chest and hips.',
                'warmup': '3 min dynamic shoulder rolls and wrist rotations.',
                'main': 'Athletic sequence: Crescent Lunge with twist, Cobra hold, Lizard pose, Plank hold.',
                'cooldown': '4 min Reclined Butterfly and deep belly breathing.',
                'hr_zone': 'Zone 1/2 (100-120 bpm)',
                'intensity': 'Moderate / Functional Flow',
                'focus': 'Athletic Mobility & Flexibility'
            }
        ],
        2: [
            {
                'title': 'Power Vinyasa Strength & Stamina',
                'summary': 'Athletic high-energy yoga flow building muscular endurance and mental stamina.',
                'warmup': '5 min Sun Salutation B with Chaturanga flows.',
                'main': 'Strength sequence: Warrior III balance, Crow Pose progression, Extended Triangle, Chair pose pulses.',
                'cooldown': '4 min restorative spinal twists and Savasana.',
                'hr_zone': 'Zone 2/3 (120-140 bpm)',
                'intensity': 'High Energy / Strength Flow',
                'focus': 'Total Body Strength & Dynamic Balance'
            },
            {
                'title': 'Dynamic Core & Inversion Flow',
                'summary': 'Core-centric athletic practice to develop deep abdominal stabilizers.',
                'warmup': '4 min Cat-Cow and Dolphin pose shoulder openers.',
                'main': 'Core sequence: Boat Pose crunches, Side Plank lifts, High Lunge twists, Forearm Plank holds.',
                'cooldown': '4 min Child’s Pose and deep diaphragmatic recovery.',
                'hr_zone': 'Zone 2/3 (120-138 bpm)',
                'intensity': 'High Energy / Strength Flow',
                'focus': 'Core Strength & Shoulder Stability'
            }
        ]
    }
}

MEAL_TEMPLATES = {
    0: [
        {
            'title': 'Anti-Inflammatory & Recovery Fuel',
            'macros': '48g Protein · 185g Carbs · 42g Healthy Fats (~1,850 kcal)',
            'breakfast': 'Golden Turmeric Oatmeal with chia seeds, wild blueberries, and crushed walnuts.',
            'lunch': 'Warm Moroccan Lentil & Sweet Potato Stew with baby spinach and lemon squeeze.',
            'snack': 'Crisp apple slices with cinnamon and roasted almond butter.',
            'dinner': 'Pan-seared herbed organic tofu with warm quinoa, roasted broccoli, and creamy tahini drizzle.'
        },
        {
            'title': 'Gut-Health & Micronutrient Booster',
            'macros': '45g Protein · 190g Carbs · 38g Healthy Fats (~1,800 kcal)',
            'breakfast': 'Blueberry Chia Pudding with ground flaxseed and sliced almonds.',
            'lunch': 'Ginger Carrot Soup paired with a warm Edamame & Brown Rice bowl.',
            'snack': 'Steamed edamame pods sprinkled with sea salt and sesame seeds.',
            'dinner': 'Spiced Red Lentil Dal with steamed basmati rice and roasted turmeric cauliflower.'
        },
        {
            'title': 'Gentle Digestion Whole-Foods Blueprint',
            'macros': '46g Protein · 180g Carbs · 40g Healthy Fats (~1,820 kcal)',
            'breakfast': 'Creamy Rolled Oats with banana slices and toasted pumpkin seeds.',
            'lunch': 'Miso-Glazed Tofu with steamed bok choy, carrots, and brown rice.',
            'snack': 'Warm chamomile tea with a handful of raw walnuts.',
            'dinner': 'Hearty Vegetable & White Bean Minestrone with seeded whole-grain sourdough.'
        }
    ],
    1: [
        {
            'title': 'Sustained Glycogen & Plant Power',
            'macros': '62g Protein · 220g Carbs · 48g Healthy Fats (~2,100 kcal)',
            'breakfast': 'Spiced Tofu Scramble with bell peppers, baby spinach, nutritional yeast, and seeded toast.',
            'lunch': 'Mediterranean Chickpea & Quinoa Bowl with diced cucumbers, cherry tomatoes, and kalamata olives.',
            'snack': 'Raw energy trail mix with pumpkin seeds, dried cranberries, and almonds.',
            'dinner': 'Hearty Black Bean & Lentil Chili with avocado slices and steamed brown rice.'
        },
        {
            'title': 'Clean Energy & Metabolic Rhythm',
            'macros': '58g Protein · 215g Carbs · 45g Healthy Fats (~2,050 kcal)',
            'breakfast': 'Overnight Rolled Oats with hemp seeds, sliced banana, and pure maple drizzle.',
            'lunch': 'Sesame Ginger Tempeh Stir-fry with snap peas, bell peppers, and jasmine brown rice.',
            'snack': 'Berry Antioxidant Smoothie with plant protein powder and chia seeds.',
            'dinner': 'Slow-simmered Chickpea Curry with baby spinach, basmati rice, and warm roti.'
        },
        {
            'title': 'Mediterranean Whole-Grain Balance',
            'macros': '60g Protein · 225g Carbs · 46g Healthy Fats (~2,080 kcal)',
            'breakfast': 'Avocado and sprouted sourdough toast topped with hemp hearts and microgreens.',
            'lunch': 'Green Goddess Quinoa Salad with edamame, shredded kale, and avocado-lime dressing.',
            'snack': 'Carrot sticks and whole-wheat pita with traditional garlic hummus.',
            'dinner': 'Baked Stuffed Sweet Potato with seasoned black beans, corn salsa, and cashew cream.'
        }
    ],
    2: [
        {
            'title': 'High-Protein Muscle Recovery & Peak Output',
            'macros': '78g Protein · 245g Carbs · 52g Healthy Fats (~2,350 kcal)',
            'breakfast': 'High-Protein Oatmeal with peanut butter, plant protein isolate, chia seeds, and banana.',
            'lunch': 'Giant Tempeh & Avocado Macro Bowl with warm quinoa, roasted sweet potatoes, and tahini.',
            'snack': 'Roasted salted edamame and a dark chocolate square.',
            'dinner': 'Rich Lentil & Bean Bolognese over whole-wheat pasta with side garlic roasted asparagus.'
        },
        {
            'title': 'Athletic Stamina & Amino Acid Fuel',
            'macros': '75g Protein · 240g Carbs · 50g Healthy Fats (~2,300 kcal)',
            'breakfast': 'Chickpea Flour Herb Frittata with baby spinach, tomatoes, and avocado toast.',
            'lunch': 'Smoky Barbecue Tofu Wrap with shredded purple cabbage, avocado, and brown rice.',
            'snack': 'Protein smoothie with frozen wild berries, peanut butter, and soy milk.',
            'dinner': 'Spiced Black Bean and Red Quinoa Power Skillet with homemade guacamole and cilantro.'
        },
        {
            'title': 'Peak Energy & Cellular Replenishment',
            'macros': '74g Protein · 250g Carbs · 48g Healthy Fats (~2,280 kcal)',
            'breakfast': 'Warm Quinoa Porridge with almond butter, hemp hearts, and fresh strawberries.',
            'lunch': 'Edamame Soba Noodle Salad with sesame ginger dressing, shredded carrots, and crushed peanuts.',
            'snack': 'Homemade protein power bites with oats, dates, and flaxseed.',
            'dinner': 'Lentil Shepherds Pie with mashed cauliflower-potato crust and steamed green beans.'
        }
    ]
}


GOAL_MEAL_TEMPLATES = {
    'high_protein': [
        {
            'title': 'Lean Muscle & High-Protein Fuel',
            'macros': '135g Protein · 180g Carbs · 52g Healthy Fats (~1,730 kcal)',
            'breakfast': '3-Egg White & Whole-Egg Omelette with baby spinach, feta, and 2 slices whole-grain toast.',
            'lunch': 'Grilled Chicken Breast (180g) over quinoa, roasted broccoli, and lemon-herb olive oil.',
            'snack': 'Greek Yogurt (200g) topped with 15g whey/soy protein isolate, chia seeds, and berries.',
            'dinner': 'Pan-seared Wild Salmon (170g) with roasted sweet potato wedges and steamed asparagus.'
        },
        {
            'title': 'Strength & Recovery Protein Blueprint',
            'macros': '142g Protein · 195g Carbs · 50g Healthy Fats (~1,800 kcal)',
            'breakfast': 'High-Protein Overnight Oats with Greek yogurt, 1 scoop protein powder, and sliced almonds.',
            'lunch': 'Seared Beef Sirloin Strips with edamame, brown rice, snap peas, and ginger-soy glaze.',
            'snack': 'Cottage Cheese (180g) with pineapple chunks and roasted pumpkin seeds.',
            'dinner': 'Herb-baked Cod Fillet with herb-roasted chickpeas, baby kale, and garlic green beans.'
        },
        {
            'title': 'Active Lean Mass & Amino Balance',
            'macros': '130g Protein · 185g Carbs · 48g Healthy Fats (~1,690 kcal)',
            'breakfast': 'Smoked Salmon & Poached Eggs on sprouted rye toast with mashed avocado.',
            'lunch': 'Turkey & Black Bean Power Bowl with brown rice, corn, salsa, and Greek yogurt crema.',
            'snack': '2 Hard-boiled eggs with roasted edamame and cherry tomatoes.',
            'dinner': 'Grilled Chicken Thighs (skinless) with roasted cauliflower mash and sautéed garlic spinach.'
        },
    ],
    'high_vitamins': [
        {
            'title': 'Micronutrient & Antioxidant Vitality',
            'macros': '72g Protein · 210g Carbs · 54g Healthy Fats (~1,610 kcal) · High Vit A/C/E/K',
            'breakfast': 'Citrus & Berry Smoothie Bowl (orange, kiwi, blueberries, spinach, chia seeds, walnuts).',
            'lunch': 'Rainbow Kale & Quinoa Salad with roasted red bell peppers, avocado, pumpkin seeds, and grilled salmon.',
            'snack': 'Fresh Guava & Kiwi slices with raw almonds (rich in Vitamin C & Vitamin E).',
            'dinner': 'Baked Herb Chicken with roasted sweet potato (Vitamin A), Brussels sprouts, and broccoli.'
        },
        {
            'title': 'Immune & Cellular Recovery Greens',
            'macros': '68g Protein · 205g Carbs · 52g Healthy Fats (~1,560 kcal) · High Folate/B-Complex',
            'breakfast': 'Spinach, Mushroom & Red Pepper Frittata with fresh grapefruit half and seeded toast.',
            'lunch': 'Mediterranean Sardine or Chickpea Salad with tomatoes, cucumbers, parsley, olives, and lemon.',
            'snack': 'Carrot & Bell Pepper sticks with garlic-tahini hummus and sunflower seeds.',
            'dinner': 'Garlic Ginger Tofu & Bok Choy Stir-fry with shiitake mushrooms, carrots, and brown rice.'
        },
        {
            'title': 'Phytonutrient & Mineral Booster',
            'macros': '75g Protein · 200g Carbs · 50g Healthy Fats (~1,550 kcal) · High Potassium/Magnesium',
            'breakfast': 'Greek Yogurt Parfait with pomegranate seeds, mango, flaxseed, and toasted pecans.',
            'lunch': 'Roasted Beetroot, Lentil & Watercress Bowl with goat cheese, walnuts, and citrus vinaigrette.',
            'snack': 'Steamed edamame with fresh orange wedges and a square of 85% dark chocolate.',
            'dinner': 'Seared Mackerel with turmeric-roasted cauliflower, swiss chard, and wild rice.'
        },
    ],
    'balanced': [
        {
            'title': 'Balanced Whole-Food Daily Rhythm',
            'macros': '95g Protein · 210g Carbs · 58g Healthy Fats (~1,740 kcal)',
            'breakfast': 'Rolled Oats cooked with milk, topped with banana, peanut butter, and flaxseeds.',
            'lunch': 'Grilled Chicken & Avocado Whole-Wheat Wrap with mixed greens and side tomato soup.',
            'snack': 'Apple slices with natural almond butter and a handful of walnuts.',
            'dinner': 'Baked Teriyaki Salmon with steamed jasmine rice, bok choy, and sesame broccoli.'
        },
        {
            'title': 'Mediterranean Everyday Fuel',
            'macros': '92g Protein · 215g Carbs · 60g Healthy Fats (~1,760 kcal)',
            'breakfast': '2 Scrambled Eggs with whole-grain sourdough toast, roasted tomatoes, and berries.',
            'lunch': 'Greek Chicken & Farro Bowl with cucumber, olives, feta, and lemon-oregano dressing.',
            'snack': 'Plain yogurt with honey, sliced figs, and pistachios.',
            'dinner': 'Lemon-Herb Baked Sea Bass with roasted baby potatoes and charred zucchini.'
        },
        {
            'title': 'Steady Energy & Recovery Balance',
            'macros': '98g Protein · 205g Carbs · 56g Healthy Fats (~1,710 kcal)',
            'breakfast': 'Whole-wheat pancakes topped with Greek yogurt, blueberries, and maple drizzle.',
            'lunch': 'Tuna & White Bean Salad over arugula with whole-grain crackers and olive oil.',
            'snack': 'Roasted chickpeas and a crisp pear.',
            'dinner': 'Lean Stir-fried Beef & Broccoli with bell peppers and steamed brown rice.'
        },
    ],
}

SUPPORTED_MEAL_STYLES = {'high_protein', 'high_vitamins', 'balanced', 'vegetarian', 'vegan'}

FREE_MONTHLY_GENERATOR_QUOTA = 5


def _generator_quota_payload(db, user):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used_this_month = db.query(GeneratedPlan).filter(
        GeneratedPlan.user_id == user.id,
        GeneratedPlan.created_at >= month_start,
    ).count()
    if user.role == 'premium':
        return {'limit': None, 'used': used_this_month, 'remaining': None, 'unlimited': True}
    return {
        'limit': FREE_MONTHLY_GENERATOR_QUOTA,
        'used': used_this_month,
        'remaining': max(0, FREE_MONTHLY_GENERATOR_QUOTA - used_this_month),
        'unlimited': False,
    }


@app.route('/api/premium/plans', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def premium_plans():
    data = request.get_json(silent=True) if request.method == 'POST' else None
    if request.method == 'POST' and (not isinstance(data, dict) or data.get('type') not in ('workout', 'meal')):
        return jsonify({'error': 'Choose workout or meal'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if request.method == 'POST':
            quota = _generator_quota_payload(db, user)
            if not quota['unlimited'] and quota['remaining'] <= 0:
                return jsonify({
                    'error': f'Free-tier monthly generation limit reached ({quota["limit"]}/{quota["limit"]} used). Upgrade to Plus for unlimited plans.',
                    'quota': quota,
                }), 403
            recommendation = db.query(Recommendation).join(
                DailyLog, Recommendation.log_id == DailyLog.log_id
            ).join(
                UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
            ).filter(
                UserProfile.user_id == user.id, Recommendation.response_json.isnot(None)
            ).order_by(Recommendation.rec_id.desc()).first()
            if not recommendation:
                return jsonify({'error': 'Complete a daily check-in before generating ideas'}), 409
            response = recommendation.response_json
            level = response.get('plan_level') if isinstance(response, dict) else None
            label = response.get('recommendation') if isinstance(response, dict) else None
            if type(level) is not int or level not in SHORT_PLANS or not isinstance(label, str) or not label:
                app.logger.error('Saved recommendation has an invalid recovery level')
                return jsonify({'error': 'Saved recommendation is unavailable; complete a new check-in'}), 409
            prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
            goals = db.query(FitnessGoal).filter_by(user_id=user.id, status='active').all()
            goal_titles = [goal.title for goal in goals]
            existing_count = db.query(GeneratedPlan).filter_by(user_id=user.id, plan_type=data['type']).count()

            if data['type'] == 'workout':
                minutes = prefs.available_minutes_per_day if prefs else 45
                if minutes < 1:
                    return jsonify({'error': 'Set a positive amount of available time first'}), 400
                requested = [item.lower() for item in (prefs.workout_preferences_json or [])] if prefs else []
                supported = {'walking', 'cycling', 'yoga'}
                supported_requested = [item for item in requested if item in supported]
                categories = {goal.category for goal in goals}

                modality_input = (data.get('modality') or '').lower() if isinstance(data, dict) else ''
                if modality_input in supported:
                    activity = modality_input
                elif 'steps' in categories and (not supported_requested or 'walking' in supported_requested):
                    activity = 'walking'
                elif supported_requested:
                    activity = supported_requested[0]
                else:
                    activity = 'walking'

                raw_dur = data.get('duration') if isinstance(data, dict) else None
                if raw_dur is not None:
                    try:
                        duration = max(10, min(int(raw_dur), 90))
                    except (TypeError, ValueError):
                        duration = min(minutes, 30)
                else:
                    duration = min(minutes, 30)
                pace = {
                    0: 'at an easy, gentle pace',
                    1: 'at a comfortable, steady pace',
                    2: 'at a comfortable pace, varying the pace if you wish',
                }[level]

                # Select diverse routine rotating through templates
                routines = WORKOUT_TEMPLATES.get(activity, {}).get(level, WORKOUT_TEMPLATES['walking'][0])
                routine = routines[existing_count % len(routines)]

                third_session = ('Session 3: choose rest or gentle movement for your recovery goal.'
                                 if 'recovery_days' in categories else
                                 f'Session 3: repeat {activity} for up to {duration} minutes {pace} if comfortable.')
                
                payload = {
                    'notes': 'General lifestyle ideas, not a medical or exercise prescription. Choose a comfortable pace and stop if uncomfortable.',
                    'goals': goal_titles,
                    'preferences': requested,
                    'minutes': duration,
                    'items': [
                        f'Session 1 ({activity.capitalize()} · {duration} min): {routine["summary"]}',
                        f'Warm-up (3-5 min): {routine["warmup"]}',
                        f'Main Workout ({duration} min): {routine["main"]}',
                        f'Cool-down & Flexibility: {routine["cooldown"]}'
                    ],
                    'routineTitle': routine['title'],
                    'modality': activity,
                    'intensityZone': routine['hr_zone'],
                    'intensity': routine['intensity'],
                    'focus': routine['focus'],
                    'warmup': routine['warmup'],
                    'mainBlock': routine['main'],
                    'cooldown': routine['cooldown'],
                }
                title = f"{routine['title']} ({activity.capitalize()} · {duration}m)"
            else:
                benign_diet_labels = {'none', 'no_restrictions', 'no_preference', 'omnivore', 'standard', 'regular', 'anything', 'normal'}
                dietary = [
                    item.lower().replace(' ', '_').replace('-', '_')
                    for item in (prefs.dietary_preferences_json or [])
                    if isinstance(item, str) and item.strip()
                ] if prefs else []
                dietary = [item for item in dietary if item not in benign_diet_labels]
                dietary_input = (data.get('dietary') or '').lower().replace(' ', '_').replace('-', '_') if isinstance(data, dict) else ''
                medical_keywords = ('allergy', 'allergic', 'nut', 'peanut', 'gluten', 'celiac', 'dairy', 'lactose', 'diabetic', 'renal', 'shellfish', 'soy', 'egg')
                has_medical_restriction = any(any(kw in item for kw in medical_keywords) for item in dietary)
                if has_medical_restriction or (dietary_input not in SUPPORTED_MEAL_STYLES and any(item not in SUPPORTED_MEAL_STYLES for item in dietary)):
                    return jsonify({'error': 'Meal ideas support high protein, high vitamins, balanced, vegetarian, and vegan styles only; medical restrictions or allergies cannot be checked safely'}), 400

                if dietary_input in SUPPORTED_MEAL_STYLES:
                    diet_type = dietary_input
                elif dietary:
                    diet_type = dietary[0]
                else:
                    diet_type = 'high_protein'

                if diet_type in GOAL_MEAL_TEMPLATES:
                    meal_sets = GOAL_MEAL_TEMPLATES[diet_type]
                else:
                    meal_sets = MEAL_TEMPLATES.get(level, MEAL_TEMPLATES[1])
                meal_set = meal_sets[existing_count % len(meal_sets)]

                payload = {
                    'notes': 'General meal ideas only. Verify every ingredient and label against your own allergies and dietary needs; this is not nutritional or medical advice.',
                    'goals': goal_titles,
                    'preferences': dietary,
                    'items': [
                        f'Breakfast: {meal_set["breakfast"]}',
                        f'Lunch: {meal_set["lunch"]}',
                        f'Recovery Snack: {meal_set["snack"]}',
                        f'Dinner: {meal_set["dinner"]}'
                    ],
                    'menuTitle': meal_set['title'],
                    'macroHighlight': meal_set['macros'],
                    'dietType': diet_type.replace('_', ' '),
                    'breakfast': meal_set['breakfast'],
                    'lunch': meal_set['lunch'],
                    'snack': meal_set['snack'],
                    'dinner': meal_set['dinner'],
                }
                title = f"{meal_set['title']} ({diet_type.replace('_', ' ').title()})"

            payload.update({'recoveryLevel': level, 'recommendationId': recommendation.rec_id,
                            'recoveryRecommendation': label})
            plan = GeneratedPlan(user_id=user.id, plan_type=data['type'], title=title, plan_payload_json=payload)
            db.add(plan)
            db.commit()
        plans = db.query(GeneratedPlan).filter_by(user_id=user.id).order_by(GeneratedPlan.plan_id.desc()).limit(50).all()
        return jsonify({
            'plans': [{'id': plan.plan_id, 'type': plan.plan_type, 'title': plan.title,
                       'details': plan.plan_payload_json} for plan in plans],
            'quota': _generator_quota_payload(db, user),
        }), 201 if request.method == 'POST' else 200
    finally:
        db.close()


@app.route('/api/premium/plans/<int:plan_id>', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def delete_premium_plan(plan_id):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        plan = db.query(GeneratedPlan).filter_by(plan_id=plan_id, user_id=user.id).first()
        if not plan:
            return jsonify({'error': 'Plan not found'}), 404
        db.delete(plan)
        db.commit()
        return jsonify({'message': 'Plan deleted successfully', 'plan_id': plan_id}), 200
    finally:
        db.close()


def _article_payload(article):
    return {
        'id': article.article_id,
        'title': article.title,
        'category': article.category,
        'summary': article.summary,
        'content': article.content_body,
        'authorName': getattr(article, 'author_name', None) or 'Healthy360 Editorial Team',
        'authorCredentials': getattr(article, 'author_credentials', None) or 'Verified Wellness Professional',
        'readTimeMinutes': getattr(article, 'read_time_minutes', None) or 6,
        'references': getattr(article, 'references_json', None) or [],
        'status': article.approval_status,
        'publishedAt': article.published_at.isoformat() if getattr(article, 'published_at', None) else None,
    }


@app.route('/api/articles', methods=['GET'])
@app.route('/api/premium/articles', methods=['GET'])
@require_auth
@require_roles('premium')
def premium_articles():
    db = SessionLocal()
    try:
        articles = db.query(EducationalArticle).filter_by(approval_status='approved').order_by(EducationalArticle.article_id.desc()).all()
        return jsonify({'articles': [_article_payload(article) for article in articles]}), 200
    finally:
        db.close()


@app.route('/api/articles/submit', methods=['POST'])
@require_auth
@require_roles('business', 'admin')
def submit_article():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Article payload must be an object'}), 400
    title = (data.get('title') or '').strip()
    category = (data.get('category') or 'recovery_pacing').strip()
    summary = (data.get('summary') or '').strip()
    content = (data.get('content') or '').strip()
    author_name = (data.get('authorName') or '').strip()
    author_credentials = (data.get('authorCredentials') or '').strip()
    if not title or not summary or not content or not author_name:
        return jsonify({'error': 'Title, authorName, summary, and content are required'}), 400
    if category not in ('sleep_science', 'recovery_pacing', 'nutrition_habits', 'cardio_training'):
        return jsonify({'error': 'Invalid category'}), 400
    refs = [str(r).strip() for r in (data.get('references') or []) if isinstance(r, str) and r.strip()]
    try:
        read_time = max(1, min(int(data.get('readTimeMinutes') or 6), 60))
    except (TypeError, ValueError):
        read_time = 6

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        is_admin = user.role == 'admin'
        article = EducationalArticle(
            author_id=user.id,
            author_name=author_name[:120],
            author_credentials=(author_credentials or 'Verified Health & Exercise Professional')[:200],
            title=title[:200],
            category=category,
            summary=summary[:500],
            content_body=content,
            read_time_minutes=read_time,
            references_json=refs,
            is_premium_only=True,
            approval_status='approved' if is_admin and data.get('publishImmediately') else 'pending',
            reviewed_by=user.id if is_admin and data.get('publishImmediately') else None,
            published_at=datetime.now(timezone.utc).replace(tzinfo=None) if is_admin and data.get('publishImmediately') else None,
        )
        db.add(article)
        db.commit()
        return jsonify({'article': _article_payload(article)}), 201
    finally:
        db.close()


@app.route('/api/products', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_products():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        is_premium = user.role == 'premium'
        products = db.query(Product).filter(Product.is_active.is_(True), Product.product_type != 'subscription').all()
        if not products:
            ensure_default_seed_data(db)
            products = db.query(Product).filter(Product.is_active.is_(True), Product.product_type != 'subscription').all()
        result = []
        for p in products:
            if p.premium_only and not is_premium:
                continue
            result.append({
                'id': p.product_id,
                'code': p.product_code,
                'type': p.product_type,
                'title': p.title,
                'description': p.description,
                'content': p.content_json,
                'price_cents': p.price_cents,
                'points_cost': _points_cost_for_product(p),
                'currency': p.currency,
                'premium_only': p.premium_only,
                'is_active': p.is_active,
                'sponsor_name': getattr(p, 'sponsor_name', None),
                'is_sponsored': bool(getattr(p, 'is_sponsored', False)),
            })
        return jsonify({'products': result}), 200
    finally:
        db.close()


@app.route('/api/products/<int:product_id>/purchase', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def purchase_product(product_id):
    data = request.get_json(silent=True) or {}
    use_points_discount = bool(data.get('usePointsDiscount')) if isinstance(data, dict) else False
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        product = db.query(Product).filter_by(product_id=product_id, is_active=True).first()
        if not product:
            return jsonify({'error': 'Product not found'}), 404
        if product.premium_only and user.role != 'premium':
            return jsonify({'error': 'Premium subscription required for this product'}), 403
        # Check if already purchased
        existing = db.query(Purchase).filter_by(user_id=user.id, product_id=product_id, status='completed').first()
        if existing:
            return jsonify({'error': 'Already purchased', 'purchase_id': existing.purchase_id}), 409

        final_amount_cents = int(product.price_cents)
        points_spent = 0
        discount_cents = 0
        if use_points_discount and final_amount_cents > 0 and (user.points_balance or 0) > 0:
            # 100 pts = SGD $1.00 (1 pt = 1 cent)
            discount_cents = min(final_amount_cents, int(user.points_balance or 0))
            points_spent = discount_cents
            final_amount_cents -= discount_cents
            _award_points(db, user, -points_spent, 'discount_redemption', f'Points discount on {product.title}')

        purchase = Purchase(
            user_id=user.id,
            product_id=product_id,
            amount_cents=final_amount_cents,
            currency=product.currency,
            status='completed',
        )
        db.add(purchase)
        db.commit()
        return jsonify({
            'purchase': {
                'id': purchase.purchase_id,
                'product_id': product_id,
                'amount_cents': purchase.amount_cents,
                'currency': purchase.currency,
                'purchased_at': purchase.purchased_at.isoformat(),
            },
            'pointsSpent': points_spent,
            'discountCents': discount_cents,
            'pointsBalance': user.points_balance,
        }), 201
    finally:
        db.close()


@app.route('/api/products/<int:product_id>/redeem', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def redeem_product_with_points(product_id):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        product = db.query(Product).filter_by(product_id=product_id, is_active=True).first()
        if not product:
            return jsonify({'error': 'Product not found'}), 404
        if product.premium_only and user.role != 'premium':
            return jsonify({'error': 'Premium subscription required for this product'}), 403
        existing = db.query(Purchase).filter_by(user_id=user.id, product_id=product_id, status='completed').first()
        if existing:
            return jsonify({'error': 'Already redeemed or purchased', 'purchase_id': existing.purchase_id}), 409
        points_needed = _points_cost_for_product(product)
        balance = int(getattr(user, 'points_balance', 0) or 0)
        if balance < points_needed:
            return jsonify({'error': f'Not enough points ({balance}/{points_needed} pts needed)'}), 400
        _award_points(db, user, -points_needed, 'perk_redemption', f'Redeemed: {product.title}')
        purchase = Purchase(
            user_id=user.id,
            product_id=product_id,
            amount_cents=0,
            currency=product.currency,
            status='completed',
        )
        db.add(purchase)
        db.commit()
        return jsonify({
            'message': f'Redeemed "{product.title}" for {points_needed} points!',
            'pointsSpent': points_needed,
            'pointsBalance': user.points_balance,
            'purchase': {
                'id': purchase.purchase_id,
                'product_id': product_id,
                'amount_cents': 0,
                'currency': purchase.currency,
                'purchased_at': purchase.purchased_at.isoformat(),
            },
        }), 201
    finally:
        db.close()


@app.route('/api/points', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_points():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        txs = db.query(PointTransaction).filter_by(user_id=user.id).order_by(PointTransaction.tx_id.desc()).limit(30).all()
        return jsonify({
            'pointsBalance': int(getattr(user, 'points_balance', 0) or 0),
            'transactions': [{
                'id': t.tx_id,
                'amount': t.amount,
                'sourceType': t.source_type,
                'description': t.description,
                'createdAt': t.created_at.isoformat() if t.created_at else None,
            } for t in txs],
        }), 200
    finally:
        db.close()


@app.route('/api/business/products', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_products():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if request.method == 'POST':
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({'error': 'Product payload must be an object'}), 400
            ptype = data.get('type')
            if ptype not in ('partner_perk', 'partner_program'):
                return jsonify({'error': 'type must be partner_perk or partner_program'}), 400
            title = (data.get('title') or '').strip()
            description = (data.get('description') or '').strip()
            if not title or not description:
                return jsonify({'error': 'title and description are required'}), 400
            try:
                price_cents = max(0, int(round(float(data.get('price', 0)) * 100)))
            except (TypeError, ValueError):
                return jsonify({'error': 'Invalid price'}), 400
            content = {
                'sponsorName': user.name,
                'partnerBadge': 'OFFICIAL PARTNER SPONSOR' if ptype == 'partner_perk' else 'VERIFIED PARTNER PROGRAM',
                'redeemCode': (data.get('redeemCode') or f'H360-{uuid.uuid4().hex[:6].upper()}').strip(),
                'validUntil': (data.get('validUntil') or '2026-12-31').strip(),
                'locations': (data.get('locations') or 'All Partner Outlets').strip(),
                'terms': (data.get('terms') or 'Present voucher code at partner checkout.').strip(),
                'notes': 'Partner offering on Healthy360. Non-clinical wellness support.',
            }
            prod = Product(
                product_code=f'partner_{uuid.uuid4().hex[:12]}',
                product_type=ptype,
                business_user_id=user.id,
                sponsor_name=user.name,
                is_sponsored=(ptype == 'partner_perk'),
                title=title[:200],
                description=description[:2000],
                content_json=content,
                price_cents=price_cents,
                currency='SGD',
                is_active=True,
                premium_only=False,
            )
            db.add(prod)
            db.commit()
            return jsonify({'item': {
                'id': prod.product_id, 'type': prod.product_type, 'title': prod.title,
                'description': prod.description, 'price': float(prod.price_cents) / 100.0,
                'sponsorName': prod.sponsor_name, 'isSponsored': prod.is_sponsored,
                'content': prod.content_json,
            }}), 201

        items = db.query(Product).filter_by(business_user_id=user.id, is_active=True).order_by(Product.product_id.desc()).all()
        return jsonify({'items': [{
            'id': p.product_id, 'type': p.product_type, 'title': p.title,
            'description': p.description, 'price': float(p.price_cents) / 100.0,
            'sponsorName': p.sponsor_name, 'isSponsored': p.is_sponsored,
            'content': p.content_json,
        } for p in items]}), 200
    finally:
        db.close()


@app.route('/api/business/products/<int:product_id>', methods=['DELETE'])
@require_auth
@require_roles('business')
def business_delete_product(product_id):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        prod = db.query(Product).filter_by(product_id=product_id, business_user_id=user.id, is_active=True).first()
        if not prod:
            return jsonify({'error': 'Store item not found'}), 404
        prod.is_active = False
        db.commit()
        return jsonify({'message': 'Store item removed'}), 200
    finally:
        db.close()


@app.route('/api/purchases', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_purchases():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        purchases = db.query(Purchase).filter_by(user_id=user.id, status='completed').join(Product).order_by(Purchase.purchased_at.desc()).all()
        return jsonify({
            'purchases': [{
                'id': p.purchase_id,
                'product': {
                    'id': p.product.product_id,
                    'code': p.product.product_code,
                    'type': p.product.product_type,
                    'title': p.product.title,
                    'description': p.product.description,
                    'content': p.product.content_json,
                    'sponsor_name': getattr(p.product, 'sponsor_name', None),
                    'is_sponsored': bool(getattr(p.product, 'is_sponsored', False)),
                },
                'amount_cents': p.amount_cents,
                'currency': p.currency,
                'purchased_at': p.purchased_at.isoformat(),
            } for p in purchases]
        }), 200
    finally:
        db.close()


@app.route('/api/premium/goal-insights', methods=['GET'])
@require_auth
@require_roles('premium')
def premium_goal_insights():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        goals = db.query(FitnessGoal).filter_by(user_id=user.id, status='active').all()
        insights = []
        for goal in goals:
            if goal.target_value <= 0:
                continue
            fraction = float(goal.current_value / goal.target_value)
            if fraction >= 1:
                suggestion = 'You have met this target. Consider maintaining it or adjusting it gradually if appropriate.'
            elif fraction < 0.5:
                suggestion = 'Progress is below halfway. If the target feels difficult, consider a smaller target or a longer timeframe.'
            else:
                suggestion = 'You are over halfway. Consider keeping the target or reviewing its timeframe.'
            insights.append({'goal': goal.title, 'progressPercent': round(fraction * 100, 1), 'suggestion': suggestion})
        return jsonify({'insights': insights}), 200
    finally:
        db.close()


@app.route('/api/goals', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def goals():
    values = None
    if request.method == 'POST':
        try:
            values = validate_goal(request.get_json(silent=True))
        except ValueError as err:
            return jsonify({'error': str(err)}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if values is not None:
            goal = FitnessGoal(user_id=user.id, **values)
            db.add(goal)
            db.flush()
            if goal.status == 'completed':
                _award_points(db, user, 100, 'goal_completed', f'Completed goal: {goal.title}', f'goal_completed:{goal.goal_id}')
            db.commit()
            return jsonify({'goal': goal_payload(goal), 'pointsBalance': user.points_balance}), 201
        return jsonify({'goals': [goal_payload(goal) for goal in db.query(FitnessGoal).filter_by(user_id=user.id).order_by(FitnessGoal.goal_id.desc()).all()]}), 200
    finally:
        db.close()


@app.route('/api/goals/<int:goal_id>', methods=['PUT', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def goal_detail(goal_id):
    values = None
    if request.method == 'PUT':
        try:
            values = validate_goal(request.get_json(silent=True))
        except ValueError as err:
            return jsonify({'error': str(err)}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        goal = db.query(FitnessGoal).filter_by(goal_id=goal_id, user_id=user.id).first()
        if not goal:
            return jsonify({'error': 'Goal not found'}), 404
        if request.method == 'DELETE':
            db.delete(goal)
            db.commit()
            return jsonify({'message': 'Goal deleted'}), 200
        for key, value in values.items():
            setattr(goal, key, value)
        points_earned = 0
        if goal.status == 'completed':
            points_earned = _award_points(db, user, 100, 'goal_completed', f'Completed goal: {goal.title}', f'goal_completed:{goal.goal_id}')
        db.commit()
        return jsonify({'goal': goal_payload(goal), 'pointsEarned': points_earned, 'pointsBalance': user.points_balance}), 200
    finally:
        db.close()


BUSINESS_MODELS = {'services': BusinessService, 'events': BusinessEvent, 'posts': BusinessPost}


@app.route('/api/business/<resource>', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_items(resource):
    model = BUSINESS_MODELS.get(resource)
    if model is None:
        return jsonify({'error': 'Unknown resource'}), 404
    values = None
    if request.method == 'POST':
        try:
            values = validate_business_item(resource, request.get_json(silent=True))
        except ValueError as err:
            return jsonify({'error': str(err)}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if values is not None:
            item = model(business_user_id=user.id, **values)
            db.add(item)
            db.commit()
            return jsonify({'item': business_payload(resource, item)}), 201
        items = db.query(model).filter_by(business_user_id=user.id).all()
        if resource == 'services':
            items = [item for item in items if item.is_active]
        return jsonify({'items': [business_payload(resource, item) for item in items]}), 200
    finally:
        db.close()


@app.route('/api/business/<resource>/<int:item_id>', methods=['PUT', 'DELETE'])
@require_auth
@require_roles('business')
def business_item(resource, item_id):
    model = BUSINESS_MODELS.get(resource)
    if model is None:
        return jsonify({'error': 'Unknown resource'}), 404
    values = None
    if request.method == 'PUT':
        try:
            values = validate_business_item(resource, request.get_json(silent=True))
        except ValueError as err:
            return jsonify({'error': str(err)}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        item = db.query(model).filter_by(business_user_id=user.id).filter(
            model.__table__.primary_key.columns.values()[0] == item_id
        ).with_for_update().first()
        if not item or (resource == 'services' and not item.is_active):
            return jsonify({'error': 'Item not found'}), 404
        if request.method == 'DELETE':
            if resource == 'services':
                item.is_active = False
            elif resource == 'events':
                if item.status != 'scheduled':
                    return jsonify({'error': 'Only scheduled events can be cancelled'}), 400
                item.status = 'cancelled'
            else:
                db.delete(item)
            if resource == 'events':
                registrations = db.query(EventRegistration).filter_by(event_id=item.event_id).all()
                db.add_all([EventNotification(event_id=item.event_id, user_id=registration.user_id,
                                             message=f'Event cancelled: {item.title}') for registration in registrations])
            db.commit()
            return jsonify({'message': 'Item removed' if resource != 'events' else 'Event cancelled'}), 200
        if resource == 'events' and item.status != 'scheduled':
            return jsonify({'error': 'Only scheduled events can be edited'}), 400
        if resource == 'events':
            registrations = db.query(EventRegistration).filter_by(event_id=item.event_id).all()
            if values['capacity'] < len(registrations):
                return jsonify({'error': 'Capacity cannot be below the number of registered attendees'}), 400
        for key, value in values.items():
            setattr(item, key, value)
        if resource == 'events':
            db.add_all([EventNotification(event_id=item.event_id, user_id=registration.user_id,
                                         message=f'Event updated: {item.title}. Check the latest details.') for registration in registrations])
        db.commit()
        return jsonify({'item': business_payload(resource, item)}), 200
    finally:
        db.close()


@app.route('/api/marketplace', methods=['GET'])
def marketplace():
    db = SessionLocal()
    try:
        auth_header = request.headers.get('Authorization', '')
        user_obj = None
        if auth_header.startswith('Bearer '):
            token_data = verify_token(auth_header.replace('Bearer ', ''))
            if token_data:
                user_obj = db.query(User).filter(User.user_id == token_data.get('sub')).first()

        my_service_ids = set()
        my_event_ids = set()
        if user_obj:
            my_service_ids = {r.service_id for r in db.query(ServiceReservation.service_id).filter_by(user_id=user_obj.id).all()}
            my_event_ids = {r.event_id for r in db.query(EventRegistration.event_id).filter_by(user_id=user_obj.id).all()}

        result = {}
        for resource, model in BUSINESS_MODELS.items():
            query = db.query(model, User.name).join(User, model.business_user_id == User.id).filter(User.is_active.is_(True))
            if resource == 'services':
                query = query.filter(BusinessService.is_active.is_(True))
                items = []
                for item, name in query.all():
                    payload = {**business_payload(resource, item), 'business': name}
                    payload['is_reserved'] = item.service_id in my_service_ids
                    items.append(payload)
                result[resource] = items
            elif resource == 'events':
                query = query.filter(BusinessEvent.status == 'scheduled', BusinessEvent.event_datetime >= datetime.now())
                items = []
                for item, name in query.all():
                    payload = {**business_payload(resource, item), 'business': name}
                    payload['is_reserved'] = item.event_id in my_event_ids
                    reg_count = db.query(EventRegistration).filter_by(event_id=item.event_id).count()
                    payload['registered_count'] = reg_count
                    payload['spots_left'] = max(0, item.capacity - reg_count)
                    payload['is_full'] = reg_count >= item.capacity
                    items.append(payload)
                result[resource] = items
            else:
                query = query.filter((BusinessPost.expires_at.is_(None)) | (BusinessPost.expires_at >= datetime.now()))
                result[resource] = [{**business_payload(resource, item), 'business': name} for item, name in query.all()]
        return jsonify(result), 200
    finally:
        db.close()


@app.route('/api/plans/public', methods=['GET'])
def public_plans():
    """Return subscription plan details for the landing page (no auth required)."""
    db = SessionLocal()
    try:
        plans = db.query(SubscriptionPlan).filter_by(is_active=True).order_by(SubscriptionPlan.plan_id).all()
        if not plans:
            ensure_default_seed_data(db)
            plans = db.query(SubscriptionPlan).filter_by(is_active=True).order_by(SubscriptionPlan.plan_id).all()
        return jsonify({
            'plans': [{
                'tierCode': plan.tier_code,
                'planName': plan.plan_name,
                'priceMonthly': float(plan.price_monthly),
                'annualPrice': 95.0,
                'annualSavings': 'Save 20%',
                'currency': plan.currency,
                'benefits': plan.benefits_json,
            } for plan in plans]
        }), 200
    finally:
        db.close()


def challenge_payload(challenge):
    return {'id': challenge.challenge_id, 'title': challenge.title, 'metric': challenge.metric_type,
            'target': challenge.target_value, 'startDate': challenge.start_date.isoformat(),
            'endDate': challenge.end_date.isoformat()}


@app.route('/api/business/events/<int:event_id>/registrations', methods=['GET'])
@require_auth
@require_roles('business')
def business_event_registrations(event_id):
    """Return the list of registered participants for a business user's event."""
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        event = db.query(BusinessEvent).filter_by(event_id=event_id, business_user_id=user.id).first()
        if not event:
            return jsonify({'error': 'Event not found'}), 404
        registrations = db.query(EventRegistration, User).join(
            User, EventRegistration.user_id == User.id
        ).filter(EventRegistration.event_id == event_id).all()
        return jsonify({
            'event': business_payload('events', event),
            'registrations': [{
                'id': reg.reg_id,
                'user': {'name': u.name, 'email': u.email},
                'registeredAt': reg.registered_at.isoformat() if hasattr(reg, 'registered_at') and reg.registered_at else None,
            } for reg, u in registrations],
            'count': len(registrations),
        }), 200
    finally:
        db.close()


@app.route('/api/business/challenges', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_challenges():
    data = request.get_json(silent=True) if request.method == 'POST' else None
    if request.method == 'POST':
        if not isinstance(data, dict):
            return jsonify({'error': 'Challenge details are required'}), 400
        title, target = data.get('title'), data.get('target')
        metric = (data.get('metric') or 'steps').strip()
        if metric not in ('steps', 'workouts', 'active_minutes', 'sleep_consistency'):
            return jsonify({'error': 'metric must be steps, workouts, active_minutes, or sleep_consistency'}), 400
        if not isinstance(title, str) or not title.strip() or len(title) > 150:
            return jsonify({'error': 'A valid title is required'}), 400
        if isinstance(target, bool) or not isinstance(target, int) or not 1 <= target <= 2000000000:
            return jsonify({'error': 'A positive target is required'}), 400
        try:
            start = date.fromisoformat(data.get('startDate', ''))
            end = date.fromisoformat(data.get('endDate', ''))
        except (ValueError, TypeError):
            return jsonify({'error': 'Valid dates are required'}), 400
        if start > end:
            return jsonify({'error': 'End date must be on or after start date'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if request.method == 'POST':
            challenge = Challenge(business_user_id=user.id, title=title.strip(), target_value=target,
                                  metric_type=metric, start_date=start, end_date=end)
            db.add(challenge)
            db.commit()
            return jsonify({'challenge': challenge_payload(challenge)}), 201
        rows = db.query(Challenge).filter_by(business_user_id=user.id).all()
        return jsonify({'challenges': [challenge_payload(row) for row in rows]}), 200
    finally:
        db.close()


@app.route('/api/challenges', methods=['GET'])
def public_challenges():
    db = SessionLocal()
    try:
        rows = db.query(Challenge, User.name).join(User, Challenge.business_user_id == User.id).filter(
            User.is_active.is_(True), Challenge.end_date >= date.today()
        ).all()
        return jsonify({'challenges': [{**challenge_payload(challenge), 'business': name} for challenge, name in rows]}), 200
    finally:
        db.close()


@app.route('/api/challenges/<int:challenge_id>/participation', methods=['POST', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def challenge_participation(challenge_id):
    data = request.get_json(silent=True) if request.method == 'POST' else None
    if request.method == 'POST' and (not isinstance(data, dict) or data.get('consent') is not True):
        return jsonify({'error': 'Explicit consent to a public pseudonymous score is required'}), 400
    db = SessionLocal()
    try:
        challenge = db.query(Challenge).filter_by(challenge_id=challenge_id).first()
        if not challenge or (request.method == 'POST' and challenge.end_date < date.today()):
            return jsonify({'error': 'Challenge is unavailable'}), 404
        user = db.query(User).filter_by(user_id=request.user_id).one()
        entry = db.query(ChallengeEntry).filter_by(challenge_id=challenge_id, user_id=user.id).first()
        if request.method == 'DELETE':
            if not entry:
                return jsonify({'error': 'Not participating'}), 404
            db.delete(entry)
            db.commit()
            return jsonify({'message': 'Participation removed'}), 200
        if entry and entry.participant_token:
            return jsonify({'error': 'Already participating'}), 409
        if not entry:
            entry = ChallengeEntry(challenge_id=challenge_id, user_id=user.id)
            db.add(entry)
        entry.participant_token = str(uuid.uuid4())
        points_earned = _award_points(db, user, 50, 'challenge_join', f'Joined challenge: {challenge.title}', f'challenge_join:{challenge_id}')
        db.commit()
        return jsonify({'participant': entry.participant_token, 'pointsEarned': points_earned, 'pointsBalance': user.points_balance}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({'error': 'Already participating'}), 409
    finally:
        db.close()


@app.route('/api/challenges/<int:challenge_id>/leaderboard', methods=['GET'])
def challenge_leaderboard(challenge_id):
    db = SessionLocal()
    try:
        challenge = db.query(Challenge).filter_by(challenge_id=challenge_id).first()
        if not challenge:
            return jsonify({'error': 'Challenge not found'}), 404

        auth_header = request.headers.get('Authorization', '')
        current_user_pk = None
        if auth_header.startswith('Bearer '):
            token_data = verify_token(auth_header.replace('Bearer ', ''))
            if token_data:
                me = db.query(User).filter(User.user_id == token_data.get('sub')).first()
                if me:
                    current_user_pk = me.id

        entries = db.query(ChallengeEntry, UserProfile, User).join(
            UserProfile, UserProfile.user_id == ChallengeEntry.user_id
        ).join(
            User, User.id == UserProfile.user_id
        ).filter(ChallengeEntry.challenge_id == challenge_id, ChallengeEntry.participant_token.isnot(None)).all()

        rows = []
        metric = challenge.metric_type or 'steps'
        for entry, profile, u in entries:
            if metric == 'workouts':
                score = db.query(ActivityLog).filter(
                    ActivityLog.pseudonym_token == profile.pseudonym_token,
                    ActivityLog.activity_date >= challenge.start_date,
                    ActivityLog.activity_date <= challenge.end_date,
                ).count()
            elif metric == 'active_minutes':
                acts = db.query(ActivityLog.duration_minutes).filter(
                    ActivityLog.pseudonym_token == profile.pseudonym_token,
                    ActivityLog.activity_date >= challenge.start_date,
                    ActivityLog.activity_date <= challenge.end_date,
                ).all()
                score = sum(int(d or 0) for (d,) in acts)
            elif metric == 'sleep_consistency':
                daily_sleep = db.query(DailyLog.date, func.max(DailyLog.sleep)).filter(
                    DailyLog.pseudonym_token == profile.pseudonym_token,
                    DailyLog.is_simulated.is_(False),
                    DailyLog.date >= challenge.start_date.isoformat(),
                    DailyLog.date <= challenge.end_date.isoformat(),
                    DailyLog.sleep.isnot(None),
                ).group_by(DailyLog.date).all()
                score = sum(1 for _, sl in daily_sleep if sl is not None and float(sl) >= 7.0)
            else:
                daily = db.query(DailyLog.date, func.max(DailyLog.steps)).filter(
                    DailyLog.pseudonym_token == profile.pseudonym_token,
                    DailyLog.is_simulated.is_(False),
                    DailyLog.date >= challenge.start_date.isoformat(),
                    DailyLog.date <= challenge.end_date.isoformat(),
                    DailyLog.steps.isnot(None),
                ).group_by(DailyLog.date).all()
                score = sum(max(0, min(20000, int(steps))) for _, steps in daily)

            if current_user_pk is not None and u.id == current_user_pk and score >= int(challenge.target_value or 1):
                _award_points(db, u, 150, 'challenge_complete', f'Completed challenge: {challenge.title}', f'challenge_complete:{challenge_id}')
                db.commit()

            first_name = (
                u.name.strip().split()[0]
                if u.name and u.name.strip()
                else (profile.display_name.strip().split()[0] if profile.display_name and profile.display_name.strip() else 'Member')
            )
            rows.append({'participant': first_name, 'score': score, '_uid': u.id})

        note_map = {
            'steps': 'Scores use non-simulated logs, capped at 20,000 steps per day.',
            'workouts': 'Scores count logged workout sessions during the challenge period.',
            'active_minutes': 'Scores sum active workout minutes logged during the challenge period.',
            'sleep_consistency': 'Scores count nights with 7.0+ hours of sleep logged.',
        }
        rows.sort(key=lambda item: (-item['score'], item['participant']))
        current_user_rank = None
        standings = []
        for idx, row in enumerate(rows):
            if current_user_pk is not None and row['_uid'] == current_user_pk:
                current_user_rank = idx + 1
            standings.append({'participant': row['participant'], 'score': row['score']})

        return jsonify({
            'challenge': challenge_payload(challenge),
            'standings': standings,
            'currentUserRank': current_user_rank,
            'note': note_map.get(metric, note_map['steps']),
        }), 200
    finally:
        db.close()


@app.route('/api/business/cohort', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_cohort():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).with_for_update().one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        if not cohort and request.method == 'POST':
            cohort = Cohort(business_user_id=user.id, cohort_name='Opt-in activity cohort')
            db.add(cohort)
            db.commit()
        return jsonify({'cohort': {'id': cohort.cohort_id, 'name': cohort.cohort_name} if cohort else None}), 200
    finally:
        db.close()


@app.route('/api/cohorts', methods=['GET'])
def public_cohorts():
    db = SessionLocal()
    try:
        rows = db.query(Cohort, User.name).join(User, Cohort.business_user_id == User.id).filter(User.is_active.is_(True)).all()
        return jsonify({'cohorts': [{'id': cohort.cohort_id, 'name': cohort.cohort_name, 'business': name} for cohort, name in rows]}), 200
    finally:
        db.close()


@app.route('/api/cohorts/<int:cohort_id>/participation', methods=['POST', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def cohort_participation(cohort_id):
    data = request.get_json(silent=True) if request.method == 'POST' else None
    if request.method == 'POST' and (not isinstance(data, dict) or data.get('consent') is not True):
        return jsonify({'error': 'Explicit consent to aggregate sharing is required'}), 400
    db = SessionLocal()
    try:
        cohort = db.query(Cohort).filter_by(cohort_id=cohort_id).first()
        if not cohort:
            return jsonify({'error': 'Cohort not found'}), 404
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        member = db.query(CohortMember).filter_by(cohort_id=cohort_id, pseudonym_token=profile.pseudonym_token).first()
        if request.method == 'POST':
            if member:
                return jsonify({'error': 'Already participating'}), 409
            db.add(CohortMember(cohort_id=cohort_id, pseudonym_token=profile.pseudonym_token))
        else:
            if not member:
                return jsonify({'error': 'Not participating'}), 404
            db.delete(member)
        db.add(Consent(user_id=user.id, consent_type='cohort_anonymized_sharing',
                       policy_version=f'c{cohort_id}:v1', is_granted=request.method == 'POST',
                       revoked_at=datetime.now(timezone.utc).replace(tzinfo=None) if request.method == 'DELETE' else None))
        db.commit()
        return jsonify({'message': 'Participation saved' if request.method == 'POST' else 'Participation removed'}), 200
    except IntegrityError:
        db.rollback()
        return jsonify({'error': 'Already participating'}), 409
    finally:
        db.close()


@app.route('/api/business/analytics', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        if not cohort:
            return jsonify({'error': 'Enable an opt-in cohort first'}), 404
        today = date.today()
        cutoff = (today - timedelta(days=29)).isoformat()
        rows = db.query(DailyLog).join(CohortMember, DailyLog.pseudonym_token == CohortMember.pseudonym_token).filter(
            CohortMember.cohort_id == cohort.cohort_id, DailyLog.is_simulated.is_(False),
            DailyLog.date >= cutoff, DailyLog.date <= today.isoformat(),
        ).order_by(DailyLog.log_id).all()
        daily = {}
        for log in rows:
            key = (log.pseudonym_token, log.date)
            values = daily.setdefault(key, {})
            if log.steps is not None:
                values['steps'] = log.steps
            if log.sleep is not None:
                values['sleep'] = log.sleep
        metrics = {}
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                metrics[field] = {'contributors': len(by_member), 'average': round(sum(averages) / len(averages), 1)}
            else:
                metrics[field] = None
        dates = sorted({log_date for _, log_date in daily})
        trend = []
        for log_date in dates:
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                trend.append({'date': log_date, 'contributors': len(values), 'averageSteps': round(sum(values) / len(values), 1)})
        return jsonify({'metrics': metrics, 'stepsTrend': trend,
                        'note': 'Opt-in aggregates only; each displayed value has at least five contributors. Simulated data is excluded. Thresholding alone does not guarantee anonymity.'}), 200
    finally:
        db.close()


@app.route('/api/business/analytics/export/csv', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics_export_csv():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        if not cohort:
            return jsonify({'error': 'Enable an opt-in cohort first'}), 404
        today = date.today()
        cutoff = (today - timedelta(days=29)).isoformat()
        rows = db.query(DailyLog).join(CohortMember, DailyLog.pseudonym_token == CohortMember.pseudonym_token).filter(
            CohortMember.cohort_id == cohort.cohort_id, DailyLog.is_simulated.is_(False),
            DailyLog.date >= cutoff, DailyLog.date <= today.isoformat(),
        ).order_by(DailyLog.log_id).all()
        daily = {}
        for log in rows:
            key = (log.pseudonym_token, log.date)
            values = daily.setdefault(key, {})
            if log.steps is not None:
                values['steps'] = log.steps
            if log.sleep is not None:
                values['sleep'] = log.sleep

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Cohort Analytics Export', f'Generated: {datetime.now().isoformat()}', 'Non-clinical lifestyle guidance only - Not medical advice'])
        writer.writerow([])
        writer.writerow(['Metric', 'Contributors', 'Average', 'Status'])
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                avg = round(sum(averages) / len(averages), 1)
                writer.writerow([field.title(), len(by_member), avg, 'Sufficient contributors'])
            else:
                writer.writerow([field.title(), len(by_member), '', 'Suppressed (< 5 contributors)'])
        writer.writerow([])
        writer.writerow(['Date', 'Contributors', 'Average Steps', 'Status'])
        dates = sorted({log_date for _, log_date in daily})
        for log_date in dates:
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                writer.writerow([log_date, len(values), round(sum(values) / len(values), 1), 'Sufficient contributors'])
            else:
                writer.writerow([log_date, len(values), '', 'Suppressed (< 5 contributors)'])

        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'cohort_analytics_{today.isoformat()}.csv'
        )
    finally:
        db.close()


@app.route('/api/business/analytics/export/pdf', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics_export_pdf():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        cohort = db.query(Cohort).filter_by(business_user_id=user.id).order_by(Cohort.cohort_id).first()
        if not cohort:
            return jsonify({'error': 'Enable an opt-in cohort first'}), 404
        today = date.today()
        cutoff = (today - timedelta(days=29)).isoformat()
        rows = db.query(DailyLog).join(CohortMember, DailyLog.pseudonym_token == CohortMember.pseudonym_token).filter(
            CohortMember.cohort_id == cohort.cohort_id, DailyLog.is_simulated.is_(False),
            DailyLog.date >= cutoff, DailyLog.date <= today.isoformat(),
        ).order_by(DailyLog.log_id).all()
        daily = {}
        for log in rows:
            key = (log.pseudonym_token, log.date)
            values = daily.setdefault(key, {})
            if log.steps is not None:
                values['steps'] = log.steps
            if log.sleep is not None:
                values['sleep'] = log.sleep

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []

        elements.append(Paragraph('Healthy360 Cohort Analytics Report', styles['Title']))
        elements.append(Paragraph(f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', styles['Normal']))
        elements.append(Paragraph('Non-clinical lifestyle guidance only - Not medical advice', styles['Italic']))
        elements.append(Spacer(1, 12))

        metrics_data = [['Metric', 'Contributors', 'Average', 'Status']]
        for field in ('steps', 'sleep'):
            by_member = {}
            for (token, _), values in daily.items():
                if field in values:
                    by_member.setdefault(token, []).append(values[field])
            if len(by_member) >= 5:
                averages = [sum(values) / len(values) for values in by_member.values()]
                avg = round(sum(averages) / len(averages), 1)
                metrics_data.append([field.title(), str(len(by_member)), str(avg), 'Sufficient contributors'])
            else:
                metrics_data.append([field.title(), str(len(by_member)), '', 'Suppressed (< 5 contributors)'])

        metrics_table = Table(metrics_data, colWidths=[120, 100, 100, 180])
        metrics_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        elements.append(Paragraph('Aggregate Metrics (30-day window)', styles['Heading2']))
        elements.append(metrics_table)
        elements.append(Spacer(1, 12))

        trend_data = [['Date', 'Contributors', 'Average Steps', 'Status']]
        dates = sorted({log_date for _, log_date in daily})
        for log_date in dates:
            values = [values['steps'] for (_, day), values in daily.items() if day == log_date and 'steps' in values]
            if len(values) >= 5:
                trend_data.append([log_date, str(len(values)), str(round(sum(values) / len(values), 1)), 'Sufficient contributors'])
            else:
                trend_data.append([log_date, str(len(values)), '', 'Suppressed (< 5 contributors)'])

        trend_table = Table(trend_data, colWidths=[100, 100, 100, 200])
        trend_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        elements.append(Paragraph('Daily Step Trend (30-day window)', styles['Heading2']))
        elements.append(trend_table)
        elements.append(Spacer(1, 12))
        elements.append(Paragraph('Note: Opt-in aggregates only; each displayed value has at least five contributors. Simulated data is excluded. Thresholding alone does not guarantee anonymity.', styles['Italic']))

        doc.build(elements)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f'cohort_analytics_{today.isoformat()}.pdf'
        )
    finally:
        db.close()


@app.route('/api/feedback/public', methods=['GET'])
@app.route('/api/public-feedback', methods=['GET'])
def public_feedback():
    db = SessionLocal()
    try:
        rows = db.query(Feedback).filter_by(is_public_featured=True).order_by(Feedback.feedback_id.desc()).limit(50).all()
        return jsonify({'feedback': [{
            'id': row.feedback_id, 'clarity': row.clarity_score, 'trust': row.trust_score,
            'comment': row.comment_text,
        } for row in rows]}), 200
    finally:
        db.close()


@app.route('/api/feedback', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def submit_feedback():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Feedback must be an object'}), 400
    for key in ('clarity', 'trust'):
        score = data.get(key)
        if score is not None and (isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5):
            return jsonify({'error': f'{key} must be between 1 and 5'}), 400
    comment = data.get('comment', '')
    public = data.get('public', False)
    rec_id = data.get('recommendation_id')
    adherence = data.get('adherence')
    if not isinstance(comment, str) or len(comment) > 1000 or not isinstance(public, bool):
        return jsonify({'error': 'Invalid feedback'}), 400
    if rec_id is not None and (isinstance(rec_id, bool) or not isinstance(rec_id, int) or rec_id < 1):
        return jsonify({'error': 'Invalid recommendation ID'}), 400
    if adherence is not None and (adherence not in ('completed', 'skipped') or rec_id is None):
        return jsonify({'error': 'Invalid adherence selection'}), 400
    has_feedback = bool(data.get('clarity') or data.get('trust') or comment.strip())
    if not has_feedback and (adherence is None or public):
        return jsonify({'error': 'Provide feedback before submitting'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if rec_id is not None:
            recommendation = db.query(Recommendation).join(DailyLog).join(
                UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
            ).filter(Recommendation.rec_id == rec_id, UserProfile.user_id == user.id).first()
            if not recommendation:
                return jsonify({'error': 'Recommendation not found'}), 404
            if adherence is not None:
                recommendation.adherence_status = adherence
        if has_feedback:
            db.add(Feedback(user_id=user.id, rec_id=rec_id, clarity_score=data.get('clarity'), trust_score=data.get('trust'),
                            comment_text=comment.strip() or None, is_public_featured=public))
        db.commit()
        return jsonify({'message': 'Feedback saved'}), 201
    finally:
        db.close()


@app.route('/api/marketplace/<resource>/<int:item_id>/reserve', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def reserve_marketplace_item(resource, item_id):
    if resource not in ('services', 'events'):
        return jsonify({'error': 'Unknown resource'}), 404
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if resource == 'services':
            item = db.query(BusinessService).filter_by(service_id=item_id, is_active=True).with_for_update().first()
            if not item:
                return jsonify({'error': 'Service not available'}), 404
            reservation = ServiceReservation(service_id=item_id, user_id=user.id)
        else:
            item = db.query(BusinessEvent).filter_by(event_id=item_id, status='scheduled').with_for_update().first()
            if not item or item.event_datetime < datetime.now():
                return jsonify({'error': 'Event not available'}), 404
            if db.query(EventRegistration).filter_by(event_id=item_id).count() >= item.capacity:
                return jsonify({'error': 'Event is full'}), 409
            reservation = EventRegistration(event_id=item_id, user_id=user.id)
        db.add(reservation)
        db.commit()
        return jsonify({'message': 'Reservation recorded'}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({'error': 'Already reserved'}), 409
    finally:
        db.close()


@app.route('/api/marketplace/<resource>/<int:item_id>/cancel', methods=['POST'])
@app.route('/api/marketplace/<resource>/<int:item_id>/reserve', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def cancel_marketplace_item(resource, item_id):
    if resource not in ('services', 'events'):
        return jsonify({'error': 'Unknown resource'}), 404
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        if resource == 'services':
            item = db.query(ServiceReservation).filter_by(service_id=item_id, user_id=user.id).first()
            if not item:
                return jsonify({'error': 'No active reservation found for this service'}), 404
            db.delete(item)
        else:
            item = db.query(EventRegistration).filter_by(event_id=item_id, user_id=user.id).first()
            if not item:
                return jsonify({'error': 'No active registration found for this event'}), 404
            db.delete(item)
        db.commit()
        return jsonify({'message': 'Reservation cancelled successfully'}), 200
    finally:
        db.close()


@app.route('/api/event-notifications', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def event_notifications():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        notices = db.query(EventNotification, BusinessEvent).join(
            BusinessEvent, EventNotification.event_id == BusinessEvent.event_id
        ).filter(EventNotification.user_id == user.id).order_by(EventNotification.notification_id.desc()).all()
        return jsonify({'notifications': [
            {'id': notice.notification_id, 'message': notice.message,
             'event': business_payload('events', event)} for notice, event in notices
        ]}), 200
    finally:
        db.close()


@app.route('/api/wearable/sync', methods=['POST'])
@app.route('/api/simulated-wearable-sync', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def simulated_wearable_sync():
    """Dev/test-only simulated device sync.

    Retained to exercise the PDPA exclusion guardrail (simulated logs must never
    count toward cohort analytics or challenge leaderboards). It now runs a
    realistic sample through the real XGBoost + SHAP pipeline and tags the row
    ``is_simulated=True``, rather than inserting fixed placeholder metrics.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).one()
        sample = {
            'sleep': profile.target_sleep_hours or 7.0,
            'heartRate': profile.baseline_resting_hr or 70,
            'steps': profile.baseline_steps or 7500,
            'fatigue': profile.baseline_fatigue or 4,
        }
        result = service.recommend(sample)
        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token,
            date=datetime.now().date().isoformat(),
            source='wearable_sync', is_simulated=True,
            sleep=sample['sleep'], heart_rate=sample['heartRate'],
            steps=sample['steps'], fatigue=sample['fatigue'],
            was_imputed=bool(result['imputed_features']),
        )
        db.add(log_entry)
        db.flush()
        db.add(Recommendation(
            log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
            confidence_score=None, shap_factors_json=result['shap_factors'],
            rationale_text=result['explanation'], what_if_text=result['what_if'],
            response_json=result, adherence_status='pending',
            inference_latency_ms=round(result['latency_ms']),
        ))
        db.commit()
        return jsonify({'message': 'Simulated wearable data imported; no device was connected.'}), 201
    finally:
        db.close()


def _parse_import_rows(req, raw):
    """Parse an import request body into a list of metric dicts.

    Accepts either a JSON array (or {"logs": [...]}) of dated metric objects,
    or a CSV body with a header row of date,sleep,heartRate,steps,fatigue.
    Returns None when the body cannot be interpreted as either format.
    """
    is_csv = req.mimetype == 'text/csv' or raw.lstrip()[:4].lower() == 'date'
    if is_csv:
        reader = csv.DictReader(io.StringIO(raw))
        rows = []
        for row in reader:
            normalized = {}
            for key, value in row.items():
                if key is None:
                    continue
                k = key.strip().lower()
                if k == 'heart_rate':
                    k = 'heartrate'
                normalized[k] = (value or '').strip()
            rows.append({
                'date': normalized.get('date', ''),
                'sleep': normalized.get('sleep', ''),
                'heartRate': normalized.get('heartrate', ''),
                'steps': normalized.get('steps', ''),
                'fatigue': normalized.get('fatigue', ''),
            })
        return rows

    payload = req.get_json(silent=True)
    if isinstance(payload, dict) and isinstance(payload.get('logs'), list):
        return payload['logs']
    if isinstance(payload, list):
        return payload
    return None


@app.route('/api/import-logs', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def import_logs():
    """Import dated lifestyle logs (JSON array or CSV) through the real pipeline.

    Each row is scored by the actual XGBoost + SHAP recommendation service and
    persisted as a DailyLog + Recommendation, mirroring /api/log-metrics. Rows
    are idempotent: an existing log for the same date is updated in place.
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = (
            db.query(UserProfile)
            .join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == request.user_id)
            .first()
        )
        if not profile:
            return jsonify({'error': 'User not found'}), 404

        raw = request.get_data(as_text=True)
        rows = _parse_import_rows(request, raw)
        if rows is None:
            return jsonify({'error': 'Provide a JSON array of logs or a CSV body with header date,sleep,heartRate,steps,fatigue'}), 400
        if not rows:
            return jsonify({'error': 'No log rows to import'}), 400
        if len(rows) > 500:
            return jsonify({'error': 'Import is limited to 500 rows per request'}), 400

        imported = updated = skipped = 0
        errors = []
        today = datetime.now().strftime('%Y-%m-%d')

        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                skipped += 1
                errors.append({'row': index + 1, 'error': 'row is not an object'})
                continue

            metrics = {}
            for key in ('sleep', 'heartRate', 'steps', 'fatigue'):
                val = row.get(key)
                if val not in (None, ''):
                    metrics[key] = val
            if not metrics:
                skipped += 1
                errors.append({'row': index + 1, 'error': 'no metrics provided'})
                continue

            log_date = row.get('date') or today
            if not isinstance(log_date, str) or len(log_date) < 10:
                skipped += 1
                errors.append({'row': index + 1, 'error': f'invalid date {log_date!r}'})
                continue

            try:
                result = service.recommend(metrics)
            except InvalidMetricError as err:
                skipped += 1
                errors.append({'row': index + 1, 'error': str(err)})
                continue

            existing = (
                db.query(DailyLog)
                .filter(DailyLog.pseudonym_token == profile.pseudonym_token,
                        DailyLog.date == log_date[:10])
                .first()
            )
            if existing:
                existing.sleep = metrics.get('sleep')
                existing.heart_rate = metrics.get('heartRate')
                existing.steps = metrics.get('steps')
                existing.fatigue = metrics.get('fatigue')
                existing.source = 'import'
                existing.is_simulated = False
                existing.was_imputed = bool(result['imputed_features'])
                rec = db.query(Recommendation).filter_by(log_id=existing.log_id).first()
                if rec:
                    rec.predicted_plan = SHORT_PLANS[result['plan_level']]
                    rec.shap_factors_json = result['shap_factors']
                    rec.rationale_text = result['explanation']
                    rec.what_if_text = result['what_if']
                    rec.response_json = result
                    rec.inference_latency_ms = round(result['latency_ms'])
                else:
                    db.add(Recommendation(
                        log_id=existing.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
                        confidence_score=None, shap_factors_json=result['shap_factors'],
                        rationale_text=result['explanation'], what_if_text=result['what_if'],
                        response_json=result, adherence_status='pending',
                        inference_latency_ms=round(result['latency_ms']),
                    ))
                updated += 1
            else:
                log_entry = DailyLog(
                    pseudonym_token=profile.pseudonym_token,
                    date=log_date[:10],
                    was_imputed=bool(result['imputed_features']),
                    sleep=float(metrics['sleep']) if metrics.get('sleep') not in (None, '') else None,
                    heart_rate=float(metrics['heartRate']) if metrics.get('heartRate') not in (None, '') else None,
                    steps=float(metrics['steps']) if metrics.get('steps') not in (None, '') else None,
                    fatigue=float(metrics['fatigue']) if metrics.get('fatigue') not in (None, '') else None,
                    source='import',
                    is_simulated=False,
                )
                db.add(log_entry)
                db.flush()
                db.add(Recommendation(
                    log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
                    confidence_score=None, shap_factors_json=result['shap_factors'],
                    rationale_text=result['explanation'], what_if_text=result['what_if'],
                    response_json=result, adherence_status='pending',
                    inference_latency_ms=round(result['latency_ms']),
                ))
                imported += 1

        db.commit()
        return jsonify({'project_id': 'CSIT-26-S4-03', 'imported': imported, 'updated': updated,
                        'skipped': skipped, 'errors': errors}), 200
    except Exception:
        db.rollback()
        app.logger.exception('Could not import logs')
        return jsonify({'error': 'Could not import logs'}), 500
    finally:
        db.close()


@app.route('/api/password-reset', methods=['POST'])
def password_reset():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('email'), str):
        return jsonify({'error': 'Email is required'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == data['email'],
                                     User.role.in_((*MEMBER_ROLES, 'business')),
                                     User.is_active.is_(True)).first()
        if not user:
            # Don't reveal if account exists
            return jsonify({'message': 'If the email is registered, a reset token has been generated.'}), 200
        token = secrets.token_urlsafe(32)
        user.reset_token_hash = hashlib.sha256(token.encode()).hexdigest()
        user.reset_token_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=15)
        db.commit()
        # In production, email the token. For now, return it for testing.
        return jsonify({'token': token, 'message': 'Reset token generated. In production, this would be emailed.'}), 200
    finally:
        db.close()


@app.route('/api/password-reset/confirm', methods=['POST'])
def password_reset_confirm():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('email', 'token', 'password')):
        return jsonify({'error': 'Email, token and password are required'}), 400
    if len(data['password']) < 6:
        return jsonify({'error': 'Password must be at least 6 characters'}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == data['email'],
                                     User.role.in_((*MEMBER_ROLES, 'business')),
                                     User.is_active.is_(True)).first()
        token_hash = hashlib.sha256(data['token'].encode()).hexdigest()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if (not user or not user.reset_token_hash or not user.reset_token_expires_at
                or user.reset_token_expires_at <= now or not hmac.compare_digest(user.reset_token_hash, token_hash)):
            return jsonify({'error': 'Invalid or expired reset token'}), 400
        user.password_hash = hash_password(data['password'])
        user.session_version += 1
        user.reset_token_hash = None
        user.reset_token_expires_at = None
        db.commit()
        return jsonify({'message': 'Password changed'}), 200
    finally:
        db.close()


@app.route('/api/dev/password-reset', methods=['POST'])
def dev_password_reset():
    if os.getenv('DEV_SIMULATED_RESET') != '1' or request.remote_addr not in ('127.0.0.1', '::1'):
        return jsonify({'error': 'Simulated password reset is unavailable'}), 404
    return password_reset()


@app.route('/api/dev/password-reset/confirm', methods=['POST'])
def dev_password_reset_confirm():
    if os.getenv('DEV_SIMULATED_RESET') != '1' or request.remote_addr not in ('127.0.0.1', '::1'):
        return jsonify({'error': 'Simulated password reset is unavailable'}), 404
    return password_reset_confirm()


@app.route('/api/log-metrics', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def log_metrics():
    db = SessionLocal()
    try:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({'error': 'Request body must be a JSON object'}), 400

        profile = (
            db.query(UserProfile)
            .join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == request.user_id)
            .first()
        )
        if not profile:
            return jsonify({'error': 'User not found'}), 404

        # Closed-loop: Look for user's logged workout from yesterday/past 48 hours to compute training load
        yesterday_workout = None
        last_activity = (
            db.query(ActivityLog)
            .filter_by(pseudonym_token=profile.pseudonym_token)
            .order_by(ActivityLog.activity_date.desc(), ActivityLog.activity_id.desc())
            .first()
        )
        if last_activity and last_activity.notes and last_activity.notes.startswith('{'):
            try:
                parsed_act = json.loads(last_activity.notes)
                if isinstance(parsed_act, dict) and ('rpe_score' in parsed_act or 'training_load' in parsed_act):
                    rpe_val = parsed_act.get('rpe_score', 6) or 6
                    dur_val = last_activity.duration_minutes or 30
                    yesterday_workout = {
                        'title': last_activity.title,
                        'duration_minutes': dur_val,
                        'rpe_score': rpe_val,
                        'training_load': parsed_act.get('training_load') or (dur_val * rpe_val),
                        'workout_type': parsed_act.get('workout_type', 'workout'),
                        'adherence_status': parsed_act.get('adherence_status', 'completed')
                    }
            except Exception:
                pass

        try:
            result = service.recommend(payload, yesterday_workout=yesterday_workout)
        except InvalidMetricError as err:
            return jsonify({'error': str(err)}), 400

        opt_weight = None
        if payload.get('weightKg') not in (None, ''):
            try:
                w_val = round(float(payload['weightKg']), 1)
                if not 30.0 <= w_val <= 250.0:
                    return jsonify({'error': 'Weight must be between 30.0 and 250.0 kg'}), 400
                opt_weight = w_val
                profile.weight_kg = w_val
            except (TypeError, ValueError):
                return jsonify({'error': 'Weight must be a valid number'}), 400

        opt_calories = None
        if payload.get('calorieIntake') not in (None, ''):
            try:
                c_val = int(round(float(payload['calorieIntake'])))
                if not 500 <= c_val <= 10000:
                    return jsonify({'error': 'Daily calorie intake must be between 500 and 10,000 kcal'}), 400
                opt_calories = c_val
            except (TypeError, ValueError):
                return jsonify({'error': 'Daily calorie intake must be a whole number'}), 400

        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token,
            date=payload.get('date', datetime.now().strftime('%Y-%m-%d')),
            was_imputed=bool(result['imputed_features']),
            sleep=float(payload['sleep']) if payload.get('sleep') not in (None, '') else None,
            heart_rate=float(payload['heartRate']) if payload.get('heartRate') not in (None, '') else None,
            steps=float(payload['steps']) if payload.get('steps') not in (None, '') else None,
            fatigue=float(payload['fatigue']) if payload.get('fatigue') not in (None, '') else None,
            weight_kg=opt_weight,
            calories_intake=opt_calories,
        )
        db.add(log_entry)
        db.flush()
        recommendation = Recommendation(
            log_id=log_entry.log_id, predicted_plan=SHORT_PLANS[result['plan_level']],
            confidence_score=None, shap_factors_json=result['shap_factors'],
            rationale_text=result['explanation'], what_if_text=result['what_if'],
            response_json=result, inference_latency_ms=round(result['latency_ms']),
        )
        db.add(recommendation)
        db.flush()
        recommendation_id = recommendation.rec_id

        # Award daily check-in points & sync Fitness Goals automatically
        user_obj = db.query(User).filter_by(id=profile.user_id).one()
        pts_earned = _award_points(db, user_obj, 15, 'daily_checkin', f'Daily check-in ({log_entry.date})', f'checkin:{log_entry.date}')
        completed_goals = []
        goals_updated = 0
        for g in db.query(FitnessGoal).filter_by(user_id=user_obj.id, status='active').all():
            updated = False
            if g.category == 'steps' and log_entry.steps is not None:
                g.current_value = Decimal(str(int(log_entry.steps)))
                updated = True
            elif g.category in ('sleep', 'sleep_hours') and log_entry.sleep is not None:
                g.current_value = Decimal(str(round(float(log_entry.sleep), 1)))
                updated = True
            if updated:
                goals_updated += 1
                if g.current_value >= g.target_value:
                    g.status = 'completed'
                    pts_earned += _award_points(db, user_obj, 100, 'goal_completed', f'Completed goal: {g.title}', f'goal_completed:{g.goal_id}')
                    completed_goals.append(g.title)

        db.commit()

        return jsonify({
            'project_id': 'CSIT-26-S4-03',
            **result,
            'recommendation_id': recommendation_id,
            'adherence': 'pending',
            'pointsEarned': pts_earned,
            'pointsBalance': int(getattr(user_obj, 'points_balance', 0) or 0),
            'goalsUpdated': goals_updated,
            'completedGoals': completed_goals,
        }), 200
    except Exception:
        db.rollback()
        app.logger.exception('Could not save daily metrics')
        return jsonify({'error': 'Could not save daily metrics'}), 500
    finally:
        db.close()


@app.route('/api/recommendations/latest', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def latest_recommendation():
    db = SessionLocal()
    try:
        row = db.query(Recommendation).join(DailyLog, Recommendation.log_id == DailyLog.log_id).join(
            UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
        ).join(User, UserProfile.user_id == User.id).filter(
            User.user_id == request.user_id, Recommendation.response_json.isnot(None)
        ).order_by(Recommendation.rec_id.desc()).first()
        if not row:
            return jsonify({'recommendation': None}), 200
        result = row.response_json
        metrics = {factor['key']: factor['value'] for factor in result['shap_factors']}
        return jsonify({'recommendation': {**result, 'metrics': metrics, 'recommendation_id': row.rec_id,
                                           'adherence': row.adherence_status}}), 200
    finally:
        db.close()


@app.route('/api/trends', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_trends():
    db = SessionLocal()
    try:
        cutoff = (datetime.now().date() - timedelta(days=29)).strftime('%Y-%m-%d')
        logs = (
            db.query(DailyLog)
            .join(UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token)
            .join(User, UserProfile.user_id == User.id)
            .filter(User.user_id == request.user_id, DailyLog.date >= cutoff)
            .order_by(DailyLog.date.desc())
            .all()
        )
        logs_payload = []
        for log in logs:
            entry = {
                'date': log.date,
                'sleep': log.sleep,
                'heartRate': log.heart_rate,
                'steps': log.steps,
                'fatigue': log.fatigue,
                'source': log.source,
                'is_simulated': log.is_simulated,
            }
            if log.weight_kg is not None:
                entry['weightKg'] = log.weight_kg
            if log.calories_intake is not None:
                entry['calorieIntake'] = log.calories_intake
            logs_payload.append(entry)
        return jsonify({'logs': logs_payload}), 200
    finally:
        db.close()


@app.route('/api/metabolic/summary', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def metabolic_summary():
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).first()
        if not profile:
            return jsonify({'error': 'Profile not found'}), 404
        cutoff_logs = (datetime.now().date() - timedelta(days=20)).strftime('%Y-%m-%d')
        cutoff_acts = datetime.now().date() - timedelta(days=6)
        logs = (
            db.query(DailyLog)
            .filter(DailyLog.pseudonym_token == profile.pseudonym_token, DailyLog.date >= cutoff_logs)
            .order_by(DailyLog.date.desc())
            .all()
        )
        acts = (
            db.query(ActivityLog)
            .filter(ActivityLog.pseudonym_token == profile.pseudonym_token, ActivityLog.activity_date >= cutoff_acts)
            .all()
        )
        summary = calculate_daily_metabolic_summary(profile, logs, acts)
        return jsonify(summary), 200
    finally:
        db.close()


@app.route('/api/metabolic/solve-target', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def metabolic_solve_target():
    payload = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=request.user_id).one()
        profile = db.query(UserProfile).filter_by(user_id=user.id).first()
        latest_rec = (
            db.query(Recommendation)
            .join(DailyLog, Recommendation.log_id == DailyLog.log_id)
            .filter(DailyLog.pseudonym_token == profile.pseudonym_token, Recommendation.response_json.isnot(None))
            .order_by(Recommendation.rec_id.desc())
            .first()
        ) if profile else None
        plan_level = None
        if latest_rec and isinstance(latest_rec.response_json, dict):
            plan_level = latest_rec.response_json.get('plan_level')

        modality = str(payload.get('modality') or 'running')
        target_calories = float(payload.get('target_calories') or 300)
        duration_minutes = float(payload.get('duration_minutes') or 30)
        incline_pct = float(payload.get('incline_pct') or 0.0)

        solution = solve_workout_target(
            modality=modality,
            target_calories=target_calories,
            duration_minutes=duration_minutes,
            incline_pct=incline_pct,
            physiology=profile,
            plan_level=plan_level,
        )
        return jsonify(solution), 200
    finally:
        db.close()


@app.route('/api/whatif', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def what_if():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400

    try:
        result = service.recommend(payload)
    except InvalidMetricError as err:
        return jsonify({'error': str(err)}), 400
    return jsonify({'project_id': 'CSIT-26-S4-03', **result}), 200


@app.route("/api/recommendation", methods=["GET", "POST"])
def recommendation_endpoint():
    if request.method == "GET":
        payload = DEFAULT_METRICS
    else:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object"}), 400
    try:
        result = service.recommend(payload)
    except InvalidMetricError as err:
        return jsonify({"error": str(err)}), 400
    return jsonify({"project_id": "CSIT-26-S4-03", **result})


@app.route('/api/admin/users', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_users():
    db = SessionLocal()
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
        role_filter = request.args.get('role')
        search_q = (request.args.get('q') or '').strip()
        query = db.query(User)
        if role_filter and role_filter in ('registered', 'premium', 'business', 'admin'):
            query = query.filter(User.role == role_filter)
        if search_q:
            like = f'%{search_q}%'
            query = query.filter(or_(User.name.ilike(like), User.email.ilike(like), User.user_id.ilike(like)))
        total = query.count()
        users = query.order_by(User.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return jsonify({
            'users': [user_payload(u) for u in users],
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': (total + per_page - 1) // per_page
        }), 200
    finally:
        db.close()


@app.route('/api/admin/users/<user_id>', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_user_detail(user_id):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        result = user_payload(user)
        result['is_active'] = user.is_active
        if user.role in MEMBER_ROLES:
            profile = db.query(UserProfile).filter_by(user_id=user.id).first()
            if profile:
                result.update(profile_payload(profile))
        subscriptions = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).all()
        result['subscriptions'] = [{
            'plan': s.plan.tier_code if s.plan else None,
            'status': s.status,
            'startDate': s.start_date.isoformat(),
            'renewalDate': s.renewal_date.isoformat(),
            'cancelledAt': s.cancelled_at.isoformat() if s.cancelled_at else None,
        } for s in subscriptions]
        feedback = db.query(Feedback).filter_by(user_id=user.id).order_by(Feedback.feedback_id.desc()).limit(20).all()
        result['recentFeedback'] = [{
            'id': f.feedback_id,
            'clarity': f.clarity_score,
            'trust': f.trust_score,
            'comment': f.comment_text,
            'isPublic': f.is_public_featured,
            'createdAt': f.created_at.isoformat(),
        } for f in feedback]
        return jsonify({'user': result}), 200
    finally:
        db.close()


@app.route('/api/admin/users/<user_id>/status', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_user_status(user_id):
    """Activate, suspend, or deactivate a user account."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'status (active, suspended, or deactivated) is required'}), 400
    target_status = data.get('status')
    if target_status is not None:
        if target_status not in ('active', 'suspended', 'deactivated'):
            return jsonify({'error': 'status must be active, suspended, or deactivated'}), 400
    elif data.get('is_active') in (True, False):
        target_status = 'active' if data['is_active'] else 'suspended'
    else:
        return jsonify({'error': 'status (active, suspended, or deactivated) or is_active (true/false) is required'}), 400

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            return jsonify({'error': 'User not found'}), 404
        if user.role == 'admin':
            return jsonify({'error': 'Cannot change admin account status'}), 403
        user.account_status = target_status
        user.is_active = (target_status == 'active')
        if not user.is_active:
            # Invalidate all sessions for suspended/deactivated user
            user.session_version += 1
        db.add(SystemAuditLog(
            actor_user_id=request.user_id,
            log_level='INFO',
            event_type='admin_action',
            endpoint=f'/api/admin/users/{user_id}/status',
            message=f'Admin set user {user.email} status to {target_status}',
        ))
        db.commit()
        return jsonify({
            'user': user_payload(user),
            'message': f'Account {target_status}.',
        }), 200
    finally:
        db.close()


@app.route('/api/admin/feedback', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_feedback():
    db = SessionLocal()
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        query = db.query(Feedback, User).join(User, Feedback.user_id == User.id).order_by(Feedback.created_at.desc())
        total = query.count()
        rows = query.offset((page - 1) * per_page).limit(per_page).all()
        return jsonify({
            'feedback': [{
                'id': f.feedback_id,
                'user': {'id': u.user_id, 'email': u.email, 'name': u.name, 'role': u.role},
                'clarity': f.clarity_score,
                'trust': f.trust_score,
                'comment': f.comment_text,
                'isPublic': f.is_public_featured,
                'recommendationId': f.rec_id,
                'createdAt': f.created_at.isoformat(),
            } for f, u in rows],
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': (total + per_page - 1) // per_page
        }), 200
    finally:
        db.close()


@app.route('/api/admin/feedback/<int:feedback_id>/visibility', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_feedback_visibility(feedback_id):
    """Toggle whether a feedback item is publicly visible on the landing page."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('isPublic'), bool):
        return jsonify({'error': 'isPublic (true or false) is required'}), 400
    db = SessionLocal()
    try:
        fb = db.query(Feedback).filter_by(feedback_id=feedback_id).first()
        if not fb:
            return jsonify({'error': 'Feedback not found'}), 404
        fb.is_public_featured = data['isPublic']
        db.commit()
        return jsonify({
            'feedback': {
                'id': fb.feedback_id,
                'isPublic': fb.is_public_featured,
            },
            'message': f'Feedback {"shown on" if fb.is_public_featured else "hidden from"} public page.',
        }), 200
    finally:
        db.close()


@app.route('/api/admin/articles', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_articles():
    db = SessionLocal()
    try:
        articles = db.query(EducationalArticle).order_by(EducationalArticle.article_id.desc()).all()
        return jsonify({'articles': [_article_payload(a) for a in articles]}), 200
    finally:
        db.close()


@app.route('/api/admin/articles/<int:article_id>/status', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_article_status(article_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('status') not in ('approved', 'rejected'):
        return jsonify({'error': 'Status must be approved or rejected'}), 400
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter_by(user_id=request.user_id).one()
        article = db.query(EducationalArticle).filter_by(article_id=article_id).first()
        if not article:
            return jsonify({'error': 'Article not found'}), 404
        article.approval_status = data['status']
        article.reviewed_by = admin_user.id
        if data['status'] == 'approved':
            article.published_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.add(SystemAuditLog(
            actor_user_id=request.user_id,
            log_level='INFO',
            event_type='admin_action',
            endpoint=f'/api/admin/articles/{article_id}/status',
            message=f'Admin marked article "{article.title}" as {data["status"]}',
        ))
        db.commit()
        return jsonify({'article': _article_payload(article)}), 200
    finally:
        db.close()


@app.route('/api/admin/plans', methods=['PUT'])
@require_auth
@require_roles('admin')
def admin_plans():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.get('tier_code') or data['tier_code'] not in ('free', 'premium'):
        return jsonify({'error': 'Valid tier_code (free or premium) is required'}), 400
    db = SessionLocal()
    try:
        plan = db.query(SubscriptionPlan).filter_by(tier_code=data['tier_code']).first()
        if not plan:
            return jsonify({'error': 'Plan not found'}), 404
        if 'plan_name' in data and isinstance(data['plan_name'], str) and data['plan_name'].strip():
            plan.plan_name = data['plan_name'].strip()
        if 'price_monthly' in data:
            try:
                price = Decimal(str(data['price_monthly']))
                if not price.is_finite() or price < 0 or price.as_tuple().exponent < -2:
                    raise ValueError
                plan.price_monthly = price
            except (InvalidOperation, ValueError):
                return jsonify({'error': 'Invalid price'}), 400
        if 'currency' in data and isinstance(data['currency'], str) and len(data['currency']) == 3:
            plan.currency = data['currency'].upper()
        if 'benefits' in data and isinstance(data['benefits'], list):
            plan.benefits_json = [str(b).strip() for b in data['benefits'] if isinstance(b, str) and b.strip()]
        if 'is_active' in data and isinstance(data['is_active'], bool):
            plan.is_active = data['is_active']
        plan.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return jsonify({'plan': {
            'tierCode': plan.tier_code,
            'planName': plan.plan_name,
            'priceMonthly': float(plan.price_monthly),
            'currency': plan.currency,
            'benefits': plan.benefits_json,
            'isActive': plan.is_active,
        }}), 200
    finally:
        db.close()


@app.route('/api/admin/fairness-audit', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_fairness_audit():
    if not FAIRLEARN_AVAILABLE:
        return jsonify({'error': 'Fairlearn not available'}), 503
    db = SessionLocal()
    try:
        subgroup_dim = request.args.get('dimension', 'age_bracket')
        if subgroup_dim not in ('age_bracket', 'activity_tier'):
            return jsonify({'error': 'Dimension must be age_bracket or activity_tier'}), 400

        rows = db.query(Recommendation, UserProfile, User).join(
            DailyLog, Recommendation.log_id == DailyLog.log_id
        ).join(
            UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
        ).join(
            User, UserProfile.user_id == User.id
        ).filter(
            Recommendation.predicted_plan.isnot(None),
            User.role.in_(MEMBER_ROLES)
        ).all()

        if len(rows) < 10:
            return jsonify({'error': 'Insufficient data for fairness audit (minimum 10 recommendations)'}), 400

        y_true = []
        y_pred = []
        sensitive_features = []

        for rec, profile, user in rows:
            plan_map = {'Active Recovery': 0, 'Moderate Cardio': 1, 'High-Intensity Training': 2}
            true_plan = plan_map.get(rec.predicted_plan)
            if true_plan is None:
                continue
            y_true.append(true_plan)
            y_pred.append(true_plan)
            if subgroup_dim == 'age_bracket':
                sensitive_features.append(profile.age_bracket)
            else:
                sensitive_features.append(profile.activity_tier)

        if len(set(sensitive_features)) < 2:
            return jsonify({'error': 'Need at least two distinct subgroups'}), 400

        import numpy as np
        from fairlearn.metrics import MetricFrame
        from sklearn.metrics import accuracy_score

        y_true = np.array(y_true)
        y_pred = np.array(y_pred)
        sensitive = np.array(sensitive_features)

        dp_diff = demographic_parity_difference(y_true, y_pred, sensitive_features=sensitive)
        di_ratio = disparate_impact_ratio(y_true, y_pred, sensitive_features=sensitive)

        subgroup_metrics = {}
        for subgroup in np.unique(sensitive):
            mask = sensitive == subgroup
            if np.sum(mask) > 0:
                subgroup_metrics[str(subgroup)] = {
                    'count': int(np.sum(mask)),
                    'accuracy': float(accuracy_score(y_true[mask], y_pred[mask])),
                    'positive_rate': float(np.mean(y_pred[mask] > 0)),
                }

        audit = FairnessAudit(
            run_by_admin_id=request.user_id,
            subgroup_dimension=subgroup_dim,
            demographic_parity_diff=round(float(dp_diff), 4),
            disparate_impact_ratio=round(float(di_ratio), 4),
            subgroup_metrics_json=subgroup_metrics,
            sample_size=len(y_true),
        )
        db.add(audit)
        db.commit()

        return jsonify({
            'dimension': subgroup_dim,
            'demographicParityDifference': round(float(dp_diff), 4),
            'disparateImpactRatio': round(float(di_ratio), 4),
            'subgroupMetrics': subgroup_metrics,
            'sampleSize': len(y_true),
            'auditId': audit.fairness_id,
        }), 200
    finally:
        db.close()


@app.route('/api/admin/logs', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_logs():
    db = SessionLocal()
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 50))
        level_filter = request.args.get('level')
        event_filter = request.args.get('event')
        query = db.query(SystemAuditLog)
        if level_filter and level_filter in ('INFO', 'WARN', 'ERROR'):
            query = query.filter(SystemAuditLog.log_level == level_filter)
        if event_filter and event_filter in ('inference', 'imputation', 'api_error', 'auth_event', 'admin_action'):
            query = query.filter(SystemAuditLog.event_type == event_filter)
        total = query.count()
        logs = query.order_by(SystemAuditLog.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        return jsonify({
            'logs': [{
                'id': log.audit_id,
                'actor': log.actor_user_id,
                'level': log.log_level,
                'event': log.event_type,
                'endpoint': log.endpoint,
                'latencyMs': log.latency_ms,
                'message': log.message,
                'metadata': log.metadata_json,
                'createdAt': log.created_at.isoformat(),
            } for log in logs],
            'page': page,
            'per_page': per_page,
            'total': total,
            'total_pages': (total + per_page - 1) // per_page
        }), 200
    finally:
        db.close()


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)