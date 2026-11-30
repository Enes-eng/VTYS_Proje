"""PostgreSQL yükseltmesi: python -m app.migrate. Veri silmez; hata halinde tüm işlem geri alınır."""
from pathlib import Path
from sqlalchemy import text
from .database import engine


def migrate(bind=engine):
    if bind.dialect.name != 'postgresql':
        raise RuntimeError('Bu yükseltme PostgreSQL içindir. Yeni SQLite demo için app.seed_db kullanın.')
    folder = Path(__file__).resolve().parents[2] / 'db' / 'migrations'
    with bind.begin() as connection:
        # İki worker aynı anda başlarsa şema yükseltmesini sırayla yaparlar.
        connection.execute(text('SELECT pg_advisory_xact_lock(303002)'))
        for path in sorted(folder.glob('*.sql')):
            # SQL dosyasındaki PostgreSQL format('%I') işaretleri sürücü parametresi değildir.
            with connection.connection.driver_connection.cursor() as cursor:
                cursor.execute(path.read_text(encoding='utf-8'), prepare=False)
    print('Görev 2 veritabanı yükseltmesi tamamlandı.')


if __name__ == '__main__':
    migrate()
