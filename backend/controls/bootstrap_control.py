"""Control Layer — Startup Migrations, Baseline Seed Provisioning & Core Constants."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import inspect, text

from entities.database import SessionLocal, engine, init_db
from entities.models import Challenge, PointTransaction, Product, SensitiveHealthProfile, SubscriptionPlan, User

DEFAULT_METRICS = {'sleep': 6.5, 'heartRate': 72, 'steps': 7500, 'fatigue': 5}
MEMBER_ROLES = ('registered', 'premium')
PROFILE_ROLES = {'member': MEMBER_ROLES, 'business': ('business',)}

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


def ensure_default_seed_data(db, logger=None):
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
        if logger:
            logger.exception('Could not ensure default seed data')


def ensure_column_migrations(logger=None):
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
            if logger:
                logger.warning('Skipping auto-migration for %s (run database/migrate_all.sql as MySQL admin if needed): %s', table_name, exc)
    try:
        PointTransaction.__table__.create(bind=engine, checkfirst=True)
    except Exception as exc:
        if logger:
            logger.warning('Could not verify point_transactions table: %s', exc)
    try:
        SensitiveHealthProfile.__table__.create(bind=engine, checkfirst=True)
    except Exception as exc:
        if logger:
            logger.warning('Could not verify sensitive_health_profiles table: %s', exc)


def run_startup_once(flask_app):
    """Initialize schema, column migrations, and baseline seed data once per app lifecycle."""
    if not hasattr(flask_app, 'db_initialized'):
        init_db()
        ensure_column_migrations(flask_app.logger)
        db = SessionLocal()
        try:
            ensure_default_seed_data(db, flask_app.logger)
        finally:
            db.close()
        flask_app.db_initialized = True
