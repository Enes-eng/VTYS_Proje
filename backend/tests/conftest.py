"""Ortak test düzeneği.

* ``client``      : her test için geçici SQLite veritabanı + tohum veri ile FastAPI TestClient
                    (RabbitMQ kapalı; Docker gerektirmez).
* ``pg_engine``   : docker compose ile açılan gerçek PostgreSQL'e bağlanır; ulaşılamıyorsa testi atlar.
"""
import os
import tempfile

import pytest

os.environ["RABBITMQ_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.live import live_manager  # noqa: E402
from app.main import app  # noqa: E402
from app.seed_db import ensure_seed_data  # noqa: E402

ADMIN = {"X-User-Id": "1"}
OPERATOR = {"X-User-Id": "2"}
VIEWER = {"X-User-Id": "3"}


@pytest.fixture()
def client():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with Session() as db:
        ensure_seed_data(db)

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    # live_manager süreç boyunca tek örnektir; testler arasında sızıntı olmasın
    live_manager.latest_by_sensor.clear()
    live_manager.history_by_sensor.clear()
    live_manager.last_message_at = None
    live_manager.connections.clear()
    live_manager.recent_events.clear()
    live_manager.recent_event_order.clear()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        c.session_factory = Session  # testler doğrudan veritabanına bakabilsin
        yield c
    app.dependency_overrides.clear()
    engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture(scope="session")
def pg_engine():
    """Gerçek PostgreSQL (docker compose up -d). Ulaşılamıyorsa ilgili testler atlanır."""
    url = os.environ.get("TEST_DATABASE_URL", settings.database_url)
    if not url.startswith("postgresql"):
        pytest.skip("PostgreSQL URL'i yok (DATABASE_URL/TEST_DATABASE_URL).")
    engine = create_engine(url, pool_size=20, max_overflow=10, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            seeded = conn.execute(text("SELECT count(*) FROM sensor")).scalar_one()
    except Exception as exc:  # noqa: BLE001
        engine.dispose()
        pytest.skip(f"PostgreSQL'e ulaşılamadı ({type(exc).__name__}); 'docker compose up -d' çalıştırın.")
    if seeded < 4:
        engine.dispose()
        pytest.skip("Tohum veri yüklü değil (db/02_seed.sql).")
    yield engine
    engine.dispose()
