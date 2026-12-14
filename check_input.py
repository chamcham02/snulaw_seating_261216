"""
입력 데이터 검증 모듈

input_data.csv(설문 응답)와 seatlist.csv(좌석 목록)를 검증합니다.
오류가 하나라도 있으면 목록을 모두 출력한 뒤 중단합니다 (배정을 실행하지 않음).

오류 (중단)
  [설문 응답]
  - 필요한 문항(config.yaml의 input_columns)이 CSV에 없음
  - 이름·학번·이메일 응답 없음
  - 1~3지망 열람실이 valid_rooms에 없음 (빈 값 포함)
  - 4번 문항(짐 보관 전용 여부) 응답이 valid_luggage_answers에 없음 (빈 값 포함)
  - 이메일 / 학번 / 이름+학번뒤2자리 중복 (결과 파일에서 이름+학번뒤2자리를 식별자로 사용)
  [좌석 목록]
  - valid_rooms에 없는 열람실, seatlist에 없는 valid_rooms 열람실
  - 좌석번호가 1 이상의 정수가 아님, 배치유무가 open/closed가 아님
  - (열람실, 좌석번호) 중복

경고 (출력만 하고 진행)
  - 학번 형식이 ####-#####가 아님
  - 1~3지망에 같은 열람실을 두 번 이상 선택
  - 좌석번호가 1번부터 빠짐없이 이어지지 않는 열람실, open 좌석이 없는 열람실
  - 신청자 수가 open 좌석 수보다 많음
"""

import re
from collections import defaultdict

from config import load_config
from seat import load_responses, load_seats


STUDENT_ID_PATTERN = re.compile(r'^\d{4}-\d{5}$')
VALID_SEAT_STATUSES = ('open', 'closed')


def format_ranges(numbers):
    """[1,2,3,5,6] → '1~3, 5~6'"""
    nums = sorted(set(numbers))
    if not nums:
        return "-"
    parts = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}~{prev}" if start != prev else f"{start}")
        start = prev = n
    parts.append(f"{start}~{prev}" if start != prev else f"{start}")
    return ", ".join(parts)


def check_responses(responses, config):
    """설문 응답 검증. (errors, warnings) 반환"""
    errors, warnings = [], []
    valid_rooms = set(config['valid_rooms'])
    valid_luggage = config['valid_luggage_answers']

    for r in responses:
        who = f"{r['line']}행 {r['name'] or '(이름 없음)'}"
        for field, label in (('name', '이름'), ('student_id', '학번'), ('email', '이메일')):
            if not r[field]:
                errors.append(f"{who}: {label} 응답 없음")
        for i, room in enumerate(r['prefs'], 1):
            if room not in valid_rooms:
                errors.append(f"{who}: {i}지망 = '{room}' (valid_rooms에 없는 열람실)")
        if r['luggage_only'] not in valid_luggage:
            errors.append(f"{who}: 짐 보관 전용 여부 = '{r['luggage_only']}' "
                          f"(허용값: {', '.join(valid_luggage)})")
        if r['student_id'] and not STUDENT_ID_PATTERN.match(r['student_id']):
            warnings.append(f"{who}: 학번 형식 확인 필요 '{r['student_id']}'")
        if len(set(r['prefs'])) < len(r['prefs']):
            warnings.append(f"{who}: 1~3지망에 같은 열람실을 중복 선택 ({' / '.join(r['prefs'])})")

    def check_duplicates(label, key_func):
        groups = defaultdict(list)
        for r in responses:
            key = key_func(r)
            if key:
                groups[key].append(r)
        for key, rows in groups.items():
            if len(rows) > 1:
                where = ", ".join(f"{x['line']}행 {x['name']}" for x in rows)
                errors.append(f"{label} 중복 '{key}': {where}")

    check_duplicates("이메일", lambda r: r['email'].lower())
    check_duplicates("학번", lambda r: r['student_id'])
    check_duplicates("이름+학번뒤2자리",
                     lambda r: f"{r['name']}_{r['student_id'][-2:]}" if r['name'] and r['student_id'] else '')

    return errors, warnings


def check_seats(seats, config):
    """좌석 목록 검증. (errors, warnings) 반환"""
    errors, warnings = [], []
    valid_rooms = config['valid_rooms']

    numbers_by_room = defaultdict(list)
    open_by_room = defaultdict(int)
    seen = set()
    for s in seats:
        room, number, status = s['room'], s['number'], s['status']
        label = f"{room} {number}번"
        if room not in valid_rooms:
            errors.append(f"seatlist: '{room}'은(는) valid_rooms에 없는 열람실 ({label})")
        if not number.isdigit() or int(number) < 1:
            errors.append(f"seatlist: 좌석번호가 1 이상의 정수가 아님 ({label})")
        else:
            numbers_by_room[room].append(int(number))
        if status not in VALID_SEAT_STATUSES:
            errors.append(f"seatlist: 배치유무 '{status}'은(는) open/closed가 아님 ({label})")
        elif status == 'open':
            open_by_room[room] += 1
        seat_key = (room, int(number)) if number.isdigit() else (room, number)  # '1'과 '01'은 같은 좌석
        if seat_key in seen:
            errors.append(f"seatlist: 좌석 중복 ({label})")
        seen.add(seat_key)

    for room in valid_rooms:
        nums = numbers_by_room.get(room)
        if not nums:
            errors.append(f"seatlist: valid_rooms의 '{room}' 좌석이 seatlist에 하나도 없음")
            continue
        missing = sorted(set(range(1, max(nums) + 1)) - set(nums))
        if missing:
            warnings.append(f"seatlist: '{room}' 좌석번호가 이어지지 않음 (빠진 번호: {format_ranges(missing)})")
        if open_by_room.get(room, 0) == 0:
            warnings.append(f"seatlist: '{room}'에 배정 가능한(open) 좌석이 없음")

    return errors, warnings


def main(config=None):
    if config is None:
        config = load_config()
    paths = config['paths']

    responses = load_responses(paths['input_students'], config['input_columns'])
    seats = load_seats(paths['input_seats'])

    errors_r, warnings_r = check_responses(responses, config)
    errors_s, warnings_s = check_seats(seats, config)
    errors = errors_r + errors_s
    warnings = warnings_r + warnings_s

    open_count = sum(1 for s in seats if s['status'] == 'open')
    luggage_yes = sum(1 for r in responses if r['luggage_only'] == '예')
    print(f"[+]신청자 {len(responses)}명 (짐 보관 전용 '예' {luggage_yes}명) / 배정 가능(open) 좌석 {open_count}석")
    if len(responses) > open_count:
        warnings.append("좌석 수 부족. 입력값 조정할 것!")

    for w in warnings:
        print(f"[-] {w}")

    if errors:
        print(f"[!] 입력 데이터 오류 {len(errors)}건:")
        for e in errors:
            print(f"  - {e}")
        raise ValueError(f"[!] 입력 데이터에 오류가 {len(errors)}건 있습니다. 위 목록을 확인하세요.")


if __name__ == "__main__":
    main()
