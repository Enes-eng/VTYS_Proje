-- YMH303 Görev 4: Yüksek Hacimli Sentetik Veri Üretimi (PostgreSQL)
-- ---------------------------------------------------------------------------
-- Amaç: İndeksli ve indekssiz sorgu planlarının (Seq Scan vs. Index Scan)
-- anlamlı biçimde karşılaştırılabilmesi için tüm 3NF, CHECK ve UNIQUE
-- kısıtlarına uygun gerçekçi hacimde veri üretir:
--   * 500.000 satır  olcum            (4 sensör x 125.000, son ~90 gün)
--   *  20.000 satır  alarm            (%5 acik, %25 onaylandi, %70 cozuldu)
--   *   5.000 satır  karantina_kaydi  (%5 bekliyor, %45 yeniden_islendi, %50 yoksayildi)
--   *   1.000 satır  kalibrasyon      (geçmiş kayıtlar + aktif kayıt)
--
-- Not: Üretilen tüm sentetik kayıtlar 'sentetik-bench' etiketi taşır;
-- 03_sentetik_temizle.sql betiği ile gerçek veriler bozulmadan silinebilir.
-- ---------------------------------------------------------------------------

BEGIN;

-- 0) Önce varsa eski sentetik test verisini temizle (tekrar çalıştırılabilirlik)
DELETE FROM alarm
WHERE olcum_id IN (SELECT olcum_id FROM olcum WHERE oturum_id = 'sentetik-bench')
   OR mesaj LIKE '[SENTETIK]%';

DELETE FROM olcum WHERE oturum_id = 'sentetik-bench';
DELETE FROM karantina_kaydi WHERE mesaj_kimligi LIKE 'sentetik-kar-%';
DELETE FROM kalibrasyon WHERE notlar LIKE '[SENTETIK]%';

-- 1) 500.000 adet sentetik ölçüm (4 sensör x 125.000 satır, ~90 güne yayılmış)
--    Dağılım: %92 OK, %5 TIMEOUT (deger NULL), %3 HATALI (deger NULL)
WITH hedef_sensor AS (
    SELECT sensor_id, sensor_kodu,
           COALESCE(min_gecerli_deger, 0)::numeric   AS min_v,
           COALESCE(max_gecerli_deger, 100)::numeric AS max_v
    FROM sensor
    WHERE sensor_kodu IN ('SONAR01', 'DHT11_TEMP', 'DHT11_HUM', 'LDR01')
),
uretim AS (
    SELECT
        s.sensor_id,
        s.sensor_kodu,
        s.min_v,
        s.max_v,
        gs AS sira_no,
        ((gs * 37 + s.sensor_id * 13) % 100) AS r_mod,
        -- Deterministik, gerçekçi aralık içi değer
        ROUND(
            (s.min_v + ((s.max_v - s.min_v) * (((gs * 73 + s.sensor_id * 29) % 1000) / 1000.0)))::numeric,
            2
        ) AS olculen_deger,
        NOW() - ((125000 - gs) * INTERVAL '62 seconds') - (s.sensor_id * INTERVAL '1 second') AS zaman
    FROM hedef_sensor s
    CROSS JOIN generate_series(1, 125000) AS gs
)
INSERT INTO olcum (
    sensor_id, oturum_id, sira_no, ham_deger, deger, durum, cihaz_zamani_ms, olcum_zamani
)
SELECT
    sensor_id,
    'sentetik-bench',
    sira_no,
    CASE WHEN r_mod < 92 THEN olculen_deger ELSE NULL END,
    CASE WHEN r_mod < 92 THEN olculen_deger ELSE NULL END,
    CASE
        WHEN r_mod < 92 THEN 'OK'
        WHEN r_mod < 97 THEN 'TIMEOUT'
        ELSE 'HATALI'
    END,
    sira_no * 500,
    zaman
FROM uretim;

-- 2) 20.000 adet sentetik alarm (sentetik OK ölçümlerden seçilerek UNIQUE(olcum_id, kural_id) korunur)
--    Dağılım: %5 acik (1.000), %25 onaylandi (5.000), %70 cozuldu (14.000)
WITH op_kullanici AS (
    SELECT kullanici_id
    FROM kullanici
    WHERE kullanici_adi IN ('operator1', 'admin')
    ORDER BY kullanici_id
    LIMIT 1
),
sensor_kural AS (
    SELECT DISTINCT ON (sensor_id) sensor_id, kural_id, seviye
    FROM esik_kurali
    ORDER BY sensor_id, kural_id
),
secilen_olcum AS (
    SELECT
        o.olcum_id,
        o.sensor_id,
        o.deger,
        o.olcum_zamani,
        sk.kural_id,
        sk.seviye,
        ROW_NUMBER() OVER (ORDER BY o.olcum_id DESC) AS rn
    FROM olcum o
    JOIN sensor_kural sk ON sk.sensor_id = o.sensor_id
    WHERE o.oturum_id = 'sentetik-bench'
      AND o.durum = 'OK'
      AND (o.sira_no % 23) = 0
    LIMIT 20000
)
INSERT INTO alarm (
    sensor_id, kural_id, olcum_id, seviye, mesaj, tetiklenen_deger,
    durum, tetiklenme_zamani, onaylayan_id, onay_zamani, onay_notu
)
SELECT
    so.sensor_id,
    so.kural_id,
    so.olcum_id,
    so.seviye,
    '[SENTETIK] Eşik ihlali testi #' || so.rn,
    so.deger,
    CASE
        WHEN so.rn <= 1000 THEN 'acik'
        WHEN so.rn <= 6000 THEN 'onaylandi'
        ELSE 'cozuldu'
    END,
    so.olcum_zamani,
    CASE WHEN so.rn > 1000 THEN (SELECT kullanici_id FROM op_kullanici) ELSE NULL END,
    CASE WHEN so.rn > 1000 THEN so.olcum_zamani + INTERVAL '5 minutes' ELSE NULL END,
    CASE WHEN so.rn > 1000 THEN 'Sentetik test onayı' ELSE NULL END
FROM secilen_olcum so;

-- 3) 5.000 adet sentetik karantina kaydı (%5 bekliyor, %45 yeniden_islendi, %50 yoksayildi)
WITH op_kullanici AS (
    SELECT kullanici_id
    FROM kullanici
    WHERE kullanici_adi IN ('operator1', 'admin')
    ORDER BY kullanici_id
    LIMIT 1
)
INSERT INTO karantina_kaydi (
    mesaj_kimligi, ham_veri, hata_nedeni, kaynak_kuyruk,
    durum, olusturulma_zamani, islem_zamani, isleyen_id
)
SELECT
    'sentetik-kar-' || gs,
    'ARD01,SONAR01,' || gs || ',' || (gs * 100) || ',9999.9,OK',
    CASE
        WHEN gs % 3 = 0 THEN 'Ölçüm değeri sensörün geçerli aralığı dışında.'
        WHEN gs % 3 = 1 THEN '6 alan bekleniyordu, bozuk CSV satırı.'
        ELSE 'Tanımsız sensör kodu veya geçersiz JSON alanı.'
    END,
    CASE WHEN gs % 2 = 0 THEN 'veritabani_yazici' ELSE 'karantina' END,
    CASE
        WHEN gs <= 250 THEN 'bekliyor'
        WHEN gs <= 2500 THEN 'yeniden_islendi'
        ELSE 'yoksayildi'
    END,
    NOW() - ((5000 - gs) * INTERVAL '25 minutes'),
    CASE WHEN gs > 250 THEN NOW() - ((5000 - gs) * INTERVAL '24 minutes') ELSE NULL END,
    CASE WHEN gs > 250 THEN (SELECT kullanici_id FROM op_kullanici) ELSE NULL END
FROM generate_series(1, 5000) AS gs;

-- 4) 1.000 adet geçmiş (pasif) kalibrasyon kaydı (aktif kalibrasyon araması testi için)
WITH op_kullanici AS (
    SELECT kullanici_id
    FROM kullanici
    WHERE kullanici_adi IN ('operator1', 'admin')
    ORDER BY kullanici_id
    LIMIT 1
),
hedef_sensor AS (
    SELECT sensor_id FROM sensor WHERE sensor_kodu IN ('SONAR01', 'DHT11_TEMP', 'DHT11_HUM', 'LDR01')
)
INSERT INTO kalibrasyon (
    sensor_id, kullanici_id, carpan, ofset, aktif, notlar, uygulama_zamani
)
SELECT
    s.sensor_id,
    (SELECT kullanici_id FROM op_kullanici),
    ROUND((0.9800 + ((gs % 40) * 0.0010))::numeric, 4),
    ROUND((((gs % 20) - 10) * 0.0500)::numeric, 4),
    (gs = 250), -- her sensör için yalnızca en son kayıt aktif
    '[SENTETIK] Geçmiş kalibrasyon #' || gs,
    NOW() - ((250 - gs) * INTERVAL '8 hours')
FROM hedef_sensor s
CROSS JOIN generate_series(1, 250) AS gs;

COMMIT;

-- PostgreSQL sorgu planlayıcısının güncel satır dağılımını bilmesi için istatistikleri yenile
ANALYZE olcum;
ANALYZE alarm;
ANALYZE karantina_kaydi;
ANALYZE kalibrasyon;
ANALYZE sensor;
ANALYZE cihaz;
ANALYZE konum;

-- Üretim özeti
SELECT 'olcum' AS tablo, COUNT(*) AS toplam_satir,
       COUNT(*) FILTER (WHERE oturum_id = 'sentetik-bench') AS sentetik_satir FROM olcum
UNION ALL
SELECT 'alarm', COUNT(*), COUNT(*) FILTER (WHERE mesaj LIKE '[SENTETIK]%') FROM alarm
UNION ALL
SELECT 'karantina_kaydi', COUNT(*), COUNT(*) FILTER (WHERE mesaj_kimligi LIKE 'sentetik-kar-%') FROM karantina_kaydi
UNION ALL
SELECT 'kalibrasyon', COUNT(*), COUNT(*) FILTER (WHERE notlar LIKE '[SENTETIK]%') FROM kalibrasyon;
