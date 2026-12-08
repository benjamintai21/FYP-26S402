"""TDD Unit Tests covering every function in backend/ml/*, backend/metabolic.py, and backend/seed_demo.py."""
from datetime import date, timedelta

import joblib
import pytest

from conftest import onboard_member, register_account
from controls.metabolic_control import (
    _ema_smooth,
    _format_pace,
    calculate_bmr,
    calculate_daily_metabolic_summary,
    calculate_karvonen_zones,
    compute_workout_burn,
    resolve_user_physiology,
    solve_workout_target,
)
from controls.ml import config as ml_config
from controls.ml import pipeline as ml_train
from controls.ml.counterfactual import CounterfactualEngine, _axis, build_what_if
from controls.ml.explain import Explainer
from controls.ml.pipeline import generate
from controls.ml.rationale import build_explanation, is_non_clinical, value_state
from controls.ml.service import InvalidMetricError, RecommendationService
from controls import seed_control as seed_demo
from entities.database import SessionLocal
from entities.models import DailyLog


def test_tc_ml_001_config_display_value():
    """TC-ML-001: ml.config.display_value formats sleep, heartRate, steps, yesterday_training_load, and fatigue."""
    assert ml_config.display_value('sleep', 7.5) == '7.5 hrs'
    assert ml_config.display_value('heartRate', 64) == '64 bpm'
    assert ml_config.display_value('steps', 8500) == '8,500'
    assert ml_config.display_value('yesterday_training_load', 240) == '240 load'
    assert ml_config.display_value('fatigue', 4) == '4/10'


def test_tc_ml_002_generate_synthetic_dataset():
    """TC-ML-002: ml.generate_data.generate produces synthetic lifestyle DataFrame with expected columns and labels."""
    df = generate(n=200, seed=42)
    assert len(df) == 200
    assert set(ml_config.FEATURES + ['age_bracket', 'activity_baseline', 'label']).issubset(df.columns)
    assert set(df['label'].unique()).issubset({0, 1, 2})


def test_tc_ml_003_train_main_exports_model_artifact(tmp_path, monkeypatch):
    """TC-ML-003: ml.train.main trains an XGBClassifier and writes a valid joblib model artifact."""
    data_file = tmp_path / 'train_data.csv'
    model_file = tmp_path / 'model.joblib'
    generate(n=180, seed=7).to_csv(data_file, index=False)
    monkeypatch.setattr(ml_train, 'DATA_PATH', data_file)
    monkeypatch.setattr(ml_train, 'MODEL_PATH', model_file)

    ml_train.main()
    assert model_file.exists()
    artifact = joblib.load(model_file)
    assert 'model' in artifact and 'medians' in artifact


def test_tc_ml_004_explainer_attribute_sums_to_100_percent():
    """TC-ML-004: ml.explain.Explainer.attribute returns 4 TreeSHAP factors summing to ~100% absolute impact."""
    svc = RecommendationService()
    explainer = Explainer(svc._model)
    factors = explainer.attribute({'sleep': 7.5, 'heartRate': 62, 'steps': 9000, 'fatigue': 3}, 2)
    assert len(factors) == 4
    assert 98.0 <= sum(abs(f['impact']) for f in factors) <= 102.0


def test_tc_ml_005_rationale_is_non_clinical_value_state_and_build_explanation():
    """TC-ML-005: ml.rationale.is_non_clinical, value_state, and build_explanation enforce non-clinical text."""
    assert is_non_clinical('Prioritize 7.5 hrs of sleep and light walking.') is True
    assert is_non_clinical('Patient clinical diagnosis requires medication.') is False
    assert value_state('sleep', 8.5) == 'good'
    assert value_state('sleep', 7.0) == 'average'
    assert value_state('sleep', 5.0) == 'poor'

    factors = [{'key': 'sleep', 'value': 5.0, 'impact': 45.0}]
    text = build_explanation(0, factors, {'sleep': '5 hrs'}, imputed=('heartRate',))
    assert 'Active Recovery' in text and 'typical values were used' in text


def test_tc_ml_006_counterfactual_axis_suggest_and_build_what_if():
    """TC-ML-006: ml.counterfactual._axis, CounterfactualEngine.suggest, and build_what_if find habit improvements."""
    assert all(3.0 <= v <= 12.0 for v in _axis('sleep', 6.5))
    svc = RecommendationService()
    engine = CounterfactualEngine(svc._model)
    suggestion = engine.suggest({'sleep': 5.5, 'heartRate': 70, 'steps': 4000, 'fatigue': 7}, 0)
    assert suggestion is not None
    assert suggestion['target_class'] == 1
    what_if_text = build_what_if(0, suggestion)
    assert 'scale up' in what_if_text.lower()
    assert 'top training level' in build_what_if(2, None).lower()


def test_tc_ml_007_recommendation_service_clean_and_recommend():
    """TC-ML-007: RecommendationService._clean imputes/clamps/validates and recommend enforces closed-loop guardrail."""
    svc = RecommendationService()
    cleaned, imputed = svc._clean({'sleep': 20, 'heartRate': '', 'steps': 8000, 'fatigue': 4})
    assert cleaned['sleep'] == 12.0
    assert imputed == ['heartRate']

    with pytest.raises(InvalidMetricError):
        svc._clean({'sleep': 'not-a-number'})

    res = svc.recommend(
        {'sleep': 6.0, 'heartRate': 72, 'steps': 9000, 'fatigue': 5},
        yesterday_workout={'duration_minutes': 60, 'rpe_score': 8, 'training_load': 480},
    )
    assert res['plan_level'] == 0
    assert res['latency_ms'] < 2000


def test_tc_meta_001_resolve_user_physiology():
    """TC-META-001: metabolic.resolve_user_physiology provides defaults for None and normalizes profile dicts."""
    default_phys = resolve_user_physiology(None)
    assert default_phys['using_defaults'] is True and default_phys['weight_kg'] == 70.0

    custom = resolve_user_physiology({
        'weight_kg': 64.4, 'height_cm': 168.0, 'sex': 'FEMALE',
        'age_years': 29, 'baseline_resting_hr': 58, 'baseline_steps': 10000, 'calorie_goal_mode': 'mild_deficit',
    })
    assert custom['sex'] == 'female' and custom['using_defaults'] is False


def test_tc_meta_002_calculate_bmr_mifflin_st_jeor():
    """TC-META-002: metabolic.calculate_bmr computes Mifflin-St Jeor RMR for male, female, and neutral profiles."""
    male = calculate_bmr(75.0, 178.0, 30, 'male')
    female = calculate_bmr(60.0, 165.0, 30, 'female')
    other = calculate_bmr(70.0, 170.0, 30, 'other')
    assert male['bmr'] == round(10 * 75 + 6.25 * 178 - 5 * 30 + 5)
    assert female['bmr'] == round(10 * 60 + 6.25 * 165 - 5 * 30 - 161)
    assert other['equation'] == 'Mifflin-St Jeor'


def test_tc_meta_003_calculate_karvonen_zones():
    """TC-META-003: metabolic.calculate_karvonen_zones returns 5 ordered Tanaka/Karvonen HR training zones."""
    kz = calculate_karvonen_zones(30, 60)
    assert kz['hr_max'] == round(208 - 0.7 * 30)
    assert len(kz['zones']) == 5
    assert kz['zones'][0]['min_bpm'] < kz['zones'][4]['max_bpm']


def test_tc_meta_004_compute_workout_burn_all_modalities():
    """TC-META-004: metabolic.compute_workout_burn supports Keytel HR, ACSM speed+incline, cycling MET, and strength volume."""
    phys = {'weight_kg': 72.0, 'height_cm': 176.0, 'sex': 'male', 'age_years': 30, 'baseline_resting_hr': 60}
    zero = compute_workout_burn('running', 0, physiology=phys)
    assert zero['calories_burned'] == 0

    hr_burn = compute_workout_burn('running', 30, physiology=phys, avg_hr=155)
    assert 'Keytel' in hr_burn['method_used'] and hr_burn['karvonen_zone'] is not None

    acsm_burn = compute_workout_burn('running', 30, physiology=phys, speed_kmh=10.0, incline_pct=2.0)
    assert 'ACSM Running' in acsm_burn['method_used']

    cyc_burn = compute_workout_burn('cycling', 40, physiology=phys, speed_kmh=24.0)
    assert 'Cycling Speed MET' in cyc_burn['method_used']

    gym_burn = compute_workout_burn('gym', 45, physiology=phys, strength_volume_kg=9000)
    assert 'Strength Volume Density MET' in gym_burn['method_used']


def test_tc_meta_005_format_pace_and_ema_smooth():
    """TC-META-005: metabolic._format_pace and metabolic._ema_smooth format min/km pace and smooth time series."""
    assert _format_pace(10.0) == '6:00 /km'
    assert _format_pace(0) is None
    assert _ema_smooth([]) == []
    smoothed = _ema_smooth([70.0, 69.0, 69.5], alpha=0.5)
    assert len(smoothed) == 3 and smoothed[0] == 70.0


def test_tc_meta_006_solve_workout_target_and_recovery_guardrail(client):
    """TC-META-006: metabolic.solve_workout_target and POST /api/metabolic/solve-target solve pace and trigger recovery guardrail."""
    sol = solve_workout_target(modality='running', target_calories=400, duration_minutes=30, plan_level=0)
    assert sol['safety_notice'] is not None and 'Active Recovery' in sol['safety_notice']

    _, _, headers = register_account(client)
    onboard_member(client, headers)
    resp = client.post('/api/metabolic/solve-target', headers=headers, json={
        'modality': 'running', 'target_calories': 320, 'duration_minutes': 30, 'incline_pct': 1.0
    })
    assert resp.status_code == 200
    assert resp.get_json()['required_speed_kmh'] is not None


def test_tc_meta_007_calculate_daily_metabolic_summary_and_endpoint(client):
    """TC-META-007: metabolic.calculate_daily_metabolic_summary and GET /api/metabolic/summary compute BMR, TDEE, and adaptive calibration."""
    logs = [
        DailyLog(date=(date.today() - timedelta(days=i)).isoformat(), steps=8500, weight_kg=72.0 - i * 0.05, calories_intake=2100, is_simulated=False)
        for i in range(8, -1, -1)
    ]
    summary = calculate_daily_metabolic_summary({'weight_kg': 72.0, 'height_cm': 176.0, 'sex': 'male', 'age_years': 30}, logs, [{'calories': 350}])
    assert summary['bmr']['bmr'] > 1200
    assert summary['formula_tdee'] > summary['bmr']['bmr']
    assert summary['adaptive_calibration']['status'] == 'calibrated'

    _, _, headers = register_account(client)
    onboard_member(client, headers)
    api_resp = client.get('/api/metabolic/summary', headers=headers)
    assert api_resp.status_code == 200 and 'bmr' in api_resp.get_json()


def test_tc_seed_001_seed_demo_date_and_log_helpers():
    """TC-SEED-001: seed_demo helper functions iso_today, days_ago, clamp, and make_log_value generate deterministic values."""
    today = seed_demo.iso_today()
    assert today == date.today().isoformat()
    assert seed_demo.days_ago(1) == (date.today() - timedelta(days=1)).isoformat()
    assert seed_demo.clamp(15, 0, 10) == 10
    val = seed_demo.make_log_value(
        {'email': 'a@b.c', 'target_sleep': 7.5, 'baseline_hr': 65, 'baseline_steps': 8000, 'baseline_fatigue': 4},
        today,
    )
    assert 5.0 <= val['sleep'] <= 9.5


def test_tc_seed_002_seed_member_business_admin_and_content(monkeypatch):
    """TC-SEED-002: seed_demo functions seed member, business, admin, business content, articles, subscription, and main."""
    monkeypatch.setattr(seed_demo, 'LOG_DAYS', 3)
    seed_demo.main()

    db = SessionLocal()
    try:
        from models import (
            BusinessService, EducationalArticle, EventNotification, EventRegistration,
            FairnessAudit, Feedback, GeneratedPlan, PointTransaction, Purchase,
            ServiceReservation, SystemAuditLog, User,
        )
        assert db.query(User).filter_by(email='marcus.lee@demo.com').first() is not None
        assert db.query(User).filter_by(email='admin@healthy360.demo').first() is not None
        assert db.query(BusinessService).count() >= 4
        assert db.query(EducationalArticle).count() >= 4
        assert db.query(Feedback).count() >= 5
        assert db.query(GeneratedPlan).count() >= 2
        assert db.query(EventRegistration).count() >= 2
        assert db.query(ServiceReservation).count() >= 2
        assert db.query(EventNotification).count() >= 1
        assert db.query(Purchase).count() >= 2
        assert db.query(PointTransaction).count() >= 6
        assert db.query(SystemAuditLog).count() >= 5
        assert db.query(FairnessAudit).count() >= 1
    finally:
        db.close()
