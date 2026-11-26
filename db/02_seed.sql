-- Örnek Başlangıç Verisi (Roller, Kullanıcılar, Konum, ARD01 ve 3 Sensör / 4 Ölçüm Kanalı)

INSERT INTO rol (rol_adi, aciklama) VALUES
    ('admin', 'Tüm sistem, cihaz, sensör, eşik kuralı ve kullanıcı yönetimi yetkisi'),
    ('operator', 'Canlı izleme, alarm onaylama, kalibrasyon ve karantina işleme yetkisi'),
    ('izleyici', 'Salt okunur izleme ve rapor görüntüleme yetkisi')
ON CONFLICT (rol_adi) DO NOTHING;

INSERT INTO kullanici (rol_id, kullanici_adi, ad_soyad, eposta, sifre_hash)
SELECT r.rol_id, u.kullanici_adi, u.ad_soyad, u.eposta, u.sifre_hash
FROM (VALUES
    ('admin', 'admin', 'Sistem Yöneticisi', 'admin@sensoragi.local', 'demo-hash-admin'),
    ('operator', 'operator1', 'Nöbetçi Operatör', 'operator@sensoragi.local', 'demo-hash-operator'),
    ('izleyici', 'izleyici1', 'Misafir İzleyici', 'izleyici@sensoragi.local', 'demo-hash-izleyici')
) AS u(rol_adi, kullanici_adi, ad_soyad, eposta, sifre_hash)
JOIN rol r ON r.rol_adi = u.rol_adi
ON CONFLICT (kullanici_adi) DO NOTHING;

INSERT INTO konum (konum_adi, bina, kat, aciklama) VALUES
    ('Gömülü Sistemler Laboratuvarı', 'Mühendislik Binası', 'Zemin', 'Arduino ve sensör test istasyonu'),
    ('Sunucu Odası', 'Mühendislik Binası', '1. Kat', 'Ortam sıcaklık/nem izleme noktası')
ON CONFLICT (konum_adi) DO NOTHING;

INSERT INTO cihaz (konum_id, cihaz_kodu, cihaz_adi, model, seri_port, durum)
SELECT k.konum_id, 'ARD01', 'Arduino Uno Test Düğümü 01', 'Arduino Uno R3', 'COM3', 'aktif'
FROM konum k WHERE k.konum_adi = 'Gömülü Sistemler Laboratuvarı'
ON CONFLICT (cihaz_kodu) DO NOTHING;

INSERT INTO sensor (cihaz_id, sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim, pin_bilgisi, min_gecerli_deger, max_gecerli_deger)
SELECT c.cihaz_id, s.sensor_kodu, s.sensor_adi, s.sensor_tipi, s.olcum_buyuklugu, s.birim, s.pin_bilgisi, s.min_val, s.max_val
FROM cihaz c
CROSS JOIN (VALUES
    ('SONAR01', 'HC-SR04', 'mesafe', 'Mesafe', 'cm', 'TRIG:D9, ECHO:D10', 2.0, 400.0),
    ('DHT11_TEMP', 'DHT11 Sıcaklık', 'sicaklik', 'Sıcaklık', '°C', 'D2 (10kΩ pull-up)', 0.0, 50.0),
    ('DHT11_HUM', 'DHT11 Nem', 'nem', 'Nem', '%', 'D2 (10kΩ pull-up)', 20.0, 90.0),
    ('LDR01', 'LDR Işık', 'isik', 'Işık Şiddeti', 'birim', 'A0 (10kΩ bölücü)', 0.0, 1023.0)
) AS s(sensor_kodu, sensor_adi, sensor_tipi, olcum_buyuklugu, birim, pin_bilgisi, min_val, max_val)
WHERE c.cihaz_kodu = 'ARD01'
ON CONFLICT (cihaz_id, sensor_kodu) DO NOTHING;

INSERT INTO esik_kurali (sensor_id, kural_adi, kosul_operatoru, esik_min, esik_max, seviye)
SELECT s.sensor_id, r.kural_adi, r.op, r.emin, r.emax, r.seviye
FROM sensor s
JOIN (VALUES
    ('SONAR01', 'Yakın Cisim Uyarısı (< 15 cm)', '<', 15.0, NULL, 'kritik'),
    ('DHT11_TEMP', 'Yüksek Sıcaklık (> 32 °C)', '>', NULL, 32.0, 'uyari'),
    ('DHT11_HUM', 'Yüksek Nem (> %75)', '>', NULL, 75.0, 'uyari'),
    ('LDR01', 'Düşük Aydınlatma (< 150)', '<', 150.0, NULL, 'bilgi')
) AS r(sensor_kodu, kural_adi, op, emin, emax, seviye)
ON s.sensor_kodu = r.sensor_kodu
WHERE NOT EXISTS (
    SELECT 1 FROM esik_kurali ek WHERE ek.sensor_id = s.sensor_id AND ek.kural_adi = r.kural_adi
);
