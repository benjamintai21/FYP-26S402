"""Compatibility facade re-exporting Metabolic Control calculators from controls.metabolic_control."""
from controls.metabolic_control import (
    AGE_BRACKET_MIDPOINTS, GOAL_ADJUSTMENTS, INTENSITY_MULTIPLIERS, MODALITY_METS,
    NON_CLINICAL_DISCLAIMER, _ema_smooth, _format_pace, calculate_bmr,
    calculate_daily_metabolic_summary, calculate_karvonen_zones, compute_workout_burn,
    resolve_user_physiology, solve_workout_target,
)

__all__ = [
    'AGE_BRACKET_MIDPOINTS', 'GOAL_ADJUSTMENTS', 'INTENSITY_MULTIPLIERS', 'MODALITY_METS',
    'NON_CLINICAL_DISCLAIMER', '_ema_smooth', '_format_pace', 'calculate_bmr',
    'calculate_daily_metabolic_summary', 'calculate_karvonen_zones', 'compute_workout_burn',
    'resolve_user_physiology', 'solve_workout_target',
]
