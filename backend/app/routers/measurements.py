from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from ..auth_deps import require_roles
from ..database import get_db
from ..live import format_durum_metni, live_manager
from ..models import Cihaz, KarantinaKaydi, Kullanici, Olcum, Sensor
from ..schemas import OlcumIngest, OlcumListResponse, OlcumOut, OlcumOzetOut
from ..services import ingest_measurement, parse_csv_line_to_ingest

router = APIRouter(prefix="/api/measurements", tags=["Ölçümler"])


def _serialize_measurement(o: Olcum) -> OlcumOut:
    return OlcumOut(
        olcum_id=o.olcum_id,
        sensor_id=o.sensor_id,
        cihaz_kodu=o.sensor.cihaz.cihaz_kodu,
        sensor_kodu=o.sensor.sensor_kodu,
        sensor_adi=o.sensor.sensor_adi,
        olcum_buyuklugu=o.sensor.olcum_buyuklugu,
        birim=o.sensor.birim,
        oturum_id=o.oturum_id,
        sira_no=o.sira_no,
        ham_deger=float(o.ham_deger) if o.ham_deger is not None else None,
        deger=float(o.deger) if o.deger is not None else None,
        durum=o.durum,
        durum_metni=format_durum_metni(o.durum),
        cihaz_zamani_ms=o.cihaz_zamani_ms,
        olcum_zamani=o.olcum_zamani,
    )


@router.get("", response_model=OlcumListResponse)
def list_measurements(
    sensor_id: int | None = None,
    cihaz_id: int | None = None,
    durum: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Ölçümleri sensör, cihaz, durum ve tarih aralığına göre en yeni üstte olacak şekilde listeler."""
    try:
        base_stmt = (
            select(Olcum)
            .join(Sensor, Olcum.sensor_id == Sensor.sensor_id)
            .options(joinedload(Olcum.sensor).joinedload(Sensor.cihaz))
        )
        count_stmt = select(func.count(Olcum.olcum_id)).join(Sensor, Olcum.sensor_id == Sensor.sensor_id)

        filters = []
        if sensor_id is not None:
            filters.append(Olcum.sensor_id == sensor_id)
        if cihaz_id is not None:
            filters.append(Sensor.cihaz_id == cihaz_id)
        if durum is not None and durum != "":
            filters.append(Olcum.durum == durum)
        if start_time is not None:
            filters.append(Olcum.olcum_zamani >= start_time)
        if end_time is not None:
            filters.append(Olcum.olcum_zamani <= end_time)

        if filters:
            base_stmt = base_stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        total = db.execute(count_stmt).scalar_one()
        rows = (
            db.execute(
                base_stmt.order_by(Olcum.olcum_zamani.desc(), Olcum.olcum_id.desc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return OlcumListResponse(toplam=total, kayitlar=[_serialize_measurement(r) for r in rows])
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Veritabanına erişilemiyor.",
        ) from exc


@router.get("/summary", response_model=list[OlcumOzetOut])
def measurement_summary(
    sensor_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    db: Session = Depends(get_db),
):
    """Sensör bazlı özet istatistikler (AVG başarısız/NULL ölçümlerden etkilenmez)."""
    try:
        stmt = (
            select(
                Sensor.sensor_id,
                Sensor.sensor_adi,
                Sensor.birim,
                func.count(Olcum.olcum_id).label("toplam_deneme"),
                func.coalesce(func.sum(case((Olcum.durum == "OK", 1), else_=0)), 0).label("basarili_sayisi"),
                func.coalesce(func.sum(case((Olcum.durum != "OK", 1), else_=0)), 0).label("basarisiz_sayisi"),
                func.avg(Olcum.deger).label("ortalama"),
                func.min(Olcum.deger).label("minimum"),
                func.max(Olcum.deger).label("maksimum"),
            )
            .outerjoin(Olcum, Sensor.sensor_id == Olcum.sensor_id)
            .group_by(Sensor.sensor_id, Sensor.sensor_adi, Sensor.birim)
            .order_by(Sensor.sensor_id)
        )
        if sensor_id is not None:
            stmt = stmt.where(Sensor.sensor_id == sensor_id)
        if start_time is not None:
            stmt = stmt.where(Olcum.olcum_zamani >= start_time)
        if end_time is not None:
            stmt = stmt.where(Olcum.olcum_zamani <= end_time)

        rows = db.execute(stmt).all()
        return [
            OlcumOzetOut(
                sensor_id=r.sensor_id,
                sensor_adi=r.sensor_adi,
                birim=r.birim,
                toplam_deneme=int(r.toplam_deneme or 0),
                basarili_sayisi=int(r.basarili_sayisi or 0),
                basarisiz_sayisi=int(r.basarisiz_sayisi or 0),
                ortalama=round(float(r.ortalama), 2) if r.ortalama is not None else None,
                minimum=round(float(r.minimum), 2) if r.minimum is not None else None,
                maksimum=round(float(r.maksimum), 2) if r.maksimum is not None else None,
            )
            for r in rows
        ]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/ingest", response_model=OlcumOut, status_code=status.HTTP_201_CREATED)
async def ingest_single_measurement(
    payload: OlcumIngest,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin", "operator")),
):
    """Tekil ölçüm kaydeder (manuel giriş/simülatör), eşik kurallarını çalıştırır ve canlı panele yayınlar."""
    try:
        olcum, created_alarms, sensor, cihaz = ingest_measurement(db, payload)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Mükerrer kayıt engellendi: {payload.cihaz_kodu}/{payload.sensor_kodu} için sira_no={payload.sira_no} zaten mevcut.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc

    await live_manager.publish_reading(
        {
            "olcum_id": olcum.olcum_id,
            "oturum_id": olcum.oturum_id,
            "sensor_id": sensor.sensor_id,
            "cihaz_kodu": cihaz.cihaz_kodu,
            "sensor_kodu": sensor.sensor_kodu,
            "sensor_adi": sensor.sensor_adi,
            "olcum_buyuklugu": sensor.olcum_buyuklugu,
            "birim": sensor.birim,
            "sira_no": olcum.sira_no,
            "deger": float(olcum.deger) if olcum.deger is not None else None,
            "durum": olcum.durum,
            "olcum_zamani": olcum.olcum_zamani.isoformat(),
        }
    )

    for alarm in created_alarms:
        await live_manager.publish_alarm(
            {
                "alarm_id": alarm.alarm_id,
                "sensor_id": sensor.sensor_id,
                "sensor_adi": sensor.sensor_adi,
                "cihaz_kodu": cihaz.cihaz_kodu,
                "seviye": alarm.seviye,
                "mesaj": alarm.mesaj,
                "durum": alarm.durum,
                "tetiklenme_zamani": alarm.tetiklenme_zamani.isoformat(),
            }
        )

    return _serialize_measurement(olcum)


class RawCsvIngest(BaseModel):
    ham_satir: str


@router.post("/ingest-raw", response_model=OlcumOut, status_code=status.HTTP_201_CREATED)
async def ingest_raw_csv(
    payload: RawCsvIngest,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin", "operator")),
):
    """Ham Arduino CSV satırını işler; hatalıysa karantina tablosuna düşürür."""
    try:
        parsed = parse_csv_line_to_ingest(payload.ham_satir)
        olcum, created_alarms, sensor, cihaz = ingest_measurement(db, parsed)
    except (ValueError, IntegrityError) as exc:
        db.rollback()
        reason = str(exc)
        if isinstance(exc, IntegrityError):
            reason = "Mükerrer sıra numarası (UNIQUE kısıtı ihlali)"
        try:
            q_item = KarantinaKaydi(
                ham_veri=payload.ham_satir,
                hata_nedeni=reason,
                kaynak_kuyruk="manuel_ham_giris",
                durum="bekliyor",
            )
            db.add(q_item)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise HTTPException(
            status_code=422,
            detail=f"Veri karantinaya alındı: {reason}",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc

    await live_manager.publish_reading(
        {
            "olcum_id": olcum.olcum_id,
            "oturum_id": olcum.oturum_id,
            "sensor_id": sensor.sensor_id,
            "cihaz_kodu": cihaz.cihaz_kodu,
            "sensor_kodu": sensor.sensor_kodu,
            "sensor_adi": sensor.sensor_adi,
            "olcum_buyuklugu": sensor.olcum_buyuklugu,
            "birim": sensor.birim,
            "sira_no": olcum.sira_no,
            "deger": float(olcum.deger) if olcum.deger is not None else None,
            "durum": olcum.durum,
            "olcum_zamani": olcum.olcum_zamani.isoformat(),
        }
    )
    for alarm in created_alarms:
        await live_manager.publish_alarm(
            {
                "alarm_id": alarm.alarm_id,
                "sensor_id": sensor.sensor_id,
                "sensor_adi": sensor.sensor_adi,
                "cihaz_kodu": cihaz.cihaz_kodu,
                "seviye": alarm.seviye,
                "mesaj": alarm.mesaj,
                "durum": alarm.durum,
                "tetiklenme_zamani": alarm.tetiklenme_zamani.isoformat(),
            }
        )
    return _serialize_measurement(olcum)
