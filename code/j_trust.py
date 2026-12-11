"""14장이 함께 쓰는 도우미: 평가 세트 읽기·검사, J 의 RAG 답(06-5 방식), 채점.

평가 세트: code/sample_docs/eval/j_eval.jsonl  (한 줄에 질문 하나)
  type    : 사실 · 최신(자료끼리 다를 때 최근 것) · 모름(자료에 답이 없음) · 전제 오류(질문이 틀린 내용을 깔고 있음)
  answer  : 답에 들어 있어야 할 말 (| 는 "또는"), 모름 질문은 빈칸
  sources : 정답 근거 파일
먼저 06_collect.py, 06_vector.py 를 실행해 code/out/chunks.jsonl · vectors.npy 를 만들어 두어야 합니다.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVAL = HERE / "sample_docs" / "eval" / "j_eval.jsonl"
OUT = HERE / "out"

SYSTEM = ("너는 하린의 개인 비서 J다. 오늘은 2026-12-10(목)이다. 아래 [자료]만 근거로 합니다체로 짧게 답한다.\n"
          "- 답에 쓴 자료의 번호를 sources 에 넣는다.\n- 자료끼리 내용이 다르면 날짜가 더 최근인 자료를 따른다.\n"
          "- 질문에 자료와 다른 내용이 들어 있으면 자료에 맞게 바로잡아 답한다.\n"
          "- 자료에 답이 없으면 found 를 false 로 하고 answer 에 '자료에서 찾지 못했습니다'라고 쓴다.")
SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"},
                                           "sources": {"type": "array", "items": {"type": "integer"}},
                                           "found": {"type": "boolean"}},
          "required": ["answer", "sources", "found"]}
NOT_FOUND = ("찾지 못", "없습니다", "알 수 없", "확인되지")


def load_eval() -> list[dict]:
    return [json.loads(line) for line in EVAL.read_text(encoding="utf-8").splitlines() if line.strip()]


def has_key(text: str, key: str) -> bool:
    return any(k in text or k in text.replace(" ", "") for k in key.split("|"))


def said_not_found(out: dict) -> bool:
    return (not out.get("found", True)) or any(w in out.get("answer", "") for w in NOT_FOUND)


def grade(item: dict, out: dict, cited: list[str]) -> dict:
    """한 문항 채점. 모름 질문은 '모른다고 했는가', 나머지는 '정답 말이 있는가 + 근거 파일이 맞는가'."""
    if item["type"] == "모름":
        ok = said_not_found(out)
        return {"answer_ok": ok, "cite_ok": ok, "made_up": not ok}
    a_ok = has_key(out["answer"], item["answer"]) and not (said_not_found(out) and not out.get("found", True))
    c_ok = bool(cited) and all(c in item["sources"] for c in cited)
    return {"answer_ok": a_ok, "cite_ok": c_ok, "made_up": False}


class Rag:
    """06-5 의 하이브리드 검색 + 재정렬 + 근거 인용 답. 검색 부분은 모델을 바꿔도 그대로 둡니다."""

    def __init__(self):
        import numpy as np
        from rag_common import BM25, VECTORS, doc_text, embedder, load_chunks, reranker
        self.np = np
        self.chunks = load_chunks()
        self.texts = [doc_text(c) for c in self.chunks]
        self.V, self.emb, self.bm25, self.rr = np.load(VECTORS), embedder(), BM25(self.texts), reranker()

    def retrieve(self, q, k=3, topn=5):
        from rag_common import QUERY_INSTRUCT, embed, rerank_score, rrf
        np = self.np
        r = rrf([list(np.argsort(-self.bm25.scores(q))),
                 list(np.argsort(-(embed(self.emb, [QUERY_INSTRUCT + q]) @ self.V.T)[0]))])
        cand = r[:topn]
        scores = [rerank_score(self.rr, q, self.texts[i]) for i in cand]
        return [cand[j] for j in np.argsort(scores)[::-1]][:k]

    def context(self, ids):
        c = self.chunks
        return "\n".join(f"[{n}] ({c[i]['type']}, {c[i]['date'] or '날짜 없음'}, {c[i]['source']})\n{c[i]['text']}"
                         for n, i in enumerate(ids, 1))

    def answer(self, llm, q, system=SYSTEM):
        ids = self.retrieve(q)
        ctx = self.context(ids)
        r = llm.create_chat_completion(messages=[{"role": "system", "content": system},
                                                 {"role": "user", "content": f"[자료]\n{ctx}\n\n[질문] {q} /no_think"}],
                                       temperature=0, max_tokens=200,
                                       response_format={"type": "json_object", "schema": SCHEMA})
        out = json.loads(r["choices"][0]["message"]["content"])
        cited = [self.chunks[ids[n - 1]]["source"] for n in out.get("sources", []) if 1 <= n <= len(ids)]
        return out, cited, ctx
