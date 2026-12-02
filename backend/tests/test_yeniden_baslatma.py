"""RabbitMQ kayıpsız yeniden başlatma / teslim garantisi testleri (entegrasyon).

Ön koşul:  docker compose up -d
RabbitMQ'ya ulaşılamıyorsa testler ATLANIR. Broker yeniden başlatma testi ayrıca 'docker' CLI ister.

Bu testler, projenin dayandığı RabbitMQ sözleşmesini kanıtlar (durable kuyruk + kalıcı mesaj + elle ack +
dead-letter). Test kendi geçici kuyruklarını kullanır; gerçek 'canli_panel' vb. kuyruklara dokunmaz.
Tüketici ekibi gerçek kuyruk adlarını sabitlediğinde aynı kalıplar onlara uyarlanabilir.
"""
import asyncio
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

aio_pika = pytest.importorskip("aio_pika")

from app.config import settings  # noqa: E402

pytestmark = pytest.mark.integration
COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"
MESAJ_SAYISI = 200


def run(coro):
    return asyncio.run(coro)


async def baglan(bekle_sn: float = 3):
    return await aio_pika.connect_robust(settings.rabbitmq_url, timeout=bekle_sn)


@pytest.fixture(scope="module", autouse=True)
def rabbit_var():
    async def dene():
        c = await baglan()
        await c.close()

    try:
        run(dene())
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"RabbitMQ'ya ulaşılamadı ({type(exc).__name__}); 'docker compose up -d' çalıştırın.")


@pytest.fixture()
def kuyruk_adi():
    ad = f"test.{uuid.uuid4().hex[:8]}"
    yield ad
    async def sil():
        c = await baglan()
        ch = await c.channel()
        for n in (ad, ad + ".dlq"):
            try:
                await ch.queue_delete(n)
            except Exception:  # noqa: BLE001
                ch = await c.channel()
        await c.close()
    try:
        run(sil())
    except Exception:  # noqa: BLE001
        pass


async def kuyruk_ac(ch, ad, **arguments):
    return await ch.declare_queue(ad, durable=True, arguments=arguments or None)


async def yayinla(ch, ad, adet):
    for i in range(adet):
        await ch.default_exchange.publish(
            aio_pika.Message(f"mesaj-{i}".encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key=ad,
        )


# --------------------------------------------------------------------------- 1) broker yeniden başlar
@pytest.mark.parametrize(
    "komut",
    [["restart", "rabbitmq"], ["up", "-d", "--force-recreate", "rabbitmq"]],
    ids=["restart (aynı konteyner)", "force-recreate (konteyner yeniden yaratılır)"],
)
def test_broker_yeniden_baslayinca_kalici_mesajlar_kaybolmaz(kuyruk_adi, komut):
    """İkinci vaka, docker-compose.yml'deki 'rabbit_data' volume'u ve sabit 'hostname' olmadan KALIR."""
    if shutil.which("docker") is None:
        pytest.skip("docker CLI yok")

    async def once():
        c = await baglan()
        ch = await c.channel(publisher_confirms=True)
        await kuyruk_ac(ch, kuyruk_adi)
        await yayinla(ch, kuyruk_adi, MESAJ_SAYISI)
        await c.close()

    run(once())

    sonuc = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE), *komut],
        capture_output=True, text=True, timeout=180,
    )
    if sonuc.returncode != 0:
        pytest.skip(f"docker compose komutu başarısız: {sonuc.stderr.strip()[:200]}")

    async def sonra():
        son_hata = None
        for _ in range(60):  # broker ayağa kalkana kadar bekle (en fazla ~60 sn)
            try:
                c = await baglan()
                break
            except Exception as exc:  # noqa: BLE001
                son_hata = exc
                await asyncio.sleep(1)
        else:
            raise AssertionError(f"RabbitMQ yeniden başlamadı: {son_hata}")
        ch = await c.channel()
        q = await ch.declare_queue(kuyruk_adi, passive=True)  # kuyruk durable: hâlâ var olmalı
        sayi = q.declaration_result.message_count
        alinan = []
        while True:
            m = await q.get(fail=False)
            if m is None:
                break
            alinan.append(m.body.decode())
            await m.ack()
        await c.close()
        return sayi, alinan

    sayi, alinan = run(sonra())
    assert sayi == MESAJ_SAYISI
    assert sorted(alinan) == sorted(f"mesaj-{i}" for i in range(MESAJ_SAYISI))


# --------------------------------------------------------------------------- 2) tüketici ack vermeden çöker
def test_ack_edilmemis_mesaj_tuketici_dusunce_yeniden_teslim_edilir(kuyruk_adi):
    async def senaryo():
        c1 = await baglan()
        ch1 = await c1.channel()
        q1 = await kuyruk_ac(ch1, kuyruk_adi)
        await yayinla(ch1, kuyruk_adi, 10)
        alinan = [await q1.get(timeout=5) for _ in range(10)]  # alındı ama ACK YOK
        assert all(not m.redelivered for m in alinan)
        await c1.close()  # tüketici çöktü

        c2 = await baglan()
        ch2 = await c2.channel()
        q2 = await ch2.declare_queue(kuyruk_adi, passive=True)
        tekrar = []
        while (m := await q2.get(fail=False)) is not None:
            tekrar.append((m.body.decode(), m.redelivered))
            await m.ack()
        await c2.close()
        return tekrar

    tekrar = run(senaryo())
    assert len(tekrar) == 10  # hiçbiri kaybolmadı
    assert all(red for _, red in tekrar)  # hepsi 'redelivered' bayrağıyla geldi


def test_ack_edilen_mesaj_tekrar_gelmez(kuyruk_adi):
    async def senaryo():
        c = await baglan()
        ch = await c.channel()
        q = await kuyruk_ac(ch, kuyruk_adi)
        await yayinla(ch, kuyruk_adi, 5)
        for _ in range(5):
            m = await q.get(timeout=5)
            await m.ack()
        await c.close()
        c2 = await baglan()
        ch2 = await c2.channel()
        q2 = await ch2.declare_queue(kuyruk_adi, passive=True)
        kalan = q2.declaration_result.message_count
        await c2.close()
        return kalan

    assert run(senaryo()) == 0


# --------------------------------------------------------------------------- 3) bozuk mesaj -> karantina (DLQ)
def test_reddedilen_mesaj_dead_letter_kuyruguna_gider(kuyruk_adi):
    dlq = kuyruk_adi + ".dlq"

    async def senaryo():
        c = await baglan()
        ch = await c.channel()
        karantina = await kuyruk_ac(ch, dlq)
        q = await kuyruk_ac(
            ch, kuyruk_adi,
            **{"x-dead-letter-exchange": "", "x-dead-letter-routing-key": dlq},
        )
        await ch.default_exchange.publish(
            aio_pika.Message(b"ARD01,SONAR01,1,1000,BOZUK,OK", delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
            routing_key=kuyruk_adi,
        )
        m = await q.get(timeout=5)
        await m.nack(requeue=False)  # tüketici 'işlenemez' dedi -> yeniden kuyruğa girmez
        # Dead-letter aktarımı asenkrondur; sabit bekleme ve kuyruk sayacı yerine teslimi gözle.
        dm = None
        for _ in range(100):
            dm = await karantina.get(fail=False)
            if dm is not None:
                break
            await asyncio.sleep(0.05)
        assert dm is not None, "Reddedilen mesaj 5 saniye içinde karantinaya ulaşmadı."
        govde = dm.body
        await dm.ack()
        assert await q.get(fail=False) is None
        assert await karantina.get(fail=False) is None
        await c.close()
        return govde

    govde = run(senaryo())
    assert govde == b"ARD01,SONAR01,1,1000,BOZUK,OK"
