from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from ..auth_deps import require_roles
from ..database import get_db
from ..models import Cihaz, Kalibrasyon, Konum, Kullanici, Sensor
from ..schemas import (
    CihazCreate,
    CihazOut,
    CihazUpdate,
    KalibrasyonCreate,
    KalibrasyonOut,
    KonumCreate,
    KonumOut,
    KonumUpdate,
    SensorCreate,
    SensorOut,
    SensorUpdate,
)

router = APIRouter(prefix="/api", tags=["Cihaz, Konum ve Sensör Yönetimi"])


def _serialize_device(d: Cihaz) -> CihazOut:
    return CihazOut(
        cihaz_id=d.cihaz_id,
        konum_id=d.konum_id,
        konum_adi=d.konum.konum_adi if d.konum else None,
        cihaz_kodu=d.cihaz_kodu,
        cihaz_adi=d.cihaz_adi,
        model=d.model,
        seri_port=d.seri_port,
        durum=d.durum,
        son_gorulme=d.son_gorulme,
        olusturulma_zamani=d.olusturulma_zamani,
    )


def _serialize_sensor(s: Sensor) -> SensorOut:
    return SensorOut(
        sensor_id=s.sensor_id,
        cihaz_id=s.cihaz_id,
        cihaz_kodu=s.cihaz.cihaz_kodu if s.cihaz else None,
        sensor_kodu=s.sensor_kodu,
        sensor_adi=s.sensor_adi,
        sensor_tipi=s.sensor_tipi,
        olcum_buyuklugu=s.olcum_buyuklugu,
        birim=s.birim,
        pin_bilgisi=s.pin_bilgisi,
        min_gecerli_deger=float(s.min_gecerli_deger) if s.min_gecerli_deger is not None else None,
        max_gecerli_deger=float(s.max_gecerli_deger) if s.max_gecerli_deger is not None else None,
        aktif=s.aktif,
        olusturulma_zamani=s.olusturulma_zamani,
    )


# --- Konumlar ---
@router.get("/locations", response_model=list[KonumOut])
def list_locations(db: Session = Depends(get_db)):
    try:
        return db.execute(select(Konum).order_by(Konum.konum_id)).scalars().all()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/locations", response_model=KonumOut, status_code=status.HTTP_201_CREATED)
def create_location(
    payload: KonumCreate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    konum = Konum(**payload.model_dump())
    db.add(konum)
    try:
        db.commit()
        db.refresh(konum)
        return konum
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu konum adı zaten kayıtlı.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.put("/locations/{konum_id}", response_model=KonumOut)
def update_location(
    konum_id: int,
    payload: KonumUpdate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    konum = db.get(Konum, konum_id)
    if konum is None:
        raise HTTPException(status_code=404, detail="Konum bulunamadı.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(konum, field, value)
    try:
        db.commit()
        db.refresh(konum)
        return konum
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu konum adı zaten kullanılıyor.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.delete("/locations/{konum_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(
    konum_id: int,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    konum = db.get(Konum, konum_id)
    if konum is None:
        raise HTTPException(status_code=404, detail="Konum bulunamadı.")
    try:
        db.delete(konum)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


# --- Cihazlar ---
@router.get("/devices", response_model=list[CihazOut])
def list_devices(db: Session = Depends(get_db)):
    try:
        devices = (
            db.execute(select(Cihaz).options(joinedload(Cihaz.konum)).order_by(Cihaz.cihaz_id))
            .scalars()
            .all()
        )
        return [_serialize_device(d) for d in devices]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/devices", response_model=CihazOut, status_code=status.HTTP_201_CREATED)
def create_device(
    payload: CihazCreate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    if payload.konum_id is not None and db.get(Konum, payload.konum_id) is None:
        raise HTTPException(status_code=400, detail="Seçilen konum bulunamadı.")
    device = Cihaz(**payload.model_dump())
    db.add(device)
    try:
        db.commit()
        device = (
            db.execute(select(Cihaz).options(joinedload(Cihaz.konum)).where(Cihaz.cihaz_id == device.cihaz_id))
            .scalar_one()
        )
        return _serialize_device(device)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu cihaz kodu zaten kayıtlı.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.put("/devices/{cihaz_id}", response_model=CihazOut)
def update_device(
    cihaz_id: int,
    payload: CihazUpdate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    device = db.get(Cihaz, cihaz_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Cihaz bulunamadı.")
    data = payload.model_dump(exclude_unset=True)
    if "konum_id" in data and data["konum_id"] is not None and db.get(Konum, data["konum_id"]) is None:
        raise HTTPException(status_code=400, detail="Seçilen konum bulunamadı.")
    for field, value in data.items():
        setattr(device, field, value)
    try:
        db.commit()
        device = (
            db.execute(select(Cihaz).options(joinedload(Cihaz.konum)).where(Cihaz.cihaz_id == cihaz_id))
            .scalar_one()
        )
        return _serialize_device(device)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.delete("/devices/{cihaz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    cihaz_id: int,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    device = db.get(Cihaz, cihaz_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Cihaz bulunamadı.")
    try:
        db.delete(device)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


# --- Sensörler ---
@router.get("/sensors", response_model=list[SensorOut])
def list_sensors(cihaz_id: int | None = None, db: Session = Depends(get_db)):
    try:
        stmt = select(Sensor).options(joinedload(Sensor.cihaz)).order_by(Sensor.sensor_id)
        if cihaz_id is not None:
            stmt = stmt.where(Sensor.cihaz_id == cihaz_id)
        sensors = db.execute(stmt).scalars().all()
        return [_serialize_sensor(s) for s in sensors]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/sensors", response_model=SensorOut, status_code=status.HTTP_201_CREATED)
def create_sensor(
    payload: SensorCreate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    if db.get(Cihaz, payload.cihaz_id) is None:
        raise HTTPException(status_code=400, detail="Bağlanacak cihaz bulunamadı.")
    sensor = Sensor(**payload.model_dump())
    db.add(sensor)
    try:
        db.commit()
        sensor = (
            db.execute(select(Sensor).options(joinedload(Sensor.cihaz)).where(Sensor.sensor_id == sensor.sensor_id))
            .scalar_one()
        )
        return _serialize_sensor(sensor)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu cihazda aynı sensör kodu zaten tanımlı.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.put("/sensors/{sensor_id}", response_model=SensorOut)
def update_sensor(
    sensor_id: int,
    payload: SensorUpdate,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    sensor = db.get(Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(status_code=404, detail="Sensör bulunamadı.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(sensor, field, value)
    if (
        sensor.min_gecerli_deger is not None
        and sensor.max_gecerli_deger is not None
        and sensor.min_gecerli_deger > sensor.max_gecerli_deger
    ):
        raise HTTPException(status_code=400, detail="Minimum geçerli değer, maksimum değerden büyük olamaz.")
    try:
        db.commit()
        sensor = (
            db.execute(select(Sensor).options(joinedload(Sensor.cihaz)).where(Sensor.sensor_id == sensor_id))
            .scalar_one()
        )
        return _serialize_sensor(sensor)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.delete("/sensors/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensor(
    sensor_id: int,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin")),
):
    sensor = db.get(Sensor, sensor_id)
    if sensor is None:
        raise HTTPException(status_code=404, detail="Sensör bulunamadı.")
    try:
        db.delete(sensor)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


# --- Kalibrasyonlar ---
@router.get("/calibrations", response_model=list[KalibrasyonOut])
def list_calibrations(sensor_id: int | None = None, db: Session = Depends(get_db)):
    try:
        stmt = select(Kalibrasyon).options(joinedload(Kalibrasyon.sensor)).order_by(Kalibrasyon.uygulama_zamani.desc())
        if sensor_id is not None:
            stmt = stmt.where(Kalibrasyon.sensor_id == sensor_id)
        rows = db.execute(stmt).scalars().all()
        return [
            KalibrasyonOut(
                kalibrasyon_id=k.kalibrasyon_id,
                sensor_id=k.sensor_id,
                sensor_adi=k.sensor.sensor_adi if k.sensor else None,
                kullanici_id=k.kullanici_id,
                carpan=float(k.carpan),
                ofset=float(k.ofset),
                aktif=k.aktif,
                notlar=k.notlar,
                uygulama_zamani=k.uygulama_zamani,
            )
            for k in rows
        ]
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.post("/calibrations", response_model=KalibrasyonOut, status_code=status.HTTP_201_CREATED)
def create_calibration(
    payload: KalibrasyonCreate,
    db: Session = Depends(get_db),
    user: Kullanici = Depends(require_roles("admin", "operator")),
):
    sensor = db.get(Sensor, payload.sensor_id)
    if sensor is None:
        raise HTTPException(status_code=404, detail="Sensör bulunamadı.")
    try:
        # Önceki aktif kalibrasyonları pasife çek (transaction içinde)
        prev_active = (
            db.execute(
                select(Kalibrasyon).where(
                    Kalibrasyon.sensor_id == payload.sensor_id, Kalibrasyon.aktif.is_(True)
                )
            )
            .scalars()
            .all()
        )
        for p in prev_active:
            p.aktif = False

        cal = Kalibrasyon(
            sensor_id=payload.sensor_id,
            kullanici_id=user.kullanici_id,
            carpan=payload.carpan,
            ofset=payload.ofset,
            aktif=True,
            notlar=payload.notlar,
        )
        db.add(cal)
        db.commit()
        db.refresh(cal)
        return KalibrasyonOut(
            kalibrasyon_id=cal.kalibrasyon_id,
            sensor_id=cal.sensor_id,
            sensor_adi=sensor.sensor_adi,
            kullanici_id=cal.kullanici_id,
            carpan=float(cal.carpan),
            ofset=float(cal.ofset),
            aktif=cal.aktif,
            notlar=cal.notlar,
            uygulama_zamani=cal.uygulama_zamani,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc


@router.delete("/calibrations/{kalibrasyon_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_calibration(
    kalibrasyon_id: int,
    db: Session = Depends(get_db),
    _: Kullanici = Depends(require_roles("admin", "operator")),
):
    cal = db.get(Kalibrasyon, kalibrasyon_id)
    if cal is None:
        raise HTTPException(status_code=404, detail="Kalibrasyon bulunamadı.")
    try:
        db.delete(cal)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc
