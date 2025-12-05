# instance/database.py
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    # dotenv может быть не установлен в окружении — продолжаем, переменные окружения
    # могут быть заданы другими способами
    load_dotenv = None

DATABASE_URL = os.getenv("DATABASE_URL")

# Ленивое создание engine и SessionLocal — чтобы импорт модуля не падал
engine = None
SessionLocal = None
Base = declarative_base()

def get_engine(echo: bool = False):
    """Возвращает SQLAlchemy Engine, создаёт его при первом вызове.

    Raises:
        RuntimeError: если `DATABASE_URL` не задан.
    """
    global engine, SessionLocal
    if engine is None:
        if not DATABASE_URL:
            raise RuntimeError(
                "DATABASE_URL не задан. Задайте переменную окружения или создайте .env файл."
            )
        engine = create_engine(DATABASE_URL, echo=echo)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine

def get_session():
    """Возвращает новую сессию SQLAlchemy. Вызывает `get_engine()` при необходимости."""
    if SessionLocal is None:
        # get_engine создаст SessionLocal
        get_engine()
    return SessionLocal()

# Это нужно, чтобы Alembic видел все модели
def get_db_url():
    return DATABASE_URL