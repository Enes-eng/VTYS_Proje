"""Kuyruk sözleşmesi ve transaction ile birlikte saklanan çıkış mesajları."""
import json
from datetime import timezone

import aio_pika
from sqlalchemy.orm import Session

from .config import settings
from .models import Alarm, GidenMesaj, Olcum, Sensor

READING_KEY = "islenmis.olcum"
ALARM_KEY = "islenmis.alarm"
QUARANTINE_KEY = "karantina.ham"


def enqueue(db: Session, routing_key: str, payload: dict) -> GidenMesaj:
    """commit yapmaz: iş kaydı ve mesaj ya birlikte saklanır ya birlikte geri alınır."""
    item = GidenMesaj(routing_key=routing_key, govde=json.dumps(payload, ensure_ascii=False, allow_nan=False))
    db.add(item)
    return item


def reading_event(o: Olcum, sensor: Sensor) -> dict:
    zaman = o.olcum_zamani
    if zaman.tzinfo is None:  # SQLite demo zaman dilimini korumaz.
        zaman = zaman.replace(tzinfo=timezone.utc)
    return {
        "type": "reading", "olcum_id": o.olcum_id, "sensor_id": sensor.sensor_id,
        "cihaz_kodu": sensor.cihaz.cihaz_kodu, "sensor_kodu": sensor.sensor_kodu,
        "sensor_adi": sensor.sensor_adi, "olcum_buyuklugu": sensor.olcum_buyuklugu,
        "birim": sensor.birim, "oturum_id": o.oturum_id, "sira_no": o.sira_no,
        "cihaz_zamani_ms": o.cihaz_zamani_ms,
        "deger": float(o.deger) if o.deger is not None else None,
        "durum": o.durum, "olcum_zamani": zaman.isoformat(),
    }


def alarm_event(a: Alarm, sensor: Sensor) -> dict:
    zaman = a.tetiklenme_zamani
    if zaman.tzinfo is None:
        zaman = zaman.replace(tzinfo=timezone.utc)
    return {
        "type": "alarm", "alarm_id": a.alarm_id, "sensor_id": sensor.sensor_id,
        "sensor_adi": sensor.sensor_adi, "cihaz_kodu": sensor.cihaz.cihaz_kodu,
        "seviye": a.seviye, "mesaj": a.mesaj, "durum": a.durum,
        "tetiklenme_zamani": zaman.isoformat(),
    }


async def declare_topology(channel):
    """Tüm kalıcı kuyrukları tüketici başlamadan bağlar; yayınlar kuyruksuz kalmaz."""
    exchange = await channel.declare_exchange(settings.rabbitmq_exchange, aio_pika.ExchangeType.TOPIC, durable=True)
    dead_letter = {
        "x-dead-letter-exchange": settings.rabbitmq_exchange,
        "x-dead-letter-routing-key": QUARANTINE_KEY,
    }
    writer = await channel.declare_queue(settings.rabbitmq_writer_queue, durable=True, arguments=dead_letter)
    alarms = await channel.declare_queue(settings.rabbitmq_alarm_queue, durable=True, arguments=dead_letter)
    live = await channel.declare_queue(settings.rabbitmq_live_queue, durable=True)
    quarantine = await channel.declare_queue(settings.rabbitmq_quarantine_queue, durable=True)
    await writer.bind(exchange, routing_key="sensor.#")
    await alarms.bind(exchange, routing_key=READING_KEY)
    await live.bind(exchange, routing_key=settings.rabbitmq_routing_key)
    await quarantine.bind(exchange, routing_key="karantina.#")
    # Eski sürümün kalıcı binding'i yükseltmeden sonra ham veriyi ekrana kaçırmasın.
    await live.unbind(exchange, routing_key="sensor.#")
    return exchange, writer, alarms, live, quarantine
