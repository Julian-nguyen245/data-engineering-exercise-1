"""Chạy từng cặp query trong queries.py: kiểm tra 2 query cho cùng kết quả,
đo thời gian (trung vị của N lần chạy, sau 1 lần chạy làm nóng cache)
và lưu execution plan vào thư mục plans/.

Dùng: python benchmark.py [--runs N] [--only W1 H2 ...]
"""
import argparse, statistics, time

from common import DIR, connect
from queries import PAIRS

PLANS = DIR / 'plans'


def timed(cur, sql, runs):
    cur.execute(sql)                      # làm nóng cache
    rows = cur.fetchall()
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        cur.execute(sql)
        cur.fetchall()
        times.append(time.perf_counter() - t0)
    return rows, statistics.median(times) * 1000


def plan(cur, sql):
    # TIMING OFF: đo thời gian từng node làm chậm đáng kể query, nên chỉ lấy số dòng
    cur.execute('EXPLAIN (ANALYZE, TIMING OFF, SUMMARY OFF) ' + sql)
    return '\n'.join(r[0] for r in cur.fetchall())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', type=int, default=5, help='số lần đo mỗi query (mặc định 5)')
    ap.add_argument('--only', nargs='*', help='chỉ chạy các cặp có id này')
    args = ap.parse_args()

    PLANS.mkdir(exist_ok=True)
    conn = connect()
    conn.autocommit = True
    results = []
    with conn.cursor() as cur:
        for p in PAIRS:
            if args.only and p['id'] not in args.only:
                continue
            print(f"[{p['id']}] {p['title']} ...", flush=True)
            slow_rows, slow_ms = timed(cur, p['slow'], args.runs)
            fast_rows, fast_ms = timed(cur, p['fast'], args.runs)
            same = sorted(slow_rows) == sorted(fast_rows)
            (PLANS / f"{p['id']}.txt").write_text(
                f"-- {p['id']} ({p['clause']}): {p['title']}\n\n"
                f"-- CHẬM ({slow_ms:.1f} ms)\n{p['slow'].strip()};\n\n{plan(cur, p['slow'])}\n\n"
                f"-- NHANH ({fast_ms:.1f} ms)\n{p['fast'].strip()};\n\n{plan(cur, p['fast'])}\n",
                encoding='utf-8')
            results.append((p, len(slow_rows), same, slow_ms, fast_ms))
    conn.close()

    print(f'\n{"id":<4}{"mệnh đề":<10}{"số dòng":>10}{"cùng output":>13}'
          f'{"chậm (ms)":>12}{"nhanh (ms)":>12}{"nhanh hơn":>11}')
    for p, n, same, s, f in results:
        print(f"{p['id']:<4}{p['clause']:<10}{n:>10,}{'có' if same else 'KHÔNG':>13}"
              f'{s:>12.1f}{f:>12.1f}{s / f:>10.1f}x')


if __name__ == '__main__':
    main()
