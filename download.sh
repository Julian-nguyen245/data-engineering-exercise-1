#!/usr/bin/env bash
# Tải 2 file IMDb và chỉ giữ N dòng dữ liệu đầu (mặc định 2.700.000) + header.
# Dữ liệu được giải nén theo luồng nên không cần lưu file .gz trên đĩa.
# Dùng: ./download.sh [N]
set -u
N=${1:-2700000}
cd "$(dirname "$0")"
for f in title.basics title.akas; do
  echo "Đang tải $f ..."
  curl -s "https://datasets.imdbws.com/$f.tsv.gz" | gunzip 2>/dev/null | head -n $((N + 1)) > "$f.tsv"
done
wc -l title.basics.tsv title.akas.tsv
