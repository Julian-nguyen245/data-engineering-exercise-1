"""Các cặp query dùng để so sánh. Mỗi cặp chỉ khác nhau đúng 1 mệnh đề
(WHERE, GROUP BY hoặc HAVING) và trả về cùng một kết quả.

`slow`: cách viết chưa tối ưu, `fast`: cách viết đã tối ưu.
"""

PAIRS = [
    # ------------------------------------------------------------------ WHERE
    dict(
        id='W1', clause='WHERE',
        title='Không bọc cột có index trong hàm',
        slow="""
SELECT a.title_id, a.title
FROM title_akas a
WHERE upper(a.region) = 'VN'""",
        fast="""
SELECT a.title_id, a.title
FROM title_akas a
WHERE a.region = 'VN'""",
    ),
    dict(
        id='W2', clause='WHERE',
        title='NOT EXISTS thay cho NOT IN (subquery)',
        slow="""
SELECT b.tconst, b.primary_title
FROM title_basics b
WHERE b.title_type = 'tvSpecial' AND b.start_year = 1950
  AND b.tconst NOT IN (SELECT a.title_id FROM title_akas a)""",
        fast="""
SELECT b.tconst, b.primary_title
FROM title_basics b
WHERE b.title_type = 'tvSpecial' AND b.start_year = 1950
  AND NOT EXISTS (SELECT 1 FROM title_akas a WHERE a.title_id = b.tconst)""",
    ),
    # --------------------------------------------------------------- GROUP BY
    dict(
        id='G1', clause='GROUP BY',
        title='Gom nhóm theo khóa, không thêm cột text thừa',
        slow="""
SELECT a.title_id, b.primary_title, b.start_year, count(*) AS n_akas
FROM title_akas a
JOIN title_basics b ON b.tconst = a.title_id
GROUP BY b.primary_title, b.start_year, a.title_id""",
        fast="""
SELECT a.title_id, b.primary_title, b.start_year, count(*) AS n_akas
FROM title_akas a
JOIN title_basics b ON b.tconst = a.title_id
GROUP BY a.title_id, b.tconst""",
    ),
    # ----------------------------------------------------------------- HAVING
    dict(
        id='H1', clause='HAVING',
        title='Điều kiện không cần hàm gộp: để planner lọc trước khi gộp',
        slow="""
SELECT b.tconst, b.primary_title, count(*) AS n_akas
FROM title_basics b
JOIN title_akas a ON a.title_id = b.tconst
GROUP BY b.tconst
HAVING max(b.title_type) = 'movie' AND max(b.start_year) = 1995""",
        fast="""
SELECT b.tconst, b.primary_title, count(*) AS n_akas
FROM title_basics b
JOIN title_akas a ON a.title_id = b.tconst
GROUP BY b.tconst
HAVING b.title_type = 'movie' AND b.start_year = 1995""",
    ),
    dict(
        id='H2', clause='HAVING',
        title='Dùng hàm gộp sẵn có thay cho subquery tương quan',
        slow="""
SELECT a.title_id, count(*) AS n_akas
FROM title_akas a
GROUP BY a.title_id
HAVING (SELECT count(*) FROM title_akas x WHERE x.title_id = a.title_id) >= 20""",
        fast="""
SELECT a.title_id, count(*) AS n_akas
FROM title_akas a
GROUP BY a.title_id
HAVING count(*) >= 20""",
    ),
]
