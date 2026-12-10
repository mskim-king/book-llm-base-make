"""09-3. 여러 단계 일 맡기기: '다음 주 회의 준비해 줘' — 자유로운 에이전트(도구 루프) vs 정해 둔 워크플로(그래프)
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   모델: qwen3-4b-q4
워크플로: 다음 회의 찾기(코드) → 회의록 모으기(코드) → 할 일 뽑기(모델) → 안건 초안(모델) → 검사(코드) → 승인(사람)
"""
import csv
import datetime as dt
import json
import time
from pathlib import Path

from j_agent import DOCS, END, Graph, has_all, json_chat, tool_loop, tool_system
from j_models import load

TODAY = dt.date(2026, 12, 10)
OUT = Path(__file__).resolve().parent / "out"
REQUEST = "다음 주 회의 준비해 줘. 일시·장소, 지난 회의에서 정한 것, 남은 할 일, 안건 초안을 정리해 줘."
# 결과에 들어 있어야 할 것 — 출시일은 12/8 회의에서 바뀐 2월 24일이어야 함
GOLDS = ["15일", "10시|10:00", "5층 대회의실", "2월 24일|2027-02-24", "배터리", "서연", "지훈"]
STALE = "3월 10일"

llm = load("qwen3-4b-q4", n_ctx=8192)


# ---------- A. 자유로운 에이전트: 부탁 한 줄 + 도구 ----------
def free_agent():
    log = []
    sys_prompt = tool_system("너는 하린의 비서 J다. 오늘은 2026-12-10(목)이다. 합니다체로 답한다.\n"
                             "규칙: 하린에 대한 사실을 지어내지 않는다. 모르는 값은 도구로 찾는다.")
    ans = tool_loop(llm, REQUEST, sys_prompt, max_steps=8, log=log)
    return ans, log


# ---------- B. 워크플로 ----------
def find_meeting(st):  # 코드: 일정표에서 오늘 뒤 첫 '회의'
    with open(DOCS / "schedule_2026-12.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if "회의" in row["일정"] and dt.date.fromisoformat(row["날짜"]) > TODAY:
                return {"meeting": row}
    return {"meeting": None}


def gather(st):  # 코드: 최근 회의록 2개를 날짜 순으로
    files = sorted(DOCS.glob("meeting_*_weekly.md"))[-2:]
    return {"notes": [(f.name, f.read_text(encoding="utf-8")) for f in files]}


TODO_SCHEMA = {"type": "object", "properties": {"todos": {"type": "array", "items": {"type": "object", "properties": {
    "who": {"type": "string"}, "what": {"type": "string"}, "due": {"type": "string"}, "source": {"type": "string"}},
    "required": ["who", "what", "due", "source"]}}}, "required": ["todos"]}
AGENDA_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "minItems": 3, "maxItems": 5, "items": {
    "type": "object", "properties": {"title": {"type": "string"}, "detail": {"type": "string"}, "source": {"type": "string"}},
    "required": ["title", "detail", "source"]}}}, "required": ["items"]}


def notes_text(st):
    return "\n\n".join(f"[{n}]\n{t}" for n, t in st["notes"])


def extract_todos(st):  # 모델: 회의록에서 할 일
    r = json_chat(llm, "회의록에서 사람에게 맡긴 할 일만 뽑는다. source 에는 회의록 파일 이름을 적는다.",
                  notes_text(st), TODO_SCHEMA, max_tokens=600)
    return {"todos": r["todos"] if r else []}


def draft(st):  # 모델: 안건 초안 (검사에서 돌아왔으면 지적 사항을 함께 줌)
    m = st["meeting"]
    fb = f"\n\n지난 초안의 문제: {st['feedback']}. 고쳐서 다시 쓴다." if st.get("feedback") else ""
    r = json_chat(llm, "다음 회의 안건 초안을 만든다. 회의록이 서로 다르면 날짜가 나중인 회의록을 따른다. "
                       "detail 에는 숫자·날짜를 회의록 그대로 적고, source 에는 근거 파일 이름을 적는다.",
                  f"다음 회의: {m['날짜']} {m['시간']} {m['장소']}\n남은 할 일: {json.dumps(st['todos'], ensure_ascii=False)}"
                  f"\n\n{notes_text(st)}{fb}", AGENDA_SCHEMA, max_tokens=900)
    return {"agenda": r["items"] if r else [], "drafts": st.get("drafts", 0) + 1}


def check(st):  # 코드: 근거 파일이 실제로 있는지, 옛 출시일을 쓰지 않았는지
    names = {n for n, _ in st["notes"]}
    problems = []
    for it in st["agenda"]:
        if not any(n in it["source"] for n in names):
            problems.append(f"'{it['title']}' 의 근거({it['source']})가 회의록에 없음")
        if STALE in it["detail"] and "2월 24일" not in it["detail"]:
            problems.append(f"'{it['title']}' 에 바뀌기 전 출시일({STALE})을 씀 — 12/8 회의록에서 2월 24일로 바뀜")
    return {"feedback": "; ".join(problems), "checked": st.get("checked", []) + [len(problems)]}


def approve(st):  # 사람: 미리보기를 보고 확인 (여기서는 '승인'으로 흉내, 실제 발송은 하지 않음)
    m = st["meeting"]
    lines = [f"# {m['날짜']} {m['시간']} {m['일정']} ({m['장소']})", "", "## 남은 할 일"]
    lines += [f"- {t['who']}: {t['what']} (기한 {t['due']}) [{t['source']}]" for t in st["todos"]]
    lines += ["", "## 안건"] + [f"{i}. {it['title']} — {it['detail']} [{it['source']}]" for i, it in enumerate(st["agenda"], 1)]
    md = "\n".join(lines)
    OUT.mkdir(exist_ok=True)
    (OUT / f"agenda_{m['날짜']}.md").write_text(md, encoding="utf-8")
    return {"preview": md, "approved": True}


g = Graph()
for name, f in [("다음 회의 찾기", find_meeting), ("회의록 모으기", gather), ("할 일 뽑기", extract_todos),
                ("안건 초안", draft), ("검사", check), ("승인", approve)]:
    g.add_node(name, f)
g.add_edge("다음 회의 찾기", "회의록 모으기")
g.add_edge("회의록 모으기", "할 일 뽑기")
g.add_edge("할 일 뽑기", "안건 초안")
g.add_edge("안건 초안", "검사")
g.add_conditional("검사", lambda s: "승인" if not s["feedback"] or s["drafts"] >= 2 else "안건 초안")
g.add_edge("승인", END)

print(f"부탁: {REQUEST}\n")
print("===== A. 자유로운 에이전트 (Qwen3-4B + 도구 루프) =====")
t0 = time.perf_counter()
a, log = free_agent()
ta = time.perf_counter() - t0
print("도구:", log)
print(a)
oka, missa = has_all(a, GOLDS)

print("\n===== B. 워크플로 (그래프) =====")
t0 = time.perf_counter()
trace = []
st = g.run({}, "다음 회의 찾기", trace=trace)
tb = time.perf_counter() - t0
for node, nxt, sec in trace:
    print(f"  {node:<8} {sec:5.1f}초 → {nxt}")
print(f"검사에서 찾은 문제 수(초안마다): {st['checked']} · 마지막 지적: {st['feedback'] or '없음'}")
print("\n[승인 전 미리보기 — 참석자에게 보낼까요?]")
print(st["preview"])
okb, missb = has_all(st["preview"], GOLDS)

print("\n방식              필수 항목         옛 출시일(3월 10일)만 씀   시간")
for label, ok, miss, text, sec in [("A 자유 에이전트", oka, missa, a, ta), ("B 워크플로", okb, missb, st["preview"], tb)]:
    stale = STALE in text and "2월 24일" not in text
    print(f"{label:<14} {len(GOLDS) - len(miss)}/{len(GOLDS)} {'' if ok else '빠짐 ' + str(miss):<24} {'예' if stale else '아니오':<6} {sec:6.1f}초")
