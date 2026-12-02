# Donanım (Görev 1)

![Bağlantı şeması](baglanti_semasi.svg)

| Parça | Bağlantı | Not |
|---|---|---|
| HC-SR04 | Vcc → 5V, Trig → D9, Echo → D10, Gnd → GND | İki ölçüm arası ≥ 60 ms gerekir; her ölçüm 3 okumanın medyanıdır |
| DHT11 (kartsız, 4 bacak) | 1 → 5V, 2 → D2, 3 boş, 4 → GND | Dış pull-up yok; kütüphanenin dahili pull-up'ı kullanılır |
| LDR (kartsız) | A0 ↔ LDR ↔ GND | A0'ın dahili pull-up'ı ile gerilim bölücü; değer göreli ışık seviyesidir (lüks değil) |

Elimizde yalnızca 220 Ω ve 330 Ω direnç vardı; pull-up ve LDR bölücü için çok küçük oldukları için dahili
pull-up'lar kullanıldı. `db/02_seed.sql`'deki `pin_bilgisi` alanında yazan "10kΩ pull-up" ve "10kΩ bölücü"
ifadeleri bu nedenle gerçek devreyle uyuşmuyor.

Kod: `arduino/sensor_monitor/sensor_monitor.ino` (kütüphane: Adafruit "DHT sensor library" +
"Adafruit Unified Sensor"). `arduino/sonar_hcsr04/` ilk sonar deneme kodudur.

Okuma aralıkları: sonar 500 ms, LDR 1 sn, DHT11 2 sn (DHT11 en fazla ~1 Hz okunabilir). Sonar mesafe hızlı
değişebildiği için daha sık okunur.

## Karşılaşılan sorunlar

1. `DHT.h` bulunamadı → kütüphane kurulmamıştı.
2. Sonar hep `TIMEOUT` → gevşek bağlantı ve ölçümler arası bekleme çok kısaydı (10 ms → 60 ms).
3. LDR hep 0 → LDR henüz takılmamıştı; dahili pull-up A0'ı 5V'a çekiyor. Bağlı olmayan sensör hata vermeden
   sabit "geçerli" değer gönderebilir; bu, simülatördeki `donmus` senaryosunun ve "donmuş değer" kuralı
   önerisinin çıkış noktasıdır.
4. Sonar ve DHT11 birlikte sustu → breadboard'da 5V bağlantısı yerinden oynamıştı.
5. DHT11 sürekli `HATALI` → bacak/satır yerleşimi bozulmuştu; yeniden takınca düzeldi.
6. Sonar 50 cm ile 63 cm arasında gidip geliyor → ~15° ses konisi iki farklı yüzeyden yankı alıyor
   (gerçek ölçüm gürültüsü).

![HC-SR04](fotograflar/hc-sr04.jpg) ![DHT11](fotograflar/dht11.jpg) ![LDR](fotograflar/ldr_ustten.jpg)
