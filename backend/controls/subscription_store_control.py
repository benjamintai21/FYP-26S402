"""Control Layer — Subscriptions, Points Ledger, Digital Storefront, Plan Generators & Library."""
from datetime import date, datetime, timedelta, timezone

from entities.database import SessionLocal
from entities.models import (
    DailyLog, EducationalArticle, FitnessGoal, GeneratedPlan, PointTransaction,
    Product, Purchase, Recommendation, SubscriptionPlan, User, UserPreference,
    UserProfile, UserSubscription,
)
from controls.bootstrap_control import MEMBER_ROLES, ensure_default_seed_data
from controls.medical_guardrail_control import evaluate_medical_guardrails
from controls.ml.config import SHORT_PLANS
from controls.pdpa_control import get_sensitive_health_record

WORKOUT_TEMPLATES = {
    'walking': {
        0: [
            {'title': 'Mindful Nasal Recovery Walk', 'summary': 'Nasal-breathing recovery walk to stimulate parasympathetic restoration.', 'warmup': '3 min gentle ankle rolls, knee hugs, and slow arm swings.', 'main': 'Leisurely pace in Zone 1 (90-110 bpm). Inhale 4s through nose, exhale 6s through nose.', 'cooldown': '3 min standing calf stretch and gentle hamstring stretch.', 'hr_zone': 'Zone 1 (< 110 bpm)', 'intensity': 'Light / Restorative', 'focus': 'Recovery & Circulation'},
            {'title': 'Post-Meal Glycemic Clearing Stroll', 'summary': 'Gentle rhythmic walk to clear glucose and enhance digestion without elevating cortisol.', 'warmup': '2 min marching in place with relaxed shoulders.', 'main': 'Continuous easy stroll with loose posture and relaxed arm rhythm.', 'cooldown': '3 min quadriceps stretch and thoracic spine openers.', 'hr_zone': 'Zone 1 (< 110 bpm)', 'intensity': 'Light / Restorative', 'focus': 'Metabolic Recovery'},
            {'title': 'Sunshine & Circadian Recovery Stroll', 'summary': 'Low-cadence outdoor stroll to reset natural circadian rhythms and loosen stiff joints.', 'warmup': '3 min neck rolls, hip circles, and deep diaphragmatic breaths.', 'main': 'Gentle 95-100 steps/min cadence on flat grass or paved path.', 'cooldown': '3 min chest opener and gentle forward fold.', 'hr_zone': 'Zone 1 (< 110 bpm)', 'intensity': 'Light / Restorative', 'focus': 'Circadian Rhythm & Mobility'},
        ],
        1: [
            {'title': 'Aerobic Zone 2 Power Walk', 'summary': 'Steady-state brisk walk building aerobic base and cardiovascular endurance.', 'warmup': '4 min dynamic warm-up: high knees, butt kicks, and torso twists.', 'main': 'Brisk conversational pace (115-125 steps/min) in Heart Rate Zone 2.', 'cooldown': '3 min decelerating pace and calf wall stretch.', 'hr_zone': 'Zone 2 (115-135 bpm)', 'intensity': 'Moderate / Aerobic Base', 'focus': 'Cardiovascular Endurance'},
            {'title': 'Incline & Terrain Pacing Walk', 'summary': 'Varied terrain walking workout to engage posterior chain and glutes.', 'warmup': '3 min flat walking warm-up with calf raises.', 'main': 'Rolling hill or 4% treadmill incline intervals (3 min incline, 2 min flat recovery x 4 sets).', 'cooldown': '4 min flat recovery and hip flexor kneeling stretch.', 'hr_zone': 'Zone 2 (120-138 bpm)', 'intensity': 'Moderate / Aerobic Base', 'focus': 'Posterior Chain & Stamina'},
            {'title': 'Postural Alignment Cadence Walk', 'summary': 'Core-activated brisk walk emphasizing scapular retraction and arm drive.', 'warmup': '3 min shoulder dislocates, chest expands, and lateral leg swings.', 'main': 'Continuous brisk stride focusing on tall spinal posture and rhythmic breathing.', 'cooldown': '3 min doorway pec stretch and seated hamstring stretch.', 'hr_zone': 'Zone 2 (115-135 bpm)', 'intensity': 'Moderate / Aerobic Base', 'focus': 'Postural Core & Aerobic'},
        ],
        2: [
            {'title': 'High-Energy Power Interval Surges', 'summary': 'High-tempo walking intervals alternating brisk surges with active recovery.', 'warmup': '5 min dynamic walking drills: high knee marches and walking lunges.', 'main': 'Surge intervals: 2 min fast power walk (135+ SPM, Zone 3) followed by 1 min recovery walk x 6 rounds.', 'cooldown': '4 min easy stroll and full lower body stretches.', 'hr_zone': 'Zone 3/4 (135-155 bpm)', 'intensity': 'High Energy / Peak Output', 'focus': 'Anaerobic Threshold & Caloric Burn'},
            {'title': 'Fast-Cadence Outdoor Tempo Walk', 'summary': 'Sustained rapid cadence walk testing cardiovascular speed and leg turnover.', 'warmup': '4 min walking heel-to-toe rolls and dynamic quad stretches.', 'main': 'Sustained fast pace targeting 130-140 steps/min with active 90-degree arm swing.', 'cooldown': '5 min gradual slow stroll and standing hamstring/calf stretches.', 'hr_zone': 'Zone 3 (130-148 bpm)', 'intensity': 'High Energy / Peak Output', 'focus': 'Cadence Speed & Aerobic Power'},
        ],
    },
    'cycling': {
        0: [
            {'title': 'Low-Cadence Recovery Flush', 'summary': 'Low-resistance gentle spin to circulate blood and clear metabolic byproducts.', 'warmup': '5 min zero-resistance gentle pedaling at 75 RPM.', 'main': 'Smooth effortless spinning in Zone 1 (< 110 bpm) with rhythmic breathing.', 'cooldown': '3 min ultra-slow pedal down and standing quad stretch.', 'hr_zone': 'Zone 1 (< 110 bpm)', 'intensity': 'Light / Restorative', 'focus': 'Lactic Flush & Joint Decompression'},
            {'title': 'Smooth Ergonomic Fluidity Spin', 'summary': 'Easy seated cruise alternating upright and light drop handlebar positions.', 'warmup': '4 min easy pedaling focusing on smooth circular pedal strokes.', 'main': 'Continuous gentle cadence (75-80 RPM) with minimal knee stress.', 'cooldown': '3 min slow spin and off-bike hamstring stretch.', 'hr_zone': 'Zone 1 (< 110 bpm)', 'intensity': 'Light / Restorative', 'focus': 'Low-Impact Circulation'},
        ],
        1: [
            {'title': 'Aerobic Base Cadence Spin', 'summary': 'Consistent steady-state aerobic spin to build mitochondrial density.', 'warmup': '5 min gradual gear build-up to 85 RPM.', 'main': 'Steady Zone 2 pedaling at 85-90 RPM with light to moderate resistance.', 'cooldown': '4 min low-gear spin down and calf stretch.', 'hr_zone': 'Zone 2 (120-140 bpm)', 'intensity': 'Moderate / Aerobic Base', 'focus': 'Aerobic Efficiency'},
            {'title': 'Cadence Shift Intervals', 'summary': 'Pedaling efficiency intervals alternating moderate and fast spin rates.', 'warmup': '5 min progressive cadence warm-up.', 'main': 'Intervals: 3 min steady at 80 RPM, 2 min fast spin at 95 RPM x 4 cycles.', 'cooldown': '4 min easy recovery spin.', 'hr_zone': 'Zone 2/3 (125-142 bpm)', 'intensity': 'Moderate / Aerobic Base', 'focus': 'Neuromuscular Pedaling Speed'},
        ],
        2: [
            {'title': 'High-Cadence Surge Pyramid', 'summary': 'Short high-intensity power surges alternating with aerobic recovery.', 'warmup': '5 min cadence build to 90 RPM.', 'main': 'Pyramid surges: 45 sec surge at 105+ RPM, 75 sec active recovery spin x 8 sets.', 'cooldown': '5 min gentle flush spin and glute stretch.', 'hr_zone': 'Zone 3/4 (140-160 bpm)', 'intensity': 'High Energy / Peak Output', 'focus': 'Peak Power & Anaerobic Capacity'},
            {'title': 'Simulated Hill Climb Power Intervals', 'summary': 'High-resistance seated and standing climbs to build muscular endurance.', 'warmup': '5 min flat spinning warm-up.', 'main': 'Resistance climb: 3 min heavy climb at 65-70 RPM, 2 min fast flat spin x 4 rounds.', 'cooldown': '5 min easy spin and full lower body stretches.', 'hr_zone': 'Zone 3/4 (138-158 bpm)', 'intensity': 'High Energy / Peak Output', 'focus': 'Muscular Endurance & Power'},
        ],
    },
    'yoga': {
        0: [
            {'title': 'Restorative Yin & Decompression Flow', 'summary': 'Deep passive stretches held with slow diaphragmatic breaths to relieve fatigue.', 'warmup': '3 min Cat-Cow spinal flexion and Child’s Pose breathing.', 'main': 'Restorative holds (2 min each): Reclined Pigeon, Seated Forward Fold, Supported Bridge, Supine Twist.', 'cooldown': '4 min Savasana with 4-7-8 relaxation breathing.', 'hr_zone': 'Restorative (< 95 bpm)', 'intensity': 'Gentle / Restorative', 'focus': 'Parasympathetic Nervous System Reset'},
            {'title': 'Lower Back & Hip Opening Decompression', 'summary': 'Low-impact mat routine to release tight hip flexors and lower lumbar tension.', 'warmup': '3 min gentle pelvic tilts and knee-to-chest hugs.', 'main': 'Floor sequence: Low Lunge with knee on mat, Downward Dog pedal, Figure-4 hip stretch.', 'cooldown': '4 min Legs-Up-The-Wall pose to drain metabolic fluid.', 'hr_zone': 'Restorative (< 95 bpm)', 'intensity': 'Gentle / Restorative', 'focus': 'Lumbar & Hip Mobility'},
        ],
        1: [
            {'title': 'Vinyasa Balance & Core Flow', 'summary': 'Flowing standing sequence connecting breath with functional joint stability.', 'warmup': '4 min Sun Salutation A (Surya Namaskar) warm-up cycles.', 'main': 'Standing sequence: Warrior II, Extended Side Angle, Chair Pose, Tree Pose balance.', 'cooldown': '4 min Seated Forward Fold and Savasana.', 'hr_zone': 'Zone 1/2 (100-120 bpm)', 'intensity': 'Moderate / Functional Flow', 'focus': 'Balance & Core Stability'},
            {'title': 'Athletic Mobility & Hip Opening', 'summary': 'Targeted yoga flow for runners, walkers, and cyclists to open chest and hips.', 'warmup': '3 min dynamic shoulder rolls and wrist rotations.', 'main': 'Athletic sequence: Crescent Lunge with twist, Cobra hold, Lizard pose, Plank hold.', 'cooldown': '4 min Reclined Butterfly and deep belly breathing.', 'hr_zone': 'Zone 1/2 (100-120 bpm)', 'intensity': 'Moderate / Functional Flow', 'focus': 'Athletic Mobility & Flexibility'},
        ],
        2: [
            {'title': 'Power Vinyasa Strength & Stamina', 'summary': 'Athletic high-energy yoga flow building muscular endurance and mental stamina.', 'warmup': '5 min Sun Salutation B with Chaturanga flows.', 'main': 'Strength sequence: Warrior III balance, Crow Pose progression, Extended Triangle, Chair pose pulses.', 'cooldown': '4 min restorative spinal twists and Savasana.', 'hr_zone': 'Zone 2/3 (120-140 bpm)', 'intensity': 'High Energy / Strength Flow', 'focus': 'Total Body Strength & Dynamic Balance'},
            {'title': 'Dynamic Core & Inversion Flow', 'summary': 'Core-centric athletic practice to develop deep abdominal stabilizers.', 'warmup': '4 min Cat-Cow and Dolphin pose shoulder openers.', 'main': 'Core sequence: Boat Pose crunches, Side Plank lifts, High Lunge twists, Forearm Plank holds.', 'cooldown': '4 min Child’s Pose and deep diaphragmatic recovery.', 'hr_zone': 'Zone 2/3 (120-138 bpm)', 'intensity': 'High Energy / Strength Flow', 'focus': 'Core Strength & Shoulder Stability'},
        ],
    },
}

MEAL_TEMPLATES = {
    0: [
        {'title': 'Anti-Inflammatory & Recovery Fuel', 'macros': '48g Protein · 185g Carbs · 42g Healthy Fats (~1,850 kcal)', 'breakfast': 'Golden Turmeric Oatmeal with chia seeds, wild blueberries, and crushed walnuts.', 'lunch': 'Warm Moroccan Lentil & Sweet Potato Stew with baby spinach and lemon squeeze.', 'snack': 'Crisp apple slices with cinnamon and roasted almond butter.', 'dinner': 'Pan-seared herbed organic tofu with warm quinoa, roasted broccoli, and creamy tahini drizzle.'},
        {'title': 'Gut-Health & Micronutrient Booster', 'macros': '45g Protein · 190g Carbs · 38g Healthy Fats (~1,800 kcal)', 'breakfast': 'Blueberry Chia Pudding with ground flaxseed and sliced almonds.', 'lunch': 'Ginger Carrot Soup paired with a warm Edamame & Brown Rice bowl.', 'snack': 'Steamed edamame pods sprinkled with sea salt and sesame seeds.', 'dinner': 'Spiced Red Lentil Dal with steamed basmati rice and roasted turmeric cauliflower.'},
        {'title': 'Gentle Digestion Whole-Foods Blueprint', 'macros': '46g Protein · 180g Carbs · 40g Healthy Fats (~1,820 kcal)', 'breakfast': 'Creamy Rolled Oats with banana slices and toasted pumpkin seeds.', 'lunch': 'Miso-Glazed Tofu with steamed bok choy, carrots, and brown rice.', 'snack': 'Warm chamomile tea with a handful of raw walnuts.', 'dinner': 'Hearty Vegetable & White Bean Minestrone with seeded whole-grain sourdough.'},
    ],
    1: [
        {'title': 'Sustained Glycogen & Plant Power', 'macros': '62g Protein · 220g Carbs · 48g Healthy Fats (~2,100 kcal)', 'breakfast': 'Spiced Tofu Scramble with bell peppers, baby spinach, nutritional yeast, and seeded toast.', 'lunch': 'Mediterranean Chickpea & Quinoa Bowl with diced cucumbers, cherry tomatoes, and kalamata olives.', 'snack': 'Raw energy trail mix with pumpkin seeds, dried cranberries, and almonds.', 'dinner': 'Hearty Black Bean & Lentil Chili with avocado slices and steamed brown rice.'},
        {'title': 'Clean Energy & Metabolic Rhythm', 'macros': '58g Protein · 215g Carbs · 45g Healthy Fats (~2,050 kcal)', 'breakfast': 'Overnight Rolled Oats with hemp seeds, sliced banana, and pure maple drizzle.', 'lunch': 'Sesame Ginger Tempeh Stir-fry with snap peas, bell peppers, and jasmine brown rice.', 'snack': 'Berry Antioxidant Smoothie with plant protein powder and chia seeds.', 'dinner': 'Slow-simmered Chickpea Curry with baby spinach, basmati rice, and warm roti.'},
        {'title': 'Mediterranean Whole-Grain Balance', 'macros': '60g Protein · 225g Carbs · 46g Healthy Fats (~2,080 kcal)', 'breakfast': 'Avocado and sprouted sourdough toast topped with hemp hearts and microgreens.', 'lunch': 'Green Goddess Quinoa Salad with edamame, shredded kale, and avocado-lime dressing.', 'snack': 'Carrot sticks and whole-wheat pita with traditional garlic hummus.', 'dinner': 'Baked Stuffed Sweet Potato with seasoned black beans, corn salsa, and cashew cream.'},
    ],
    2: [
        {'title': 'High-Protein Muscle Recovery & Peak Output', 'macros': '78g Protein · 245g Carbs · 52g Healthy Fats (~2,350 kcal)', 'breakfast': 'High-Protein Oatmeal with peanut butter, plant protein isolate, chia seeds, and banana.', 'lunch': 'Giant Tempeh & Avocado Macro Bowl with warm quinoa, roasted sweet potatoes, and tahini.', 'snack': 'Roasted salted edamame and a dark chocolate square.', 'dinner': 'Rich Lentil & Bean Bolognese over whole-wheat pasta with side garlic roasted asparagus.'},
        {'title': 'Athletic Stamina & Amino Acid Fuel', 'macros': '75g Protein · 240g Carbs · 50g Healthy Fats (~2,300 kcal)', 'breakfast': 'Chickpea Flour Herb Frittata with baby spinach, tomatoes, and avocado toast.', 'lunch': 'Smoky Barbecue Tofu Wrap with shredded purple cabbage, avocado, and brown rice.', 'snack': 'Protein smoothie with frozen wild berries, peanut butter, and soy milk.', 'dinner': 'Spiced Black Bean and Red Quinoa Power Skillet with homemade guacamole and cilantro.'},
        {'title': 'Peak Energy & Cellular Replenishment', 'macros': '74g Protein · 250g Carbs · 48g Healthy Fats (~2,280 kcal)', 'breakfast': 'Warm Quinoa Porridge with almond butter, hemp hearts, and fresh strawberries.', 'lunch': 'Edamame Soba Noodle Salad with sesame ginger dressing, shredded carrots, and crushed peanuts.', 'snack': 'Homemade protein power bites with oats, dates, and flaxseed.', 'dinner': 'Lentil Shepherds Pie with mashed cauliflower-potato crust and steamed green beans.'},
    ],
}

GOAL_MEAL_TEMPLATES = {
    'high_protein': [
        {'title': 'Lean Muscle & High-Protein Fuel', 'macros': '135g Protein · 180g Carbs · 52g Healthy Fats (~1,730 kcal)', 'breakfast': '3-Egg White & Whole-Egg Omelette with baby spinach, feta, and 2 slices whole-grain toast.', 'lunch': 'Grilled Chicken Breast (180g) over quinoa, roasted broccoli, and lemon-herb olive oil.', 'snack': 'Greek Yogurt (200g) topped with 15g whey/soy protein isolate, chia seeds, and berries.', 'dinner': 'Pan-seared Wild Salmon (170g) with roasted sweet potato wedges and steamed asparagus.'},
        {'title': 'Strength & Recovery Protein Blueprint', 'macros': '142g Protein · 195g Carbs · 50g Healthy Fats (~1,800 kcal)', 'breakfast': 'High-Protein Overnight Oats with Greek yogurt, 1 scoop protein powder, and sliced almonds.', 'lunch': 'Seared Beef Sirloin Strips with edamame, brown rice, snap peas, and ginger-soy glaze.', 'snack': 'Cottage Cheese (180g) with pineapple chunks and roasted pumpkin seeds.', 'dinner': 'Herb-baked Cod Fillet with herb-roasted chickpeas, baby kale, and garlic green beans.'},
        {'title': 'Active Lean Mass & Amino Balance', 'macros': '130g Protein · 185g Carbs · 48g Healthy Fats (~1,690 kcal)', 'breakfast': 'Smoked Salmon & Poached Eggs on sprouted rye toast with mashed avocado.', 'lunch': 'Turkey & Black Bean Power Bowl with brown rice, corn, salsa, and Greek yogurt crema.', 'snack': '2 Hard-boiled eggs with roasted edamame and cherry tomatoes.', 'dinner': 'Grilled Chicken Thighs (skinless) with roasted cauliflower mash and sautéed garlic spinach.'},
    ],
    'high_vitamins': [
        {'title': 'Micronutrient & Antioxidant Vitality', 'macros': '72g Protein · 210g Carbs · 54g Healthy Fats (~1,610 kcal) · High Vit A/C/E/K', 'breakfast': 'Citrus & Berry Smoothie Bowl (orange, kiwi, blueberries, spinach, chia seeds, walnuts).', 'lunch': 'Rainbow Kale & Quinoa Salad with roasted red bell peppers, avocado, pumpkin seeds, and grilled salmon.', 'snack': 'Fresh Guava & Kiwi slices with raw almonds (rich in Vitamin C & Vitamin E).', 'dinner': 'Baked Herb Chicken with roasted sweet potato (Vitamin A), Brussels sprouts, and broccoli.'},
        {'title': 'Immune & Cellular Recovery Greens', 'macros': '68g Protein · 205g Carbs · 52g Healthy Fats (~1,560 kcal) · High Folate/B-Complex', 'breakfast': 'Spinach, Mushroom & Red Pepper Frittata with fresh grapefruit half and seeded toast.', 'lunch': 'Mediterranean Sardine or Chickpea Salad with tomatoes, cucumbers, parsley, olives, and lemon.', 'snack': 'Carrot & Bell Pepper sticks with garlic-tahini hummus and sunflower seeds.', 'dinner': 'Garlic Ginger Tofu & Bok Choy Stir-fry with shiitake mushrooms, carrots, and brown rice.'},
        {'title': 'Phytonutrient & Mineral Booster', 'macros': '75g Protein · 200g Carbs · 50g Healthy Fats (~1,550 kcal) · High Potassium/Magnesium', 'breakfast': 'Greek Yogurt Parfait with pomegranate seeds, mango, flaxseed, and toasted pecans.', 'lunch': 'Roasted Beetroot, Lentil & Watercress Bowl with goat cheese, walnuts, and citrus vinaigrette.', 'snack': 'Steamed edamame with fresh orange wedges and a square of 85% dark chocolate.', 'dinner': 'Seared Mackerel with turmeric-roasted cauliflower, swiss chard, and wild rice.'},
    ],
    'balanced': [
        {'title': 'Balanced Whole-Food Daily Rhythm', 'macros': '95g Protein · 210g Carbs · 58g Healthy Fats (~1,740 kcal)', 'breakfast': 'Rolled Oats cooked with milk, topped with banana, peanut butter, and flaxseeds.', 'lunch': 'Grilled Chicken & Avocado Whole-Wheat Wrap with mixed greens and side tomato soup.', 'snack': 'Apple slices with natural almond butter and a handful of walnuts.', 'dinner': 'Baked Teriyaki Salmon with steamed jasmine rice, bok choy, and sesame broccoli.'},
        {'title': 'Mediterranean Everyday Fuel', 'macros': '92g Protein · 215g Carbs · 60g Healthy Fats (~1,760 kcal)', 'breakfast': '2 Scrambled Eggs with whole-grain sourdough toast, roasted tomatoes, and berries.', 'lunch': 'Greek Chicken & Farro Bowl with cucumber, olives, feta, and lemon-oregano dressing.', 'snack': 'Plain yogurt with honey, sliced figs, and pistachios.', 'dinner': 'Lemon-Herb Baked Sea Bass with roasted baby potatoes and charred zucchini.'},
        {'title': 'Steady Energy & Recovery Balance', 'macros': '98g Protein · 205g Carbs · 56g Healthy Fats (~1,710 kcal)', 'breakfast': 'Whole-wheat pancakes topped with Greek yogurt, blueberries, and maple drizzle.', 'lunch': 'Tuna & White Bean Salad over arugula with whole-grain crackers and olive oil.', 'snack': 'Roasted chickpeas and a crisp pear.', 'dinner': 'Lean Stir-fried Beef & Broccoli with bell peppers and steamed brown rice.'},
    ],
}

SUPPORTED_MEAL_STYLES = {'high_protein', 'high_vitamins', 'balanced', 'vegetarian', 'vegan'}
FREE_MONTHLY_GENERATOR_QUOTA = 5


def _award_points(db, user, amount, source_type, description, reference_key=None):
    """Award or deduct Healthy360 points idempotently when reference_key is provided."""
    if reference_key:
        existing = db.query(PointTransaction).filter_by(user_id=user.id, reference_key=reference_key).first()
        if existing:
            return 0
    user.points_balance = max(0, int(getattr(user, 'points_balance', 0) or 0) + int(amount))
    db.add(PointTransaction(
        user_id=user.id, amount=int(amount), source_type=source_type,
        reference_key=reference_key, description=description[:255],
    ))
    return int(amount)


def _points_cost_for_product(p):
    explicit = int(getattr(p, 'points_cost', 0) or 0)
    return explicit if explicit > 0 else max(50, int(p.price_cents or 0))


def refresh_subscription_role(db, user):
    if user.role not in MEMBER_ROLES:
        return
    sub = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).first()
    if sub:
        eligible = sub.status in ('active', 'cancelled') and sub.renewal_date >= date.today()
        role = 'premium' if eligible else 'registered'
        changed = False
        if not eligible and sub.status != 'expired':
            sub.status = 'expired'
            changed = True
        if user.role != role:
            user.role = role
            changed = True
        if changed:
            db.commit()


def _generator_quota_payload(db, user):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used_this_month = db.query(GeneratedPlan).filter(
        GeneratedPlan.user_id == user.id, GeneratedPlan.created_at >= month_start
    ).count()
    if user.role == 'premium':
        return {'limit': None, 'used': used_this_month, 'remaining': None, 'unlimited': True}
    return {
        'limit': FREE_MONTHLY_GENERATOR_QUOTA, 'used': used_this_month,
        'remaining': max(0, FREE_MONTHLY_GENERATOR_QUOTA - used_this_month), 'unlimited': False,
    }


def _article_payload(article):
    return {
        'id': article.article_id, 'title': article.title, 'category': article.category,
        'summary': article.summary, 'content': article.content_body,
        'authorName': getattr(article, 'author_name', None) or 'Healthy360 Editorial Team',
        'authorCredentials': getattr(article, 'author_credentials', None) or 'Verified Wellness Professional',
        'readTimeMinutes': getattr(article, 'read_time_minutes', None) or 6,
        'references': getattr(article, 'references_json', None) or [],
        'status': article.approval_status,
        'publishedAt': article.published_at.isoformat() if getattr(article, 'published_at', None) else None,
    }


def _annual_savings_label(price_monthly: float, price_annual: float):
    if price_monthly > 0 and price_annual > 0 and price_annual < price_monthly * 12:
        pct = round((1.0 - (price_annual / (price_monthly * 12.0))) * 100)
        if pct > 0:
            return f'Save {pct}%'
    return None


def _resolve_plan_annual_price(db, plan):
    if plan.tier_code == 'premium':
        prod = db.query(Product).filter_by(product_code='subscription_premium_annual').first()
        if prod and prod.price_cents is not None:
            return round(float(prod.price_cents) / 100.0, 2)
        return 95.0
    return 0.0


def public_plans_ctrl():
    db = SessionLocal()
    try:
        plans = db.query(SubscriptionPlan).filter_by(is_active=True).order_by(SubscriptionPlan.plan_id).all()
        if not plans:
            ensure_default_seed_data(db)
            plans = db.query(SubscriptionPlan).filter_by(is_active=True).order_by(SubscriptionPlan.plan_id).all()
        payload = []
        for plan in plans:
            monthly_val = float(plan.price_monthly)
            annual_val = _resolve_plan_annual_price(db, plan)
            payload.append({
                'tierCode': plan.tier_code,
                'planName': plan.plan_name,
                'priceMonthly': monthly_val,
                'priceAnnual': annual_val,
                'annualPrice': annual_val,
                'annualSavings': _annual_savings_label(monthly_val, annual_val),
                'currency': plan.currency,
                'benefits': plan.benefits_json,
            })
        return {'plans': payload}, 200
    finally:
        db.close()


def subscription_ctrl(user_id: str, method: str, data=None):
    if method == 'POST' and (not isinstance(data, dict) or data.get('action') not in ('start', 'cancel', 'renew')):
        return {'error': 'Invalid subscription action'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).with_for_update().one()
        plan = db.query(SubscriptionPlan).filter_by(tier_code='premium', is_active=True).first()
        if not plan:
            ensure_default_seed_data(db)
            plan = db.query(SubscriptionPlan).filter_by(tier_code='premium', is_active=True).first()
        if not plan:
            return {'error': 'Premium plan is not configured'}, 503

        current = db.query(UserSubscription).filter_by(user_id=user.id).order_by(UserSubscription.subscription_id.desc()).first()
        today = date.today()
        if method == 'POST':
            action = data['action']
            cycle = data.get('billing_cycle', 'monthly') if isinstance(data, dict) else 'monthly'
            duration_days = 365 if cycle == 'annual' else 30
            charge = False

            if action == 'start':
                if current and current.renewal_date >= today and current.status in ('active', 'cancelled'):
                    return {'error': 'You already have an active subscription'}, 409
                current = UserSubscription(user_id=user.id, plan_id=plan.plan_id, status='active',
                                           start_date=today, renewal_date=today + timedelta(days=duration_days))
                db.add(current)
                charge = True
            elif action == 'cancel':
                if not current or current.status != 'active' or current.renewal_date < today:
                    return {'error': 'No active subscription to cancel'}, 409
                current.status = 'cancelled'
                current.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
            else:
                if not current:
                    return {'error': 'Purchase a subscription first'}, 409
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
                resolved_annual = _resolve_plan_annual_price(db, plan)
                charge_cents = int(round((resolved_annual if cycle == 'annual' else float(plan.price_monthly)) * 100))
                if not sub_product:
                    sub_product = Product(
                        product_code=prod_code, product_type='subscription',
                        title='Healthy360 Plus (Annual)' if cycle == 'annual' else 'Healthy360 Plus (Monthly)',
                        description='Monthly or annual premium subscription unlocking personalized plan generators and AI insights.',
                        content_json={'billing_period': cycle},
                        price_cents=charge_cents,
                        currency=plan.currency or 'SGD', is_active=True, premium_only=True,
                    )
                    db.add(sub_product)
                    db.flush()
                else:
                    sub_product.price_cents = charge_cents
                db.add(Purchase(user_id=user.id, product_id=sub_product.product_id,
                                amount_cents=charge_cents, currency=plan.currency or sub_product.currency, status='completed'))
                db.flush()
                user.role = 'premium'
            db.commit()

        sub_product_ids = [p.product_id for p in db.query(Product.product_id).filter_by(product_type='subscription').all()]
        past_purchases = []
        if sub_product_ids:
            records = db.query(Purchase).filter(
                Purchase.user_id == user.id, Purchase.product_id.in_(sub_product_ids), Purchase.status == 'completed'
            ).order_by(Purchase.purchased_at.desc()).limit(10).all()
            past_purchases = [{
                'id': rec.purchase_id, 'amount_cents': rec.amount_cents, 'currency': rec.currency,
                'purchased_at': rec.purchased_at.isoformat() if rec.purchased_at else None,
                'receipt_no': f'REC-{rec.purchase_id:06d}',
            } for rec in records]

        monthly_price = float(plan.price_monthly)
        annual_price = _resolve_plan_annual_price(db, plan)
        return {
            'mode': 'subscription_purchase', 'plan': plan.plan_name,
            'referencePrice': monthly_price, 'annualPrice': annual_price,
            'annualSavings': _annual_savings_label(monthly_price, annual_price), 'currency': plan.currency, 'benefits': plan.benefits_json,
            'paymentMethod': 'simulated',
            'subscription': None if not current else {
                'status': current.status, 'startDate': current.start_date.isoformat(),
                'accessUntil': current.renewal_date.isoformat(),
            },
            'role': user.role, 'receipts': past_purchases,
        }, 200
    finally:
        db.close()


def premium_plans_ctrl(user_id: str, method: str, data=None, logger=None):
    if method == 'POST' and (not isinstance(data, dict) or data.get('type') not in ('workout', 'meal')):
        return {'error': 'Choose workout or meal'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if method == 'POST':
            quota = _generator_quota_payload(db, user)
            if not quota['unlimited'] and quota['remaining'] <= 0:
                return {'error': f'Free-tier monthly generation limit reached ({quota["limit"]}/{quota["limit"]} used). Upgrade to Plus for unlimited plans.', 'quota': quota}, 403
            recommendation = db.query(Recommendation).join(
                DailyLog, Recommendation.log_id == DailyLog.log_id
            ).join(
                UserProfile, DailyLog.pseudonym_token == UserProfile.pseudonym_token
            ).filter(
                UserProfile.user_id == user.id, Recommendation.response_json.isnot(None)
            ).order_by(Recommendation.rec_id.desc()).first()
            if not recommendation:
                return {'error': 'Complete a daily check-in before generating ideas'}, 409
            response = recommendation.response_json
            level = response.get('plan_level') if isinstance(response, dict) else None
            label = response.get('recommendation') if isinstance(response, dict) else None
            if type(level) is not int or level not in SHORT_PLANS or not isinstance(label, str) or not label:
                if logger:
                    logger.error('Saved recommendation has an invalid recovery level')
                return {'error': 'Saved recommendation is unavailable; complete a new check-in'}, 409
            prefs = db.query(UserPreference).filter_by(user_id=user.id).first()
            profile = db.query(UserProfile).filter_by(user_id=user.id).first()
            sensitive = get_sensitive_health_record(db, profile.pseudonym_token) if profile else {'conditions': []}
            guardrails = evaluate_medical_guardrails(sensitive['conditions'], raw_plan_level=level)
            effective_level = guardrails['adjusted_plan_level']
            goals = db.query(FitnessGoal).filter_by(user_id=user.id, status='active').all()
            goal_titles = [goal.title for goal in goals]
            existing_count = db.query(GeneratedPlan).filter_by(user_id=user.id, plan_type=data['type']).count()

            if data['type'] == 'workout':
                minutes = prefs.available_minutes_per_day if prefs else 45
                if minutes < 1:
                    return {'error': 'Set a positive amount of available time first'}, 400
                requested = [item.lower() for item in (prefs.workout_preferences_json or [])] if prefs else []
                supported = {'walking', 'cycling', 'yoga'}
                supported_requested = [item for item in requested if item in supported]
                categories = {goal.category for goal in goals}
                modality_input = (data.get('modality') or '').lower()
                if modality_input in supported:
                    activity = modality_input
                elif 'steps' in categories and (not supported_requested or 'walking' in supported_requested):
                    activity = 'walking'
                elif supported_requested:
                    activity = supported_requested[0]
                else:
                    activity = 'walking'

                raw_dur = data.get('duration')
                if raw_dur is not None:
                    try:
                        duration = max(10, min(int(raw_dur), 90))
                    except (TypeError, ValueError):
                        duration = min(minutes, 30)
                else:
                    duration = min(minutes, 30)

                routines = WORKOUT_TEMPLATES.get(activity, {}).get(effective_level, WORKOUT_TEMPLATES['walking'][0])
                routine = routines[existing_count % len(routines)]
                notes_text = 'General lifestyle ideas, not a medical or exercise prescription. Choose a comfortable pace and stop if uncomfortable.'
                if guardrails['summary_notice']:
                    notes_text = f"{guardrails['summary_notice']} {notes_text}"
                payload = {
                    'notes': notes_text,
                    'goals': goal_titles, 'preferences': requested, 'minutes': duration,
                    'items': [
                        f'Session 1 ({activity.capitalize()} · {duration} min): {routine["summary"]}',
                        f'Warm-up (3-5 min): {routine["warmup"]}',
                        f'Main Workout ({duration} min): {routine["main"]}',
                        f'Cool-down & Flexibility: {routine["cooldown"]}',
                    ],
                    'routineTitle': routine['title'], 'modality': activity,
                    'intensityZone': routine['hr_zone'], 'intensity': routine['intensity'],
                    'focus': routine['focus'], 'warmup': routine['warmup'],
                    'mainBlock': routine['main'], 'cooldown': routine['cooldown'],
                    'safetyGuardrails': guardrails,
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
                dietary_input = (data.get('dietary') or '').lower().replace(' ', '_').replace('-', '_')
                medical_keywords = ('allergy', 'allergic', 'nut', 'peanut', 'gluten', 'celiac', 'dairy', 'lactose', 'diabetic', 'renal', 'shellfish', 'soy', 'egg')
                has_medical_restriction = any(any(kw in item for kw in medical_keywords) for item in dietary)
                if has_medical_restriction or (dietary_input not in SUPPORTED_MEAL_STYLES and any(item not in SUPPORTED_MEAL_STYLES for item in dietary)):
                    return {'error': 'Meal ideas support high protein, high vitamins, balanced, vegetarian, and vegan styles only; medical restrictions or allergies cannot be checked safely'}, 400

                diet_type = dietary_input if dietary_input in SUPPORTED_MEAL_STYLES else (dietary[0] if dietary else 'high_protein')
                meal_sets = GOAL_MEAL_TEMPLATES[diet_type] if diet_type in GOAL_MEAL_TEMPLATES else MEAL_TEMPLATES.get(effective_level, MEAL_TEMPLATES[1])
                meal_set = meal_sets[existing_count % len(meal_sets)]
                meal_notes = 'General meal ideas only. Verify every ingredient and label against your own allergies and dietary needs; this is not nutritional or medical advice.'
                if guardrails['has_precautions']:
                    extra_meal_notes = ' '.join(c['mealNote'] for c in guardrails['active_conditions'] if c.get('mealNote'))
                    if extra_meal_notes:
                        meal_notes = f'{extra_meal_notes} {meal_notes}'
                payload = {
                    'notes': meal_notes,
                    'goals': goal_titles, 'preferences': dietary,
                    'items': [
                        f'Breakfast: {meal_set["breakfast"]}', f'Lunch: {meal_set["lunch"]}',
                        f'Recovery Snack: {meal_set["snack"]}', f'Dinner: {meal_set["dinner"]}',
                    ],
                    'menuTitle': meal_set['title'], 'macroHighlight': meal_set['macros'],
                    'dietType': diet_type.replace('_', ' '),
                    'breakfast': meal_set['breakfast'], 'lunch': meal_set['lunch'],
                    'snack': meal_set['snack'], 'dinner': meal_set['dinner'],
                    'safetyGuardrails': guardrails,
                }
                title = f"{meal_set['title']} ({diet_type.replace('_', ' ').title()})"

            payload.update({'recoveryLevel': effective_level, 'recommendationId': recommendation.rec_id, 'recoveryRecommendation': label})
            db.add(GeneratedPlan(user_id=user.id, plan_type=data['type'], title=title, plan_payload_json=payload))
            db.commit()

        plans = db.query(GeneratedPlan).filter_by(user_id=user.id).order_by(GeneratedPlan.plan_id.desc()).limit(50).all()
        return {
            'plans': [{'id': p.plan_id, 'type': p.plan_type, 'title': p.title, 'details': p.plan_payload_json} for p in plans],
            'quota': _generator_quota_payload(db, user),
        }, (201 if method == 'POST' else 200)
    finally:
        db.close()


def delete_premium_plan_ctrl(user_id: str, plan_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        plan = db.query(GeneratedPlan).filter_by(plan_id=plan_id, user_id=user.id).first()
        if not plan:
            return {'error': 'Plan not found'}, 404
        db.delete(plan)
        db.commit()
        return {'message': 'Plan deleted successfully', 'plan_id': plan_id}, 200
    finally:
        db.close()


def premium_articles_ctrl():
    db = SessionLocal()
    try:
        articles = db.query(EducationalArticle).filter_by(approval_status='approved').order_by(EducationalArticle.article_id.desc()).all()
        return {'articles': [_article_payload(article) for article in articles]}, 200
    finally:
        db.close()


def premium_goal_insights_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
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
        return {'insights': insights}, 200
    finally:
        db.close()


def get_products_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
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
                'id': p.product_id, 'code': p.product_code, 'type': p.product_type,
                'title': p.title, 'description': p.description, 'content': p.content_json,
                'price_cents': p.price_cents, 'points_cost': _points_cost_for_product(p),
                'currency': p.currency, 'premium_only': p.premium_only, 'is_active': p.is_active,
                'sponsor_name': getattr(p, 'sponsor_name', None), 'is_sponsored': bool(getattr(p, 'is_sponsored', False)),
            })
        return {'products': result}, 200
    finally:
        db.close()


def purchase_product_ctrl(user_id: str, product_id: int, data=None):
    use_points_discount = bool(data.get('usePointsDiscount')) if isinstance(data, dict) else False
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        product = db.query(Product).filter_by(product_id=product_id, is_active=True).first()
        if not product:
            return {'error': 'Product not found'}, 404
        if product.premium_only and user.role != 'premium':
            return {'error': 'Premium subscription required for this product'}, 403
        existing = db.query(Purchase).filter_by(user_id=user.id, product_id=product_id, status='completed').first()
        if existing:
            return {'error': 'Already purchased', 'purchase_id': existing.purchase_id}, 409

        final_amount_cents = int(product.price_cents)
        points_spent = discount_cents = 0
        if use_points_discount and final_amount_cents > 0 and (user.points_balance or 0) > 0:
            discount_cents = min(final_amount_cents, int(user.points_balance or 0))
            points_spent = discount_cents
            final_amount_cents -= discount_cents
            _award_points(db, user, -points_spent, 'discount_redemption', f'Points discount on {product.title}')

        purchase = Purchase(user_id=user.id, product_id=product_id, amount_cents=final_amount_cents,
                            currency=product.currency, status='completed')
        db.add(purchase)
        db.commit()
        return {
            'purchase': {
                'id': purchase.purchase_id, 'product_id': product_id,
                'amount_cents': purchase.amount_cents, 'currency': purchase.currency,
                'purchased_at': purchase.purchased_at.isoformat(),
            },
            'pointsSpent': points_spent, 'discountCents': discount_cents, 'pointsBalance': user.points_balance,
        }, 201
    finally:
        db.close()


def redeem_product_with_points_ctrl(user_id: str, product_id: int):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        product = db.query(Product).filter_by(product_id=product_id, is_active=True).first()
        if not product:
            return {'error': 'Product not found'}, 404
        if product.premium_only and user.role != 'premium':
            return {'error': 'Premium subscription required for this product'}, 403
        existing = db.query(Purchase).filter_by(user_id=user.id, product_id=product_id, status='completed').first()
        if existing:
            return {'error': 'Already redeemed or purchased', 'purchase_id': existing.purchase_id}, 409
        points_needed = _points_cost_for_product(product)
        balance = int(getattr(user, 'points_balance', 0) or 0)
        if balance < points_needed:
            return {'error': f'Not enough points ({balance}/{points_needed} pts needed)'}, 400
        _award_points(db, user, -points_needed, 'perk_redemption', f'Redeemed: {product.title}')
        purchase = Purchase(user_id=user.id, product_id=product_id, amount_cents=0, currency=product.currency, status='completed')
        db.add(purchase)
        db.commit()
        return {
            'message': f'Redeemed "{product.title}" for {points_needed} points!',
            'pointsSpent': points_needed, 'pointsBalance': user.points_balance,
            'purchase': {
                'id': purchase.purchase_id, 'product_id': product_id,
                'amount_cents': 0, 'currency': purchase.currency,
                'purchased_at': purchase.purchased_at.isoformat(),
            },
        }, 201
    finally:
        db.close()


def get_points_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        txs = db.query(PointTransaction).filter_by(user_id=user.id).order_by(PointTransaction.tx_id.desc()).limit(30).all()
        return {
            'pointsBalance': int(getattr(user, 'points_balance', 0) or 0),
            'transactions': [{
                'id': t.tx_id, 'amount': t.amount, 'sourceType': t.source_type,
                'description': t.description, 'createdAt': t.created_at.isoformat() if t.created_at else None,
            } for t in txs],
        }, 200
    finally:
        db.close()


def get_purchases_ctrl(user_id: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        purchases = db.query(Purchase).filter_by(user_id=user.id, status='completed').join(Product).order_by(Purchase.purchased_at.desc()).all()
        return {
            'purchases': [{
                'id': p.purchase_id,
                'product': {
                    'id': p.product.product_id, 'code': p.product.product_code, 'type': p.product.product_type,
                    'title': p.product.title, 'description': p.product.description, 'content': p.product.content_json,
                    'sponsor_name': getattr(p.product, 'sponsor_name', None),
                    'is_sponsored': bool(getattr(p.product, 'is_sponsored', False)),
                },
                'amount_cents': p.amount_cents, 'currency': p.currency, 'purchased_at': p.purchased_at.isoformat(),
            } for p in purchases]
        }, 200
    finally:
        db.close()
