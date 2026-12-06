"""YMH303 Görev 4: İndeksli ve İndekssiz Performans Karşılaştırma Betiği (PostgreSQL).

Kullanım (proje kök dizininden):
  backend\\.venv\\Scripts\\python.exe db\\benchmark\\indeks_karsilastirma.py --yukle

Özellikler:
  - İsteğe bağlı (--yukle) 01_sentetik_veri.sql betiğini çalıştırır (~500.000 ölçüm).
  - Performans indekslerini (idx_*) yalnızca ROLLBACK edilen tek bir transaction
    içinde geçici olarak gizler; kesinti olsa dahi veritabanı şeması bozulmaz.
  - Her iş sorgusunu 1 ısınma + N ölçüm (varsayılan 3) tekrarında
    EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ile çalıştırıp medyan süre,
    okunan/isabet eden blok sayısı ve baskın tarama planını çıkarır.
  - Sonuçları hem terminale hem de db/benchmark/sonuclar.md dosyasına yazar.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg

DEFAULT_DSN = "postgresql://sensor_user:sensor_pass@localhost:5432/sensor_db"
BENCH_DIR = Path(__file__).resolve().parent

PERFORMANCE_INDEXES = [
    "idx_cihaz_konum",
    "idx_sensor_cihaz",
    "idx_olcum_sensor_zaman",
    "idx_olcum_zaman",
    "idx_olcum_durum",
    "idx_alarm_durum_zaman",
    "idx_alarm_sensor",
    "idx_kalibrasyon_sensor_aktif",
    "idx_karantina_durum",
    "idx_giden_mesaj_bekleyen",
]


def build_queries(sensor_ids: dict[str, int]) -> list[dict[str, str]]:
    sonar_id = sensor_ids["SONAR01"]
    temp_id = sensor_ids["DHT11_TEMP"]
    return [
        {
            "kod": "Q1",
            "ad": "Sensör + son 24 saat geçmiş ölçüm (LIMIT 100)",
            "hedef_indeks": "idx_olcum_sensor_zaman",
            "sql": f"""
                SELECT olcum_id, sira_no, ham_deger, deger, durum, olcum_zamani
                FROM olcum
                WHERE sensor_id = {sonar_id}
                  AND olcum_zamani >= NOW() - INTERVAL '24 hours'
                ORDER BY olcum_zamani DESC
                LIMIT 100
            """,
        },
        {
            "kod": "Q2",
            "ad": "Tüm sensörler son 1 saat zaman sıralı (LIMIT 100)",
            "hedef_indeks": "idx_olcum_zaman",
            "sql": """
                SELECT o.olcum_id, s.sensor_kodu, o.deger, o.durum, o.olcum_zamani
                FROM olcum o
                JOIN sensor s ON s.sensor_id = o.sensor_id
                WHERE o.olcum_zamani >= NOW() - INTERVAL '1 hour'
                ORDER BY o.olcum_zamani DESC
                LIMIT 100
            """,
        },
        {
            "kod": "Q3",
            "ad": "Sadece HATALI ölçümlerin tespiti (LIMIT 100)",
            "hedef_indeks": "idx_olcum_durum",
            "sql": """
                SELECT olcum_id, sensor_id, oturum_id, sira_no, olcum_zamani
                FROM olcum
                WHERE durum = 'HATALI'
                LIMIT 100
            """,
        },
        {
            "kod": "Q4",
            "ad": "DHT11_TEMP son 7 gün saatlik özet (GROUP BY)",
            "hedef_indeks": "idx_olcum_sensor_zaman",
            "sql": f"""
                SELECT
                    date_trunc('hour', olcum_zamani) AS saat,
                    COUNT(*) AS toplam_kayit,
                    COUNT(*) FILTER (WHERE durum = 'OK') AS basarili,
                    ROUND(AVG(deger), 2) AS ortalama,
                    MIN(deger) AS min_deger,
                    MAX(deger) AS max_deger
                FROM olcum
                WHERE sensor_id = {temp_id}
                  AND olcum_zamani >= NOW() - INTERVAL '7 days'
                GROUP BY date_trunc('hour', olcum_zamani)
                ORDER BY saat DESC
                LIMIT 24
            """,
        },
        {
            "kod": "Q5",
            "ad": "Konum-Cihaz-Sensör güvenilirlik raporu (Tam tarama)",
            "hedef_indeks": "Tam agregasyon (Seq Scan beklentisi)",
            "sql": """
                SELECT
                    COALESCE(k.konum_adi, 'Konumsuz') AS konum_adi,
                    c.cihaz_kodu,
                    s.sensor_kodu,
                    COUNT(o.olcum_id) AS toplam_olcum,
                    COUNT(*) FILTER (WHERE o.durum = 'OK') AS basarili,
                    COUNT(*) FILTER (WHERE o.durum = 'TIMEOUT') AS timeout_sayisi,
                    ROUND(AVG(o.deger), 2) AS ortalama_deger
                FROM sensor s
                JOIN cihaz c ON c.cihaz_id = s.cihaz_id
                LEFT JOIN konum k ON k.konum_id = c.konum_id
                LEFT JOIN olcum o ON o.sensor_id = s.sensor_id
                GROUP BY k.konum_adi, c.cihaz_kodu, s.sensor_kodu
                ORDER BY c.cihaz_kodu, s.sensor_kodu
            """,
        },
        {
            "kod": "Q6",
            "ad": "Açık durumdaki en güncel 50 alarm",
            "hedef_indeks": "idx_alarm_durum_zaman",
            "sql": """
                SELECT a.alarm_id, s.sensor_kodu, a.seviye, a.tetiklenen_deger, a.tetiklenme_zamani
                FROM alarm a
                JOIN sensor s ON s.sensor_id = a.sensor_id
                WHERE a.durum = 'acik'
                ORDER BY a.tetiklenme_zamani DESC
                LIMIT 50
            """,
        },
        {
            "kod": "Q7",
            "ad": "SONAR01 son 30 gündeki alarmlar + onaylayan",
            "hedef_indeks": "idx_alarm_sensor",
            "sql": f"""
                SELECT a.alarm_id, ek.kural_adi, a.seviye, a.durum, u.kullanici_adi, a.tetiklenme_zamani
                FROM alarm a
                LEFT JOIN esik_kurali ek ON ek.kural_id = a.kural_id
                LEFT JOIN kullanici u ON u.kullanici_id = a.onaylayan_id
                WHERE a.sensor_id = {sonar_id}
                  AND a.tetiklenme_zamani >= NOW() - INTERVAL '30 days'
                ORDER BY a.tetiklenme_zamani DESC
                LIMIT 50
            """,
        },
        {
            "kod": "Q8",
            "ad": "Bekleyen karantina kayıtları (LIMIT 50)",
            "hedef_indeks": "idx_karantina_durum",
            "sql": """
                SELECT karantina_id, kaynak_kuyruk, hata_nedeni, olusturulma_zamani
                FROM karantina_kaydi
                WHERE durum = 'bekliyor'
                ORDER BY olusturulma_zamani DESC
                LIMIT 50
            """,
        },
        {
            "kod": "Q9",
            "ad": "Sensörün aktif kalibrasyon katsayısı",
            "hedef_indeks": "idx_kalibrasyon_sensor_aktif",
            "sql": f"""
                SELECT kalibrasyon_id, carpan, ofset, uygulama_zamani
                FROM kalibrasyon
                WHERE sensor_id = {sonar_id} AND aktif = TRUE
                ORDER BY uygulama_zamani DESC
                LIMIT 1
            """,
        },
    ]


def collect_scan_nodes(plan_node: dict[str, Any], out: list[str]) -> None:
    node_type = plan_node.get("Node Type", "")
    if "Scan" in node_type:
        rel = plan_node.get("Relation Name", "")
        idx = plan_node.get("Index Name", "")
        if idx:
            out.append(f"{node_type} ({idx})")
        elif rel:
            out.append(f"{node_type} ({rel})")
        else:
            out.append(node_type)
    for child in plan_node.get("Plans", []):
        collect_scan_nodes(child, out)


def sum_buffers(plan_node: dict[str, Any]) -> int:
    total = int(plan_node.get("Shared Hit Blocks", 0)) + int(plan_node.get("Shared Read Blocks", 0))
    return total


def explain_query(cur: psycopg.Cursor[Any], sql: str, repeats: int) -> dict[str, Any]:
    # 1 ısınma çalıştırması (önbellek tutarlılığı için)
    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}")
    cur.fetchone()

    exec_times: list[float] = []
    plan_times: list[float] = []
    last_json: dict[str, Any] = {}

    for _ in range(repeats):
        cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}")
        payload = cur.fetchone()[0][0]
        exec_times.append(float(payload["Execution Time"]))
        plan_times.append(float(payload["Planning Time"]))
        last_json = payload

    # Okunabilir metin planı (rapor eki için)
    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}")
    text_plan = "\n".join(row[0] for row in cur.fetchall())

    scans: list[str] = []
    collect_scan_nodes(last_json["Plan"], scans)
    # Tekrarları koruyarak sıralı özet
    unique_scans = list(dict.fromkeys(scans))

    return {
        "exec_ms": statistics.median(exec_times),
        "plan_ms": statistics.median(plan_times),
        "buffers": sum_buffers(last_json["Plan"]),
        "scans": ", ".join(unique_scans) if unique_scans else last_json["Plan"].get("Node Type", "-"),
        "text_plan": text_plan,
    }


def normalize_dsn(raw: str) -> str:
    return raw.replace("postgresql+psycopg://", "postgresql://")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="PostgreSQL indeksli / indekssiz sorgu karşılaştırması")
    parser.add_argument(
        "--dsn",
        default=os.getenv("DATABASE_URL", DEFAULT_DSN),
        help="PostgreSQL bağlantı adresi (varsayılan: sensor_user@localhost:5432/sensor_db)",
    )
    parser.add_argument("--yukle", action="store_true", help="Önce 01_sentetik_veri.sql betiğini çalıştırır")
    parser.add_argument("--tekrar", type=int, default=3, help="Her sorgu için ölçüm tekrar sayısı (varsayılan: 3)")
    parser.add_argument(
        "--cikti",
        default=str(BENCH_DIR / "sonuclar.md"),
        help="Markdown sonuç raporunun yazılacağı dosya yolu",
    )
    args = parser.parse_args()

    dsn = normalize_dsn(args.dsn)

    if args.yukle:
        sql_path = BENCH_DIR / "01_sentetik_veri.sql"
        print(f"[1/4] Sentetik veri yükleniyor: {sql_path.name} (5-15 sn sürebilir)...")
        with psycopg.connect(dsn, autocommit=True) as load_conn:
            with load_conn.cursor() as cur:
                cur.execute(sql_path.read_text(encoding="utf-8"))
        print("      Sentetik veri yüklendi ve ANALYZE tamamlandı.")

    with psycopg.connect(dsn, autocommit=False) as conn:

        with conn.cursor() as cur:
            cur.execute("SELECT sensor_kodu, sensor_id FROM sensor WHERE sensor_kodu IN ('SONAR01', 'DHT11_TEMP')")
            sensor_ids = dict(cur.fetchall())
            if "SONAR01" not in sensor_ids or "DHT11_TEMP" not in sensor_ids:
                raise SystemExit("Hata: SONAR01 veya DHT11_TEMP sensörleri bulunamadı. Önce 02_seed.sql yüklenmelidir.")

            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM olcum) AS olcum,
                    (SELECT COUNT(*) FROM alarm) AS alarm,
                    (SELECT COUNT(*) FROM karantina_kaydi) AS karantina,
                    (SELECT COUNT(*) FROM kalibrasyon) AS kalibrasyon
                """
            )
            counts = cur.fetchone()
            print(
                f"[2/4] Tablo satır sayıları -> olcum: {counts[0]:,} | alarm: {counts[1]:,} | "
                f"karantina_kaydi: {counts[2]:,} | kalibrasyon: {counts[3]:,}"
            )
            if counts[0] < 50_000:
                print("      UYARI: olcum tablosunda 50.000'den az satır var. Anlamlı fark için --yukle ile çalıştırın.")

        queries = build_queries(sensor_ids)

        # --- İndeksli ölçüm ---
        print(f"[3/4] İndeksli ölçümler çalıştırılıyor (her sorgu {args.tekrar} tekrar medyan)...")
        indexed_results: dict[str, dict[str, Any]] = {}
        with conn.cursor() as cur:
            for q in queries:
                indexed_results[q["kod"]] = explain_query(cur, q["sql"], args.tekrar)
        conn.rollback()

        # --- İndekssiz ölçüm (ROLLBACK edilen güvenli transaction içinde) ---
        print(f"[4/4] İndekssiz ölçümler çalıştırılıyor (indeksler yalnızca işlem içi gizlenir, ROLLBACK ile korunur)...")
        unindexed_results: dict[str, dict[str, Any]] = {}
        try:
            with conn.cursor() as cur:
                for idx_name in PERFORMANCE_INDEXES:
                    cur.execute(f"DROP INDEX IF EXISTS {idx_name}")
                for q in queries:
                    unindexed_results[q["kod"]] = explain_query(cur, q["sql"], args.tekrar)
        finally:
            conn.rollback()

    # --- Özet tablo ve Markdown raporu ---
    lines: list[str] = [
        "# YMH303 Görev 4 — İş Sorguları ve İndeks Karşılaştırma Sonuçları",
        "",
        f"- **Ölçüm Tarihi:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Veri Hacmi:** `olcum`: {counts[0]:,} | `alarm`: {counts[1]:,} | `karantina_kaydi`: {counts[2]:,} | `kalibrasyon`: {counts[3]:,}",
        f"- **Yöntem:** Her sorgu 1 ısınma + {args.tekrar} ölçüm tekrarında `EXPLAIN (ANALYZE, BUFFERS)` ile koşturularak medyan yürütme süresi alınmıştır.",
        "",
        "## Özet Karşılaştırma Tablosu",
        "",
        "| Kod | İş Sorgusu | İndekssiz Süre (ms) | İndekssiz Blok | İndekssiz Tarama Planı | İndeksli Süre (ms) | İndeksli Blok | İndeksli Tarama Planı | Hızlanma |",
        "| :--- | :--- | ---: | ---: | :--- | ---: | ---: | :--- | ---: |",
    ]

    print("\n" + "=" * 118)
    print(f"{'Kod':<4} {'Sorgu':<44} {'İndekssiz(ms)':>14} {'İndeksli(ms)':>13} {'Blok(Yok->Var)':>18} {'Hızlanma':>10}")
    print("-" * 118)

    for q in queries:
        kod = q["kod"]
        u = unindexed_results[kod]
        i = indexed_results[kod]
        speedup = (u["exec_ms"] / i["exec_ms"]) if i["exec_ms"] > 0 else 0.0
        speedup_str = f"{speedup:.1f}x"

        buf_str = f"{u['buffers']}->{i['buffers']}"
        print(
            f"{kod:<4} {q['ad'][:43]:<44} {u['exec_ms']:>14.3f} {i['exec_ms']:>13.3f} "
            f"{buf_str:>18} {speedup_str:>10}"
        )

        lines.append(
            f"| **{kod}** | {q['ad']} | {u['exec_ms']:.3f} | {u['buffers']:,} | `{u['scans']}` | "
            f"{i['exec_ms']:.3f} | {i['buffers']:,} | `{i['scans']}` | **{speedup_str}** |"
        )

    print("=" * 118)

    lines.extend(["", "## Ayrıntılı EXPLAIN (ANALYZE, BUFFERS) Çıktıları", ""])
    for q in queries:
        kod = q["kod"]
        lines.extend(
            [
                f"### {kod} — {q['ad']}",
                f"- **Hedef İndeks:** `{q['hedef_indeks']}`",
                "",
                "**İndekssiz Plan:**",
                "```text",
                unindexed_results[kod]["text_plan"],
                "```",
                "",
                "**İndeksli Plan:**",
                "```text",
                indexed_results[kod]["text_plan"],
                "```",
                "",
            ]
        )

    out_path = Path(args.cikti)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nRapor kaydedildi: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
