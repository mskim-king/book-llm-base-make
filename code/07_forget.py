"""07-5. 잊어 달라는 요청과 보관 기간 — 기억이 여러 곳(사실 목록·검색 색인·요약·대화 원문)에 흩어져 있을 때 '전부' 지우기와 기한 지난 기억 정리.
표준 라이브러리만 사용합니다(모델 없음).
"""
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date, timedelta

TODAY = date(2026, 12, 10)

# 종류별 보관 기간(이 책의 예시 기준 — 실제 기준은 내 상황·회사 규정에 맞춰 정함)
RETENTION = {"대화 원문": timedelta(days=30), "일정": timedelta(days=30),   # 일정은 '그 날짜'부터 30일
             "사실": None, "선호": None, "민감": timedelta(days=365)}      # None = 바뀌거나 지워 달라고 할 때까지


@dataclass
class Memory:
    id: str
    kind: str
    text: str
    created: date
    when: date | None = None      # 일정 날짜


store = [
    Memory("m1", "사실", "하린의 동생 이름은 하준", date(2026, 12, 1)),
    Memory("m2", "민감", "하린은 땅콩 알레르기가 있음(사용자 확인 후 저장)", date(2026, 12, 1)),
    Memory("m3", "선호", "하린은 보리차를 마심", date(2026, 12, 1)),
    Memory("m4", "일정", "10월 20일 하준과 저녁 약속", date(2026, 10, 2), when=date(2026, 10, 20)),
    Memory("m5", "일정", "12월 20일 하준과 저녁 약속", date(2026, 12, 2), when=date(2026, 12, 20)),
    Memory("m6", "대화 원문", "하린: 내 동생 이름은 하준이고 대학생이야.", date(2026, 10, 30)),
    Memory("m7", "대화 원문", "하린: 나 땅콩 알레르기 있어.", date(2026, 12, 1)),
]
index = {m.id: f"vec({m.text[:8]}…)" for m in store}          # 검색 색인(06-3 의 벡터라고 생각)
summary = "하린은 보리차를 마시고 땅콩 알레르기가 있다. 동생 하준과 12월 20일 저녁 약속이 있다."
audit = []                                                   # 지운 기록: 내용 대신 해시만 남김


def h(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def where(word):
    return {"사실 목록": [m.id for m in store if word in m.text], "검색 색인": [k for k, m in
            ((m.id, m) for m in store) if word in m.text and k in index], "요약": word in summary}


def forget(word, reason):
    global summary
    hits = [m for m in store if word in m.text]
    for m in hits:
        store.remove(m)
        index.pop(m.id, None)
        audit.append({"날짜": str(TODAY), "id": m.id, "종류": m.kind, "내용 해시": h(m.text), "사유": reason})
    return hits


def purge(today):
    gone = []
    for m in list(store):
        keep = RETENTION[m.kind]
        if keep is None:
            continue
        base = m.when or m.created
        if today > base + keep:
            store.remove(m)
            index.pop(m.id, None)
            audit.append({"날짜": str(today), "id": m.id, "종류": m.kind, "내용 해시": h(m.text), "사유": "보관 기간 만료"})
            gone.append((m, base + keep))
    return gone


print(f"오늘: {TODAY} · 기억 {len(store)}개 · 색인 {len(index)}개\n")
print("① '땅콩' 이 남아 있는 곳:", where("땅콩"))

print("\n② 하린: '알레르기 얘기는 잊어 줘' → 사실 목록과 색인에서 지우기")
for m in forget("땅콩", "사용자 삭제 요청"):
    print(f"   삭제: {m.id} ({m.kind}) {m.text}")
print("   지운 뒤 남은 곳:", where("땅콩"))
print(f"   ⚠ 요약에는 아직 남아 있음 → \"{summary}\"")

# 방법 1) 요약에서 그 낱말이 든 문장을 빼기 — 간단하지만 같은 문장에 있던 다른 기억까지 사라질 수 있음
naive = " ".join(x + "." for x in summary.rstrip(".").split(". ") if "땅콩" not in x)
print(f"   방법 1(문장 빼기) → \"{naive}\"  ← '보리차'까지 사라짐")
# 방법 2) 남은 기억으로 요약을 다시 만들기 — 여기서는 문장을 이어 붙이고, 실제로는 모델로 다시 요약
summary = " ".join(m.text + "." for m in store if m.kind in ("사실", "선호", "일정", "민감"))
print(f"   방법 2(남은 기억으로 다시 만들기) → \"{summary}\"")
print("   최종 확인:", where("땅콩"))

print(f"\n③ 보관 기간 정리 ({TODAY})")
for m, until in purge(TODAY):
    print(f"   만료 삭제: {m.id} ({m.kind}) {m.text}  — {until} 까지 보관")
summary = " ".join(m.text + "." for m in store if m.kind in ("사실", "선호", "일정", "민감"))
print(f"   요약도 다시 만들기 → \"{summary}\"")
print("   남은 기억:")
for m in store:
    keep = RETENTION[m.kind]
    until = "바뀌거나 지워 달라고 할 때까지" if keep is None else f"{(m.when or m.created) + keep} 까지"
    print(f"   - {m.id} ({m.kind}) {m.text}  [{until}]")

print("\n④ 지운 기록(내용 없이 해시만)")
for a in audit:
    print("  ", json.dumps(a, ensure_ascii=False))
print(f"\n기억 {len(store)}개 · 색인 {len(index)}개 · 지운 기록 {len(audit)}건")
assert all(m.id in index for m in store) and len(index) == len(store), "사실 목록과 색인이 어긋남"
print("검사: 사실 목록과 검색 색인이 일치합니다.")
