export interface Kullanici {
  kullanici_id: number;
  kullanici_adi: string;
  ad_soyad: string;
  eposta: string;
  rol_adi: "admin" | "operator" | "izleyici" | string;
  aktif: boolean;
}

export interface Konum {
  konum_id: number;
  konum_adi: string;
  bina: string | null;
  kat: string | null;
  aciklama: string | null;
  olusturulma_zamani: string;
}

export interface Cihaz {
  cihaz_id: number;
  konum_id: number | null;
  konum_adi: string | null;
  cihaz_kodu: string;
  cihaz_adi: string;
  model: string;
  seri_port: string | null;
  durum: "aktif" | "pasif" | "bakim";
  son_gorulme: string | null;
  olusturulma_zamani: string;
}

export interface Sensor {
  sensor_id: number;
  cihaz_id: number;
  cihaz_kodu: string | null;
  sensor_kodu: string;
  sensor_adi: string;
  sensor_tipi: "mesafe" | "sicaklik" | "nem" | "isik";
  olcum_buyuklugu: string;
  birim: string;
  pin_bilgisi: string | null;
  min_gecerli_deger: number | null;
  max_gecerli_deger: number | null;
  aktif: boolean;
  olusturulma_zamani: string;
}

export interface Kalibrasyon {
  kalibrasyon_id: number;
  sensor_id: number;
  sensor_adi: string | null;
  kullanici_id: number | null;
  carpan: number;
  ofset: number;
  aktif: boolean;
  notlar: string | null;
  uygulama_zamani: string;
}

export interface Olcum {
  olcum_id: number;
  sensor_id: number;
  cihaz_kodu: string;
  sensor_kodu: string;
  sensor_adi: string;
  olcum_buyuklugu: string;
  birim: string;
  oturum_id: string;
  sira_no: number;
  ham_deger: number | null;
  deger: number | null;
  durum: "OK" | "TIMEOUT" | "HATALI";
  durum_metni: string;
  cihaz_zamani_ms: number | null;
  olcum_zamani: string;
}

export interface OlcumListResponse {
  toplam: number;
  kayitlar: Olcum[];
}

export interface OlcumOzet {
  sensor_id: number;
  sensor_adi: string;
  birim: string;
  toplam_deneme: number;
  basarili_sayisi: number;
  basarisiz_sayisi: number;
  ortalama: number | null;
  minimum: number | null;
  maksimum: number | null;
}

export interface EsikKurali {
  kural_id: number;
  sensor_id: number;
  sensor_adi: string | null;
  birim: string | null;
  kural_adi: string;
  kosul_operatoru: ">" | ">=" | "<" | "<=" | "disinda";
  esik_min: number | null;
  esik_max: number | null;
  seviye: "bilgi" | "uyari" | "kritik";
  aktif: boolean;
  olusturulma_zamani: string;
}

export interface Alarm {
  alarm_id: number;
  sensor_id: number;
  sensor_adi: string;
  cihaz_kodu: string;
  birim: string;
  kural_id: number | null;
  olcum_id: number | null;
  seviye: "bilgi" | "uyari" | "kritik";
  mesaj: string;
  tetiklenen_deger: number | null;
  durum: "acik" | "onaylandi" | "cozuldu";
  tetiklenme_zamani: string;
  onaylayan_id: number | null;
  onaylayan_adi: string | null;
  onay_zamani: string | null;
  onay_notu: string | null;
}

export interface KarantinaKaydi {
  karantina_id: number;
  ham_veri: string;
  hata_nedeni: string;
  kaynak_kuyruk: string;
  durum: "bekliyor" | "yeniden_islendi" | "yoksayildi";
  olusturulma_zamani: string;
  islem_zamani: string | null;
  isleyen_id: number | null;
}

export interface LiveReading {
  key: string;
  sensor_id: number | null;
  cihaz_kodu: string;
  sensor_kodu: string;
  sensor_adi: string;
  olcum_buyuklugu: string;
  birim: string;
  sira_no: number | null;
  deger: number | null;
  durum: "OK" | "TIMEOUT" | "HATALI";
  durum_metni: string;
  olcum_zamani: string;
  ulasma_zamani: string;
}

export interface HealthStatus {
  status: string;
  database_connected: boolean;
  database_error: string | null;
  rabbitmq_connected: boolean;
  rabbitmq_error: string | null;
  last_live_message_at: string | null;
}

export interface ReportsOverview {
  acik_alarm_sayisi: number;
  bekleyen_karantina_sayisi: number;
  sensor_guvenilirligi: Array<{
    sensor_id: number;
    cihaz_kodu: string;
    sensor_kodu: string;
    sensor_adi: string;
    birim: string;
    toplam: number;
    basarili: number;
    timeout_sayisi: number;
    basari_orani_yuzde: number | null;
    ortalama: number | null;
  }>;
  konum_alarm_ozeti: Array<{
    konum_adi: string;
    toplam_alarm: number;
    acik_alarm: number;
    kritik_alarm: number;
  }>;
}
