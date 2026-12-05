# Sensör Ağı İzleme ve Yönetim Sistemi (YMH303)

Ankara Üniversitesi Yazılım Mühendisliği **YMH303 Veri Tabanı Yönetim Sistemleri** dönem projesi.
Arduino'ya bağlı sensörlerden (HC-SR04 mesafe, DHT11 sıcaklık/nem, LDR ışık) gelen ölçümleri toplayan,
doğrulayan, saklayan ve izleyen sistem. Puanın ağırlığı donanımda değil **veri katmanındadır**:
ilişkisel şema, kısıtlar, mesaj kuyruğu güvenilirliği, sorgular ve testler.

```
Arduino → seri port → publisher → RabbitMQ (sensor.#) → veritabanı yazıcı
                                                           ↓
                                                   PostgreSQL + outbox
                                                           ↓
                                                RabbitMQ (islenmis.#)
                                                  ├→ alarm kontrol
                                                  └→ canlı panel → WebSocket → React

Bozuk veri → karantina kuyruğu → karantina kaydedici → PostgreSQL
```

## İçindekiler
1. [Gereksinimler](#1-gereksinimler)
2. [Hızlı başlangıç](#2-hızlı-başlangıç)
3. [Klasör yapısı](#3-klasör-yapısı)
4. [Testler](#4-testler)
5. [Sunum öncesi kontrol listesi](#5-sunum-öncesi-kontrol-listesi)
6. [Sorun giderme](#6-sorun-giderme)

## 1. Gereksinimler

| Araç | Sürüm | Ne için |
|---|---|---|
| Docker Desktop (Compose v2) | güncel | PostgreSQL 16 + RabbitMQ 3.13 |
| Python | 3.11+ | FastAPI backend ve testler |
| Node.js | 20+ | React arayüzü |
| Arduino IDE + `DHT sensor library` (Adafruit) | — | yalnızca gerçek donanım için |

Gerçek Arduino yoksa sistem simülatörle de gösterilebilir (donanım ekibinin simülatör betiği).

## 2. Hızlı başlangıç

Aşağıdaki komutlar proje kök dizininde verilir (PowerShell veya bash).

### Windows'ta sunum demosunu tek tıkla başlatma
Proje kökündeki `BASLAT_DEMO.bat` dosyasını çalıştırın. Docker Desktop kapalıysa otomatik başlatır; `docker compose --profile workers up -d --build` ile PostgreSQL, RabbitMQ ve arka plan tüketicilerini (`workers`) ayağa kaldırır, veritabanı migrasyonunu çalıştırır ve bağlantılarını kontrol ederek API/Vite sunucularını açar. İlk kurulumda frontend paketleri eksikse önce `frontend` klasöründe `npm install` çalıştırın.

### 2.1 Veritabanı + RabbitMQ (tek komut)
```bash
docker compose up -d
docker compose ps          # iki servis de "healthy" olana kadar bekleyin
```
* PostgreSQL `localhost:5432` (kullanıcı `sensor_user`, parola `sensor_pass`, veritabanı `sensor_db`).
  İlk açılışta `db/01_schema.sql` ve `db/02_seed.sql` **otomatik** yüklenir.
* RabbitMQ `localhost:5672`, yönetim paneli <http://localhost:15672> (`guest` / `guest`).
* Veriler `pg_data` ve `rabbit_data` volume'larında saklanır; `docker compose down` veriyi silmez.

Kontrol:
```bash
docker compose exec postgres psql -U sensor_user -d sensor_db -c "SELECT sensor_kodu, birim FROM sensor;"
```
Beklenen: `SONAR01`, `DHT11_TEMP`, `DHT11_HUM`, `LDR01` (4 satır).

### 2.2 Tüketiciler (Görev 2)

```bash
docker compose --profile workers up -d --build
docker compose logs -f workers
```

Veritabanı yazıcı, alarm kontrolü, karantina kaydedici ve outbox yayıncısı başlar.
Mevcut PostgreSQL şeması veri silmeden yükseltilir. Elle çalıştırmak için backend ortamında
`python -m app.migrate` ardından `python -m app.workers` kullanılır.
ER diyagramı: [Veritabanı ilişkileri](db/ER_DIYAGRAMI.md).
Eski `.env` dosyasında canlı panel bağı `RABBITMQ_ROUTING_KEY=islenmis.#` olmalıdır.

### 2.3 Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
* API belgeleri: <http://localhost:8000/docs>, sağlık: <http://localhost:8000/api/health>
* Varsayılan ayarlar `docker-compose.yml` ile uyumludur; değiştirmek isterseniz kökteki `.env.example`
  dosyasını `backend/.env` olarak kopyalayıp düzenleyin (compose'un `POSTGRES_*` değişkenleri için
  kök dizindeki `.env` kullanılır).

> **PostgreSQL/Docker olmadan hızlı demo:** `DATABASE_URL=sqlite:///./local_demo.db` ve
> `RABBITMQ_ENABLED=false` ayarlayıp `python -m app.seed_db` çalıştırın. Canlı akış yalnızca
> `POST /api/measurements/ingest` ile beslenir.

### 2.4 Frontend (React)
```bash
cd frontend
npm install
npm run dev
```
Tarayıcıdan <http://localhost:5173> adresine gidin. Arayüz sağ üstten kullanıcı rolü seçtirir
(`admin`, `operator`, `izleyici`); yazma işlemleri bu role göre yetkilendirilir.

### 2.5 Verinin sisteme girmesi
**Arduino / simülatör → RabbitMQ → yazıcı → PostgreSQL → alarm ve canlı panel.**
Önce bölüm 2.2'deki `workers` servisini başlatın; ham ölçümleri kalıcı olarak kaydeden tüketici budur.
Canlı panel yalnızca kaydedilmiş ölçüm ve alarm olaylarını `islenmis.#` üzerinden alır.
Publisher ayrıntıları: [`publisher/README.md`](publisher/README.md).
```powershell
cd publisher
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python publisher.py seri --port COM3          # Gerçek Arduino (Serial Monitor kapalı olmalı)
python publisher.py sim                       # Arduino yoksa simülatör
python publisher.py sim --senaryo kopma       # donmus | kopma | ani_sicrama
python publisher.py dosya ..\ornek_veri\hatali_veri_testi.txt
```

Biçimi bozuk satırlar publisher tarafından, aralık dışı/tanımsız sensör gibi iş kuralı hataları
ise yazıcı tarafından karantinaya yönlendirilir. `karantina` kuyruğunu destek tüketicisi DB'ye kaydeder.
Veri el ile de verilebilir:
```bash
curl -X POST http://localhost:8000/api/measurements/ingest-raw \
  -H "X-User-Id: 1" -H "Content-Type: application/json" \
  -d '{"ham_satir": "ARD01,SONAR01,1,1000,24.6,OK"}'
```
Satır biçimi: `CİHAZ,SENSÖR,SIRA_NO,ZAMAN_MS,DEĞER,OK|TIMEOUT` (Arduino çıktısı, 115200 baud).
Bozuk satır `422` döner ve karantina tablosuna düşer.

## 3. Klasör yapısı

| Yol | İçerik |
|---|---|
| `db/01_schema.sql`, `db/02_seed.sql` | 3NF şema, kısıtlar, indeksler; roller, `ARD01` cihazı, 4 sensör kanalı, eşik kuralları |
| `db/SCHEMA_SOZLESMESI.md` | Ekipler arası tablo ve mesaj (JSON) sözleşmesi |
| `docker-compose.yml` | PostgreSQL + RabbitMQ |
| `backend/app/` | FastAPI uygulaması, canlı panel tüketicisi, WebSocket (`/ws/live`) |
| `backend/app/workers.py`, `messaging.py` | Kalıcı kuyruklar, yazıcı/alarm/karantina tüketicileri ve transactional outbox |
| `db/ER_DIYAGRAMI.md` | Veritabanı ilişkilerinin ER diyagramı |
| `backend/tests/` | Testler (bkz. bölüm 4) |
| `frontend/` | React + TypeScript + Vite arayüz |
| `arduino/` | Arduino kodu (sonar + DHT11 + LDR); bağlantılar `docs/donanim/donanim.md` |
| `publisher/` | Seri port / simülatör / log dosyası → RabbitMQ publisher (Görev 1) |
| `ornek_veri/` | Gerçek Arduino logları ve hatalı veri test dosyası |
| `docs/donanim/` | Bağlantı şeması, sensör fotoğrafları, karşılaşılan donanım sorunları |

## 4. Testler

| Dosya | Ne doğrular | Docker gerekir mi? |
|---|---|---|
| `tests/test_api.py` | Tohum veri, ingest, alarm, roller, kalibrasyon, karantina, WebSocket | Hayır (geçici SQLite) |
| `tests/test_workers.py` | Oturum ayrımı, tekrar teslim, alarm tekilliği, commit/ACK ve outbox hata senaryoları | Hayır |
| `tests/test_pipeline_integration.py` | Gerçek RabbitMQ → yazıcı → PostgreSQL → alarm → canlı panel ve karantina akışı | **PostgreSQL + RabbitMQ** |
| `tests/test_veri_kalitesi.py` | 9 geçerli + 3 TIMEOUT + 23 geçersiz ölçüm örneği, sınır değerleri, NaN/∞, boş sonuç ↔ erişim hatası, mükerrer teslim | Hayır |
| `tests/test_db_kisitlari.py` | `tests/sql/kisit_kontrolleri.sql` içindeki 29 şema kısıtı vakası + 16 işçili eşzamanlı yazma ve alarm onayı | **PostgreSQL** (yoksa atlanır) |
| `tests/test_yeniden_baslatma.py` | RabbitMQ yeniden başlatma/yeniden yaratma sonrası mesaj kaybı, ack edilmemiş mesajın yeniden teslimi, dead-letter | **RabbitMQ** (yoksa atlanır; yeniden başlatma testi `docker` ister) |

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -m "not integration" -v     # Docker'sız: hızlı set
python -m pytest -v                          # docker compose up -d açıkken: tamamı
python -m pytest -rs                         # atlanan testlerin nedenini göster
cd ..\frontend; npm run build                # arayüz derleme/tip denetimi
```

Şema kısıtlarını psql ile de (sunumda canlı göstermek için) çalıştırabilirsiniz; script hiçbir kalıntı bırakmaz:
```bash
# bash / macOS / Linux
docker compose exec -T postgres psql -U sensor_user -d sensor_db < backend/tests/sql/kisit_kontrolleri.sql
```
```powershell
# PowerShell ("<" yönlendirmesi yoktur)
Get-Content backend\tests\sql\kisit_kontrolleri.sql -Raw | docker compose exec -T postgres psql -U sensor_user -d sensor_db
```
Son tablo `GECTI/KALDI` sütunu ile bitiş özetini verir. Görev 2 şeması `NaN`
değerini de DB kısıtıyla reddeder; eski veritabanı için önce `python -m app.migrate` çalıştırılmalıdır.

## 5. Sunum öncesi kontrol listesi
- [ ] `docker compose ps` → postgres ve rabbitmq **healthy**
- [ ] <http://localhost:8000/api/health> → `database_connected: true`
- [ ] Arayüzde **Canlı İzleme**: başlangıçta "İlk ölçüm bekleniyor"; veri gelince mesafe, sıcaklık, nem kartları sayfa yenilemeden güncellenir
- [ ] Kitabı sonara yaklaştırın → mesafe kartı düşer, sıcaklık/nem kartları güncellenmeye devam eder
- [ ] Sonarın önünü açık bırakın (yankı yok) → kartta **"Yankı alınamadı"**; eski değer güncelmiş gibi kalmaz
- [ ] **Ölçüm Geçmişi** → sensör `HC-SR04` + son birkaç dakikayı kapsayan başlangıç/bitiş zamanı → az önceki hareket tabloda saatiyle görünür; TIMEOUT satırında değer `—`; aralıkta kayıt yoksa "Bu aralıkta ölçüm yok"
- [ ] Veri akışı durunca "Son kayıt N saniye önce" görünür
- [ ] `docker compose restart rabbitmq` sonrası sistem toparlanır, kayıp mesaj yok (bölüm 4'teki test aynısını otomatik yapar)
- [ ] `python -m pytest -v` temiz

## 6. Sorun giderme

| Belirti | Neden / çözüm |
|---|---|
| `port is already allocated` (5432/5672/15672) | Makinede yerel PostgreSQL/RabbitMQ çalışıyor; durdurun veya `docker-compose.yml` içindeki port eşlemesini değiştirin. |
| Şema/tohum veri değişti ama tablolara yansımadı | `docker-entrypoint-initdb.d` betikleri yalnızca **boş** volume'da çalışır: `docker compose down -v && docker compose up -d` (tüm veriyi siler). |
| API `Veritabanına erişilemiyor` (503) | Postgres hazır değil: `docker compose ps`, `docker compose logs postgres`. `DATABASE_URL` doğru mu? |
| Arayüz kenar çubuğunda RabbitMQ "Bekleniyor" | RabbitMQ henüz `healthy` değil ya da `RABBITMQ_URL` yanlış. Backend 5 sn'de bir yeniden dener, yeniden başlatmaya gerek yoktur. |
| `pytest` bulunamıyor | `python -m pytest` kullanın ve sanal ortamın etkin olduğundan emin olun. |
| `Activate.ps1` çalışmıyor | PowerShell: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| DB/RabbitMQ testleri "skipped" | Docker servisleri kapalı; `docker compose up -d` sonrası tekrar çalıştırın (`-rs` nedeni gösterir). |
| Seri porttan veri gelmiyor | Arduino Serial Monitor açıkken port meşgul olur; kapatın. Port adı `COMx` (Windows) / `/dev/ttyACM0` (Linux) olmalı, baud **115200**. |
| DHT11 hep hata veriyor | Veri bacağı ile 5V arasında 10 kΩ pull-up olmalı; `DHT sensor library` (Adafruit) + `Adafruit Unified Sensor` yüklü olmalı. |
