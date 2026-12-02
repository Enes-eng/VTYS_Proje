"""Gerçek RabbitMQ + PostgreSQL üzerinden Görev 2 akışı. İzole kuyruk/oturum kullanır."""
import asyncio
import json
from functools import partial
from uuid import uuid4
from unittest.mock import AsyncMock

import aio_pika
import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.live import LiveManager
from app.messaging import declare_topology
from app.models import Alarm, GidenMesaj, KarantinaKaydi, Olcum
from app.workers import check_alarm, consume, deliver, publish_pending, save_quarantine, write_reading

pytestmark = pytest.mark.integration


@pytest.fixture()
def pipeline(pg_engine, monkeypatch):
    token = uuid4().hex
    names = {
        'rabbitmq_exchange': f'test.{token}', 'rabbitmq_writer_queue': f'test.{token}.writer',
        'rabbitmq_alarm_queue': f'test.{token}.alarms', 'rabbitmq_live_queue': f'test.{token}.live',
        'rabbitmq_quarantine_queue': f'test.{token}.quarantine', 'rabbitmq_routing_key': 'islenmis.#',
        'rabbitmq_enabled': True,
    }
    for name, value in names.items():
        monkeypatch.setattr(settings, name, value)
    Session = sessionmaker(bind=pg_engine, expire_on_commit=False, autoflush=False)
    yield Session, token
    with Session() as db:
        ids = list(db.scalars(select(Olcum.olcum_id).where(Olcum.oturum_id.in_([token, token+'-2']))))
        alarm_ids = list(db.scalars(select(Alarm.alarm_id).where(Alarm.olcum_id.in_(ids))))
        for item in db.scalars(select(GidenMesaj)).all():
            event = json.loads(item.govde)
            if token in item.govde or event.get('alarm_id') in alarm_ids:
                db.delete(item)
        db.execute(delete(KarantinaKaydi).where(KarantinaKaydi.ham_veri.contains(token)))
        db.execute(delete(Alarm).where(Alarm.olcum_id.in_(ids)))
        db.execute(delete(Olcum).where(Olcum.olcum_id.in_(ids)))
        db.commit()


async def connection():
    try:
        return await aio_pika.connect_robust(settings.rabbitmq_url, timeout=3)
    except Exception as exc:
        pytest.skip(f'RabbitMQ erişilemiyor: {type(exc).__name__}')


async def wait_until(predicate, timeout=10):
    async def poll():
        while not predicate():
            await asyncio.sleep(0.02)
    await asyncio.wait_for(poll(), timeout)


def payload(token, value=10):
    return json.dumps(dict(cihaz_kodu='ARD01', sensor_kodu='SONAR01', oturum_id=token,
        sira_no=1, cihaz_zamani_ms=1000, deger=value, durum='OK')).encode()


async def cleanup_broker(channel, queues):
    for queue in queues:
        await queue.delete(if_unused=False, if_empty=False)
    await channel.exchange_delete(settings.rabbitmq_exchange)


def test_gercek_yazici_alarm_websocket_karantina_akisi(pipeline):
    Session, token = pipeline

    async def scenario():
        conn = await connection()
        tasks = []
        manager = LiveManager()
        socket = type('Socket', (), {'accept': AsyncMock(), 'send_json': AsyncMock()})()
        await manager.connect_ws(socket)
        async with conn:
            channel = await conn.channel(publisher_confirms=True, on_return_raises=True)
            exchange, writer, alarms, live, quarantine = await declare_topology(channel)
            async def outbox():
                while True:
                    await publish_pending(exchange, session_factory=Session)
                    await asyncio.sleep(0.02)
            try:
                manager.start_consumer()
                await wait_until(lambda: manager.rabbitmq_connected)
                tasks = [asyncio.create_task(coro) for coro in (
                    consume(writer, partial(write_reading, session_factory=Session)),
                    consume(alarms, partial(check_alarm, session_factory=Session)),
                    consume(quarantine, partial(save_quarantine, session_factory=Session)), outbox(),
                )]
                async def send(raw, identity):
                    await exchange.publish(aio_pika.Message(raw, message_id=identity,
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key='sensor.ARD01.SONAR01')
                await send(payload(token), token)
                await send(payload(token), token)  # Tekrar teslim.
                await send(payload(token+'-2'), token+'-2')  # Aynı sıra, yeni açılış.
                await send(('bozuk-'+token).encode(), token+'-bad')
                def complete():
                    messages = [c.args[0] for c in socket.send_json.call_args_list]
                    with Session() as db:
                        bad = db.scalar(select(KarantinaKaydi.karantina_id).where(
                            KarantinaKaydi.ham_veri == 'bozuk-'+token))
                    return (sum(m['type']=='reading' for m in messages)==2
                        and sum(m['type']=='alarm' for m in messages)==2 and bad is not None)
                await wait_until(complete)
                with Session() as db:
                    measurements = db.scalars(select(Olcum).where(Olcum.oturum_id.in_([token, token+'-2']))).all()
                    assert len(measurements) == 2
                    assert len(db.scalars(select(Alarm).where(Alarm.olcum_id.in_([o.olcum_id for o in measurements]))).all()) == 2
                assert manager.latest_by_sensor['ARD01:SONAR01']['oturum_id'] == token+'-2'
            finally:
                for task in tasks: task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                await manager.stop_consumer()
                await cleanup_broker(channel, [writer, alarms, live, quarantine])
    asyncio.run(scenario())


def test_db_commit_sonrasi_ack_kaybolunca_gercek_yeniden_teslim(pipeline):
    Session, token = pipeline

    async def scenario():
        conn = await connection()
        async with conn:
            publisher_channel = await conn.channel(publisher_confirms=True, on_return_raises=True)
            exchange, writer, alarms, live, quarantine = await declare_topology(publisher_channel)
            consumer_channel = await conn.channel()
            consumer_queue = await consumer_channel.declare_queue(writer.name, passive=True)
            try:
                await exchange.publish(aio_pika.Message(payload(token), message_id=token,
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key='sensor.ARD01.SONAR01')
                message = await consumer_queue.get(timeout=5)
                await asyncio.to_thread(write_reading, message.body, message.message_id, session_factory=Session)
                await consumer_channel.close()  # DB commit var, ACK yok.
                async def redelivery():
                    for _ in range(100):
                        message = await writer.get(fail=False)
                        if message is not None: return message
                        await asyncio.sleep(0.02)
                    raise AssertionError('ACK verilmemiş mesaj geri gelmedi')
                replay = await redelivery()
                assert replay.redelivered
                await deliver(replay, partial(write_reading, session_factory=Session))
                with Session() as db:
                    assert len(db.scalars(select(Olcum).where(Olcum.oturum_id==token)).all()) == 1
                    assert len(db.scalars(select(GidenMesaj).where(GidenMesaj.govde.contains(token))).all()) == 1
            finally:
                await cleanup_broker(publisher_channel, [writer, alarms, live, quarantine])
    asyncio.run(scenario())


def test_eszamanli_tuketiciler_tek_olcum_ve_tek_alarm_uretir(pipeline):
    from concurrent.futures import ThreadPoolExecutor
    Session, token = pipeline
    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda _: write_reading(payload(token), session_factory=Session), range(16)))
    with Session() as db:
        measurements = db.scalars(select(Olcum).where(Olcum.oturum_id == token)).all()
        assert len(measurements) == 1
        measurement_id = measurements[0].olcum_id
        assert len(db.scalars(select(GidenMesaj).where(GidenMesaj.govde.contains(token))).all()) == 1
    event = json.dumps({'olcum_id': measurement_id}).encode()
    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda _: check_alarm(event, session_factory=Session), range(16)))
    with Session() as db:
        assert len(db.scalars(select(Alarm).where(Alarm.olcum_id == measurement_id)).all()) == 1
