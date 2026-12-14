"""
테스트용 input_data.csv 샘플 생성기

seatlist.csv의 열람실별 open 좌석 수를 가중치로 삼아 1~3지망을 중복 없이 고르고,
config.yaml의 input_columns 문항명을 첫 행으로 하는, 구글 설문 응답 시트와 같은 형식의 CSV를 만듭니다.
4번 문항(짐 보관 전용 여부)은 LUGGAGE_ONLY_RATIO 비율로 '예'를 넣습니다.

사용법: python temp/gen_sample.py [인원수]   (기본: DEFAULT_COUNT명)
출력:   input/input_data.csv
주의:   기존 input/input_data.csv를 덮어씁니다. 실제 응답 파일을 넣어둔 상태라면 먼저 옮겨두세요.
"""

import csv
import random
import os
import string
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from config import load_config  # noqa: E402

# 좌석(170석)에 가깝게 잡아 2·3지망 및 잔여석 배정 단계까지 시험되도록 함
DEFAULT_COUNT = 160

# 짐 보관 전용 '예' 응답 비율
LUGGAGE_ONLY_RATIO = 0.25

# 한글 성 (상위 빈도순)
LAST_NAMES = list(
    "김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하주우구신"
    "민유나진채원천방공강현변함석탁제편선설길연위곽여추마도석"
)

# 한글 이름 음절 (충분히 다양하게)
FIRST_SYLLABLES = list(
    "민서지윤하은수현준영진우성호재혁정다예솔아빈율원도경승태상"
    "연주희찬별담온결한나래슬기새롬겨울봄빛꽃샘들풀"
    "동석훈철광명선혜숙자옥순임복남일종근용달"
    "소유채린시안윤건도연시현서윤지안하윤서준이준"
    "규담찬미소윤서연하진채은수빈예린지호서영민재"
    "태현유빈하람가온나윤다온라온마루바다사랑하늘"
    "세아이안수아예나지유하율주아지윤채아시아서아"
    "은우시우도윤예준이찬재윤한결지환태윤"
)


def random_name():
    last = random.choice(LAST_NAMES)
    first = random.choice(FIRST_SYLLABLES) + random.choice(FIRST_SYLLABLES)
    return last + first


def random_email():
    local = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
    return f"{local}@snu.ac.kr"


def load_room_weights(config):
    """seatlist.csv에서 열람실별 open 좌석 수를 집계해 valid_rooms 순서의 가중치 리스트로 반환합니다."""
    counts = defaultdict(int)
    with open(config['paths']['input_seats'], mode='rt', encoding='utf-8-sig') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if len(row) >= 3 and row[2].strip() == 'open':
                counts[row[0].strip()] += 1
    return [counts.get(room, 0) for room in config['valid_rooms']]


def pick_preferences(rooms, weights):
    """가중치 기반으로 중복 없이 1~3지망을 선택합니다."""
    chosen = []
    available = list(range(len(rooms)))

    for _ in range(3):
        w = [weights[i] if i in available else 0.0 for i in range(len(rooms))]
        total = sum(w)
        if total == 0:
            pick = random.choice(available)
        else:
            pick = random.choices(range(len(rooms)), weights=w, k=1)[0]
        chosen.append(rooms[pick])
        available.remove(pick)

    return chosen


def main():
    random.seed(42)
    count = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_COUNT

    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.normpath(os.path.join(script_dir, ".."))
    os.chdir(base_dir)  # config.yaml의 상대 경로 기준

    config = load_config()
    valid_rooms = config['valid_rooms']
    columns = config['input_columns']
    weights = load_room_weights(config)
    luggage_yes, luggage_no = config['valid_luggage_answers'][0], config['valid_luggage_answers'][1]

    output_path = os.path.normpath(config['paths']['input_students'])

    # 실제 구글 설문 응답 시트와 같은 열 순서
    field_order = ['timestamp', 'email', 'name', 'student_id', 'pref1', 'pref2', 'pref3', 'luggage_only']
    header = [columns[f] for f in field_order]

    timestamp = "1/11/2000 12:00"
    rows = []
    for i in range(count):
        prefs = pick_preferences(valid_rooms, weights)
        luggage = luggage_yes if random.random() < LUGGAGE_ONLY_RATIO else luggage_no
        sid = f"2000-{11111 + i:05d}"
        rows.append([timestamp, random_email(), random_name(), sid] + prefs + [luggage])

    with open(output_path, mode='wt', encoding='UTF-8', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(header)
        writer.writerows(rows)

    print(f"[+] {len(rows)}명 샘플 생성 완료: {output_path}")
    print(f"    짐 보관 전용 '{luggage_yes}': {sum(1 for r in rows if r[-1] == luggage_yes)}명")

    # 가중치 확인용 출력
    total = sum(weights)
    print("\n[*] 열람실별 가중치 (open 좌석 수):")
    for room, w in zip(valid_rooms, weights):
        pct = w / total * 100 if total > 0 else 0
        print(f"    {room}: {w} ({pct:.1f}%)")


if __name__ == "__main__":
    main()
