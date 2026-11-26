import asyncio
import json
import logging
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

import aio_pika
from fastapi import WebSocket

from .config import settings

logger = logging.getLogger("sensor_api.live")


def format_durum_metni(durum: str) -> str:
    """Ölçüm durumunu kullanıcı dostu Türkçe metne çevirir."""
    if durum == "OK":
        return "Başarılı"
    if durum == "TIMEOUT":
        return "Yankı alınamadı"
    return "Hatalı veri"


class LiveManager:
    """RabbitMQ 'canli_panel' kuyruğunu tüketen ve WebSocket istemcilerine anlık veri dağıtan yönetici."""

    def __init__(self) -> None:
        self.connections: set[WebSocket] = set()
        self.latest_by_sensor: dict[str, dict[str, Any]] = {}
        self.history_by_sensor: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=60))
        self.last_message_at: datetime | None = None
        self.rabbitmq_connected: bool = False
        self.rabbitmq_error: str | None = None
        self._consumer_task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    async def connect_ws(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.connections.add(websocket)
        await websocket.send_json(
            {
                "type": "snapshot",
                "rabbitmq_connected": self.rabbitmq_connected,
                "last_message_at": self.last_message_at.isoformat() if self.last_message_at else None,
                "latest": list(self.latest_by_sensor.values()),
                "history": {k: list(v) for k, v in self.history_by_sensor.items()},
            }
        )

    def disconnect_ws(self, websocket: WebSocket) -> None:
        self.connections.discard(websocket)

    async def publish_reading(self, payload: dict[str, Any]) -> None:
        """Yeni bir sensör okumasını belleğe alır ve tüm WebSocket istemcilerine yayınlar."""
        cihaz_kodu = str(payload.get("cihaz_kodu", "ARD01"))
        sensor_kodu = str(payload.get("sensor_kodu", "BILINMIYOR"))
        key = f"{cihaz_kodu}:{sensor_kodu}"

        durum = str(payload.get("durum", "OK")).upper()
        deger = payload.get("deger")
        if durum != "OK":
            deger = None

        now_iso = datetime.now(timezone.utc).isoformat()
        olcum_zamani = payload.get("olcum_zamani") or now_iso

        normalized = {
            "key": key,
            "sensor_id": payload.get("sensor_id"),
            "cihaz_kodu": cihaz_kodu,
            "sensor_kodu": sensor_kodu,
            "sensor_adi": payload.get("sensor_adi") or sensor_kodu,
            "olcum_buyuklugu": payload.get("olcum_buyuklugu") or "",
            "birim": payload.get("birim") or "",
            "sira_no": payload.get("sira_no"),
            "deger": deger,
            "durum": durum,
            "durum_metni": format_durum_metni(durum),
            "olcum_zamani": olcum_zamani,
            "ulasma_zamani": now_iso,
        }

        self.latest_by_sensor[key] = normalized
        self.history_by_sensor[key].append(normalized)
        self.last_message_at = datetime.now(timezone.utc)

        message = {
            "type": "reading",
            "reading": normalized,
            "last_message_at": self.last_message_at.isoformat(),
        }

        stale: list[WebSocket] = []
        for ws in list(self.connections):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.connections.discard(ws)

    async def publish_alarm(self, alarm_payload: dict[str, Any]) -> None:
        """Tetiklenen yeni alarmı canlı istemcilere bildirir."""
        message = {"type": "alarm", "alarm": alarm_payload}
        stale: list[WebSocket] = []
        for ws in list(self.connections):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.connections.discard(ws)

    def start_consumer(self) -> None:
        if not settings.rabbitmq_enabled:
            self.rabbitmq_connected = False
            self.rabbitmq_error = "RabbitMQ tüketicisi devre dışı bırakıldı."
            return
        if self._consumer_task is None or self._consumer_task.done():
            self._stop_event.clear()
            self._consumer_task = asyncio.create_task(self._consume_loop())

    async def stop_consumer(self) -> None:
        self._stop_event.set()
        if self._consumer_task and not self._consumer_task.done():
            self._consumer_task.cancel()
            try:
                await self._consumer_task
            except asyncio.CancelledError:
                pass
        self.rabbitmq_connected = False

    async def _consume_loop(self) -> None:
        """RabbitMQ 'canli_panel' kuyruğuna bağlanır, koparsa yeniden dener."""
        while not self._stop_event.is_set():
            connection = None
            try:
                connection = await aio_pika.connect_robust(settings.rabbitmq_url, timeout=5)
                async with connection:
                    channel = await connection.channel()
                    await channel.set_qos(prefetch_count=50)

                    exchange = await channel.declare_exchange(
                        settings.rabbitmq_exchange,
                        aio_pika.ExchangeType.TOPIC,
                        durable=True,
                    )
                    queue = await channel.declare_queue(settings.rabbitmq_live_queue, durable=True)
                    await queue.bind(exchange, routing_key=settings.rabbitmq_routing_key)

                    self.rabbitmq_connected = True
                    self.rabbitmq_error = None
                    logger.info("RabbitMQ '%s' kuyruğuna bağlanıldı.", settings.rabbitmq_live_queue)

                    async with queue.iterator() as queue_iter:
                        async for message in queue_iter:
                            if self._stop_event.is_set():
                                break
                            async with message.process(requeue=False):
                                try:
                                    data = json.loads(message.body.decode("utf-8"))
                                    if isinstance(data, dict):
                                        await self.publish_reading(data)
                                except Exception as exc:
                                    logger.warning("Canlı panel mesajı ayrıştırılamadı: %s", exc)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.rabbitmq_connected = False
                self.rabbitmq_error = str(exc)
                logger.warning("RabbitMQ bağlantısı bekleniyor (%s). 5 sn sonra tekrar denenecek.", exc)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    continue


live_manager = LiveManager()
