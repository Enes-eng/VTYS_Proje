-- YMH303 Sensör Ağı - Veri kalitesi: şema kısıtı kontrolleri (PostgreSQL)
--
-- Çalıştırma (docker compose up -d sonrası, proje kök dizininden):
--   docker compose exec -T postgres psql -U sensor_user -d sensor_db -f /dev/stdin < backend/tests/sql/kisit_kontrolleri.sql
-- veya yerel psql ile:
--   psql -h localhost -U sensor_user -d sensor_db -f backend/tests/sql/kisit_kontrolleri.sql
--
-- Her vaka kendi alt-işleminde (savepoint) çalışır ve geri alınır; script en sonda ROLLBACK yapar,
-- yani veritabanında hiçbir kalıntı bırakmaz. 'beklenen' sütunu KABUL (kayıt girmeli) veya
-- RED:<SQLSTATE> (veritabanı reddetmeli) değerini taşır. 'sonuc' beklenenle aynıysa durum = GECTI.
-- SQLSTATE: 23514 = CHECK, 23505 = UNIQUE, 23503 = FOREIGN KEY, 23502 = NOT NULL.

\set ON_ERROR_STOP on
\pset format aligned
BEGIN;

CREATE TEMP TABLE kisit_sonuclari (
    sira        SERIAL,
    grup        TEXT,
    vaka        TEXT,
    beklenen    TEXT,
    sonuc       TEXT,
    durum       TEXT
);

CREATE FUNCTION pg_temp.dene(p_grup TEXT, p_vaka TEXT, p_beklenen TEXT, p_sorgu TEXT) RETURNS VOID
LANGUAGE plpgsql AS $$
DECLARE
    v_sonuc TEXT;
BEGIN
    BEGIN
        EXECUTE p_sorgu;
        v_sonuc := 'KABUL';
        RAISE EXCEPTION '__geri_al__' USING ERRCODE = 'P0001';
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM <> '__geri_al__' THEN
            v_sonuc := 'RED:' || SQLSTATE;
        END IF;
    END;
    INSERT INTO kisit_sonuclari (grup, vaka, beklenen, sonuc, durum)
    VALUES (p_grup, p_vaka, p_beklenen, v_sonuc, CASE WHEN v_sonuc = p_beklenen THEN 'GECTI' ELSE 'KALDI' END);
END $$;

\o /dev/null
-- Test boyunca kullanılacak sensör kimlikleri ve önceden var olan bir ölçüm (mükerrer testi için)
CREATE TEMP TABLE t AS
SELECT (SELECT sensor_id FROM sensor WHERE sensor_kodu = 'SONAR01')     AS sonar,
       (SELECT sensor_id FROM sensor WHERE sensor_kodu = 'DHT11_TEMP')  AS temp,
       (SELECT cihaz_id  FROM cihaz  WHERE cihaz_kodu  = 'ARD01')       AS cihaz;

INSERT INTO olcum (sensor_id, sira_no, ham_deger, deger, durum)
SELECT sonar, 9000001, 20.0, 20.0, 'OK' FROM t;

-- ---------------------------------------------------------------- ÖLÇÜM
SELECT pg_temp.dene('olcum', 'OK + değer dolu', 'KABUL',
  'INSERT INTO olcum (sensor_id, sira_no, ham_deger, deger, durum) SELECT sonar, 9000010, 24.6, 24.6, ''OK'' FROM t');
SELECT pg_temp.dene('olcum', 'TIMEOUT + değer NULL (yankı yok)', 'KABUL',
  'INSERT INTO olcum (sensor_id, sira_no, durum) SELECT sonar, 9000011, ''TIMEOUT'' FROM t');
SELECT pg_temp.dene('olcum', 'HATALI + değer NULL', 'KABUL',
  'INSERT INTO olcum (sensor_id, sira_no, durum) SELECT sonar, 9000012, ''HATALI'' FROM t');
SELECT pg_temp.dene('olcum', 'TIMEOUT kaydı 0 cm olarak girilemez', 'RED:23514',
  'INSERT INTO olcum (sensor_id, sira_no, ham_deger, deger, durum) SELECT sonar, 9000013, 0, 0, ''TIMEOUT'' FROM t');
SELECT pg_temp.dene('olcum', 'OK ama değer NULL', 'RED:23514',
  'INSERT INTO olcum (sensor_id, sira_no, durum) SELECT sonar, 9000014, ''OK'' FROM t');
SELECT pg_temp.dene('olcum', 'tanımsız durum değeri', 'RED:23514',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) SELECT sonar, 9000015, 5, ''ERROR'' FROM t');
SELECT pg_temp.dene('olcum', 'aynı sensör + aynı sira_no (mükerrer)', 'RED:23505',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) SELECT sonar, 9000001, 21.0, ''OK'' FROM t');
SELECT pg_temp.dene('olcum', 'aynı sira_no, farklı sensör', 'KABUL',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) SELECT temp, 9000001, 23.1, ''OK'' FROM t');
SELECT pg_temp.dene('olcum', 'olmayan sensör_id', 'RED:23503',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) VALUES (999999, 1, 5, ''OK'')');
SELECT pg_temp.dene('olcum', 'sira_no NULL', 'RED:23502',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) SELECT sonar, NULL, 5, ''OK'' FROM t');
SELECT pg_temp.dene('olcum', 'deger = NaN (PostgreSQL NUMERIC NaN kabul eder)', 'RED:23514',
  'INSERT INTO olcum (sensor_id, sira_no, deger, durum) SELECT sonar, 9000016, ''NaN''::numeric, ''OK'' FROM t');

-- ---------------------------------------------------------------- SENSÖR / CİHAZ
SELECT pg_temp.dene('sensor', 'min_gecerli > max_gecerli', 'RED:23514',
  'INSERT INTO sensor (cihaz_id, sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim, min_gecerli_deger, max_gecerli_deger) SELECT cihaz, ''X1'', ''X'', ''mesafe'', ''Mesafe'', ''cm'', 400, 2 FROM t');
SELECT pg_temp.dene('sensor', 'tanımsız sensor_tipi', 'RED:23514',
  'INSERT INTO sensor (cihaz_id, sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim) SELECT cihaz, ''X2'', ''X'', ''basinc'', ''Basınç'', ''hPa'' FROM t');
SELECT pg_temp.dene('sensor', 'aynı cihazda aynı sensor_kodu', 'RED:23505',
  'INSERT INTO sensor (cihaz_id, sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim) SELECT cihaz, ''SONAR01'', ''Kopya'', ''mesafe'', ''Mesafe'', ''cm'' FROM t');
SELECT pg_temp.dene('sensor', 'geçerli yeni sensör', 'KABUL',
  'INSERT INTO sensor (cihaz_id, sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim, min_gecerli_deger, max_gecerli_deger) SELECT cihaz, ''X3'', ''X'', ''mesafe'', ''Mesafe'', ''cm'', 2, 400 FROM t');
SELECT pg_temp.dene('cihaz', 'tanımsız cihaz durumu', 'RED:23514',
  'INSERT INTO cihaz (cihaz_kodu, cihaz_adi, durum) VALUES (''ARD77'', ''Test'', ''kapali'')');
SELECT pg_temp.dene('cihaz', 'aynı cihaz_kodu', 'RED:23505',
  'INSERT INTO cihaz (cihaz_kodu, cihaz_adi) VALUES (''ARD01'', ''Kopya'')');

-- ---------------------------------------------------------------- KALİBRASYON / EŞİK / ALARM / KARANTİNA
SELECT pg_temp.dene('kalibrasyon', 'carpan = 0', 'RED:23514',
  'INSERT INTO kalibrasyon (sensor_id, carpan, ofset) SELECT sonar, 0, 1 FROM t');
SELECT pg_temp.dene('kalibrasyon', 'carpan negatif', 'RED:23514',
  'INSERT INTO kalibrasyon (sensor_id, carpan, ofset) SELECT sonar, -1, 0 FROM t');
SELECT pg_temp.dene('kalibrasyon', 'carpan 1.0, ofset 2.5', 'KABUL',
  'INSERT INTO kalibrasyon (sensor_id, carpan, ofset) SELECT sonar, 1.0, 2.5 FROM t');
SELECT pg_temp.dene('esik_kurali', 'esik_min ve esik_max ikisi de NULL', 'RED:23514',
  'INSERT INTO esik_kurali (sensor_id, kural_adi, kosul_operatoru) SELECT sonar, ''Boş kural'', ''>'' FROM t');
SELECT pg_temp.dene('esik_kurali', 'tanımsız operatör', 'RED:23514',
  'INSERT INTO esik_kurali (sensor_id, kural_adi, kosul_operatoru, esik_max) SELECT sonar, ''Kural'', ''!='', 10 FROM t');
SELECT pg_temp.dene('esik_kurali', 'tanımsız seviye', 'RED:23514',
  'INSERT INTO esik_kurali (sensor_id, kural_adi, kosul_operatoru, esik_max, seviye) SELECT sonar, ''Kural'', ''>'', 10, ''felaket'' FROM t');
SELECT pg_temp.dene('alarm', 'tanımsız alarm durumu', 'RED:23514',
  'INSERT INTO alarm (sensor_id, seviye, mesaj, durum) SELECT sonar, ''uyari'', ''x'', ''kapandi'' FROM t');
SELECT pg_temp.dene('alarm', 'mesaj NULL', 'RED:23502',
  'INSERT INTO alarm (sensor_id, seviye, mesaj) SELECT sonar, ''uyari'', NULL FROM t');
SELECT pg_temp.dene('karantina', 'tanımsız karantina durumu', 'RED:23514',
  'INSERT INTO karantina_kaydi (ham_veri, hata_nedeni, durum) VALUES (''x'', ''y'', ''silindi'')');
SELECT pg_temp.dene('karantina', 'bozuk satır karantinaya girer', 'KABUL',
  'INSERT INTO karantina_kaydi (ham_veri, hata_nedeni) VALUES (''ARD01,SONAR01,1,2,BOZUK,OK'', ''float dönüşümü'')');
SELECT pg_temp.dene('kullanici', 'kullanıcısı olan rol silinemez (RESTRICT)', 'RED:23503',
  'DELETE FROM rol WHERE rol_adi = ''admin''');
SELECT pg_temp.dene('kullanici', 'aynı kullanici_adi', 'RED:23505',
  'INSERT INTO kullanici (rol_id, kullanici_adi, ad_soyad, eposta, sifre_hash) SELECT rol_id, ''admin'', ''Kopya'', ''kopya@x.local'', ''h'' FROM rol WHERE rol_adi = ''admin''');

\o
-- ---------------------------------------------------------------- ÖZET
SELECT sira, grup, vaka, beklenen, sonuc, durum FROM kisit_sonuclari ORDER BY sira;
SELECT count(*) FILTER (WHERE durum = 'GECTI') AS gecti,
       count(*) FILTER (WHERE durum = 'KALDI') AS kaldi,
       count(*)                                AS toplam
FROM kisit_sonuclari;

ROLLBACK;
