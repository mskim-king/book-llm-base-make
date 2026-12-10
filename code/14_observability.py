"""14-6. 관찰 가능성 — J 의 한 번의 답을 단계별 '구간(span)'으로 기록하고, 기록으로 느린 곳·틀린 곳 찾기
# ci: skip (모델 파일과 06장에서 만든 검색 색인이 필요해 CI 에서는 건너뜀)

- 기록: code/out/traces.jsonl (한 줄 = 한 구간: trace_id, span_id, parent, 이름, 시작·걸린 시간, 속성)
- 구간: 질문 하나(trace) 안에 검색 → (BM25, 임베딩, 재정렬) → 모델 호출 → 채점
- 분석: 어느 단계가 시간을 가장 많이 쓰나 · 틀린 답의 기록을 열어 원인 보기
개인정보: 기록에는 질문·답 원문 대신 길이와 해시만 남기고, 필요할 때만 원문을 켭니다(14-5).
"""
import hashlib
import json
import time
import uuid
from collections import defaultdict
from contextlib import contextmanager

import numpy as np

import j_trust as T
from j_models import load
from rag_common import QUERY_INSTRUCT, embed, rerank_score, rrf

LOG = T.OUT / "traces.jsonl"
KEEP_TEXT = False  # True 로 바꾸면 질문·답 원문까지 기록(개발 중에만)


class Tracer:
    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8")
        self.stack = []

    @contextmanager
    def span(self, name, **attrs):
        sid = uuid.uuid4().hex[:8]
        parent = self.stack[-1] if self.stack else None
        trace = parent[0] if parent else uuid.uuid4().hex[:8]
        self.stack.append((trace, sid))
        rec = {"trace_id": trace, "span_id": sid, "parent": parent[1] if parent else None, "name": name, "attrs": attrs}
        t0 = time.perf_counter()
        try:
            yield rec["attrs"]
            rec["status"] = "ok"
        except Exception as e:  # 실패도 기록
            rec["status"] = f"error: {type(e).__name__}"
            raise
        finally:
            rec["ms"] = round((time.perf_counter() - t0) * 1000)
            self.stack.pop()
            self.f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.f.flush()


def text_attr(s):
    return s if KEEP_TEXT else {"len": len(s), "sha1": hashlib.sha1(s.encode()).hexdigest()[:10]}


rag = T.Rag()
llm = load("qwen3-1.7b-q8", n_ctx=4096)
tr = Tracer(LOG)
items = [it for it in T.load_eval() if it["id"] in {"f01", "f05", "f12", "u01", "u02", "n02", "p01", "p03"}]

for it in items:
    q = it["question"]
    with tr.span("j.answer", qid=it["id"], type=it["type"], question=text_attr(q)) as root:
        with tr.span("retrieve") as a:
            with tr.span("retrieve.bm25"):
                r1 = list(np.argsort(-rag.bm25.scores(q)))
            with tr.span("retrieve.embed"):
                r2 = list(np.argsort(-(embed(rag.emb, [QUERY_INSTRUCT + q]) @ rag.V.T)[0]))
            cand = rrf([r1, r2])[:5]
            with tr.span("retrieve.rerank", n=len(cand)):
                sc = [rerank_score(rag.rr, q, rag.texts[i]) for i in cand]
            ids = [cand[j] for j in np.argsort(sc)[::-1]][:3]
            a["sources"] = [rag.chunks[i]["source"] for i in ids]
        ctx = rag.context(ids)
        with tr.span("llm.chat", model="qwen3-1.7b-q8", temperature=0) as a:
            r = llm.create_chat_completion(messages=[{"role": "system", "content": T.SYSTEM},
                                                     {"role": "user", "content": f"[자료]\n{ctx}\n\n[질문] {q} /no_think"}],
                                           temperature=0, max_tokens=200,
                                           response_format={"type": "json_object", "schema": T.SCHEMA})
            a["input_tokens"] = r["usage"]["prompt_tokens"]
            a["output_tokens"] = r["usage"]["completion_tokens"]
            out = json.loads(r["choices"][0]["message"]["content"])
            a["answer"] = text_attr(out["answer"])
            a["found"] = out["found"]
        cited = [rag.chunks[ids[n - 1]]["source"] for n in out.get("sources", []) if 1 <= n <= len(ids)]
        with tr.span("eval.grade") as a:
            g = T.grade(it, out, cited)
            a.update(g)
        root["ok"] = g["answer_ok"]
tr.f.close()

# ── 분석: 기록 파일만 읽어서 ─────────────────────────────
spans = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
print(f"[1] 기록 {len(spans)}구간 · 질문 {sum(s['name'] == 'j.answer' for s in spans)}개 → {LOG.relative_to(T.HERE.parent)}")
print("    예시 한 줄:", json.dumps(spans[0], ensure_ascii=False)[:150], "…")

by = defaultdict(list)
for s in spans:
    by[s["name"]].append(s["ms"])
total = sum(by["j.answer"])
print("\n[2] 단계별 시간 (질문 8개 합계)")
for name in ["retrieve.bm25", "retrieve.embed", "retrieve.rerank", "retrieve", "llm.chat", "eval.grade", "j.answer"]:
    ms = sum(by[name])
    print(f"    {name:<16} {ms / 1000:6.1f}초  ({ms / total:5.1%})  평균 {ms / len(by[name]) / 1000:.2f}초")
tok_in = sum(s["attrs"].get("input_tokens", 0) for s in spans)
tok_out = sum(s["attrs"].get("output_tokens", 0) for s in spans)
print(f"    모델 토큰: 입력 {tok_in} · 출력 {tok_out}")

print("\n[3] 틀린 답의 기록 열어 보기")
roots = {s["trace_id"]: s for s in spans if s["name"] == "j.answer"}
for tid, root in roots.items():
    if root["attrs"].get("ok"):
        continue
    kids = [s for s in spans if s["trace_id"] == tid and s["name"] in ("retrieve", "llm.chat", "eval.grade")]
    print(f"  trace {tid} · {root['attrs']['qid']} ({root['attrs']['type']}) · {root['ms'] / 1000:.1f}초")
    for k in kids:
        show = {x: k["attrs"][x] for x in ("sources", "found", "answer_ok", "cite_ok", "made_up", "input_tokens") if x in k["attrs"]}
        print(f"     └ {k['name']:<10} {k['ms'] / 1000:5.1f}초  {show}")
print(f"\n    맞음 {sum(r['attrs'].get('ok', False) for r in roots.values())}/{len(roots)}")
