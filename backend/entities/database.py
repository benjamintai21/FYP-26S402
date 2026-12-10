"""Entity Layer — Database Engine & Session Persistence."""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Load unified root .env (with fallback to legacy backend/.env) regardless of working directory
_backend_dir = Path(__file__).resolve().parents[1]
_root_env = _backend_dir.parent / ".env"
_legacy_env = _backend_dir / ".env"
if _root_env.exists():
    load_dotenv(dotenv_path=_root_env)
if _legacy_env.exists():
    load_dotenv(dotenv_path=_legacy_env)

DATABASE_URL = os.getenv('DATABASE_URL')
if not DATABASE_URL:
    raise RuntimeError('Set DATABASE_URL before starting the application')

engine = create_engine(
    DATABASE_URL,
    connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite:') else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Yield a scoped SQLAlchemy session and guarantee closure."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create tables automatically when running against SQLite."""
    if engine.dialect.name == 'sqlite':
        Base.metadata.create_all(bind=engine)
