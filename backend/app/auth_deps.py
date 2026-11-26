from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from .database import get_db
from .models import Kullanici


def get_current_user(
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> Kullanici | None:
    """İstek başlığındaki X-User-Id değerine göre aktif kullanıcıyı döndürür."""
    if x_user_id is None:
        return None
    try:
        user = db.execute(
            select(Kullanici)
            .options(joinedload(Kullanici.rol))
            .where(Kullanici.kullanici_id == x_user_id, Kullanici.aktif.is_(True))
        ).scalar_one_or_none()
        return user
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Veritabanına erişilemiyor.",
        ) from exc


def require_roles(*allowed_roles: str):
    """Belirtilen rollere sahip olmayan kullanıcıları engeller."""

    def dependency(user: Kullanici | None = Depends(get_current_user)) -> Kullanici | None:
        # Demo kolaylığı: başlık yoksa varsayılan olarak yönetici izni yerine rol kontrolü uygulanır.
        # UI her istekte seçili kullanıcının X-User-Id başlığını gönderir.
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bu işlem için kullanıcı seçimi/oturumu gereklidir (X-User-Id).",
            )
        if user.rol.rol_adi not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Yetkisiz işlem: '{user.rol.rol_adi}' rolü bu işlemi yapamaz.",
            )
        return user

    return dependency
