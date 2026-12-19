"""Control Layer — ML Recommendation & Explainability Service."""
import logging
import time

import joblib
import pandas as pd

from controls.medical_guardrail_control import evaluate_medical_guardrails

from .config import FEATURES, MODEL_PATH, PLANS, RANGES, display_value
from .counterfactual import CounterfactualEngine, build_what_if
from .explain import Explainer
from .rationale import build_explanation

log = logging.getLogger("healthy360.audit")


class InvalidMetricError(ValueError):
    pass


class RecommendationService:
    def __init__(self):
        artifact = joblib.load(MODEL_PATH)
        self._model = artifact["model"]
        self._medians = artifact["medians"]
        self._explainer = Explainer(self._model)
        self._counterfactuals = CounterfactualEngine(self._model)

    def _clean(self, raw):
        metrics, imputed = {}, []
        for feature in FEATURES:
            value = raw.get(feature)
            if value is None or value == "":
                metrics[feature] = float(self._medians[feature])
                imputed.append(feature)
                continue
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise InvalidMetricError(f"{feature} must be a number")
            low, high = RANGES[feature]
            metrics[feature] = min(max(value, low), high)
        return metrics, imputed

    def recommend(self, raw, yesterday_workout=None, medical_conditions=None):
        start = time.perf_counter()
        metrics, imputed = self._clean(raw)
        row = pd.DataFrame([metrics], columns=FEATURES)
        raw_plan_class = int(self._model.predict(row)[0])
        plan_class = raw_plan_class

        training_load = 0
        if yesterday_workout and isinstance(yesterday_workout, dict):
            dur = yesterday_workout.get('duration_minutes', 0) or 0
            rpe = yesterday_workout.get('rpe_score', 0) or 0
            training_load = yesterday_workout.get('training_load') or (dur * rpe)
            if training_load >= 220 and (metrics['sleep'] < 7.2 or metrics['fatigue'] >= 4.0 or metrics['heartRate'] >= 68):
                if plan_class > 0:
                    plan_class = 0

        guardrails = evaluate_medical_guardrails(medical_conditions, raw_plan_level=plan_class)
        plan_class = guardrails["adjusted_plan_level"]

        factors = self._explainer.attribute(metrics, plan_class)
        inference_ms = (time.perf_counter() - start) * 1000

        explanation_prefix = ""
        if guardrails["was_capped"] and guardrails["summary_notice"]:
            explanation_prefix += f"{guardrails['summary_notice']} "
        if yesterday_workout and training_load >= 180:
            dur = yesterday_workout.get('duration_minutes', 30)
            rpe = yesterday_workout.get('rpe_score', 7)
            strain_impact = min(32.0, max(18.0, round(18.0 + (training_load - 180) / 15.0, 1)))
            scale = (100.0 - strain_impact) / 100.0
            for f in factors:
                f["impact"] = round(f["impact"] * scale, 1)
            factors.append({
                "key": "yesterday_training_load",
                "feature": f"Yesterday's Training Load ({dur} min @ RPE {rpe})",
                "value": training_load,
                "impact": strain_impact,
            })
            total_abs = sum(abs(f["impact"]) for f in factors)
            if total_abs > 0 and abs(100.0 - total_abs) > 0.01:
                diff = round(100.0 - total_abs, 1)
                factors[0]["impact"] = round(factors[0]["impact"] + diff, 1)
            factors = sorted(factors, key=lambda x: abs(x["impact"]), reverse=True)
            explanation_prefix += f"+{strain_impact}% {PLANS[plan_class].split(':')[0]} driven by yesterday's high-strain session ({dur} min @ RPE {rpe}) combined with {display_value('sleep', metrics['sleep'])}. "

        display = {f: display_value(f, v) for f, v in metrics.items()}
        if yesterday_workout and training_load >= 180:
            display["yesterday_training_load"] = display_value("yesterday_training_load", training_load)
        suggestion = self._counterfactuals.suggest(metrics, plan_class)
        if suggestion and guardrails["has_precautions"] and suggestion.get("target_class", 0) > guardrails["max_plan_level"]:
            suggestion = None
        base_explanation = build_explanation(plan_class, factors, display, imputed)
        final_explanation = (explanation_prefix + base_explanation) if explanation_prefix else base_explanation
        total_ms = (time.perf_counter() - start) * 1000

        log.info("inference_ms=%.1f total_ms=%.1f imputed=%s capped=%s", inference_ms, total_ms, imputed, guardrails["was_capped"])
        return {
            "recommendation": PLANS[plan_class],
            "plan_level": plan_class,
            "raw_model_plan_level": raw_plan_class,
            "explanation": final_explanation,
            "shap_factors": factors,
            "what_if": build_what_if(plan_class, suggestion),
            "counterfactual": suggestion,
            "imputed_features": imputed,
            "safety_guardrails": guardrails,
            "latency_ms": round(total_ms, 1),
        }
