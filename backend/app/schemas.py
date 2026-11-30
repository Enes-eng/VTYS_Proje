from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


# --- Ortak / Kullanıcı / Rol ---
class KullaniciOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kullanici_id: int
    kullanici_adi: str
    ad_soyad: str
    eposta: str
    rol_adi: str
    aktif: bool


# --- Konum ---
class KonumCreate(BaseModel):
    konum_adi: str = Field(min_length=2, max_length=100)
    bina: str | None = Field(default=None, max_length=80)
    kat: str | None = Field(default=None, max_length=30)
    aciklama: str | None = None


class KonumUpdate(BaseModel):
    konum_adi: str | None = Field(default=None, min_length=2, max_length=100)
    bina: str | None = Field(default=None, max_length=80)
    kat: str | None = Field(default=None, max_length=30)
    aciklama: str | None = None


class KonumOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    konum_id: int
    konum_adi: str
    bina: str | None
    kat: str | None
    aciklama: str | None
    olusturulma_zamani: datetime


# --- Cihaz ---
class CihazCreate(BaseModel):
    konum_id: int | None = None
    cihaz_kodu: str = Field(min_length=2, max_length=30)
    cihaz_adi: str = Field(min_length=2, max_length=100)
    model: str = Field(default="Arduino Uno", max_length=60)
    seri_port: str | None = Field(default=None, max_length=40)
    durum: Literal["aktif", "pasif", "bakim"] = "aktif"


class CihazUpdate(BaseModel):
    konum_id: int | None = None
    cihaz_adi: str | None = Field(default=None, min_length=2, max_length=100)
    model: str | None = Field(default=None, max_length=60)
    seri_port: str | None = Field(default=None, max_length=40)
    durum: Literal["aktif", "pasif", "bakim"] | None = None


class CihazOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cihaz_id: int
    konum_id: int | None
    konum_adi: str | None = None
    cihaz_kodu: str
    cihaz_adi: str
    model: str
    seri_port: str | None
    durum: str
    son_gorulme: datetime | None
    olusturulma_zamani: datetime


# --- Sensör ---
class SensorCreate(BaseModel):
    cihaz_id: int
    sensor_kodu: str = Field(min_length=2, max_length=40)
    sensor_adi: str = Field(min_length=2, max_length=100)
    sensor_tipi: Literal["mesafe", "sicaklik", "nem", "isik"]
    olcum_buyuklugu: str = Field(min_length=2, max_length=40)
    birim: str = Field(min_length=1, max_length=20)
    pin_bilgisi: str | None = Field(default=None, max_length=40)
    min_gecerli_deger: Decimal | None = None
    max_gecerli_deger: Decimal | None = None
    aktif: bool = True

    @model_validator(mode="after")
    def validate_range(self):
        if (
            self.min_gecerli_deger is not None
            and self.max_gecerli_deger is not None
            and self.min_gecerli_deger > self.max_gecerli_deger
        ):
            raise ValueError("Minimum geçerli değer, maksimum değerden büyük olamaz.")
        return self


class SensorUpdate(BaseModel):
    sensor_adi: str | None = Field(default=None, min_length=2, max_length=100)
    olcum_buyuklugu: str | None = Field(default=None, min_length=2, max_length=40)
    birim: str | None = Field(default=None, min_length=1, max_length=20)
    pin_bilgisi: str | None = Field(default=None, max_length=40)
    min_gecerli_deger: Decimal | None = None
    max_gecerli_deger: Decimal | None = None
    aktif: bool | None = None

    @model_validator(mode="after")
    def validate_range(self):
        if (
            self.min_gecerli_deger is not None
            and self.max_gecerli_deger is not None
            and self.min_gecerli_deger > self.max_gecerli_deger
        ):
            raise ValueError("Minimum geçerli değer, maksimum değerden büyük olamaz.")
        return self


class SensorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sensor_id: int
    cihaz_id: int
    cihaz_kodu: str | None = None
    sensor_kodu: str
    sensor_adi: str
    sensor_tipi: str
    olcum_buyuklugu: str
    birim: str
    pin_bilgisi: str | None
    min_gecerli_deger: float | None
    max_gecerli_deger: float | None
    aktif: bool
    olusturulma_zamani: datetime


# --- Kalibrasyon ---
class KalibrasyonCreate(BaseModel):
    sensor_id: int
    carpan: Decimal = Field(default=Decimal("1.0"), gt=0)
    ofset: Decimal = Field(default=Decimal("0.0"))
    notlar: str | None = None


class KalibrasyonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kalibrasyon_id: int
    sensor_id: int
    sensor_adi: str | None = None
    kullanici_id: int | None
    carpan: float
    ofset: float
    aktif: bool
    notlar: str | None
    uygulama_zamani: datetime


# --- Ölçüm ---
class OlcumIngest(BaseModel):
    cihaz_kodu: str = Field(min_length=1, max_length=30)
    sensor_kodu: str = Field(min_length=1, max_length=40)
    oturum_id: str = Field(default="manuel", min_length=1, max_length=36, pattern=r"^\S+$")
    sira_no: int = Field(ge=0, le=9223372036854775807)
    # NaN / ±inf kabul edilmez: Decimal dönüşümünde InvalidOperation (HTTP 500) üretir ve
    # PostgreSQL NUMERIC 'NaN' değerini sessizce saklayabilir.
    deger: float | None = Field(default=None, allow_inf_nan=False, ge=-99999999.9999, le=99999999.9999)
    durum: Literal["OK", "TIMEOUT", "HATALI"] = "OK"
    cihaz_zamani_ms: int | None = Field(default=None, ge=0, le=9223372036854775807)
    olcum_zamani: datetime | None = None

    @model_validator(mode="after")
    def check_status_value(self):
        if self.durum == "OK" and self.deger is None:
            raise ValueError("OK durumundaki ölçümde değer boş olamaz.")
        if self.durum in ("TIMEOUT", "HATALI") and self.deger is not None:
            self.deger = None
        return self


class OlcumOut(BaseModel):
    olcum_id: int
    sensor_id: int
    cihaz_kodu: str
    sensor_kodu: str
    sensor_adi: str
    olcum_buyuklugu: str
    birim: str
    oturum_id: str
    sira_no: int
    ham_deger: float | None
    deger: float | None
    durum: str
    durum_metni: str
    cihaz_zamani_ms: int | None
    olcum_zamani: datetime


class OlcumEvent(OlcumIngest):
    type: Literal["reading"]
    olcum_id: int = Field(gt=0)
    sensor_id: int = Field(gt=0)
    sensor_adi: str
    olcum_buyuklugu: str
    birim: str


class AlarmEvent(BaseModel):
    type: Literal["alarm"]
    alarm_id: int = Field(gt=0)
    sensor_id: int = Field(gt=0)
    sensor_adi: str
    cihaz_kodu: str
    seviye: Literal["bilgi", "uyari", "kritik"]
    mesaj: str
    durum: Literal["acik", "onaylandi", "cozuldu"]
    tetiklenme_zamani: datetime


class OlcumListResponse(BaseModel):
    toplam: int
    kayitlar: list[OlcumOut]


class OlcumOzetOut(BaseModel):
    sensor_id: int
    sensor_adi: str
    birim: str
    toplam_deneme: int
    basarili_sayisi: int
    basarisiz_sayisi: int
    ortalama: float | None
    minimum: float | None
    maksimum: float | None


# --- Eşik Kuralı ---
class EsikKuraliCreate(BaseModel):
    sensor_id: int
    kural_adi: str = Field(min_length=2, max_length=100)
    kosul_operatoru: Literal[">", ">=", "<", "<=", "disinda"]
    esik_min: Decimal | None = None
    esik_max: Decimal | None = None
    seviye: Literal["bilgi", "uyari", "kritik"] = "uyari"
    aktif: bool = True

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.kosul_operatoru in (">", ">=") and self.esik_max is None and self.esik_min is None:
            raise ValueError("Karşılaştırma için eşik değeri girilmelidir.")
        if self.kosul_operatoru == "disinda" and (self.esik_min is None or self.esik_max is None):
            raise ValueError("'disinda' operatörü için hem alt hem üst eşik girilmelidir.")
        if self.esik_min is not None and self.esik_max is not None and self.esik_min > self.esik_max:
            raise ValueError("Alt eşik değeri üst eşik değerinden büyük olamaz.")
        if self.esik_min is None and self.esik_max is None:
            raise ValueError("En az bir eşik değeri (alt veya üst) girilmelidir.")
        return self


class EsikKuraliUpdate(BaseModel):
    kural_adi: str | None = Field(default=None, min_length=2, max_length=100)
    kosul_operatoru: Literal[">", ">=", "<", "<=", "disinda"] | None = None
    esik_min: Decimal | None = None
    esik_max: Decimal | None = None
    seviye: Literal["bilgi", "uyari", "kritik"] | None = None
    aktif: bool | None = None


class EsikKuraliOut(BaseModel):
    kural_id: int
    sensor_id: int
    sensor_adi: str | None = None
    birim: str | None = None
    kural_adi: str
    kosul_operatoru: str
    esik_min: float | None
    esik_max: float | None
    seviye: str
    aktif: bool
    olusturulma_zamani: datetime


# --- Alarm ---
class AlarmOut(BaseModel):
    alarm_id: int
    sensor_id: int
    sensor_adi: str
    cihaz_kodu: str
    birim: str
    kural_id: int | None
    olcum_id: int | None
    seviye: str
    mesaj: str
    tetiklenen_deger: float | None
    durum: str
    tetiklenme_zamani: datetime
    onaylayan_id: int | None
    onaylayan_adi: str | None = None
    onay_zamani: datetime | None
    onay_notu: str | None


class AlarmOnayRequest(BaseModel):
    onay_notu: str | None = Field(default=None, max_length=500)


# --- Karantina ---
class KarantinaCreate(BaseModel):
    ham_veri: str = Field(min_length=1)
    hata_nedeni: str = Field(min_length=1)
    kaynak_kuyruk: str = Field(default="karantina", max_length=60)


class KarantinaReprocessRequest(BaseModel):
    duzeltilmis_veri: str | None = None


class KarantinaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    karantina_id: int
    ham_veri: str
    hata_nedeni: str
    kaynak_kuyruk: str
    durum: str
    olusturulma_zamani: datetime
    islem_zamani: datetime | None
    isleyen_id: int | None
