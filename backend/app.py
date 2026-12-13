"""Healthy360 Flask Application Entrypoint (BCE Architecture: boundaries -> controls -> entities)."""
import logging

from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from boundaries import register_boundaries
from controls.audit_control import record_audit_log
from controls.subscription_store_control import (
    FREE_MONTHLY_GENERATOR_QUOTA as FREE_MONTHLY_GENERATOR_QUOTA,
)

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
CORS(
    app,
    resources={r"/*": {"origins": "*"}},
    allow_headers=["Content-Type", "Authorization", "X-App-Platform"],
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)

register_boundaries(app)


@app.errorhandler(Exception)
def handle_unhandled_exception(err):
    """Return HTTP errors cleanly while auditing unexpected 5xx server failures."""
    if isinstance(err, HTTPException):
        if (err.code or 500) >= 500:
            record_audit_log(
                log_level='ERROR',
                event_type='api_error',
                endpoint=request.path,
                message=f'HTTP {err.code}: {err.description}',
            )
        return err
    record_audit_log(
        actor_user_id=getattr(request, 'user_id', None),
        log_level='ERROR',
        event_type='api_error',
        endpoint=request.path,
        message=f'Unhandled {type(err).__name__}: {err}',
    )
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
