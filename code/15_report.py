"""15-7. 성과 보고와 다음 글 추천 — 가상의 조회 기록으로 주간 보고를 만들고, 다음 글 후보에 점수를 매기기
(표준 라이브러리만, 모델 없음 → CI 에서도 실행)

※ 조회 기록은 이 책이 만든 '가상의 데이터'입니다(code 안에서 난수 씨앗 7 로 생성). 실제 블로그의 성과가 아니며,
  이 페이지의 목적은 결과가 아니라 '어떻게 공정하게 비교하고, 어디까지 믿을지'입니다.
비교를 공정하게 만드는 세 가지: ① 올린 지 며칠 된 글인가(같은 기간으로 맞춤) ② 표본이 몇 편인가 ③ 한 번의 큰 값(튀는 날)
"""
import csv
import math
import random
from collections import defaultdict
from datetime import date, timedelta

import j_blog as B

TODAY = date(2026, 12, 11)
posts = B.load_posts()
rng = random.Random(7)

# ── 1. 가상의 일별 조회 기록 만들기 ───────────────────────────────
BASE = {"전기 요금 고지서, 세 줄만 보면 돼요": 38, "영수증 사진 한 장으로 가계부 끝내기": 52, "엔진오일, 날짜 말고 주행거리로 기억하기": 21,
        "구독 서비스 정리, 한 달에 한 번 15분": 47, "보일러 점검 전에 해 두면 좋은 세 가지": 29}
rows = []
for p in posts:
    d0 = date.fromisoformat(p["date"])
    lam = BASE[p["title"]]
    for k in range((TODAY - d0).days + 1):
        n = lam * math.exp(-k / 9) + 3                         # 시간이 지나면 줄어드는 조회
        views = max(0, round(rng.gauss(n, math.sqrt(n))))
        if p["title"].startswith("영수증") and k == 12:        # 다른 곳에 소개돼 하루만 튄 날
            views += 400
        search = round(views * rng.uniform(0.45, 0.7))
        rows.append({"date": (d0 + timedelta(k)).isoformat(), "post": p["title"], "views": views, "from_search": search,
                     "avg_sec": round(rng.gauss(95 if p["title"].startswith("전기") else 70, 8))})
out = B.OUT / "stats.csv"
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print(f"[1] 가상의 조회 기록 {len(rows)}줄 → {out.relative_to(B.HERE.parent)} ({rows[0]['date']} ~ {rows[-1]['date']})")

# ── 2. 글별 성과: 전체 조회 vs 같은 기간(처음 7일) 비교 ─────────────
by = defaultdict(list)
for r in rows:
    by[r["post"]].append(r)
print("\n[2] 글별 성과")
print(f"  {'글':<22}{'올린 지':>6}{'전체 조회':>9}{'처음 7일':>8}{'7일 중앙값':>9}{'검색 비율':>8}{'평균 읽은 시간':>11}")
stat = {}
for p in posts:
    rs = by[p["title"]]
    tot = sum(r["views"] for r in rs)
    first7 = [r["views"] for r in rs[:7]]
    stat[p["title"]] = {"days": len(rs), "total": tot, "first7": sum(first7), "med7": sorted(first7)[3]}
    print(f"  {p['title'][:20]:<22}{len(rs):>5}일{tot:>9}{sum(first7):>8}{sorted(first7)[3]:>9}"
          f"{sum(r['from_search'] for r in rs) / tot:>8.0%}{sum(r['avg_sec'] for r in rs) / len(rs):>10.0f}초")
rank_total = sorted(stat, key=lambda t: -stat[t]["total"])
rank_first7 = sorted(stat, key=lambda t: -stat[t]["first7"])
print(f"  순위(전체 조회): {[t[:6] for t in rank_total]}")
print(f"  순위(처음 7일) : {[t[:6] for t in rank_first7]}")

# ── 3. 튀는 날 하나가 순위를 바꾸는가 ─────────────────────────────
spike = max(rows, key=lambda r: r["views"])
print(f"\n[3] 가장 튄 날: {spike['date']} 「{spike['post'][:10]}」 {spike['views']}회 (그 글의 하루 평균 {sum(r['views'] for r in by[spike['post']]) / len(by[spike['post']]):.0f}회)")
tot_wo = {t: sum(r["views"] for r in by[t]) - (spike["views"] if t == spike["post"] else 0) for t in stat}
print(f"    그 하루를 빼면 전체 조회 순위: {[t[:6] for t in sorted(tot_wo, key=lambda t: -tot_wo[t])]} (순위는 그대로)")
print(f"    하지만 그 글 전체 조회 {stat[spike['post']]['total']}회 중 {spike['views'] / stat[spike['post']]['total']:.0%}가 하루에서 나왔고, "
      f"하루를 빼면 {tot_wo[spike['post']]}회입니다. '처음 7일' 비교에는 그 날이 들어가지 않았습니다.")

# ── 4. 태그별 점수와 다음 글 추천 ─────────────────────────────────
tag_views = defaultdict(list)
for p in posts:
    for t in p["tags"]:
        tag_views[t].append(stat[p["title"]]["med7"])
print("\n[4] 태그별 '처음 7일 중앙값'의 평균 (표본 = 그 태그를 단 글 수)")
tag_score = {}
for t, v in sorted(tag_views.items(), key=lambda kv: -sum(kv[1]) / len(kv[1])):
    tag_score[t] = sum(v) / len(v)
    print(f"  #{t:<6} {tag_score[t]:5.1f}  (글 {len(v)}편){'  ← 표본 1편: 순위를 믿지 않음' if len(v) == 1 else ''}")

ideas = B.load_ideas()
TAGMAP = {"공과금": ["관리비", "고지서", "전기"], "가계부": ["카드", "결제", "영수증", "주문", "환불"], "자동차": ["자동차", "보험"],
          "난방": ["난방", "보일러"], "구독": ["구독"], "겨울": ["겨울", "난방"], "살림": ["관리비", "난방", "카드"]}
print("\n[5] 글감 메모의 추천 점수 = 관련 태그 중 표본 2편 이상인 태그의 평균 점수 (표본 1편 태그는 제외)")
rec = []
for it in ideas:
    ts = [t for t, ks in TAGMAP.items() if any(k in it["title"] for k in ks) and len(tag_views.get(t, [])) >= 2]
    sc = sum(tag_score[t] for t in ts) / len(ts) if ts else None   # 근거가 없으면 0점이 아니라 '판단 불가'
    rec.append((sc, it["title"], ts))
for sc, title, ts in sorted(rec, key=lambda r: (r[0] is None, -(r[0] or 0))):
    print(f"  {'판단 불가' if sc is None else f'{sc:5.1f}':>6}  {title[:30]:<30} 근거 태그 {ts if ts else '없음(표본 부족)'}")

# ── 5. 주간 보고 한 장 ─────────────────────────────────────────
week = [r for r in rows if r["date"] > (TODAY - timedelta(7)).isoformat()]
prev = [r for r in rows if (TODAY - timedelta(14)).isoformat() < r["date"] <= (TODAY - timedelta(7)).isoformat()]
w, pv = sum(r["views"] for r in week), sum(r["views"] for r in prev)
sd = math.sqrt(w + pv)   # 두 주의 조회를 각각 포아송으로 볼 때 차이의 표준편차
print(f"\n[6] 주간 보고 (12/5~12/11): 조회 {w}회, 지난주 {pv}회 ({(w - pv) / pv:+.0%}) · 차이 {w - pv:+d}회, "
      f"우연한 흔들림 2σ ≈ ±{2 * sd:.0f}회 → {'우연의 범위를 넘음' if abs(w - pv) > 2 * sd else '우연의 범위 안'}")
print("    ※ 새 글의 조회는 시간이 지나며 줄어들므로 '지난주보다 감소'는 글이 늙은 탓일 수 있습니다. 같은 나이의 글끼리 비교하세요.")
