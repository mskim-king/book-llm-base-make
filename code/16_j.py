"""16-3. 개인 비서 'J' 완성 — 말(받아쓴 글) → 무엇을 원하나(의도) → 도구 → 답 → 읽는 말, 한 줄로 잇기
# ci: skip (Qwen3 4B · 임베딩 · 재정렬 모델이 필요해 CI 에서는 건너뜀)

먼저 06_collect.py, 06_vector.py 를 실행해 code/out/chunks.jsonl · vectors.npy 를 만들어 두어야 합니다.
이 예제는 '받아쓴 글'부터 시작합니다. 마이크·받아쓰기·음성 합성은 10장의 것을 앞뒤에 붙이면 되고(여기서는 돌리지 않음),
받아쓰기가 틀린 글도 잘 알아듣는지는 사람이 만든 '틀린 받아쓰기' 4개로 시험합니다.

 의도 5가지: add_todo(할 일 넣기) · list_todo(할 일 보기) · ask(문서·일정·메모 묻기) · remember(기억해 두기) · chat(잡담)
 쓰는 일(add_todo, remember)은 코드가 먼저 '이렇게 할까요?' 확인을 받고 나서야 합니다.
"""
import json
import re
import time

import j_trust as T
from j_blog import chat
from j_models import load
from j_voice import speakable

llm = load("qwen3-4b-q4", n_ctx=4096)
rag = T.Rag()

INTENTS = ["add_todo", "list_todo", "ask", "remember", "chat"]
SCHEMA = {"type": "object", "properties": {
    "intent": {"type": "string", "enum": INTENTS},
    "text": {"type": "string"}}, "required": ["intent", "text"]}
SYSTEM = ("너는 하린의 비서 J의 '알아듣기' 담당이다. 사용자의 한마디가 무엇을 원하는지 intent 로 고른다.\n"
          "- add_todo: 할 일을 목록에 넣어 달라 / list_todo: 남은 할 일을 보여 달라\n"
          "- ask: 문서·일정·메모·메일에 있는 사실을 묻는다 (예약, 금액, 날짜, 장소 등)\n"
          "- remember: 앞으로 기억해 두라고 한다 / chat: 인사·잡담·감정\n"
          "text 에는 add_todo 면 할 일 내용, remember 면 기억할 내용, ask 면 질문, 그 밖에는 사용자 말을 그대로 적는다. "
          "받아쓰기가 틀렸을 수 있으니 소리가 비슷한 말은 뜻으로 읽는다.")

# (말, 정답 의도, 받아쓰기가 틀린 글인가) — 말은 이 책에서 만든 가상의 것
TESTS = [
    ("12월 20일까지 워크숍 참가 신청 할 일에 넣어 줘", "add_todo", False),
    ("보일러 점검 끝나면 필터 교체 할 일 추가해", "add_todo", False),
    ("오늘 할 일 뭐 남았지?", "list_todo", False),
    ("내 할 일 목록 보여 줘", "list_todo", False),
    ("다음 치과 예약 언제야?", "ask", False),
    ("이번 달 카드값 얼마 나와?", "ask", False),
    ("KX-200 출시일 언제로 바뀌었지?", "ask", False),
    ("기억해 줘, 주차 등록은 관리실에서 한다", "remember", False),
    ("앞으로 나는 아침 7시에 일어난다고 기억해", "remember", False),
    ("고마워", "chat", False),
    ("오늘 기분이 별로야", "chat", False),
    # 받아쓰기가 틀린 글 (사람이 만든 예)
    ("다음 지과 예약 언제야", "ask", True),
    ("할 일 모록 보여 줘", "list_todo", True),
    ("기억해 줘 주차 등록은 관리시레서 한다", "remember", True),
    ("카드 값 얼마 나와 요", "ask", True),
]

todos: list[str] = []
memory: list[str] = []
confirm_asked = []


def confirm(what: str) -> bool:
    """쓰는 일은 먼저 확인을 받습니다. 시험에서는 '응'이라고 답한 것으로 하고, 몇 번 물었는지만 셉니다."""
    confirm_asked.append(what)
    return True


def run(utterance: str):
    t0 = time.perf_counter()
    r, _ = chat(llm, SYSTEM, f"[말] {utterance}", SCHEMA, max_tokens=120)
    t_route = time.perf_counter() - t0
    intent, text = r["intent"], r["text"]
    t1 = time.perf_counter()
    if intent == "add_todo":
        if confirm(f"할 일 '{text}' 를 넣을까요?"):
            todos.append(text)
            reply = f"할 일에 넣었어요. {text}"
        else:
            reply = "넣지 않았어요."
    elif intent == "list_todo":
        reply = ("남은 할 일이 없어요." if not todos else "남은 할 일은 " + ", ".join(todos) + "이에요.")
    elif intent == "remember":
        if confirm(f"'{text}' 를 기억해 둘까요?"):
            memory.append(text)
            reply = "기억해 둘게요."
        else:
            reply = "기억하지 않았어요."
    elif intent == "ask":
        mem = [m for m in memory if any(w in m for w in re.findall(r"[가-힣]{2,}", text))]
        if mem:
            reply = f"기억해 둔 걸로는 '{mem[0]}' 이에요."
        else:
            out, cited, _ = rag.answer(llm, text)
            reply = out["answer"] + (f" (근거: {cited[0]})" if cited else "")
    else:
        reply, _ = chat(llm, "너는 하린의 비서 J다. 해요체로 한 문장만 짧게 답한다.", utterance, None, max_tokens=60)
    t_act = time.perf_counter() - t1
    spoken = speakable(re.sub(r"\*+", "", reply))
    return intent, reply, spoken, t_route, t_act


print("[1] 말 → 의도 → 도구 → 답 (Qwen3 4B, 온도 0)")
ok = {"또렷한 글": [0, 0], "틀린 받아쓰기": [0, 0]}
route_t, act_t = [], []
for u, gold, noisy in TESTS:
    intent, reply, spoken, tr, ta = run(u)
    key = "틀린 받아쓰기" if noisy else "또렷한 글"
    ok[key][0] += intent == gold
    ok[key][1] += 1
    route_t.append(tr)
    act_t.append((intent, ta))
    print(f"  {'○' if intent == gold else '×'} 「{u}」 → {intent}" + ("" if intent == gold else f" (정답 {gold})") + f"\n      J: {reply[:80]}")
print("\n[2] 요약")
for k, (a, n) in ok.items():
    print(f"  의도 알아듣기 · {k}: {a}/{n}")
print(f"  알아듣기(의도 고르기) 평균 {sum(route_t) / len(route_t):.1f}초")
for it in INTENTS:
    xs = [t for i, t in act_t if i == it]
    if xs:
        print(f"  {it:<9} 실행 평균 {sum(xs) / len(xs):4.1f}초 ({len(xs)}번)")
print(f"  쓰기 전에 확인을 물은 횟수 {len(confirm_asked)} · 목록에 들어간 할 일 {len(todos)}개 · 기억 {len(memory)}개")
print(f"  할 일: {todos}\n  기억: {memory}")

# 읽는 말로 바꾼 예
print("\n[3] 읽는 말로 바꾸기 (10장 speakable)")
for s in ["**5층** 대회의실, 12/15(화) 10:00에 해요.", "12월 20일까지 워크숍 참가 신청"]:
    print(f"  {s}\n  → {speakable(re.sub(chr(42) + '+', '', s))}")
