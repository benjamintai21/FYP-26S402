"""Boundary Layer — Authentication, Password Lifecycle & APK Download HTTP Endpoints."""
import os
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_file

from boundaries.auth_decorators import require_auth
from controls.auth_control import (
    change_password_ctrl,
    confirm_password_reset_ctrl,
    get_me_ctrl,
    login_admin_ctrl,
    login_user_ctrl,
    logout_user_ctrl,
    register_user_ctrl,
    request_password_reset_ctrl,
)

auth_bp = Blueprint('auth_boundary', __name__)


def _request_platform() -> str:
    return (request.headers.get('X-App-Platform') or 'web').strip().lower()


@auth_bp.route('/api/register', methods=['POST'])
def register():
    body, status = register_user_ctrl(request.get_json(), current_app.logger, platform=_request_platform())
    return jsonify(body), status


@auth_bp.route('/api/login', methods=['POST'])
def login():
    body, status = login_user_ctrl(request.get_json(), current_app.logger, platform=_request_platform())
    return jsonify(body), status


@auth_bp.route('/api/admin/login', methods=['POST'])
def admin_login():
    body, status = login_admin_ctrl(request.get_json(), current_app.logger, platform=_request_platform())
    return jsonify(body), status


@auth_bp.route('/api/me', methods=['GET'])
@require_auth
def get_user():
    body, status = get_me_ctrl(request.user_id, current_app.logger)
    return jsonify(body), status


@auth_bp.route('/api/logout', methods=['POST'])
@require_auth
def logout():
    body, status = logout_user_ctrl(request.user_id, request.token_data)
    return jsonify(body), status


@auth_bp.route('/api/change-password', methods=['POST'])
@require_auth
def change_password():
    body, status = change_password_ctrl(request.user_id, request.get_json(silent=True))
    return jsonify(body), status


@auth_bp.route('/api/password-reset', methods=['POST'])
def password_reset():
    body, status = request_password_reset_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@auth_bp.route('/api/password-reset/confirm', methods=['POST'])
def password_reset_confirm():
    body, status = confirm_password_reset_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@auth_bp.route('/api/dev/password-reset', methods=['POST'])
def dev_password_reset():
    if os.getenv('DEV_SIMULATED_RESET') != '1' or request.remote_addr not in ('127.0.0.1', '::1'):
        return jsonify({'error': 'Simulated password reset is unavailable'}), 404
    body, status = request_password_reset_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@auth_bp.route('/api/dev/password-reset/confirm', methods=['POST'])
def dev_password_reset_confirm():
    if os.getenv('DEV_SIMULATED_RESET') != '1' or request.remote_addr not in ('127.0.0.1', '::1'):
        return jsonify({'error': 'Simulated password reset is unavailable'}), 404
    body, status = confirm_password_reset_ctrl(request.get_json(silent=True))
    return jsonify(body), status


@auth_bp.route('/api/download/apk', methods=['GET'])
def download_android_apk():
    """Serve the latest compiled Healthy360 Android APK for web visitors."""
    repo_root = Path(__file__).resolve().parents[2]
    candidates = [
        repo_root / 'frontend' / 'android' / 'app' / 'build' / 'outputs' / 'apk' / 'debug' / 'app-debug.apk',
        repo_root / 'frontend' / 'android' / 'app' / 'build' / 'intermediates' / 'apk' / 'debug' / 'app-debug.apk',
        Path('/app/apk/app-debug.apk'),
        Path('/app/apk/Healthy360.apk'),
    ]
    existing = [p for p in candidates if p.is_file()]
    if not existing:
        return jsonify({'error': 'Android APK build not found. Run Gradle assembleDebug in frontend/android.'}), 404
    latest_apk = max(existing, key=lambda p: p.stat().st_mtime)
    return send_file(latest_apk, as_attachment=True, download_name='Healthy360.apk')
