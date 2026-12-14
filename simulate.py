"""
좌석 배정 시뮬레이션

서로 다른 시드로 N번 배정을 시뮬레이션하여
열람실별 빈자리 발생 통계와 1지망 배정 인원 통계를 분석합니다.

사용법: python simulate.py --runs=100
"""

import argparse
import random
import statistics
from collections import defaultdict

from config import load_config
from seat import load_students, load_seats, run_allocation
from preview import pad


def run_single_simulation(config, seed):
    """
    주어진 seed로 1회 배정을 실행합니다.

    Returns: ({ 열람실명: 빈자리 수 }, 1지망 배정 인원, 미배정 인원)
    """
    paths = config['paths']

    # 매 시뮬레이션마다 데이터를 새로 로드 (run_allocation이 in-place 수정하므로)
    students = load_students(paths['input_students'], config['input_columns'])
    seatlist_open = [s for s in load_seats(paths['input_seats']) if s['status'] == 'open']

    # 배정 전 열람실별 총 좌석 수 (valid_rooms 순서)
    room_total = {room: 0 for room in config['valid_rooms']}
    for seat in seatlist_open:
        room_total[seat['room']] = room_total.get(seat['room'], 0) + 1

    # 배정 실행
    random.seed(seed)
    result = run_allocation(students, seatlist_open, config)

    # 배정된 좌석 수
    room_allocated = defaultdict(int)
    for value in result.values():
        room_allocated[value['room']] += 1

    first_pref = sum(1 for v in result.values() if v['first_pref'] == 'O')

    # 빈자리 = 총 좌석 - 배정된 좌석
    vacancies = {room: room_total[room] - room_allocated.get(room, 0) for room in room_total}
    return vacancies, first_pref, len(students)


def main():
    parser = argparse.ArgumentParser(description='좌석 배정 시뮬레이션')
    parser.add_argument('--runs', type=int, default=100, help='시뮬레이션 횟수 (기본: 100)')
    args = parser.parse_args()

    config = load_config()

    # 시뮬레이션 실행
    all_vacancies = defaultdict(list)
    first_prefs = []
    unmatched = []

    for i in range(args.runs):
        seed = random.randint(0, 2**32 - 1)
        vacancies, first_pref, left = run_single_simulation(config, seed)
        for room, count in vacancies.items():
            all_vacancies[room].append(count)
        first_prefs.append(first_pref)
        unmatched.append(left)

        if (i + 1) % 10 == 0:
            print(f"[*] {i + 1}/{args.runs} 시뮬레이션 완료")

    # 결과 출력
    print(f"\n=== 시뮬레이션 결과 ({args.runs}회) : 열람실별 빈자리 ===")
    print(f"{pad('열람실', 20)} {'평균':>6} {'최소':>6} {'최대':>6} {'표준편차':>8}")
    print("-" * 52)

    total_vacancy_mean = 0
    for room, data in all_vacancies.items():
        mean = statistics.mean(data)
        mn = min(data)
        mx = max(data)
        stdev = statistics.stdev(data) if len(data) > 1 else 0
        print(f"{pad(room, 20)} {mean:>6.1f} {mn:>6} {mx:>6} {stdev:>8.2f}")
        total_vacancy_mean += mean

    print("-" * 52)
    print(f"{pad('전체 빈자리 합계', 20)} {total_vacancy_mean:>6.1f}")
    print(f"\n1지망 배정 인원: 평균 {statistics.mean(first_prefs):.1f} (최소 {min(first_prefs)}, 최대 {max(first_prefs)})")
    print(f"미배정 인원: 평균 {statistics.mean(unmatched):.1f} (최대 {max(unmatched)})")


if __name__ == "__main__":
    main()
