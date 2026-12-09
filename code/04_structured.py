"""04-3. 형식 강제 출력 — 메시지에서 일정을 뽑아 JSON 으로 받을 때, '프롬프트로 부탁하기'와 'JSON 스키마로 강제하기'를 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (기본 qwen3-0.6b-q4 약 0.4GB, 인자로 qwen3-1.7b-q8 도 실행)
llama-cpp-python 은 response_format 에 JSON 스키마를 주면, 스키마에 맞는 토큰만 고르도록 문법(grammar)으로 제한합니다.
"""
import json
import sys

from j_models import load

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "date": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        "time": {"type": "string", "pattern": "^[0-9]{2}:[0-9]{2}$"},
        "place": {"type": "string"},
    },
    "required": ["title", "date", "time", "place"],
}
SYSTEM = ("너는 일정 추출기다. 오늘은 2026-12-09(수)이다. 메시지에서 일정을 뽑아 JSON 하나로만 답한다. "
          '키: title, date(YYYY-MM-DD), time(HH:MM, 24시간), place. 예: {"title": "치과", "date": "2026-12-10", "time": "15:00", "place": "강남역"}')
# (메시지, 사람이 적은 정답: 날짜, 시간, 장소에 들어가야 할 낱말)
MESSAGES = [
    ("12월 11일 금요일 오후 2시에 3층 회의실에서 주간 회의 있어요.", ("2026-12-11", "14:00", "3층")),
    ("다음 주 월요일(12/14) 오전 10시 반, 판교 사무실에서 고객 미팅입니다.", ("2026-12-14", "10:30", "판교")),
    ("12월 24일 저녁 7시에 홍대 앞 식당에서 송년회 해요!", ("2026-12-24", "19:00", "홍대")),
    ("치과 예약 2026년 12월 18일 16:00, 서초 연세치과", ("2026-12-18", "16:00", "연세치과")),
    ("모레 아침 9시 본관 2층 강의실에서 안전 교육 있습니다.", ("2026-12-11", "09:00", "본관")),
]


def check(text: str):
    """JSON 으로 읽히는지, 필수 키와 날짜·시간 모양이 맞는지 봅니다."""
    import re
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        return "JSON 아님", None
    if not isinstance(d, dict) or any(k not in d for k in SCHEMA["required"]):
        return "키 빠짐", d
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d["date"])) or not re.fullmatch(r"\d{2}:\d{2}", str(d["time"])):
        return "형식 틀림", d
    return "통과", d


MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3-0.6b-q4"   # 예: python 04_structured.py qwen3-1.7b-q8
print("모델:", MODEL)
llm = load(MODEL, n_ctx=2048)
modes = {
    "프롬프트로 부탁": {},
    "JSON 스키마로 강제": {"response_format": {"type": "json_object", "schema": SCHEMA}},
}
summary = {}
for mode, extra in modes.items():
    print(f"\n===== {mode} =====")
    passed = correct = 0
    for m, (date, time_, place) in MESSAGES:
        r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": m + " /no_think"}],
                                       temperature=0, max_tokens=150, **extra)
        raw = r["choices"][0]["message"]["content"].split("</think>")[-1].strip()
        verdict, d = check(raw)
        passed += verdict == "통과"
        wrong = [] if verdict != "통과" else [k for k, ok in (("날짜", d["date"] == date), ("시간", d["time"] == time_), ("장소", place in d["place"])) if not ok]
        correct += verdict == "통과" and not wrong
        shown = json.dumps(d, ensure_ascii=False) if d is not None else " ".join(raw.split())[:90]
        content = "" if verdict != "통과" else ("  내용 ○" if not wrong else f"  내용 ✗({'·'.join(wrong)})")
        print(f"[{verdict}] {shown}{content}")
    summary[mode] = (passed, correct)
print()
for k, (p, c) in summary.items():
    print(f"{k:<12} 형식 통과 {p}/{len(MESSAGES)}   내용까지 정답 {c}/{len(MESSAGES)}")
