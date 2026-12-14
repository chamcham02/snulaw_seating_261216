"""
배정 결과 통계 모듈

설문 응답(input_data.csv)과 배정 결과(seat_result.csv)를 대조하여
열람실별 좌석 수, 1지망 신청자 수, 몇 지망으로 배정되었는지, 잔여석을 출력합니다.
학년 문항이 없으므로 전체 신청자를 한 그룹으로 집계합니다.

사용법: python stats.py (run.py 실행 후)
"""

from collections import Counter

from config import load_config
from seat import load_responses, load_seats, load_result_rows
from preview import pad, display_width


COLUMNS = ["좌석", "1지망신청", "1지망", "2지망", "3지망", "지망외", "배정계", "잔여", "짐전용"]
COL_ROOM = 18
COL_NUM = 10


def format_row(label, values):
    return pad(label, COL_ROOM) + "".join(pad(v, COL_NUM, 'right') for v in values)


def main():
    config = load_config()
    paths = config['paths']

    responses = load_responses(paths['input_students'], config['input_columns'])
    results = load_result_rows(paths['output_result'])
    seats = load_seats(paths['input_seats'])

    assigned = {f"{r[0]}_{r[1]}": r[2] for r in results}  # 이름_학번뒤2자리 → 배정 열람실
    capacity = Counter(s['room'] for s in seats if s['status'] == 'open')
    rooms = list(config['valid_rooms'])
    stat = {room: Counter() for room in rooms}

    unassigned = []
    response_keys = set()
    for a in responses:
        key = f"{a['name']}_{a['student_id'][-2:]}"
        response_keys.add(key)
        stat.setdefault(a['prefs'][0], Counter())['1지망신청'] += 1

        room = assigned.get(key)
        if room is None:
            unassigned.append(a)
            continue
        s = stat.setdefault(room, Counter())
        if room == a['prefs'][0]:
            s['1지망'] += 1
        elif room == a['prefs'][1]:
            s['2지망'] += 1
        elif room == a['prefs'][2]:
            s['3지망'] += 1
        else:
            s['지망외'] += 1
        if a['luggage_only'] == '예':
            s['짐전용'] += 1

    print("--- 열람실 신청 및 배정 결과 통계 ---")
    header = format_row("열람실", COLUMNS)
    print(header)
    print("-" * display_width(header))
    totals = Counter()
    for room in stat:
        s = stat[room]
        allocated = s['1지망'] + s['2지망'] + s['3지망'] + s['지망외']
        values = [capacity.get(room, 0), s['1지망신청'], s['1지망'], s['2지망'], s['3지망'],
                  s['지망외'], allocated, capacity.get(room, 0) - allocated, s['짐전용']]
        for col, v in zip(COLUMNS, values):
            totals[col] += v
        print(format_row(room, values))
    print("-" * display_width(header))
    print(format_row("합계", [totals[c] for c in COLUMNS]))

    # 이상 징후: 1지망 탈락자가 있는데 같은 열람실에 하위 지망 배정자가 있는 경우
    # (지망 배정은 1지망을 모두 처리한 뒤 2지망으로 넘어가므로 정상적으로는 생기지 않음.
    #  기한 후 신청자 추가 배정이 있었다면 생길 수 있음)
    for room in stat:
        s = stat[room]
        lower = s['2지망'] + s['3지망'] + s['지망외']
        if s['1지망신청'] > s['1지망'] and lower > 0:
            print(f"[!] 확인 필요: {room} 1지망 신청 {s['1지망신청']}명 중 {s['1지망']}명만 1지망 배정, "
                  f"하위 지망·지망외 배정 {lower}명")

    if unassigned:
        print(f"\n[-] 배정 결과가 없는 신청자 {len(unassigned)}명:")
        for a in unassigned:
            print(f"  - {a['name']} ({a['student_id']}): {' / '.join(a['prefs'])}")

    orphan = [k for k in assigned if k not in response_keys]
    if orphan:
        print(f"\n[-] 배정 결과에는 있지만 설문 응답에 없는 사람 {len(orphan)}명: {', '.join(orphan)}")


if __name__ == "__main__":
    main()
