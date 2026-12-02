"""
Görev 1 - Arduino satırlarını okuyup RabbitMQ'ya yayınlayan publisher (ve simülatör).

  python publisher.py seri --port COM3                    # Gerçek Arduino
  python publisher.py sim                                 # Arduino olmadan sahte veri
  python publisher.py sim --senaryo kopma                 # Senaryolu simülasyon
  python publisher.py dosya ../ornek_veri/arduino_log_3_hepsi_calisiyor.txt   # Kayıtlı logu oynat

Sözleşme: db/SCHEMA_SOZLESMESI.md
  Giriş satırı : CIHAZ,SENSOR,SIRA_NO,ZAMAN_MS,DEGER,DURUM      (DURUM: OK | TIMEOUT | HATALI)
  Exchange     : sensor.topic (topic, durable)
  Ölçüm        : routing key sensor.<cihaz>.<sensor>   -> canli_panel vb. kuyruklar (sensor.#)
  Bozuk satır  : routing key karantina.ham             -> 'karantina' kuyruğu
"""
import argparse
import json
import math
import os
import random
import sys
import time
import uuid
import warnings
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import pika
from pika.exceptions import UnroutableError

# pika 1.4+ BlockingConnection için "2.0'da kaldırılacak" uyarısı basıyor; 1.x'te çalışmaya devam ediyor.
warnings.filterwarnings("ignore", message="BlockingConnection is deprecated")

# Backend ile aynı ortam değişkenleri (kökteki .env.example)
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "sensor.topic")
KARANTINA_KUYRUK = "karantina"        # db/01_schema.sql: karantina_kaydi.kaynak_kuyruk varsayılanı
KARANTINA_RK = "karantina.ham"

GECERLI_DURUM = ("OK", "TIMEOUT", "HATALI")
TAMPON_MAX = 50_000          # RabbitMQ'ya ulaşılamazken bellekte tutulacak en fazla mesaj
YENIDEN_DENE_SN = 3


# ---------------------------------------------------------------------
# Satır kaynakları: her biri satır (str) ya da None üreten bir generator
# ---------------------------------------------------------------------
def seri_kaynak(port: str, baud: int):
    import serial  # pyserial

    with serial.Serial(port, baud, timeout=1) as s:
        print(f"[seri] {port} @ {baud} açıldı (Arduino yeniden başlayabilir)")
        while True:
            ham = s.readline()
            if not ham:
                yield None  # Zaman aşımı: döngü RabbitMQ'yu yine de yoklayabilsin
                continue
            yield ham.decode("utf-8", errors="replace").strip()


def dosya_kaynak(yol: str, aralik: float):
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        yield satir.strip()
        if aralik:
            time.sleep(aralik)


def sim_kaynak(hiz: float, senaryo: str | None = None):
    """Arduino'nun davranışını taklit eder; arada hatalı/eksik/bozuk veri de üretir."""
    yield "# BASLANGIC"
    sira, millis, tik = 0, 1000, 0

    def satir(sensor, deger, durum):
        nonlocal sira
        sira += 1
        d = "" if deger is None else (f"{deger:.2f}" if isinstance(deger, float) else str(deger))
        return f"ARD01,{sensor},{sira},{millis},{d},{durum}"
    son_deger = None
    donma_tiki = 40
    kopma_baslangic = 40
    kopma_bitis = 60
    ani_sicrama_tik = 60
    ani_sicrama_nem = None
    while True:
        r = random.random()
        if senaryo == "kopma" and kopma_baslangic <= tik < kopma_bitis:
            yield satir("SONAR01", None, "TIMEOUT")
        elif r < 0.03:
            yield satir("SONAR01", None, "TIMEOUT")
        elif r < 0.04:
            yield satir("SONAR01", 812.0, "OK")      # aralık dışı
        else:
            yield satir("SONAR01", random.gauss(50, 1.5), "OK")

        if tik % 2 == 0:
            if senaryo == "donmus" and tik >= donma_tiki:
                yield satir("LDR01", son_deger, "OK")
            else:
                deger = random.randint(540, 610)
                son_deger = deger
                yield satir("LDR01", deger, "OK")
        if tik % 4 == 0:
            if senaryo == "ani_sicrama" and tik == ani_sicrama_tik:
                ani_sicrama_nem = 65.0
            elif ani_sicrama_nem is not None:
                ani_sicrama_nem -= 3.0
                if ani_sicrama_nem <= 40:
                    ani_sicrama_nem = None
            if ani_sicrama_nem is not None:
                nem = ani_sicrama_nem
            else:
                nem = float(random.randint(30, 40))
            if random.random() < 0.05:
                yield satir("DHT11_TEMP", None, "HATALI")
                yield satir("DHT11_HUM", None, "HATALI")
            else:
                yield satir("DHT11_TEMP", round(random.gauss(25, 0.3), 1), "OK")
                yield satir("DHT11_HUM", nem, "OK")
        if random.random() < 0.005:
            yield "ARD01,SONAR01,mes@#,bozuk"                         # bozuk satır

        tik += 1
        millis += 500
        time.sleep(0.5 / hiz)


# ---------------------------------------------------------------------
# Satır -> mesaj
# ---------------------------------------------------------------------
def satir_ayristir(satir: str) -> dict:
    """Arduino satırını sözleşmedeki alanlara çevirir. Biçim hatasında ValueError fırlatır.
    Kurallar backend/app/services.py::parse_csv_line_to_ingest ile aynıdır."""
    parca = [p.strip() for p in satir.split(",")]
    if len(parca) != 6:
        raise ValueError(f"6 alan bekleniyordu, {len(parca)} alan geldi")
    cihaz, sensor, sira_str, ms_str, deger_str, durum = parca
    if not cihaz or not sensor:
        raise ValueError("Cihaz veya sensör kodu boş")
    try:
        sira_no = int(sira_str)
        ms = int(ms_str)
    except ValueError:
        raise ValueError("SIRA_NO veya ZAMAN_MS tam sayı değil")
    if sira_no < 0 or ms < 0:
        raise ValueError("SIRA_NO ve ZAMAN_MS negatif olamaz")
    durum = durum.upper()
    if durum not in GECERLI_DURUM:
        raise ValueError(f"Geçersiz durum: {durum!r}")
    deger = None
    if durum == "OK":
        try:
            deger = float(deger_str)
        except ValueError:
            raise ValueError(f"OK durumunda değer sayı değil: {deger_str!r}")
        if not math.isfinite(deger):
            raise ValueError("Değer NaN veya sonsuz olamaz")
    return {"cihaz_kodu": cihaz, "sensor_kodu": sensor, "sira_no": sira_no,
            "cihaz_zamani_ms": ms, "deger": deger, "durum": durum}


def mesaj_olustur(satir: str, oturum_id: str) -> tuple[str, dict]:
    zaman = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    try:
        m = satir_ayristir(satir)
    except ValueError as e:
        return KARANTINA_RK, {"ham_veri": satir, "hata_nedeni": str(e),
                              "olcum_zamani": zaman, "oturum_id": oturum_id}
    m["olcum_zamani"] = zaman          # Arduino'nun saati yok; zamanı satırı okuyan bilgisayar verir
    m["oturum_id"] = oturum_id         # Sözleşmeye ek alan: Arduino yeniden başlayınca sira_no sıfırlanır
    return f"sensor.{m['cihaz_kodu']}.{m['sensor_kodu']}", m


# ---------------------------------------------------------------------
# Yayıncı: tampon + yayın onayı (publisher confirms)
# ---------------------------------------------------------------------
class Yayinci:
    def __init__(self):
        self.conn = None
        self.ch = None
        self.tampon = deque(maxlen=TAMPON_MAX)
        self.sonraki_deneme = 0.0
        self.gonderilen = 0
        self.karantinaya = 0

    def baglan(self) -> bool:
        try:
            self.conn = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
            self.ch = self.conn.channel()
            self.ch.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
            # Bozuk satırlar kaybolmasın diye karantina kuyruğu burada güvenceye alınır
            self.ch.queue_declare(KARANTINA_KUYRUK, durable=True)
            self.ch.queue_bind(KARANTINA_KUYRUK, EXCHANGE, routing_key="karantina.#")
            self.ch.confirm_delivery()  # Broker almadan mesaj gönderilmiş sayılmaz
            print(f"[rabbit] bağlandı ({EXCHANGE})")
            return True
        except Exception as e:
            print(f"[rabbit] bağlanamadı: {e!r}. {YENIDEN_DENE_SN} sn sonra tekrar.")
            self._kapat()
            return False

    def _kapat(self):
        try:
            if self.conn and self.conn.is_open:
                self.conn.close()
        except Exception:
            pass
        self.conn = self.ch = None
        self.sonraki_deneme = time.monotonic() + YENIDEN_DENE_SN

    def ekle(self, routing_key: str, mesaj: dict):
        if len(self.tampon) == self.tampon.maxlen:
            print("[uyarı] tampon dolu, en eski mesaj düşüyor")
        self.tampon.append((routing_key, mesaj))

    def bosalt(self):
        if time.monotonic() < self.sonraki_deneme:
            return
        if self.ch is None and not self.baglan():
            return
        try:
            while self.tampon:
                rk, mesaj = self.tampon[0]
                self.ch.basic_publish(
                    exchange=EXCHANGE,
                    routing_key=rk,
                    body=json.dumps(mesaj, ensure_ascii=False),
                    properties=pika.BasicProperties(
                        delivery_mode=pika.DeliveryMode.Persistent,
                        content_type="application/json",
                    ),
                    mandatory=True,  # Hiçbir kuyruğa gitmeyen mesaj sessizce silinmesin
                )
                self.tampon.popleft()  # Sadece broker onayından sonra tampondan çıkar
                if rk == KARANTINA_RK:
                    self.karantinaya += 1
                else:
                    self.gonderilen += 1
            self.conn.process_data_events(0)  # heartbeat
        except UnroutableError:
            # Bağlantı sağlam ama 'sensor.#'a bağlı kuyruk yok: veri kaybolmasın, tamponda beklesin
            print(f"[uyarı] '{self.tampon[0][0]}' hiçbir kuyruğa yönlenmedi. Backend (canli_panel) "
                  f"veya tüketiciler çalışıyor mu? Tamponda {len(self.tampon)} mesaj bekliyor.")
            self.sonraki_deneme = time.monotonic() + YENIDEN_DENE_SN
        except Exception as e:
            print(f"[rabbit] bağlantı koptu: {e!r}. Tamponda {len(self.tampon)} mesaj bekliyor.")
            self._kapat()


def main():
    ap = argparse.ArgumentParser(description="Arduino -> RabbitMQ publisher (Görev 1)")
    alt = ap.add_subparsers(dest="kaynak", required=True)
    s = alt.add_parser("seri", help="Gerçek Arduino")
    s.add_argument("--port", required=True, help="ör. COM3 veya /dev/ttyACM0")
    s.add_argument("--baud", type=int, default=115200)
    d = alt.add_parser("dosya", help="Kayıtlı logu tekrar oynat")
    d.add_argument("yol")
    d.add_argument("--aralik", type=float, default=0.0, help="satırlar arası bekleme (sn)")
    m = alt.add_parser("sim", help="Arduino olmadan sahte veri")
    m.add_argument("--hiz", type=float, default=1.0, help="1 = gerçek zamanlı")
    m.add_argument("--senaryo", choices=["donmus", "kopma", "ani_sicrama"], default=None)
    a = ap.parse_args()

    if a.kaynak == "seri":
        kaynak = seri_kaynak(a.port, a.baud)
        yeni_oturum = lambda n: str(uuid.uuid4())
    elif a.kaynak == "dosya":
        kaynak = dosya_kaynak(a.yol, a.aralik)
        # Aynı dosya tekrar oynatılırsa aynı oturum kimlikleri üretilir -> mükerrer testi
        tam_yol = str(Path(a.yol).resolve())
        yeni_oturum = lambda n: str(uuid.uuid5(uuid.NAMESPACE_URL, f"{tam_yol}#{n}"))
    else:
        kaynak = sim_kaynak(a.hiz, a.senaryo)
        yeni_oturum = lambda n: str(uuid.uuid4())

    y = Yayinci()
    oturum_no = 0
    oturum_id = yeni_oturum(oturum_no)
    son_rapor = time.monotonic()

    try:
        for satir in kaynak:
            if satir:
                if satir.startswith("# BASLANGIC"):
                    oturum_no += 1
                    oturum_id = yeni_oturum(oturum_no)
                    print(f"[oturum] yeni oturum {oturum_id}")
                elif not satir.startswith("#"):
                    y.ekle(*mesaj_olustur(satir, oturum_id))
            y.bosalt()

            if time.monotonic() - son_rapor > 5:
                print(f"[durum] gönderilen={y.gonderilen} karantina={y.karantinaya} tampon={len(y.tampon)}")
                son_rapor = time.monotonic()

        # Dosya bitti: tamponu boşaltmadan çıkma
        while y.tampon:
            y.bosalt()
            if y.tampon:
                time.sleep(1)
        print(f"[bitti] gönderilen={y.gonderilen} karantina={y.karantinaya}")
    except KeyboardInterrupt:
        print(f"\n[çıkış] gönderilen={y.gonderilen} karantina={y.karantinaya}, "
              f"gönderilemeyen={len(y.tampon)}")
    finally:
        if y.conn and y.conn.is_open:
            y.conn.close()


if __name__ == "__main__":
    sys.exit(main())
