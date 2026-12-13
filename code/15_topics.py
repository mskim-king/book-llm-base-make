"""15-2. 글감 찾기 — RSS 피드·내 메모에서 후보를 모으고, '내 주제인가·이미 쓴 글인가·최근인가'로 점수를 매긴 뒤
J 에게 이번 주 글 기획 3개를 근거와 함께 받습니다.
# ci: skip (임베딩 모델과 Qwen3 4B 가 필요해 CI 에서는 건너뜀)

점수 = 0.5 × 관련도(내 키워드와 겹침) + 0.3 × 새로움(예전 글과 의미가 덜 겹침) + 0.2 × 최근성
"""
import json
import time
from datetime import date

import numpy as np

import j_blog as B
from j_models import load
from rag_common import embed, embedder

TODAY = date(2026, 12, 11)

posts, feed, ideas, kws = B.load_posts(), B.load_feed(), B.load_ideas(), B.keywords()
cands = feed + ideas
print(f"[1] 후보 {len(cands)}개 (피드 {len(feed)} · 메모 {len(ideas)}) · 예전 글 {len(posts)}편 · 키워드 {len(kws)}개")

# 관련도: 내 키워드가 제목·설명에 몇 개 나오나 (2개 이상이면 1.0)
def relevance(c):
    hits = [k for k in kws if k in c["title"] + c["text"]]
    return min(len(hits) / 2, 1.0), hits

# 새로움: 예전 글과의 코사인 유사도가 높을수록 '이미 쓴 글'
emb = embedder()
t0 = time.perf_counter()
P = embed(emb, [p["title"] + "\n" + p["body"] for p in posts])
C = embed(emb, [c["title"] + "\n" + c["text"] for c in cands])
sim = C @ P.T
print(f"    임베딩 {len(posts) + len(cands)}개 {time.perf_counter() - t0:.1f}초")

# 최근성: 피드는 날짜로(7일 지나면 0), 메모는 내가 적은 것이니 1.0
def recency(c):
    if not c["date"]:
        return 1.0
    return max(0.0, 1 - (TODAY - date.fromisoformat(c["date"])).days / 7)

rows = []
for i, c in enumerate(cands):
    rel, hits = relevance(c)
    j = int(np.argmax(sim[i]))
    nov = float(1 - sim[i, j])
    rec = recency(c)
    score = 0.5 * rel + 0.3 * min(nov / 0.5, 1.0) + 0.2 * rec   # 새로움은 0.5 이상이면 만점
    rows.append({**c, "score": round(score, 3), "rel": rel, "hits": hits, "nov": round(nov, 3),
                 "near": posts[j]["title"], "rec": round(rec, 2)})
rows.sort(key=lambda r: -r["score"])

print("\n[2] 점수표 (높은 순)")
print("  점수  관련 새로움 최근  종류  제목  → 가장 비슷한 예전 글")
for r in rows:
    print(f"  {r['score']:.2f}  {r['rel']:.1f}  {r['nov']:.2f}  {r['rec']:.1f}  {r['kind']}  {r['title'][:24]}"
          f"  → {r['near'][:18]}")

# 이미 쓴 글과 너무 비슷한 후보는 빼고(새로움 < 0.15), 주제 밖(관련도 0)도 뺍니다
top = [r for r in rows if r["rel"] > 0 and r["nov"] >= 0.15][:5]
dropped = [r for r in rows if r not in top and (r["rel"] == 0 or r["nov"] < 0.15)]
def why(r):
    return "·".join(w for w, bad in [("주제 밖", r["rel"] == 0), ("이미 쓴 글과 비슷", r["nov"] < 0.15)] if bad)


print("\n    뺀 후보:", ", ".join(f"{r['title'][:16]}({why(r)})" for r in dropped))

# J 에게 기획 3개 받기 — 근거 번호는 후보 목록 번호로만
SYSTEM = ("너는 하린의 블로그 기획을 돕는 비서 J다. 하린의 블로그는 1인 가구 살림 기록이고, 해요체로 짧게 쓴다. "
          "[후보]에 있는 내용만 근거로 이번 주 글 기획 3개를 만든다. 각 기획에는 사용한 후보 번호(sources)를 적는다. "
          "후보에 없는 사실(숫자·날짜)은 지어내지 않는다.")
SCHEMA = {"type": "object", "properties": {"plans": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
    "type": "object", "properties": {"title": {"type": "string"}, "angle": {"type": "string"},
                                     "sources": {"type": "array", "items": {"type": "integer"}}},
    "required": ["title", "angle", "sources"]}}}, "required": ["plans"]}
listing = "\n".join(f"[{n}] ({r['kind']}) {r['title']} — {r['text']}" for n, r in enumerate(top, 1))
past = "\n".join(f"- {p['title']}" for p in posts)
llm = load("qwen3-4b-q4", n_ctx=4096)
t0 = time.perf_counter()
out, usage = B.chat(llm, SYSTEM, f"[예전에 쓴 글]\n{past}\n\n[후보]\n{listing}\n\n이번 주 글 기획 3개를 만들어 줘.", SCHEMA)
print(f"\n[3] J(4B)의 이번 주 기획 ({time.perf_counter() - t0:.1f}초, 출력 {usage['completion_tokens']}토큰)")
for n, p in enumerate(out["plans"], 1):
    ok = all(1 <= s <= len(top) for s in p["sources"])
    src = ", ".join(f"[{s}] {top[s - 1]['title'][:14]}" for s in p["sources"] if 1 <= s <= len(top))
    print(f"  {n}. {p['title']}\n     관점: {p['angle']}\n     근거: {src}{'' if ok else '  ⚠ 없는 번호'}")

(B.OUT / "topics.json").write_text(json.dumps({"candidates": top, "plans": out["plans"]}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
print(f"\n저장: {(B.OUT / 'topics.json').relative_to(B.HERE.parent)}")
