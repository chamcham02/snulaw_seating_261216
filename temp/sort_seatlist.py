"""
seatlist CSV를 열람실(config.yaml의 valid_rooms 순서) → 좌석번호(숫자) 순으로 정렬하여 덮어씁니다.
valid_rooms에 없는 열람실은 맨 뒤에 이름순으로 둡니다.

사용법: python temp/sort_seatlist.py [파일경로]
기본값: input/seatlist.csv
"""

import csv
import sys
import os

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, BASE_DIR)
from config import load_config  # noqa: E402


def sort_seatlist(filepath, room_order):
    with open(filepath, mode='rt', encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = [row for row in reader if len(row) >= 3]

    before = len(rows)
    order = {room: i for i, room in enumerate(room_order)}

    # 열람실(valid_rooms 순서) → 좌석번호(숫자) 순 정렬
    rows.sort(key=lambda r: (order.get(r[0], len(order)), r[0], int(r[1])))

    with open(filepath, mode='wt', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(header)
        writer.writerows(rows)

    print(f"[+] {filepath}: {before}행 정렬 완료")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = os.path.join(BASE_DIR, "input", "seatlist.csv")
    config = load_config(os.path.join(BASE_DIR, "config.yaml"))
    sort_seatlist(path, config['valid_rooms'])
