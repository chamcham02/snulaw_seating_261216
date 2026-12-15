"""
구글 시트(설문 응답)를 CSV로 받아 마감 시각 이전 응답만 input/input_data.csv에 저장합니다.

환경변수
  SHEET_ID        : 시트 주소의 /d/ 와 /edit 사이 값 (시트는 '링크가 있는 모든 사용자 - 뷰어'로 공유돼 있어야 함)
  CUTOFF          : (선택) 마감 시각 (한국시각, 예: 2026-12-16 00:00). 지정하면 이 시각 '이전' 응답만 남김
  STOP_AFTER      : (선택) 이 한국시각 이후에는 아무것도 하지 않고 종료 (예: 2026-12-16 12:00)
  SHEET_CSV_FILE  : (테스트용) 시트 대신 읽을 로컬 CSV 경로
"""
import csv, io, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

OUT = "input/input_data.csv"


def parse_ts(s):
    s = s.strip()
    m = re.match(r"(\d{4})\. ?(\d{1,2})\. ?(\d{1,2}) (오전|오후) (\d{1,2}):(\d{2}):(\d{2})$", s)
    if m:
        y, mo, d, ampm, h, mi, se = m.groups()
        h = int(h) % 12 + (12 if ampm == "오후" else 0)
        return datetime(int(y), int(mo), int(d), h, int(mi), int(se))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise ValueError(f"타임스탬프 형식을 알 수 없음: {s!r}")


def main():
    stop = os.environ.get("STOP_AFTER")
    if stop and datetime.now(KST).replace(tzinfo=None) >= datetime.strptime(stop, "%Y-%m-%d %H:%M"):
        print(f"[*] 갱신 기간({stop} KST)이 지나 아무것도 하지 않습니다.")
        return
    if os.environ.get("SHEET_CSV_FILE"):
        text = open(os.environ["SHEET_CSV_FILE"], encoding="utf-8-sig").read()
    else:
        sheet_id = os.environ["SHEET_ID"].strip()
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
        with urllib.request.urlopen(url, timeout=60) as r:
            text = r.read().decode("utf-8-sig")
    if text.lstrip().startswith("<"):
        sys.exit("[!] CSV가 아니라 웹페이지가 왔습니다. 시트 공유가 '링크가 있는 모든 사용자'인지 확인하세요.")

    rows = list(csv.reader(io.StringIO(text)))
    header, body = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    if os.environ.get("CUTOFF"):
        cutoff = datetime.strptime(os.environ["CUTOFF"], "%Y-%m-%d %H:%M")
        kept = [r for r in body if parse_ts(r[0]) < cutoff]
    else:
        cutoff, kept = "없음", body
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([header] + kept)
    print(f"[+] 전체 응답 {len(body)}건 중 마감({cutoff}) 이전 {len(kept)}건 저장 → {OUT}")


if __name__ == "__main__":
    main()
