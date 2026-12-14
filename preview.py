"""
설정 및 좌석 현황 미리보기

config.yaml + seatlist.csv를 읽어 다음을 출력합니다:
  1. 좌석 현황: 열람실별 배정 대상(open) / 비배정(closed) 좌석 수와 좌석번호 범위
  2. 좌석 데이터 검증: 열람실 유효성, 좌석번호 형식·연속성, 배치유무 값, (열람실, 좌석번호) 중복
  3. 설문 문항 설정: 응답 CSV 첫 행과 같아야 하는 문항명(input_columns)

결과는 콘솔에 출력되고 config_preview.txt로 저장됩니다.

사용법: python preview.py
"""

import unicodedata
from collections import defaultdict

from config import load_config
from seat import load_seats
from check_input import check_seats, format_ranges


# ============================================================
# 한글 정렬 유틸리티
# ============================================================

def display_width(text):
    """문자열의 터미널 표시 폭을 계산합니다 (한글=2칸, 영문/숫자=1칸)."""
    width = 0
    for ch in str(text):
        if unicodedata.east_asian_width(ch) in ('F', 'W'):
            width += 2
        else:
            width += 1
    return width


def pad(text, target_width, align='left'):
    """한글 포함 문자열을 target_width 폭에 맞춰 공백 패딩합니다."""
    text = str(text)
    current = display_width(text)
    padding = max(0, target_width - current)
    if align == 'left':
        return text + ' ' * padding
    else:
        return ' ' * padding + text


# ============================================================
# 1. 좌석 현황
# ============================================================

COL_ROOM = 18
COL_NUM = 12


def generate_seat_summary(config, seats):
    """열람실별 좌석 현황 표를 생성합니다 (config의 valid_rooms 순서)."""
    open_cnt = defaultdict(int)
    closed_cnt = defaultdict(int)
    numbers = defaultdict(list)
    closed_numbers = defaultdict(list)
    rooms_order = list(config['valid_rooms'])

    for s in seats:
        room = s['room']
        if room not in rooms_order:
            rooms_order.append(room)  # valid_rooms에 없는 열람실도 표에 표시 (검증 항목에서 오류로 나옴)
        if s['number'].isdigit():
            numbers[room].append(int(s['number']))
        if s['status'] == 'open':
            open_cnt[room] += 1
        else:
            closed_cnt[room] += 1
            closed_numbers[room].append(s['number'])

    lines = []
    lines.append("=" * 70)
    lines.append("좌석 현황 (seatlist.csv 기준)")
    lines.append("=" * 70)
    lines.append("")

    header = (pad("열람실", COL_ROOM) + " " + pad("배정(open)", COL_NUM, 'right') + " "
              + pad("비배정(closed)", COL_NUM + 2, 'right') + " " + pad("합계", 6, 'right')
              + "   좌석번호")
    separator = "-" * (display_width(header) + 8)
    lines.append(header)
    lines.append(separator)

    total_open = total_closed = 0
    for room in rooms_order:
        o, c = open_cnt.get(room, 0), closed_cnt.get(room, 0)
        total_open += o
        total_closed += c
        lines.append(pad(room, COL_ROOM) + " " + pad(o, COL_NUM, 'right') + " "
                     + pad(c, COL_NUM + 2, 'right') + " " + pad(o + c, 6, 'right')
                     + "   " + format_ranges(numbers.get(room, [])))

    lines.append(separator)
    lines.append(pad("합계", COL_ROOM) + " " + pad(total_open, COL_NUM, 'right') + " "
                 + pad(total_closed, COL_NUM + 2, 'right') + " " + pad(total_open + total_closed, 6, 'right'))
    lines.append("")

    if closed_numbers:
        lines.append("비배정(closed) 좌석:")
        for room in rooms_order:
            if closed_numbers.get(room):
                lines.append(f"  - {room}: {', '.join(closed_numbers[room])}번")
        lines.append("")

    lines.append("학년별 좌석 유형 / 노트북 사용 불가 열람실 / 사물함: 없음")
    lines.append("")
    return lines


# ============================================================
# 2. 좌석 데이터 검증
# ============================================================

def generate_seat_validation(config, seats):
    errors, warnings = check_seats(seats, config)

    lines = []
    lines.append("=" * 70)
    lines.append("좌석 데이터 검증")
    lines.append("=" * 70)
    lines.append("")
    if errors:
        lines.append(f"[!] 오류 {len(errors)}건:")
        lines += [f"  - {e}" for e in errors]
    if warnings:
        lines.append(f"[-] 확인 필요 {len(warnings)}건:")
        lines += [f"  - {w}" for w in warnings]
    if not errors and not warnings:
        lines.append("[OK] 열람실 유효성 / 좌석번호 연속성 / 배치유무 값 / 좌석 중복 검증 통과")
    lines.append("")
    return lines


# ============================================================
# 3. 설문 문항 설정
# ============================================================

def generate_input_columns_preview(config):
    labels = {
        'timestamp': '타임스탬프', 'email': '이메일', 'name': '성명', 'student_id': '학번',
        'pref1': '1지망', 'pref2': '2지망', 'pref3': '3지망', 'luggage_only': '짐 보관 전용 여부',
    }
    lines = []
    lines.append("=" * 70)
    lines.append("설문 문항명 (응답 CSV 첫 행과 정확히 같아야 함)")
    lines.append("=" * 70)
    lines.append("")
    for field, question in config['input_columns'].items():
        lines.append(f"  {pad(labels.get(field, field), 18)} {question}")
    lines.append("")
    lines.append(f"  짐 보관 전용 여부 허용값: {', '.join(config['valid_luggage_answers'])} "
                 f"(배정에는 반영하지 않고 결과에 표시만 함)")
    lines.append("")
    return lines


# ============================================================
# 메인
# ============================================================

def main():
    config = load_config()
    seats = load_seats(config['paths']['input_seats'])

    all_lines = []
    all_lines += generate_seat_summary(config, seats)
    all_lines += generate_seat_validation(config, seats)
    all_lines += generate_input_columns_preview(config)

    output = "\n".join(all_lines)

    # 콘솔 출력
    print(output)

    # 파일 저장 (git diff 추적용)
    output_path = "config_preview.txt"
    with open(output_path, mode='wt', encoding='UTF-8') as f:
        f.write(output + "\n")
    print(f"\n[+] {output_path} 저장 완료")


if __name__ == "__main__":
    main()
