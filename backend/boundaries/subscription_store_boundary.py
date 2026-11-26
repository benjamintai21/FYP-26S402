"""Boundary Layer — Subscriptions, Plan Generators, Rewards Storefront & Library HTTP Endpoints."""
from flask import Blueprint, current_app, jsonify, request

from boundaries.auth_decorators import require_auth, require_roles
from controls.bootstrap_control import MEMBER_ROLES
from controls.subscription_store_control import (
    delete_premium_plan_ctrl,
    get_points_ctrl,
    get_products_ctrl,
    get_purchases_ctrl,
    premium_articles_ctrl,
    premium_goal_insights_ctrl,
    premium_plans_ctrl,
    public_plans_ctrl,
    purchase_product_ctrl,
    redeem_product_with_points_ctrl,
    subscription_ctrl,
)

subscription_store_bp = Blueprint('subscription_store_boundary', __name__)


@subscription_store_bp.route('/api/plans/public', methods=['GET'])
def public_plans():
    body, status = public_plans_ctrl()
    return jsonify(body), status


@subscription_store_bp.route('/api/subscription', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def subscription():
    body, status = subscription_ctrl(request.user_id, request.method, request.get_json(silent=True) if request.method == 'POST' else None)
    return jsonify(body), status


@subscription_store_bp.route('/api/premium/plans', methods=['GET', 'POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def premium_plans():
    body, status = premium_plans_ctrl(
        request.user_id, request.method,
        request.get_json(silent=True) if request.method == 'POST' else None,
        current_app.logger,
    )
    return jsonify(body), status


@subscription_store_bp.route('/api/premium/plans/<int:plan_id>', methods=['DELETE'])
@require_auth
@require_roles(*MEMBER_ROLES)
def delete_premium_plan(plan_id):
    body, status = delete_premium_plan_ctrl(request.user_id, plan_id)
    return jsonify(body), status


@subscription_store_bp.route('/api/articles', methods=['GET'])
@subscription_store_bp.route('/api/premium/articles', methods=['GET'])
@require_auth
@require_roles('premium')
def premium_articles():
    body, status = premium_articles_ctrl()
    return jsonify(body), status


@subscription_store_bp.route('/api/premium/goal-insights', methods=['GET'])
@require_auth
@require_roles('premium')
def premium_goal_insights():
    body, status = premium_goal_insights_ctrl(request.user_id)
    return jsonify(body), status


@subscription_store_bp.route('/api/products', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_products():
    body, status = get_products_ctrl(request.user_id)
    return jsonify(body), status


@subscription_store_bp.route('/api/products/<int:product_id>/purchase', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def purchase_product(product_id):
    body, status = purchase_product_ctrl(request.user_id, product_id, request.get_json(silent=True))
    return jsonify(body), status


@subscription_store_bp.route('/api/products/<int:product_id>/redeem', methods=['POST'])
@require_auth
@require_roles(*MEMBER_ROLES)
def redeem_product_with_points(product_id):
    body, status = redeem_product_with_points_ctrl(request.user_id, product_id)
    return jsonify(body), status


@subscription_store_bp.route('/api/points', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_points():
    body, status = get_points_ctrl(request.user_id)
    return jsonify(body), status


@subscription_store_bp.route('/api/purchases', methods=['GET'])
@require_auth
@require_roles(*MEMBER_ROLES)
def get_purchases():
    body, status = get_purchases_ctrl(request.user_id)
    return jsonify(body), status
