"""Boundary Layer — System Admin Governance, Moderation & Fairness HTTP Endpoints."""
from flask import Blueprint, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.admin_control import (
    admin_article_status_ctrl,
    admin_articles_ctrl,
    admin_fairness_audit_ctrl,
    admin_fairness_history_ctrl,
    admin_feedback_ctrl,
    admin_feedback_visibility_ctrl,
    admin_logs_ctrl,
    admin_pdpa_audit_ctrl,
    admin_plans_ctrl,
    admin_user_detail_ctrl,
    admin_user_status_ctrl,
    admin_users_ctrl,
)

admin_bp = Blueprint('admin_boundary', __name__)


@admin_bp.route('/api/admin/users', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_users():
    body, status = admin_users_ctrl(request.args)
    return jsonify(body), status


@admin_bp.route('/api/admin/users/<user_id>', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_user_detail(user_id):
    body, status = admin_user_detail_ctrl(user_id)
    return jsonify(body), status


@admin_bp.route('/api/admin/users/<user_id>/status', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_user_status(user_id):
    body, status = admin_user_status_ctrl(request.user_id, user_id, request.get_json(silent=True))
    return jsonify(body), status


@admin_bp.route('/api/admin/feedback', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_feedback():
    body, status = admin_feedback_ctrl(request.args)
    return jsonify(body), status


@admin_bp.route('/api/admin/feedback/<int:feedback_id>/visibility', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_feedback_visibility(feedback_id):
    body, status = admin_feedback_visibility_ctrl(feedback_id, request.get_json(silent=True))
    return jsonify(body), status


@admin_bp.route('/api/admin/articles', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_articles():
    body, status = admin_articles_ctrl()
    return jsonify(body), status


@admin_bp.route('/api/admin/articles/<int:article_id>/status', methods=['PATCH'])
@require_auth
@require_roles('admin')
def admin_article_status(article_id):
    body, status = admin_article_status_ctrl(request.user_id, article_id, request.get_json(silent=True))
    return jsonify(body), status


@admin_bp.route('/api/admin/plans', methods=['PUT'])
@require_auth
@require_roles('admin')
def admin_plans():
    body, status = admin_plans_ctrl(request.get_json(silent=True), actor_user_id=request.user_id)
    return jsonify(body), status


@admin_bp.route('/api/admin/fairness-audit', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_fairness_audit():
    body, status = admin_fairness_audit_ctrl(request.user_id, request.args.get('dimension', 'age_bracket'))
    return jsonify(body), status


@admin_bp.route('/api/admin/fairness-audit/history', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_fairness_history():
    body, status = admin_fairness_history_ctrl()
    return jsonify(body), status


@admin_bp.route('/api/admin/logs', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_logs():
    body, status = admin_logs_ctrl(request.args)
    return jsonify(body), status


@admin_bp.route('/api/admin/pdpa-audit', methods=['GET'])
@require_auth
@require_roles('admin')
def admin_pdpa_audit():
    body, status = admin_pdpa_audit_ctrl()
    return jsonify(body), status
