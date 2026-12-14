import yaml


# input_columns에 반드시 있어야 하는 필드 (코드에서 이 이름으로 응답값을 꺼내 씁니다)
REQUIRED_INPUT_FIELDS = [
    'timestamp', 'email', 'name', 'student_id',
    'pref1', 'pref2', 'pref3', 'luggage_only',
]

REQUIRED_PATHS = [
    'input_students', 'input_seats',
    'output_result', 'output_unmatched_students', 'output_unmatched_seats',
    'output_final_result', 'output_final_result_xlsx',
    'output_result_additional',
    'output_final_result_additional', 'output_final_result_additional_xlsx',
]

VALID_PHASE_TYPES = {'preference', 'unmatched'}

# 정규 학기 버전에만 있던 설정. 이번 임시열람실 버전에서는 쓰지 않으므로,
# 남아 있으면 적용되는 것으로 오해하지 않도록 오류를 냅니다.
OBSOLETE_KEYS = {
    'valid_student_types': '학년 문항이 없어 학년 구분을 하지 않습니다.',
    'valid_seat_types': '좌석 유형(학년별 좌석)이 없습니다.',
    'grade_to_seat_type': '학년 문항이 없어 학년별 우선 좌석이 없습니다.',
    'laptop_not_allowed_zones': '노트북 사용 불가 열람실이 없습니다.',
    'locker_mapping': '사물함을 배정하지 않습니다.',
}


def load_config(path='config.yaml'):
    with open(path, mode='rt', encoding='UTF-8') as f:
        config = yaml.safe_load(f)
    validate_config(config)
    return config


def _find_duplicates(values):
    seen, dups = set(), []
    for v in values:
        if v in seen and v not in dups:
            dups.append(v)
        seen.add(v)
    return dups


def validate_config(config):
    """config.yaml의 구조와 값이 올바른지 검증합니다."""
    errors = []

    # 더 이상 쓰지 않는 설정
    for key, reason in OBSOLETE_KEYS.items():
        if key in config:
            errors.append(f"'{key}' 설정은 이번 버전에서 쓰지 않습니다 ({reason}) config.yaml에서 지워주세요.")

    # valid_rooms 검증
    valid_rooms = config.get('valid_rooms') or []
    if not isinstance(valid_rooms, list) or not valid_rooms:
        errors.append("valid_rooms가 비어 있거나 리스트가 아닙니다.")
    else:
        for room in valid_rooms:
            if not isinstance(room, str) or not room.strip():
                errors.append(f"valid_rooms에 빈 값 또는 문자열이 아닌 값이 있습니다: {room!r}")
            elif room != room.strip():
                errors.append(f"valid_rooms의 '{room}' 앞뒤에 공백이 있습니다.")
        for room in _find_duplicates(valid_rooms):
            errors.append(f"valid_rooms에 '{room}'이(가) 중복되어 있습니다.")

    # input_columns 검증
    columns = config.get('input_columns') or {}
    if not isinstance(columns, dict):
        errors.append("input_columns는 '필드명: 문항명' 형식이어야 합니다.")
        columns = {}
    for field in REQUIRED_INPUT_FIELDS:
        question = columns.get(field)
        if not isinstance(question, str) or not question.strip():
            errors.append(f"input_columns에 '{field}' 문항명이 없습니다.")
    for field in columns:
        if field not in REQUIRED_INPUT_FIELDS:
            errors.append(f"input_columns의 '{field}'은(는) 알 수 없는 필드입니다.")
    for question in _find_duplicates(list(columns.values())):
        errors.append(f"input_columns에 같은 문항명 '{question}'이(가) 두 번 이상 지정되어 있습니다.")

    # valid_luggage_answers 검증
    luggage_answers = config.get('valid_luggage_answers') or []
    if not isinstance(luggage_answers, list) or not luggage_answers:
        errors.append("valid_luggage_answers가 비어 있거나 리스트가 아닙니다.")
    else:
        for ans in _find_duplicates(luggage_answers):
            errors.append(f"valid_luggage_answers에 '{ans}'이(가) 중복되어 있습니다.")

    # phases 검증
    phases = config.get('phases') or []
    if not isinstance(phases, list) or not phases:
        errors.append("phases가 비어 있거나 리스트가 아닙니다.")
        phases = []
    for i, phase in enumerate(phases):
        name = phase.get('name', f'phase[{i}]')
        if phase.get('type') not in VALID_PHASE_TYPES:
            errors.append(f"phases '{name}'의 type '{phase.get('type')}'은(는) "
                          f"{sorted(VALID_PHASE_TYPES)} 중 하나여야 합니다.")
        for key in ('student_types', 'seat_types'):
            if key in phase:
                errors.append(f"phases '{name}'의 '{key}'는 이번 버전에서 쓰지 않습니다 "
                              f"(학년·좌석 유형 구분 없음). 지워주세요.")

    # add_mode_phase_indices 검증
    indices = config.get('add_mode_phase_indices')
    if not isinstance(indices, list) or not indices:
        errors.append("add_mode_phase_indices가 비어 있거나 리스트가 아닙니다.")
    else:
        for idx in indices:
            if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < len(phases):
                errors.append(f"add_mode_phase_indices의 {idx!r}은(는) phases 범위(0~{len(phases) - 1})를 벗어납니다.")

    # paths 검증
    paths = config.get('paths') or {}
    for key in REQUIRED_PATHS:
        if not paths.get(key):
            errors.append(f"paths에 '{key}'가 없습니다.")

    if errors:
        msg = "[!] config.yaml 검증 오류:\n" + "\n".join(f"  - {e}" for e in errors)
        raise ValueError(msg)
