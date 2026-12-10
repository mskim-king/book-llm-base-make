"""09-1. 계획 → 실행 → 확인 구조 — 여러 부분으로 된 부탁을 '한 번에 도구 루프'로 풀 때와 '계획·실행·확인'으로 풀 때 비교
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   모델: qwen3-1.7b-q8, qwen3-4b-q4
계획: 부탁을 작은 질문들로 나눔(JSON) → 실행: 질문마다 도구 루프 → 확인: 빠진 부분이 있으면 한 번 더 실행
"""
import time

from j_agent import has_all, json_chat, tool_loop, tool_system
from j_models import load

BASE = "너는 하린의 비서 J다. 오늘은 2026-12-10(목)이다. 한국어 합니다체로 답한다."
SYSTEM = tool_system(BASE + "\n규칙: 하린에 대한 사실을 지어내지 않는다. 모르는 값은 도구로 찾고, 찾은 값으로 계산한다.")

# (부탁, 답에 모두 들어 있어야 할 것들 — | 는 '또는')
TASKS = [
    ("보일러 점검이 언제인지, 그리고 12월 관리비를 3개월 치 내면 얼마인지 알려 줘",
     ["12일", "552000|55만2천"]),
    ("치과 예약 날짜와 병원 이름, 실손보험 청구에 필요한 서류를 알려 줘",
     ["18일", "연세치과", "영수증", "세부내역서"]),
    ("이번 마케팅 예산은 얼마고, 지난 분기 예산은 얼마였는지 계산해 줘",
     ["4500만|45000000", "5000만|50000000"]),
    ("자동차 보험 만기일과 엔진오일 다음 교체 주행거리를 알려 줘",
     ["2월7일|2027-02-07|2월 7일", "58000"]),
]

PLAN_SCHEMA = {"type": "object", "properties": {"steps": {"type": "array", "minItems": 1, "maxItems": 4, "items": {
    "type": "string", "maxLength": 60}}}, "required": ["steps"]}
CHECK_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "missing": {
    "type": "array", "maxItems": 2, "items": {"type": "string", "maxLength": 60}}}, "required": ["ok", "missing"]}


def plan(llm, task):
    r = json_chat(llm, "부탁을 도구 하나로 답할 수 있는 작은 질문 1~4개로 나눈다. 계산이 필요하면 '찾기'와 '계산'을 "
                       "다른 질문으로 나눈다. 질문만 적는다.", task, PLAN_SCHEMA)
    return r["steps"] if r else [task]  # 계획이 깨지면 부탁 그대로 한 단계로


def check(llm, task, answer):
    r = json_chat(llm, "부탁의 모든 부분에 답했는지 확인한다. 빠진 부분이 있으면 ok=false 로 하고 missing 에 "
                       "빠진 부분을 질문 형태로 적는다.", f"부탁: {task}\n답: {answer}", CHECK_SCHEMA)
    return r or {"ok": True, "missing": []}


def plan_execute_check(llm, task, trace):
    steps = plan(llm, task)
    trace.append(f"계획: {steps}")
    notes = []
    for rnd in range(2):  # 처음 실행 + 확인 후 한 번 더
        for s in steps:
            log = []
            a = tool_loop(llm, s, SYSTEM, log=log)
            notes.append(f"- {s} → {a}")
            trace.append(f"실행: {s} | 도구 {log} → {a.replace(chr(10), ' ')[:60]}")
        r = json_chat(llm, BASE + " 아래 조사 결과만으로 부탁에 답한다. 조사 결과에 없는 값은 지어내지 않는다.",
                      f"부탁: {task}\n조사 결과:\n" + "\n".join(notes),
                      {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]})
        answer = r["answer"] if r else "\n".join(notes)
        c = check(llm, task, answer)
        trace.append(f"확인({rnd + 1}): ok={c['ok']} 빠짐={c['missing']}")
        if c["ok"] or not c["missing"]:
            break
        steps = c["missing"][:2]
    return answer


rows = []
for name in ["qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=8192)
    print(f"\n===== {name} =====")
    sa = sb = 0
    ta = tb = 0.0
    for task, golds in TASKS:
        t0 = time.perf_counter()
        log = []
        a = tool_loop(llm, task, SYSTEM, log=log)
        t1 = time.perf_counter()
        trace = []
        b = plan_execute_check(llm, task, trace)
        t2 = time.perf_counter()
        oka, missa = has_all(a, golds)
        okb, missb = has_all(b, golds)
        sa += oka
        sb += okb
        ta += t1 - t0
        tb += t2 - t1
        print(f"\nQ. {task}")
        print(f"  [한 번에] 도구 {log}")
        print(f"     {'○' if oka else '✗ 빠짐 ' + str(missa)} {a.replace(chr(10), ' ')[:110]}")
        print(f"  [계획·실행·확인]")
        for t in trace:
            print(f"     · {t[:150]}")
        print(f"     {'○' if okb else '✗ 빠짐 ' + str(missb)} {b.replace(chr(10), ' ')[:110]}")
    rows.append((name, sa, ta / len(TASKS), sb, tb / len(TASKS)))
    del llm

n = len(TASKS)
print("\n모델            한 번에 도구 루프     계획·실행·확인")
for name, a, ta, b, tb in rows:
    print(f"{name:<15} {a}/{n} ({ta:5.1f}초)        {b}/{n} ({tb:5.1f}초)")
