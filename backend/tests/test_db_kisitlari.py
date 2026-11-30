"""PostgreSQL şema kısıtları ve eşzamanlılık testleri (gerçek veritabanı gerekir).

Ön koşul:  docker compose up -d     (şema + tohum veri otomatik yüklenir)
PostgreSQL'e ulaşılamıyorsa bu dosyadaki testler ATLANIR (hata vermez).

* Kısıt vakaları ``tests/sql/kisit_kontrolleri.sql`` dosyasından okunur; böylece aynı vakalar hem
  psql ile (sunumda gösterim) hem pytest ile koşturulur ve tek bir kaynakta tutulur.
* Her vaka bir SAVEPOINT içinde çalışır ve geri alınır; dış işlem sonunda ROLLBACK yapılır.
* Eşzamanlılık testleri kalıcı COMMIT gerektirdiği için 9_000_000+ aralığındaki sira_no değerlerini
  kullanır ve işi bitince bu kayıtları siler.
"""
import random
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

SQL_DOSYASI = Path(__file__).parent / "sql" / "kisit_kontrolleri.sql"
_VAKA = re.compile(
    r"SELECT pg_temp\.dene\(\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'\s*\);",
    re.DOTALL,
)

# Bilinen açıklar: strict=False -> kapatıldığında test XPASS olur ve xfail işareti kaldırılabilir.
BILINEN_ACIK = {
    "deger = NaN (PostgreSQL NUMERIC NaN kabul eder)": (
        "db/01_schema.sql 'olcum' tablosunda NaN'ı engelleyen CHECK yok; uygulama katmanı "
        "(OlcumIngest allow_inf_nan=False) koruyor. Öneri: CHECK (deger IS NULL OR deger <> 'NaN')."
    ),
}


def vakalari_oku():
    metin = SQL_DOSYASI.read_text(encoding="utf-8")
    vakalar = [tuple(g.replace("''", "'") for g in m.groups()) for m in _VAKA.finditer(metin)]
    assert vakalar, "kisit_kontrolleri.sql içinde vaka bulunamadı"
    return vakalar


VAKALAR = vakalari_oku()


def _sqlstate(exc: DBAPIError) -> str | None:
    orig = exc.orig
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


def _param(v):
    grup, vaka, beklenen, sorgu = v
    marks = []
    if vaka in BILINEN_ACIK:
        marks.append(pytest.mark.xfail(reason=BILINEN_ACIK[vaka], strict=False))
    return pytest.param(*v, id=f"{grup}: {vaka}", marks=marks)


def test_vaka_dosyasi_okunabiliyor():
    assert len(VAKALAR) >= 25


@pytest.fixture()
def kisit_oturumu(pg_engine):
    """Dış işlem + geçici 't' tablosu + mükerrer testi için önceden var olan ölçüm. Sonunda ROLLBACK."""
    with pg_engine.connect() as conn:
        dis = conn.begin()
        conn.execute(text("""
            CREATE TEMP TABLE t AS
            SELECT (SELECT sensor_id FROM sensor WHERE sensor_kodu = 'SONAR01')    AS sonar,
                   (SELECT sensor_id FROM sensor WHERE sensor_kodu = 'DHT11_TEMP') AS temp,
                   (SELECT cihaz_id  FROM cihaz  WHERE cihaz_kodu  = 'ARD01')      AS cihaz
        """))
        conn.execute(text(
            "INSERT INTO olcum (sensor_id, sira_no, ham_deger, deger, durum) "
            "SELECT sonar, 9000001, 20.0, 20.0, 'OK' FROM t"
        ))
        yield conn
        dis.rollback()


@pytest.mark.parametrize("grup,vaka,beklenen,sorgu", [_param(v) for v in VAKALAR])
def test_sema_kisiti(kisit_oturumu, grup, vaka, beklenen, sorgu):
    conn = kisit_oturumu
    sp = conn.begin_nested()
    try:
        conn.execute(text(sorgu))
        sonuc = "KABUL"
    except DBAPIError as exc:
        sonuc = f"RED:{_sqlstate(exc)}"
    finally:
        if sp.is_active:
            sp.rollback()
    assert sonuc == beklenen, f"{grup}/{vaka}: beklenen {beklenen}, gerçekleşen {sonuc}"


# ----------------------------------------------------------------------------- eşzamanlılık
ISCI = 16
DENEME = 25
ANAHTAR = 20  # tüm işçiler yalnızca 20 farklı sira_no için yarışır -> yüksek çakışma


def _temizle(engine, alt, ust):
    with engine.begin() as c:
        c.execute(text("DELETE FROM olcum WHERE sira_no BETWEEN :a AND :u"), {"a": alt, "u": ust})


def _sonar_id(engine):
    with engine.connect() as c:
        return c.execute(text("SELECT sensor_id FROM sensor WHERE sensor_kodu='SONAR01'")).scalar_one()


def test_eszamanli_yazicilar_mukerrer_olusturmaz_on_conflict(pg_engine):
    """Idempotent tüketici deseni: 16 işçi x 25 deneme, 20 anahtar. Sonuçta anahtar başına tek satır."""
    alt, ust = 9_100_000, 9_100_000 + ANAHTAR - 1
    sonar = _sonar_id(pg_engine)
    _temizle(pg_engine, alt, ust)
    hatalar: list[Exception] = []

    def isci(_):
        rng = random.Random()
        for _ in range(DENEME):
            try:
                with pg_engine.begin() as c:
                    c.execute(
                        text("INSERT INTO olcum (sensor_id, sira_no, ham_deger, deger, durum) "
                             "VALUES (:s, :n, 20, 20, 'OK') ON CONFLICT (sensor_id, sira_no) DO NOTHING"),
                        {"s": sonar, "n": rng.randint(alt, ust)},
                    )
            except Exception as exc:  # noqa: BLE001
                hatalar.append(exc)

    try:
        with ThreadPoolExecutor(ISCI) as ex:
            list(ex.map(isci, range(ISCI)))
        with pg_engine.connect() as c:
            satir, benzersiz = c.execute(
                text("SELECT count(*), count(DISTINCT sira_no) FROM olcum WHERE sensor_id=:s AND sira_no BETWEEN :a AND :u"),
                {"s": sonar, "a": alt, "u": ust},
            ).one()
        assert not hatalar, hatalar[:3]
        assert satir == benzersiz
        assert 1 <= satir <= ANAHTAR
    finally:
        _temizle(pg_engine, alt, ust)


def test_eszamanli_duz_insert_yalnizca_unique_hatasi_verir(pg_engine):
    """ON CONFLICT'siz yazıcılar: her çakışma tam olarak UNIQUE ihlali (23505) olur, başka hata olmaz."""
    alt, ust = 9_200_000, 9_200_004
    sonar = _sonar_id(pg_engine)
    _temizle(pg_engine, alt, ust)
    sayac = {"basarili": 0, "unique": 0, "diger": 0}
    kilit = threading.Lock()

    def isci(_):
        rng = random.Random()
        for _ in range(DENEME):
            try:
                with pg_engine.begin() as c:
                    c.execute(
                        text("INSERT INTO olcum (sensor_id, sira_no, deger, durum) VALUES (:s, :n, 20, 'OK')"),
                        {"s": sonar, "n": rng.randint(alt, ust)},
                    )
                anahtar = "basarili"
            except IntegrityError as exc:
                anahtar = "unique" if _sqlstate(exc) == "23505" else "diger"
            except Exception:  # noqa: BLE001
                anahtar = "diger"
            with kilit:
                sayac[anahtar] += 1

    try:
        with ThreadPoolExecutor(ISCI) as ex:
            list(ex.map(isci, range(ISCI)))
        with pg_engine.connect() as c:
            satir = c.execute(
                text("SELECT count(*) FROM olcum WHERE sensor_id=:s AND sira_no BETWEEN :a AND :u"),
                {"s": sonar, "a": alt, "u": ust},
            ).scalar_one()
        assert sayac["diger"] == 0
        assert sayac["basarili"] == satir <= 5
        assert sayac["basarili"] + sayac["unique"] == ISCI * DENEME
    finally:
        _temizle(pg_engine, alt, ust)


def test_eszamanli_alarm_onayi_tek_kazanan(pg_engine):
    """Aynı alarmı 16 oturum aynı anda onaylamaya çalışır; koşullu UPDATE ile yalnızca biri kazanır."""
    sonar = _sonar_id(pg_engine)
    with pg_engine.begin() as c:
        alarm_id = c.execute(
            text("INSERT INTO alarm (sensor_id, seviye, mesaj) VALUES (:s, 'kritik', 'eszamanlilik testi') RETURNING alarm_id"),
            {"s": sonar},
        ).scalar_one()
    kazananlar: list[int] = []
    kilit = threading.Lock()

    def isci(i):
        with pg_engine.begin() as c:
            n = c.execute(
                text("UPDATE alarm SET durum='onaylandi', onaylayan_id=1, onay_zamani=now() "
                     "WHERE alarm_id=:a AND durum='acik'"),
                {"a": alarm_id},
            ).rowcount
        if n == 1:
            with kilit:
                kazananlar.append(i)

    try:
        with ThreadPoolExecutor(ISCI) as ex:
            list(ex.map(isci, range(ISCI)))
        assert len(kazananlar) == 1
        with pg_engine.connect() as c:
            durum, kim = c.execute(
                text("SELECT durum, onaylayan_id FROM alarm WHERE alarm_id=:a"), {"a": alarm_id}
            ).one()
        assert (durum, kim) == ("onaylandi", 1)
    finally:
        with pg_engine.begin() as c:
            c.execute(text("DELETE FROM alarm WHERE alarm_id=:a"), {"a": alarm_id})


def test_servis_alarm_onayi_eszamanli_cagrilarda_tutarli(pg_engine):
    """services.acknowledge_alarm paralel çağrılarda hata vermemeli ve alarm 'onaylandi' kalmalı."""
    from sqlalchemy.orm import sessionmaker

    from app.models import Kullanici
    from app.services import acknowledge_alarm

    Session = sessionmaker(bind=pg_engine, expire_on_commit=False)
    sonar = _sonar_id(pg_engine)
    with pg_engine.begin() as c:
        alarm_id = c.execute(
            text("INSERT INTO alarm (sensor_id, seviye, mesaj) VALUES (:s, 'kritik', 'servis testi') RETURNING alarm_id"),
            {"s": sonar},
        ).scalar_one()
    hatalar: list[Exception] = []

    def isci(_):
        try:
            with Session() as db:
                user = db.get(Kullanici, 1)
                acknowledge_alarm(db, alarm_id, user, "eşzamanlı onay")
        except Exception as exc:  # noqa: BLE001
            hatalar.append(exc)

    try:
        with ThreadPoolExecutor(ISCI) as ex:
            list(ex.map(isci, range(ISCI)))
        assert not hatalar, hatalar[:3]
        with pg_engine.connect() as c:
            durum, kim = c.execute(
                text("SELECT durum, onaylayan_id FROM alarm WHERE alarm_id=:a"), {"a": alarm_id}
            ).one()
        assert durum == "onaylandi" and kim == 1
    finally:
        with pg_engine.begin() as c:
            c.execute(text("DELETE FROM alarm WHERE alarm_id=:a"), {"a": alarm_id})
