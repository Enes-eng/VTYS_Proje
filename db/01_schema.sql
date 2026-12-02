-- YMH303 Veri Tabanı Yönetim Sistemleri - Sensör Ağı İzleme ve Yönetim Sistemi
-- PostgreSQL Veritabanı Şeması (3NF)
-- Ekip Sözleşmesi: Tüm backend, tüketici (consumer) ve raporlama sorguları bu şemayı kullanır.

CREATE TABLE IF NOT EXISTS rol (
    rol_id      SERIAL PRIMARY KEY,
    rol_adi     VARCHAR(30) NOT NULL UNIQUE CHECK (rol_adi IN ('admin', 'operator', 'izleyici')),
    aciklama    TEXT
);

CREATE TABLE IF NOT EXISTS kullanici (
    kullanici_id       SERIAL PRIMARY KEY,
    rol_id             INTEGER NOT NULL REFERENCES rol(rol_id) ON DELETE RESTRICT,
    kullanici_adi      VARCHAR(50) NOT NULL UNIQUE,
    ad_soyad           VARCHAR(100) NOT NULL,
    eposta             VARCHAR(120) NOT NULL UNIQUE,
    sifre_hash         VARCHAR(255) NOT NULL,
    aktif              BOOLEAN NOT NULL DEFAULT TRUE,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS konum (
    konum_id           SERIAL PRIMARY KEY,
    konum_adi          VARCHAR(100) NOT NULL UNIQUE,
    bina               VARCHAR(80),
    kat                VARCHAR(30),
    aciklama           TEXT,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cihaz (
    cihaz_id           SERIAL PRIMARY KEY,
    konum_id           INTEGER REFERENCES konum(konum_id) ON DELETE SET NULL,
    cihaz_kodu         VARCHAR(30) NOT NULL UNIQUE,
    cihaz_adi          VARCHAR(100) NOT NULL,
    model              VARCHAR(60) NOT NULL DEFAULT 'Arduino Uno',
    seri_port          VARCHAR(40),
    durum              VARCHAR(20) NOT NULL DEFAULT 'aktif' CHECK (durum IN ('aktif', 'pasif', 'bakim')),
    son_gorulme        TIMESTAMPTZ,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS sensor (
    sensor_id          SERIAL PRIMARY KEY,
    cihaz_id           INTEGER NOT NULL REFERENCES cihaz(cihaz_id) ON DELETE CASCADE,
    sensor_kodu        VARCHAR(40) NOT NULL,
    sensor_adi         VARCHAR(100) NOT NULL,
    sensor_tipi        VARCHAR(30) NOT NULL CHECK (sensor_tipi IN ('mesafe', 'sicaklik', 'nem', 'isik')),
    olcum_buyuklugu    VARCHAR(40) NOT NULL,
    birim              VARCHAR(20) NOT NULL,
    pin_bilgisi        VARCHAR(40),
    min_gecerli_deger  NUMERIC(10, 3),
    max_gecerli_deger  NUMERIC(10, 3),
    aktif              BOOLEAN NOT NULL DEFAULT TRUE,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_cihaz_sensor_kodu UNIQUE (cihaz_id, sensor_kodu),
    CONSTRAINT chk_gecerli_aralik CHECK (
        min_gecerli_deger IS NULL
        OR max_gecerli_deger IS NULL
        OR min_gecerli_deger <= max_gecerli_deger
    )
);

CREATE TABLE IF NOT EXISTS kalibrasyon (
    kalibrasyon_id     SERIAL PRIMARY KEY,
    sensor_id          INTEGER NOT NULL REFERENCES sensor(sensor_id) ON DELETE CASCADE,
    kullanici_id       INTEGER REFERENCES kullanici(kullanici_id) ON DELETE SET NULL,
    carpan             NUMERIC(10, 4) NOT NULL DEFAULT 1.0000 CHECK (carpan > 0),
    ofset              NUMERIC(10, 4) NOT NULL DEFAULT 0.0000,
    aktif              BOOLEAN NOT NULL DEFAULT TRUE,
    notlar             TEXT,
    uygulama_zamani    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS olcum (
    olcum_id           BIGSERIAL PRIMARY KEY,
    sensor_id          INTEGER NOT NULL REFERENCES sensor(sensor_id) ON DELETE CASCADE,
    oturum_id          VARCHAR(36) NOT NULL DEFAULT 'manuel',
    sira_no            BIGINT NOT NULL,
    ham_deger          NUMERIC(12, 4),
    deger              NUMERIC(12, 4),
    durum              VARCHAR(20) NOT NULL CHECK (durum IN ('OK', 'TIMEOUT', 'HATALI')),
    cihaz_zamani_ms    BIGINT,
    olcum_zamani       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_olcum_sensor_sira UNIQUE (sensor_id, oturum_id, sira_no),
    CONSTRAINT chk_olcum_sira CHECK (sira_no >= 0),
    CONSTRAINT chk_olcum_cihaz_zamani CHECK (cihaz_zamani_ms IS NULL OR cihaz_zamani_ms >= 0),
    CONSTRAINT chk_olcum_sonlu_deger CHECK (deger IS NULL OR deger BETWEEN -99999999.9999 AND 99999999.9999),
    CONSTRAINT chk_olcum_sonlu_ham CHECK (ham_deger IS NULL OR ham_deger BETWEEN -99999999.9999 AND 99999999.9999),
    CONSTRAINT chk_olcum_durum_deger CHECK (
        (durum = 'OK' AND deger IS NOT NULL)
        OR (durum IN ('TIMEOUT', 'HATALI') AND deger IS NULL)
    )
);

CREATE TABLE IF NOT EXISTS esik_kurali (
    kural_id           SERIAL PRIMARY KEY,
    sensor_id          INTEGER NOT NULL REFERENCES sensor(sensor_id) ON DELETE CASCADE,
    kural_adi          VARCHAR(100) NOT NULL,
    kosul_operatoru    VARCHAR(10) NOT NULL CHECK (kosul_operatoru IN ('>', '>=', '<', '<=', 'disinda')),
    esik_min           NUMERIC(12, 4),
    esik_max           NUMERIC(12, 4),
    seviye             VARCHAR(20) NOT NULL DEFAULT 'uyari' CHECK (seviye IN ('bilgi', 'uyari', 'kritik')),
    aktif              BOOLEAN NOT NULL DEFAULT TRUE,
    olusturan_id       INTEGER REFERENCES kullanici(kullanici_id) ON DELETE SET NULL,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_esik_degerleri CHECK (
        esik_min IS NOT NULL OR esik_max IS NOT NULL
    )
);

CREATE TABLE IF NOT EXISTS alarm (
    alarm_id           BIGSERIAL PRIMARY KEY,
    sensor_id          INTEGER NOT NULL REFERENCES sensor(sensor_id) ON DELETE CASCADE,
    kural_id           INTEGER REFERENCES esik_kurali(kural_id) ON DELETE SET NULL,
    olcum_id           BIGINT REFERENCES olcum(olcum_id) ON DELETE SET NULL,
    seviye             VARCHAR(20) NOT NULL CHECK (seviye IN ('bilgi', 'uyari', 'kritik')),
    mesaj              TEXT NOT NULL,
    tetiklenen_deger   NUMERIC(12, 4),
    durum              VARCHAR(20) NOT NULL DEFAULT 'acik' CHECK (durum IN ('acik', 'onaylandi', 'cozuldu')),
    tetiklenme_zamani  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    onaylayan_id       INTEGER REFERENCES kullanici(kullanici_id) ON DELETE SET NULL,
    onay_zamani        TIMESTAMPTZ,
    onay_notu          TEXT,
    CONSTRAINT uq_alarm_olcum_kural UNIQUE (olcum_id, kural_id)
);

CREATE TABLE IF NOT EXISTS karantina_kaydi (
    karantina_id       BIGSERIAL PRIMARY KEY,
    mesaj_kimligi      VARCHAR(64) UNIQUE,
    ham_veri           TEXT NOT NULL,
    hata_nedeni        TEXT NOT NULL,
    kaynak_kuyruk      VARCHAR(60) NOT NULL DEFAULT 'karantina',
    durum              VARCHAR(20) NOT NULL DEFAULT 'bekliyor' CHECK (durum IN ('bekliyor', 'yeniden_islendi', 'yoksayildi')),
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    islem_zamani       TIMESTAMPTZ,
    isleyen_id         INTEGER REFERENCES kullanici(kullanici_id) ON DELETE SET NULL
);

-- Performans İndeksleri
CREATE INDEX IF NOT EXISTS idx_cihaz_konum ON cihaz (konum_id);
CREATE INDEX IF NOT EXISTS idx_sensor_cihaz ON sensor (cihaz_id);
CREATE INDEX IF NOT EXISTS idx_olcum_sensor_zaman ON olcum (sensor_id, olcum_zamani DESC);
CREATE INDEX IF NOT EXISTS idx_olcum_zaman ON olcum (olcum_zamani DESC);
CREATE INDEX IF NOT EXISTS idx_olcum_durum ON olcum (durum);
CREATE INDEX IF NOT EXISTS idx_alarm_durum_zaman ON alarm (durum, tetiklenme_zamani DESC);
CREATE INDEX IF NOT EXISTS idx_alarm_sensor ON alarm (sensor_id, tetiklenme_zamani DESC);
CREATE INDEX IF NOT EXISTS idx_kalibrasyon_sensor_aktif ON kalibrasyon (sensor_id, aktif);
CREATE INDEX IF NOT EXISTS idx_karantina_durum ON karantina_kaydi (durum, olusturulma_zamani DESC);

-- Transactional outbox: ölçüm/alarm ile aynı transaction'da kaydedilir.
CREATE TABLE IF NOT EXISTS giden_mesaj (
    mesaj_id           VARCHAR(36) PRIMARY KEY,
    routing_key        VARCHAR(100) NOT NULL,
    govde              TEXT NOT NULL,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    yayin_zamani       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_giden_mesaj_bekleyen ON giden_mesaj (yayin_zamani, olusturulma_zamani);
