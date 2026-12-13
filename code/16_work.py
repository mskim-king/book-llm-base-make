"""16-1. 업무 비서 — 사내 문서 질의응답 + 회의록 요약 + 일정 정리를 한 흐름으로
# ci: skip (Qwen3 4B · 임베딩 · 재정렬 모델이 필요해 CI 에서는 건너뜀)

먼저 06_collect.py, 06_vector.py 를 실행해 code/out/chunks.jsonl · vectors.npy 를 만들어 두어야 합니다.
 ① 질문에 답하기  : 6장 하이브리드 검색 + 재정렬, 근거 파일 인용, 자료에 없으면 '찾지 못했습니다' (14장 채점 방식)
 ② 회의록 요약    : 결정·할 일·날짜를 JSON 칸으로 뽑고, 코드가 '근거 문장이 회의록에 있는지' 확인
 (③ 일정 정리는 모델이 필요 없어 16_schedule.py 로 나눴습니다)
"""
import csv
import datetime as dt
import re
import time
from pathlib import Path

import j_trust as T
from j_blog import chat
from j_models import load

DOCS = Path(__file__).resolve().parent / "sample_docs"
TODAY = dt.date(2026, 12, 10)

llm = load("qwen3-4b-q4", n_ctx=4096)
rag = T.Rag()

# ───────────── ① 질문에 답하기 ─────────────
print("[1] 사내 문서 질의응답 (찾기 → 근거와 함께 답하기)")
QA = [("KX-200 출시일이 최종적으로 언제로 정해졌어?", {"meeting_2026-12-08_weekly.md"}, "2월 24일"),
      ("워크숍 버스 몇 시에 출발해?", {"meeting_2026-11-20_kickoff.md"}, "8시"),
      ("다음 주간 회의 어디서 해?", {"meeting_2026-12-08_weekly.md", "schedule_2026-12.csv"}, "5층"),
      ("마케팅 예산이 얼마로 정해졌지?", {"meeting_2026-12-04_weekly.md"}, "4,500만"),
      ("사무실 주차 등록은 어떻게 해?", None, "")]       # 자료에 없는 질문
ok = 0
t0 = time.perf_counter()
for q, src, key in QA:
    out, cited, _ = rag.answer(llm, q)
    if src is None:
        good = T.said_not_found(out)
    else:
        good = T.has_key(out["answer"], key) and bool(cited) and set(cited) <= src   # 14장과 같은 기준: 인용한 파일이 모두 정답 근거 안에 있어야 함
    ok += good
    print(f"  {'○' if good else '×'} {q}\n      → {out['answer']}  (근거: {', '.join(sorted(set(cited))) or '없음'})")
print(f"  → {ok}/{len(QA)} · {time.perf_counter() - t0:.0f}초")

# ───────────── ② 회의록 요약 ─────────────
print("\n[2] 회의록 요약 (결정 · 할 일 · 날짜)")
SCHEMA = {"type": "object", "properties": {
    "decisions": {"type": "array", "items": {"type": "object", "properties": {
        "what": {"type": "string"}, "quote": {"type": "string"}}, "required": ["what", "quote"]}},
    "actions": {"type": "array", "items": {"type": "object", "properties": {
        "who": {"type": "string"}, "what": {"type": "string"}, "due": {"type": "string"}, "quote": {"type": "string"}},
        "required": ["who", "what", "due", "quote"]}}}, "required": ["decisions", "actions"]}
SYSTEM = ("너는 회의록을 정리하는 비서 J다. 회의록에 적힌 내용만 쓴다. decisions 는 '정했다/확정했다/바뀐다'로 적힌 결정, "
          "actions 는 담당자가 정해진 할 일이다. 담당자나 기한이 적혀 있지 않으면 빈 문자열로 둔다. "
          "quote 에는 근거가 된 회의록 문장을 그대로 옮긴다.")
# 사람이 정한 정답: (파일, 결정에 들어 있어야 할 말, 할 일 담당자들)
GOLD = {"meeting_2026-11-20_kickoff.md": (["1월 15일"], ["지훈"]),
        "meeting_2026-12-04_weekly.md": (["3월 10일", "4,500만"], ["서연", "지훈"]),
        "meeting_2026-12-08_weekly.md": (["2월 24일", "5층"], [])}
tot = {"결정": [0, 0], "담당자": [0, 0]}
bad_quote = made_who = 0
actions_all = []
for name, (dec_keys, who_keys) in GOLD.items():
    text = (DOCS / name).read_text(encoding="utf-8")
    body = re.sub(r"^---.*?---\n", "", text, flags=re.S)
    t0 = time.perf_counter()
    out, u = chat(llm, SYSTEM, f"[회의록]\n{body}", SCHEMA, max_tokens=600)
    sec = time.perf_counter() - t0
    norm = lambda s: re.sub(r"\s+", "", s)
    dec_text = " ".join(d["what"] + d["quote"] for d in out["decisions"])
    got_dec = sum(k in dec_text or k in norm(dec_text) for k in dec_keys)
    whos = {a["who"] for a in out["actions"] if a["who"]}
    got_who = sum(w in whos for w in who_keys)
    # 코드 점검 1: 근거 문장이 회의록에 정말 있는가  2: 담당자 이름이 회의록에 있는가
    quotes = [x["quote"] for x in out["decisions"] + out["actions"]]
    nq = sum(norm(q) not in norm(body) for q in quotes if q)
    nw = sum(a["who"] not in body for a in out["actions"] if a["who"])
    bad_quote += nq
    made_who += nw
    tot["결정"][0] += got_dec; tot["결정"][1] += len(dec_keys)
    tot["담당자"][0] += got_who; tot["담당자"][1] += len(who_keys)
    print(f"  · {name} ({sec:.0f}초, 결정 {len(out['decisions'])}개, 할 일 {len(out['actions'])}개)")
    for d in out["decisions"]:
        print(f"      결정: {d['what']}")
    for a in out["actions"]:
        print(f"      할 일: {a['who'] or '(담당 없음)'} · {a['what']} · 기한 {a['due'] or '-'}")
    print(f"      정답 결정 {got_dec}/{len(dec_keys)} · 정답 담당자 {got_who}/{len(who_keys)} · "
          f"본문에 없는 근거 문장 {nq}개 · 본문에 없는 담당자 {nw}명")
    actions_all += [(name, a) for a in out["actions"]]
print(f"  → 결정 {tot['결정'][0]}/{tot['결정'][1]} · 담당자 {tot['담당자'][0]}/{tot['담당자'][1]} · "
      f"지어낸 근거 {bad_quote} · 지어낸 담당자 {made_who}")
