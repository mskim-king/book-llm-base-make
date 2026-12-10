"""07-4. GraphRAG로 내 지식 연결하기 — 메모에서 (대상, 관계, 값) 삼중항을 뽑아 그래프를 만들고,
질문에 나온 이름에서 출발해 이웃을 따라가며 근거를 모읍니다. 여러 메모를 건너야 답이 나오는 질문으로 벡터 검색과 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python numpy   모델: qwen3-4b-q4(삼중항 뽑기·답), qwen3-embed-0.6b-q8(벡터 검색)
※ 논문의 GraphRAG(커뮤니티 요약으로 '전체를 묻는 질문'에 답함)가 아니라, 그래프 이웃을 따라가는 '지역 검색'만 구현합니다.
"""
import json
import time
from collections import defaultdict, deque

import numpy as np

from j_models import load
from rag_common import QUERY_INSTRUCT, embed, embedder

NOTES = [
    "민호 선배는 KX-200 프로젝트의 팀장이다.",
    "KX-200의 출시일은 2027년 2월 24일로 바뀌었다.",
    "서연은 민호 선배 팀에서 마케팅을 맡고 있다.",
    "지훈은 겨울 워크숍 준비 담당이다.",
    "겨울 워크숍은 강원도 평창 연수원에서 열린다.",
    "하준은 하린의 동생이고, 서연과 같은 대학 동아리 출신이다.",
    "서연이 팀 스터디 교재로 추천한 책은 『데이터로 일하는 법』이다.",
    "평창 연수원은 회사 정문에서 버스로 3시간 걸린다.",
    "민수 팀장은 KX-100 프로젝트를 맡았다.",
    "KX-100은 2025년 5월에 출시됐다.",
]
# (질문, 정답 낱말, 몇 개의 메모를 이어야 하는가)
QUESTIONS = [
    ("서연은 무슨 일을 해?", "마케팅", 1),
    ("민호 선배가 맡은 프로젝트는 언제 출시돼?", "2월 24일", 2),
    ("지훈이 준비하는 행사는 어디서 열려?", "평창", 2),
    ("하준과 같은 동아리였던 사람이 추천한 책은?", "데이터로 일하는 법", 2),
    ("지훈이 준비하는 행사 장소까지 버스로 얼마나 걸려?", "3시간", 3),
    ("서연이 일하는 팀의 프로젝트는 언제 출시돼?", "2월 24일", 3),
]
HOPS = 2

llm = load("qwen3-4b-q4", n_ctx=4096)
emb = embedder()

# ① 메모마다 삼중항 뽑기
TRIPLE = {"type": "object", "properties": {"triples": {"type": "array", "items": {
    "type": "object", "properties": {"s": {"type": "string"}, "p": {"type": "string"}, "o": {"type": "string"}},
    "required": ["s", "p", "o"]}}}, "required": ["triples"]}
SYS_T = ("문장에서 (대상, 관계, 값) 삼중항을 모두 뽑는다. 사람 이름은 '선배'·'씨'·'팀장' 같은 호칭을 빼고 이름만 쓴다. "
         "대상과 값은 문장에 나온 이름·날짜·장소를 그대로 쓴다.")
t0 = time.perf_counter()
triples = []
for n, note in enumerate(NOTES):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYS_T},
                                             {"role": "user", "content": note + " /no_think"}],
                                   temperature=0, max_tokens=200, response_format={"type": "json_object", "schema": TRIPLE})
    for t in json.loads(r["choices"][0]["message"]["content"])["triples"]:
        triples.append((t["s"].strip(), t["p"].strip(), t["o"].strip(), n))
print(f"① 메모 {len(NOTES)}개 → 삼중항 {len(triples)}개 ({time.perf_counter() - t0:.1f}초)")
for s, p, o, n in triples:
    print(f"   ({s}) -[{p}]-> ({o})   ← 메모 {n}")

def build(triples):
    g = defaultdict(list)                       # 이름 → [(이웃, 삼중항 번호)]
    for i, (s, p, o, _) in enumerate(triples):
        g[s].append((o, i))
        g[o].append((s, i))
    return g


graph = build(triples)
print(f"   그래프: 이름(노드) {len(graph)}개, 관계(엣지) {len(triples)}개")

# ② 이름 잇기: 짧은 이름이 긴 이름 안에 들어 있으면 같은 것을 가리킬 수 있으므로 '포함' 관계로 잇기
#    예: '겨울 워크숍 준비 담당' ⊃ '겨울 워크숍', '민호 선배 팀에서 마케팅을' ⊃ '민호'
linked = list(triples)
names = sorted(graph, key=len)
for a in names:
    for b in names:
        if a != b and len(a) >= 2 and a in b and not a.isdigit():
            linked.append((b, "포함", a, -1))
graph_linked = build(linked)
print(f"② 이름 잇기: '포함' 관계 {len(linked) - len(triples)}개 추가")
for s, p, o, n in linked[len(triples):]:
    print(f"   ({s}) -[포함]-> ({o})")


def graph_context(q, graph=graph, triples=triples):
    seeds = [v for v in graph if v in q or (len(v) >= 2 and v.replace(" ", "") in q.replace(" ", ""))]
    seen, used, queue = set(seeds), set(), deque((s, 0) for s in seeds)
    while queue:                                # 질문에 나온 이름에서 HOPS 걸음까지 이웃 따라가기
        v, d = queue.popleft()
        if d == HOPS:
            continue
        for nb, i in graph[v]:
            used.add(i)
            if nb not in seen:
                seen.add(nb)
                queue.append((nb, d + 1))
    lines = [f"({triples[i][0]}) -[{triples[i][1]}]-> ({triples[i][2]})" for i in sorted(used)]
    return seeds, lines


V = embed(emb, NOTES)


def vector_context(q, k=3):
    return [NOTES[i] for i in np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ V.T)[0])[:k]]


SYS_A = "아래 [근거]만 사용해 합니다체 한 문장으로 답한다. 근거를 여러 개 이어서 생각해도 된다. 근거로 알 수 없으면 '알 수 없습니다'라고 한다."


def ask(q, ctx):
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYS_A},
                                             {"role": "user", "content": "[근거]\n" + "\n".join(ctx) + f"\n\n[질문] {q} /no_think"}],
                                   temperature=0, max_tokens=120)
    return " ".join(r["choices"][0]["message"]["content"].split("</think>")[-1].split())


score = {"벡터(메모 3개)": 0, f"그래프({HOPS}걸음)": 0, "그래프+이름 잇기": 0}
print()
for q, key, hops in QUESTIONS:
    print(f"🔎 {q}  (이어야 할 메모 {hops}개)")
    vc = vector_context(q)
    a = ask(q, vc)
    score["벡터(메모 3개)"] += key in a
    print(f"   벡터  [{'○' if key in a else '✗'}] {a}")
    seeds, gc = graph_context(q)
    a = ask(q, gc)
    score[f"그래프({HOPS}걸음)"] += key in a
    print(f"   그래프 [{'○' if key in a else '✗'}] {a}   (출발: {seeds}, 근거 삼중항 {len(gc)}개)")
    seeds, gc = graph_context(q, graph_linked, linked)
    a = ask(q, gc)
    score["그래프+이름 잇기"] += key in a
    print(f"   +잇기  [{'○' if key in a else '✗'}] {a}   (근거 삼중항 {len(gc)}개)")
print("\n맞힌 질문:", " · ".join(f"{k} {v}/{len(QUESTIONS)}" for k, v in score.items()))
