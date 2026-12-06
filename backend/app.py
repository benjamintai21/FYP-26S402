"""Healthy360 Flask Application Entrypoint (BCE Architecture: boundaries -> controls -> entities)."""
import logging

from flask import Flask
from flask_cors import CORS

from boundaries import register_boundaries
from controls.subscription_store_control import FREE_MONTHLY_GENERATOR_QUOTA

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
CORS(
    app,
    resources={r"/*": {"origins": "*"}},
    allow_headers=["Content-Type", "Authorization", "X-App-Platform"],
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)

register_boundaries(app)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
