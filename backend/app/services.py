from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .models import Alarm, Cihaz, EsikKurali, Kalibrasyon, Kullanici, Olcum, Sensor
from .schemas import OlcumIngest


def apply_active_calibration(db: Session, sensor_id: int, raw_value: float) -> Decimal:
    """Sensörün aktif kalibrasyon katsayılarını uygular: deger = carpan * ham + ofset."""
    cal = db.execute(
        select(Kalibrasyon)
        .where(Kalibrasyon.sensor_id == sensor_id, Kalibrasyon.aktif.is_(True))
        .order_by(Kalibrasyon.uygulama_zamani.desc(), Kalibrasyon.kalibrasyon_id.desc())
        .limit(1)
    ).scalar_one_or_none()

    raw_dec = Decimal(str(raw_value))
    if cal is None:
        return raw_dec.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    calibrated = (cal.carpan * raw_dec) + cal.ofset
    return calibrated.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def rule_matches(rule: EsikKurali, value: Decimal) -> bool:
    """Verilen ölçüm değerinin eşik kuralını ihlal edip etmediğini denetler."""
    op = rule.kosul_operatoru
    emin = rule.esik_min
    emax = rule.esik_max

    if op == ">":
        threshold = emax if emax is not None else emin
        return threshold is not None and value > threshold
    if op == ">=":
        threshold = emax if emax is not None else emin
        return threshold is not None and value >= threshold
    if op == "<":
        threshold = emin if emin is not None else emax
        return threshold is not None and value < threshold
    if op == "<=":
        threshold = emin if emin is not None else emax
        return threshold is not None and value <= threshold
    if op == "disinda":
        return (emin is not None and value < emin) or (emax is not None and value > emax)
    return False


def ingest_measurement(db: Session, payload: OlcumIngest) -> tuple[Olcum, list[Alarm], Sensor, Cihaz]:
    """Ölçümü veritabanına yazar, cihazı günceller ve eşik kurallarını değerlendirir."""
    sensor = db.execute(
        select(Sensor)
        .join(Cihaz, Sensor.cihaz_id == Cihaz.cihaz_id)
        .options(joinedload(Sensor.cihaz))
        .where(Cihaz.cihaz_kodu == payload.cihaz_kodu, Sensor.sensor_kodu == payload.sensor_kodu)
    ).scalar_one_or_none()

    if sensor is None:
        raise ValueError(f"Cihaz/sensör bulunamadı: {payload.cihaz_kodu}/{payload.sensor_kodu}")

    now = payload.olcum_zamani or datetime.now(timezone.utc)
    if payload.durum == "OK":
        assert payload.deger is not None
        ham_dec = Decimal(str(payload.deger)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        calibrated_dec = apply_active_calibration(db, sensor.sensor_id, payload.deger)
        # Fiziksel geçerlilik aralığı kontrolü
        if (
            (sensor.min_gecerli_deger is not None and calibrated_dec < sensor.min_gecerli_deger)
            or (sensor.max_gecerli_deger is not None and calibrated_dec > sensor.max_gecerli_deger)
        ):
            raise ValueError(
                f"Ölçüm değeri ({calibrated_dec} {sensor.birim}) sensörün geçerli aralığı dışında."
            )
    else:
        ham_dec = None
        calibrated_dec = None

    olcum = Olcum(
        sensor_id=sensor.sensor_id,
        sira_no=payload.sira_no,
        ham_deger=ham_dec,
        deger=calibrated_dec,
        durum=payload.durum,
        cihaz_zamani_ms=payload.cihaz_zamani_ms,
        olcum_zamani=now,
    )
    db.add(olcum)
    sensor.cihaz.son_gorulme = now
    db.flush()

    created_alarms: list[Alarm] = []
    if olcum.durum == "OK" and calibrated_dec is not None:
        rules = db.execute(
            select(EsikKurali).where(EsikKurali.sensor_id == sensor.sensor_id, EsikKurali.aktif.is_(True))
        ).scalars().all()
        for rule in rules:
            if rule_matches(rule, calibrated_dec):
                alarm = Alarm(
                    sensor_id=sensor.sensor_id,
                    kural_id=rule.kural_id,
                    olcum_id=olcum.olcum_id,
                    seviye=rule.seviye,
                    mesaj=f"{sensor.sensor_adi} ({rule.kural_adi}): {float(calibrated_dec):.2f} {sensor.birim}",
                    tetiklenen_deger=calibrated_dec,
                    durum="acik",
                    tetiklenme_zamani=now,
                )
                db.add(alarm)
                created_alarms.append(alarm)
        db.flush()

    db.commit()
    db.refresh(olcum)
    for alarm in created_alarms:
        db.refresh(alarm)

    return olcum, created_alarms, sensor, sensor.cihaz


def acknowledge_alarm(
    db: Session,
    alarm_id: int,
    user: Kullanici,
    onay_notu: str | None = None,
) -> Alarm:
    """Alarmı tek bir transaction içinde onaylar."""
    alarm = db.execute(
        select(Alarm).options(joinedload(Alarm.sensor).joinedload(Sensor.cihaz)).where(Alarm.alarm_id == alarm_id)
    ).scalar_one_or_none()
    if alarm is None:
        raise LookupError("Alarm bulunamadı.")
    if alarm.durum == "onaylandi":
        return alarm

    alarm.durum = "onaylandi"
    alarm.onaylayan_id = user.kullanici_id
    alarm.onay_zamani = datetime.now(timezone.utc)
    alarm.onay_notu = onay_notu
    db.commit()
    db.refresh(alarm)
    return alarm


def parse_csv_line_to_ingest(raw_line: str) -> OlcumIngest:
    """Arduino CSV satırını (ARD01,SONAR01,sira_no,zaman_ms,deger,OK/TIMEOUT) ayrıştırır."""
    parts = [p.strip() for p in raw_line.strip().split(",")]
    if len(parts) != 6:
        raise ValueError("Beklenen format: CIHAZ,SENSOR,SIRA_NO,ZAMAN_MS,DEGER,DURUM (6 alan)")

    cihaz_kodu, sensor_kodu, sira_str, zaman_str, deger_str, durum_str = parts
    sira_no = int(sira_str)
    cihaz_zamani_ms = int(zaman_str)
    durum = durum_str.upper()
    if durum not in ("OK", "TIMEOUT", "HATALI"):
        raise ValueError(f"Geçersiz durum: {durum_str}")

    deger: float | None = None
    if durum == "OK":
        deger = float(deger_str)

    return OlcumIngest(
        cihaz_kodu=cihaz_kodu,
        sensor_kodu=sensor_kodu,
        sira_no=sira_no,
        cihaz_zamani_ms=cihaz_zamani_ms,
        deger=deger,
        durum=durum,  # type: ignore[arg-type]
    )
