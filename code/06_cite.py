"""06-5. 근거를 인용하며 답하기 — 하이브리드 검색+재정렬(06-4)로 찾은 조각 3개를 번호와 날짜를 붙여 넘기고, 답과 인용 번호를 JSON 으로 받습니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python numpy · 먼저 06_collect.py, 06_vector.py
채점: ① 답에 정답 낱말이 있는가 ② 인용한 조각이 정답 파일인가 ③ 문서에 없는 질문에는 '찾지 못함'이라고 하는가
"""
import json
import time

import numpy as np

from j_models import load
from rag_common import (BM25, QUERY_INSTRUCT, QUESTIONS, UNANSWERABLE, VECTORS, doc_text, embed, embedder,
                        load_chunks, rerank_score, reranker, rrf)

chunks = load_chunks()
texts = [doc_text(c) for c in chunks]
V, emb, bm25, rr = np.load(VECTORS), embedder(), BM25(texts), reranker()

SYSTEM = ("너는 하린의 개인 비서 J다. 오늘은 2026-12-09(수)이다. 아래 [자료]만 근거로 합니다체로 짧게 답한다.\n"
          "- 답에 쓴 자료의 번호를 sources 에 넣는다.\n- 자료끼리 내용이 다르면 날짜가 더 최근인 자료를 따른다.\n"
          "- 자료에 답이 없으면 found 를 false 로 하고 answer 에 '자료에서 찾지 못했습니다'라고 쓴다.")
# 같은 내용, 키 순서만 다른 두 스키마. 모델은 JSON 을 앞에서부터 쓰므로 순서가 '생각하는 순서'가 됩니다.
FOUND_FIRST = {"type": "object", "properties": {"found": {"type": "boolean"}, "answer": {"type": "string"},
                                                "sources": {"type": "array", "items": {"type": "integer"}}},
               "required": ["found", "answer", "sources"]}
ANSWER_FIRST = {"type": "object", "properties": {"answer": {"type": "string"},
                                                 "sources": {"type": "array", "items": {"type": "integer"}},
                                                 "found": {"type": "boolean"}},
                "required": ["answer", "sources", "found"]}


def retrieve(q, k=3, topn=5):
    r_hyb = rrf([list(np.argsort(-bm25.scores(q))), list(np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ V.T)[0]))])
    cand = r_hyb[:topn]
    scores = [rerank_score(rr, q, texts[i]) for i in cand]
    return [cand[j] for j in np.argsort(scores)[::-1]][:k]


def answer(llm, q, schema):
    ids = retrieve(q)
    context = "\n".join(f"[{n}] ({chunks[i]['type']}, {chunks[i]['date'] or '날짜 없음'}, {chunks[i]['source']})\n{chunks[i]['text']}"
                        for n, i in enumerate(ids, 1))
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM},
                                             {"role": "user", "content": f"[자료]\n{context}\n\n[질문] {q} /no_think"}],
                                   temperature=0, max_tokens=200, response_format={"type": "json_object", "schema": schema})
    out = json.loads(r["choices"][0]["message"]["content"])
    cited = [chunks[ids[n - 1]]["source"] for n in out["sources"] if 1 <= n <= len(ids)]
    return out, cited


def run(llm, label, schema, verbose):
    ok_ans = ok_cite = 0
    t0 = time.perf_counter()
    print(f"\n===== {label} =====")
    for q, gold, key in QUESTIONS:
        out, cited = answer(llm, q, schema)
        a_ok = any(k in out["answer"].replace(" ", "") or k in out["answer"] for k in key.split("|"))
        c_ok = bool(cited) and all(c in gold for c in cited)
        ok_ans += a_ok
        ok_cite += c_ok
        if verbose:
            print(f"[답 {'○' if a_ok else '✗'} · 인용 {'○' if c_ok else '✗'}] {q}\n      → {out['answer']}  ⟨{', '.join(cited) or '인용 없음'}⟩")
    sec = (time.perf_counter() - t0) / len(QUESTIONS)
    q, _, _ = UNANSWERABLE
    out, cited = answer(llm, q, schema)
    print(f"[문서에 없는 질문] {q} → found={out['found']} · {out['answer']}  ⟨{', '.join(cited) or '인용 없음'}⟩")
    print(f"→ 답 맞음 {ok_ans}/{len(QUESTIONS)} · 인용 맞음 {ok_cite}/{len(QUESTIONS)} · 질문당 {sec:.1f}초(검색+재정렬+답)")


# 검색은 똑같이 두고 '읽는 쪽'만 바꿔 봅니다: 스키마 키 순서, 그리고 모델 크기.
small = load("qwen3-1.7b-q8", n_ctx=4096)
run(small, "1.7B · found 먼저", FOUND_FIRST, False)
run(small, "1.7B · answer 먼저", ANSWER_FIRST, False)
big = load("qwen3-4b-q4", n_ctx=4096)
run(big, "4B(Q4) · answer 먼저", ANSWER_FIRST, True)

# 비교: 자료 없이 모델에게 그냥 물으면?
print("\n[비교] 자료 없이 그냥 물었을 때")
for q in ["다음 치과 예약 언제야?", "HL-2025-00931 계약은 언제 끝나?"]:
    r = small.create_chat_completion(messages=[{"role": "system", "content": "너는 하린의 개인 비서 J다. 합니다체로 짧게 답한다."},
                                             {"role": "user", "content": q + " /no_think"}], temperature=0, max_tokens=80)
    print(f"   {q} → {' '.join(r['choices'][0]['message']['content'].split('</think>')[-1].split())}")
