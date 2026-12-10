"""06-4. 하이브리드 검색과 재정렬 — BM25(낱말 일치)와 벡터 검색(뜻 비슷함)을 RRF 로 합치고, 재정렬 모델로 다시 줄 세웁니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python numpy   (bge-reranker-m3-q8, 약 0.64GB 추가) · 먼저 06_collect.py, 06_vector.py
"""
import time

import numpy as np

from rag_common import (BM25, QUERY_INSTRUCT, QUESTIONS, VECTORS, doc_text, embed, embedder, hit, load_chunks,
                        rerank_score, reranker, rrf)

chunks = load_chunks()
texts = [doc_text(c) for c in chunks]
V = np.load(VECTORS)
emb = embedder()
bm25 = BM25(texts)
rr = reranker()

TOPN = 5                     # 재정렬할 후보 수
methods = {"BM25": [], "벡터": [], "하이브리드(RRF)": [], "하이브리드+재정렬": []}
rerank_sec = 0.0
for q, gold, _ in QUESTIONS:
    r_bm = list(np.argsort(-bm25.scores(q)))
    r_vec = list(np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ V.T)[0]))
    r_hyb = rrf([r_bm, r_vec])
    t = time.perf_counter()
    cand = r_hyb[:TOPN]
    scores = [rerank_score(rr, q, texts[i]) for i in cand]
    r_rer = [cand[j] for j in np.argsort(scores)[::-1]] + r_hyb[TOPN:]
    rerank_sec += time.perf_counter() - t
    for name, r in zip(methods, [r_bm, r_vec, r_hyb, r_rer]):
        methods[name].append(r)

print(f"{'방법':<14}{'1등 정답':>8}{'3등 안 정답':>11}   1등이 틀린 질문")
for name, ranks in methods.items():
    h1 = sum(hit(r, chunks, g, 1) for r, (_, g, _) in zip(ranks, QUESTIONS))
    h3 = sum(hit(r, chunks, g, 3) for r, (_, g, _) in zip(ranks, QUESTIONS))
    miss = [q[:16] for r, (q, g, _) in zip(ranks, QUESTIONS) if not hit(r, chunks, g, 1)]
    print(f"{name:<14}{h1:>6}/{len(QUESTIONS)}{h3:>9}/{len(QUESTIONS)}   {miss}")
print(f"\n재정렬 시간: 질문당 {rerank_sec / len(QUESTIONS):.2f}초 (후보 {TOPN}개)")

print("\n자세히 보기: 'KX-200 출시일이 최종적으로…' 1~3등")
i = 1
for name, ranks in methods.items():
    print(f"   {name:<14} " + " | ".join(chunks[j]["id"][:26] for j in ranks[i][:3]))
