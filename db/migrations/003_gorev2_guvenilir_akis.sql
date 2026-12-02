-- Görev 2: mevcut veriyi silmeden yükseltme. python -m app.migrate ile transaction içinde çalışır.
-- Eski ölçümler "manuel" oturumuna atanır. Geçersiz eski veri varsa yükseltme durur ve geri alınır.
ALTER TABLE olcum ADD COLUMN IF NOT EXISTS oturum_id VARCHAR(36) NOT NULL DEFAULT 'manuel';
ALTER TABLE karantina_kaydi ADD COLUMN IF NOT EXISTS mesaj_kimligi VARCHAR(64);

DO $$
DECLARE c RECORD;
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint WHERE conrelid='olcum'::regclass
        AND conname='uq_olcum_sensor_sira' AND pg_get_constraintdef(oid) NOT LIKE '%oturum_id%'
    ) THEN
        ALTER TABLE olcum DROP CONSTRAINT uq_olcum_sensor_sira;
    END IF;
    FOR c IN SELECT * FROM (VALUES
        ('olcum', 'uq_olcum_sensor_sira', 'UNIQUE (sensor_id, oturum_id, sira_no)'),
        ('olcum', 'chk_olcum_sira', 'CHECK (sira_no >= 0)'),
        ('olcum', 'chk_olcum_cihaz_zamani', 'CHECK (cihaz_zamani_ms IS NULL OR cihaz_zamani_ms >= 0)'),
        ('olcum', 'chk_olcum_sonlu_deger', 'CHECK (deger IS NULL OR deger BETWEEN -99999999.9999 AND 99999999.9999)'),
        ('olcum', 'chk_olcum_sonlu_ham', 'CHECK (ham_deger IS NULL OR ham_deger BETWEEN -99999999.9999 AND 99999999.9999)'),
        ('alarm', 'uq_alarm_olcum_kural', 'UNIQUE (olcum_id, kural_id)'),
        ('karantina_kaydi', 'karantina_kaydi_mesaj_kimligi_key', 'UNIQUE (mesaj_kimligi)')
    ) AS definitions(tablo, ad, tanim)
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid=c.tablo::regclass AND conname=c.ad) THEN
            EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I %s', c.tablo, c.ad, c.tanim);
        END IF;
    END LOOP;
END $$;

-- Transactional outbox: ölçüm/alarm ile aynı transaction'da kaydedilir.
CREATE TABLE IF NOT EXISTS giden_mesaj (
    mesaj_id           VARCHAR(36) PRIMARY KEY,
    routing_key        VARCHAR(100) NOT NULL,
    govde              TEXT NOT NULL,
    olusturulma_zamani TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    yayin_zamani       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_giden_mesaj_bekleyen ON giden_mesaj (yayin_zamani, olusturulma_zamani);
