# Veritabanı ve RabbitMQ Ekip Sözleşmesi

Bu belge, **Görev 1 (Arduino/Publisher)**, **Görev 2 (Veritabanı/RabbitMQ/Tüketiciler)**, **Görev 3 (FastAPI/React)** ve **Görev 4 (İş Sorguları/İndeks Testleri)** arasında ortak teknik sözleşmedir.

## 1. Tablolar (`db/01_schema.sql`)

| Tablo | Açıklama | Temel Kısıtlar |
|---|---|---|
| `rol` | Kullanıcı rolleri (`admin`, `operator`, `izleyici`) | `rol_adi UNIQUE` |
| `kullanici` | Sistem kullanıcıları | `rol_id -> rol`, `kullanici_adi UNIQUE`, `eposta UNIQUE` |
| `konum` | Fiziksel konumlar | `konum_adi UNIQUE` |
| `cihaz` | Arduino düğümleri (`ARD01` vb.) | `cihaz_kodu UNIQUE`, `konum_id -> konum` |
| `sensor` | Sensör kanalları (`SONAR01`, `DHT11_TEMP`, `DHT11_HUM`, `LDR01`) | `UNIQUE (cihaz_id, sensor_kodu)`, `CHECK (min <= max)` |
| `kalibrasyon` | Sensör çarpan (`carpan`) ve ofset (`ofset`) geçmişi | `carpan > 0`, `sensor_id -> sensor` |
| `olcum` | Zaman serisi ölçümleri | `UNIQUE (sensor_id, oturum_id, sira_no)`, `OK` ise `deger NOT NULL`; `TIMEOUT`/`HATALI` ise `deger IS NULL` |
| `esik_kurali` | Alarm üreten eşik kuralları | `kosul_operatoru IN ('>', '>=', '<', '<=', 'disinda')` |
| `alarm` | Tetiklenen ve onaylanan alarmlar | `durum IN ('acik', 'onaylandi', 'cozuldu')`, `onaylayan_id -> kullanici` |
| `giden_mesaj` | Transactional outbox: broker onayını bekleyen çıkış olayları | `mesaj_id PRIMARY KEY`, `yayin_zamani NULL` ise bekliyor |
| `karantina_kaydi` | Dead-letter / bozuk veri kayıtları | `durum IN ('bekliyor', 'yeniden_islendi', 'yoksayildi')` |

### Önemli Tasarım Kararları
1. **DHT11 Normalizasyonu:** DHT11 tek fiziksel parçadan sıcaklık ve nem okur. `olcum` tablosunun 1NF/3NF yapısını bozmamak ve her satırda tek bir `deger` + `birim` tutmak için `DHT11_TEMP` (`°C`) ve `DHT11_HUM` (`%`) ayrı sensör kanalları olarak modellenmiştir (`pin_bilgisi = 'D2'`).
2. **Başarısız Ölçüm (`TIMEOUT`):** Yankı alınamadığında `deger` ve `ham_deger` alanları `NULL` kaydedilir (`0` kaydedilmez). Böylece SQL `AVG(deger)` hesaplamaları bozulmaz ve arayüzde Değer=`—`, Durum=`Yankı alınamadı` gösterilir.
3. **Mükerrer Kayıt Engeli:** `UNIQUE (sensor_id, oturum_id, sira_no)` kısıtı, RabbitMQ'dan aynı mesajın tekrar işlenmesi (at-least-once delivery) durumunda çift kayıt oluşmasını DB seviyesinde engeller.

## 2. RabbitMQ Sözleşmesi (FastAPI Canlı Panel Tüketicisi)

- **Exchange:** `sensor.topic` (type: `topic`, `durable=True`)
- **Ham Veri Kuyruğu:** `veritabani_yazici` (`sensor.#`)
- **Alarm Kuyruğu:** `alarm_kontrol` (`islenmis.olcum`)
- **Canlı Panel Kuyruğu:** `canli_panel` (`islenmis.#`)
- **Karantina Kuyruğu:** `karantina` (`karantina.#`)
- Publisher ham ölçümü `sensor.<cihaz>.<sensor>` ile gönderir. Yazıcı doğrulayıp DB commit yaptıktan sonra outbox `islenmis.olcum` olayını üretir. Canlı olayda ayrıca `type`, `olcum_id`, `sensor_id`, sensör adı/birimi bulunur. Alarm olayı `islenmis.alarm` ile yayınlanır.
- **Örnek JSON Mesaj Formatı (Publisher / Veritabanı Yazıcı tarafından üretilen):**

```json
{
  "cihaz_kodu": "ARD01",
  "sensor_kodu": "SONAR01",
  "oturum_id": "5ae8d818-da03-5ba2-92d1-e5a07a74befc",
  "sira_no": 1042,
  "cihaz_zamani_ms": 58420,
  "deger": 24.6,
  "durum": "OK",
  "olcum_zamani": "2026-11-26T14:02:15+03:00"
}
```

- `TIMEOUT` örneği:
```json
{
  "cihaz_kodu": "ARD01",
  "sensor_kodu": "SONAR01",
  "oturum_id": "5ae8d818-da03-5ba2-92d1-e5a07a74befc",
  "sira_no": 1043,
  "cihaz_zamani_ms": 59420,
  "deger": null,
  "durum": "TIMEOUT",
  "olcum_zamani": "2026-11-26T14:02:16+03:00"
}
```
- FastAPI uygulaması içindeki arka plan tüketicisi `canli_panel` kuyruğunu dinler, manuel `ack` verir, son sensör durumunu günceller ve WebSocket (`/ws/live`) üzerinden React arayüzüne anlık iletir.

## 3. Görev 2 uygulama notları

Oturum alanı yoksa `manuel` kullanılır; Arduino her yeniden açıldığında farklı oturum göndermelidir.
Yazıcı ACK'i DB commit sonrasında verir. Ölçüm ve çıkış olayı `giden_mesaj` ile aynı transaction'da saklanır.
Aynı ölçüm/kural için `UNIQUE(olcum_id,kural_id)` alarm tekrarını engeller.
ER diyagramı: [Veritabanı ilişkileri](ER_DIYAGRAMI.md). Yükseltme ve çalıştırma adımları ana README içindedir.
