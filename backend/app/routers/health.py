from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import check_db_connection, get_db
from ..live import live_manager

router = APIRouter(prefix="/api", tags=["Sistem"])


@router.get("/health")
def health_check(response: Response, db: Session = Depends(get_db)):
    """Veritabanı ve RabbitMQ canlı tüketici durumunu döner."""
    db_ok = False
    db_error = None
    try:
        db_ok = check_db_connection(db)
    except SQLAlchemyError as exc:
        db_error = str(exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ok" if db_ok else "degraded",
        "database_connected": db_ok,
        "database_error": "Veritabanına erişilemiyor" if not db_ok else None,
        "database_detail": db_error,
        "rabbitmq_connected": live_manager.rabbitmq_connected,
        "rabbitmq_error": live_manager.rabbitmq_error,
        "last_live_message_at": (
            live_manager.last_message_at.isoformat() if live_manager.last_message_at else None
        ),
    }
