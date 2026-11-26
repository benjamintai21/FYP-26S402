"""Boundary Layer — Authentication & RBAC Route Decorators."""
from functools import wraps

from flask import jsonify, request

from controls.auth_control import authenticate_bearer_token


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization', '').replace('Bearer ', '')
        auth_ctx = authenticate_bearer_token(token)
        if not auth_ctx:
            return jsonify({'error': 'Unauthorized'}), 401
        request.user_id = auth_ctx['user_id']
        request.user_role = auth_ctx['user_role']
        request.token_data = auth_ctx['token_data']
        return f(*args, **kwargs)
    return decorated


def require_roles(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if request.user_role not in roles:
                return jsonify({'error': 'Forbidden'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator
