"""Şema yükseltmesinin veri koruma ve tekrar çalıştırılma testleri."""
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, text

from app.migrate import migrate

pytestmark = pytest.mark.integration
SCHEMA = Path(__file__).resolve().parents[2] / 'db' / '01_schema.sql'


@pytest.fixture()
def old_schema(pg_engine):
    name = 'migration_test_' + uuid4().hex
    with pg_engine.begin() as c:
        c.exec_driver_sql(f'CREATE SCHEMA {name}')
    engine = create_engine(pg_engine.url, connect_args={'options':f'-c search_path={name}'})
    try:
        with engine.begin() as c:
            with c.connection.driver_connection.cursor() as cursor:
                cursor.execute(SCHEMA.read_text(), prepare=False)
            # Yeni kurulum SQL'i de gerçek PostgreSQL'de çalışır. Eski sürümün kritik yapısına dön.
            c.exec_driver_sql('DROP TABLE giden_mesaj')
            c.exec_driver_sql('ALTER TABLE olcum DROP CONSTRAINT uq_olcum_sensor_sira')
            c.exec_driver_sql('ALTER TABLE olcum DROP COLUMN oturum_id')
            c.exec_driver_sql('ALTER TABLE olcum ADD CONSTRAINT uq_olcum_sensor_sira UNIQUE(sensor_id,sira_no)')
            for constraint in ['chk_olcum_sira','chk_olcum_cihaz_zamani','chk_olcum_sonlu_deger','chk_olcum_sonlu_ham']:
                c.exec_driver_sql(f'ALTER TABLE olcum DROP CONSTRAINT {constraint}')
            c.exec_driver_sql('ALTER TABLE alarm DROP CONSTRAINT uq_alarm_olcum_kural')
            c.exec_driver_sql('ALTER TABLE karantina_kaydi DROP COLUMN mesaj_kimligi')
            c.exec_driver_sql("INSERT INTO cihaz(cihaz_kodu,cihaz_adi) VALUES ('TEST','Test')")
            c.exec_driver_sql("INSERT INTO sensor(cihaz_id,sensor_kodu,sensor_adi,sensor_tipi,olcum_buyuklugu,birim) VALUES (1,'SONAR','Sonar','mesafe','Mesafe','cm')")
            c.exec_driver_sql("INSERT INTO olcum(sensor_id,sira_no,deger,durum) VALUES (1,1,10,'OK')")
        yield engine
    finally:
        engine.dispose()
        with pg_engine.begin() as c:
            c.exec_driver_sql(f'DROP SCHEMA {name} CASCADE')


def test_yukseltme_veriyi_korur_ve_ikinci_kez_calistirilabilir(old_schema):
    migrate(old_schema)
    migrate(old_schema)
    with old_schema.begin() as c:
        assert c.execute(text('SELECT oturum_id,deger FROM olcum')).one() == ('manuel',10)
        c.exec_driver_sql("INSERT INTO olcum(sensor_id,oturum_id,sira_no,deger,durum) VALUES (1,'yeni',1,20,'OK')")
        assert c.scalar(text('SELECT count(*) FROM olcum')) == 2


def test_gecersiz_eski_veride_yukseltme_tamamen_geri_alinir(old_schema):
    with old_schema.begin() as c:
        c.exec_driver_sql("UPDATE olcum SET deger='NaN'")
    with pytest.raises(psycopg.errors.CheckViolation):
        migrate(old_schema)
    with old_schema.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='olcum' AND column_name='oturum_id'")) == 0
        assert c.scalar(text('SELECT count(*) FROM olcum')) == 1
