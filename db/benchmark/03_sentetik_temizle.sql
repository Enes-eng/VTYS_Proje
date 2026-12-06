-- YMH303 Görev 4: Sentetik Benchmark Verilerini Temizleme Betiği
-- Yalnızca 01_sentetik_veri.sql ile eklenen kayıtları siler; gerçek ölçümlere dokunmaz.

BEGIN;

DELETE FROM alarm
WHERE olcum_id IN (SELECT olcum_id FROM olcum WHERE oturum_id = 'sentetik-bench')
   OR mesaj LIKE '[SENTETIK]%';

DELETE FROM olcum WHERE oturum_id = 'sentetik-bench';
DELETE FROM karantina_kaydi WHERE mesaj_kimligi LIKE 'sentetik-kar-%';
DELETE FROM kalibrasyon WHERE notlar LIKE '[SENTETIK]%';

COMMIT;

ANALYZE olcum;
ANALYZE alarm;
ANALYZE karantina_kaydi;
ANALYZE kalibrasyon;

SELECT 'olcum' AS tablo, COUNT(*) AS kalan_satir FROM olcum
UNION ALL
SELECT 'alarm', COUNT(*) FROM alarm
UNION ALL
SELECT 'karantina_kaydi', COUNT(*) FROM karantina_kaydi
UNION ALL
SELECT 'kalibrasyon', COUNT(*) FROM kalibrasyon;
