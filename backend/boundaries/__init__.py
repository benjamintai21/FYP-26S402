"""Boundary Layer Package — Registers all HTTP Blueprints, Error Handlers & Startup Hooks."""
from flask import jsonify

from boundaries.admin_boundary import admin_bp
from boundaries.auth_boundary import auth_bp
from boundaries.business_boundary import business_bp
from boundaries.checkin_xai_boundary import checkin_xai_bp
from boundaries.marketplace_boundary import marketplace_bp
from boundaries.onboarding_profile_boundary import onboarding_profile_bp
from boundaries.subscription_store_boundary import subscription_store_bp
from boundaries.workout_metabolic_boundary import workout_metabolic_bp
from controls.bootstrap_control import run_startup_once

ALL_BLUEPRINTS = (
    auth_bp,
    onboarding_profile_bp,
    checkin_xai_bp,
    workout_metabolic_bp,
    subscription_store_bp,
    marketplace_bp,
    business_bp,
    admin_bp,
)


def internal_error(_error):
    return jsonify({'error': 'An internal error occurred'}), 500


def register_boundaries(flask_app):
    """Attach error handlers, startup hooks, and all BCE HTTP boundary blueprints."""
    flask_app.register_error_handler(500, internal_error)

    @flask_app.before_request
    def startup():
        run_startup_once(flask_app)

    for bp in ALL_BLUEPRINTS:
        flask_app.register_blueprint(bp)
