/*
  YMH303 Sensör Ağı İzleme ve Yönetim Sistemi - Arduino kodu (Görev 1)
  Sensörler: HC-SR04 (mesafe), DHT11 (sıcaklık + nem), LDR (ışık)

  Gerekli kütüphane (Arduino IDE > Kütüphane Yöneticisi):
    "DHT sensor library" (Adafruit) -> bağımlılığı "Adafruit Unified Sensor" ile birlikte kurun.

  BAĞLANTILAR (dış direnç kullanılmıyor; bkz. docs/donanim.md)
  -----------
  HC-SR04:  Vcc -> 5V, Trig -> D9, Echo -> D10, Gnd -> GND

  DHT11 (ızgaralı yüz size bakarken, bacaklar aşağıda, soldan sağa):
    1 VCC -> 5V, 2 DATA -> D2, 3 boş, 4 GND -> GND
    DATA hattında dış pull-up yok; kütüphane dahili pull-up'ı açar (kablolar kısa olmalı).

  LDR: A0 -> LDR -> GND
    A0'ın dahili pull-up'ı ile gerilim bölücü. Ham değer ışık arttıkça düşer; kod
    1023 - ham olarak çevirir (büyük değer = aydınlık). Dahili pull-up karttan karta
    değiştiği için değer lüks değil göreli ışık seviyesidir.

  SERİ ÇIKIŞ (115200 baud) - db/SCHEMA_SOZLESMESI.md ile uyumlu 6 alanlı satır:
    CIHAZ,SENSOR,SIRA_NO,ZAMAN_MS,DEGER,DURUM
  Sensör kodları db/02_seed.sql ile aynıdır: SONAR01, DHT11_TEMP, DHT11_HUM, LDR01
  Durum: OK | TIMEOUT (sonar yankı alamadı) | HATALI (DHT11 okunamadı). OK dışında DEGER boştur.
  Örnek:
    ARD01,SONAR01,1,512,57.32,OK
    ARD01,DHT11_TEMP,2,2003,23.00,OK
    ARD01,DHT11_HUM,3,2003,45.00,OK
    ARD01,LDR01,4,2004,612,OK
    ARD01,SONAR01,5,2512,,TIMEOUT
    ARD01,DHT11_TEMP,6,4003,,HATALI

  Notlar:
  - SIRA_NO cihaz genelinde her satırda 1 artar (her sensör için de artan bir dizi olur).
  - Ham değer gönderilir; geçerli aralık kontrolü veritabanı tarafının işidir.
  - Arduino her açılışta SIRA_NO'yu 1'den başlatır ve önce "# BASLANGIC" satırını yazar.
    Uno, seri port her açıldığında kendini yeniden başlatır. Publisher bu satırı görünce
    yeni bir oturum kimliği üretir (mesajdaki "oturum_id" alanı).
  - '#' ile başlayan satırlar yorumdur, publisher tarafından yayınlanmaz.
*/

#include <DHT.h>

// ---- Kimlikler (db/02_seed.sql ile aynı olmalı) ----
const char* CIHAZ_KODU   = "ARD01";
const char* SONAR_KODU   = "SONAR01";
const char* DHT_TEMP_KODU = "DHT11_TEMP";
const char* DHT_HUM_KODU  = "DHT11_HUM";
const char* LDR_KODU     = "LDR01";

// ---- Pinler ----
const uint8_t TRIG_PIN = 9;
const uint8_t ECHO_PIN = 10;
const uint8_t DHT_PIN  = 2;
const uint8_t LDR_PIN  = A0;

// ---- Zamanlama ----
const unsigned long SONAR_ARALIK_MS = 500;
const unsigned long DHT_ARALIK_MS   = 2000;   // DHT11 en fazla ~1 Hz okunabilir
const unsigned long LDR_ARALIK_MS   = 1000;

const unsigned long ECHO_TIMEOUT_US = 30000;  // ~5 m
const uint8_t SONAR_ORNEK = 3;                // Sonar medyan filtresi
const unsigned long SONAR_PING_ARASI_MS = 60; // HC-SR04 iki ölçüm arası en az ~60 ms ister
const uint8_t LDR_ORNEK   = 8;                // LDR ortalama filtresi

DHT dht(DHT_PIN, DHT11);

unsigned long siraNo = 0;
unsigned long sonSonar = 0, sonDht = 0, sonLdr = 0;

// ---- Ortak satır yazıcı ----
// deger NAN ise değer alanı boş bırakılır
void satirYaz(const char* sensorKodu, float deger, uint8_t ondalik, const char* durum) {
  siraNo++;
  Serial.print(CIHAZ_KODU); Serial.print(',');
  Serial.print(sensorKodu); Serial.print(',');
  Serial.print(siraNo);     Serial.print(',');
  Serial.print(millis());   Serial.print(',');
  if (!isnan(deger)) Serial.print(deger, ondalik);
  Serial.print(',');
  Serial.println(durum);
}

// ---- Sonar ----
float sonarTek() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  unsigned long sure = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
  if (sure == 0) return NAN;
  return sure * 0.0343 / 2.0;
}

float sonarMedyan() {
  float d[SONAR_ORNEK];
  uint8_t n = 0;
  for (uint8_t i = 0; i < SONAR_ORNEK; i++) {
    float m = sonarTek();
    if (!isnan(m)) d[n++] = m;
    delay(SONAR_PING_ARASI_MS);
  }
  if (n == 0) return NAN;
  for (uint8_t i = 1; i < n; i++) {           // insertion sort
    float k = d[i]; int8_t j = i - 1;
    while (j >= 0 && d[j] > k) { d[j + 1] = d[j]; j--; }
    d[j + 1] = k;
  }
  return d[n / 2];
}

void sonarOku() {
  float m = sonarMedyan();
  if (isnan(m)) satirYaz(SONAR_KODU, NAN, 2, "TIMEOUT");
  else          satirYaz(SONAR_KODU, m,   2, "OK");
}

// ---- DHT11: tek parça, iki sensör kanalı ----
void dhtOku() {
  float nem = dht.readHumidity();
  float sicaklik = dht.readTemperature();   // Santigrat

  if (isnan(sicaklik)) satirYaz(DHT_TEMP_KODU, NAN, 2, "HATALI");
  else                 satirYaz(DHT_TEMP_KODU, sicaklik, 2, "OK");

  if (isnan(nem))      satirYaz(DHT_HUM_KODU, NAN, 2, "HATALI");
  else                 satirYaz(DHT_HUM_KODU, nem, 2, "OK");
}

// ---- LDR ----
void ldrOku() {
  unsigned long toplam = 0;
  for (uint8_t i = 0; i < LDR_ORNEK; i++) {
    toplam += analogRead(LDR_PIN);
    delay(2);
  }
  float ort = (float)toplam / LDR_ORNEK;
  satirYaz(LDR_KODU, 1023.0 - ort, 0, "OK");   // 0 karanlık, 1023'e yakın aydınlık
}

void setup() {
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
  pinMode(LDR_PIN, INPUT_PULLUP);   // LDR için dahili pull-up
  dht.begin();
  Serial.begin(115200);
  delay(1000);   // DHT11 açılışta kendine gelsin
  Serial.println("# BASLANGIC");
  Serial.println("# CIHAZ,SENSOR,SIRA_NO,ZAMAN_MS,DEGER,DURUM");
}

void loop() {
  unsigned long simdi = millis();

  if (simdi - sonSonar >= SONAR_ARALIK_MS) { sonSonar = simdi; sonarOku(); }
  if (simdi - sonDht   >= DHT_ARALIK_MS)   { sonDht   = simdi; dhtOku();   }
  if (simdi - sonLdr   >= LDR_ARALIK_MS)   { sonLdr   = simdi; ldrOku();   }
}
