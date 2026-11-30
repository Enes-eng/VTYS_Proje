/*
  HC-SR04 Ultrasonik (Sonar) Mesafe Sensörü - Test Kodu
  YMH303 Sensör İzleme Projesi

  Bağlantı:
    HC-SR04 VCC  -> Arduino 5V
    HC-SR04 GND  -> Arduino GND
    HC-SR04 TRIG -> D9
    HC-SR04 ECHO -> D10

  Seri çıkış formatı (115200 baud), her satır bir ölçüm:
    cihaz_id,sensor_id,sira_no,millis,mesafe_cm,durum
  Örnek:
    ARD01,SONAR01,42,21034,57.32,OK
    ARD01,SONAR01,43,21535,,TIMEOUT

  - sira_no: Her ölçümde 1 artar. Veritabanında (cihaz_id, sira_no) üzerinde
    UNIQUE kısıt kurarak tekrar gönderilen satırların mükerrer kaydını önleriz.
  - Ham değer gönderilir; aralık dışı (2-400 cm) değerleri ayıklamak
    veritabanı/ingestor tarafındaki veri kalitesi kurallarının işidir.
*/

const char* CIHAZ_ID  = "ARD01";
const char* SENSOR_ID = "SONAR01";

const uint8_t TRIG_PIN = 9;
const uint8_t ECHO_PIN = 10;

const unsigned long OLCUM_ARALIGI_MS = 500;   // Ölçüm periyodu
const unsigned long ECHO_TIMEOUT_US  = 30000; // ~5 m; daha uzunsa yankı yok sayılır
const uint8_t ORNEK_SAYISI = 5;               // Medyan filtre için örnek sayısı

unsigned long siraNo = 0;
unsigned long sonOlcum = 0;

// Tek ölçüm: mesafeyi cm olarak döndürür, yankı gelmezse -1
float tekOlcum() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long sure = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
  if (sure == 0) return -1.0;

  // Ses hızı ~343 m/s = 0.0343 cm/us, gidiş-dönüş olduğu için /2
  return sure * 0.0343 / 2.0;
}

// Birkaç ölçüm alıp medyanını döndürür (anlık gürültüyü bastırır)
float medyanOlcum() {
  float d[ORNEK_SAYISI];
  uint8_t gecerli = 0;

  for (uint8_t i = 0; i < ORNEK_SAYISI; i++) {
    float m = tekOlcum();
    if (m > 0) d[gecerli++] = m;
    delay(10); // Yankıların birbirine karışmaması için kısa bekleme
  }
  if (gecerli == 0) return -1.0;

  // Küçük dizi için basit insertion sort
  for (uint8_t i = 1; i < gecerli; i++) {
    float k = d[i];
    int8_t j = i - 1;
    while (j >= 0 && d[j] > k) { d[j + 1] = d[j]; j--; }
    d[j + 1] = k;
  }
  return d[gecerli / 2];
}

void setup() {
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);
  Serial.begin(115200);
  delay(100);
  Serial.println("# cihaz_id,sensor_id,sira_no,millis,mesafe_cm,durum");
}

void loop() {
  unsigned long simdi = millis();
  if (simdi - sonOlcum < OLCUM_ARALIGI_MS) return;
  sonOlcum = simdi;

  float mesafe = medyanOlcum();
  siraNo++;

  Serial.print(CIHAZ_ID);  Serial.print(',');
  Serial.print(SENSOR_ID); Serial.print(',');
  Serial.print(siraNo);    Serial.print(',');
  Serial.print(simdi);     Serial.print(',');

  if (mesafe < 0) {
    Serial.println(",TIMEOUT");   // Değer boş: eksik veri örneği
  } else {
    Serial.print(mesafe, 2);
    Serial.println(",OK");
  }
}
