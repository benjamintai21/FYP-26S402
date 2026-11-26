"""Control Layer — Demo Content Seeding Pipeline."""
from datetime import date, datetime, timedelta
from pathlib import Path
import random
import uuid

from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env")

from controls.auth_control import hash_password
from controls.bootstrap_control import ensure_default_seed_data
from controls.ml.service import RecommendationService
from entities.database import SessionLocal
from entities.models import (
    ActivityLog, BusinessEvent, BusinessPost, BusinessService, Challenge,
    ChallengeEntry, Cohort, CohortMember, Consent, DailyLog, FitnessGoal,
    Recommendation, User, UserPreference, UserProfile, UserSubscription,
)

DEMO_PASSWORD = "demo1234"
MEMBERS = [
    ("alex.tan@demo.com", "Alex Tan", "registered", "18-29", "very_active", "Male", 7.5, 62, 10500, 3.0),
    ("priya.nair@demo.com", "Priya Nair", "registered", "30-44", "light", "Female", 7.0, 72, 6200, 4.5),
    ("marcus.lee@demo.com", "Marcus Lee", "premium", "30-44", "moderate", "Male", 7.8, 68, 8400, 3.5),
    ("sofia.reyes@demo.com", "Sofia Reyes", "premium", "45-59", "sedentary", "Female", 6.8, 78, 4800, 5.5),
    ("daniel.ong@demo.com", "Daniel Ong", "registered", "60+", "light", "Male", 7.2, 74, 5600, 4.0),
    ("mei.ling@demo.com", "Mei Ling", "premium", "30-44", "moderate", "Female", 7.6, 66, 9100, 3.0),
]
BUSINESS = [
    ("fit.harbour@demo.com", "HarbourFit Studio", "business"),
    ("zen.sg@demo.com", "Zen Wellness SG", "business"),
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


def seed_member(db, email, name, role, age, tier, gender, target_sleep, baseline_hr, baseline_steps, baseline_fatigue, service):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing.id

    user = User(email=email, password_hash=hash_password(DEMO_PASSWORD), name=name, role=role, onboarded=True)
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id, pseudonym_token=str(uuid.uuid4()), display_name=name,
        age_bracket=age, activity_tier=tier, target_sleep_hours=target_sleep,
        baseline_resting_hr=baseline_hr, baseline_steps=baseline_steps, baseline_fatigue=baseline_fatigue,
    )
    db.add(profile)
    db.flush()
    db.add(Consent(user_id=user.id, consent_type="pdpa_lifestyle_processing", policy_version="v1.0", is_granted=True))
    db.add(Consent(user_id=user.id, consent_type="cohort_anonymized_sharing", policy_version="v1.0", is_granted=True))
    db.add(UserPreference(
        user_id=user.id, workout_preferences_json={"days_per_week": 3, "preferred_modalities": ["walking", "cycling", "yoga"]},
        available_minutes_per_day=45, dietary_preferences_json={"diet": "balanced", "excludes": []},
    ))
    db.add(FitnessGoal(user_id=user.id, title="Daily step target", category="activity", target_value=baseline_steps * 1.1, current_value=baseline_steps, unit="steps", deadline=date.today() + timedelta(days=60), status="active"))
    db.add(FitnessGoal(user_id=user.id, title="Sleep 7+ hours", category="recovery", target_value=7.0, current_value=target_sleep, unit="hours", deadline=date.today() + timedelta(days=90), status="active"))

    profile_row = {"email": email, "target_sleep": target_sleep, "baseline_hr": baseline_hr, "baseline_steps": baseline_steps, "baseline_fatigue": baseline_fatigue}
    latest_rec_id = None
    for i in range(LOG_DAYS - 1, -1, -1):
        day = days_ago(i)
        values = make_log_value(profile_row, day)
        try:
            result = service.recommend(values)
        except Exception:
            continue
        log_entry = DailyLog(
            pseudonym_token=profile.pseudonym_token, date=day,
            sleep=values["sleep"], heart_rate=values["heartRate"], steps=values["steps"], fatigue=values["fatigue"],
            source="manual", is_simulated=False, was_imputed=bool(result["imputed_features"]),
        )
        db.add(log_entry)
        db.flush()
        rec = Recommendation(
            log_id=log_entry.log_id, predicted_plan=result["recommendation"], confidence_score=None,
            shap_factors_json=result["shap_factors"], rationale_text=result["explanation"], what_if_text=result["what_if"],
            response_json=result, adherence_status="pending", inference_latency_ms=round(result["latency_ms"]),
        )
        db.add(rec)
        db.flush()
        latest_rec_id = rec.rec_id

    for offset in (1, 3, 6, 9, 12, 15):
        db.add(ActivityLog(
            pseudonym_token=profile.pseudonym_token, activity_date=date.fromisoformat(days_ago(offset)),
            title="30-minute light walk", duration_minutes=30, notes="Active recovery session",
        ))
    if latest_rec_id:
        latest = db.query(Recommendation).filter_by(rec_id=latest_rec_id).first()
        if latest:
            latest.adherence_status = "done"
    db.flush()
    return user.id


def seed_business(db, email, name, role):
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return existing.id
    user = User(email=email, password_hash=hash_password(DEMO_PASSWORD), name=name, role=role, onboarded=True)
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
    services = [
        ("Personal Training Session", "personal_training", "One-on-one coached session to build strength safely around your recovery targets.", 60.00, "Mon/Wed/Fri, 7am-9pm"),
        ("Small-Group HIIT", "group_class", "45-minute high-intensity interval class with recovery-focused scaling options.", 25.00, "Tue/Thu, 6pm & 7pm"),
        ("Monthly Membership", "gym_membership", "Unlimited access to equipment and open gym hours with a monthly check-in.", 89.00, "Daily, 6am-10pm"),
        ("Recovery & Mobility Program", "wellness_program", "6-week guided mobility and active-recovery program for desk workers.", 120.00, "Sat, 9am"),
    ]
    for i, (title, cat, desc, price, sched) in enumerate(services):
        db.add(BusinessService(business_user_id=business_ids[i % len(business_ids)], title=title, category=cat, description=desc, price=price, schedule_info=sched, is_active=True))
    events = [
        ("Weekend Sunrise Walk", "Group 5km walk with guided breathing at East Coast Park.", datetime.now() + timedelta(days=6, hours=9), "East Coast Park", 40, "scheduled"),
        ("Sleep & Recovery Workshop", "Non-clinical talk on sleep hygiene and pacing for busy schedules.", datetime.now() + timedelta(days=12, hours=18, minutes=30), "HarbourFit Studio", 25, "scheduled"),
    ]
    for title, desc, when, venue, cap, status in events:
        db.add(BusinessEvent(business_user_id=business_ids[0], title=title, description=desc, event_datetime=when, venue=venue, capacity=cap, status=status))
    posts = [
        ("tip", "Hydrate through the day", "Keep a water bottle nearby and aim for small, steady sips rather than a single large intake before bed."),
        ("promotion", "Recovery Month offer", "Book any wellness program this month and get a free mobility assessment with our coaches."),
        ("announcement", "New class times", "Starting next week, our evening HIIT classes move to 6:30pm to give commuters more room."),
    ]
    for ptype, title, body in posts:
        db.add(BusinessPost(business_user_id=business_ids[0], post_type=ptype, title=title, body=body, expires_at=datetime.now() + timedelta(days=30)))

    challenge = Challenge(business_user_id=business_ids[0], title="30-Day Step Challenge", metric_type="steps", target_value=250000, start_date=date.today() - timedelta(days=7), end_date=date.today() + timedelta(days=23))
    db.add(challenge)
    db.flush()
    cohort = Cohort(business_user_id=business_ids[0], cohort_name="Demo Wellness Cohort")
    db.add(cohort)
    db.flush()

    members = db.query(UserProfile).join(User, UserProfile.user_id == User.id).filter(User.role.in_(("registered", "premium"))).all()
    for profile in members:
        db.add(CohortMember(cohort_id=cohort.cohort_id, pseudonym_token=profile.pseudonym_token))
        score = random.Random(profile.pseudonym_token).randint(20000, 160000)
        db.add(ChallengeEntry(challenge_id=challenge.challenge_id, user_id=profile.user_id, participant_token=str(uuid.uuid4()), current_score=score))
    db.flush()


def seed_articles(db, admin_id):
    count = db.execute(text("SELECT COUNT(*) FROM educational_articles")).scalar()
    if count and count > 0:
        return
    articles = [
        ("sleep_science", "Why a consistent sleep window matters", "Keeping a regular bedtime trains your body clock and improves how refreshed you feel.", "Your body runs on a circadian rhythm. When you go to bed and wake up at roughly the same time each day, your sleep pressure builds and releases predictably.", False),
        ("recovery_pacing", "Active recovery: light movement on rest days", "Gentle activity on rest days supports circulation and can ease muscle soreness.", "Active recovery does not mean a hard workout. A 20-30 minute walk, easy cycling, or gentle yoga keeps blood flowing.", False),
        ("nutrition_habits", "Hydration and steady energy", "Small, consistent sips through the day beat one large intake before bed.", "Water supports nearly every process in your body. Rather than drinking a lot in the evening, spread your intake across the day.", False),
        ("cardio_training", "Pacing your cardio to feel sustainable", "Building aerobic fitness is about consistency, not one exhausting session.", "Mix intensities across the week: a couple of moderate sessions and one longer, easier session.", True),
    ]
    for i, (cat, title, summary, body, premium) in enumerate(articles):
        db.execute(
            text("""
                INSERT INTO educational_articles
                    (author_id, title, category, summary, content_body, is_premium_only, approval_status, published_at)
                VALUES (:author, :title, :cat, :summary, :body, :premium, 'approved', :published)
            """),
            {"author": admin_id, "title": title, "cat": cat, "summary": summary, "body": body, "premium": 1 if premium else 0, "published": datetime.now() - timedelta(days=i * 2)},
        )
    db.flush()


def seed_subscription(db, member_user_ids):
    if not member_user_ids:
        return
    plan = db.execute(text("SELECT plan_id FROM subscription_plans WHERE tier_code='premium'")).scalar()
    if not plan:
        return
    premium_users = db.query(User).filter(User.email.in_(["marcus.lee@demo.com", "sofia.reyes@demo.com", "mei.ling@demo.com"])).all()
    for u in premium_users:
        if db.query(UserSubscription).filter_by(user_id=u.id, status="active").first():
            continue
        db.add(UserSubscription(
            user_id=u.id, plan_id=plan, status="active",
            start_date=date.today() - timedelta(days=15), renewal_date=date.today() + timedelta(days=15),
        ))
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
        seed_articles(db, admin_ids[0])
        db.commit()
        seed_subscription(db, created_users)
        db.commit()
    finally:
        db.close()
