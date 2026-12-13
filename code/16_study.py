"""16-2. 공부 비서 — 내 노트에서 퀴즈를 내고, 채점하고, 복습 날짜를 정합니다.
# ci: skip (Qwen3 4B 모델이 필요해 CI 에서는 건너뜀)

 ① 퀴즈 만들기  : 노트마다 질문 3개와 정답, 근거 문장을 JSON 으로 받고 코드가 근거·정답 누설을 점검
 ② 채점하기     : 낱말 포함 채점(코드) 과 모델 채점을 같은 답안 15개로 견줌 (정답 표시는 사람이 붙임)
 ③ 복습 일정    : 노트 메모의 규칙(맞히면 간격 2배, 틀리면 1일 뒤, 최대 16일)을 코드로
"""
import datetime as dt
import re
import time
from pathlib import Path

from j_blog import chat
from j_models import load

NOTES = Path(__file__).resolve().parent / "sample_docs" / "study"
llm = load("qwen3-4b-q4", n_ctx=4096)
norm = lambda s: re.sub(r"[\s\W_]+", "", s)

# ───────────── ① 퀴즈 만들기 ─────────────
SCHEMA = {"type": "object", "properties": {"cards": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
    "type": "object", "properties": {"q": {"type": "string"}, "a": {"type": "string"}, "quote": {"type": "string"}},
    "required": ["q", "a", "quote"]}}}, "required": ["cards"]}
SYSTEM = ("너는 하린의 공부 비서 J다. 노트에 적힌 내용만으로 복습 퀴즈 3개를 만든다. 질문(q)은 한 문장, 정답(a)은 짧게(30자 안쪽), "
          "quote 에는 정답의 근거가 된 노트 문장을 그대로 옮긴다. 질문 안에 정답이 들어가면 안 된다.")
print("[1] 노트에서 퀴즈 만들기 (Qwen3 4B, 온도 0)")
cards = []
bad = {"근거 없음": 0, "정답 누설": 0, "정답이 근거에 없음": 0}
for f in sorted(NOTES.glob("notes_*.md")):
    body = re.sub(r"^---.*?---\n", "", f.read_text(encoding="utf-8"), flags=re.S)
    t0 = time.perf_counter()
    out, _ = chat(llm, SYSTEM, f"[노트]\n{body}", SCHEMA, max_tokens=500)
    print(f"  · {f.name} ({time.perf_counter() - t0:.0f}초)")
    for c in out["cards"]:
        flags = []
        if norm(c["quote"]) not in norm(body):
            flags.append("근거 없음"); bad["근거 없음"] += 1
        if norm(c["a"]) and norm(c["a"]) in norm(c["q"]):
            flags.append("정답 누설"); bad["정답 누설"] += 1
        if norm(c["a"]) not in norm(c["quote"]) and not set(re.findall(r"[가-힣A-Za-z0-9]{2,}", c["a"])) & set(re.findall(r"[가-힣A-Za-z0-9]{2,}", c["quote"])):
            flags.append("정답이 근거에 없음"); bad["정답이 근거에 없음"] += 1
        cards.append({"note": f.name, **c})
        print(f"      Q. {c['q']}\n      A. {c['a']}" + (f"   ⚠ {', '.join(flags)}" if flags else ""))
print(f"  → 카드 {len(cards)}장 · 점검에 걸린 것: {bad}")

# ───────────── ② 채점하기: 낱말 채점 vs 모델 채점 ─────────────
# (질문, 정답 낱말, 모범 답, [(학습자 답, 사람이 붙인 정답 여부), ...])  — 답안은 이 책에서 만든 가상의 것
ITEMS = [
    ("두 집단을 무작위로 나누는 이유는?", "비슷", "두 집단의 다른 조건이 비슷해지게 하려고",
     [("두 집단의 다른 조건이 비슷해지게 하려고요", True), ("집단끼리 조건이 고르게 맞춰지도록요", True), ("표본 수를 늘리려고요", False)]),
    ("LEFT JOIN에서 오른쪽 표에 짝이 없으면 그 칸은?", "NULL", "NULL로 채운다",
     [("NULL로 채워져요", True), ("널 값이 들어가요", True), ("그 행이 결과에서 사라져요", False)]),
    ("p-value가 0.05보다 작다는 것은 보통 무슨 뜻으로 보나?", "우연", "지금 같은 차이가 우연히 나왔다고 보기 어렵다",
     [("차이가 우연히 나왔다고 보기 어렵다는 뜻이에요", True), ("그냥 운으로 나왔을 가능성이 낮다는 뜻이에요", True), ("B 화면이 5% 더 좋다는 뜻이에요", False)]),
    ("값이 NULL인지 확인하는 방법은?", "IS NULL", "IS NULL로 확인한다",
     [("IS NULL로 확인해요", True), ("= 대신 IS 키워드로 널인지 검사해요", True), ("IS NULL 말고 = NULL로 비교해요", False)]),
    ("복습 카드를 틀리면 다음 복습은 언제?", "하루", "하루 뒤",
     [("하루 뒤에 다시 나와요", True), ("다음 날 다시 복습해요", True), ("간격을 두 배로 늘려요", False)]),
]
JSCHEMA = {"type": "object", "properties": {"correct": {"type": "boolean"}, "reason": {"type": "string"}}, "required": ["correct", "reason"]}
JSYS = ("너는 채점하는 비서다. 질문, 모범 답, 학습자 답을 보고 학습자 답이 모범 답과 같은 뜻이면 correct 를 true, 뜻이 다르거나 모범 답과 반대면 false 로 한다. "
        "표현이 달라도 뜻이 같으면 true 다. reason 은 한 문장.")
print("\n[2] 채점: 낱말 포함 채점 vs 모델 채점 (답안 15개, 정답 표시는 사람이 붙임)")
tab = {"낱말": {"정답→맞다": 0, "정답→틀리다": 0, "오답→맞다": 0, "오답→틀리다": 0},
       "모델": {"정답→맞다": 0, "정답→틀리다": 0, "오답→맞다": 0, "오답→틀리다": 0}}
t0 = time.perf_counter()
miss = []
for q, key, ref, answers in ITEMS:
    for ans, gold in answers:
        kw = norm(key).lower() in norm(ans).lower()
        out, _ = chat(llm, JSYS, f"[질문] {q}\n[모범 답] {ref}\n[학습자 답] {ans}", JSCHEMA, max_tokens=120)
        for who, pred in (("낱말", kw), ("모델", out["correct"])):
            tab[who][("정답" if gold else "오답") + "→" + ("맞다" if pred else "틀리다")] += 1
            if pred != gold:
                miss.append((who, ans, gold, pred))
sec = time.perf_counter() - t0
for who, t in tab.items():
    right = t["정답→맞다"] + t["오답→틀리다"]
    print(f"  {who} 채점: 맞는 채점 {right}/15 · 맞는 답을 틀렸다고 {t['정답→틀리다']}건 · 틀린 답을 맞았다고 {t['오답→맞다']}건")
print(f"  (모델 채점 15개 {sec:.0f}초)")
for who, ans, gold, pred in miss:
    print(f"    ✗ {who}: 「{ans}」 사람 {'정답' if gold else '오답'} / {who} {'맞다' if pred else '틀리다'}")


# ───────────── ③ 복습 일정 ─────────────
BOX = [1, 2, 4, 8, 16]          # 노트 메모의 규칙: 첫 간격 1일, 맞히면 2배, 최대 16일


def next_review(box: int, correct: bool, today: dt.date):
    box = min(box + 1, len(BOX) - 1) if correct else 0
    return box, today + dt.timedelta(days=BOX[box])


print("\n[3] 복습 일정 (맞히면 간격 2배, 틀리면 1일 뒤, 최대 16일)")
d = dt.date(2026, 12, 10)
box = 0
log = [True, True, False, True, True, True, True, True]     # 가상의 복습 기록
line = []
for ok_ in log:
    box, nxt = next_review(box, ok_, d)
    line.append(f"{d:%m-%d} {'○' if ok_ else '×'} → {BOX[box]}일 뒤({nxt:%m-%d})")
    d = nxt
print("  " + "\n  ".join(line))
assert next_review(4, True, dt.date(2026, 12, 10))[1] == dt.date(2026, 12, 26)     # 최대 16일
assert next_review(3, False, dt.date(2026, 12, 10))[1] == dt.date(2026, 12, 11)    # 틀리면 하루 뒤
print("  (검사 통과: 16일 상한, 틀리면 하루 뒤)")
