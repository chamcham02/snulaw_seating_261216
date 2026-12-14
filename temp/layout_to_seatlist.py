"""
좌석 배치도 엑셀(xlsx)에서 seatlist.csv를 만듭니다.

배치도 규칙
  - 시트 이름 = 열람실 이름 (config.yaml의 valid_rooms, 설문 선택지와 같아야 함)
  - 시트 안의 정수 셀 = 좌석번호 ('⇒ 입구' 같은 글자 셀은 무시)

검증 (하나라도 어긋나면 파일을 쓰지 않고 중단)
  - 시트 이름과 valid_rooms가 정확히 일치 (빠진 열람실·모르는 시트가 없어야 함)
  - 각 열람실의 좌석번호가 1번부터 빠짐없이 이어지고 중복이 없어야 함
  - 숫자가 텍스트로 저장된 셀이나 정수가 아닌 숫자 셀이 없어야 함

사용법: python temp/layout_to_seatlist.py <배치도.xlsx> [출력경로]
기본 출력경로: input/seatlist.csv
모든 좌석을 open으로 만듭니다. 쓰지 않을 좌석은 만든 뒤 배치유무를 closed로 바꾸세요.
"""

import csv
import os
import sys

from openpyxl import load_workbook

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, BASE_DIR)
from config import load_config  # noqa: E402


def read_layout(xlsx_path):
    """배치도에서 {열람실: [좌석번호, ...]}를 읽고, 문제 목록을 함께 반환합니다."""
    wb = load_workbook(xlsx_path, data_only=True)
    rooms = {}
    problems = []
    for ws in wb.worksheets:
        room = ws.title.strip()
        numbers = []
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if v is None or isinstance(v, bool):
                    continue
                if isinstance(v, int):
                    numbers.append(v)
                elif isinstance(v, float):
                    if v.is_integer():
                        numbers.append(int(v))
                    else:
                        problems.append(f"[{room}] {cell.coordinate}: 정수가 아닌 숫자 {v}")
                elif isinstance(v, str) and v.strip().isdigit():
                    problems.append(f"[{room}] {cell.coordinate}: 숫자가 텍스트로 저장됨 '{v}'")
        rooms[room] = numbers
    return rooms, problems


def validate_layout(rooms, valid_rooms):
    problems = []
    missing = [r for r in valid_rooms if r not in rooms]
    unknown = [r for r in rooms if r not in valid_rooms]
    for r in missing:
        problems.append(f"valid_rooms의 '{r}' 시트가 배치도에 없습니다.")
    for r in unknown:
        problems.append(f"배치도 시트 '{r}'이(가) valid_rooms에 없습니다.")
    for room, numbers in rooms.items():
        if not numbers:
            problems.append(f"[{room}] 좌석번호가 하나도 없습니다.")
            continue
        dups = sorted({n for n in numbers if numbers.count(n) > 1})
        gaps = sorted(set(range(1, max(numbers) + 1)) - set(numbers))
        below = sorted(n for n in numbers if n < 1)
        if dups:
            problems.append(f"[{room}] 중복 좌석번호: {dups}")
        if gaps:
            problems.append(f"[{room}] 빠진 좌석번호: {gaps}")
        if below:
            problems.append(f"[{room}] 1보다 작은 좌석번호: {below}")
    return problems


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    xlsx_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE_DIR, "input", "seatlist.csv")

    config = load_config(os.path.join(BASE_DIR, "config.yaml"))
    valid_rooms = config['valid_rooms']

    rooms, problems = read_layout(xlsx_path)
    problems += validate_layout(rooms, valid_rooms)
    if problems:
        print("[!] 배치도 검증 오류 (seatlist.csv를 만들지 않았습니다):")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)

    # config의 valid_rooms 순서 → 좌석번호 순으로 기록
    with open(out_path, mode='wt', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(["열람실", "번호", "배치유무"])
        for room in valid_rooms:
            for n in sorted(rooms[room]):
                writer.writerow([room, n, "open"])

    total = 0
    print(f"[+] {out_path} 생성 완료")
    for room in valid_rooms:
        cnt = len(rooms[room])
        total += cnt
        print(f"  - {room}: {cnt}석 (1~{max(rooms[room])}번)")
    print(f"  합계: {total}석")


if __name__ == "__main__":
    main()
