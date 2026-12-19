"""Boundary Layer — Onboarding, Profile & Preferences HTTP Endpoints."""
from flask import Blueprint, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.bootstrap_control import MEMBER_ROLES
from controls.pdpa_control import pdpa_classification_ctrl
from controls.user_profile_control import (
    assess_onboarding_ctrl,
    complete_onboarding_ctrl,
    preferences_ctrl,
    profile_ctrl,
)

onboarding_profile_bp = Blueprint('onboarding_profile_boundary', __name__)


@onboarding_profile_bp.route('/api/onboarding/assess', methods=['POST'])
def onboarding_assess():
    body, status = assess_onboarding_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@onboarding_profile_bp.route('/api/onboarding', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def onboarding():
    body, status = complete_onboarding_ctrl(request.user_id, request.get_json(silent=True))
    return jsonify(body), status


@onboarding_profile_bp.route('/api/profile', methods=['GET', 'PUT'])
@require_auth
@require_roles(*MEMBER_ROLES, 'business')
def profile():
    body, status = profile_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'PUT' else None)
    return jsonify(body), status


@onboarding_profile_bp.route('/api/preferences', methods=['GET', 'PUT'])
@require_auth
@require_roles(*MEMBER_ROLES)
def preferences():
    body, status = preferences_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'PUT' else None)
    return jsonify(body), status


@onboarding_profile_bp.route('/api/privacy/classification', methods=['GET'])
def privacy_classification():
    body, status = pdpa_classification_ctrl(include_live_stats=False)
    return jsonify(body), status
