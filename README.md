# Homework: tối ưu mệnh đề WHERE / GROUP BY / HAVING trên dữ liệu IMDb (PostgreSQL)

## Họ và tên: Nguyễn Trung Hiếu - MSV: 23001606

## Yêu cầu

Dùng dữ liệu của bài tập trước, tìm các câu query chứng minh rằng tối ưu mệnh đề
`WHERE` / `GROUP BY` / `HAVING` có thể cải thiện hiệu năng:

- 2 câu query chỉ khác nhau ở `WHERE` và có cùng output
- 2 câu query chỉ khác nhau ở `GROUP BY` và có cùng output
- 2 câu query chỉ khác nhau ở `HAVING` và có cùng output

## Dữ liệu

Dataset [IMDb Non-Commercial Datasets](https://datasets.imdbws.com/) (bản ngày 30/11/2026), giống bài trước:
`title.basics.tsv` và `title.akas.tsv`. File TSV không được đưa lên Git (xem `.gitignore`).

Máy chỉ còn khoảng 660 MB đĩa trống, không đủ cho bản đầy đủ (khoảng 4,2 GB sau giải nén),
nên `download.sh` giải nén theo luồng và chỉ giữ **2.700.000 dòng đầu** của mỗi file
(giống `--limit 2700000` ở bài trước).

| Bảng | Số dòng |
|---|---|
| `title_basics` | 2.700.000 |
| `title_akas` | 2.700.000 |
| `title_genres` | 4.309.098 |
| `genres` | 28 |

## Các file trong thư mục

| File | Vai trò |
|---|---|
| `download.sh` | Tải 2 file IMDb, giải nén theo luồng, giữ N dòng đầu (mặc định 2.700.000). |
| `schema.sql`, `constraints.sql`, `common.py`, `bulk_load.py` | Lấy từ bài trước: tạo bảng, nạp bằng `COPY`, rồi thêm khóa ngoại, index và `ANALYZE`. |
| `queries.py` | Các cặp query (chậm / nhanh). Mỗi cặp chỉ khác nhau đúng 1 mệnh đề. |
| `benchmark.py` | Chạy từng cặp, kiểm tra 2 query cho **cùng kết quả**, đo thời gian và lưu plan vào `plans/`. |
| `plans/*.txt` | Output `EXPLAIN ANALYZE` của cả 2 query trong mỗi cặp. |

Index có sẵn (từ khóa chính và `constraints.sql`):
`title_basics(tconst)`, `title_akas(title_id, ordering)`, `title_genres(tconst, genre_id)`,
`idx_akas_region(region)`, `idx_basics_type_year(title_type, start_year)`, `idx_tg_genre(genre_id)`.

## Hướng dẫn chạy

```bash
docker start pg                                   # PostgreSQL 16 trong Docker (xem bài trước)
export PGPASSWORD=<mật khẩu>
pip install psycopg2-binary

./download.sh                                     # tải dữ liệu
docker exec -i pg psql -U postgres < schema.sql   # tạo bảng
python bulk_load.py                               # nạp dữ liệu bằng COPY
docker exec -i pg psql -U postgres < constraints.sql
python benchmark.py                               # so sánh, mặc định đo 5 lần mỗi query
python benchmark.py --only W1 H2 --runs 3         # chỉ chạy một số cặp
```

Cách đo: mỗi query chạy 1 lần để làm nóng cache, sau đó đo 5 lần (thời gian chạy và lấy toàn bộ
kết quả về client), lấy **trung vị**. Hai query được coi là cùng output khi danh sách dòng
trả về giống nhau sau khi sắp xếp. Plan lấy bằng `EXPLAIN (ANALYZE, TIMING OFF)` vì trên máy này
đo thời gian từng node làm query chậm đi vài lần.

## Kết quả

PostgreSQL 16.16, cấu hình mặc định (`work_mem = 4MB`, `shared_buffers = 128MB`).

| Cặp | Mệnh đề | Số dòng | Cùng output | Chậm (ms) | Nhanh (ms) | Nhanh hơn |
|---|---|---:|:---:|---:|---:|---:|
| W1 | `WHERE` | 3.483 | có | 157,7 | 3,6 | **43,6x** |
| W2 | `WHERE` | 5 | có | 1.155,4 | 0,3 | **~4.000x** |
| G1 | `GROUP BY` | 420.368 | có | 1.622,1 | 875,9 | **1,9x** |
| H1 | `HAVING` | 3.087 | có | 742,2 | 24,5 | **30,3x** |
| H2 | `HAVING` | 27.007 | có | 1.812,6 | 282,6 | **6,4x** |

Plan chi tiết của từng cặp nằm trong `plans/<id>.txt`.

---

### W1. `WHERE`: không bọc cột có index trong hàm

```sql
-- Chậm: 157,7 ms
SELECT a.title_id, a.title FROM title_akas a
WHERE upper(a.region) = 'VN';

-- Nhanh: 3,6 ms
SELECT a.title_id, a.title FROM title_akas a
WHERE a.region = 'VN';
```

- **Cùng output:** cột `region` của IMDb luôn viết hoa (đã kiểm tra: không có dòng nào có
  `region <> upper(region)`), nên `upper(region) = 'VN'` tương đương `region = 'VN'`.
- **Vì sao nhanh hơn:** index `idx_akas_region` lưu giá trị `region`, không lưu `upper(region)`.
  Khi cột bị bọc trong hàm, PostgreSQL không dùng được index nên phải **Seq Scan** cả
  2,7 triệu dòng và gọi `upper()` cho từng dòng. Viết điều kiện trực tiếp trên cột
  (điều kiện *sargable*) thì planner dùng **Bitmap Index Scan** và chỉ đọc 3.483 dòng cần lấy.

### W2. `WHERE`: `NOT EXISTS` thay cho `NOT IN (subquery)`

Tìm các tvSpecial năm 1950 không có tên phụ nào trong `title_akas`:

```sql
-- Chậm: 1.155,4 ms
SELECT b.tconst, b.primary_title FROM title_basics b
WHERE b.title_type = 'tvSpecial' AND b.start_year = 1950
  AND b.tconst NOT IN (SELECT a.title_id FROM title_akas a);

-- Nhanh: 0,3 ms
SELECT b.tconst, b.primary_title FROM title_basics b
WHERE b.title_type = 'tvSpecial' AND b.start_year = 1950
  AND NOT EXISTS (SELECT 1 FROM title_akas a WHERE a.title_id = b.tconst);
```

- **Cùng output:** `title_akas.title_id` là `NOT NULL` nên `NOT IN` và `NOT EXISTS` cho cùng kết quả.
  (Nếu subquery có `NULL` thì `NOT IN` luôn trả về rỗng, đây cũng là một lý do nên dùng `NOT EXISTS`.)
- **Vì sao nhanh hơn:** vì lý do `NULL` ở trên, PostgreSQL không đổi được `NOT IN` thành anti join.
  Kết quả subquery (2,7 triệu dòng) không vừa `work_mem` để băm (hashed subplan), nên với **mỗi**
  dòng bên ngoài, planner duyệt lại danh sách 2,7 triệu `title_id` (plan: `Materialize ... loops=6`,
  tổng ~14 triệu dòng). `NOT EXISTS` được đổi thành **Nested Loop Anti Join**: mỗi dòng bên ngoài
  chỉ tra 1 lần trên index khóa chính `title_akas_pkey`.
  Chỉ với 6 dòng bên ngoài đã chậm hơn ~4.000 lần; với nhiều dòng hơn (ví dụ `tvMovie` năm 1995)
  câu `NOT IN` chạy gần 10 phút vẫn chưa xong.

### G1. `GROUP BY`: gom nhóm theo khóa, không thêm cột text thừa

Đếm số tên phụ (akas) của mỗi phim, kèm tên và năm:

```sql
-- Chậm: 1.622,1 ms
SELECT a.title_id, b.primary_title, b.start_year, count(*) AS n_akas
FROM title_akas a JOIN title_basics b ON b.tconst = a.title_id
GROUP BY b.primary_title, b.start_year, a.title_id;

-- Nhanh: 875,9 ms
SELECT a.title_id, b.primary_title, b.start_year, count(*) AS n_akas
FROM title_akas a JOIN title_basics b ON b.tconst = a.title_id
GROUP BY a.title_id, b.tconst;
```

- **Cùng output:** `b.tconst` là khóa chính nên `primary_title`, `start_year` phụ thuộc hàm vào nó.
  Nhóm theo `(title_id, tconst)` cho đúng các nhóm như khi nhóm theo `(primary_title, start_year, title_id)`,
  và PostgreSQL vẫn cho phép `SELECT b.primary_title, b.start_year` mà không cần đưa vào `GROUP BY`.
- **Vì sao nhanh hơn:**
  - Bản chậm có khóa nhóm bắt đầu bằng cột text dài `primary_title`, không khớp thứ tự của
    Merge Join (đã sắp theo `title_id`). Planner phải dùng **HashAggregate** với 420 nghìn nhóm
    có khóa rộng, vượt `work_mem` và phải ghi ra đĩa (`Batches: 65, Disk Usage: 126600kB`).
  - Bản nhanh nhóm theo khóa ngắn, đúng thứ tự dữ liệu đã được sắp từ index khóa chính,
    nên dùng **GroupAggregate** chạy theo luồng: không băm, không sắp xếp lại, không ghi đĩa.
  - PostgreSQL tự bỏ các cột phụ thuộc vào khóa chính khỏi `GROUP BY` (vì vậy plan nhanh chỉ còn
    `Group Key: a.title_id`), nhưng chỉ khi khóa chính đó có trong `GROUP BY`. Ở bản chậm chỉ có
    `a.title_id` (không phải khóa chính của `title_akas`) nên planner phải giữ nguyên 3 cột.

### H1. `HAVING`: điều kiện không cần hàm gộp thì viết sao cho được lọc trước khi gộp

Đếm số tên phụ của các phim (`movie`) năm 1995:

```sql
-- Chậm: 742,2 ms
SELECT b.tconst, b.primary_title, count(*) AS n_akas
FROM title_basics b JOIN title_akas a ON a.title_id = b.tconst
GROUP BY b.tconst
HAVING max(b.title_type) = 'movie' AND max(b.start_year) = 1995;

-- Nhanh: 24,5 ms
SELECT b.tconst, b.primary_title, count(*) AS n_akas
FROM title_basics b JOIN title_akas a ON a.title_id = b.tconst
GROUP BY b.tconst
HAVING b.title_type = 'movie' AND b.start_year = 1995;
```

- **Cùng output:** mỗi nhóm là 1 phim (`GROUP BY b.tconst`), nên trong nhóm `title_type` và `start_year`
  chỉ có 1 giá trị, `max(x) = x`.
- **Vì sao nhanh hơn:** điều kiện trong `HAVING` có hàm gộp chỉ kiểm tra được **sau** khi gộp, nên bản chậm
  phải join và gộp toàn bộ 2,7 triệu dòng thành 420 nghìn nhóm rồi bỏ 417 nghìn nhóm.
  Ở bản nhanh, điều kiện `HAVING` không có hàm gộp nên PostgreSQL tự chuyển nó xuống thành `WHERE`.
  Khi đó lọc được trước khi join (dùng index `idx_basics_type_year`), chỉ còn 3.426 phim cần join và gộp.
  Bài học: chỉ đặt vào `HAVING` những điều kiện thật sự cần giá trị gộp; điều kiện trên từng dòng nên
  viết ở dạng có thể lọc trước (tốt nhất là ghi thẳng vào `WHERE`).

### H2. `HAVING`: dùng hàm gộp sẵn có thay cho subquery tương quan

Các phim có từ 20 tên phụ trở lên:

```sql
-- Chậm: 1.812,6 ms
SELECT a.title_id, count(*) AS n_akas
FROM title_akas a
GROUP BY a.title_id
HAVING (SELECT count(*) FROM title_akas x WHERE x.title_id = a.title_id) >= 20;

-- Nhanh: 282,6 ms
SELECT a.title_id, count(*) AS n_akas
FROM title_akas a
GROUP BY a.title_id
HAVING count(*) >= 20;
```

- **Cùng output:** subquery đếm lại đúng số dòng của nhóm, bằng `count(*)` của nhóm.
- **Vì sao nhanh hơn:** subquery tương quan trong `HAVING` được chạy lại cho **từng nhóm**
  (plan: `SubPlan 1 ... loops=420368`), tức hơn 420 nghìn lần tra index và đọc lại dữ liệu đã đọc.
  `count(*)` thì được tính ngay trong lúc gộp, không phải đọc thêm gì.

## Kết luận

- **`WHERE`:** viết điều kiện trực tiếp trên cột (không bọc trong hàm hoặc ép kiểu) để dùng được index.
  Dùng `NOT EXISTS` thay cho `NOT IN (subquery)`, vừa nhanh hơn vừa không bị lỗi khi có `NULL`.
- **`GROUP BY`:** nhóm theo khóa ngắn (khóa chính) thay vì nhiều cột text dài; các cột phụ thuộc
  vào khóa chính vẫn `SELECT` được. Thứ tự khóa nhóm khớp với index giúp gộp theo luồng, không phải băm.
- **`HAVING`:** chỉ dùng cho điều kiện trên giá trị gộp. Điều kiện trên từng dòng phải lọc được trước khi
  gộp. Không dùng subquery tương quan khi hàm gộp đã có sẵn giá trị.
- Luôn kiểm tra bằng `EXPLAIN ANALYZE`: cùng kết quả nhưng plan khác nhau có thể chênh hàng chục đến hàng nghìn lần.
