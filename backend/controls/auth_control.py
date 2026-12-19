"""Control Layer — Authentication, Password Hashing, JWT Tokens & Account Access."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets
import uuid

import jwt
from werkzeug.security import check_password_hash, generate_password_hash

from entities.database import SessionLocal
from entities.models import Consent, RevokedToken, User, UserProfile
from controls.audit_control import add_audit_log, record_audit_log
from controls.bootstrap_control import MEMBER_ROLES, PROFILE_ROLES
from controls.user_profile_control import profile_payload, user_payload
from controls.subscription_store_control import refresh_subscription_role

SECRET_KEY = os.getenv('JWT_SECRET_KEY')
if not SECRET_KEY or len(SECRET_KEY.encode('utf-8')) < 32:
    raise RuntimeError('Set JWT_SECRET_KEY to a secret of at least 32 bytes')
ALGORITHM = 'HS256'
TOKEN_EXPIRE_HOURS = 24


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def create_access_token(user_id: str, session_version: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRE_HOURS)
    payload = {'sub': user_id, 'exp': expires, 'jti': str(uuid.uuid4()), 'ver': session_version}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={'require': ['sub', 'exp', 'jti', 'ver']})
        if not isinstance(payload.get('sub'), str) or not isinstance(payload.get('jti'), str) or not isinstance(payload.get('ver'), int):
            return None
        return payload
    except jwt.InvalidTokenError:
        return None


def authenticate_bearer_token(token: str):
    """Validate JWT signature, active user status, session_version, and revocation list."""
    token_data = verify_token(token)
    if not token_data:
        return None
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == token_data['sub']).first()
        revoked = db.query(RevokedToken).filter_by(token_id=token_data['jti']).first()
        if not user or not user.is_active or user.session_version != token_data['ver'] or revoked:
            return None
        refresh_subscription_role(db, user)
        return {'user_id': user.user_id, 'user_role': user.role, 'token_data': token_data}
    finally:
        db.close()


def register_user_ctrl(data, logger=None, platform='web'):
    db = SessionLocal()
    try:
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key].strip() for key in ('email', 'password', 'name')):
            return {'error': 'Missing email, password, or name'}, 400
        if len(data['password']) < 6:
            return {'error': 'Password must be at least 6 characters'}, 400
        role = data.get('role', 'registered')
        if role not in ('registered', 'business'):
            return {'error': 'Invalid registration role'}, 400
        if platform == 'mobile' and role == 'business':
            return {'error': 'Business accounts must register on the web version.'}, 403
        if data.get('consent') is not True:
            return {'error': 'Consent is required'}, 400

        existing = db.query(User).filter(User.email == data['email']).first()
        if existing:
            return {'error': 'Email already registered'}, 409

        user = User(
            email=data['email'],
            password_hash=hash_password(data['password']),
            name=data['name'],
            role=role,
        )
        db.add(user)
        db.flush()
        db.add(UserProfile(user_id=user.id, display_name=data['name'][:100]))
        db.add(Consent(
            user_id=user.id,
            consent_type='pdpa_lifestyle_processing' if role == 'registered' else 'business_account_processing',
            policy_version='v1.0',
            is_granted=True,
        ))
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/register',
            message=f'Registered new {role} account ({user.email}) via {platform}',
            metadata_json={'role': role, 'platform': platform},
        )
        db.commit()
        db.refresh(user)

        token = create_access_token(user.user_id, user.session_version)
        return {'token': token, 'user': user_payload(user)}, 201
    except Exception as err:
        db.rollback()
        if logger:
            logger.exception('Registration failed')
        record_audit_log(
            log_level='ERROR', event_type='api_error', endpoint='/api/register',
            message=f'Registration exception: {type(err).__name__}: {err}',
        )
        return {'error': 'Could not create account'}, 500
    finally:
        db.close()


def login_user_ctrl(data, logger=None, platform='web'):
    db = SessionLocal()
    try:
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('email', 'password')):
            return {'error': 'Missing email or password'}, 400
        profile = data.get('profile')
        if profile is not None and (not isinstance(profile, str) or profile not in PROFILE_ROLES):
            return {'error': 'Invalid account type'}, 400
        if platform == 'mobile' and profile == 'business':
            return {'error': 'Business and System Admin portals are only available on the web version.'}, 403

        user = db.query(User).filter(User.email == data['email']).first()
        if (not user or not user.is_active
                or not verify_password(data['password'], user.password_hash)):
            add_audit_log(
                db, actor_pk=user.id if user else None, log_level='WARN', event_type='auth_event',
                endpoint='/api/login',
                message=f'Failed login attempt for {data["email"]} ({platform})',
                metadata_json={'platform': platform, 'reason': 'invalid_credentials_or_inactive'},
            )
            db.commit()
            return {'error': 'Invalid email, password, or account type'}, 401
        if platform == 'mobile' and user.role not in MEMBER_ROLES:
            return {'error': 'Business and System Admin portals are only available on the web version.'}, 403
        if user.role not in (*MEMBER_ROLES, 'business') or (profile is not None and user.role not in PROFILE_ROLES[profile]):
            return {'error': 'Invalid email, password, or account type'}, 401

        refresh_subscription_role(db, user)
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/login',
            message=f'User {user.email} ({user.role}) signed in via {platform}',
            metadata_json={'role': user.role, 'platform': platform},
        )
        db.commit()
        token = create_access_token(user.user_id, user.session_version)
        result = user_payload(user)
        if user.role in MEMBER_ROLES:
            profile_row = db.query(UserProfile).filter_by(user_id=user.id).one()
            result.update(profile_payload(profile_row, include_confidential=True, db=db))
        return {'token': token, 'user': result}, 200
    except Exception as err:
        db.rollback()
        if logger:
            logger.exception('Login failed')
        record_audit_log(
            log_level='ERROR', event_type='api_error', endpoint='/api/login',
            message=f'Login exception: {type(err).__name__}: {err}',
        )
        return {'error': 'Could not sign in'}, 500
    finally:
        db.close()


def login_admin_ctrl(data, logger=None, platform='web'):
    """Authenticate a System Admin exclusively from the web portal."""
    if platform == 'mobile':
        return {'error': 'System Admin login is only available on the web version.'}, 403
    db = SessionLocal()
    try:
        if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('email', 'password')):
            return {'error': 'Missing email or password'}, 400
        user = db.query(User).filter(User.email == data['email']).first()
        if not user or not user.is_active or user.role != 'admin' or not verify_password(data['password'], user.password_hash):
            add_audit_log(
                db, actor_pk=user.id if user else None, log_level='WARN', event_type='auth_event',
                endpoint='/api/admin/login',
                message=f'Failed admin portal login for {data["email"]}',
            )
            db.commit()
            return {'error': 'Invalid admin credentials'}, 401
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/admin/login',
            message=f'System Admin {user.email} signed in',
        )
        db.commit()
        token = create_access_token(user.user_id, user.session_version)
        return {'token': token, 'user': user_payload(user)}, 200
    except Exception as err:
        db.rollback()
        if logger:
            logger.exception('Admin login failed')
        record_audit_log(
            log_level='ERROR', event_type='api_error', endpoint='/api/admin/login',
            message=f'Admin login exception: {type(err).__name__}: {err}',
        )
        return {'error': 'Could not sign in'}, 500
    finally:
        db.close()


def get_me_ctrl(user_id: str, logger=None):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.user_id == user_id).first()
        if not user:
            return {'error': 'User not found'}, 404
        result = user_payload(user)
        if user.role in MEMBER_ROLES:
            profile = db.query(UserProfile).filter_by(user_id=user.id).first()
            if not profile:
                if logger:
                    logger.error('Profile missing for account')
                return {'error': 'Account profile unavailable'}, 500
            result.update(profile_payload(profile, include_confidential=True, db=db))
        return {'user': result}, 200
    finally:
        db.close()


def logout_user_ctrl(user_id: str, token_data: dict):
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        db.add(RevokedToken(
            token_id=token_data['jti'],
            user_id=user.id,
            expires_at=datetime.fromtimestamp(token_data['exp'], timezone.utc).replace(tzinfo=None),
        ))
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/logout', message=f'User {user.email} signed out',
        )
        db.commit()
        return {'message': 'Logged out'}, 200
    finally:
        db.close()


def change_password_ctrl(user_id: str, data):
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('currentPassword', 'newPassword')):
        return {'error': 'Current and new passwords are required'}, 400
    if len(data['newPassword']) < 6:
        return {'error': 'Password must be at least 6 characters'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(user_id=user_id).one()
        if not verify_password(data['currentPassword'], user.password_hash):
            return {'error': 'Current password is incorrect'}, 400
        user.password_hash = hash_password(data['newPassword'])
        user.session_version += 1
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/change-password', message=f'User {user.email} changed password',
        )
        db.commit()
        return {
            'message': 'Password changed. Other sessions were signed out.',
            'token': create_access_token(user.user_id, user.session_version),
        }, 200
    finally:
        db.close()


_RESET_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def request_password_reset_ctrl(data):
    if not isinstance(data, dict) or not isinstance(data.get('email'), str):
        return {'error': 'Email is required'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.email == data['email'],
            User.role.in_((*MEMBER_ROLES, 'business')),
            User.is_active.is_(True),
        ).first()
        if not user:
            return {'message': 'If the email is registered, a reset token has been generated.'}, 200
        token = ''.join(secrets.choice(_RESET_ALPHABET) for _ in range(6))
        user.reset_token_hash = hashlib.sha256(token.encode()).hexdigest()
        user.reset_token_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=15)
        db.commit()
        print(f'[Password Reset] Token for {user.email}: {token} (expires in 15 min)', flush=True)
        return {'token': token, 'message': 'Reset token generated. In production, this would be emailed.'}, 200
    finally:
        db.close()


def confirm_password_reset_ctrl(data):
    if not isinstance(data, dict) or not all(isinstance(data.get(key), str) and data[key] for key in ('email', 'token', 'password')):
        return {'error': 'Email, token and password are required'}, 400
    if len(data['password']) < 6:
        return {'error': 'Password must be at least 6 characters'}, 400
    db = SessionLocal()
    try:
        user = db.query(User).filter(
            User.email == data['email'],
            User.role.in_((*MEMBER_ROLES, 'business')),
            User.is_active.is_(True),
        ).first()
        normalized_token = data['token'].strip().upper()
        token_hash = hashlib.sha256(normalized_token.encode()).hexdigest()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if (not user or not user.reset_token_hash or not user.reset_token_expires_at
                or user.reset_token_expires_at <= now or not hmac.compare_digest(user.reset_token_hash, token_hash)):
            return {'error': 'Invalid or expired reset token'}, 400
        user.password_hash = hash_password(data['password'])
        user.session_version += 1
        user.reset_token_hash = None
        user.reset_token_expires_at = None
        add_audit_log(
            db, actor_pk=user.id, log_level='INFO', event_type='auth_event',
            endpoint='/api/password-reset/confirm', message=f'Password reset completed for {user.email}',
        )
        db.commit()
        return {'message': 'Password changed'}, 200
    finally:
        db.close()
