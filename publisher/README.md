# Görev 1 – Publisher ve simülatör

Arduino'nun seri porttan gönderdiği satırları okur, `db/SCHEMA_SOZLESMESI.md`'deki JSON'a çevirir ve
RabbitMQ'ya yayınlar. Arduino yokken aynı formatta veri üreten bir simülatör de içerir.

## Kurulum

```powershell
cd publisher
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Proje kökünde `docker compose --profile workers up -d --build` çalıştırın. Bu komut
PostgreSQL, RabbitMQ ve veritabanı/alarm/karantina tüketicilerini açar. Ham ölçümler
`veritabani_yazici` kuyruğuna gider; canlı panel kayıttan sonraki `islenmis.#` olaylarını tüketir.
Yalnızca FastAPI'yi açmak ölçümleri veritabanına kaydetmez; workers da çalışmalıdır.

## Çalıştırma

```powershell
python publisher.py seri --port COM3                     # Gerçek Arduino (Serial Monitor kapalı olmalı)
python publisher.py sim                                  # Simülatör, gerçek zamanlı
python publisher.py sim --hiz 20                         # 20 kat hızlı (yük testi)
python publisher.py sim --senaryo donmus                 # Senaryolu simülasyon (aşağıya bakın)
python publisher.py dosya ..\ornek_veri\arduino_log_3_hepsi_calisiyor.txt   # Kayıtlı gerçek logu oynat
```

COM portu Arduino IDE'de *Tools → Port* menüsünde görünür. Bağlantı ayarları backend ile aynı ortam
değişkenlerinden okunur: `RABBITMQ_URL` (varsayılan `amqp://guest:guest@localhost:5672/`),
`RABBITMQ_EXCHANGE` (varsayılan `sensor.topic`). Publisher `.env` dosyasını kendisi yüklemez;
özel bağlantı kullanıyorsanız bu değişkenleri süreç ortamında tanımlayın.

## Mesajlar

| Satır | Routing key | Gövde |
|---|---|---|
| Geçerli ölçüm (`OK` / `TIMEOUT` / `HATALI`) | `sensor.<cihaz>.<sensor>` (ör. `sensor.ARD01.DHT11_HUM`) | Sözleşmedeki ölçüm JSON'u + `oturum_id` |
| Biçimi bozuk satır | `karantina.ham` → `karantina` kuyruğu | `ham_veri`, `hata_nedeni`, `olcum_zamani`, `oturum_id` |

Örnek ölçüm mesajı:
```json
{"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 1042, "cihaz_zamani_ms": 58420,
 "deger": 24.6, "durum": "OK", "olcum_zamani": "2026-11-30T12:02:15.123+00:00",
 "oturum_id": "5ae8d818-da03-5ba2-92d1-e5a07a74befc"}
```

- **Biçim kontrolü** publisher'da yapılır ve `backend/app/services.py::parse_csv_line_to_ingest` ile aynı
  kuralları uygular (6 alan, tam sayı sıra/zaman, geçerli durum, `OK` ise sonlu sayı). Geçerli aralık,
  tanımlı sensör gibi **iş kuralları** veritabanı tarafındadır; publisher bunları kontrol etmez.
- **`olcum_zamani`**: Arduino'nun saati olmadığı için satırı okuyan bilgisayar UTC olarak ekler.
- **`oturum_id`** (sözleşmeye ek alan): Arduino her açılışta `sira_no`'yu 1'den başlatır ve Uno, seri port
  her açıldığında kendini yeniden başlatır. Publisher `# BASLANGIC` satırını görünce yeni bir oturum kimliği
  üretir. Birleşmiş şema `UNIQUE (sensor_id, oturum_id, sira_no)` kullanır: aynı oturumdaki tekrar
  ikinci kayıt üretmez, yeni oturumdaki aynı sıra numarası kabul edilir. Eski DB için backend ortamında
  `python -m app.migrate` çalıştırılmalıdır.

## Güvenilirlik

- **Yayın onayı (publisher confirms):** Mesaj, RabbitMQ "aldım" demeden gönderilmiş sayılmaz.
- **Kalıcı mesaj:** `delivery_mode=2`; durable kuyruklarla birlikte broker yeniden başlasa da korunur.
- **Tampon:** RabbitMQ'ya ulaşılamazsa satırlar bellekte (en fazla 50.000) bekler, bağlantı gelince gönderilir.
  Onaydan hemen sonra bağlantı koparsa aynı mesaj ikinci kez gidebilir (en-az-bir-kez); mükerreri veritabanı
  ayıklar.
- **`mandatory=True`:** Hiçbir kuyruğa bağlanmamış bir routing key'e gönderilen mesaj sessizce silinmez;
  publisher uyarı verir ve mesajı tamponda tutar.
- **Sınırlılık:** Tampon bellektedir; publisher'ın kendisi çökerse tampondaki mesajlar kaybolur.

## Simülatör senaryoları

Simülatör her zaman arada `TIMEOUT` (%3), aralık dışı sonar değeri 812 cm (%1), DHT11 `HATALI` (%5) ve bozuk
satır (%0,5) üretir. Senaryolar sunumda veri kalitesi kurallarını tetiklemek içindir:

| Senaryo | Davranış | Ne gösterir |
|---|---|---|
| `donmus` | 20. saniyeden sonra LDR hep aynı değeri `OK` olarak gönderir | Geçerli görünen ama bozuk veri; "değer N dakika değişmedi" kuralı |
| `kopma` | 20–30. saniyeler arası sonar sürekli `TIMEOUT` | Sensör kesintisi, ardışık eksik veri |
| `ani_sicrama` | 30. saniyede nem %65'e fırlar, 2 saniyede bir 3 puan düşer, 40'ın altına inince normale döner. Sensör `HATALI` verse de nem arka planda düşmeye devam eder | Ani değişim, eşik alarmı (`DHT11_HUM > %75` için değeri yükseltin) |

## Örnek veri (`ornek_veri/`)

| Dosya | İçerik |
|---|---|
| `arduino_log_0_ilk_test.txt` | İlk deneme: sonar TIMEOUT, LDR takılı değil (hep 0), nem üflemeyle %34 → %61 |
| `arduino_log_1.txt` | Sonar çalışıyor, DHT11 arada HATALI, LDR takılı değil |
| `arduino_log_2_dht_cikarilmis.txt` | DHT11 çıkarılmış: sürekli HATALI |
| `arduino_log_3_hepsi_calisiyor.txt` | Üç sensör de düzgün |
| `hatali_veri_testi.txt` | 5 biçim hatasını publisher, 3 iş kuralı hatasını yazıcı karantinaya gönderir; 3 ölçüm saklanır ve 1 tekrar ayıklanır |

Loglar gerçek Arduino çıktısıdır; ilk kod sürümünde alınan 7 alanlı satırlar sözleşmedeki 6 alanlı biçime
dönüştürülmüştür (`DHT01,sicaklik` → `DHT11_TEMP`, `DHT01,nem` → `DHT11_HUM`, `HATA` → `HATALI`).
Dosya modunda oturum kimliği dosya yolundan türetilir: aynı dosyayı iki kez oynatmak mükerrer kayıt testidir.

## Doğrulama

Publisher'ın biçim kuralları, örnek loglardaki ve dört simülatör modundaki 12.721 satır üzerinde
`parse_csv_line_to_ingest` ile karşılaştırılmış; kabul/ret kararları ve ayrıştırılan değerler birebir aynı
çıkmıştır. Uçtan uca denemede simülatör verisi RabbitMQ → backend `canli_panel` → `/ws/live` yoluyla
arayüze ulaşmış, `hatali_veri_testi.txt`'deki 5 bozuk satır sebebiyle birlikte `karantina` kuyruğuna düşmüştür.

## Karantina kuyruk sözleşmesi

Publisher ve backend aynı `karantina` kuyruğunu `durable=True`, ek arguments olmadan tanımlar.
Exchange `sensor.topic`, binding `karantina.#` olur. Bu kuyruğa TTL, dead-letter veya farklı kuyruk
türü eklemeyin; aynı adın farklı ayarlarla tanımlanması RabbitMQ kanalını kapatır.
Backend'in `RABBITMQ_QUARANTINE_QUEUE` ayarı bu publisher ile `karantina` olarak kalmalıdır.
Dead-letter ayarları ham yazıcı/alarm kuyruklarında bulunur. `ham_veri` ve `hata_nedeni` DB'ye kaydedilir.
