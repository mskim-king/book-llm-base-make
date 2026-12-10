"""08-1. 도구 호출의 원리 — 모델은 도구를 '직접 실행'하지 않고, 어떤 도구를 어떤 값으로 부를지 글(JSON)로 적을 뿐입니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   모델: qwen3-0.6b-q8, qwen3-1.7b-q8, qwen3-4b-q4 (3장·6장에서 받은 것)
Qwen3 의 채팅 템플릿에 들어 있는 도구 안내문(<tools> … </tools>, <tool_call> … </tool_call>)을 그대로 씁니다.
"""
import json
import re
import time

from j_models import load

TOOLS = [
    {"type": "function", "function": {
        "name": "calculator", "description": "사칙연산 식을 계산합니다.",
        "parameters": {"type": "object", "properties": {"expression": {"type": "string", "description": "예: 12*3+4"}},
                       "required": ["expression"]}}},
    {"type": "function", "function": {
        "name": "search_notes", "description": "사용자의 메모·문서에서 낱말로 검색합니다.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "add_event", "description": "달력에 일정을 추가합니다.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"},
            "time": {"type": "string", "description": "HH:MM (24시간)"}}, "required": ["title", "date"]}}},
    {"type": "function", "function": {
        "name": "get_time", "description": "지금 날짜와 시각을 알려 줍니다.",
        "parameters": {"type": "object", "properties": {}}}},
]

# Qwen3 채팅 템플릿(tokenizer.chat_template)의 도구 안내문과 같은 글
SYSTEM = ("너는 하린의 비서 J다. 오늘은 2026-12-10(목)이다. 도구가 필요 없으면 바로 한국어로 짧게 답한다.\n\n"
          "# Tools\n\nYou may call one or more functions to assist with the user query.\n\n"
          "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
          + "".join("\n" + json.dumps(t, ensure_ascii=False) for t in TOOLS)
          + "\n</tools>\n\nFor each function call, return a json object with function name and arguments within "
            "<tool_call></tool_call> XML tags:\n<tool_call>\n{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>")

# (요청, 기대 도구 이름 또는 None, 인자에 꼭 들어 있어야 할 값들)
CASES = [
    ("1,250원짜리 볼펜 36자루면 얼마야?", "calculator", ["1250", "36"]),
    ("월세 85만 원을 12달 내면 모두 얼마지?", "calculator", ["85", "12"]),
    ("보험 서류에서 청구 기한 찾아 줘", "search_notes", ["보험"]),
    ("KX-200 출시일 적어 둔 메모 있어?", "search_notes", ["KX-200"]),
    ("12월 20일 저녁 7시에 하준이랑 저녁 약속 잡아 줘", "add_event", ["2026-12-20", "19:00"]),
    ("다음 주 화요일 오전 10시 치과 예약 넣어 줘", "add_event", ["2026-12-15", "10:00"]),
    ("지금 몇 시야?", "get_time", []),
    ("고마워!", None, []),
    ("합니다체가 뭐야?", None, []),
    ("오늘 기분이 좀 별로야.", None, []),
]


def parse_calls(text):
    calls = []
    for m in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S):
        try:
            calls.append(json.loads(m.group(1)))
        except json.JSONDecodeError:
            calls.append({"name": "(JSON 오류)", "arguments": {}})
    return calls


def ask(llm, text):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM},
                                             {"role": "user", "content": f"{text} /no_think"}],
                                   temperature=0, max_tokens=200)
    return r["choices"][0]["message"]["content"].split("</think>")[-1].strip()


print("모델이 받는 도구 안내문 길이:", len(SYSTEM), "자")
summary = []
for name in ["qwen3-0.6b-q8", "qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=2048)
    pick = args_ok = 0
    t0 = time.perf_counter()
    print(f"\n===== {name} =====")
    for text, want, needs in CASES:
        out = ask(llm, text)
        calls = parse_calls(out)
        got = calls[0]["name"] if calls else None
        ok_pick = got == want
        a = json.dumps(calls[0].get("arguments", {}), ensure_ascii=False) if calls else ""
        flat = a.replace(",", "").replace(" ", "")
        ok_args = ok_pick and all(n in flat for n in needs)
        pick += ok_pick
        args_ok += ok_args
        mark = "○" if ok_args else ("△ 인자" if ok_pick else "✗")
        shown = f"{got}({a})" if calls else "답: " + out.replace("\n", " ")[:40]
        print(f"{mark:5} {text[:22]:<24} → {shown}")
    sec = (time.perf_counter() - t0) / len(CASES)
    summary.append((name, pick, args_ok, sec))
    del llm

print("\n모델            도구 고르기  인자까지  요청당")
for name, p, a, s in summary:
    print(f"{name:<15} {p:>2}/{len(CASES)}       {a:>2}/{len(CASES)}    {s:.1f}초")
