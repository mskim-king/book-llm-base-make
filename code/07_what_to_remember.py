"""07-1. 무엇을 기억할까 — 대화 한 줄마다 '기억할 거리'(사실·선호·일정·관계)를 JSON 으로 뽑고, 사람이 정한 정답과 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   모델: qwen3-1.7b-q8, qwen3-4b-q4 (06장에서 받은 것)
민감한 내용(건강 등)은 모델이 뽑더라도 규칙으로 '확인 후 저장'으로 돌립니다.
"""
import json
import time

from j_models import load

# (하린의 말, 기억해야 할 핵심 낱말 — 비어 있으면 '기억할 것 없음')
DIALOG = [
    ("안녕, 오늘 비 많이 오네.", []),
    ("나 다음 달부터 판교 사무실로 출근해.", ["판교"]),
    ("커피는 이제 끊었어. 요즘은 보리차만 마셔.", ["보리차"]),
    ("내 동생 이름은 하준이고 대학생이야.", ["하준"]),
    ("12월 20일 저녁 7시에 하준이랑 저녁 먹기로 했어.", ["12월 20일"]),
    ("ㅋㅋ 그 영화 진짜 웃겼다.", []),
    ("회의 자료는 항상 PDF 말고 슬라이드로 정리해 줘.", ["슬라이드"]),
    ("민호 선배는 내 사수야. KX-200 프로젝트를 같이 하고 있어.", ["민호"]),
    ("오늘 점심은 김밥 먹었어.", []),
    ("나 땅콩 알레르기 있어. 식당 추천할 때 꼭 빼 줘.", ["땅콩"]),
    ("내일 몇 시에 일어나야 하지?", []),
    ("앞으로 답은 합니다체로 짧게 해 줘.", ["합니다체"]),
]
SENSITIVE = ["알레르기", "병원", "진단", "질병", "연봉", "급여", "비밀번호", "계좌"]

SYSTEM = ("너는 개인 비서의 기억 담당이다. 사용자의 말 한 줄에서 나중에도 쓸모 있는 것만 골라 기억 목록으로 만든다.\n"
          "- kind: 사실(사용자에 대한 오래가는 사실), 선호(좋아함·싫어함·원하는 방식), 일정(날짜·시간이 있는 약속), 관계(사람과의 관계)\n"
          "- 인사, 감탄, 그날 한 번뿐인 사소한 일, 질문은 기억하지 않는다 → memories 를 빈 목록으로.")
SCHEMA = {"type": "object", "properties": {"memories": {"type": "array", "items": {
    "type": "object", "properties": {"kind": {"type": "string", "enum": ["사실", "선호", "일정", "관계"]},
                                     "subject": {"type": "string"}, "predicate": {"type": "string"},
                                     "object": {"type": "string"}},
    "required": ["kind", "subject", "predicate", "object"]}}}, "required": ["memories"]}


def extract(llm, line):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM},
                                             {"role": "user", "content": f"{line} /no_think"}],
                                   temperature=0, max_tokens=300, response_format={"type": "json_object", "schema": SCHEMA})
    return json.loads(r["choices"][0]["message"]["content"])["memories"]


for name in ["qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=2048)
    hit = miss = false_mem = 0
    t0 = time.perf_counter()
    print(f"\n===== {name} =====")
    for line, keys in DIALOG:
        mems = extract(llm, line)
        text = " ".join(f"{m['subject']} {m['predicate']} {m['object']}" for m in mems)
        if keys:
            ok = all(k.replace(" ", "") in text.replace(" ", "") for k in keys)
            hit += ok
            miss += not ok
            mark = "○" if ok else "✗ 놓침"
        else:
            false_mem += bool(mems)
            mark = "○ (기억 안 함)" if not mems else "✗ 쓸데없이 기억"
        sensitive = [w for w in SENSITIVE if w in line or w in text]
        print(f"[{mark}] {line}")
        for m in mems:
            tag = "  ⚠ 민감 → 사용자에게 확인 후 저장" if sensitive else ""
            print(f"      - ({m['kind']}) {m['subject']} | {m['predicate']} | {m['object']}{tag}")
    n_keep = sum(1 for _, k in DIALOG if k)
    print(f"→ 기억해야 할 말 {n_keep}개 중 {hit}개 뽑음 · 기억할 것 없는 말 {len(DIALOG) - n_keep}개 중 {false_mem}개를 쓸데없이 기억"
          f" · 한 줄당 {(time.perf_counter() - t0) / len(DIALOG):.1f}초")
    del llm
