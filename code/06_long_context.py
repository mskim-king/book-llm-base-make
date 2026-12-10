"""06-6. 문서를 통째로 넣을까, 찾아서 넣을까 — 긴 문맥(문서 전체를 프롬프트에) vs RAG(찾은 3조각만)를 같은 질문으로 비교합니다.
필요: python 06_collect.py, python 06_vector.py 를 먼저 실행 (out/docs.jsonl, out/vectors.npy)
모델: qwen3-1.7b-q8, qwen3-4b-q4 (CPU). 전체 실행에 CPU 4코어 기준 10분 남짓 걸립니다.
"""
# ci: skip  (모델 파일이 필요해 CI 에서는 건너뜁니다)
import json
import time

import numpy as np

from j_models import load
from rag_common import (BM25, CHUNKS, QUERY_INSTRUCT, QUESTIONS, UNANSWERABLE, VECTORS, doc_text, embed, embedder,
                        load_chunks, reranker, rerank_score, rrf)

DOCS = [json.loads(line) for line in (CHUNKS.parent / "docs.jsonl").read_text(encoding="utf-8").splitlines()]
chunks = load_chunks()
texts = [doc_text(c) for c in chunks]
V, emb, bm25, rr = np.load(VECTORS), embedder(), BM25(texts), reranker()

# 06_cite.py 와 같은 규칙·같은 스키마(answer 먼저)
RULES = ("너는 하린의 개인 비서 J다. 오늘은 2026-12-09(수)이다. 아래 [자료]만 근거로 합니다체로 짧게 답한다.\n"
         "- 답에 쓴 자료의 번호를 sources 에 넣는다.\n- 자료끼리 내용이 다르면 날짜가 더 최근인 자료를 따른다.\n"
         "- 자료에 답이 없으면 found 를 false 로 하고 answer 에 '자료에서 찾지 못했습니다'라고 쓴다.")
SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"},
                                           "sources": {"type": "array", "items": {"type": "integer"}},
                                           "found": {"type": "boolean"}},
          "required": ["answer", "sources", "found"]}


def block(items):
    return "\n".join(f"[{n}] ({d['type']}, {d['date'] or '날짜 없음'}, {d['source']})\n{d['text']}" for n, d in enumerate(items, 1))


def retrieve(q, k=3, topn=5):
    r_hyb = rrf([list(np.argsort(-bm25.scores(q))), list(np.argsort(-(embed(emb, [QUERY_INSTRUCT + q]) @ V.T)[0]))])
    cand = r_hyb[:topn]
    scores = [rerank_score(rr, q, texts[i]) for i in cand]
    return [chunks[cand[j]] for j in np.argsort(scores)[::-1]][:k]


def ask(llm, items, q, docs_in_system):
    if docs_in_system:   # 자료를 앞(system)에 고정 → 질문이 바뀌어도 앞부분이 같아 다시 계산하지 않음(접두 캐시)
        msgs = [{"role": "system", "content": f"{RULES}\n\n[자료]\n{block(items)}"},
                {"role": "user", "content": f"[질문] {q} /no_think"}]
    else:
        msgs = [{"role": "system", "content": RULES},
                {"role": "user", "content": f"[자료]\n{block(items)}\n\n[질문] {q} /no_think"}]
    t0 = time.perf_counter()
    r = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=200,
                                   response_format={"type": "json_object", "schema": SCHEMA})
    out = json.loads(r["choices"][0]["message"]["content"])
    cited = [items[n - 1]["source"] for n in out["sources"] if 1 <= n <= len(items)]
    return out, cited, r["usage"]["prompt_tokens"], time.perf_counter() - t0


def run(llm, label, mode):
    ok_a = ok_c = 0
    toks, secs = [], []
    wrong = []
    for q, gold, key in QUESTIONS + [UNANSWERABLE]:
        items = DOCS if mode == "whole" else retrieve(q)
        t0 = time.perf_counter()
        out, cited, n_tok, _ = ask(llm, items, q, docs_in_system=(mode == "whole"))
        secs.append(time.perf_counter() - t0)   # 검색 시간까지 포함
        toks.append(n_tok)
        if not gold:     # 문서에 없는 질문
            unans = f"found={out['found']} · {out['answer']}"
            continue
        a = any(k in out["answer"].replace(" ", "") or k in out["answer"] for k in key.split("|"))
        c = bool(cited) and all(s in gold for s in cited)
        ok_a += a
        ok_c += c
        if not a:
            wrong.append(f"{q} → {out['answer'][:40]}")
    n = len(QUESTIONS)
    print(f"\n===== {label} =====")
    print(f"답 맞음 {ok_a}/{n} · 인용 맞음 {ok_c}/{n} · 프롬프트 평균 {np.mean(toks):,.0f}토큰")
    print(f"질문당 평균 {np.mean(secs):.1f}초 (첫 질문 {secs[0]:.1f}초, 나머지 평균 {np.mean(secs[1:]):.1f}초)")
    print(f"문서에 없는 질문 → {unans}")
    for w in wrong:
        print("   ✗", w)


print(f"문서 {len(DOCS)}개 전체 글자 {sum(len(d['text']) for d in DOCS):,}자 · 조각 {len(chunks)}개")
for name in ["qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=8192)
    tag = "1.7B" if "1.7b" in name else "4B(Q4)"
    run(llm, f"{tag} · 통째로(문서 {len(DOCS)}개 전부)", "whole")
    run(llm, f"{tag} · RAG(찾은 3조각)", "rag")
    del llm
