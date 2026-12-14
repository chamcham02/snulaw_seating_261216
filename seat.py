"""
좌석 배정 모듈 (2026 변호사시험 임시열람실)

설문 데이터(input_data.csv)와 좌석 목록(seatlist.csv)을 읽어
config.yaml에 정의된 단계(phases)에 따라 학생들을 좌석에 배정합니다.

배정 흐름:
  1. CSV에서 설문 응답(문항명 기준)과 좌석 데이터를 로드
  2. config.yaml의 phases 순서대로 배정 실행
     - "preference" 타입: 1지망 → 2지망 → 3지망 순서로 매칭
     - "unmatched" 타입: 남은 학생을 잔여 좌석에 랜덤 배정
  3. 배정 결과 무결성 검사 후 CSV 파일로 저장

학년 구분·좌석 유형·노트북 금지 열람실·사물함은 없습니다.
4번 문항(짐 보관 전용 여부)은 배정에 쓰지 않고 결과 파일에 '짐전용여부'로 표시만 합니다.
"""

import csv
import random
import argparse
import hashlib
from collections import Counter

from config import load_config


# 결과 파일(seat_result.csv 등) 열 구성
RESULT_HEADER = ["이름", "학번뒤2자리", "열람실", "좌석번호", "1지망배정여부", "짐전용여부"]

# 좌석 목록 파일(seatlist.csv, seat_unmatched_seat.csv) 열 구성
SEAT_HEADER = ["열람실", "번호", "배치유무"]


# ============================================================
# CSV 로드 함수
# ============================================================

def open_csv(filename):
    """
    UTF-8 CSV 파일을 엽니다 (BOM 유무 무관).
    엑셀(xlsx) 파일이거나 UTF-8이 아니면(엑셀에서 CSV로 저장한 CP949 등) 이유를 알려주고 중단합니다.
    """
    with open(filename, 'rb') as f:
        raw = f.read()
    if raw.startswith(b'PK\x03\x04'):
        raise ValueError(f"[!] {filename}은(는) CSV가 아니라 엑셀(xlsx) 파일입니다. "
                         f"구글 시트에서 [파일 → 다운로드 → 쉼표로 구분된 값(.csv)]으로 받아 저장해주세요.")
    try:
        raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError(f"[!] {filename}이(가) UTF-8 인코딩이 아닙니다 (엑셀에서 CSV로 저장하면 CP949가 됩니다). "
                         f"구글 시트에서 CSV로 바로 받아 저장해주세요.")
    return open(filename, mode='rt', encoding='utf-8-sig', newline='')


def load_responses(filename, columns):
    """
    설문 응답 CSV를 문항명(config.yaml의 input_columns) 기준으로 읽어 응답 리스트를 반환합니다.
    열 순서와 무관하게 문항명으로 값을 찾으며, 모든 값의 앞뒤 공백을 제거합니다. 빈 행은 건너뜁니다.

    반환값: [ {'line': CSV 행번호(헤더=1행), 'timestamp', 'email', 'name', 'student_id',
               'prefs': [1지망, 2지망, 3지망], 'luggage_only'}, ... ]
    """
    with open_csv(filename) as file:
        reader = csv.reader(file)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise ValueError(f"[!] {filename}이(가) 비어 있습니다.")

        missing = [q for q in columns.values() if q not in header]
        if missing:
            raise ValueError(
                f"[!] {filename}에서 다음 문항을 찾지 못했습니다. "
                f"설문 문항 문구가 바뀌었다면 config.yaml의 input_columns를 고쳐주세요.\n"
                + "\n".join(f"  - 없음: {q}" for q in missing)
                + "\n  CSV 첫 행 문항명:\n"
                + "\n".join(f"    {h}" for h in header))
        duplicated = [q for q in columns.values() if header.count(q) > 1]
        if duplicated:
            raise ValueError(f"[!] {filename}의 첫 행에 같은 문항명이 두 번 이상 있습니다: {duplicated}")

        idx = {field: header.index(q) for field, q in columns.items()}

        def get(row, field):
            i = idx[field]
            return row[i].strip() if i < len(row) else ''

        responses = []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue  # 빈 행
            responses.append({
                'line': reader.line_num,
                'timestamp': get(row, 'timestamp'),
                'email': get(row, 'email'),
                'name': get(row, 'name'),
                'student_id': get(row, 'student_id'),
                'prefs': [get(row, 'pref1'), get(row, 'pref2'), get(row, 'pref3')],
                'luggage_only': get(row, 'luggage_only'),
            })
    return responses


def load_students(filename, columns):
    """
    설문 응답을 배정용 학생 딕셔너리로 변환합니다.

    반환값: { '이름_학번': {'name', 'student_id', 'prefs': [1지망, 2지망, 3지망], 'luggage_only'} }
    """
    students = {}
    for r in load_responses(filename, columns):
        key = f"{r['name']}_{r['student_id']}"
        if key in students:
            raise ValueError(f"[!] 같은 이름·학번의 응답이 두 번 이상 있습니다: {key} (CSV {r['line']}행). "
                             f"중복 응답을 정리한 뒤 다시 실행하세요.")
        students[key] = {
            'name': r['name'],
            'student_id': r['student_id'],
            'prefs': r['prefs'],
            'luggage_only': r['luggage_only'],
        }
    return students


def load_seats(filename):
    """
    좌석 목록 CSV(열람실,번호,배치유무)를 읽어 좌석 리스트를 반환합니다.

    반환값: [ {'room': 열람실, 'number': 좌석번호(문자열), 'status': 'open'/'closed'}, ... ]
    """
    with open_csv(filename) as file:
        reader = csv.reader(file)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise ValueError(f"[!] {filename}이(가) 비어 있습니다.")
        if header[:len(SEAT_HEADER)] != SEAT_HEADER:
            raise ValueError(f"[!] {filename}의 첫 행은 {','.join(SEAT_HEADER)}이어야 합니다 (현재: {','.join(header)}). "
                             f"학년 열이 있는 예전 형식이면 temp/layout_to_seatlist.py로 다시 만들어주세요.")
        seats = []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            room, number, status = (row + ['', '', ''])[:3]
            seats.append({'room': room.strip(), 'number': number.strip(), 'status': status.strip()})
    return seats


# ============================================================
# 배정 핵심 로직
# ============================================================

def make_assignment(student, seat, matched_pref):
    """
    배정 결과 한 건을 만듭니다.
    matched_pref: 몇 지망으로 배정되었는지 (1, 2, 3) / 잔여석 배정이면 None
    """
    return {
        'name': student['name'],
        'student_id': student['student_id'],
        'room': seat['room'],
        'number': seat['number'],
        'matched_pref': matched_pref,
        'first_pref': 'O' if matched_pref == 1 else 'X',
        'luggage_only': student['luggage_only'],
    }


def allocate_by_preference(students, seatlist):
    """
    지망(1지망→2지망→3지망) 순서로 학생을 좌석에 매칭합니다.

    동작 방식:
      1지망부터 3지망까지 순서대로:
        - 아직 배정되지 않은 학생 순서를 랜덤 셔플 (공정성)
        - 각 학생의 N지망 열람실에 빈 좌석이 있으면 그중 한 좌석을 랜덤 배정
      배정된 학생과 좌석은 원본에서 제거됩니다 (in-place).
      모든 신청자가 동일 조건이며, 짐 보관 전용 여부는 고려하지 않습니다.

    Args:
        students: 학생 dict (배정되면 제거됨)
        seatlist: 배정 가능 좌석 list (배정되면 제거됨)

    Returns: { '이름_학번': 배정결과(make_assignment 참고) }
    """
    result = {}

    for pref_idx in range(3):  # 0: 1지망, 1: 2지망, 2: 3지망
        student_keys = list(students.keys())
        random.shuffle(student_keys)

        for student_key in student_keys:
            preferred_room = students[student_key]['prefs'][pref_idx]
            room_seats = [seat for seat in seatlist if seat['room'] == preferred_room]
            if not room_seats:
                continue
            chosen_seat = random.choice(room_seats)
            seatlist.remove(chosen_seat)
            student = students.pop(student_key)
            result[student_key] = make_assignment(student, chosen_seat, matched_pref=pref_idx + 1)

    return result


def allocate_remaining(students, seatlist):
    """
    지망에 매칭되지 못한 학생을 남은 좌석에 랜덤 배정합니다.

    Args:
        students: 미배정 학생 dict (배정되면 제거됨)
        seatlist: 잔여 좌석 list (배정되면 제거됨)
    """
    result = {}
    student_keys = list(students.keys())
    random.shuffle(student_keys)

    for student_key in student_keys:
        if not seatlist:
            break  # 좌석 소진: 남은 학생은 미배정으로 남음
        chosen_seat = random.choice(seatlist)
        seatlist.remove(chosen_seat)
        student = students.pop(student_key)
        result[student_key] = make_assignment(student, chosen_seat, matched_pref=None)

    return result


# ============================================================
# 배정 실행 (config 기반)
# ============================================================

def run_allocation(students, seatlist, config, phases=None):
    """
    config의 phases에 따라 배정 단계를 순서대로 실행합니다.

    students와 seatlist는 in-place로 수정됩니다 (배정된 항목이 제거됨).
    phases를 지정하면 해당 단계만 실행합니다 (추가 배정 시 사용).
    """
    if phases is None:
        phases = config['phases']

    result_total = {}
    for phase in phases:
        if phase['type'] == 'preference':
            result = allocate_by_preference(students, seatlist)
        elif phase['type'] == 'unmatched':
            result = allocate_remaining(students, seatlist)
        else:
            raise ValueError(f"[!] 알 수 없는 phase type: {phase['type']}")
        result_total.update(result)

    return result_total


def verify_allocation(result, available_seats, occupied_seats=()):
    """
    배정 결과 무결성 검사. 문제가 있으면 결과를 저장하지 않고 중단합니다.
      - 같은 좌석이 두 명 이상에게 배정되지 않았는지
      - 배정 가능(open) 좌석 목록에 있던 좌석만 배정되었는지
      - 이미 배정된 좌석(추가 배정 시)과 겹치지 않는지
    """
    available = {(s['room'], s['number']) for s in available_seats}
    occupied = set(occupied_seats)
    used = Counter((v['room'], v['number']) for v in result.values())

    problems = []
    for (room, number), count in used.items():
        if count > 1:
            problems.append(f"{room} {number}번 좌석이 {count}명에게 중복 배정됨")
        if (room, number) not in available:
            problems.append(f"{room} {number}번 좌석은 배정 가능 좌석 목록에 없음")
        if (room, number) in occupied:
            problems.append(f"{room} {number}번 좌석은 이미 다른 사람에게 배정된 좌석임")
    if problems:
        raise RuntimeError("[!] 배정 결과 무결성 검사 실패:\n" + "\n".join(f"  - {p}" for p in problems))


def print_summary(result, students_left, seats_left):
    by_pref = Counter(v['matched_pref'] for v in result.values())
    print(f"[+]배정 {len(result)}명: 1지망 {by_pref.get(1, 0)} / 2지망 {by_pref.get(2, 0)} / "
          f"3지망 {by_pref.get(3, 0)} / 잔여석 {by_pref.get(None, 0)}")
    print(f"[+]미배정된 학생 수: {len(students_left)}")
    print(f"[+]잔여 좌석 수: {len(seats_left)}")


# ============================================================
# 결과 CSV 저장 유틸리티
# ============================================================

def get_seed_from_file(filename):
    """
    파일 내용의 SHA256 해시를 시드로 변환합니다.

    [2025.8.] 추가 배정 시 생방송 진행하는 대신 input file 기반 시드 고정.
    동일한 입력 파일이면 항상 동일한 시드가 생성되어 결과 재현 가능.
    """
    with open(filename, 'rb') as f:
        content = f.read()
    return int(hashlib.sha256(content).hexdigest(), 16) % (2**32)


def write_result_csv(filepath, result, mode='wt'):
    """배정 결과를 CSV로 저장합니다. mode='at'이면 기존 파일에 추가합니다."""
    with open(filepath, mode=mode, encoding='UTF-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        if mode == 'wt':
            writer.writerow(RESULT_HEADER)
        for value in result.values():
            writer.writerow([
                value['name'],
                value['student_id'][-2:],  # 가명처리: 학번 뒷 2자리만
                value['room'],
                value['number'],
                value['first_pref'],       # 'O' 또는 'X'
                value['luggage_only'],     # 4번 문항 응답 그대로 (예/아니오)
            ])


def write_unmatched_students(filepath, students):
    with open(filepath, mode='wt', encoding='UTF-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(["이름_학번", "1지망", "2지망", "3지망", "짐전용여부"])
        for key, value in students.items():
            writer.writerow([key] + value['prefs'] + [value['luggage_only']])


def write_seats(filepath, seats):
    with open(filepath, mode='wt', encoding='UTF-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(SEAT_HEADER)
        for seat in seats:
            writer.writerow([seat['room'], seat['number'], seat['status']])


def load_result_rows(filepath):
    """seat_result.csv 형식의 파일을 읽어 행 리스트를 반환합니다 (헤더 검증 포함)."""
    with open_csv(filepath) as file:
        reader = csv.reader(file)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise ValueError(f"[!] {filepath}이(가) 비어 있습니다.")
        if header != RESULT_HEADER:
            raise ValueError(f"[!] {filepath}의 첫 행이 {','.join(RESULT_HEADER)}이 아닙니다 "
                             f"(현재: {','.join(header)}). 이번 버전의 run.py로 만든 결과 파일인지 확인하세요.")
        return [row for row in reader if any(cell.strip() for cell in row)]


# ============================================================
# 메인 실행
# ============================================================

def main():
    """전체 배정을 실행합니다."""
    config = load_config()
    paths = config['paths']

    students = load_students(paths['input_students'], config['input_columns'])
    seatlist_all = load_seats(paths['input_seats'])

    # open 좌석만 배정 대상, closed는 잔여석 출력용으로 보관
    seatlist_open = [s for s in seatlist_all if s['status'] == 'open']
    seatlist_closed = [s for s in seatlist_all if s['status'] != 'open']
    available_seats = list(seatlist_open)

    result = run_allocation(students, seatlist_open, config)
    verify_allocation(result, available_seats)
    print_summary(result, students, seatlist_open)

    # 배정 결과 저장
    write_result_csv(paths['output_result'], result)
    print(f"[+]배치결과 저장 경로: {paths['output_result']}")

    # 미배정 학생 저장
    write_unmatched_students(paths['output_unmatched_students'], students)
    print(f"[+]남은 학생 리스트 저장 경로: {paths['output_unmatched_students']}")

    # 잔여 좌석 저장 (헤더 포함, 추가 배정 시 이 파일의 open 좌석을 사용)
    write_seats(paths['output_unmatched_seats'], seatlist_open + seatlist_closed)
    print(f"[+]남은 좌석 리스트 저장 경로: {paths['output_unmatched_seats']}")


def main_additional(infile_std, infile_result, infile_seat_unmatched, expected=None):
    """추가 배정을 실행합니다 (기한 후 신청자용)."""
    config = load_config()
    paths = config['paths']

    # 전체 학생 목록 로드
    students = load_students(infile_std, config['input_columns'])

    # 이미 배정된 학생(이름_학번뒤2자리)과 좌석 로드
    assigned_students = set()
    assigned_seats = set()
    for row in load_result_rows(infile_result):
        assigned_students.add(row[0] + "_" + row[1])
        assigned_seats.add((row[2], row[3]))

    # 미배정 학생만 추출 (학번 뒷 2자리로 비교)
    unassigned = {
        k: v for k, v in students.items()
        if (v['name'] + "_" + v['student_id'][-2:]) not in assigned_students
    }

    # 예상 인원 검증
    if expected is not None and expected != len(unassigned):
        raise ValueError(f"[!] 예상 추가 배정자 수 {expected}명과 실제 {len(unassigned)}명이 다릅니다.")

    # 잔여 좌석 로드 (헤더 포함 파일)
    seatlist_open = [s for s in load_seats(infile_seat_unmatched) if s['status'] == 'open']
    already_taken = [s for s in seatlist_open if (s['room'], s['number']) in assigned_seats]
    if already_taken:
        raise ValueError("[!] 잔여 좌석 파일에 이미 배정된 좌석이 들어 있습니다: "
                         + ", ".join(f"{s['room']} {s['number']}번" for s in already_taken))
    available_seats = list(seatlist_open)

    # [2025.8.] 추가 배정: 입력 파일 해시 기반 시드 → 동일 입력이면 동일 결과 보장
    random.seed(get_seed_from_file(infile_std))

    # config에서 지정된 추가 배정 단계만 실행
    add_phases = [config['phases'][i] for i in config['add_mode_phase_indices']]
    result_additional = run_allocation(unassigned, seatlist_open, config, phases=add_phases)
    verify_allocation(result_additional, available_seats, occupied_seats=assigned_seats)

    # 로그 출력
    print("[+] 추가 배정 결과:")
    for key, value in result_additional.items():
        print(f" - {key}: {value['room']} {value['number']}번")
    if unassigned:
        print(f"[-] 좌석이 없어 추가 배정하지 못한 학생 {len(unassigned)}명: {', '.join(unassigned)}")

    # 추가 배정 결과 저장
    write_result_csv(paths['output_result_additional'], result_additional)
    print(f"[+] 추가 배치결과 저장 경로: {paths['output_result_additional']}")

    # 기존 seat_result.csv에도 추가
    write_result_csv(paths['output_result'], result_additional, mode='at')
    print("[+] seat_result.csv 갱신 완료")

    # 잔여 좌석 파일 업데이트 (배정된 좌석 제거, 헤더 유지)
    allocated_keys = {(v['room'], v['number']) for v in result_additional.values()}
    updated_seats = [s for s in load_seats(paths['output_unmatched_seats'])
                     if (s['room'], s['number']) not in allocated_keys]
    write_seats(paths['output_unmatched_seats'], updated_seats)
    print("[+] seat_unmatched_seat.csv 갱신 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["normal", "add"], default="normal")
    parser.add_argument("--expected", type=int, default=None, help="추가 배정 예상 인원")
    args = parser.parse_args()

    config = load_config()
    paths = config['paths']

    if args.mode == "normal":
        main()
    else:
        main_additional(paths['input_students'],
                        paths['output_result'],
                        paths['output_unmatched_seats'],
                        expected=args.expected)
