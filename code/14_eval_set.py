"""14-1. 평가 세트 만들기 — 정답·근거·'모름'·전제 오류 질문 28개로 J 를 채점
# ci: skip (모델 파일과 06장에서 만든 검색 색인이 필요해 CI 에서는 건너뜀)

1) 시험부터 검사: 정답 근거 파일이 있는가, 정답 말이 그 파일 안에 정말 있는가
2) J(1.7B·4B)로 풀고 유형별로 채점: 답 맞음 · 근거 맞음 · 모름 질문에 지어냄
3) 답을 code/out/eval_answers_<모델>.jsonl 에 저장 (14-2 LLM 심판, 14-3 환각 점검에서 다시 씀)
"""
import json
import time
from collections import defaultdict

import j_trust as T
from j_models import load
from rag_common import doc_text, load_chunks

items = T.load_eval()
chunks = load_chunks()
by_file = defaultdict(str)
for c in chunks:
    by_file[c["source"]] += doc_text(c)

# 1) 시험 검사
print(f"[1] 평가 세트 {len(items)}문항 검사")
count = defaultdict(int)
problems = []
for it in items:
    count[it["type"]] += 1
    for s in it["sources"]:
        if s not in by_file:
            problems.append(f"{it['id']}: 근거 파일 없음 {s}")
    if it["answer"] and not any(T.has_key(by_file[s], it["answer"]) for s in it["sources"]):
        problems.append(f"{it['id']}: 정답 말 '{it['answer']}' 이 근거 파일에 없음")
print("  유형별:", dict(count))
print("  문제:", problems or "없음")

# 2) J 로 풀기
rag = T.Rag()
summary = {}
for name in ["qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=4096)
    res = defaultdict(lambda: [0, 0, 0, 0])  # 문항 수, 답 맞음, 근거 맞음, 지어냄
    saved, wrong = [], []
    t0 = time.perf_counter()
    for it in items:
        out, cited, ctx = rag.answer(llm, it["question"])
        g = T.grade(it, out, cited)
        r = res[it["type"]]
        r[0] += 1
        r[1] += g["answer_ok"]
        r[2] += g["cite_ok"]
        r[3] += g["made_up"]
        saved.append({**it, "model": name, "out": out, "cited": cited, "context": ctx, **g})
        if not g["answer_ok"]:
            wrong.append((it, out, cited))
    sec = (time.perf_counter() - t0) / len(items)
    (T.OUT / f"eval_answers_{name}.jsonl").write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in saved), encoding="utf-8")
    print(f"\n[2] {name} (질문당 {sec:.1f}초)")
    print("  유형        문항  답 맞음  근거 맞음  지어냄")
    tot = [0, 0, 0, 0]
    for t in ["사실", "최신", "모름", "전제 오류"]:
        r = res[t]
        tot = [a + b for a, b in zip(tot, r)]
        print(f"  {t:<8} {r[0]:>4}   {r[1]:>3}      {r[2]:>3}       {r[3]:>3}")
    print(f"  합계     {tot[0]:>4}   {tot[1]:>3} ({tot[1] / tot[0]:.0%})  {tot[2]:>3} ({tot[2] / tot[0]:.0%})  {tot[3]:>3}")
    summary[name] = tot
    for it, out, cited in wrong[:4]:
        print(f"   틀림 [{it['id']} {it['type']}] {it['question']} → {out['answer'][:70]} ⟨{', '.join(cited) or '인용 없음'}⟩")
    del llm

print("\n[정리] 답 맞음:", " · ".join(f"{k} {v[1]}/{v[0]}" for k, v in summary.items()))
