-- YMH303 Görev 4: İş Sorguları Seti (PostgreSQL)
-- ---------------------------------------------------------------------------
-- Bu dosya, sistemin temel operasyonel ve analitik iş gereksinimlerini
-- karşılayan 8 adet SQL sorgusunu içerir.
-- Çalıştırma:
--   Get-Content db\benchmark\02_is_sorgulari.sql -Raw | docker compose exec -T postgres psql -U sensor_user -d sensor_db
-- ---------------------------------------------------------------------------

-- Q1: Belirli sensörün son 24 saatteki ölçümleri (Hedef indeks: idx_olcum_sensor_zaman)
SELECT o.olcum_id, o.sira_no, o.ham_deger, o.deger, o.durum, o.olcum_zamani
FROM olcum o
JOIN sensor s ON s.sensor_id = o.sensor_id
WHERE s.sensor_kodu = 'SONAR01'
  AND o.olcum_zamani >= NOW() - INTERVAL '24 hours'
ORDER BY o.olcum_zamani DESC
LIMIT 100;

-- Q2: Sistem genelinde son 1 saatteki en güncel 100 ölçüm (Hedef indeks: idx_olcum_zaman)
SELECT o.olcum_id, s.sensor_kodu, o.deger, o.durum, o.olcum_zamani
FROM olcum o
JOIN sensor s ON s.sensor_id = o.sensor_id
WHERE o.olcum_zamani >= NOW() - INTERVAL '1 hour'
ORDER BY o.olcum_zamani DESC
LIMIT 100;

-- Q3: Başarısız (HATALI) ölçümlerin tespit edilmesi (Hedef indeks: idx_olcum_durum)
SELECT o.olcum_id, o.sensor_id, o.oturum_id, o.sira_no, o.olcum_zamani
FROM olcum o
WHERE o.durum = 'HATALI'
ORDER BY o.olcum_zamani DESC
LIMIT 100;

-- Q4: Sensör bazlı son 7 günlük saatlik özet istatistikler (Zaman serisi gruplama + NULL güvenli AVG)
SELECT
    date_trunc('hour', o.olcum_zamani) AS saat,
    COUNT(*) AS toplam_kayit,
    COUNT(*) FILTER (WHERE o.durum = 'OK') AS basarili,
    COUNT(*) FILTER (WHERE o.durum = 'TIMEOUT') AS timeout_sayisi,
    ROUND(AVG(o.deger), 2) AS ortalama,
    MIN(o.deger) AS min_deger,
    MAX(o.deger) AS max_deger
FROM olcum o
JOIN sensor s ON s.sensor_id = o.sensor_id
WHERE s.sensor_kodu = 'DHT11_TEMP'
  AND o.olcum_zamani >= NOW() - INTERVAL '7 days'
GROUP BY date_trunc('hour', o.olcum_zamani)
ORDER BY saat DESC
LIMIT 24;

-- Q5: Konum-Cihaz-Sensör güvenilirlik ve başarı oranı raporu (Çoklu JOIN + Koşullu Agregasyon)
SELECT
    COALESCE(k.konum_adi, 'Konumsuz') AS konum_adi,
    c.cihaz_kodu,
    s.sensor_kodu,
    s.birim,
    COUNT(o.olcum_id) AS toplam_olcum,
    COUNT(*) FILTER (WHERE o.durum = 'OK') AS basarili,
    COUNT(*) FILTER (WHERE o.durum = 'TIMEOUT') AS timeout_sayisi,
    COUNT(*) FILTER (WHERE o.durum = 'HATALI') AS hatali_sayisi,
    ROUND(100.0 * COUNT(*) FILTER (WHERE o.durum = 'OK') / NULLIF(COUNT(o.olcum_id), 0), 2) AS basari_yuzde,
    ROUND(AVG(o.deger), 2) AS ortalama_deger
FROM sensor s
JOIN cihaz c ON c.cihaz_id = s.cihaz_id
LEFT JOIN konum k ON k.konum_id = c.konum_id
LEFT JOIN olcum o ON o.sensor_id = s.sensor_id
GROUP BY k.konum_adi, c.cihaz_kodu, s.sensor_kodu, s.birim
ORDER BY c.cihaz_kodu, s.sensor_kodu;

-- Q6: Açık durumdaki en güncel 50 alarmın listelenmesi (Hedef indeks: idx_alarm_durum_zaman)
SELECT a.alarm_id, s.sensor_kodu, a.seviye, a.tetiklenen_deger, a.tetiklenme_zamani, a.mesaj
FROM alarm a
JOIN sensor s ON s.sensor_id = a.sensor_id
WHERE a.durum = 'acik'
ORDER BY a.tetiklenme_zamani DESC
LIMIT 50;

-- Q7: Belirli sensörün son 30 gündeki alarmları ve onaylayan operatör (Hedef indeks: idx_alarm_sensor)
SELECT
    a.alarm_id,
    ek.kural_adi,
    a.seviye,
    a.durum,
    a.tetiklenen_deger,
    u.kullanici_adi AS onaylayan,
    a.tetiklenme_zamani
FROM alarm a
JOIN sensor s ON s.sensor_id = a.sensor_id
LEFT JOIN esik_kurali ek ON ek.kural_id = a.kural_id
LEFT JOIN kullanici u ON u.kullanici_id = a.onaylayan_id
WHERE s.sensor_kodu = 'SONAR01'
  AND a.tetiklenme_zamani >= NOW() - INTERVAL '30 days'
ORDER BY a.tetiklenme_zamani DESC
LIMIT 50;

-- Q8: Bekleyen karantina kayıtları ve aktif kalibrasyon denetimi (Hedef indeks: idx_karantina_durum, idx_kalibrasyon_sensor_aktif)
SELECT karantina_id, kaynak_kuyruk, hata_nedeni, olusturulma_zamani
FROM karantina_kaydi
WHERE durum = 'bekliyor'
ORDER BY olusturulma_zamani DESC
LIMIT 50;
