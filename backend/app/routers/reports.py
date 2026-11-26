from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Alarm, Cihaz, KarantinaKaydi, Konum, Olcum, Sensor

router = APIRouter(prefix="/api/reports", tags=["İş Sorguları ve Raporlar"])


@router.get("/overview")
def reports_overview(db: Session = Depends(get_db)):
    """YMH303 iş sorguları özeti: konum-cihaz durumu, sensör güvenilirliği ve alarm dağılımı."""
    try:
        sensor_reliability = db.execute(
            select(
                Sensor.sensor_id,
                Cihaz.cihaz_kodu,
                Sensor.sensor_kodu,
                Sensor.sensor_adi,
                Sensor.birim,
                func.count(Olcum.olcum_id).label("toplam"),
                func.coalesce(func.sum(case((Olcum.durum == "OK", 1), else_=0)), 0).label("basarili"),
                func.coalesce(func.sum(case((Olcum.durum == "TIMEOUT", 1), else_=0)), 0).label("timeout_sayisi"),
                func.avg(Olcum.deger).label("ortalama"),
            )
            .join(Cihaz, Sensor.cihaz_id == Cihaz.cihaz_id)
            .outerjoin(Olcum, Sensor.sensor_id == Olcum.sensor_id)
            .group_by(Sensor.sensor_id, Cihaz.cihaz_kodu, Sensor.sensor_kodu, Sensor.sensor_adi, Sensor.birim)
            .order_by(Sensor.sensor_id)
        ).all()

        alarm_by_location = db.execute(
            select(
                func.coalesce(Konum.konum_adi, "Konumsuz").label("konum_adi"),
                func.count(Alarm.alarm_id).label("toplam_alarm"),
                func.coalesce(func.sum(case((Alarm.durum == "acik", 1), else_=0)), 0).label("acik_alarm"),
                func.coalesce(func.sum(case((Alarm.seviye == "kritik", 1), else_=0)), 0).label("kritik_alarm"),
            )
            .select_from(Alarm)
            .join(Sensor, Alarm.sensor_id == Sensor.sensor_id)
            .join(Cihaz, Sensor.cihaz_id == Cihaz.cihaz_id)
            .outerjoin(Konum, Cihaz.konum_id == Konum.konum_id)
            .group_by(Konum.konum_adi)
            .order_by(func.count(Alarm.alarm_id).desc())
        ).all()

        pending_quarantine = db.execute(
            select(func.count(KarantinaKaydi.karantina_id)).where(KarantinaKaydi.durum == "bekliyor")
        ).scalar_one()

        open_alarms = db.execute(select(func.count(Alarm.alarm_id)).where(Alarm.durum == "acik")).scalar_one()

        return {
            "acik_alarm_sayisi": int(open_alarms or 0),
            "bekleyen_karantina_sayisi": int(pending_quarantine or 0),
            "sensor_guvenilirligi": [
                {
                    "sensor_id": r.sensor_id,
                    "cihaz_kodu": r.cihaz_kodu,
                    "sensor_kodu": r.sensor_kodu,
                    "sensor_adi": r.sensor_adi,
                    "birim": r.birim,
                    "toplam": int(r.toplam or 0),
                    "basarili": int(r.basarili or 0),
                    "timeout_sayisi": int(r.timeout_sayisi or 0),
                    "basari_orani_yuzde": round((r.basarili / r.toplam) * 100, 1) if r.toplam else None,
                    "ortalama": round(float(r.ortalama), 2) if r.ortalama is not None else None,
                }
                for r in sensor_reliability
            ],
            "konum_alarm_ozeti": [
                {
                    "konum_adi": r.konum_adi,
                    "toplam_alarm": int(r.toplam_alarm or 0),
                    "acik_alarm": int(r.acik_alarm or 0),
                    "kritik_alarm": int(r.kritik_alarm or 0),
                }
                for r in alarm_by_location
            ],
        }
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Veritabanına erişilemiyor.") from exc
