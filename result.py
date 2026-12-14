"""
최종 결과 파일 생성 모듈

좌석 배정 결과(seat_result.csv)를 읽어 최종 결과 CSV/XLSX를 만듭니다.
이번 임시열람실 배정에서는 사물함을 배정하지 않으므로, 예전 locker.py(사물함 배정)를 이 모듈로 대체했습니다.

처리 흐름:
  1. 배정 결과(일반: seat_result.csv / 추가: seat_result_additional.csv)를 읽음
  2. 열람실(config.yaml의 valid_rooms 순서) → 좌석번호 순으로 정렬
  3. 최종 결과 CSV/XLSX 저장
     - 일반 배정: 새로 생성
     - 추가 배정: 기존 최종 결과 파일 끝에 추가 + 추가분만 담은 파일 별도 생성

결과 열: 이름, 학번뒤2자리, 열람실, 좌석번호, 1지망배정여부, 짐전용여부
"""

import os
import csv
import argparse
from collections import Counter
from openpyxl import Workbook, load_workbook

from config import load_config
from seat import RESULT_HEADER, load_result_rows, open_csv


# ============================================================
# 정렬
# ============================================================

def sort_rows(rows, room_order):
    """열람실(config의 valid_rooms 순서) → 좌석번호(숫자) 순으로 정렬합니다."""
    order = {room: i for i, room in enumerate(room_order)}

    def sort_key(row):
        room, number = row[2], row[3]
        num = int(number) if number.isdigit() else float('inf')
        return (order.get(room, len(order)), room, num, number)

    return sorted(rows, key=sort_key)


# ============================================================
# CSV / XLSX 저장
# ============================================================

def write_final_csv(filepath, rows, append=False):
    """최종 결과 CSV 저장. append=True면 기존 파일 끝에 추가합니다 (파일이 없으면 새로 만듦)."""
    if append and os.path.exists(filepath):
        with open_csv(filepath) as f:
            header = [h.strip() for h in next(csv.reader(f), [])]
        if header != RESULT_HEADER:
            raise ValueError(f"[!] {filepath}의 첫 행이 {','.join(RESULT_HEADER)}이 아니어서 추가하지 않았습니다.")
        mode, write_header = 'at', False
    else:
        mode, write_header = 'wt', True

    with open(filepath, mode=mode, encoding='UTF-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        if write_header:
            writer.writerow(RESULT_HEADER)
        writer.writerows(rows)
    print(f'[+] 좌석 배치 결과 저장 경로: {filepath}')


def to_xlsx_row(row):
    """엑셀에서는 좌석번호를 숫자로 저장합니다 (학번뒤2자리는 앞자리 0 보존을 위해 문자열 유지)."""
    out = list(row)
    if out[3].isdigit():
        out[3] = int(out[3])
    return out


def _save_xlsx(wb, filepath):
    """xlsx 저장. 실패해도 전체 프로세스를 중단하지 않는다."""
    try:
        wb.save(filepath)
        print(f'[+] 좌석 배치 결과 저장 경로: {filepath}')
    except PermissionError:
        print(f'[!] {filepath} 저장 실패: 파일이 다른 프로그램(Excel 등)에서 열려 있습니다.')
        print(f'    CSV 파일은 정상 저장되었으니, xlsx는 파일을 닫고 다시 실행해주세요.')
    except Exception as e:
        print(f'[!] {filepath} 저장 실패: {e}')
        print(f'    CSV 파일은 정상 저장되었으니, xlsx는 다시 실행해주세요.')


def write_final_xlsx(filepath, rows):
    """결과를 xlsx 파일로 저장합니다 (새로 생성)."""
    wb = Workbook()
    ws = wb.active
    ws.append(RESULT_HEADER)
    for r in rows:
        ws.append(to_xlsx_row(r))
    _save_xlsx(wb, filepath)


def append_final_xlsx(filepath, rows):
    """기존 xlsx 파일에 행을 추가합니다 (파일이 없으면 새로 만듦)."""
    try:
        wb = load_workbook(filepath)
        ws = wb.active
        header = [c.value for c in ws[1]]
        if header != RESULT_HEADER:
            print(f'[!] {filepath}의 첫 행이 {",".join(RESULT_HEADER)}이 아니어서 추가하지 않았습니다. '
                  f'CSV는 정상 저장되었으니 xlsx는 직접 확인해주세요.')
            return
    except FileNotFoundError:
        wb = Workbook()
        ws = wb.active
        ws.append(RESULT_HEADER)
    for r in rows:
        ws.append(to_xlsx_row(r))
    _save_xlsx(wb, filepath)


def print_room_counts(rows, label):
    counts = Counter(r[2] for r in rows)
    luggage = sum(1 for r in rows if r[5] == '예')
    print(f"[+] {label} {len(rows)}명 (짐전용 '예' {luggage}명)")
    for room, n in counts.items():
        print(f"    - {room}: {n}명")


# ============================================================
# 메인 실행
# ============================================================

def main(mode="normal"):
    """좌석 배정 결과를 정렬해 최종 결과 파일을 만듭니다 (사물함 배정 없음)."""
    config = load_config()
    paths = config['paths']
    room_order = config['valid_rooms']

    if mode == "normal":
        rows = sort_rows(load_result_rows(paths['output_result']), room_order)
        write_final_csv(paths['output_final_result'], rows)
        write_final_xlsx(paths['output_final_result_xlsx'], rows)
        print_room_counts(rows, "최종 배정")
    else:
        rows = sort_rows(load_result_rows(paths['output_result_additional']), room_order)
        # 추가 배정: 기존 최종 결과 파일 끝에 추가 + 추가분만 담은 파일 별도 생성
        write_final_csv(paths['output_final_result'], rows, append=True)
        append_final_xlsx(paths['output_final_result_xlsx'], rows)
        write_final_csv(paths['output_final_result_additional'], rows)
        write_final_xlsx(paths['output_final_result_additional_xlsx'], rows)
        print_room_counts(rows, "추가 배정")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["normal", "add"], default="normal")
    args = parser.parse_args()
    main(mode=args.mode)
