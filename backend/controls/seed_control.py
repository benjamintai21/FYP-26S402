"""Control Layer — Full Demo Content Seeding Pipeline across All Active Tables."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import random
import uuid

from dotenv import load_dotenv
from sqlalchemy import text

_backend_dir = Path(__file__).resolve().parents[1]
for _env_candidate in (_backend_dir.parent / ".env", _backend_dir / ".env"):
    if _env_candidate.exists():
        load_dotenv(dotenv_path=_env_candidate)

from controls.auth_control import hash_password
from controls.bootstrap_control import ensure_default_seed_data
from controls.ml.config import SHORT_PLANS
from controls.ml.service import RecommendationService
from controls.pdpa_control import upsert_sensitive_health_record
from entities.database import SessionLocal
from entities.models import (
    ActivityLog, BusinessEvent, BusinessPost, BusinessService, Challenge,
    ChallengeEntry, Cohort, CohortMember, Consent, DailyLog, EducationalArticle,
    EventNotification, EventRegistration, FairnessAudit, Feedback, FitnessGoal,
    GeneratedPlan, PointTransaction, Product, Purchase, Recommendation,
    ServiceReservation, SystemAuditLog, User, UserPreference, UserProfile,
    UserSubscription,
)

DEMO_PASSWORD = "demo1234"
# (email, name, role, age_bracket, activity_tier, sex, weight_kg, height_cm, age_years, goal_mode, target_sleep, hr, steps, fatigue)
MEMBERS = [
    ("alex.tan@demo.com", "Alex Tan", "registered", "18-29", "very_active", "male", 71.5, 176.0, 25, "maintain", 7.5, 62, 10500, 3.0),
    ("priya.nair@demo.com", "Priya Nair", "registered", "30-44", "light", "female", 60.0, 163.0, 34, "lose", 7.0, 72, 6200, 4.5),
    ("marcus.lee@demo.com", "Marcus Lee", "premium", "30-44", "moderate", "male", 78.0, 178.0, 36, "maintain", 7.8, 68, 8400, 3.5),
    ("sofia.reyes@demo.com", "Sofia Reyes", "premium", "45-59", "sedentary", "female", 66.5, 160.0, 49, "lose", 6.8, 78, 4800, 5.5),
    ("daniel.ong@demo.com", "Daniel Ong", "registered", "60+", "light", "male", 73.0, 170.0, 62, "maintain", 7.2, 74, 5600, 4.0),
    ("mei.ling@demo.com", "Mei Ling", "premium", "30-44", "moderate", "female", 56.0, 164.0, 31, "gain", 7.6, 66, 9100, 3.0),
]
BUSINESS = [
    (
        "fit.harbour@demo.com",
        "HarbourFit Studio",
        "business",
        {
            "businessName": "HarbourFit Studio",
            "businessCategory": "Strength & Recovery Gym",
            "businessLocation": "1 HarbourFront Walk, #03-12 VivoCity, Singapore",
            "businessContact": "partners@harbourfit.demo",
            "businessDescription": "Evidence-informed coaching studio specializing in active recovery, metabolic pacing, and small-group interval conditioning.",
        },
    ),
    (
        "zen.sg@demo.com",
        "Zen Wellness SG",
        "business",
        {
            "businessName": "Zen Wellness SG",
            "businessCategory": "Yoga & Mindfulness Studio",
            "businessLocation": "80 Robinson Road, #04-02, Singapore",
            "businessContact": "hello@zenwellness.demo",
            "businessDescription": "Restorative mobility, breathwork, and sleep hygiene workshops for busy professionals.",
        },
    ),
]
ADMIN = [("admin@healthy360.demo", "Healthy360 Admin", "admin")]
LOG_DAYS = 30


def iso_today():
    return date.today().isoformat()


def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def make_log_value(profile, day):
    rng = random.Random(f"{profile['email']}:{day}")
    weekend = date.fromisoformat(day).weekday() >= 5
    sleep = clamp(rng.gauss(profile["target_sleep"], 0.7) + (0.6 if weekend else 0.0), 5.0, 9.5)
    hr = clamp(rng.gauss(profile["baseline_hr"], 4), 50, 100)
    steps = clamp(rng.gauss(profile["baseline_steps"], 1800) * (1.15 if weekend else 1.0), 1500, 19000)
    fatigue = clamp(rng.gauss(profile["baseline_fatigue"], 0.9) + (0.5 if sleep < 6.2 else 0.0), 1.0, 9.0)
    return {"sleep": round(sleep, 1), "heartRate": round(hr), "steps": round(steps, -1), "fatigue": round(fatigue, 1)}


def seed_member(
    db,
    email,
    name,
    role,
    age,
    tier,
    sex,
    weight_kg,
    height_cm,
    age_years,
    goal_mode,
    target_sleep,
    baseline_hr,
    baseline_steps,
    baseline_fatigue,
    service,
):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing.id

    user = User(
        email=email,
        password_hash=hash_password(DEMO_PASSWORD),
        name=name,
        role=role,
        onboarded=True,
        points_balance=420 if role == "premium" else 280,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        pseudonym_token=str(uuid.uuid4()),
        display_name=name,
        age_bracket=age,
        activity_tier=tier,
        target_sleep_hours=target_sleep,
        baseline_resting_hr=baseline_hr,
        baseline_steps=baseline_steps,
        baseline_fatigue=baseline_fatigue,
        weight_kg=weight_kg,
        height_cm=height_cm,
        sex=sex,
        age_years=age_years,
        calorie_goal_mode=goal_mode,
    )
    db.add(profile)
    db.flush()
    demo_conditions = []
    if email == "sofia.reyes@demo.com":
        demo_conditions = ["diabetes"]
        upsert_sensitive_health_record(
            db, profile.pseudonym_token, demo_conditions,
            precaution_notes="Prefer steady post-meal aerobic walks; monitor glucose per doctor guidance.",
        )
    elif email == "daniel.ong@demo.com":
        demo_conditions = ["hypertension", "joint_mobility"]
        upsert_sensitive_health_record(
            db, profile.pseudonym_token, demo_conditions,
            precaution_notes="Low-impact cycling and flat walking preferred.",
        )
    db.add(Consent(user_id=user.id, consent_type="pdpa_lifestyle_processing", policy_version="v1.0", is_granted=True))
    db.add(Consent(user_id=user.id, consent_type="cohort_anonymized_sharing", policy_version="v1.0", is_granted=True))
    db.add(UserPreference(
        user_id=user.id,
        workout_preferences_json={"days_per_week": 4 if role == "premium" else 3, "preferred_modalities": ["walking", "cycling", "yoga"]},
        available_minutes_per_day=45,
        dietary_preferences_json={"diet": "vegetarian" if email == "priya.nair@demo.com" else "balanced", "excludes": []},
    ))
    db.add(FitnessGoal(
        user_id=user.id,
        title="Daily step target",
        category="steps",
        target_value=round(baseline_steps * 1.1),
        current_value=baseline_steps,
        unit="steps",
        deadline=date.today() + timedelta(days=60),
        status="active",
    ))
    db.add(FitnessGoal(
        user_id=user.id,
        title="Sleep 7+ hours consistently",
        category="sleep",
        target_value=7.5,
        current_value=target_sleep,
        unit="hours",
        deadline=date.today() + timedelta(days=90),
        status="active",
    ))

    profile_row = {
        "email": email,
        "target_sleep": target_sleep,
        "baseline_hr": baseline_hr,
        "baseline_steps": baseline_steps,
        "baseline_fatigue": baseline_fatigue,
    }
    latest_rec_id = None
    latest_plan_title = "Active Recovery"
    for i in range(LOG_DAYS - 1, -1, -1):
        day = days_ago(i)
        values = make_log_value(profile_row, day)
        raw_input = dict(values)
        # Simulate one partial check-in on day 2 for Sofia Reyes to demonstrate median imputation auditing
        if email == "sofia.reyes@demo.com" and i == 2:
            raw_input.pop("steps", None)
        try:
            result = service.recommend(raw_input, medical_conditions=demo_conditions)
        except Exception:
            continue
        rng = random.Random(f"cal:{email}:{day}")
        kcal_target = 2150 if sex == "male" else 1750
        kcal_val = int(round(kcal_target + rng.gauss(0, 140)))
        wt_val = round(weight_kg + rng.gauss(0, 0.35), 1)
        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token,
            date=day,
            sleep=values["sleep"],
            heart_rate=values["heartRate"],
            steps=None if (email == "sofia.reyes@demo.com" and i == 2) else values["steps"],
            fatigue=values["fatigue"],
            weight_kg=wt_val,
            calories_intake=kcal_val,
            source="manual",
            is_simulated=False,
            was_imputed=bool(result["imputed_features"]),
        )
        db.add(log_entry)
        db.flush()
        short_plan = SHORT_PLANS[result["plan_level"]]
        rec = Recommendation(
            log_id=log_entry.log_id,
            predicted_plan=short_plan,
            confidence_score=None,
            shap_factors_json=result["shap_factors"],
            rationale_text=result["explanation"],
            what_if_text=result["what_if"],
            response_json=result,
            adherence_status="completed" if i > 0 else "pending",
            inference_latency_ms=round(result["latency_ms"]),
        )
        db.add(rec)
        db.flush()
        latest_rec_id = rec.rec_id
        latest_plan_title = short_plan

    workout_samples = [
        (1, "Brisk Morning Walk", "walking", 35, 165, 112, 4),
        (3, "Zone 2 Indoor Cycling", "cycling", 40, 310, 134, 6),
        (6, "Mobility & Restorative Yoga", "yoga", 30, 105, 98, 3),
        (9, "Interval Tempo Treadmill", "running", 30, 340, 152, 7),
        (12, "Evening Park Walk", "walking", 45, 210, 114, 4),
        (15, "Steady Endurance Ride", "cycling", 50, 390, 136, 6),
    ]
    for offset, title, wtype, mins, kcal, avg_hr, rpe in workout_samples:
        notes_json = json.dumps({
            "workout_type": wtype,
            "calories_kcal": kcal,
            "avg_hr": avg_hr,
            "rpe_score": rpe,
            "training_load": mins * rpe,
            "adherence_status": "completed",
            "formula": "Keytel Heart-Rate + Adaptive Profile",
        })
        db.add(ActivityLog(
            pseudonym_token=profile.pseudonym_token,
            activity_date=date.fromisoformat(days_ago(offset)),
            title=title,
            duration_minutes=mins,
            notes=notes_json,
        ))

    # Point transactions matching starting points_balance
    db.add_all([
        PointTransaction(
            user_id=user.id,
            amount=150,
            source_type="daily_checkin",
            reference_key=f"seed:checkins:{user.id}",
            description="Completed 10 daily biometric check-ins",
        ),
        PointTransaction(
            user_id=user.id,
            amount=100,
            source_type="workout_log",
            reference_key=f"seed:workouts:{user.id}",
            description="Completed 4 guided workout sessions",
        ),
        PointTransaction(
            user_id=user.id,
            amount=170 if role == "premium" else 30,
            source_type="challenge_join",
            reference_key=f"seed:community:{user.id}",
            description="Community challenge participation & adherence bonus",
        ),
    ])

    # Pre-seed structured GeneratedPlan records for Plus users and 1 free sample for Alex Tan
    if role == "premium" or email == "alex.tan@demo.com":
        db.add(GeneratedPlan(
            user_id=user.id,
            plan_type="workout",
            title=f"Guided Zone 2 & Recovery ({latest_plan_title} · 35m)",
            plan_payload_json={
                "notes": "General lifestyle ideas, not a medical or exercise prescription. Choose a comfortable pace and stop if uncomfortable.",
                "goals": ["Daily step target", "Sleep 7+ hours consistently"],
                "preferences": ["walking", "cycling", "yoga"],
                "minutes": 35,
                "items": [
                    "Session 1 (Walking · 35 min): Brisk aerobic foundation walk to build endurance comfortably.",
                    "Warm-up (3-5 min): 3 min easy cadence walk, gentle ankle circles, and shoulder rolls.",
                    "Main Workout (35 min): Continuous Zone 2 pace with steady conversational breathing.",
                    "Cool-down & Flexibility: 3 min calf stretch and gentle hamstring stretch.",
                ],
                "routineTitle": "Guided Zone 2 & Recovery",
                "modality": "walking",
                "intensityZone": "Zone 2 (110-130 bpm)",
                "intensity": "Moderate",
                "focus": "Aerobic Consistency & Recovery",
                "warmup": "3 min easy cadence walk, gentle ankle circles, and shoulder rolls.",
                "mainBlock": "Continuous Zone 2 pace with steady conversational breathing.",
                "cooldown": "3 min calf stretch and gentle hamstring stretch.",
                "recoveryLevel": 1,
                "recommendationId": latest_rec_id,
                "recoveryRecommendation": latest_plan_title,
            },
        ))
    if role == "premium":
        db.add(GeneratedPlan(
            user_id=user.id,
            plan_type="meal",
            title="Balanced Recovery Day Menu (Balanced)",
            plan_payload_json={
                "notes": "General meal ideas only. Verify every ingredient and label against your own allergies and dietary needs; this is not nutritional or medical advice.",
                "goals": ["Daily step target", "Sleep 7+ hours consistently"],
                "preferences": ["balanced"],
                "items": [
                    "Breakfast: Rolled oats with chia seeds, berries, and Greek yogurt",
                    "Lunch: Grilled salmon quinoa bowl with steamed greens and olive oil",
                    "Recovery Snack: Sliced apple with unsalted almonds",
                    "Dinner: Tofu, edamame, and brown rice stir-fry with ginger",
                ],
                "menuTitle": "Balanced Recovery Day Menu",
                "macroHighlight": "Balanced Protein, Complex Carbs & Micronutrients",
                "dietType": "balanced",
                "breakfast": "Rolled oats with chia seeds, berries, and Greek yogurt",
                "lunch": "Grilled salmon quinoa bowl with steamed greens and olive oil",
                "snack": "Sliced apple with unsalted almonds",
                "dinner": "Tofu, edamame, and brown rice stir-fry with ginger",
                "recoveryLevel": 1,
                "recommendationId": latest_rec_id,
                "recoveryRecommendation": latest_plan_title,
            },
        ))

    db.flush()
    return user.id


def seed_business(db, email, name, role, profile_meta=None):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if profile_meta and not existing.business_profile_json:
            existing.business_profile_json = profile_meta
            db.flush()
        return existing.id
    user = User(
        email=email,
        password_hash=hash_password(DEMO_PASSWORD),
        name=name,
        role=role,
        onboarded=True,
        business_profile_json=profile_meta or {"businessName": name},
    )
    db.add(user)
    db.flush()
    db.add(Consent(user_id=user.id, consent_type="business_account_processing", policy_version="v1.0", is_granted=True))
    db.flush()
    return user.id


def seed_admin(db, email, name, role):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing.id
    user = User(email=email, password_hash=hash_password(DEMO_PASSWORD), name=name, role=role, onboarded=True)
    db.add(user)
    db.flush()
    return user.id


def seed_business_content(db, business_ids):
    if not business_ids:
        return
    if db.query(BusinessService).filter(BusinessService.business_user_id == business_ids[0]).count() > 0:
        return

    services_data = [
        ("Personal Training Session", "personal_training", "One-on-one coached session to build strength safely around your recovery targets.", 60.00, "Mon/Wed/Fri, 7am-9pm"),
        ("Small-Group HIIT", "group_class", "45-minute high-intensity interval class with recovery-focused scaling options.", 25.00, "Tue/Thu, 6pm & 7pm"),
        ("Monthly Membership", "gym_membership", "Unlimited access to equipment and open gym hours with a monthly check-in.", 89.00, "Daily, 6am-10pm"),
        ("Recovery & Mobility Program", "wellness_program", "6-week guided mobility and active-recovery program for desk workers.", 120.00, "Sat, 9am"),
    ]
    service_objs = []
    for i, (title, cat, desc, price, sched) in enumerate(services_data):
        svc = BusinessService(
            business_user_id=business_ids[i % len(business_ids)],
            title=title,
            category=cat,
            description=desc,
            price=price,
            schedule_info=sched,
            is_active=True,
        )
        db.add(svc)
        service_objs.append(svc)
    db.flush()

    events_data = [
        ("Weekend Sunrise Walk", "Group 5km walk with guided breathing at East Coast Park.", datetime.now() + timedelta(days=6, hours=9), "East Coast Park", 40, "scheduled"),
        ("Sleep & Recovery Workshop", "Non-clinical talk on sleep hygiene and pacing for busy schedules.", datetime.now() + timedelta(days=12, hours=18, minutes=30), "HarbourFit Studio", 25, "scheduled"),
    ]
    event_objs = []
    for title, desc, when, venue, cap, status in events_data:
        ev = BusinessEvent(
            business_user_id=business_ids[0],
            title=title,
            description=desc,
            event_datetime=when,
            venue=venue,
            capacity=cap,
            status=status,
        )
        db.add(ev)
        event_objs.append(ev)
    db.flush()

    posts_data = [
        ("tip", "Hydrate through the day", "Keep a water bottle nearby and aim for small, steady sips rather than a single large intake before bed."),
        ("promotion", "Recovery Month offer", "Book any wellness program this month and get a free mobility assessment with our coaches."),
        ("announcement", "New class times", "Starting next week, our evening HIIT classes move to 6:30pm to give commuters more room."),
    ]
    for ptype, title, body in posts_data:
        db.add(BusinessPost(
            business_user_id=business_ids[0],
            post_type=ptype,
            title=title,
            body=body,
            expires_at=datetime.now() + timedelta(days=30),
        ))

    # Partner Perks & Programs (store items owned by partner)
    partner_products = [
        Product(
            product_code="partner_demo_perk_20off",
            product_type="partner_perk",
            business_user_id=business_ids[0],
            sponsor_name="HarbourFit Studio",
            is_sponsored=True,
            title="20% Off Studio Recovery Session",
            description="Redeem a 20% partner discount on any coached mobility or active recovery class.",
            content_json={
                "sponsorName": "HarbourFit Studio",
                "partnerBadge": "OFFICIAL PARTNER SPONSOR",
                "redeemCode": "H360-HARBOUR20",
                "validUntil": "2026-12-31",
                "locations": "VivoCity #03-12",
                "terms": "Present voucher code at front desk before session.",
            },
            price_cents=0,
            points_cost=120,
            currency="SGD",
            is_active=True,
            premium_only=False,
        ),
        Product(
            product_code="partner_demo_prog_mobility",
            product_type="partner_program",
            business_user_id=business_ids[-1],
            sponsor_name="Zen Wellness SG",
            is_sponsored=False,
            title="4-Week Mobility & Breathwork Pass",
            description="Structured 4-session restorative mobility & guided breathing pack for Healthy360 members.",
            content_json={
                "sponsorName": "Zen Wellness SG",
                "partnerBadge": "VERIFIED PARTNER PROGRAM",
                "redeemCode": "ZEN-MOBILITY4",
                "validUntil": "2026-12-31",
                "locations": "80 Robinson Road #04-02",
                "terms": "Book sessions via Marketplace after redemption.",
            },
            price_cents=4900,
            points_cost=350,
            currency="SGD",
            is_active=True,
            premium_only=False,
        ),
    ]
    db.add_all(partner_products)
    db.flush()

    challenges = [
        Challenge(
            business_user_id=business_ids[0],
            title="30-Day Step Challenge",
            metric_type="steps",
            target_value=250000,
            start_date=date.today() - timedelta(days=7),
            end_date=date.today() + timedelta(days=23),
        ),
        Challenge(
            business_user_id=business_ids[0],
            title="14-Day Active Minutes Sprint",
            metric_type="active_minutes",
            target_value=300,
            start_date=date.today() - timedelta(days=5),
            end_date=date.today() + timedelta(days=15),
        ),
    ]
    db.add_all(challenges)
    db.flush()

    cohort = Cohort(business_user_id=business_ids[0], cohort_name="Demo Wellness Cohort")
    db.add(cohort)
    db.flush()

    members = db.query(UserProfile).join(User, UserProfile.user_id == User.id).filter(User.role.in_(("registered", "premium"))).all()
    for idx, profile in enumerate(members):
        db.add(CohortMember(cohort_id=cohort.cohort_id, pseudonym_token=profile.pseudonym_token))
        for ch in challenges:
            score = random.Random(f"{profile.pseudonym_token}:{ch.challenge_id}").randint(20000, 160000) if ch.metric_type == "steps" else random.Random(f"{profile.pseudonym_token}:{ch.challenge_id}").randint(90, 280)
            db.add(ChallengeEntry(challenge_id=ch.challenge_id, user_id=profile.user_id, participant_token=str(uuid.uuid4()), current_score=score))

        # Populate event registrations, service reservations, and update notifications
        if idx < 4 and event_objs:
            db.add(EventRegistration(event_id=event_objs[0].event_id, user_id=profile.user_id))
            if idx < 2 and len(event_objs) > 1:
                db.add(EventRegistration(event_id=event_objs[1].event_id, user_id=profile.user_id))
            db.add(EventNotification(
                event_id=event_objs[0].event_id,
                user_id=profile.user_id,
                message=f"Reminder: {event_objs[0].title} meets at East Coast Park Area C.",
            ))
        if idx < 3 and service_objs:
            db.add(ServiceReservation(service_id=service_objs[idx % len(service_objs)].service_id, user_id=profile.user_id))

    db.flush()


def seed_articles(db, admin_id, business_ids=None):
    existing_titles = {row[0] for row in db.query(EducationalArticle.title).all()}
    articles = [
        ("sleep_science", "Why a consistent sleep window matters", "Keeping a regular bedtime trains your body clock and improves how refreshed you feel.", "Your body runs on a circadian rhythm. When you go to bed and wake up at roughly the same time each day, your sleep pressure builds and releases predictably.", False, admin_id, "approved"),
        ("recovery_pacing", "Active recovery: light movement on rest days", "Gentle activity on rest days supports circulation and can ease muscle soreness.", "Active recovery does not mean a hard workout. A 20-30 minute walk, easy cycling, or gentle yoga keeps blood flowing.", False, admin_id, "approved"),
        ("nutrition_habits", "Hydration and steady energy", "Small, consistent sips through the day beat one large intake before bed.", "Water supports nearly every process in your body. Rather than drinking a lot in the evening, spread your intake across the day.", False, admin_id, "approved"),
        ("cardio_training", "Pacing your cardio to feel sustainable", "Building aerobic fitness is about consistency, not one exhausting session.", "Mix intensities across the week: a couple of moderate sessions and one longer, easier session.", True, admin_id, "approved"),
    ]
    if business_ids:
        articles.append((
            "recovery_pacing",
            "Desk posture resets between meetings",
            "Two-minute thoracic mobility routines to reduce afternoon stiffness without equipment.",
            "Simple shoulder rolls, thoracic extensions, and light hallway walks every 60 minutes keep recovery scores steady on busy workdays.",
            True,
            business_ids[0],
            "pending",
        ))
    for i, (cat, title, summary, body, premium, author_pk, status) in enumerate(articles):
        if title in existing_titles:
            continue
        db.add(EducationalArticle(
            author_id=author_pk,
            author_name="HarbourFit Coaching Team" if status == "pending" else "Dr. Tan Wei Ming",
            author_credentials="Certified Exercise Coach" if status == "pending" else "MSc Sports & Exercise Science",
            title=title,
            category=cat,
            summary=summary,
            content_body=body,
            read_time_minutes=5 + i,
            references_json=["ACSM Guidelines on Physical Activity & Recovery"],
            is_premium_only=premium,
            approval_status=status,
            reviewed_by=admin_id if status == "approved" else None,
            published_at=(datetime.now() - timedelta(days=i * 2)) if status == "approved" else None,
        ))
    db.flush()


def seed_subscription(db, member_user_ids):
    if not member_user_ids:
        return
    plan = db.execute(text("SELECT plan_id FROM subscription_plans WHERE tier_code='premium'")).scalar()
    if not plan:
        return
    prem_monthly_prod = db.query(Product).filter_by(product_code="subscription_premium_monthly").first()
    perk_prod = db.query(Product).filter_by(product_code="partner_demo_perk_20off").first()
    premium_users = db.query(User).filter(User.email.in_(["marcus.lee@demo.com", "sofia.reyes@demo.com", "mei.ling@demo.com"])).all()
    for u in premium_users:
        if not db.query(UserSubscription).filter_by(user_id=u.id, status="active").first():
            db.add(UserSubscription(
                user_id=u.id,
                plan_id=plan,
                status="active",
                start_date=date.today() - timedelta(days=15),
                renewal_date=date.today() + timedelta(days=15),
            ))
        if prem_monthly_prod and db.query(Purchase).filter_by(user_id=u.id).count() == 0:
            db.add(Purchase(
                user_id=u.id,
                product_id=prem_monthly_prod.product_id,
                amount_cents=prem_monthly_prod.price_cents,
                currency=prem_monthly_prod.currency or "SGD",
                status="completed",
            ))
            if perk_prod:
                db.add(Purchase(
                    user_id=u.id,
                    product_id=perk_prod.product_id,
                    amount_cents=0,
                    currency="SGD",
                    status="completed",
                ))
    db.flush()


def seed_feedback(db):
    samples = [
        ("alex.tan@demo.com", 5, 5, "The SHAP chart makes it super obvious why my sleep hours shifted today's plan to Active Recovery.", True),
        ("marcus.lee@demo.com", 5, 4, "What-If sliders helped me see that adding 45 minutes of sleep bumps me back to Moderate Cardio.", True),
        ("priya.nair@demo.com", 4, 5, "Love that workout calorie burn uses my own resting heart rate and weight instead of generic numbers.", True),
        ("sofia.reyes@demo.com", 4, 4, "Appreciate the clear PDPA controls and knowing my simulated samples never pollute challenges.", False),
        ("mei.ling@demo.com", 5, 5, "Easy daily check-in flow on Android and great non-clinical pacing reminders.", True),
    ]
    for email, clarity, trust, comment, is_public in samples:
        u = db.query(User).filter_by(email=email).first()
        if not u:
            continue
        if db.query(Feedback).filter_by(user_id=u.id, comment_text=comment).first():
            continue
        prof = db.query(UserProfile).filter_by(user_id=u.id).first()
        rec_id = None
        if prof:
            rec_id = db.query(Recommendation.rec_id).join(DailyLog, Recommendation.log_id == DailyLog.log_id).filter(
                DailyLog.pseudonym_token == prof.pseudonym_token
            ).order_by(Recommendation.rec_id.desc()).limit(1).scalar()
        db.add(Feedback(
            user_id=u.id,
            rec_id=rec_id,
            clarity_score=clarity,
            trust_score=trust,
            comment_text=comment,
            is_public_featured=is_public,
        ))
    db.flush()


def seed_governance_and_logs(db, admin_id):
    if db.query(SystemAuditLog).count() == 0:
        sample_user = db.query(User).filter_by(email="marcus.lee@demo.com").first()
        sofia_user = db.query(User).filter_by(email="sofia.reyes@demo.com").first()
        sample_uid = sample_user.id if sample_user else None
        sofia_uid = sofia_user.id if sofia_user else None
        db.add_all([
            SystemAuditLog(
                actor_user_id=sample_uid,
                log_level="INFO",
                event_type="auth_event",
                endpoint="/api/login",
                message="User marcus.lee@demo.com (premium) signed in via web",
            ),
            SystemAuditLog(
                actor_user_id=sample_uid,
                log_level="INFO",
                event_type="inference",
                endpoint="/api/log-metrics",
                latency_ms=42,
                message="XGBoost inference -> Moderate Cardio (42.0 ms)",
                metadata_json={"plan_level": 1, "was_imputed": False},
            ),
            SystemAuditLog(
                actor_user_id=sofia_uid,
                log_level="WARN",
                event_type="imputation",
                endpoint="/api/log-metrics",
                latency_ms=39,
                message="Median imputation applied for steps",
                metadata_json={"imputed_features": ["steps"]},
            ),
            SystemAuditLog(
                actor_user_id=admin_id,
                log_level="INFO",
                event_type="admin_action",
                endpoint="/api/admin/login",
                message="System Admin admin@healthy360.demo signed in",
            ),
            SystemAuditLog(
                actor_user_id=None,
                log_level="ERROR",
                event_type="api_error",
                endpoint="/api/import-logs",
                latency_ms=118,
                message="Sample transient timeout recovered cleanly during batch CSV parse",
            ),
        ])

    if db.query(FairnessAudit).count() == 0:
        rows = db.query(Recommendation, DailyLog, UserProfile, User).join(
            DailyLog, Recommendation.log_id == DailyLog.log_id
        ).join(
            UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
        ).join(
            User, UserProfile.user_id == User.id
        ).filter(
            Recommendation.predicted_plan.isnot(None), User.role.in_(("registered", "premium"))
        ).all()
        if len(rows) >= 10:
            try:
                import math
                import numpy as np
                from fairlearn.metrics import demographic_parity_difference, demographic_parity_ratio
                from sklearn.metrics import accuracy_score as sk_acc
                from controls.admin_control import _biometric_reference_tier

                plan_map = {"Active Recovery": 0, "Moderate Cardio": 1, "High-Intensity Training": 2}
                for dim in ("age_bracket", "activity_tier"):
                    yt, yp, sf = [], [], []
                    for rec, log_entry, profile, _ in rows:
                        pred_p = plan_map.get(rec.predicted_plan)
                        if pred_p is None:
                            continue
                        yt.append(_biometric_reference_tier(log_entry))
                        yp.append(pred_p)
                        sf.append((profile.age_bracket if dim == "age_bracket" else profile.activity_tier) or "Unspecified")
                    if len(set(sf)) >= 2:
                        yt_arr, yp_arr, sf_arr = np.array(yt, dtype=int), np.array(yp, dtype=int), np.array(sf)
                        yt_bin, yp_bin = (yt_arr > 0).astype(int), (yp_arr > 0).astype(int)
                        dp_raw = float(demographic_parity_difference(yt_bin, yp_bin, sensitive_features=sf_arr))
                        di_raw = float(demographic_parity_ratio(yt_bin, yp_bin, sensitive_features=sf_arr))
                        dp_val = 0.0 if (math.isnan(dp_raw) or math.isinf(dp_raw)) else round(min(max(dp_raw, -9.9999), 9.9999), 4)
                        di_val = 1.0 if (math.isnan(di_raw) or math.isinf(di_raw)) else round(min(max(di_raw, 0.0), 9.9999), 4)
                        sub = {}
                        for g in np.unique(sf_arr):
                            mask = sf_arr == g
                            sp = yp_arr[mask]
                            sub[str(g)] = {
                                "count": int(np.sum(mask)),
                                "accuracy": round(float(sk_acc(yt_arr[mask], sp)), 4),
                                "positive_rate": round(float(np.mean(sp > 0)), 4),
                                "active_recovery": int(np.sum(sp == 0)),
                                "moderate_cardio": int(np.sum(sp == 1)),
                                "high_intensity": int(np.sum(sp == 2)),
                            }
                        db.add(FairnessAudit(
                            run_by_admin_id=admin_id,
                            subgroup_dimension=dim,
                            demographic_parity_diff=dp_val,
                            disparate_impact_ratio=di_val,
                            subgroup_metrics_json=sub,
                            sample_size=len(yp_arr),
                        ))
                        db.add(SystemAuditLog(
                            actor_user_id=admin_id,
                            log_level="INFO",
                            event_type="admin_action",
                            endpoint="/api/admin/fairness-audit",
                            message=f"Seeded Fairlearn baseline audit ({dim}, n={len(yp_arr)}): DIR={di_val:.4f}",
                        ))
            except Exception:
                pass
    db.flush()


def main():
    random.seed(42)
    service = RecommendationService()
    db = SessionLocal()
    created_users = []
    try:
        ensure_default_seed_data(db)
        for m in MEMBERS:
            uid = seed_member(db, *m, service)
            created_users.append(uid)
            db.commit()
        biz_ids = []
        for b in BUSINESS:
            uid = seed_business(db, *b)
            biz_ids.append(uid)
            created_users.append(uid)
            db.commit()
        admin_ids = []
        for a in ADMIN:
            uid = seed_admin(db, *a)
            admin_ids.append(uid)
            created_users.append(uid)
            db.commit()
        seed_business_content(db, biz_ids)
        db.commit()
        seed_articles(db, admin_ids[0], biz_ids)
        db.commit()
        seed_subscription(db, created_users)
        db.commit()
        seed_feedback(db)
        db.commit()
        seed_governance_and_logs(db, admin_ids[0])
        db.commit()
    finally:
        db.close()
