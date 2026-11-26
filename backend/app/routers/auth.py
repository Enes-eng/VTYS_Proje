from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Kullanici
from ..schemas import KullaniciOut

router = APIRouter(prefix="/api/auth", tags=["Kullanıcı ve Rol"])


@router.get("/users", response_model=list[KullaniciOut])
def list_users(db: Session = Depends(get_db)):
    """Sistemdeki aktif kullanıcıları ve rollerini listeler."""
    try:
        users = (
            db.execute(
                select(Kullanici)
                .options(joinedload(Kullanici.rol))
                .where(Kullanici.aktif.is_(True))
                .order_by(Kullanici.kullanici_id)
            )
            .scalars()
            .all()
        )
        return [
            KullaniciOut(
                kullanici_id=u.kullanici_id,
                kullanici_adi=u.kullanici_adi,
                ad_soyad=u.ad_soyad,
                eposta=u.eposta,
                rol_adi=u.rol.rol_adi,
                aktif=u.aktif,
            )
            for u in users
        ]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Veritabanına erişilemiyor.",
        ) from exc
