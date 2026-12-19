"""Control Layer — PDPA Two-Tier Data Classification (Confidential vs. Non-Confidential) & Field Encryption."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import os

from cryptography.fernet import Fernet, InvalidToken

from entities.database import SessionLocal
from entities.models import (
    CohortMember,
    Consent,
    DailyLog,
    SensitiveHealthProfile,
    User,
    UserProfile,
)

CONFIDENTIAL_STRIP_KEYS = frozenset({
    'medicalConditions',
    'medical_conditions',
    'precautionNotes',
    'precaution_notes',
    'encrypted_conditions_blob',
    'healthPrecautions',
    'healthPrecautionsMeta',
    'clinicianCleared',
})

PDPA_DATA_CLASSIFICATION = {
    'framework': 'Singapore PDPA (Personal Data Protection Act) Two-Tier Data Isolation',
    'encryption': {
        'algorithm': 'Fernet (AES-128-CBC + HMAC-SHA256 authenticated encryption)',
        'keySource': 'PDPA_ENCRYPTION_KEY environment secret (256-bit SHA-256 key derivation)',
        'scope': 'Tier-1 Sensitive Health Precautions (conditions, precaution notes, clinician-clearance flag)',
    },
    'safeguards': [
        {
            'id': 'two_tier_split',
            'label': 'Confidential vs. Non-Confidential Separation',
            'detail': 'Direct identifiers (users) and encrypted health precautions (sensitive_health_profiles) are isolated from operational/analytics tables via opaque UUID pseudonym_token.',
        },
        {
            'id': 'field_encryption',
            'label': 'Authenticated Encryption at Rest',
            'detail': 'Self-reported medical precautions are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) before persistence; raw condition labels are never stored in plaintext.',
        },
        {
            'id': 'serializer_stripping',
            'label': 'API Boundary Leak Prevention',
            'detail': 'Business analytics, community, challenge, and standard Admin user endpoints strictly strip all Tier-1 confidential health attributes.',
        },
        {
            'id': 'k_anonymity',
            'label': 'Backend k-Anonymity Suppression (k >= 5)',
            'detail': 'Partner cohort analytics suppress all aggregate outputs whenever fewer than 5 distinct opted-in contributors exist, excluding simulated wearable logs.',
        },
    ],
    'tiers': [
        {
            'tier': 'tier_1_confidential',
            'name': 'Tier 1 — Confidential / Sensitive Personal Data',
            'accessPolicy': 'Owner-only (self-service JWT) or security-audited auth flows. Never exposed to Business Partners, Community, or standard Admin user inspection.',
            'storageControls': 'Password hashing (PBKDF2/Werkzeug), Fernet authenticated encryption at rest, and pseudonym_token isolation.',
            'datasets': [
                {
                    'table': 'users',
                    'category': 'Direct Identity PII',
                    'fields': ['email', 'name', 'password_hash', 'reset_token_hash'],
                    'protection': 'Isolated identity table; never joined into biometric ML feature vectors or business analytics.',
                },
                {
                    'table': 'sensitive_health_profiles',
                    'category': 'Sensitive Health Precautions',
                    'fields': ['encrypted_conditions_blob (medical conditions, precaution notes, clinician clearance)'],
                    'protection': 'Encrypted at rest via Fernet (AES-128-CBC + HMAC-SHA256); linked ONLY by pseudonym_token with zero FK to users.id.',
                },
                {
                    'table': 'daily_logs & user_profiles (physiology)',
                    'category': 'Personal Biometric Telemetry',
                    'fields': ['weight_kg', 'height_cm', 'age_years', 'resting_hr', 'sleep_hours', 'calories_intake'],
                    'protection': 'Pseudonymized via UUID pseudonym_token; accessible only to the owning member.',
                },
            ],
        },
        {
            'tier': 'tier_2_non_confidential',
            'name': 'Tier 2 — Non-Confidential / Pseudonymized Operational Data',
            'accessPolicy': 'Used for cohort analytics (with k >= 5 suppression), fairness auditing, public catalog, and community features.',
            'storageControls': 'Coarse bucketing (age_bracket, activity_tier), random leaderboard aliases, and simulated-log filtering.',
            'datasets': [
                {
                    'table': 'user_profiles (coarse segments)',
                    'category': 'Pseudonymized Demographic Segments',
                    'fields': ['pseudonym_token', 'display_name', 'age_bracket', 'activity_tier'],
                    'protection': 'Coarse non-identifying categories used for Fairlearn demographic parity auditing.',
                },
                {
                    'table': 'cohort_members & recommendations (aggregated)',
                    'category': 'Privacy-Preserving Cohort Analytics',
                    'fields': ['cohort_avg_steps', 'cohort_avg_sleep', 'global_shap_drivers'],
                    'protection': 'Aggregated only for explicitly opted-in members with backend k >= 5 suppression.',
                },
                {
                    'table': 'business_services, business_events, business_posts, products, educational_articles',
                    'category': 'Public & Platform Content',
                    'fields': ['service listings', 'workshops', 'community announcements', 'rewards catalog', 'approved wellness articles'],
                    'protection': 'Non-personal operational records safe for public/partner browsing.',
                },
            ],
        },
    ],
}


def _get_fernet() -> Fernet:
    raw_secret = (
        os.environ.get('PDPA_ENCRYPTION_KEY')
        or os.environ.get('JWT_SECRET_KEY')
        or 'healthy360-dev-pdpa-key-change-in-production'
    )
    digest = hashlib.sha256(raw_secret.encode('utf-8')).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_sensitive_payload(payload: dict) -> str:
    """Encrypt a Tier-1 confidential dictionary into an authenticated Fernet token."""
    serialized = json.dumps(payload or {}, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return _get_fernet().encrypt(serialized).decode('utf-8')


def decrypt_sensitive_payload(token: str | None) -> dict:
    """Decrypt a Tier-1 confidential Fernet token back into a dictionary."""
    if not token or not isinstance(token, str):
        return {}
    try:
        raw = _get_fernet().decrypt(token.encode('utf-8'))
        data = json.loads(raw.decode('utf-8'))
        return data if isinstance(data, dict) else {}
    except (InvalidToken, ValueError, TypeError):
        return {}


def strip_confidential_fields(payload: dict) -> dict:
    """Remove any Tier-1 confidential health keys before returning data on non-owner endpoints."""
    if not isinstance(payload, dict):
        return payload
    return {k: v for k, v in payload.items() if k not in CONFIDENTIAL_STRIP_KEYS}


def get_sensitive_health_record(db, pseudonym_token: str | None) -> dict:
    """Load and decrypt a member's Tier-1 confidential health precaution record."""
    default_record = {
        'conditions': [],
        'precautionNotes': '',
        'clinicianCleared': False,
        'encryptedAtRest': True,
        'classification': 'confidential_tier1',
        'updatedAt': None,
    }
    if not pseudonym_token:
        return default_record
    row = db.query(SensitiveHealthProfile).filter_by(pseudonym_token=pseudonym_token).first()
    if not row or not row.encrypted_conditions_blob:
        return default_record
    decrypted = decrypt_sensitive_payload(row.encrypted_conditions_blob)
    conditions = decrypted.get('conditions')
    if not isinstance(conditions, list):
        conditions = []
    return {
        'conditions': [str(c) for c in conditions if isinstance(c, str)],
        'precautionNotes': str(decrypted.get('precautionNotes') or ''),
        'clinicianCleared': bool(decrypted.get('clinicianCleared', False)),
        'encryptedAtRest': True,
        'classification': row.data_classification or 'confidential_tier1',
        'updatedAt': row.updated_at.isoformat() if row.updated_at else None,
    }


def upsert_sensitive_health_record(
    db,
    pseudonym_token: str,
    conditions: list[str],
    precaution_notes: str = '',
    clinician_cleared: bool = False,
) -> dict:
    """Encrypt and store a member's Tier-1 confidential health precaution record."""
    clean_notes = (precaution_notes or '').strip()[:300]
    payload = {
        'conditions': list(conditions),
        'precautionNotes': clean_notes,
        'clinicianCleared': bool(clinician_cleared),
    }
    encrypted_blob = encrypt_sensitive_payload(payload)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    row = db.query(SensitiveHealthProfile).filter_by(pseudonym_token=pseudonym_token).first()
    if not row:
        row = SensitiveHealthProfile(
            pseudonym_token=pseudonym_token,
            encrypted_conditions_blob=encrypted_blob,
            data_classification='confidential_tier1',
            consent_recorded_at=now_utc,
            updated_at=now_utc,
        )
        db.add(row)
    else:
        row.encrypted_conditions_blob = encrypted_blob
        row.data_classification = 'confidential_tier1'
        if not row.consent_recorded_at:
            row.consent_recorded_at = now_utc
        row.updated_at = now_utc
    return {
        **payload,
        'encryptedAtRest': True,
        'classification': 'confidential_tier1',
        'updatedAt': now_utc.isoformat(),
    }


def pdpa_classification_ctrl(include_live_stats: bool = False):
    """Return the PDPA Two-Tier Confidential vs. Non-Confidential architecture manifest."""
    from controls.medical_guardrail_control import list_medical_conditions_catalog

    response = {
        **PDPA_DATA_CLASSIFICATION,
        'supportedConditionsCatalog': list_medical_conditions_catalog(),
    }
    if include_live_stats:
        db = SessionLocal()
        try:
            response['liveComplianceStats'] = {
                'tier1IdentityAccounts': db.query(User).count(),
                'tier1EncryptedHealthVaults': db.query(SensitiveHealthProfile).count(),
                'tier1PseudonymizedBiometricLogs': db.query(DailyLog).count(),
                'tier2PseudonymizedProfiles': db.query(UserProfile).count(),
                'tier2OptedInCohortMemberships': db.query(CohortMember).count(),
                'activePdpaConsentRecords': db.query(Consent).filter_by(is_granted=True).count(),
                'kAnonymityThreshold': 5,
                'adminConfidentialExposure': 'blocked_by_serializer',
            }
        finally:
            db.close()
    return response, 200
