"""Görev 2 güvenilir akış testleri: oturum, tekrar teslim, outbox ve karantina."""
import asyncio
import json
from functools import partial
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.live import LiveManager
from app.messaging import READING_KEY
from app.models import Alarm, GidenMesaj, KarantinaKaydi, Olcum
from app.workers import check_alarm, deliver, publish_pending, save_quarantine, write_reading


def body(**changes):
    data = dict(cihaz_kodu='ARD01', sensor_kodu='SONAR01', oturum_id='oturum-1',
                sira_no=1, cihaz_zamani_ms=1000, deger=10.0, durum='OK')
    data.update(changes)
    return json.dumps(data).encode()


def count(Session, model):
    with Session() as db:
        return db.scalar(select(func.count()).select_from(model))


def pending(Session):
    with Session() as db:
        return db.scalars(select(GidenMesaj).order_by(GidenMesaj.olusturulma_zamani)).all()


def test_yeni_oturum_kabul_ayni_teslim_tek_kayit(client):
    Session = client.session_factory
    write_reading(body(), session_factory=Session)
    write_reading(body(), session_factory=Session)
    write_reading(body(oturum_id='oturum-2'), session_factory=Session)
    assert count(Session, Olcum) == 2
    assert count(Session, GidenMesaj) == 2
    assert count(Session, Alarm) == 0  # Yazıcı alarm tüketicisinin işini yapmaz.
    assert all(o.routing_key == READING_KEY for o in pending(Session))


def test_alarm_tekrar_teslimde_cogalmaz_timeout_alarm_uretmez(client):
    Session = client.session_factory
    write_reading(body(), session_factory=Session)
    event = pending(Session)[0].govde.encode()
    check_alarm(event, session_factory=Session)
    check_alarm(event, session_factory=Session)
    assert count(Session, Alarm) == 1
    assert count(Session, GidenMesaj) == 2  # Tek reading + tek alarm.
    write_reading(body(sira_no=2, durum='TIMEOUT', deger=0), session_factory=Session)
    events = [e for e in pending(Session) if e.routing_key == READING_KEY]
    timeout = next(e for e in events if json.loads(e.govde)['sira_no'] == 2)
    check_alarm(timeout.govde.encode(), session_factory=Session)
    assert count(Session, Alarm) == 1
    assert json.loads(timeout.govde)['deger'] is None


@pytest.mark.parametrize('bad', [b'not-json', b'[]', b'\xff', body(deger=1e100), body(sensor_kodu='OLMAYAN'), body(deger=900)])
def test_gecersiz_mesaj_kalici_karantinaya_gider(client, bad):
    Session = client.session_factory
    write_reading(bad, session_factory=Session)
    assert count(Session, Olcum) == 0
    event = pending(Session)[0]
    assert event.routing_key == 'karantina.ham'
    assert json.loads(event.govde)['hata_nedeni']
    save_quarantine(event.govde.encode(), event.mesaj_id, session_factory=Session)
    save_quarantine(event.govde.encode(), event.mesaj_id, session_factory=Session)
    assert count(Session, KarantinaKaydi) == 1


def test_publisher_karantinasi_ve_ham_dead_letter_kaydedilir(client):
    Session = client.session_factory
    external = json.dumps({'ham_veri':'BOZUK CSV', 'hata_nedeni':'6 alan bekleniyor'}).encode()
    save_quarantine(external, session_factory=Session)
    save_quarantine(external, session_factory=Session)
    save_quarantine(b'\xff', session_factory=Session)
    assert count(Session, KarantinaKaydi) == 2


def test_broker_onayi_olmadan_outbox_gonderildi_sayilmaz(client):
    Session = client.session_factory
    write_reading(body(), session_factory=Session)
    exchange = type('Exchange', (), {})()
    exchange.publish = AsyncMock(side_effect=ConnectionError('broker koptu'))
    with pytest.raises(ConnectionError):
        asyncio.run(publish_pending(exchange, session_factory=Session))
    assert pending(Session)[0].yayin_zamani is None
    exchange.publish.side_effect = None
    assert asyncio.run(publish_pending(exchange, session_factory=Session)) == 1
    assert pending(Session)[0].yayin_zamani is not None


def test_broker_onayi_sonrasi_db_koparsa_ayni_mesaj_kimligiyle_yeniden_yayin(client, monkeypatch):
    Session = client.session_factory
    write_reading(body(), session_factory=Session)
    exchange = type('Exchange', (), {'publish': AsyncMock()})()
    original = Session.class_.commit
    with monkeypatch.context() as patch:
        patch.setattr(Session.class_, 'commit', lambda self: (_ for _ in ()).throw(
            OperationalError('COMMIT', {}, Exception('commit kayboldu'))))
        with pytest.raises(OperationalError):
            asyncio.run(publish_pending(exchange, session_factory=Session))
    assert Session.class_.commit == original
    assert pending(Session)[0].yayin_zamani is None
    asyncio.run(publish_pending(exchange, session_factory=Session))
    assert exchange.publish.call_args_list[0].args[0].message_id == exchange.publish.call_args_list[1].args[0].message_id


def test_db_hatasinda_ack_yok_yeniden_teslim_istenir(client, monkeypatch):
    Session = client.session_factory
    message = type('Message', (), dict(body=body(), message_id='m1', ack=AsyncMock(), nack=AsyncMock()))()
    with monkeypatch.context() as patch:
        patch.setattr(Session.class_, 'commit', lambda self: (_ for _ in ()).throw(
            OperationalError('COMMIT', {}, Exception('db koptu'))))
        patch.setattr('app.workers.asyncio.sleep', AsyncMock())
        asyncio.run(deliver(message, partial(write_reading, session_factory=Session)))
    message.ack.assert_not_awaited()
    message.nack.assert_awaited_once_with(requeue=True)
    assert count(Session, Olcum) == count(Session, GidenMesaj) == 0
    asyncio.run(deliver(message, partial(write_reading, session_factory=Session)))
    message.ack.assert_awaited_once()
    assert count(Session, Olcum) == count(Session, GidenMesaj) == 1


def test_karantina_yeniden_isleme_tek_transaction(client, monkeypatch):
    Session = client.session_factory
    with Session() as db:
        item = KarantinaKaydi(ham_veri='bozuk', hata_nedeni='test')
        db.add(item)
        db.commit()
        identity = item.karantina_id
    with monkeypatch.context() as patch:
        patch.setattr(Session.class_, 'commit', lambda self: (_ for _ in ()).throw(
            OperationalError('COMMIT', {}, Exception('db koptu'))))
        response = client.post(f'/api/quarantine/{identity}/reprocess', headers={'X-User-Id':'1'},
                               json={'duzeltilmis_veri':body().decode()})
    assert response.status_code == 503
    assert count(Session, Olcum) == count(Session, GidenMesaj) == 0
    response = client.post(f'/api/quarantine/{identity}/reprocess', headers={'X-User-Id':'1'},
                           json={'duzeltilmis_veri':body().decode()})
    assert response.status_code == 200
    assert response.json()['durum'] == 'yeniden_islendi'
    assert count(Session, Olcum) == 1


def test_canli_akista_tekrar_ve_gecikmis_mesaj_guncel_degeri_bozmaz():
    async def scenario():
        manager = LiveManager()
        base = dict(cihaz_kodu='ARD01', sensor_kodu='SONAR01', durum='OK', deger=10)
        await manager.publish_reading(dict(base, olcum_id=2, sira_no=2, olcum_zamani='2026-11-30T15:00:02Z'))
        await manager.publish_reading(dict(base, olcum_id=2, sira_no=2, olcum_zamani='2026-11-30T15:00:02Z'))
        await manager.publish_reading(dict(base, olcum_id=1, sira_no=1, olcum_zamani='2026-11-30T15:00:01Z'))
        await manager.publish_reading(dict(base, olcum_id=1, sira_no=1, olcum_zamani='2026-11-30T15:00:02Z'))
        assert manager.latest_by_sensor['ARD01:SONAR01']['sira_no'] == 2
        assert len(manager.history_by_sensor['ARD01:SONAR01']) == 1
    asyncio.run(scenario())
