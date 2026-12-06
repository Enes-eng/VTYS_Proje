from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .models import Alarm, Cihaz, EsikKurali, Kalibrasyon, Kullanici, Olcum, Sensor
from .messaging import ALARM_KEY, READING_KEY, alarm_event, enqueue, reading_event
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


def ingest_measurement(
    db: Session, payload: OlcumIngest, *, commit: bool = True, evaluate_rules: bool = True,
) -> tuple[Olcum, list[Alarm], Sensor, Cihaz]:
    """Ölçümü hazırlar. commit=False, çağıranın tüm işi tek transaction'da bitirmesini sağlar."""
    sensor = db.execute(
        select(Sensor)
        .join(Cihaz, Sensor.cihaz_id == Cihaz.cihaz_id)
        .options(joinedload(Sensor.cihaz))
        .where(Cihaz.cihaz_kodu == payload.cihaz_kodu, Sensor.sensor_kodu == payload.sensor_kodu)
    ).scalar_one_or_none()

    if sensor is None:
        raise ValueError(f"Cihaz/sensör bulunamadı: {payload.cihaz_kodu}/{payload.sensor_kodu}")

    now = payload.olcum_zamani or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if payload.durum == "OK":
        assert payload.deger is not None
        ham_dec = Decimal(str(payload.deger)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        try:
            calibrated_dec = apply_active_calibration(db, sensor.sensor_id, payload.deger)
        except InvalidOperation as exc:
            raise ValueError("Kalibre edilmiş ölçüm sayısal sınırları aşıyor.") from exc
        if not calibrated_dec.is_finite() or abs(calibrated_dec) > Decimal("99999999.9999"):
            raise ValueError("Kalibre edilmiş ölçüm NUMERIC(12,4) sınırları dışında.")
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
        oturum_id=payload.oturum_id,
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

    created_alarms = evaluate_measurement_rules(db, olcum, sensor) if evaluate_rules else []
    enqueue(db, READING_KEY, reading_event(olcum, sensor))
    for alarm in created_alarms:
        enqueue(db, ALARM_KEY, alarm_event(alarm, sensor))
    if commit:
        db.commit()
        db.refresh(olcum)
        for alarm in created_alarms:
            db.refresh(alarm)
    return olcum, created_alarms, sensor, sensor.cihaz


def evaluate_measurement_rules(db: Session, olcum: Olcum, sensor: Sensor) -> list[Alarm]:
    """Başarılı ölçüme eşik uygular; tekrar teslimde aynı ölçüm/kural için alarm üretmez.

    RabbitMQ alarm tüketicisi ölçüm satırını kilitleyerek çağırır; UNIQUE kısıtı da son korumadır.
    """
    if olcum.durum != "OK" or olcum.deger is None:
        return []
    existing = set(db.execute(select(Alarm.kural_id).where(Alarm.olcum_id == olcum.olcum_id)).scalars())
    rules = db.execute(select(EsikKurali).where(
        EsikKurali.sensor_id == sensor.sensor_id, EsikKurali.aktif.is_(True),
    )).scalars().all()
    created = []
    for rule in rules:
        if rule.kural_id in existing or not rule_matches(rule, olcum.deger):
            continue
        alarm = Alarm(
            sensor_id=sensor.sensor_id, kural_id=rule.kural_id, olcum_id=olcum.olcum_id,
            seviye=rule.seviye,
            mesaj=f"{sensor.sensor_adi} ({rule.kural_adi}): {float(olcum.deger):.2f} {sensor.birim}",
            tetiklenen_deger=olcum.deger, durum="acik", tetiklenme_zamani=olcum.olcum_zamani,
        )
        db.add(alarm)
        created.append(alarm)
    db.flush()
    return created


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
    try:
        sira_no = int(sira_str)
    except ValueError as exc:
        raise ValueError(f"Geçersiz sıra numarası (tam sayı olmalı): '{sira_str}'") from exc
    try:
        cihaz_zamani_ms = int(zaman_str)
    except ValueError as exc:
        raise ValueError(f"Geçersiz cihaz zamanı (tam sayı olmalı): '{zaman_str}'") from exc
    durum = durum_str.upper()
    if durum not in ("OK", "TIMEOUT", "HATALI"):
        raise ValueError(f"Geçersiz durum: {durum_str}")

    deger: float | None = None
    if durum == "OK":
        try:
            deger = float(deger_str)
        except ValueError as exc:
            raise ValueError(f"Ölçüm değeri sayısal olmalıdır: '{deger_str}'") from exc

    return OlcumIngest(
        cihaz_kodu=cihaz_kodu,
        sensor_kodu=sensor_kodu,
        sira_no=sira_no,
        cihaz_zamani_ms=cihaz_zamani_ms,
        deger=deger,
        durum=durum,  # type: ignore[arg-type]
    )
