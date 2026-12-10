"""09-4. 여러 에이전트가 나눠 일하기 — 조사·작성·검토 에이전트가 '메시지'를 주고받으며 하린의 12월 할 일 브리핑을 만듭니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   모델: qwen3-1.7b-q8(조사), qwen3-4b-q4(작성·검토)
- 에이전트마다 '명함'(이름·하는 일·쓸 수 있는 도구)을 두고, 일은 '작업' 메시지로 주고받습니다 (A2A 의 Agent Card·Task·Artifact 개념을 흉내 낸 것, 네트워크 통신은 하지 않음)
- 같은 부탁을 에이전트 하나(4B + 도구 루프)로 풀 때와 비교합니다
- C 는 '일정표' 에이전트만 모델 없는 코드로 바꿉니다 (명함과 작업 형식이 같으면 속이 달라도 바꿔 끼울 수 있음)
"""
import csv
import json
import time
from dataclasses import dataclass, field

from j_agent import DOCS, TOOL_DEFS, has_all, json_chat, tool_loop, tool_system
from j_models import load

REQUEST = "하린의 12월 남은 일정과 내야 할 돈을 날짜순으로 정리한 브리핑을 써 줘."
# 브리핑에 들어 있어야 할 것 (가상 문서 기준)
GOLDS = ["보일러|12일", "15일|주간 회의", "523400|523,400", "18일|치과", "184000|184,000", "24일|송년회", "25일"]


@dataclass
class AgentCard:  # A2A 의 Agent Card 를 본뜬 '명함'
    name: str
    skill: str
    tools: list = field(default_factory=list)


@dataclass
class Task:  # 에이전트 사이에 오가는 작업
    id: str
    sender: str
    receiver: str
    text: str
    status: str = "submitted"
    artifact: str = ""  # 결과물


CARDS = {
    "조사": AgentCard("조사", "하린의 메모·메일·일정표에서 사실을 찾아 목록으로 돌려준다", ["search_notes", "list_files", "read_file"]),
    "작성": AgentCard("작성", "조사 결과만으로 브리핑 글을 쓴다", []),
    "검토": AgentCard("검토", "브리핑이 조사 결과와 맞는지, 빠진 것이 없는지 확인한다", []),
    "일정표": AgentCard("일정표", "일정표(CSV)에서 오늘 뒤 일정을 그대로 돌려준다 · 모델 없음", ["schedule_2026-12.csv"]),
}

small = load("qwen3-1.7b-q8", n_ctx=8192)
big = load("qwen3-4b-q4", n_ctx=8192)
LOG = []


def send(task: Task):
    LOG.append(task)
    t0 = time.perf_counter()
    card = CARDS[task.receiver]
    if task.receiver == "일정표":  # 모델 없이 코드로
        with open(DOCS / "schedule_2026-12.csv", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["날짜"] > "2026-12-10"]
        task.artifact = "\n".join(f"- {r['날짜']} {r['시간']} {r['일정']} ({r['장소']})" for r in rows)
        task.artifact += "\n(출처: schedule_2026-12.csv)"
    elif task.receiver == "조사":  # 1.7B + 읽기 도구만
        tools = [t for t in TOOL_DEFS if t["function"]["name"] in card.tools]
        used = []
        task.artifact = tool_loop(small, task.text, tool_system(
            f"너는 '{card.name}' 에이전트다. {card.skill}. 오늘은 2026-12-10이다. 찾은 사실만 날짜와 금액 그대로 적는다.", tools),
            max_steps=6, log=used)
        task.artifact += f"\n(사용한 도구: {', '.join(used) or '없음'})"
    elif task.receiver == "작성":
        r = json_chat(big, f"너는 '{card.name}' 에이전트다. {card.skill}. 조사 결과에 없는 내용은 쓰지 않는다. 합니다체.",
                      task.text, {"type": "object", "properties": {"briefing": {"type": "string"}}, "required": ["briefing"]},
                      max_tokens=700)
        task.artifact = r["briefing"] if r else ""
    else:  # 검토
        r = json_chat(big, f"너는 '{card.name}' 에이전트다. {card.skill}. 조사 결과에 있는데 브리핑에 빠진 항목, "
                           "조사 결과와 다른 숫자·날짜를 찾는다.", task.text,
                      {"type": "object", "properties": {"ok": {"type": "boolean"}, "problems": {"type": "array", "maxItems": 4,
                       "items": {"type": "string", "maxLength": 80}}}, "required": ["ok", "problems"]}, max_tokens=500)
        task.artifact = json.dumps(r or {"ok": True, "problems": []}, ensure_ascii=False)
    task.status = "completed"
    print(f"  [{task.id}] {task.sender} → {task.receiver} ({time.perf_counter() - t0:.1f}초): {task.text.splitlines()[0][:50]}")
    return task


def multi_agent(schedule_agent="조사"):
    LOG.clear()
    facts = []
    for i, (to, q) in enumerate([(schedule_agent, "12월 일정표의 일정을 모두 찾아 줘"),
                                 ("조사", "내야 할 돈(결제 예정·관리비)과 기한을 찾아 줘")], 1):
        facts.append(send(Task(f"T{i}", "비서 J", to, q)).artifact)
    research = "\n\n".join(facts)
    brief = send(Task("T3", "비서 J", "작성", f"부탁: {REQUEST}\n\n조사 결과:\n{research}")).artifact
    review = json.loads(send(Task("T4", "비서 J", "검토", f"조사 결과:\n{research}\n\n브리핑:\n{brief}")).artifact)
    if not review["ok"] and review["problems"]:
        brief = send(Task("T5", "비서 J", "작성", f"부탁: {REQUEST}\n\n조사 결과:\n{research}\n\n지난 초안:\n{brief}\n\n"
                                                 f"검토 의견(반영해서 다시 쓴다): {review['problems']}")).artifact
    return brief, research, review


print(f"부탁: {REQUEST}\n")
print("===== A. 에이전트 하나 (Qwen3-4B + 도구 루프) =====")
t0 = time.perf_counter()
used = []
single = tool_loop(big, REQUEST, tool_system("너는 하린의 비서 J다. 오늘은 2026-12-10이다. 합니다체로 답한다.\n"
                                             "규칙: 하린에 대한 사실을 지어내지 않는다. 모르는 값은 도구로 찾는다."),
                   max_steps=8, log=used)
ta = time.perf_counter() - t0
print("도구:", used)
print(single)

print("\n에이전트 명함:")
for c in CARDS.values():
    print(f"  - {c.name}: {c.skill} · 도구 {c.tools or '없음'}")

rows = [("A 에이전트 하나", single, 1, ta)]
for label, sched in [("B 여러 에이전트", "조사"), ("C 일정표만 코드", "일정표")]:
    print(f"\n===== {label} (일정: {sched} → 돈: 조사 1.7B → 작성 4B → 검토 4B) =====")
    t0 = time.perf_counter()
    brief, research, review = multi_agent(sched)
    sec = time.perf_counter() - t0
    print("\n[조사 결과]\n" + research)
    print(f"\n[검토] {review}")
    print("\n[최종 브리핑]\n" + brief)
    rows.append((label, brief, len(LOG), sec))

print("\n방식                 필수 항목     메시지 수   시간")
for label, text, n, sec in rows:
    ok, miss = has_all(text, GOLDS)
    print(f"{label:<16} {len(GOLDS) - len(miss)}/{len(GOLDS)} {'' if ok else '빠짐 ' + str(miss)}   {n:>3}   {sec:6.1f}초")
