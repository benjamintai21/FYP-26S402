"""Compatibility facade re-exporting Entity persistence from entities.database."""
from entities.database import Base, DATABASE_URL, SessionLocal, engine, get_db, init_db

__all__ = ['Base', 'DATABASE_URL', 'SessionLocal', 'engine', 'get_db', 'init_db']
