"""Compatibility facade re-exporting Auth Control helpers from controls.auth_control."""
from controls.auth_control import ALGORITHM, SECRET_KEY, TOKEN_EXPIRE_HOURS, create_access_token, hash_password, verify_password, verify_token

__all__ = ['ALGORITHM', 'SECRET_KEY', 'TOKEN_EXPIRE_HOURS', 'create_access_token', 'hash_password', 'verify_password', 'verify_token']
