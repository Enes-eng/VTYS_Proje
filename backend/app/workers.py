"""Görev 2: python -m app.workers (yazıcı, alarm ve karantina tüketicileri + outbox yayıncısı)."""
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timezone

import aio_pika
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload

from .config import settings
from .database import SessionLocal
from .messaging import ALARM_KEY, QUARANTINE_KEY, alarm_event, declare_topology, enqueue
from .models import Cihaz, GidenMesaj, KarantinaKaydi, Olcum, Sensor
from .schemas import OlcumIngest
from .services import evaluate_measurement_rules, ingest_measurement

logger = logging.getLogger("sensor_workers")


def decode_object(body: bytes) -> dict:
    def reject_constant(value):
        raise ValueError(f"Sonlu olmayan JSON sayısı: {value}")
    data = json.loads(body.decode("utf-8"), parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("Mesaj gövdesi bir JSON nesnesi olmalıdır.")
    return data


def quarantine_event(body: bytes, reason: str, source: str, session_factory=SessionLocal) -> None:
    """Karantina mesajı kalıcı outbox'a yazılmadan giriş mesajı onaylanmaz."""
    with session_factory() as db:
        enqueue(db, QUARANTINE_KEY, {
            "ham_veri": body.decode("utf-8", errors="replace"),
            "hata_nedeni": reason, "kaynak_kuyruk": source,
        })
        db.commit()


def write_reading(body: bytes, message_id: str | None = None, *, session_factory=SessionLocal) -> None:
    """Ölçüm + canlı/alarm olayı aynı transaction'da kaydedilir."""
    try:
        payload = OlcumIngest.model_validate(decode_object(body))
        with session_factory() as db:
            existing = db.execute(
                select(Olcum.olcum_id).join(Sensor).join(Cihaz).where(
                    Cihaz.cihaz_kodu == payload.cihaz_kodu, Sensor.sensor_kodu == payload.sensor_kodu,
                    Olcum.oturum_id == payload.oturum_id, Olcum.sira_no == payload.sira_no,
                )
            ).scalar_one_or_none()
            if existing is not None:
                return  # COMMIT sonrası ACK kaybolduysa tekrar teslim güvenle onaylanır.
            ingest_measurement(db, payload, commit=False, evaluate_rules=False)
            db.commit()
    except (ValueError, UnicodeError) as exc:
        quarantine_event(body, str(exc), settings.rabbitmq_writer_queue, session_factory)
    except IntegrityError:
        # Yalnızca gerçekten aynı ölçümün yarışını mükerrer kabul et; diğer hataları yutma.
        with session_factory() as db:
            exists = db.execute(select(Olcum.olcum_id).join(Sensor).join(Cihaz).where(
                Cihaz.cihaz_kodu == payload.cihaz_kodu, Sensor.sensor_kodu == payload.sensor_kodu,
                Olcum.oturum_id == payload.oturum_id, Olcum.sira_no == payload.sira_no,
            )).scalar_one_or_none()
        if exists is None:
            raise


def check_alarm(body: bytes, message_id: str | None = None, *, session_factory=SessionLocal) -> None:
    try:
        data = decode_object(body)
        measurement_id = data.get("olcum_id")
        if type(measurement_id) is not int or measurement_id <= 0:
            raise ValueError("Alarm kontrolü için pozitif olcum_id gereklidir.")
        with session_factory() as db:
            o = db.execute(select(Olcum).where(Olcum.olcum_id == measurement_id)
                .options(joinedload(Olcum.sensor).joinedload(Sensor.cihaz))
                .with_for_update(of=Olcum)).scalar_one_or_none()
            if o is None:
                raise ValueError(f"Kaydedilmiş ölçüm bulunamadı: {measurement_id}")
            for alarm in evaluate_measurement_rules(db, o, o.sensor):
                enqueue(db, ALARM_KEY, alarm_event(alarm, o.sensor))
            db.commit()
    except (ValueError, UnicodeError) as exc:
        quarantine_event(body, str(exc), settings.rabbitmq_alarm_queue, session_factory)


def save_quarantine(body: bytes, message_id: str | None = None, *, session_factory=SessionLocal) -> None:
    # Publisher message_id göndermese de aynı teslimi iki kez kaydetme.
    identity = message_id if message_id and len(message_id) <= 64 else hashlib.sha256(body).hexdigest()
    try:
        data = decode_object(body)
    except (ValueError, UnicodeError):
        data = {}
    raw = data.get("ham_veri")
    reason = data.get("hata_nedeni")
    source = data.get("kaynak_kuyruk")
    try:
        with session_factory() as db:
            if db.execute(select(KarantinaKaydi.karantina_id).where(
                KarantinaKaydi.mesaj_kimligi == identity,
            )).scalar_one_or_none() is not None:
                return
            db.add(KarantinaKaydi(
                mesaj_kimligi=identity,
                ham_veri=raw if isinstance(raw, str) else body.decode("utf-8", errors="replace"),
                hata_nedeni=reason if isinstance(reason, str) and reason else "Dead-letter veya bozuk mesaj.",
                kaynak_kuyruk=source[:60] if isinstance(source, str) and source else "karantina",
            ))
            db.commit()
    except IntegrityError:
        with session_factory() as db:
            if db.execute(select(KarantinaKaydi.karantina_id).where(
                KarantinaKaydi.mesaj_kimligi == identity,
            )).scalar_one_or_none() is None:
                raise


async def deliver(message, handler) -> None:
    """İş bitmeden ACK yok; veritabanı kesintisinde mesaj kuyrukta kalır."""
    try:
        await asyncio.to_thread(handler, message.body, message.message_id)
    except SQLAlchemyError:
        logger.exception("Veritabanı işlemi tamamlanamadı; mesaj yeniden teslim edilecek.")
        await message.nack(requeue=True)
        await asyncio.sleep(1)  # Kesintide sıkı yeniden teslim döngüsü oluşturma.
    else:
        await message.ack()


async def consume(queue, handler) -> None:
    async with queue.iterator() as iterator:
        async for message in iterator:
            await deliver(message, handler)


async def publish_pending(exchange, *, session_factory=SessionLocal) -> int:
    """Broker onayı gelmeden outbox satırını gönderildi sayma.

    Birden çok worker varsa SKIP LOCKED aynı satırın eşzamanlı seçilmesini önler.
    Broker onayı sonrası DB commit kaybolursa aynı mesaj_id ile tekrar yayınlanabilir.
    """
    sent = 0
    for _ in range(25):
        with session_factory() as db:
            item = db.execute(select(GidenMesaj).where(GidenMesaj.yayin_zamani.is_(None))
                .order_by(GidenMesaj.olusturulma_zamani, GidenMesaj.mesaj_id)
                .limit(1).with_for_update(skip_locked=True)).scalar_one_or_none()
            if item is None:
                break
            await exchange.publish(aio_pika.Message(
                body=item.govde.encode("utf-8"), message_id=item.mesaj_id,
                content_type="application/json", delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            ), routing_key=item.routing_key, mandatory=True, timeout=5)
            item.yayin_zamani = datetime.now(timezone.utc)
            db.commit()
            sent += 1
    return sent


async def publish_loop(exchange) -> None:
    while True:
        try:
            sent = await publish_pending(exchange)
        except SQLAlchemyError:
            logger.exception("Outbox veritabanına erişemedi; kayıtlar saklanıyor.")
            await asyncio.sleep(3)
        else:
            await asyncio.sleep(0 if sent else 0.5)


async def run_workers() -> None:
    while True:
        tasks = []
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url, timeout=5)
            async with connection:
                channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
                await channel.set_qos(prefetch_count=20)
                exchange, writer, alarms, _, quarantine = await declare_topology(channel)
                logger.info("Yazıcı, alarm, karantina ve outbox hazır.")
                tasks = [asyncio.create_task(coro) for coro in (
                    consume(writer, write_reading), consume(alarms, check_alarm),
                    consume(quarantine, save_quarantine), publish_loop(exchange),
                )]
                await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Tüketici bağlantısı/işlemi kesildi; 5 sn sonra tekrar denenecek.")
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(run_workers())
    except KeyboardInterrupt:
        pass
