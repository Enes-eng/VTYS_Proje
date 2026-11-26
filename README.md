# Sensör Ağı İzleme ve Yönetim Sistemi (YMH303)

Ankara Üniversitesi Yazılım Mühendisliği **YMH303 Veri Tabanı Yönetim Sistemleri** dönem projesi kapsamında geliştirilen **Veritabanı + RabbitMQ + FastAPI + React** tabanlı sensör izleme ve yönetim uygulaması.

## Mimari ve Klasör Yapısı

- `db/01_schema.sql` — PostgreSQL 3NF ilişkisel şema (`rol`, `kullanici`, `konum`, `cihaz`, `sensor`, `kalibrasyon`, `olcum`, `esik_kurali`, `alarm`, `karantina_kaydi`), kısıtlar ve indeksler.
- `db/02_seed.sql` — Roller, örnek kullanıcılar, `ARD01` cihazı, `HC-SR04`, `DHT11` (sıcaklık + nem), `LDR` sensör kanalları ve varsayılan eşik kuralları.
- `db/SCHEMA_SOZLESMESI.md` — Donanım/tüketici/sorgu ekipleri için ortak tablo ve RabbitMQ JSON sözleşmesi.
- `docker-compose.yml` — PostgreSQL 16 + RabbitMQ (Management UI dahil) servisleri.
- `backend/` — FastAPI REST API + RabbitMQ `canli_panel` tüketicisi + WebSocket (`/ws/live`).
- `frontend/` — React + TypeScript + Vite kullanıcı arayüzü.

## Kurulum ve Çalıştırma

### 1. Veritabanı ve RabbitMQ (Docker Compose)
```bash
docker compose up -d
```
PostgreSQL `5432`, RabbitMQ `5672` ve yönetim paneli `15672` portlarında açılır; `db/01_schema.sql` ve `db/02_seed.sql` otomatik çalışır.

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# .env dosyasını kök dizinde .env.example'dan kopyalayın
uvicorn app.main:app --reload --port 8000
```

> **Hızlı yerel demo (PostgreSQL olmadan SQLite ile test etmek için):**
> `DATABASE_URL=sqlite:///./local_demo.db` ve `RABBITMQ_ENABLED=false` ayarlayıp `python -m app.seed_db` çalıştırabilirsiniz.

### 3. Frontend (React)
```bash
cd frontend
npm install
npm run dev
```
Tarayıcıdan `http://localhost:5173` adresine gidin.

## Testleri Çalıştırma
```bash
cd backend
.\.venv\Scripts\pytest -v
```
```bash
cd frontend
npm run build
```
