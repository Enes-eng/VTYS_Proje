"""Veri kalitesi testleri: geçerli / geçersiz ölçüm örnekleri.

Docker gerektirmez (geçici SQLite). Her geçersiz örnek için beklenen davranış:
  - HTTP 422 (veri reddedilir),
  - ham satır karantina tablosuna 'bekliyor' olarak düşer,
  - ölçüm tablosuna HİÇBİR satır yazılmaz (özellikle '0 cm' gibi sahte bir değer).
"""
import pytest

from app.services import parse_csv_line_to_ingest

ADMIN = {"X-User-Id": "1"}  # tohum veride yönetici

# --------------------------------------------------------------------------- örnek veri
GECERLI_SATIRLAR = [
    ("sonar normal", "ARD01,SONAR01,1,1000,24.6,OK", 24.6),
    ("sonar alt sınır 2 cm", "ARD01,SONAR01,2,2000,2.0,OK", 2.0),
    ("sonar üst sınır 400 cm", "ARD01,SONAR01,3,3000,400.0,OK", 400.0),
    ("sıcaklık", "ARD01,DHT11_TEMP,4,4000,23.1,OK", 23.1),
    ("sıcaklık alt sınır 0", "ARD01,DHT11_TEMP,5,5000,0,OK", 0.0),
    ("nem", "ARD01,DHT11_HUM,6,6000,48,OK", 48.0),
    ("ışık", "ARD01,LDR01,7,7000,512,OK", 512.0),
    ("alanlar arasında boşluk", "ARD01, SONAR01, 8, 8000, 24.6, OK", 24.6),
    ("durum küçük harf", "ARD01,SONAR01,9,9000,24.6,ok", 24.6),
]

TIMEOUT_SATIRLARI = [
    ("değer 0 ile", "ARD01,SONAR01,20,20000,0,TIMEOUT"),
    ("değer -1 ile", "ARD01,SONAR01,21,21000,-1,TIMEOUT"),
    ("değer boş", "ARD01,SONAR01,22,22000,,TIMEOUT"),
]

GECERSIZ_SATIRLAR = [
    ("boş satır", ""),
    ("5 alan (eksik)", "ARD01,SONAR01,1,1000,24.6"),
    ("7 alan (fazla)", "ARD01,SONAR01,1,1000,24.6,OK,fazla"),
    ("değer sayı değil", "ARD01,SONAR01,1,1000,BOZUK,OK"),
    ("sira_no sayı değil", "ARD01,SONAR01,abc,1000,24.6,OK"),
    ("sira_no negatif", "ARD01,SONAR01,-5,1000,24.6,OK"),
    ("zaman negatif", "ARD01,SONAR01,1,-1000,24.6,OK"),
    ("tanımsız durum", "ARD01,SONAR01,1,1000,24.6,MAYBE"),
    ("NaN", "ARD01,SONAR01,1,1000,nan,OK"),
    ("sonsuz", "ARD01,SONAR01,1,1000,inf,OK"),
    ("eksi sonsuz", "ARD01,SONAR01,1,1000,-inf,OK"),
    ("taşan sayı", "ARD01,SONAR01,1,1000,1e999,OK"),
    ("olmayan cihaz", "ARD99,SONAR01,1,1000,24.6,OK"),
    ("olmayan sensör", "ARD01,SONAR99,1,1000,24.6,OK"),
    ("sonar 0 cm (yankı yok ama OK denmiş)", "ARD01,SONAR01,1,1000,0,OK"),
    ("sonar 0.5 cm (min altı)", "ARD01,SONAR01,1,1000,0.5,OK"),
    ("sonar 1000 cm (max üstü)", "ARD01,SONAR01,1,1000,1000,OK"),
    ("sıcaklık 80 °C", "ARD01,DHT11_TEMP,1,1000,80,OK"),
    ("sıcaklık -5 °C", "ARD01,DHT11_TEMP,1,1000,-5,OK"),
    ("nem %5 (min altı)", "ARD01,DHT11_HUM,1,1000,5,OK"),
    ("nem %120", "ARD01,DHT11_HUM,1,1000,120,OK"),
    ("ışık 2000 (ADC max 1023)", "ARD01,LDR01,1,1000,2000,OK"),
    ("ışık negatif", "ARD01,LDR01,1,1000,-1,OK"),
]


def _ids(rows):
    return [r[0] for r in rows]


def _ham(client, satir):
    return client.post("/api/measurements/ingest-raw", headers=ADMIN, json={"ham_satir": satir})


def _toplam_olcum(client) -> int:
    return client.get("/api/measurements?limit=500").json()["toplam"]


# --------------------------------------------------------------------------- ayrıştırıcı (veritabanı yok)
@pytest.mark.parametrize("ad,satir,beklenen", GECERLI_SATIRLAR, ids=_ids(GECERLI_SATIRLAR))
def test_ayristirici_gecerli_satir(ad, satir, beklenen):
    o = parse_csv_line_to_ingest(satir)
    assert o.durum == "OK"
    assert o.deger == pytest.approx(beklenen)


@pytest.mark.parametrize("ad,satir", TIMEOUT_SATIRLARI, ids=_ids(TIMEOUT_SATIRLARI))
def test_ayristirici_timeout_degeri_none_olur(ad, satir):
    """Yankı alınamayan ölçüm hangi değerle gelirse gelsin 'değer yok' (None) olarak okunur."""
    o = parse_csv_line_to_ingest(satir)
    assert o.durum == "TIMEOUT"
    assert o.deger is None


# GECERSIZ_SATIRLAR'ın ilk 12 örneği veritabanına bakmadan, yalnızca ayrıştırıcıda reddedilir.
AYRISTIRICI_GECERSIZ = GECERSIZ_SATIRLAR[:12]


@pytest.mark.parametrize("ad,satir", AYRISTIRICI_GECERSIZ, ids=_ids(AYRISTIRICI_GECERSIZ))
def test_ayristirici_gecersiz_satir_hata_verir(ad, satir):
    with pytest.raises(ValueError):  # pydantic ValidationError da ValueError alt sınıfıdır
        parse_csv_line_to_ingest(satir)


# --------------------------------------------------------------------------- API + veritabanı
@pytest.mark.parametrize("ad,satir,beklenen", GECERLI_SATIRLAR, ids=_ids(GECERLI_SATIRLAR))
def test_gecerli_satir_kaydedilir(client, ad, satir, beklenen):
    r = _ham(client, satir)
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "OK"
    assert r.json()["deger"] == pytest.approx(beklenen)
    assert client.get("/api/quarantine").json() == []


@pytest.mark.parametrize("ad,satir", GECERSIZ_SATIRLAR, ids=_ids(GECERSIZ_SATIRLAR))
def test_gecersiz_satir_karantinaya_duser_olcum_yazilmaz(client, ad, satir):
    r = _ham(client, satir)
    assert r.status_code == 422, f"{ad}: {r.status_code} {r.text}"
    kuyruk = client.get("/api/quarantine?durum=bekliyor").json()
    assert len(kuyruk) == 1
    assert kuyruk[0]["ham_veri"] == satir
    assert kuyruk[0]["hata_nedeni"]
    assert _toplam_olcum(client) == 0


@pytest.mark.parametrize("ad,satir", TIMEOUT_SATIRLARI, ids=_ids(TIMEOUT_SATIRLARI))
def test_timeout_kaydi_gecmiste_kalir_ve_deger_yoktur(client, ad, satir):
    r = _ham(client, satir)
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "TIMEOUT"
    assert r.json()["deger"] is None
    assert r.json()["ham_deger"] is None
    assert r.json()["durum_metni"] == "Yankı alınamadı"
    assert _toplam_olcum(client) == 1  # satır geçmişte durur


def test_json_ingest_nan_reddedilir(client):
    """JSON gövdesindeki NaN da HTTP 500 değil, 422 doğrulama hatası vermeli."""
    r = client.post(
        "/api/measurements/ingest",
        headers={**ADMIN, "Content-Type": "application/json"},
        content='{"cihaz_kodu":"ARD01","sensor_kodu":"SONAR01","sira_no":1,"deger":NaN,"durum":"OK"}',
    )
    assert r.status_code == 422
    assert _toplam_olcum(client) == 0


def test_ok_durumunda_deger_zorunlu(client):
    r = client.post(
        "/api/measurements/ingest",
        headers=ADMIN,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 1, "durum": "OK"},
    )
    assert r.status_code == 422


# --------------------------------------------------------------------------- başarısız ölçümün etkileri
def test_timeout_ortalamayi_dusurmez_ve_alarm_uretmez(client):
    for sira, deger, durum in [(1, 20.0, "OK"), (2, 0.0, "TIMEOUT"), (3, 30.0, "OK")]:
        r = client.post(
            "/api/measurements/ingest",
            headers=ADMIN,
            json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": sira, "deger": deger, "durum": durum},
        )
        assert r.status_code == 201
    sonar = r.json()["sensor_id"]
    ozet = client.get(f"/api/measurements/summary?sensor_id={sonar}").json()[0]
    assert ozet["ortalama"] == 25.0  # 0 dahil olsaydı 16.67 olurdu
    assert ozet["minimum"] == 20.0
    assert (ozet["toplam_deneme"], ozet["basarili_sayisi"], ozet["basarisiz_sayisi"]) == (3, 2, 1)
    # TIMEOUT 'sonar < 15 cm' kuralını tetiklememeli (değer 0 sayılsaydı alarm olurdu)
    assert client.get("/api/alarms").json() == []


def test_kalibrasyon_timeout_kaydini_sayiya_cevirmez(client):
    sonar = next(s for s in client.get("/api/sensors").json() if s["sensor_kodu"] == "SONAR01")
    client.post(
        "/api/calibrations",
        headers=ADMIN,
        json={"sensor_id": sonar["sensor_id"], "carpan": 1.0, "ofset": 2.5},
    )
    r = _ham(client, "ARD01,SONAR01,1,1000,0,TIMEOUT")
    assert r.status_code == 201
    assert r.json()["deger"] is None  # 0*1.0+2.5 = 2.5 olmamalı


# --------------------------------------------------------------------------- eşik sınırı
@pytest.mark.parametrize(
    "deger,alarm_beklenir",
    [(14.99, True), (15.0, False), (15.01, False), (2.0, True)],
    ids=["14.99 cm", "tam 15 cm (kural '<' kesin)", "15.01 cm", "2 cm"],
)
def test_sonar_esik_sinir_degerleri(client, deger, alarm_beklenir):
    r = client.post(
        "/api/measurements/ingest",
        headers=ADMIN,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 1, "deger": deger, "durum": "OK"},
    )
    assert r.status_code == 201
    assert (len(client.get("/api/alarms").json()) == 1) is alarm_beklenir


# --------------------------------------------------------------------------- liste, filtre, boş / hata ayrımı
def _yaz(client, sira, saat, deger=20.0, durum="OK", sensor="SONAR01"):
    r = client.post(
        "/api/measurements/ingest",
        headers=ADMIN,
        json={
            "cihaz_kodu": "ARD01", "sensor_kodu": sensor, "sira_no": sira, "deger": deger, "durum": durum,
            "olcum_zamani": f"2026-11-26T{saat}Z",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_liste_en_yeni_ustte_ve_zaman_sensor_filtresi(client):
    sonar = _yaz(client, 1, "13:59:00")["sensor_id"]
    _yaz(client, 2, "14:01:00", 21.0)
    _yaz(client, 3, "14:02:00", 0.0, "TIMEOUT")
    _yaz(client, 4, "14:04:00", 23.0)
    _yaz(client, 5, "14:06:00", 24.0)
    _yaz(client, 6, "14:03:00", 23.1, sensor="DHT11_TEMP")

    tum = client.get(f"/api/measurements?sensor_id={sonar}").json()["kayitlar"]
    saatler = [k["olcum_zamani"] for k in tum]
    assert saatler == sorted(saatler, reverse=True)  # en yeni üstte

    arali = client.get(
        f"/api/measurements?sensor_id={sonar}&start_time=2026-11-26T14:00:00Z&end_time=2026-11-26T14:05:00Z"
    ).json()
    assert [k["sira_no"] for k in arali["kayitlar"]] == [4, 3, 2]
    assert arali["toplam"] == 3
    basarisiz = next(k for k in arali["kayitlar"] if k["sira_no"] == 3)
    assert basarisiz["deger"] is None and basarisiz["durum_metni"] == "Yankı alınamadı"


def test_bos_sonuc_ile_erisim_hatasi_ayri_davranir(client):
    from sqlalchemy.exc import OperationalError

    from app.database import get_db
    from app.main import app

    # 1) Sorgu çalışır, satır yok -> 200 ve boş liste ('Bu aralıkta ölçüm yok')
    bos = client.get("/api/measurements?start_time=2030-01-01T00:00:00Z&end_time=2030-01-01T00:05:00Z")
    assert bos.status_code == 200
    assert bos.json() == {"toplam": 0, "kayitlar": []}

    # 2) Veritabanı koptu -> 503 ve 'Veritabanına erişilemiyor.'
    class KopukOturum:
        def execute(self, *a, **k):
            raise OperationalError("SELECT 1", {}, Exception("bağlantı koptu"))

        def close(self):
            pass

    def kopuk_db():
        yield KopukOturum()

    eski = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = kopuk_db
    try:
        hata = client.get("/api/measurements")
    finally:
        app.dependency_overrides[get_db] = eski
    assert hata.status_code == 503
    assert hata.json()["detail"] == "Veritabanına erişilemiyor."


# --------------------------------------------------------------------------- canlı akış
def test_canli_akista_timeout_onceki_degeri_korumaz(client):
    with client.websocket_connect("/ws/live") as ws:
        assert ws.receive_json()["type"] == "snapshot"
        _yaz(client, 1, "14:00:00", 24.6)
        assert ws.receive_json()["reading"]["deger"] == 24.6
        _yaz(client, 2, "14:00:01", 0.0, "TIMEOUT")
        msg = ws.receive_json()["reading"]
        assert msg["deger"] is None
        assert msg["durum"] == "TIMEOUT"
        assert msg["durum_metni"] == "Yankı alınamadı"
        assert msg["ulasma_zamani"]  # değerin yanında gösterilen 'bilgisayara ulaştığı saat'


def test_ilk_baglantida_veri_yok_ise_snapshot_bos(client):
    with client.websocket_connect("/ws/live") as ws:
        snap = ws.receive_json()
        assert snap["latest"] == []
        assert snap["last_message_at"] is None  # arayüz 'İlk ölçüm bekleniyor' gösterir


# --------------------------------------------------------------------------- at-least-once: yeniden teslim
def test_ayni_mesaj_iki_kez_gelirse_tek_kayit(client):
    """RabbitMQ at-least-once teslim: ack gelmeden kopan tüketici yüzünden aynı mesaj tekrar gelir."""
    govde = {"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 42, "deger": 24.6, "durum": "OK"}
    ilk = client.post("/api/measurements/ingest", headers=ADMIN, json=govde)
    ikinci = client.post("/api/measurements/ingest", headers=ADMIN, json=govde)
    assert ilk.status_code == 201
    assert ikinci.status_code == 409
    assert _toplam_olcum(client) == 1


def test_siralama_bozuk_gelen_mesajlar_kaybolmaz(client):
    """Mesajlar sırasız ve tekrarlı gelse bile sonuçta her sira_no tam bir kez bulunur."""
    for sira in [5, 3, 4, 3, 1, 5, 2, 1]:
        client.post(
            "/api/measurements/ingest",
            headers=ADMIN,
            json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": sira, "deger": 20.0 + sira},
        )
    kayitlar = client.get("/api/measurements?limit=500").json()["kayitlar"]
    assert sorted(k["sira_no"] for k in kayitlar) == [1, 2, 3, 4, 5]
