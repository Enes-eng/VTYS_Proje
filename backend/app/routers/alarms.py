from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from ..auth_deps import require_roles
from ..database import get_db
from ..models import Alarm, EsikKurali, Kullanici, Sensor
from ..schemas import AlarmOnayRequest, AlarmOut, EsikKuraliCreate, EsikKuraliOut, EsikKuraliUpdate
from ..services import acknowledge_alarm

router = APIRouter(prefix="/api", tags=["Eşik Kuralları ve Alarmlar"])


def _serialize_rule(r: EsikKurali) -> EsikKuraliOut:
    return EsikKuraliOut(
        kural_id=r.kural_id,
        sensor_id=r.sensor_id,
        sensor_adi=r.sensor.sensor_adi if r.sensor else None,
        birim=r.sensor.birim if r.sensor else None,
        kural_adi=r.kural_adi,
        kosul_operatoru=r.kosul_operatoru,
        esik_min=float(r.esik_min) if r.esik_min is not None else None,
        esik_max=float(r.esik_max) if r.esik_max is not None else None,
        seviye=r.seviye,
        aktif=r.aktif,
        olusturulma_zamani=r.olusturulma_zamani,
    )


# --- Eşik Kuralları ---
@router.get("/rules", response_model=list[EsikKuraliOut])
def list_rules(sensor_id: int | None = None, db: Session = Depends(get_db)):
    try:
        stmt = select(EsikKurali).options(joinedload(EsikKurali.sensor)).order_by(EsikKurali.kural_id)
        if sensor_id is not None:
            stmt = stmt.where(EsikKurali.sensor_id == sensor_id)
        rows = db.execute(stmt).scalars().all()
        return [_serialize_rule(r) for r in rows]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/rules", response_model=EsikKuraliOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    payload: EsikKuraliCreate,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    sensor = db.get(Sensor, payload.sensor_id)
    if sensor is None:
        raise HTTPException(status_code=404, detail="Sensör bulunamadı.")
    rule = EsikKurali(**payload.model_dump(), olusturan_id=user.kullanici_id)
    db.add(rule)
    try:
        db.commit()
        rule = (
            db.execute(select(EsikKurali).options(joinedload(EsikKurali.sensor)).where(EsikKurali.kural_id == rule.kural_id))
            .scalar_one()
        )
        return _serialize_rule(rule)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.put("/rules/{kural_id}", response_model=EsikKuraliOut)
def update_rule(
    kural_id: int,
    payload: EsikKuraliUpdate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin", "operator")),
):
    rule = db.get(EsikKurali, kural_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Eşik kuralı bulunamadı.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rule, field, value)
    try:
        db.commit()
        rule = (
            db.execute(select(EsikKurali).options(joinedload(EsikKurali.sensor)).where(EsikKurali.kural_id == kural_id))
            .scalar_one()
        )
        return _serialize_rule(rule)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.delete("/rules/{kural_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    kural_id: int,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    rule = db.get(EsikKurali, kural_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Eşik kuralı bulunamadı.")
    try:
        db.delete(rule)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


# --- Alarmlar ---
@router.get("/alarms", response_model=list[AlarmOut])
def list_alarms(durum: str | None = None, sensor_id: int | None = None, db: Session = Depends(get_db)):
    try:
        stmt = (
            select(Alarm)
            .options(joinedload(Alarm.sensor).joinedload(Sensor.cihaz))
            .order_by(Alarm.tetiklenme_zamani.desc(), Alarm.alarm_id.desc())
        )
        if durum:
            stmt = stmt.where(Alarm.durum == durum)
        if sensor_id is not None:
            stmt = stmt.where(Alarm.sensor_id == sensor_id)

        alarms = db.execute(stmt).scalars().all()
        user_ids = {a.onaylayan_id for a in alarms if a.onaylayan_id is not None}
        user_map: dict[int, str] = {}
        if user_ids:
            users = db.execute(select(Kullanici).where(Kullanici.kullanici_id.in_(user_ids))).scalars().all()
            user_map = {u.kullanici_id: u.ad_soyad for u in users}

        return [
            AlarmOut(
                alarm_id=a.alarm_id,
                sensor_id=a.sensor_id,
                sensor_adi=a.sensor.sensor_adi,
                cihaz_kodu=a.sensor.cihaz.cihaz_kodu,
                birim=a.sensor.birim,
                kural_id=a.kural_id,
                olcum_id=a.olcum_id,
                seviye=a.seviye,
                mesaj=a.mesaj,
                tetiklenen_deger=float(a.tetiklenen_deger) if a.tetiklenen_deger is not None else None,
                durum=a.durum,
                tetiklenme_zamani=a.tetiklenme_zamani,
                onaylayan_id=a.onaylayan_id,
                onaylayan_adi=user_map.get(a.onaylayan_id) if a.onaylayan_id else None,
                onay_zamani=a.onay_zamani,
                onay_notu=a.onay_notu,
            )
            for a in alarms
        ]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/alarms/{alarm_id}/ack", response_model=AlarmOut)
def ack_alarm(
    alarm_id: int,
    payload: AlarmOnayRequest,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    """Alarmı onaylar (transaction içinde kullanıcı ve zaman bilgisiyle)."""
    try:
        a = acknowledge_alarm(db, alarm_id, user, payload.onay_notu)
        return AlarmOut(
            alarm_id=a.alarm_id,
            sensor_id=a.sensor_id,
            sensor_adi=a.sensor.sensor_adi,
            cihaz_kodu=a.sensor.cihaz.cihaz_kodu,
            birim=a.sensor.birim,
            kural_id=a.kural_id,
            olcum_id=a.olcum_id,
            seviye=a.seviye,
            mesaj=a.mesaj,
            tetiklenen_deger=float(a.tetiklenen_deger) if a.tetiklenen_deger is not None else None,
            durum=a.durum,
            tetiklenme_zamani=a.tetiklenme_zamani,
            onaylayan_id=a.onaylayan_id,
            onaylayan_adi=user.ad_soyad,
            onay_zamani=a.onay_zamani,
            onay_notu=a.onay_notu,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/alarms/{alarm_id}/resolve", response_model=AlarmOut)
def resolve_alarm(
    alarm_id: int,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    """Alarmı çözüldü durumuna geçirir."""
    try:
        a = db.execute(
            select(Alarm).options(joinedload(Alarm.sensor).joinedload(Sensor.cihaz)).where(Alarm.alarm_id == alarm_id)
        ).scalar_one_or_none()
        if a is None:
            raise HTTPException(status_code=404, detail="Alarm bulunamadı.")
        a.durum = "cozuldu"
        if a.onaylayan_id is None:
            a.onaylayan_id = user.kullanici_id
        db.commit()
        db.refresh(a)
        return AlarmOut(
            alarm_id=a.alarm_id,
            sensor_id=a.sensor_id,
            sensor_adi=a.sensor.sensor_adi,
            cihaz_kodu=a.sensor.cihaz.cihaz_kodu,
            birim=a.sensor.birim,
            kural_id=a.kural_id,
            olcum_id=a.olcum_id,
            seviye=a.seviye,
            mesaj=a.mesaj,
            tetiklenen_deger=float(a.tetiklenen_deger) if a.tetiklenen_deger is not None else None,
            durum=a.durum,
            tetiklenme_zamani=a.tetiklenme_zamani,
            onaylayan_id=a.onaylayan_id,
            onaylayan_adi=user.ad_soyad,
            onay_zamani=a.onay_zamani,
            onay_notu=a.onay_notu,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc
