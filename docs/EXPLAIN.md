# Планы выполнения аналитических запросов

Сгенерировано `scripts/explain.sh` на PostgreSQL 
`16.13 (Ubuntu 16.13-0ubuntu0.24.04.1)`.

**Объём данных:** компании: 500, тендеры: 50000, лоты: 100001, ставки: 212197, история: 125002

Для каждого запроса приведены два плана: реальный и контрольный,
снятый с `enable_indexscan = off` / `enable_bitmapscan = off`.
Разница между ними и есть вклад индексов из `sql/01_schema.sql`.

## Запрос 1. Топ-3 исполнителя за месяц

Источник: `sql/queries/top_contractors.sql`

### План с индексами

```
Sort  (cost=6550.18..6551.43 rows=500 width=168) (actual time=34.788..34.794 rows=3 loops=1)
  Sort Key: (rank() OVER (?)), co.name
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=14018
  ->  WindowAgg  (cost=6511.52..6527.77 rows=500 width=168) (actual time=34.745..34.756 rows=3 loops=1)
        Run Condition: (rank() OVER (?) <= 3)
        Buffers: shared hit=14012
        ->  Sort  (cost=6511.52..6512.77 rows=500 width=160) (actual time=34.733..34.738 rows=4 loops=1)
              Sort Key: (sum((sum(b.amount)))) DESC
              Sort Method: quicksort  Memory: 73kB
              Buffers: shared hit=14012
              ->  GroupAggregate  (cost=6469.25..6489.10 rows=500 width=160) (actual time=33.597..34.549 rows=400 loops=1)
                    Group Key: co.id
                    Buffers: shared hit=14009
                    ->  Sort  (cost=6469.25..6471.47 rows=888 width=120) (actual time=33.587..33.682 rows=1935 loops=1)
                          Sort Key: co.id
                          Sort Method: quicksort  Memory: 242kB
                          Buffers: shared hit=14009
                          ->  Hash Join  (cost=6389.98..6425.77 rows=888 width=120) (actual time=29.772..32.981 rows=1935 loops=1)
                                Hash Cond: (ct.company_id = co.id)
                                Buffers: shared hit=14009
                                ->  Hash Join  (cost=6370.73..6404.16 rows=888 width=72) (actual time=29.538..32.374 rows=1935 loops=1)
                                      Hash Cond: (t.winner_contractor_id = ct.id)
                                      Buffers: shared hit=14001
                                      ->  GroupAggregate  (cost=6356.73..6378.93 rows=888 width=80) (actual time=29.358..31.801 rows=1935 loops=1)
                                            Group Key: t.id
                                            Buffers: shared hit=13996
                                            ->  Sort  (cost=6356.73..6358.95 rows=888 width=32) (actual time=29.348..29.535 rows=3868 loops=1)
                                                  Sort Key: t.id
                                                  Sort Method: quicksort  Memory: 337kB
                                                  Buffers: shared hit=13996
                                                  ->  Nested Loop  (cost=2003.71..6313.24 rows=888 width=32) (actual time=2.226..28.309 rows=3868 loops=1)
                                                        Buffers: shared hit=13996
                                                        ->  Hash Join  (cost=2003.42..5306.95 rows=2402 width=32) (actual time=2.201..21.975 rows=3868 loops=1)
                                                              Hash Cond: (l.tender_id = t.id)
                                                              Buffers: shared hit=2392
                                                              ->  Seq Scan on lots l  (cost=0.00..3041.01 rows=100001 width=24) (actual time=0.003..7.641 rows=100001 loops=1)
                                                                    Buffers: shared hit=2041
                                                              ->  Hash  (cost=1988.41..1988.41 rows=1201 width=16) (actual time=2.162..2.163 rows=1935 loops=1)
                                                                    Buckets: 2048  Batches: 1  Memory Usage: 107kB
                                                                    Buffers: shared hit=351
                                                                    ->  Bitmap Heap Scan on tenders t  (cost=44.61..1988.41 rows=1201 width=16) (actual time=0.264..1.820 rows=1935 loops=1)
                                                                          Recheck Cond: ((closed_at >= (date_trunc('month'::text, now()) - '1 mon'::interval)) AND (closed_at < date_trunc('month'::text, now())) AND (status = 'won'::tender_status))
                                                                          Heap Blocks: exact=337
                                                                          Buffers: shared hit=351
                                                                          ->  Bitmap Index Scan on ix_tenders_won_closed  (cost=0.00..44.31 rows=1201 width=0) (actual time=0.223..0.224 rows=1935 loops=1)
                                                                                Index Cond: ((closed_at >= (date_trunc('month'::text, now()) - '1 mon'::interval)) AND (closed_at < date_trunc('month'::text, now())))
                                                                                Buffers: shared hit=14
                                                        ->  Index Scan using uq_bids_single_winner on bids b  (cost=0.29..0.41 rows=1 width=16) (actual time=0.001..0.001 rows=1 loops=3868)
                                                              Index Cond: (lot_id = l.id)
                                                              Buffers: shared hit=11604
                                      ->  Hash  (cost=9.00..9.00 rows=400 width=16) (actual time=0.154..0.155 rows=400 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 27kB
                                            Buffers: shared hit=5
                                            ->  Seq Scan on contractors ct  (cost=0.00..9.00 rows=400 width=16) (actual time=0.006..0.089 rows=400 loops=1)
                                                  Buffers: shared hit=5
                                ->  Hash  (cost=13.00..13.00 rows=500 width=56) (actual time=0.214..0.214 rows=500 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 52kB
                                      Buffers: shared hit=8
                                      ->  Seq Scan on companies co  (cost=0.00..13.00 rows=500 width=56) (actual time=0.006..0.095 rows=500 loops=1)
                                            Buffers: shared hit=8
Planning:
  Buffers: shared hit=552 read=2
Planning Time: 2.511 ms
Execution Time: 35.046 ms
```

### Контрольный план без индексных доступов

```
Sort  (cost=11227.23..11228.48 rows=500 width=168) (actual time=54.238..54.523 rows=3 loops=1)
  Sort Key: (rank() OVER (?)), co.name
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=6714
  ->  WindowAgg  (cost=11188.56..11204.81 rows=500 width=168) (actual time=54.203..54.495 rows=3 loops=1)
        Run Condition: (rank() OVER (?) <= 3)
        Buffers: shared hit=6711
        ->  Sort  (cost=11188.56..11189.81 rows=500 width=160) (actual time=54.172..54.457 rows=4 loops=1)
              Sort Key: (sum((sum(b.amount)))) DESC
              Sort Method: quicksort  Memory: 73kB
              Buffers: shared hit=6711
              ->  GroupAggregate  (cost=11146.30..11166.15 rows=500 width=160) (actual time=52.787..54.062 rows=400 loops=1)
                    Group Key: co.id
                    Buffers: shared hit=6708
                    ->  Sort  (cost=11146.30..11148.52 rows=888 width=120) (actual time=52.776..53.153 rows=1935 loops=1)
                          Sort Key: co.id
                          Sort Method: quicksort  Memory: 242kB
                          Buffers: shared hit=6708
                          ->  Hash Join  (cost=10997.61..11102.81 rows=888 width=120) (actual time=44.819..50.409 rows=1935 loops=1)
                                Hash Cond: (ct.company_id = co.id)
                                Buffers: shared hit=6708
                                ->  Hash Join  (cost=10978.36..11081.21 rows=888 width=72) (actual time=44.600..49.712 rows=1935 loops=1)
                                      Hash Cond: (t.winner_contractor_id = ct.id)
                                      Buffers: shared hit=6700
                                      ->  Finalize GroupAggregate  (cost=10964.36..11055.98 rows=888 width=80) (actual time=44.437..49.074 rows=1935 loops=1)
                                            Group Key: t.id
                                            Buffers: shared hit=6695
                                            ->  Gather Merge  (cost=10964.36..11036.13 rows=522 width=80) (actual time=44.424..46.527 rows=1977 loops=1)
                                                  Workers Planned: 1
                                                  Workers Launched: 1
                                                  Buffers: shared hit=6695
                                                  ->  Partial GroupAggregate  (cost=9964.35..9977.40 rows=522 width=80) (actual time=40.918..42.386 rows=988 loops=2)
                                                        Group Key: t.id
                                                        Buffers: shared hit=6695
                                                        ->  Sort  (cost=9964.35..9965.65 rows=522 width=32) (actual time=40.901..41.015 rows=1934 loops=2)
                                                              Sort Key: t.id
                                                              Sort Method: quicksort  Memory: 159kB
                                                              Buffers: shared hit=6695
                                                              Worker 0:  Sort Method: quicksort  Memory: 227kB
                                                              ->  Parallel Hash Join  (cost=5866.51..9940.78 rows=522 width=32) (actual time=25.589..39.828 rows=1934 loops=2)
                                                                    Hash Cond: (b.lot_id = l.id)
                                                                    Buffers: shared hit=6658
                                                                    ->  Parallel Seq Scan on bids b  (cost=0.00..3991.27 rows=21748 width=16) (actual time=0.007..12.018 rows=18752 loops=2)
                                                                          Filter: (status = 'winner'::bid_status)
                                                                          Rows Removed by Filter: 87347
                                                                          Buffers: shared hit=2431
                                                                    ->  Parallel Hash  (cost=5848.84..5848.84 rows=1413 width=32) (actual time=25.003..25.007 rows=1934 loops=2)
                                                                          Buckets: 4096  Batches: 1  Memory Usage: 352kB
                                                                          Buffers: shared hit=4215
                                                                          ->  Parallel Hash Join  (cost=3065.18..5848.84 rows=1413 width=32) (actual time=11.944..23.425 rows=1934 loops=2)
                                                                                Hash Cond: (l.tender_id = t.id)
                                                                                Buffers: shared hit=4215
                                                                                ->  Parallel Seq Scan on lots l  (cost=0.00..2629.24 rows=58824 width=24) (actual time=0.005..4.657 rows=50000 loops=2)
                                                                                      Buffers: shared hit=2041
                                                                                ->  Parallel Hash  (cost=3056.35..3056.35 rows=706 width=16) (actual time=11.769..11.771 rows=968 loops=2)
                                                                                      Buckets: 2048  Batches: 1  Memory Usage: 144kB
                                                                                      Buffers: shared hit=2174
                                                                                      ->  Parallel Seq Scan on tenders t  (cost=0.00..3056.35 rows=706 width=16) (actual time=0.026..11.023 rows=968 loops=2)
                                                                                            Filter: ((status = 'won'::tender_status) AND (closed_at < date_trunc('month'::text, now())) AND (closed_at >= (date_trunc('month'::text, now()) - '1 mon'::interval)))
                                                                                            Rows Removed by Filter: 24032
                                                                                            Buffers: shared hit=2174
                                      ->  Hash  (cost=9.00..9.00 rows=400 width=16) (actual time=0.143..0.144 rows=400 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 27kB
                                            Buffers: shared hit=5
                                            ->  Seq Scan on contractors ct  (cost=0.00..9.00 rows=400 width=16) (actual time=0.005..0.081 rows=400 loops=1)
                                                  Buffers: shared hit=5
                                ->  Hash  (cost=13.00..13.00 rows=500 width=56) (actual time=0.200..0.200 rows=500 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 52kB
                                      Buffers: shared hit=8
                                      ->  Seq Scan on companies co  (cost=0.00..13.00 rows=500 width=56) (actual time=0.005..0.092 rows=500 loops=1)
                                            Buffers: shared hit=8
Planning:
  Buffers: shared hit=554
Planning Time: 2.135 ms
Execution Time: 54.782 ms
```

## Запрос 2. Эффективность заказчиков

Источник: `sql/queries/customer_efficiency.sql`

### План с индексами

```
Sort  (cost=80548.32..80549.57 rows=500 width=272) (actual time=839.681..839.694 rows=100 loops=1)
  Sort Key: (rank() OVER (?))
  Sort Method: quicksort  Memory: 40kB
  Buffers: shared hit=77895, temp read=1157 written=1160
  ->  WindowAgg  (cost=80498.41..80525.91 rows=500 width=272) (actual time=839.280..839.579 rows=100 loops=1)
        Buffers: shared hit=77895, temp read=1157 written=1160
        ->  Sort  (cost=80498.41..80499.66 rows=500 width=248) (actual time=839.261..839.277 rows=100 loops=1)
              Sort Key: (sum(ts.start_price)) DESC
              Sort Method: quicksort  Memory: 41kB
              Buffers: shared hit=77895, temp read=1157 written=1160
              ->  GroupAggregate  (cost=75946.65..80475.99 rows=500 width=248) (actual time=786.929..838.999 rows=100 loops=1)
                    Group Key: co.id
                    Buffers: shared hit=77892, temp read=1157 written=1160
                    ->  Merge Join  (cost=75946.65..77180.33 rows=82079 width=204) (actual time=786.309..800.482 rows=40952 loops=1)
                          Merge Cond: (ts.customer_company_id = co.id)
                          Buffers: shared hit=77884, temp read=1157 written=1160
                          ->  Sort  (cost=75911.23..76116.43 rows=82079 width=156) (actual time=786.051..792.222 rows=40952 loops=1)
                                Sort Key: ts.customer_company_id
                                Sort Method: external merge  Disk: 2936kB
                                Buffers: shared hit=77876, temp read=1157 written=1160
                                ->  Subquery Scan on ts  (cost=57832.91..62757.65 rows=82079 width=156) (actual time=613.450..716.075 rows=40952 loops=1)
                                      Buffers: shared hit=77876, temp read=790 written=792
                                      ->  GroupAggregate  (cost=57832.91..61936.86 rows=82079 width=180) (actual time=613.448..711.518 rows=40952 loops=1)
                                            Group Key: t.id, tc.closed_at, tc.activated_at
                                            Buffers: shared hit=77876, temp read=790 written=792
                                            ->  Sort  (cost=57832.91..58038.10 rows=82079 width=116) (actual time=613.423..624.270 rows=81791 loops=1)
                                                  Sort Key: t.id, tc.closed_at, tc.activated_at
                                                  Sort Method: external merge  Disk: 6320kB
                                                  Buffers: shared hit=77876, temp read=790 written=792
                                                  ->  Hash Left Join  (cost=10095.07..46082.82 rows=82079 width=116) (actual time=155.370..511.937 rows=81791 loops=1)
                                                        Hash Cond: (t.id = tc.tender_id)
                                                        Buffers: shared hit=77873
                                                        ->  Hash Join  (cost=3564.75..39337.01 rows=82079 width=100) (actual time=46.757..376.585 rows=81791 loops=1)
                                                              Hash Cond: (l.tender_id = t.id)
                                                              Buffers: shared hit=75673
                                                              ->  GroupAggregate  (cost=2.76..34512.49 rows=100001 width=96) (actual time=0.357..302.056 rows=100001 loops=1)
                                                                    Group Key: l.id
                                                                    Buffers: shared hit=73499
                                                                    ->  Incremental Sort  (cost=2.76..30860.02 rows=212197 width=44) (actual time=0.349..211.737 rows=234694 loops=1)
                                                                          Sort Key: l.id, b.contractor_id
                                                                          Presorted Key: l.id
                                                                          Full-sort Groups: 7125  Sort Method: quicksort  Average Memory: 27kB  Peak Memory: 27kB
                                                                          Buffers: shared hit=73499
                                                                          ->  Merge Left Join  (cost=2.50..25055.95 rows=212197 width=44) (actual time=0.165..128.845 rows=234694 loops=1)
                                                                                Merge Cond: (l.id = b.lot_id)
                                                                                Buffers: shared hit=73499
                                                                                ->  Index Scan using lots_pkey on lots l  (cost=0.29..4648.31 rows=100001 width=24) (actual time=0.083..20.622 rows=100001 loops=1)
                                                                                      Buffers: shared hit=2316
                                                                                ->  Index Scan using ix_bids_lot_amount on bids b  (cost=0.42..17506.97 rows=212197 width=28) (actual time=0.076..52.696 rows=212197 loops=1)
                                                                                      Buffers: shared hit=71183
                                                              ->  Hash  (cost=3049.00..3049.00 rows=41039 width=20) (actual time=43.181..43.182 rows=40952 loops=1)
                                                                    Buckets: 65536  Batches: 1  Memory Usage: 2592kB
                                                                    Buffers: shared hit=2174
                                                                    ->  Seq Scan on tenders t  (cost=0.00..3049.00 rows=41039 width=20) (actual time=0.014..20.879 rows=40952 loops=1)
                                                                          Filter: (published_at >= (now() - '1 year'::interval))
                                                                          Rows Removed by Filter: 9048
                                                                          Buffers: shared hit=2174
                                                        ->  Hash  (cost=5946.57..5946.57 rows=46701 width=24) (actual time=104.890..104.892 rows=50000 loops=1)
                                                              Buckets: 65536  Batches: 1  Memory Usage: 3052kB
                                                              Buffers: shared hit=2200
                                                              ->  Subquery Scan on tc  (cost=5012.55..5946.57 rows=46701 width=24) (actual time=66.323..80.307 rows=50000 loops=1)
                                                                    Buffers: shared hit=2200
                                                                    ->  HashAggregate  (cost=5012.55..5479.56 rows=46701 width=24) (actual time=66.321..76.103 rows=50000 loops=1)
                                                                          Group Key: h.tender_id
                                                                          Batches: 1  Memory Usage: 5649kB
                                                                          Buffers: shared hit=2200
                                                                          ->  Seq Scan on tender_status_history h  (cost=0.00..3450.02 rows=125002 width=20) (actual time=0.011..11.066 rows=125002 loops=1)
                                                                                Buffers: shared hit=2200
                          ->  Sort  (cost=35.41..36.66 rows=500 width=56) (actual time=0.252..0.263 rows=100 loops=1)
                                Sort Key: co.id
                                Sort Method: quicksort  Memory: 66kB
                                Buffers: shared hit=8
                                ->  Seq Scan on companies co  (cost=0.00..13.00 rows=500 width=56) (actual time=0.019..0.151 rows=500 loops=1)
                                      Buffers: shared hit=8
Planning:
  Buffers: shared hit=587
Planning Time: 2.092 ms
Execution Time: 847.758 ms
```

### Контрольный план без индексных доступов

```
Sort  (cost=85455.50..85456.75 rows=500 width=272) (actual time=844.835..844.851 rows=100 loops=1)
  Sort Key: (rank() OVER (?))
  Sort Method: quicksort  Memory: 40kB
  Buffers: shared hit=8868, temp read=2965 written=2973
  ->  WindowAgg  (cost=85405.58..85433.08 rows=500 width=272) (actual time=844.535..844.804 rows=100 loops=1)
        Buffers: shared hit=8868, temp read=2965 written=2973
        ->  Sort  (cost=85405.58..85406.83 rows=500 width=248) (actual time=844.504..844.521 rows=100 loops=1)
              Sort Key: (sum(ts.start_price)) DESC
              Sort Method: quicksort  Memory: 41kB
              Buffers: shared hit=8868, temp read=2965 written=2973
              ->  GroupAggregate  (cost=80853.82..85383.17 rows=500 width=248) (actual time=793.982..844.410 rows=100 loops=1)
                    Group Key: co.id
                    Buffers: shared hit=8865, temp read=2965 written=2973
                    ->  Merge Join  (cost=80853.82..82087.51 rows=82079 width=204) (actual time=793.424..806.973 rows=40952 loops=1)
                          Merge Cond: (ts.customer_company_id = co.id)
                          Buffers: shared hit=8857, temp read=2965 written=2973
                          ->  Sort  (cost=80818.41..81023.60 rows=82079 width=156) (actual time=793.229..799.135 rows=40952 loops=1)
                                Sort Key: ts.customer_company_id
                                Sort Method: external merge  Disk: 2936kB
                                Buffers: shared hit=8849, temp read=2965 written=2973
                                ->  Subquery Scan on ts  (cost=62740.08..67664.82 rows=82079 width=156) (actual time=662.553..756.979 rows=40952 loops=1)
                                      Buffers: shared hit=8849, temp read=2598 written=2605
                                      ->  GroupAggregate  (cost=62740.08..66844.03 rows=82079 width=180) (actual time=662.552..753.014 rows=40952 loops=1)
                                            Group Key: t.id, tc.closed_at, tc.activated_at
                                            Buffers: shared hit=8849, temp read=2598 written=2605
                                            ->  Sort  (cost=62740.08..62945.28 rows=82079 width=116) (actual time=662.530..672.478 rows=81791 loops=1)
                                                  Sort Key: t.id, tc.closed_at, tc.activated_at
                                                  Sort Method: external merge  Disk: 6320kB
                                                  Buffers: shared hit=8849, temp read=2598 written=2605
                                                  ->  Hash Left Join  (cost=45329.02..50990.00 rows=82079 width=116) (actual time=376.501..556.647 rows=81791 loops=1)
                                                        Hash Cond: (t.id = tc.tender_id)
                                                        Buffers: shared hit=8846, temp read=1808 written=1813
                                                        ->  Hash Join  (cost=38798.69..44244.19 rows=82079 width=100) (actual time=270.371..424.394 rows=81791 loops=1)
                                                              Hash Cond: (l.tender_id = t.id)
                                                              Buffers: shared hit=6646, temp read=1808 written=1813
                                                              ->  GroupAggregate  (cost=35236.70..39419.67 rows=100001 width=96) (actual time=241.008..367.846 rows=100001 loops=1)
                                                                    Group Key: l.id
                                                                    Buffers: shared hit=4472, temp read=1808 written=1813
                                                                    ->  Sort  (cost=35236.70..35767.19 rows=212197 width=44) (actual time=240.991..277.436 rows=234694 loops=1)
                                                                          Sort Key: l.id, b.contractor_id
                                                                          Sort Method: external merge  Disk: 14464kB
                                                                          Buffers: shared hit=4472, temp read=1808 written=1813
                                                                          ->  Hash Right Join  (cost=4291.02..9931.52 rows=212197 width=44) (actual time=40.404..131.584 rows=234694 loops=1)
                                                                                Hash Cond: (b.lot_id = l.id)
                                                                                Buffers: shared hit=4472
                                                                                ->  Seq Scan on bids b  (cost=0.00..5083.46 rows=212197 width=28) (actual time=0.012..28.555 rows=212197 loops=1)
                                                                                      Filter: (status <> 'withdrawn'::bid_status)
                                                                                      Buffers: shared hit=2431
                                                                                ->  Hash  (cost=3041.01..3041.01 rows=100001 width=24) (actual time=39.748..39.749 rows=100001 loops=1)
                                                                                      Buckets: 131072  Batches: 1  Memory Usage: 6589kB
                                                                                      Buffers: shared hit=2041
                                                                                      ->  Seq Scan on lots l  (cost=0.00..3041.01 rows=100001 width=24) (actual time=0.007..18.715 rows=100001 loops=1)
                                                                                            Buffers: shared hit=2041
                                                              ->  Hash  (cost=3049.00..3049.00 rows=41039 width=20) (actual time=29.030..29.030 rows=40952 loops=1)
                                                                    Buckets: 65536  Batches: 1  Memory Usage: 2592kB
                                                                    Buffers: shared hit=2174
                                                                    ->  Seq Scan on tenders t  (cost=0.00..3049.00 rows=41039 width=20) (actual time=0.010..20.452 rows=40952 loops=1)
                                                                          Filter: (published_at >= (now() - '1 year'::interval))
                                                                          Rows Removed by Filter: 9048
                                                                          Buffers: shared hit=2174
                                                        ->  Hash  (cost=5946.57..5946.57 rows=46701 width=24) (actual time=105.811..105.813 rows=50000 loops=1)
                                                              Buckets: 65536  Batches: 1  Memory Usage: 3052kB
                                                              Buffers: shared hit=2200
                                                              ->  Subquery Scan on tc  (cost=5012.55..5946.57 rows=46701 width=24) (actual time=61.952..77.707 rows=50000 loops=1)
                                                                    Buffers: shared hit=2200
                                                                    ->  HashAggregate  (cost=5012.55..5479.56 rows=46701 width=24) (actual time=61.949..72.949 rows=50000 loops=1)
                                                                          Group Key: h.tender_id
                                                                          Batches: 1  Memory Usage: 5649kB
                                                                          Buffers: shared hit=2200
                                                                          ->  Seq Scan on tender_status_history h  (cost=0.00..3450.02 rows=125002 width=20) (actual time=0.015..10.912 rows=125002 loops=1)
                                                                                Buffers: shared hit=2200
                          ->  Sort  (cost=35.41..36.66 rows=500 width=56) (actual time=0.188..0.197 rows=100 loops=1)
                                Sort Key: co.id
                                Sort Method: quicksort  Memory: 66kB
                                Buffers: shared hit=8
                                ->  Seq Scan on companies co  (cost=0.00..13.00 rows=500 width=56) (actual time=0.016..0.102 rows=500 loops=1)
                                      Buffers: shared hit=8
Planning:
  Buffers: shared hit=587
Planning Time: 2.080 ms
Execution Time: 848.370 ms
```

