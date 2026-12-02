from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..auth_deps import require_roles
from ..database import get_db
from ..models import KarantinaKaydi, Kullanici
from ..schemas import KarantinaCreate, KarantinaOut, KarantinaReprocessRequest, OlcumIngest
from ..services import ingest_measurement, parse_csv_line_to_ingest

router = APIRouter(prefix="/api/quarantine", tags=["Karantina Yönetimi"])


@router.get("", response_model=list[KarantinaOut])
def list_quarantine(durum: str | None = None, db: Session = Depends(get_db)):
    try:
        stmt = select(KarantinaKaydi).order_by(KarantinaKaydi.olusturulma_zamani.desc(), KarantinaKaydi.karantina_id.desc())
        if durum:
            stmt = stmt.where(KarantinaKaydi.durum == durum)
        return db.execute(stmt).scalars().all()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("", response_model=KarantinaOut, status_code=status.HTTP_201_CREATED)
def add_quarantine_record(
    payload: KarantinaCreate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin", "operator")),
):
    item = KarantinaKaydi(**payload.model_dump())
    db.add(item)
    try:
        db.commit()
        db.refresh(item)
        return item
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/{karantina_id}/reprocess", response_model=KarantinaOut)
def reprocess_quarantine(
    karantina_id: int,
    payload: KarantinaReprocessRequest,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    """Karantinadaki bozuk satırı düzeltip yeniden ölçüm tablosuna işler."""
    item = db.get(KarantinaKaydi, karantina_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Karantina kaydı bulunamadı.")

    raw_line = payload.duzeltilmis_veri or item.ham_veri
    try:
        parsed = (OlcumIngest.model_validate_json(raw_line) if raw_line.lstrip().startswith("{")
                  else parse_csv_line_to_ingest(raw_line))
        ingest_measurement(db, parsed, commit=False)
        item.ham_veri = raw_line
        item.durum = "yeniden_islendi"
        item.islem_zamani = datetime.now(timezone.utc)
        item.isleyen_id = user.kullanici_id
        db.commit()
        db.refresh(item)
        return item
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Yeniden işleme başarısız: {exc}") from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu sıra numarasına sahip ölçüm zaten mevcut.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/{karantina_id}/ignore", response_model=KarantinaOut)
def ignore_quarantine(
    karantina_id: int,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    item = db.get(KarantinaKaydi, karantina_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Karantina kaydı bulunamadı.")
    try:
        item.durum = "yoksayildi"
        item.islem_zamani = datetime.now(timezone.utc)
        item.isleyen_id = user.kullanici_id
        db.commit()
        db.refresh(item)
        return item
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc
