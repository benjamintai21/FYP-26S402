"""Boundary Layer — Consumer Marketplace, Challenges, Cohorts & Notifications HTTP Endpoints."""
from flask import Blueprint, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.auth_control import verify_token
from controls.bootstrap_control import MEMBER_ROLES
from controls.marketplace_business_control import (
    cancel_marketplace_ctrl,
    challenge_leaderboard_ctrl,
    challenge_participation_ctrl,
    cohort_participation_ctrl,
    event_notifications_ctrl,
    marketplace_ctrl,
    public_challenges_ctrl,
    public_cohorts_ctrl,
    reserve_marketplace_ctrl,
)

marketplace_bp = Blueprint('marketplace_boundary', __name__)


@marketplace_bp.route('/api/marketplace', methods=['GET'])
def marketplace():
    body, status = marketplace_ctrl(request.headers.get('Authorization', ''), verify_token)
    return jsonify(body), status


@marketplace_bp.route('/api/marketplace/<resource>/<int:item_id>/reserve', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def reserve_marketplace_item(resource, item_id):
    body, status = reserve_marketplace_ctrl(request.user_id, resource, item_id)
    return jsonify(body), status


@marketplace_bp.route('/api/marketplace/<resource>/<int:item_id>/cancel', methods=['POST'])
@marketplace_bp.route('/api/marketplace/<resource>/<int:item_id>/reserve', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def cancel_marketplace_item(resource, item_id):
    body, status = cancel_marketplace_ctrl(request.user_id, resource, item_id)
    return jsonify(body), status


@marketplace_bp.route('/api/event-notifications', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def event_notifications():
    body, status = event_notifications_ctrl(request.user_id)
    return jsonify(body), status


@marketplace_bp.route('/api/challenges', methods=['GET'])
def public_challenges():
    body, status = public_challenges_ctrl(request.headers.get('Authorization', ''), verify_token)
    return jsonify(body), status


@marketplace_bp.route('/api/challenges/<int:challenge_id>/participation', methods=['POST', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def challenge_participation(challenge_id):
    body, status = challenge_participation_ctrl(
        request.user_id, challenge_id, request.method,
        request.get_json(silent=True) if request.method == 'POST' else None,
    )
    return jsonify(body), status


@marketplace_bp.route('/api/challenges/<int:challenge_id>/leaderboard', methods=['GET'])
def challenge_leaderboard(challenge_id):
    body, status = challenge_leaderboard_ctrl(challenge_id, request.headers.get('Authorization', ''), verify_token)
    return jsonify(body), status


@marketplace_bp.route('/api/cohorts', methods=['GET'])
def public_cohorts():
    body, status = public_cohorts_ctrl(request.headers.get('Authorization', ''), verify_token)
    return jsonify(body), status


@marketplace_bp.route('/api/cohorts/<int:cohort_id>/participation', methods=['POST', 'DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def cohort_participation(cohort_id):
    body, status = cohort_participation_ctrl(
        request.user_id, cohort_id, request.method,
        request.get_json(silent=True) if request.method == 'POST' else None,
    )
    return jsonify(body), status
