"""07-3. 바뀌는 사실 다루기 — 사실마다 '언제부터 언제까지 참이었는지'를 붙여 두는 아주 작은 시간 지식그래프.
표준 라이브러리만 사용합니다(모델 없음). 새 사실이 들어오면 겹치는 옛 사실을 지우지 않고 '끝난 날짜'를 채워 닫습니다.
"""
from dataclasses import dataclass, field
from datetime import date

# 한 대상(subject)에 값이 하나만 있어야 하는 관계 — 새 값이 오면 옛 값을 닫습니다.
SINGLE = {"출시일", "사는 곳", "담당자", "직책", "차 주행거리"}


@dataclass
class Fact:
    s: str                      # 대상
    p: str                      # 관계
    o: str                      # 값
    valid_from: date            # 이 사실이 참이 된 날
    valid_to: date | None = None  # 참이 아니게 된 날(없으면 지금도 참)
    source: str = ""            # 어디서 알았나


@dataclass
class TemporalMemory:
    facts: list[Fact] = field(default_factory=list)

    def add(self, f: Fact):
        if f.p in SINGLE:
            same = [o for o in self.facts if o.s == f.s and o.p == f.p and o.o != f.o]
            later = [o for o in same if o.valid_from > f.valid_from]
            if later:                                # 늦게 도착한 '옛' 사실 → 새 사실 시작일에 닫힌 채로 보관
                f.valid_to = min(o.valid_from for o in later)
                print(f"   ↳ 늦게 온 옛 사실: {f.o} 는 {f.valid_from} ~ {f.valid_to} 로 보관 (지금 값은 그대로)")
            for old in same:
                if old.valid_from < f.valid_from and (old.valid_to is None or old.valid_to > f.valid_from):
                    old.valid_to = f.valid_from      # 지우지 않고 '닫기'
                    print(f"   ↳ 닫음: {old.s} {old.p} = {old.o} ({old.valid_from} ~ {old.valid_to})")
        self.facts.append(f)

    def now(self, s, p):
        return [f for f in self.facts if f.s == s and f.p == p and f.valid_to is None]

    def as_of(self, s, p, day: date):
        return [f for f in self.facts if f.s == s and f.p == p
                and f.valid_from <= day and (f.valid_to is None or day < f.valid_to)]

    def history(self, s, p):
        return sorted((f for f in self.facts if f.s == s and f.p == p), key=lambda f: f.valid_from)


def show(fs):
    return ", ".join(f"{f.o} [{f.source}]" for f in fs) or "(없음)"


mem = TemporalMemory()
print("① 사실 넣기 (들어온 순서대로)")
events = [
    Fact("KX-200", "출시일", "2027-03-10", date(2026, 12, 4), source="12/4 회의록"),
    Fact("KX-200", "담당자", "민호", date(2026, 11, 20), source="킥오프 회의록"),
    Fact("하린", "사는 곳", "서울 마포구", date(2024, 3, 1), source="대화"),
    Fact("하린", "좋아하는 음료", "아이스 아메리카노", date(2026, 6, 1), source="대화"),
    Fact("KX-200", "출시일", "2027-02-24", date(2026, 12, 8), source="12/8 회의록"),
    Fact("하린", "좋아하는 음료", "따뜻한 보리차", date(2026, 12, 1), source="대화"),   # 여러 개 가능한 관계
    Fact("하린", "사는 곳", "경기 성남시", date(2026, 11, 15), source="대화"),
    Fact("KX-200", "출시일", "2027-02 말", date(2026, 11, 20), source="킥오프 회의록(늦게 정리)"),  # 순서가 뒤바뀐 입력
]
for e in events:
    print(f" + {e.s} {e.p} = {e.o} (부터 {e.valid_from}, {e.source})")
    mem.add(e)

print("\n② 지금 참인 사실")
for s, p in [("KX-200", "출시일"), ("하린", "사는 곳"), ("하린", "좋아하는 음료"), ("KX-200", "담당자")]:
    print(f"   {s} {p}: {show(mem.now(s, p))}")

print("\n③ 그때는? (as of)")
for s, p, d in [("KX-200", "출시일", date(2026, 12, 1)), ("KX-200", "출시일", date(2026, 12, 5)),
                ("KX-200", "출시일", date(2026, 12, 9)), ("하린", "사는 곳", date(2026, 10, 1)),
                ("KX-200", "출시일", date(2026, 11, 1))]:
    print(f"   {d} 기준 {s} {p}: {show(mem.as_of(s, p, d))}")

print("\n④ 바뀐 이력")
for f in mem.history("KX-200", "출시일"):
    print(f"   {f.valid_from} ~ {f.valid_to or '지금'}: {f.o}  ({f.source})")

print("\n⑤ 비서에게 넘길 '지금 기억' 문장")
lines = [f"- {f.s}의 {f.p}: {f.o} ({f.valid_from}부터, 출처: {f.source})" for f in mem.facts if f.valid_to is None]
print("\n".join(lines))
print(f"\n저장된 사실 {len(mem.facts)}개 · 지금 참 {len(lines)}개 · 닫힌 사실 {len(mem.facts) - len(lines)}개(지우지 않고 보관)")
