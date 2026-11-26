"""Boundary Layer — Workouts, Fitness Goals & Metabolic Calculators HTTP Endpoints."""
from flask import Blueprint, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.bootstrap_control import MEMBER_ROLES
from controls.workout_goal_control import (
    activities_ctrl,
    delete_activity_ctrl,
    goal_detail_ctrl,
    goals_ctrl,
    metabolic_solve_target_ctrl,
    metabolic_summary_ctrl,
)

workout_metabolic_bp = Blueprint('workout_metabolic_boundary', __name__)


@workout_metabolic_bp.route('/api/activities', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def activities():
    body, status = activities_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@workout_metabolic_bp.route('/api/activities/<int:activity_id>', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def delete_activity(activity_id):
    body, status = delete_activity_ctrl(request.user_id, activity_id)
    return jsonify(body), status


@workout_metabolic_bp.route('/api/goals', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def goals():
    body, status = goals_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@workout_metabolic_bp.route('/api/goals/<int:goal_id>', methods=['PUT', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def goal_detail(goal_id):
    body, status = goal_detail_ctrl(request.user_id, goal_id, request.method, request.get_json(silent=True) if request.method == 'PUT' else None)
    return jsonify(body), status


@workout_metabolic_bp.route('/api/metabolic/summary', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def metabolic_summary():
    body, status = metabolic_summary_ctrl(request.user_id)
    return jsonify(body), status


@workout_metabolic_bp.route('/api/metabolic/solve-target', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def metabolic_solve_target():
    body, status = metabolic_solve_target_ctrl(request.user_id, request.get_json(silent=True))
    return jsonify(body), status
