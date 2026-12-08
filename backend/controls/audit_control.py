"""Control Layer — Safe Non-Blocking System Audit Logging Helper."""
from entities.database import SessionLocal
from entities.models import SystemAuditLog, User


def resolve_user_pk(db, actor_user_id) -> int | None:
    """Resolve an integer User.id from either an int PK or UUID string."""
    if isinstance(actor_user_id, int) and not isinstance(actor_user_id, bool):
        return actor_user_id
    if isinstance(actor_user_id, str) and actor_user_id.strip():
        return db.query(User.id).filter(User.user_id == actor_user_id.strip()).scalar()
    return None


def add_audit_log(
    db,
    *,
    actor_pk: int | None = None,
    actor_user_id: str | int | None = None,
    log_level: str = 'INFO',
    event_type: str = 'api_error',
    endpoint: str | None = None,
    latency_ms: int | None = None,
    message: str = '',
    metadata_json: dict | None = None,
):
    """Attach a SystemAuditLog row to an open SQLAlchemy session."""
    resolved_pk = actor_pk if actor_pk is not None else resolve_user_pk(db, actor_user_id)
    db.add(SystemAuditLog(
        actor_user_id=resolved_pk,
        log_level=(log_level or 'INFO')[:10],
        event_type=(event_type or 'api_error')[:30],
        endpoint=endpoint[:150] if endpoint else None,
        latency_ms=int(round(latency_ms)) if latency_ms is not None else None,
        message=(message or 'System event')[:500],
        metadata_json=metadata_json,
    ))


def record_audit_log(
    *,
    actor_pk: int | None = None,
    actor_user_id: str | int | None = None,
    log_level: str = 'INFO',
    event_type: str = 'api_error',
    endpoint: str | None = None,
    latency_ms: int | None = None,
    message: str = '',
    metadata_json: dict | None = None,
):
    """Persist a SystemAuditLog row in an isolated transaction without raising."""
    db = SessionLocal()
    try:
        add_audit_log(
            db,
            actor_pk=actor_pk,
            actor_user_id=actor_user_id,
            log_level=log_level,
            event_type=event_type,
            endpoint=endpoint,
            latency_ms=latency_ms,
            message=message,
            metadata_json=metadata_json,
        )
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
