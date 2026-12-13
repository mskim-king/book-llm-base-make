"""16-1(③). 일정 정리 — 일정표 + 회의록 마감을 코드로 합쳐 날짜순으로 놓고, 지난 일·시간이 겹치는 일정에 표시합니다.
(표준 라이브러리만, 모델 없음 → CI 에서도 실행)
마감 두 건은 16_work.py 가 회의록에서 뽑은 할 일 중 사람이 확인한 것입니다.
"""
import csv
import datetime as dt
from pathlib import Path

DOCS = Path(__file__).resolve().parent / "sample_docs"
TODAY = dt.date(2026, 12, 10)


def to_min(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def merge_schedule(rows, deadlines):
    """일정표 + 마감을 날짜순으로 합치고, 같은 날 시간이 겹치는 일정과 지난 일에 표시를 붙입니다."""
    items = [dict(r, kind="일정") for r in rows] + [dict(d, kind="마감") for d in deadlines]
    items.sort(key=lambda r: (r["날짜"], r.get("시간") or "99:99"))
    for r in items:
        r["표시"] = []
    for i, r in enumerate(items):
        if dt.date.fromisoformat(r["날짜"]) < TODAY:
            r["표시"].append("지남")
        for s in items[i + 1:]:
            if s["날짜"] == r["날짜"] and r["kind"] == s["kind"] == "일정" and abs(to_min(s["시간"]) - to_min(r["시간"])) < 120:
                r["표시"].append(f"겹침: {s['일정']}")
                s["표시"].append(f"겹침: {r['일정']}")
    return items


print("\n[3] 일정 정리 (일정표 + 회의록 마감, 코드)")
rows = list(csv.DictReader(open(DOCS / "schedule_2026-12.csv", encoding="utf-8")))
DEADLINES = [{"날짜": "2026-12-09", "시간": "", "일정": "인증 기관 일정표 공유(서연)", "장소": "", "출처": "meeting_2026-12-04_weekly.md"},
             {"날짜": "2026-12-20", "시간": "", "일정": "워크숍 참가 신청 마감", "장소": "사내 게시판", "출처": "meeting_2026-11-20_kickoff.md"}]
for it in merge_schedule(rows, DEADLINES):
    mark = f"  ← {', '.join(it['표시'])}" if it["표시"] else ""
    print(f"  {it['날짜']} {it.get('시간') or '     '} [{it['kind']}] {it['일정']}{mark}")
# 겹침 감지기가 정말 동작하는지 시험 일정(가상)으로 확인
test = rows + [{"날짜": "2026-12-15", "시간": "11:00", "일정": "(시험용) 고객 전화", "장소": "-"}]
print("  [시험] 12-15 10:00 주간 회의와 11:00 시험용 일정을 넣으면:",
      [r["표시"] for r in merge_schedule(test, []) if r["날짜"] == "2026-12-15"])
