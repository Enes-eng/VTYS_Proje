from datetime import datetime
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Rol(Base):
    __tablename__ = "rol"

    rol_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rol_adi: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    aciklama: Mapped[str | None] = mapped_column(Text)

    kullanicilar: Mapped[list["Kullanici"]] = relationship(back_populates="rol")


class Kullanici(Base):
    __tablename__ = "kullanici"

    kullanici_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rol_id: Mapped[int] = mapped_column(ForeignKey("rol.rol_id", ondelete="RESTRICT"), nullable=False)
    kullanici_adi: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    ad_soyad: Mapped[str] = mapped_column(String(100), nullable=False)
    eposta: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    sifre_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    rol: Mapped["Rol"] = relationship(back_populates="kullanicilar")


class Konum(Base):
    __tablename__ = "konum"

    konum_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    konum_adi: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    bina: Mapped[str | None] = mapped_column(String(80))
    kat: Mapped[str | None] = mapped_column(String(30))
    aciklama: Mapped[str | None] = mapped_column(Text)
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    cihazlar: Mapped[list["Cihaz"]] = relationship(back_populates="konum")


class Cihaz(Base):
    __tablename__ = "cihaz"
    __table_args__ = (
        CheckConstraint("durum IN ('aktif', 'pasif', 'bakim')", name="chk_cihaz_durum"),
        Index("idx_cihaz_konum", "konum_id"),
    )

    cihaz_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    konum_id: Mapped[int | None] = mapped_column(ForeignKey("konum.konum_id", ondelete="SET NULL"))
    cihaz_kodu: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    cihaz_adi: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(60), nullable=False, default="Arduino Uno")
    seri_port: Mapped[str | None] = mapped_column(String(40))
    durum: Mapped[str] = mapped_column(String(20), nullable=False, default="aktif")
    son_gorulme: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    konum: Mapped["Konum | None"] = relationship(back_populates="cihazlar")
    sensorler: Mapped[list["Sensor"]] = relationship(back_populates="cihaz", cascade="all, delete-orphan")


class Sensor(Base):
    __tablename__ = "sensor"
    __table_args__ = (
        UniqueConstraint("cihaz_id", "sensor_kodu", name="uq_cihaz_sensor_kodu"),
        CheckConstraint("sensor_tipi IN ('mesafe', 'sicaklik', 'nem', 'isik')", name="chk_sensor_tipi"),
        CheckConstraint(
            "min_gecerli_deger IS NULL OR max_gecerli_deger IS NULL OR min_gecerli_deger <= max_gecerli_deger",
            name="chk_gecerli_aralik",
        ),
        Index("idx_sensor_cihaz", "cihaz_id"),
    )

    sensor_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cihaz_id: Mapped[int] = mapped_column(ForeignKey("cihaz.cihaz_id", ondelete="CASCADE"), nullable=False)
    sensor_kodu: Mapped[str] = mapped_column(String(40), nullable=False)
    sensor_adi: Mapped[str] = mapped_column(String(100), nullable=False)
    sensor_tipi: Mapped[str] = mapped_column(String(30), nullable=False)
    olcum_buyuklugu: Mapped[str] = mapped_column(String(40), nullable=False)
    birim: Mapped[str] = mapped_column(String(20), nullable=False)
    pin_bilgisi: Mapped[str | None] = mapped_column(String(40))
    min_gecerli_deger: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    max_gecerli_deger: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    cihaz: Mapped["Cihaz"] = relationship(back_populates="sensorler")
    olcumler: Mapped[list["Olcum"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")
    kalibrasyonlar: Mapped[list["Kalibrasyon"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")
    esik_kurallari: Mapped[list["EsikKurali"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")
    alarmlar: Mapped[list["Alarm"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")


class Kalibrasyon(Base):
    __tablename__ = "kalibrasyon"
    __table_args__ = (
        CheckConstraint("carpan > 0", name="chk_kalibrasyon_carpan"),
        Index("idx_kalibrasyon_sensor_aktif", "sensor_id", "aktif"),
    )

    kalibrasyon_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor.sensor_id", ondelete="CASCADE"), nullable=False)
    kullanici_id: Mapped[int | None] = mapped_column(ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))
    carpan: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("1.0000"))
    ofset: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, default=Decimal("0.0000"))
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notlar: Mapped[str | None] = mapped_column(Text)
    uygulama_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sensor: Mapped["Sensor"] = relationship(back_populates="kalibrasyonlar")


class Olcum(Base):
    __tablename__ = "olcum"
    __table_args__ = (
        UniqueConstraint("sensor_id", "oturum_id", "sira_no", name="uq_olcum_sensor_sira"),
        CheckConstraint("sira_no >= 0", name="chk_olcum_sira"),
        CheckConstraint("cihaz_zamani_ms IS NULL OR cihaz_zamani_ms >= 0", name="chk_olcum_cihaz_zamani"),
        CheckConstraint("deger IS NULL OR deger BETWEEN -99999999.9999 AND 99999999.9999", name="chk_olcum_sonlu_deger"),
        CheckConstraint("ham_deger IS NULL OR ham_deger BETWEEN -99999999.9999 AND 99999999.9999", name="chk_olcum_sonlu_ham"),
        CheckConstraint("durum IN ('OK', 'TIMEOUT', 'HATALI')", name="chk_olcum_durum"),
        CheckConstraint(
            "(durum = 'OK' AND deger IS NOT NULL) OR (durum IN ('TIMEOUT', 'HATALI') AND deger IS NULL)",
            name="chk_olcum_durum_deger",
        ),
        Index("idx_olcum_sensor_zaman", "sensor_id", "olcum_zamani"),
        Index("idx_olcum_zaman", "olcum_zamani"),
        Index("idx_olcum_durum", "durum"),
    )

    olcum_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor.sensor_id", ondelete="CASCADE"), nullable=False)
    oturum_id: Mapped[str] = mapped_column(String(36), nullable=False, default="manuel", server_default="manuel")
    sira_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ham_deger: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    deger: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    durum: Mapped[str] = mapped_column(String(20), nullable=False)
    cihaz_zamani_ms: Mapped[int | None] = mapped_column(BigInteger)
    olcum_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sensor: Mapped["Sensor"] = relationship(back_populates="olcumler")


class EsikKurali(Base):
    __tablename__ = "esik_kurali"
    __table_args__ = (
        CheckConstraint("kosul_operatoru IN ('>', '>=', '<', '<=', 'disinda')", name="chk_kural_op"),
        CheckConstraint("seviye IN ('bilgi', 'uyari', 'kritik')", name="chk_kural_seviye"),
        CheckConstraint("esik_min IS NOT NULL OR esik_max IS NOT NULL", name="chk_esik_degerleri"),
    )

    kural_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor.sensor_id", ondelete="CASCADE"), nullable=False)
    kural_adi: Mapped[str] = mapped_column(String(100), nullable=False)
    kosul_operatoru: Mapped[str] = mapped_column(String(10), nullable=False)
    esik_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    esik_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    seviye: Mapped[str] = mapped_column(String(20), nullable=False, default="uyari")
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    olusturan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    sensor: Mapped["Sensor"] = relationship(back_populates="esik_kurallari")


class Alarm(Base):
    __tablename__ = "alarm"
    __table_args__ = (
        UniqueConstraint("olcum_id", "kural_id", name="uq_alarm_olcum_kural"),
        CheckConstraint("seviye IN ('bilgi', 'uyari', 'kritik')", name="chk_alarm_seviye"),
        CheckConstraint("durum IN ('acik', 'onaylandi', 'cozuldu')", name="chk_alarm_durum"),
        Index("idx_alarm_durum_zaman", "durum", "tetiklenme_zamani"),
        Index("idx_alarm_sensor", "sensor_id", "tetiklenme_zamani"),
    )

    alarm_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor.sensor_id", ondelete="CASCADE"), nullable=False)
    kural_id: Mapped[int | None] = mapped_column(ForeignKey("esik_kurali.kural_id", ondelete="SET NULL"))
    olcum_id: Mapped[int | None] = mapped_column(ForeignKey("olcum.olcum_id", ondelete="SET NULL"))
    seviye: Mapped[str] = mapped_column(String(20), nullable=False)
    mesaj: Mapped[str] = mapped_column(Text, nullable=False)
    tetiklenen_deger: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    durum: Mapped[str] = mapped_column(String(20), nullable=False, default="acik")
    tetiklenme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    onaylayan_id: Mapped[int | None] = mapped_column(ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))
    onay_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    onay_notu: Mapped[str | None] = mapped_column(Text)

    sensor: Mapped["Sensor"] = relationship(back_populates="alarmlar")


class KarantinaKaydi(Base):
    __tablename__ = "karantina_kaydi"
    __table_args__ = (
        CheckConstraint("durum IN ('bekliyor', 'yeniden_islendi', 'yoksayildi')", name="chk_karantina_durum"),
        Index("idx_karantina_durum", "durum", "olusturulma_zamani"),
    )

    karantina_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    mesaj_kimligi: Mapped[str | None] = mapped_column(String(64), unique=True)
    ham_veri: Mapped[str] = mapped_column(Text, nullable=False)
    hata_nedeni: Mapped[str] = mapped_column(Text, nullable=False)
    kaynak_kuyruk: Mapped[str] = mapped_column(String(60), nullable=False, default="karantina")
    durum: Mapped[str] = mapped_column(String(20), nullable=False, default="bekliyor")
    olusturulma_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    islem_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    isleyen_id: Mapped[int | None] = mapped_column(ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))


class GidenMesaj(Base):
    """İş verisiyle aynı transaction'da saklanan, RabbitMQ'ya gönderilecek olay (outbox)."""

    __tablename__ = "giden_mesaj"
    __table_args__ = (Index("idx_giden_mesaj_bekleyen", "yayin_zamani", "olusturulma_zamani"),)

    mesaj_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    routing_key: Mapped[str] = mapped_column(String(100), nullable=False)
    govde: Mapped[str] = mapped_column(Text, nullable=False)
    olusturulma_zamani: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    yayin_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
