"""Boundary Layer — Business Partner Portal, Cohort Analytics & Export HTTP Endpoints."""
from flask import Blueprint, jsonify, request, send_file

from boundaries.auth_decorators import require_auth, require_roles
from controls.marketplace_business_control import (
    business_analytics_ctrl,
    business_analytics_export_csv_ctrl,
    business_analytics_export_pdf_ctrl,
    business_challenges_ctrl,
    business_cohort_ctrl,
    business_delete_product_ctrl,
    business_event_registrations_ctrl,
    business_item_ctrl,
    business_items_ctrl,
    business_overview_ctrl,
    business_products_ctrl,
    business_update_product_ctrl,
    submit_article_ctrl,
)

business_bp = Blueprint('business_boundary', __name__)


@business_bp.route('/api/business/<resource>', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_items(resource):
    body, status = business_items_ctrl(request.user_id, resource, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@business_bp.route('/api/business/<resource>/<int:item_id>', methods=['PUT', 'DELETE'])
@require_auth
@require_roles('business')
def business_item(resource, item_id):
    body, status = business_item_ctrl(request.user_id, resource, item_id, request.method, request.get_json(silent=True) if request.method == 'PUT' else None)
    return jsonify(body), status


@business_bp.route('/api/business/events/<int:event_id>/registrations', methods=['GET'])
@require_auth
@require_roles('business')
def business_event_registrations(event_id):
    body, status = business_event_registrations_ctrl(request.user_id, event_id)
    return jsonify(body), status


@business_bp.route('/api/business/challenges', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_challenges():
    body, status = business_challenges_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@business_bp.route('/api/business/cohort', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_cohort():
    body, status = business_cohort_ctrl(request.user_id, request.method)
    return jsonify(body), status


@business_bp.route('/api/business/analytics', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics():
    body, status = business_analytics_ctrl(request.user_id)
    return jsonify(body), status


@business_bp.route('/api/business/analytics/export/csv', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics_export_csv():
    payload, status, filename = business_analytics_export_csv_ctrl(request.user_id)
    if status != 200:
        return jsonify(payload), status
    return send_file(payload, mimetype='text/csv', as_attachment=True, download_name=filename)


@business_bp.route('/api/business/analytics/export/pdf', methods=['GET'])
@require_auth
@require_roles('business')
def business_analytics_export_pdf():
    payload, status, filename = business_analytics_export_pdf_ctrl(request.user_id)
    if status != 200:
        return jsonify(payload), status
    return send_file(payload, mimetype='application/pdf', as_attachment=True, download_name=filename)


@business_bp.route('/api/business/overview', methods=['GET'])
@require_auth
@require_roles('business')
def business_overview():
    body, status = business_overview_ctrl(request.user_id)
    return jsonify(body), status


@business_bp.route('/api/business/products', methods=['GET', 'POST'])
@require_auth
@require_roles('business')
def business_products():
    body, status = business_products_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@business_bp.route('/api/business/products/<int:product_id>', methods=['PUT', 'DELETE'])
@require_auth
@require_roles('business')
def business_product_item(product_id):
    if request.method == 'PUT':
        body, status = business_update_product_ctrl(request.user_id, product_id, request.get_json(silent=True))
    else:
        body, status = business_delete_product_ctrl(request.user_id, product_id)
    return jsonify(body), status


@business_bp.route('/api/articles/submit', methods=['POST'])
@require_auth
@require_roles('business', 'admin')
def submit_article():
    body, status = submit_article_ctrl(request.user_id, request.get_json(silent=True))
    return jsonify(body), status
