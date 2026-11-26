import os
import tempfile
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["RABBITMQ_ENABLED"] = "false"

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed_db import ensure_seed_data  # noqa: E402


@pytest.fixture()
def client():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    Base.metadata.create_all(bind=test_engine)
    with TestingSessionLocal() as db:
        ensure_seed_data(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    test_engine.dispose()
    if os.path.exists(db_path):
        os.remove(db_path)


def test_seed_and_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["database_connected"] is True

    sensors = client.get("/api/sensors").json()
    assert len(sensors) == 4
    codes = {s["sensor_kodu"] for s in sensors}
    assert {"SONAR01", "DHT11_TEMP", "DHT11_HUM", "LDR01"} == codes


def test_measurement_ingest_timeout_avg_and_duplicate(client: TestClient):
    # Admin user_id = 1
    headers = {"X-User-Id": "1"}

    # 1) Geçerli ölçüm (20.0 cm)
    r1 = client.post(
        "/api/measurements/ingest",
        headers=headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 1, "deger": 20.0, "durum": "OK"},
    )
    assert r1.status_code == 201
    assert r1.json()["deger"] == 20.0

    # 2) Başarısız ölçüm (TIMEOUT -> değer None olmalı, ortalamayı bozmamalı)
    r2 = client.post(
        "/api/measurements/ingest",
        headers=headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 2, "deger": 0.0, "durum": "TIMEOUT"},
    )
    assert r2.status_code == 201
    assert r2.json()["deger"] is None
    assert r2.json()["durum_metni"] == "Yankı alınamadı"

    # 3) İkinci geçerli ölçüm (30.0 cm)
    r3 = client.post(
        "/api/measurements/ingest",
        headers=headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 3, "deger": 30.0, "durum": "OK"},
    )
    assert r3.status_code == 201

    # 4) Mükerrer sira_no engellenmeli (409)
    dup = client.post(
        "/api/measurements/ingest",
        headers=headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 1, "deger": 25.0, "durum": "OK"},
    )
    assert dup.status_code == 409

    # Özet ortalama 25.0 olmalı (TIMEOUT 0 olarak dahil edilmemeli)
    sonar_id = r1.json()["sensor_id"]
    summary = client.get(f"/api/measurements/summary?sensor_id={sonar_id}").json()
    assert len(summary) == 1
    assert summary[0]["toplam_deneme"] == 3
    assert summary[0]["basarili_sayisi"] == 2
    assert summary[0]["basarisiz_sayisi"] == 1
    assert summary[0]["ortalama"] == 25.0


def test_alarm_trigger_and_ack_and_roles(client: TestClient):
    admin_headers = {"X-User-Id": "1"}
    operator_headers = {"X-User-Id": "2"}
    viewer_headers = {"X-User-Id": "3"}

    # İzleyici rolü ölçüm veya cihaz ekleyemez (403)
    forbidden = client.post(
        "/api/devices",
        headers=viewer_headers,
        json={"cihaz_kodu": "ARD99", "cihaz_adi": "Test", "model": "Uno", "durum": "aktif"},
    )
    assert forbidden.status_code == 403

    # Operatör cihaz ekleyemez (sadece admin)
    op_dev = client.post(
        "/api/devices",
        headers=operator_headers,
        json={"cihaz_kodu": "ARD99", "cihaz_adi": "Test", "model": "Uno", "durum": "aktif"},
    )
    assert op_dev.status_code == 403

    # HC-SR04 < 15 cm kuralını tetikleyen ölçüm (10.0 cm)
    ing = client.post(
        "/api/measurements/ingest",
        headers=admin_headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 100, "deger": 10.0, "durum": "OK"},
    )
    assert ing.status_code == 201

    alarms = client.get("/api/alarms?durum=acik").json()
    assert len(alarms) == 1
    alarm_id = alarms[0]["alarm_id"]

    # Operatör alarmı onaylayabilmeli
    ack = client.post(
        f"/api/alarms/{alarm_id}/ack",
        headers=operator_headers,
        json={"onay_notu": "Sensör önü temizlendi"},
    )
    assert ack.status_code == 200
    assert ack.json()["durum"] == "onaylandi"
    assert ack.json()["onay_notu"] == "Sensör önü temizlendi"


def test_calibration_and_quarantine_reprocess(client: TestClient):
    headers = {"X-User-Id": "1"}
    sensors = client.get("/api/sensors").json()
    sonar = next(s for s in sensors if s["sensor_kodu"] == "SONAR01")

    # Kalibrasyon tanımla: carpan=1.0, ofset=2.5
    cal = client.post(
        "/api/calibrations",
        headers=headers,
        json={"sensor_id": sonar["sensor_id"], "carpan": 1.0, "ofset": 2.5, "notlar": "Test ofseti"},
    )
    assert cal.status_code == 201

    ing = client.post(
        "/api/measurements/ingest",
        headers=headers,
        json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 200, "deger": 20.0, "durum": "OK"},
    )
    assert ing.status_code == 201
    assert ing.json()["ham_deger"] == 20.0
    assert ing.json()["deger"] == 22.5

    # Bozuk CSV satırı karantinaya düşmeli
    bad = client.post(
        "/api/measurements/ingest-raw",
        headers=headers,
        json={"ham_satir": "ARD01,SONAR01,201,12345,BOZUK,OK"},
    )
    assert bad.status_code == 422

    q_list = client.get("/api/quarantine?durum=bekliyor").json()
    assert len(q_list) == 1
    qid = q_list[0]["karantina_id"]

    # Karantina kaydını düzeltip yeniden işle
    reproc = client.post(
        f"/api/quarantine/{qid}/reprocess",
        headers=headers,
        json={"duzeltilmis_veri": "ARD01,SONAR01,201,12345,25.0,OK"},
    )
    assert reproc.status_code == 200
    assert reproc.json()["durum"] == "yeniden_islendi"


def test_websocket_live_snapshot_and_broadcast(client: TestClient):
    headers = {"X-User-Id": "1"}
    with client.websocket_connect("/ws/live") as ws:
        snapshot = ws.receive_json()
        assert snapshot["type"] == "snapshot"

        client.post(
            "/api/measurements/ingest",
            headers=headers,
            json={"cihaz_kodu": "ARD01", "sensor_kodu": "SONAR01", "sira_no": 300, "deger": 24.6, "durum": "OK"},
        )
        msg = ws.receive_json()
        assert msg["type"] == "reading"
        assert msg["reading"]["deger"] == 24.6
        assert msg["reading"]["sensor_kodu"] == "SONAR01"
