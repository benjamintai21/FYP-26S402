"""Boundary Layer — Daily Biometrics, XAI Recommendations, Trends, What-If, Feedback & Ingestion Endpoints."""
from flask import Blueprint, current_app, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.bootstrap_control import MEMBER_ROLES
from controls.recommendation_control import (
    get_trends_ctrl,
    import_logs_ctrl,
    latest_recommendation_ctrl,
    log_metrics_ctrl,
    public_feedback_ctrl,
    public_recommendation_ctrl,
    simulated_wearable_sync_ctrl,
    submit_feedback_ctrl,
    what_if_ctrl,
)

checkin_xai_bp = Blueprint('checkin_xai_boundary', __name__)


@checkin_xai_bp.route('/api/log-metrics', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def log_metrics():
    body, status = log_metrics_ctrl(request.user_id, request.get_json(silent=True), current_app.logger)
    return jsonify(body), status


@checkin_xai_bp.route('/api/recommendations/latest', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def latest_recommendation():
    body, status = latest_recommendation_ctrl(request.user_id)
    return jsonify(body), status


@checkin_xai_bp.route('/api/trends', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_trends():
    body, status = get_trends_ctrl(request.user_id)
    return jsonify(body), status


@checkin_xai_bp.route('/api/whatif', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def what_if():
    body, status = what_if_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@checkin_xai_bp.route('/api/recommendation', methods=['GET', 'POST'])
def recommendation_endpoint():
    body, status = public_recommendation_ctrl(request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@checkin_xai_bp.route('/api/feedback/public', methods=['GET'])
@checkin_xai_bp.route('/api/public-feedback', methods=['GET'])
def public_feedback():
    body, status = public_feedback_ctrl()
    return jsonify(body), status


@checkin_xai_bp.route('/api/feedback', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def submit_feedback():
    body, status = submit_feedback_ctrl(request.user_id, request.get_json(silent=True))
    return jsonify(body), status


@checkin_xai_bp.route('/api/wearable/sync', methods=['POST'])
@checkin_xai_bp.route('/api/simulated-wearable-sync', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def simulated_wearable_sync():
    body, status = simulated_wearable_sync_ctrl(request.user_id)
    return jsonify(body), status


@checkin_xai_bp.route('/api/import-logs', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def import_logs():
    body, status = import_logs_ctrl(request.user_id, request, current_app.logger)
    return jsonify(body), status
