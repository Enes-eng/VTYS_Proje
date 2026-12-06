# YMH303 Görev 4 — İş Sorguları ve İndeks Karşılaştırma Sonuçları

- **Ölçüm Tarihi:** 2026-12-04 10:48:19
- **Veri Hacmi:** `olcum`: 568,259 | `alarm`: 20,078 | `karantina_kaydi`: 5,515 | `kalibrasyon`: 1,000
- **Yöntem:** Her sorgu 1 ısınma + 3 ölçüm tekrarında `EXPLAIN (ANALYZE, BUFFERS)` ile koşturularak medyan yürütme süresi alınmıştır.

## Özet Karşılaştırma Tablosu

| Kod | İş Sorgusu | İndekssiz Süre (ms) | İndekssiz Blok | İndekssiz Tarama Planı | İndeksli Süre (ms) | İndeksli Blok | İndeksli Tarama Planı | Hızlanma |
| :--- | :--- | ---: | ---: | :--- | ---: | ---: | :--- | ---: |
| **Q1** | Sensör + son 24 saat geçmiş ölçüm (LIMIT 100) | 18.523 | 7,737 | `Seq Scan (olcum)` | 0.076 | 182 | `Index Scan (idx_olcum_zaman)` | **243.7x** |
| **Q2** | Tüm sensörler son 1 saat zaman sıralı (LIMIT 100) | 18.400 | 7,834 | `Seq Scan (olcum), Seq Scan (sensor)` | 0.082 | 100 | `Index Scan (idx_olcum_zaman), Index Scan (sensor_pkey)` | **224.4x** |
| **Q3** | Sadece HATALI ölçümlerin tespiti (LIMIT 100) | 0.428 | 104 | `Seq Scan (olcum)` | 0.072 | 63 | `Index Scan (idx_olcum_durum)` | **5.9x** |
| **Q4** | DHT11_TEMP son 7 gün saatlik özet (GROUP BY) | 21.918 | 7,737 | `Seq Scan (olcum)` | 6.818 | 1,738 | `Bitmap Heap Scan (olcum), Bitmap Index Scan (idx_olcum_sensor_zaman)` | **3.2x** |
| **Q5** | Konum-Cihaz-Sensör güvenilirlik raporu (Tam tarama) | 239.966 | 7,666 | `Seq Scan (olcum), Seq Scan (cihaz), Seq Scan (konum), Seq Scan (sensor)` | 228.363 | 7,666 | `Seq Scan (olcum), Seq Scan (cihaz), Seq Scan (konum), Seq Scan (sensor)` | **1.1x** |
| **Q6** | Açık durumdaki en güncel 50 alarm | 1.264 | 408 | `Seq Scan (alarm), Seq Scan (sensor)` | 0.065 | 11 | `Index Scan (idx_alarm_durum_zaman), Index Scan (sensor_pkey)` | **19.4x** |
| **Q7** | SONAR01 son 30 gündeki alarmlar + onaylayan | 1.687 | 409 | `Seq Scan (alarm), Seq Scan (esik_kurali), Seq Scan (kullanici)` | 0.096 | 9 | `Index Scan (idx_alarm_sensor), Index Scan (esik_kurali_pkey), Index Scan (kullanici_pkey)` | **17.6x** |
| **Q8** | Bekleyen karantina kayıtları (LIMIT 50) | 0.479 | 152 | `Seq Scan (karantina_kaydi)` | 0.040 | 30 | `Index Scan (idx_karantina_durum)` | **12.0x** |
| **Q9** | Sensörün aktif kalibrasyon katsayısı | 0.065 | 13 | `Seq Scan (kalibrasyon)` | 0.033 | 2 | `Index Scan (idx_kalibrasyon_sensor_aktif)` | **2.0x** |

## Ayrıntılı EXPLAIN (ANALYZE, BUFFERS) Çıktıları

### Q1 — Sensör + son 24 saat geçmiş ölçüm (LIMIT 100)
- **Hedef İndeks:** `idx_olcum_sensor_zaman`

**İndekssiz Plan:**
```text
Limit  (cost=13713.63..13725.30 rows=100 width=39) (actual time=15.616..18.175 rows=100 loops=1)
  Buffers: shared hit=7737
  ->  Gather Merge  (cost=13713.63..15637.60 rows=16490 width=39) (actual time=15.615..18.170 rows=100 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=7737
        ->  Sort  (cost=12713.61..12734.22 rows=8245 width=39) (actual time=13.748..13.751 rows=67 loops=3)
              Sort Key: olcum_zamani DESC
              Sort Method: top-N heapsort  Memory: 39kB
              Buffers: shared hit=7737
              Worker 0:  Sort Method: top-N heapsort  Memory: 39kB
              Worker 1:  Sort Method: top-N heapsort  Memory: 39kB
              ->  Parallel Seq Scan on olcum  (cost=0.00..12398.49 rows=8245 width=39) (actual time=0.006..11.994 rows=11787 loops=3)
                    Filter: ((sensor_id = 1) AND (olcum_zamani >= (now() - '24:00:00'::interval)))
                    Rows Removed by Filter: 177634
                    Buffers: shared hit=7663
Planning Time: 0.062 ms
Execution Time: 18.214 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.43..146.95 rows=100 width=39) (actual time=0.015..0.048 rows=100 loops=1)
  Buffers: shared hit=182
  ->  Index Scan using idx_olcum_zaman on olcum  (cost=0.43..28994.97 rows=19789 width=39) (actual time=0.014..0.043 rows=100 loops=1)
        Index Cond: (olcum_zamani >= (now() - '24:00:00'::interval))
        Filter: (sensor_id = 1)
        Rows Removed by Filter: 103
        Buffers: shared hit=182
Planning Time: 0.042 ms
Execution Time: 0.074 ms
```

### Q2 — Tüm sensörler son 1 saat zaman sıralı (LIMIT 100)
- **Hedef İndeks:** `idx_olcum_zaman`

**İndekssiz Plan:**
```text
Limit  (cost=13058.52..13070.19 rows=100 width=33) (actual time=15.739..18.207 rows=100 loops=1)
  Buffers: shared hit=7834
  ->  Gather Merge  (cost=13058.52..14400.28 rows=11500 width=33) (actual time=15.738..18.200 rows=100 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=7834
        ->  Sort  (cost=12058.50..12072.87 rows=5750 width=33) (actual time=13.569..13.573 rows=88 loops=3)
              Sort Key: o.olcum_zamani DESC
              Sort Method: top-N heapsort  Memory: 38kB
              Buffers: shared hit=7834
              Worker 0:  Sort Method: top-N heapsort  Memory: 37kB
              Worker 1:  Sort Method: top-N heapsort  Memory: 37kB
              ->  Hash Join  (cost=1.09..11838.74 rows=5750 width=33) (actual time=1.228..12.763 rows=4658 loops=3)
                    Hash Cond: (o.sensor_id = s.sensor_id)
                    Buffers: shared hit=7760
                    ->  Parallel Seq Scan on olcum o  (cost=0.00..11806.56 rows=5750 width=29) (actual time=1.100..12.228 rows=4658 loops=3)
                          Filter: (olcum_zamani >= (now() - '01:00:00'::interval))
                          Rows Removed by Filter: 184763
                          Buffers: shared hit=7663
                    ->  Hash  (cost=1.04..1.04 rows=4 width=12) (actual time=0.012..0.013 rows=4 loops=3)
                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                          Buffers: shared hit=3
                          ->  Seq Scan on sensor s  (cost=0.00..1.04 rows=4 width=12) (actual time=0.007..0.007 rows=4 loops=3)
                                Buffers: shared hit=3
Planning:
  Buffers: shared hit=4
Planning Time: 0.155 ms
Execution Time: 18.259 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.57..185.55 rows=100 width=33) (actual time=0.015..0.056 rows=100 loops=1)
  Buffers: shared hit=100
  ->  Nested Loop  (cost=0.57..25536.40 rows=13805 width=33) (actual time=0.014..0.051 rows=100 loops=1)
        Buffers: shared hit=100
        ->  Index Scan using idx_olcum_zaman on olcum o  (cost=0.43..25221.61 rows=13805 width=29) (actual time=0.008..0.022 rows=100 loops=1)
              Index Cond: (olcum_zamani >= (now() - '01:00:00'::interval))
              Buffers: shared hit=92
        ->  Memoize  (cost=0.14..0.16 rows=1 width=12) (actual time=0.000..0.000 rows=1 loops=100)
              Cache Key: o.sensor_id
              Cache Mode: logical
              Hits: 96  Misses: 4  Evictions: 0  Overflows: 0  Memory Usage: 1kB
              Buffers: shared hit=8
              ->  Index Scan using sensor_pkey on sensor s  (cost=0.13..0.15 rows=1 width=12) (actual time=0.001..0.001 rows=1 loops=4)
                    Index Cond: (sensor_id = o.sensor_id)
                    Buffers: shared hit=8
Planning:
  Buffers: shared hit=4
Planning Time: 0.124 ms
Execution Time: 0.077 ms
```

### Q3 — Sadece HATALI ölçümlerin tespiti (LIMIT 100)
- **Hedef İndeks:** `idx_olcum_durum`

**İndekssiz Plan:**
```text
Limit  (cost=0.00..94.61 rows=100 width=45) (actual time=0.011..0.450 rows=100 loops=1)
  Buffers: shared hit=145
  ->  Seq Scan on olcum  (cost=0.00..14766.24 rows=15608 width=45) (actual time=0.010..0.445 rows=100 loops=1)
        Filter: ((durum)::text = 'HATALI'::text)
        Rows Removed by Filter: 9014
        Buffers: shared hit=145
Planning Time: 0.033 ms
Execution Time: 0.458 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.42..50.73 rows=100 width=45) (actual time=0.020..0.052 rows=100 loops=1)
  Buffers: shared hit=63
  ->  Index Scan using idx_olcum_durum on olcum  (cost=0.42..7852.00 rows=15608 width=45) (actual time=0.019..0.047 rows=100 loops=1)
        Index Cond: ((durum)::text = 'HATALI'::text)
        Buffers: shared hit=63
Planning Time: 0.036 ms
Execution Time: 0.067 ms
```

### Q4 — DHT11_TEMP son 7 gün saatlik özet (GROUP BY)
- **Hedef İndeks:** `idx_olcum_sensor_zaman`

**İndekssiz Plan:**
```text
Limit  (cost=14082.42..14085.85 rows=24 width=120) (actual time=19.129..21.323 rows=24 loops=1)
  Buffers: shared hit=7737
  ->  Finalize GroupAggregate  (cost=14082.42..17486.21 rows=23826 width=120) (actual time=19.128..21.320 rows=24 loops=1)
        Group Key: (date_trunc('hour'::text, olcum_zamani))
        Buffers: shared hit=7737
        ->  Gather Merge  (cost=14082.42..16721.78 rows=19856 width=120) (actual time=18.676..21.274 rows=48 loops=1)
              Workers Planned: 2
              Workers Launched: 2
              Buffers: shared hit=7737
              ->  Partial GroupAggregate  (cost=13082.40..13429.88 rows=9928 width=120) (actual time=15.546..16.391 rows=73 loops=3)
                    Group Key: (date_trunc('hour'::text, olcum_zamani))
                    Buffers: shared hit=7737
                    ->  Sort  (cost=13082.40..13107.22 rows=9928 width=17) (actual time=15.437..15.607 rows=5177 loops=3)
                          Sort Key: (date_trunc('hour'::text, olcum_zamani)) DESC
                          Sort Method: quicksort  Memory: 791kB
                          Buffers: shared hit=7737
                          Worker 0:  Sort Method: quicksort  Memory: 409kB
                          Worker 1:  Sort Method: quicksort  Memory: 405kB
                          ->  Parallel Seq Scan on olcum  (cost=0.00..12423.31 rows=9928 width=17) (actual time=7.596..14.617 rows=6110 loops=3)
                                Filter: ((sensor_id = 2) AND (olcum_zamani >= (now() - '7 days'::interval)))
                                Rows Removed by Filter: 183311
                                Buffers: shared hit=7663
Planning Time: 0.094 ms
Execution Time: 21.418 ms
```

**İndeksli Plan:**
```text
Limit  (cost=10446.12..10449.55 rows=24 width=120) (actual time=5.741..7.130 rows=24 loops=1)
  Buffers: shared hit=1738
  ->  Finalize GroupAggregate  (cost=10446.12..13849.91 rows=23826 width=120) (actual time=5.741..7.127 rows=24 loops=1)
        Group Key: (date_trunc('hour'::text, olcum_zamani))
        Buffers: shared hit=1738
        ->  Gather Merge  (cost=10446.12..13085.48 rows=19856 width=120) (actual time=5.504..7.080 rows=72 loops=1)
              Workers Planned: 2
              Workers Launched: 2
              Buffers: shared hit=1738
              ->  Partial GroupAggregate  (cost=9446.10..9793.58 rows=9928 width=120) (actual time=2.662..3.433 rows=114 loops=3)
                    Group Key: (date_trunc('hour'::text, olcum_zamani))
                    Buffers: shared hit=1738
                    ->  Sort  (cost=9446.10..9470.92 rows=9928 width=17) (actual time=2.578..2.726 rows=4980 loops=3)
                          Sort Key: (date_trunc('hour'::text, olcum_zamani)) DESC
                          Sort Method: quicksort  Memory: 908kB
                          Buffers: shared hit=1738
                          Worker 0:  Sort Method: quicksort  Memory: 246kB
                          Worker 1:  Sort Method: quicksort  Memory: 260kB
                          ->  Parallel Bitmap Heap Scan on olcum  (cost=900.65..8787.02 rows=9928 width=17) (actual time=0.341..1.952 rows=6110 loops=3)
                                Recheck Cond: ((sensor_id = 2) AND (olcum_zamani >= (now() - '7 days'::interval)))
                                Heap Blocks: exact=1156
                                Buffers: shared hit=1722
                                ->  Bitmap Index Scan on idx_olcum_sensor_zaman  (cost=0.00..894.69 rows=23826 width=0) (actual time=0.846..0.846 rows=18329 loops=1)
                                      Index Cond: ((sensor_id = 2) AND (olcum_zamani >= (now() - '7 days'::interval)))
                                      Buffers: shared hit=126
Planning Time: 0.097 ms
Execution Time: 7.235 ms
```

### Q5 — Konum-Cihaz-Sensör güvenilirlik raporu (Tam tarama)
- **Hedef İndeks:** `Tam agregasyon (Seq Scan beklentisi)`

**İndekssiz Plan:**
```text
Sort  (cost=33948.41..33948.43 rows=8 width=126) (actual time=230.394..230.397 rows=4 loops=1)
  Sort Key: c.cihaz_kodu, s.sensor_kodu
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=7666
  ->  HashAggregate  (cost=33948.17..33948.29 rows=8 width=126) (actual time=230.380..230.384 rows=4 loops=1)
        Group Key: c.cihaz_kodu, s.sensor_kodu, k.konum_adi
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=7666
        ->  Hash Right Join  (cost=3.19..21162.35 rows=568259 width=55) (actual time=0.026..98.132 rows=568262 loops=1)
              Hash Cond: (o.sensor_id = s.sensor_id)
              Buffers: shared hit=7666
              ->  Seq Scan on olcum o  (cost=0.00..13345.59 rows=568259 width=21) (actual time=0.002..26.788 rows=568262 loops=1)
                    Buffers: shared hit=7663
              ->  Hash  (cost=3.15..3.15 rows=4 width=42) (actual time=0.018..0.020 rows=4 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=3
                    ->  Nested Loop  (cost=0.00..3.15 rows=4 width=42) (actual time=0.011..0.014 rows=4 loops=1)
                          Join Filter: (s.cihaz_id = c.cihaz_id)
                          Buffers: shared hit=3
                          ->  Nested Loop Left Join  (cost=0.00..2.06 rows=1 width=34) (actual time=0.008..0.009 rows=1 loops=1)
                                Join Filter: (k.konum_id = c.konum_id)
                                Buffers: shared hit=2
                                ->  Seq Scan on cihaz c  (cost=0.00..1.01 rows=1 width=14) (actual time=0.004..0.004 rows=1 loops=1)
                                      Buffers: shared hit=1
                                ->  Seq Scan on konum k  (cost=0.00..1.02 rows=2 width=28) (actual time=0.002..0.002 rows=1 loops=1)
                                      Buffers: shared hit=1
                          ->  Seq Scan on sensor s  (cost=0.00..1.04 rows=4 width=16) (actual time=0.002..0.002 rows=4 loops=1)
                                Buffers: shared hit=1
Planning:
  Buffers: shared hit=4
Planning Time: 0.291 ms
Execution Time: 230.477 ms
```

**İndeksli Plan:**
```text
Sort  (cost=33948.41..33948.43 rows=8 width=126) (actual time=238.512..238.522 rows=4 loops=1)
  Sort Key: c.cihaz_kodu, s.sensor_kodu
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=7666
  ->  HashAggregate  (cost=33948.17..33948.29 rows=8 width=126) (actual time=238.498..238.509 rows=4 loops=1)
        Group Key: c.cihaz_kodu, s.sensor_kodu, k.konum_adi
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=7666
        ->  Hash Right Join  (cost=3.19..21162.35 rows=568259 width=55) (actual time=0.026..100.957 rows=568262 loops=1)
              Hash Cond: (o.sensor_id = s.sensor_id)
              Buffers: shared hit=7666
              ->  Seq Scan on olcum o  (cost=0.00..13345.59 rows=568259 width=21) (actual time=0.002..27.773 rows=568262 loops=1)
                    Buffers: shared hit=7663
              ->  Hash  (cost=3.15..3.15 rows=4 width=42) (actual time=0.018..0.020 rows=4 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=3
                    ->  Nested Loop  (cost=0.00..3.15 rows=4 width=42) (actual time=0.012..0.014 rows=4 loops=1)
                          Join Filter: (s.cihaz_id = c.cihaz_id)
                          Buffers: shared hit=3
                          ->  Nested Loop Left Join  (cost=0.00..2.06 rows=1 width=34) (actual time=0.010..0.011 rows=1 loops=1)
                                Join Filter: (k.konum_id = c.konum_id)
                                Buffers: shared hit=2
                                ->  Seq Scan on cihaz c  (cost=0.00..1.01 rows=1 width=14) (actual time=0.004..0.004 rows=1 loops=1)
                                      Buffers: shared hit=1
                                ->  Seq Scan on konum k  (cost=0.00..1.02 rows=2 width=28) (actual time=0.004..0.004 rows=1 loops=1)
                                      Buffers: shared hit=1
                          ->  Seq Scan on sensor s  (cost=0.00..1.04 rows=4 width=16) (actual time=0.001..0.001 rows=4 loops=1)
                                Buffers: shared hit=1
Planning:
  Buffers: shared hit=4
Planning Time: 0.264 ms
Execution Time: 238.590 ms
```

### Q6 — Açık durumdaki en güncel 50 alarm
- **Hedef İndeks:** `idx_alarm_durum_zaman`

**İndekssiz Plan:**
```text
Limit  (cost=700.82..700.94 rows=50 width=36) (actual time=1.172..1.176 rows=50 loops=1)
  Buffers: shared hit=408
  ->  Sort  (cost=700.82..703.52 rows=1081 width=36) (actual time=1.172..1.174 rows=50 loops=1)
        Sort Key: a.tetiklenme_zamani DESC
        Sort Method: top-N heapsort  Memory: 32kB
        Buffers: shared hit=408
        ->  Hash Join  (cost=1.09..664.91 rows=1081 width=36) (actual time=0.014..1.062 rows=1081 loops=1)
              Hash Cond: (a.sensor_id = s.sensor_id)
              Buffers: shared hit=408
              ->  Seq Scan on alarm a  (cost=0.00..657.98 rows=1081 width=32) (actual time=0.003..0.961 rows=1081 loops=1)
                    Filter: ((durum)::text = 'acik'::text)
                    Rows Removed by Filter: 18997
                    Buffers: shared hit=407
              ->  Hash  (cost=1.04..1.04 rows=4 width=12) (actual time=0.006..0.006 rows=4 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=1
                    ->  Seq Scan on sensor s  (cost=0.00..1.04 rows=4 width=12) (actual time=0.001..0.001 rows=4 loops=1)
                          Buffers: shared hit=1
Planning:
  Buffers: shared hit=4
Planning Time: 0.103 ms
Execution Time: 1.197 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.43..79.06 rows=50 width=36) (actual time=0.023..0.043 rows=50 loops=1)
  Buffers: shared hit=11
  ->  Nested Loop  (cost=0.43..1700.38 rows=1081 width=36) (actual time=0.023..0.040 rows=50 loops=1)
        Buffers: shared hit=11
        ->  Index Scan using idx_alarm_durum_zaman on alarm a  (cost=0.29..1675.02 rows=1081 width=32) (actual time=0.012..0.016 rows=50 loops=1)
              Index Cond: ((durum)::text = 'acik'::text)
              Buffers: shared hit=3
        ->  Memoize  (cost=0.14..0.17 rows=1 width=12) (actual time=0.000..0.000 rows=1 loops=50)
              Cache Key: a.sensor_id
              Cache Mode: logical
              Hits: 46  Misses: 4  Evictions: 0  Overflows: 0  Memory Usage: 1kB
              Buffers: shared hit=8
              ->  Index Scan using sensor_pkey on sensor s  (cost=0.13..0.16 rows=1 width=12) (actual time=0.001..0.001 rows=1 loops=4)
                    Index Cond: (sensor_id = a.sensor_id)
                    Buffers: shared hit=8
Planning:
  Buffers: shared hit=4
Planning Time: 0.108 ms
Execution Time: 0.067 ms
```

### Q7 — SONAR01 son 30 gündeki alarmlar + onaylayan
- **Hedef İndeks:** `idx_alarm_sensor`

**İndekssiz Plan:**
```text
Limit  (cost=899.84..899.96 rows=50 width=366) (actual time=1.610..1.614 rows=50 loops=1)
  Buffers: shared hit=409
  ->  Sort  (cost=899.84..904.05 rows=1686 width=366) (actual time=1.609..1.611 rows=50 loops=1)
        Sort Key: a.tetiklenme_zamani DESC
        Sort Method: top-N heapsort  Memory: 31kB
        Buffers: shared hit=409
        ->  Hash Left Join  (cost=26.07..843.83 rows=1686 width=366) (actual time=0.021..1.403 rows=1673 loops=1)
              Hash Cond: (a.onaylayan_id = u.kullanici_id)
              Buffers: shared hit=409
              ->  Hash Left Join  (cost=14.50..827.57 rows=1686 width=252) (actual time=0.014..1.279 rows=1673 loops=1)
                    Hash Cond: (a.kural_id = ek.kural_id)
                    Buffers: shared hit=408
                    ->  Seq Scan on alarm a  (cost=0.00..808.56 rows=1686 width=38) (actual time=0.004..1.135 rows=1673 loops=1)
                          Filter: ((sensor_id = 1) AND (tetiklenme_zamani >= (now() - '30 days'::interval)))
                          Rows Removed by Filter: 18405
                          Buffers: shared hit=407
                    ->  Hash  (cost=12.00..12.00 rows=200 width=222) (actual time=0.005..0.006 rows=4 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                          Buffers: shared hit=1
                          ->  Seq Scan on esik_kurali ek  (cost=0.00..12.00 rows=200 width=222) (actual time=0.001..0.001 rows=4 loops=1)
                                Buffers: shared hit=1
              ->  Hash  (cost=10.70..10.70 rows=70 width=122) (actual time=0.003..0.003 rows=3 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=1
                    ->  Seq Scan on kullanici u  (cost=0.00..10.70 rows=70 width=122) (actual time=0.001..0.001 rows=3 loops=1)
                          Buffers: shared hit=1
Planning Time: 0.094 ms
Execution Time: 1.659 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.60..51.68 rows=50 width=366) (actual time=0.028..0.056 rows=50 loops=1)
  Buffers: shared hit=9
  ->  Nested Loop Left Join  (cost=0.60..1723.13 rows=1686 width=366) (actual time=0.027..0.053 rows=50 loops=1)
        Buffers: shared hit=9
        ->  Nested Loop Left Join  (cost=0.45..1680.94 rows=1686 width=252) (actual time=0.020..0.036 rows=50 loops=1)
              Buffers: shared hit=9
              ->  Index Scan using idx_alarm_sensor on alarm a  (cost=0.29..1637.96 rows=1686 width=38) (actual time=0.013..0.018 rows=50 loops=1)
                    Index Cond: ((sensor_id = 1) AND (tetiklenme_zamani >= (now() - '30 days'::interval)))
                    Buffers: shared hit=7
              ->  Memoize  (cost=0.15..0.20 rows=1 width=222) (actual time=0.000..0.000 rows=1 loops=50)
                    Cache Key: a.kural_id
                    Cache Mode: logical
                    Hits: 49  Misses: 1  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                    Buffers: shared hit=2
                    ->  Index Scan using esik_kurali_pkey on esik_kurali ek  (cost=0.14..0.19 rows=1 width=222) (actual time=0.005..0.005 rows=1 loops=1)
                          Index Cond: (kural_id = a.kural_id)
                          Buffers: shared hit=2
        ->  Memoize  (cost=0.15..0.20 rows=1 width=122) (actual time=0.000..0.000 rows=0 loops=50)
              Cache Key: a.onaylayan_id
              Cache Mode: logical
              Hits: 49  Misses: 1  Evictions: 0  Overflows: 0  Memory Usage: 1kB
              ->  Index Scan using kullanici_pkey on kullanici u  (cost=0.14..0.19 rows=1 width=122) (actual time=0.006..0.006 rows=0 loops=1)
                    Index Cond: (kullanici_id = a.onaylayan_id)
Planning Time: 0.175 ms
Execution Time: 0.109 ms
```

### Q8 — Bekleyen karantina kayıtları (LIMIT 50)
- **Hedef İndeks:** `idx_karantina_durum`

**İndekssiz Plan:**
```text
Limit  (cost=246.35..246.48 rows=50 width=81) (actual time=0.449..0.457 rows=50 loops=1)
  Buffers: shared hit=152
  ->  Sort  (cost=246.35..248.26 rows=765 width=81) (actual time=0.448..0.454 rows=50 loops=1)
        Sort Key: olusturulma_zamani DESC
        Sort Method: top-N heapsort  Memory: 38kB
        Buffers: shared hit=152
        ->  Seq Scan on karantina_kaydi  (cost=0.00..220.94 rows=765 width=81) (actual time=0.003..0.316 rows=765 loops=1)
              Filter: ((durum)::text = 'bekliyor'::text)
              Rows Removed by Filter: 4750
              Buffers: shared hit=152
Planning Time: 0.022 ms
Execution Time: 0.481 ms
```

**İndeksli Plan:**
```text
Limit  (cost=0.28..21.29 rows=50 width=81) (actual time=0.015..0.027 rows=50 loops=1)
  Buffers: shared hit=30
  ->  Index Scan using idx_karantina_durum on karantina_kaydi  (cost=0.28..321.73 rows=765 width=81) (actual time=0.014..0.023 rows=50 loops=1)
        Index Cond: ((durum)::text = 'bekliyor'::text)
        Buffers: shared hit=30
Planning Time: 0.024 ms
Execution Time: 0.038 ms
```

### Q9 — Sensörün aktif kalibrasyon katsayısı
- **Hedef İndeks:** `idx_kalibrasyon_sensor_aktif`

**İndekssiz Plan:**
```text
Limit  (cost=25.51..25.52 rows=1 width=21) (actual time=0.046..0.046 rows=1 loops=1)
  Buffers: shared hit=13
  ->  Sort  (cost=25.51..25.52 rows=1 width=21) (actual time=0.045..0.046 rows=1 loops=1)
        Sort Key: uygulama_zamani DESC
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=13
        ->  Seq Scan on kalibrasyon  (cost=0.00..25.50 rows=1 width=21) (actual time=0.035..0.036 rows=1 loops=1)
              Filter: (aktif AND (sensor_id = 1))
              Rows Removed by Filter: 999
              Buffers: shared hit=13
Planning Time: 0.023 ms
Execution Time: 0.067 ms
```

**İndeksli Plan:**
```text
Limit  (cost=8.18..8.19 rows=1 width=21) (actual time=0.017..0.017 rows=1 loops=1)
  Buffers: shared hit=2
  ->  Sort  (cost=8.18..8.19 rows=1 width=21) (actual time=0.017..0.017 rows=1 loops=1)
        Sort Key: uygulama_zamani DESC
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=2
        ->  Index Scan using idx_kalibrasyon_sensor_aktif on kalibrasyon  (cost=0.15..8.17 rows=1 width=21) (actual time=0.008..0.008 rows=1 loops=1)
              Index Cond: ((sensor_id = 1) AND (aktif = true))
              Buffers: shared hit=2
Planning Time: 0.030 ms
Execution Time: 0.033 ms
```
