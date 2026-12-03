"""Veritabanı tablolarını (yoksa) oluşturan ve örnek başlangıç verisini yükleyen yardımcı betik."""
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine
from .models import Cihaz, EsikKurali, Konum, Kullanici, Rol, Sensor


def migrate_legacy_sqlite_schema() -> None:
    """Eski yerel demo veritabanlarını mevcut ORM modeliyle uyumlu tutar."""
    if engine.dialect.name != "sqlite":
        return

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "olcum" in tables:
        columns = {column["name"] for column in inspector.get_columns("olcum")}
        if "oturum_id" not in columns:
            # Eski demo kayıtları manuel oturum kabul edilir; ALTER mevcut verileri korur.
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE olcum "
                        "ADD COLUMN oturum_id VARCHAR(36) NOT NULL DEFAULT 'manuel'"
                    )
                )

    if "karantina_kaydi" in tables:
        columns = {column["name"] for column in inspector.get_columns("karantina_kaydi")}
        if "mesaj_kimligi" not in columns:
            # Eski karantina kayıtları kimliksiz kalır; yeni kayıtlar benzersiz kimlik alabilir.
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE karantina_kaydi ADD COLUMN mesaj_kimligi VARCHAR(64)")
                )
                connection.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_karantina_kaydi_mesaj_kimligi "
                        "ON karantina_kaydi (mesaj_kimligi)"
                    )
                )


def ensure_seed_data(db: Session) -> None:
    """Roller, kullanıcılar, konum, ARD01 cihazı, 4 sensör kanalı ve varsayılan eşik kurallarını ekler."""
    migrate_legacy_sqlite_schema()
    Base.metadata.create_all(bind=db.get_bind())

    roles_data = [
        ("admin", "Tüm sistem, cihaz, sensör, eşik kuralı ve kullanıcı yönetimi yetkisi"),
        ("operator", "Canlı izleme, alarm onaylama, kalibrasyon ve karantina işleme yetkisi"),
        ("izleyici", "Salt okunur izleme ve rapor görüntüleme yetkisi"),
    ]
    role_map: dict[str, Rol] = {}
    for r_name, r_desc in roles_data:
        rol = db.execute(select(Rol).where(Rol.rol_adi == r_name)).scalar_one_or_none()
        if rol is None:
            rol = Rol(rol_adi=r_name, aciklama=r_desc)
            db.add(rol)
            db.flush()
        role_map[r_name] = rol

    users_data = [
        ("admin", "admin", "Sistem Yöneticisi", "admin@sensoragi.local"),
        ("operator", "operator1", "Nöbetçi Operatör", "operator@sensoragi.local"),
        ("izleyici", "izleyici1", "Misafir İzleyici", "izleyici@sensoragi.local"),
    ]
    for r_name, u_name, full_name, email in users_data:
        exists = db.execute(select(Kullanici).where(Kullanici.kullanici_adi == u_name)).scalar_one_or_none()
        if exists is None:
            db.add(
                Kullanici(
                    rol_id=role_map[r_name].rol_id,
                    kullanici_adi=u_name,
                    ad_soyad=full_name,
                    eposta=email,
                    sifre_hash=f"demo-hash-{u_name}",
                )
            )

    konum = db.execute(select(Konum).where(Konum.konum_adi == "Gömülü Sistemler Laboratuvarı")).scalar_one_or_none()
    if konum is None:
        konum = Konum(
            konum_adi="Gömülü Sistemler Laboratuvarı",
            bina="Mühendislik Binası",
            kat="Zemin",
            aciklama="Arduino ve sensör test istasyonu",
        )
        db.add(konum)
        db.flush()

    cihaz = db.execute(select(Cihaz).where(Cihaz.cihaz_kodu == "ARD01")).scalar_one_or_none()
    if cihaz is None:
        cihaz = Cihaz(
            konum_id=konum.konum_id,
            cihaz_kodu="ARD01",
            cihaz_adi="Arduino Uno Test Düğümü 01",
            model="Arduino Uno R3",
            seri_port="COM3",
            durum="aktif",
        )
        db.add(cihaz)
        db.flush()

    sensors_data = [
        ("SONAR01", "HC-SR04", "mesafe", "Mesafe", "cm", "TRIG:D9, ECHO:D10", 2.0, 400.0, "Yakın Cisim Uyarısı (< 15 cm)", "<", 15.0, None, "kritik"),
        ("DHT11_TEMP", "DHT11 Sıcaklık", "sicaklik", "Sıcaklık", "°C", "D2 (10kΩ pull-up)", 0.0, 50.0, "Yüksek Sıcaklık (> 32 °C)", ">", None, 32.0, "uyari"),
        ("DHT11_HUM", "DHT11 Nem", "nem", "Nem", "%", "D2 (10kΩ pull-up)", 20.0, 90.0, "Yüksek Nem (> %75)", ">", None, 75.0, "uyari"),
        ("LDR01", "LDR Işık", "isik", "Işık Şiddeti", "birim", "A0 (10kΩ bölücü)", 0.0, 1023.0, "Düşük Aydınlatma (< 150)", "<", 150.0, None, "bilgi"),
    ]
    for s_code, s_name, s_type, qty, unit, pin, min_v, max_v, r_name, op, emin, emax, sev in sensors_data:
        sensor = db.execute(
            select(Sensor).where(Sensor.cihaz_id == cihaz.cihaz_id, Sensor.sensor_kodu == s_code)
        ).scalar_one_or_none()
        if sensor is None:
            sensor = Sensor(
                cihaz_id=cihaz.cihaz_id,
                sensor_kodu=s_code,
                sensor_adi=s_name,
                sensor_tipi=s_type,
                olcum_buyuklugu=qty,
                birim=unit,
                pin_bilgisi=pin,
                min_gecerli_deger=min_v,
                max_gecerli_deger=max_v,
            )
            db.add(sensor)
            db.flush()
            db.add(
                EsikKurali(
                    sensor_id=sensor.sensor_id,
                    kural_adi=r_name,
                    kosul_operatoru=op,
                    esik_min=emin,
                    esik_max=emax,
                    seviye=sev,
                )
            )
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        ensure_seed_data(session)
    print("Başlangıç verisi başarıyla yüklendi.")
