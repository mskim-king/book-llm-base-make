"""06-3. 임베딩과 벡터 검색 — 조각을 Qwen3-Embedding-0.6B 로 벡터로 바꾸고, 질문과 코사인 유사도가 높은 조각을 찾습니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python numpy   (qwen3-embed-0.6b-q8, 약 0.64GB) · 먼저 python 06_collect.py
결과 벡터는 code/out/vectors.npy 에 저장해 다음 예제가 다시 씁니다.
"""
import time

import numpy as np

from rag_common import QUERY_INSTRUCT, QUESTIONS, VECTORS, doc_text, embed, embedder, hit, load_chunks

chunks = load_chunks()
t = time.perf_counter()
model = embedder()
print(f"임베딩 모델 불러오기: {time.perf_counter() - t:.1f}초")

t = time.perf_counter()
V = embed(model, [doc_text(c) for c in chunks])
sec = time.perf_counter() - t
np.save(VECTORS, V)
print(f"조각 {len(chunks)}개 → 벡터 {V.shape} ({sec:.1f}초, 조각당 {sec / len(chunks):.2f}초), 파일 크기 {VECTORS.stat().st_size / 1024:.0f}KB")

# 지시문 효과 비교: 질문 앞에 지시문을 붙일 때와 뺄 때
for label, prefix in [("지시문 없음", ""), ("지시문 붙임", QUERY_INSTRUCT)]:
    Q = embed(model, [prefix + q for q, _, _ in QUESTIONS])
    S = Q @ V.T                                              # 코사인 유사도 표 (질문 × 조각)
    ranked = [list(np.argsort(-row)) for row in S]
    h1 = sum(hit(r, chunks, gold, 1) for r, (_, gold, _) in zip(ranked, QUESTIONS))
    h3 = sum(hit(r, chunks, gold, 3) for r, (_, gold, _) in zip(ranked, QUESTIONS))
    miss = [q for r, (q, gold, _) in zip(ranked, QUESTIONS) if not hit(r, chunks, gold, 1)]
    print(f"\n[{label}] 1등에 정답 {h1}/{len(QUESTIONS)} · 3등 안에 정답 {h3}/{len(QUESTIONS)} · 1등이 틀린 질문: {miss}")

print("\n질문별 1~3등 (지시문 붙임, 점수 = 코사인 유사도)")
for (q, gold, _), row, r in zip(QUESTIONS, S, ranked):
    top = " | ".join(f"{'✅' if chunks[i]['source'] in gold else '  '}{chunks[i]['id'][:24]} {row[i]:.3f}" for i in r[:3])
    print(f"🔎 {q}\n   {top}")
