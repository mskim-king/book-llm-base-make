"""15-3. 내 문체로 쓰기 — 개요 → 초안 → 다듬기, 그리고 '내 글다움'을 숫자로 재기
# ci: skip (Qwen3 모델이 필요해 CI 에서는 건너뜀)

같은 주제("관리비 고지서도 세 줄만 보기")를 세 방식으로 쓰게 하고, 예전 글 5편의 문체 숫자와 비교합니다.
  A. 지시만 (문체 안내 없음)
  B. 문체 안내문 (해요체·짧게·결론 줄·이모지 1개)
  C. 안내문 + 예전 글 2편을 예시로 (few-shot)
  D. C 로 쓴 초안을 '다듬기' 단계에서 한 번 더 고치게 함(문체 점검에서 어긋난 점만 알려 줌)
모델: Qwen3 1.7B Q8 과 4B Q4. 온도 0.
"""
import time

import j_blog as B
from j_models import load

posts = B.load_posts()
TOPIC = "관리비 고지서도 전기 요금처럼 세 줄만 보면 돼요"
FACTS = ("12월 관리비는 184,000원이고 25일까지 납부해야 한다. 항목은 공용 전기·수도, 청소비, 장기수선충당금이다. "
         "11월 관리비는 171,000원이었다.")

# 내 글의 평균 문체 (5편)
mine = [B.style(p["body"]) for p in posts]
avg = {k: round(sum(m[k] for m in mine) / len(mine), 2) for k in ("평균 문장 길이", "해요체 비율", "합니다체 비율", "이모지 수")}
print(f"[0] 내 글 {len(posts)}편의 평균: {avg} · 결론 줄 {sum(m['결론 줄'] for m in mine)}/{len(mine)}편")

BASE = f"주제: {TOPIC}\n쓸 수 있는 사실(이 밖의 숫자는 쓰지 않는다): {FACTS}\n블로그 글 한 편을 써 줘. 제목은 쓰지 않고 본문만."
GUIDE = ("너는 하린의 블로그 글을 대신 쓰는 비서 J다. 하린의 문체: 해요체(~해요, ~예요), 문장은 짧게(평균 25자 안팎), "
         "독자에게 말을 거는 첫 문장, 굵은 글씨는 핵심 낱말에만, 이모지는 글 전체에 1개, "
         "마지막 줄은 '오늘의 결론: …' 한 줄. 합니다체(~합니다)는 쓰지 않는다.")
SHOTS = "\n\n".join(f"[예전 글 {n}]\n{p['body']}" for n, p in enumerate([posts[0], posts[3]], 1))


def score(text):
    s = B.style(text)
    return s


def show(label, text, sec):
    s = score(text)
    print(f"  {label:<14} 문장 {s['문장 수']:>2} · 평균 {s['평균 문장 길이']:>4}자 · 해요체 {s['해요체 비율']:.2f} · 합니다체 {s['합니다체 비율']:.2f}"
          f" · 이모지 {s['이모지 수']} · 결론줄 {'○' if s['결론 줄'] else '×'}  ({sec:.0f}초)")
    return s


def issues(s):
    out = []
    if s["합니다체 비율"] > 0.1:
        out.append("합니다체 문장이 섞여 있다")
    if s["해요체 비율"] < 0.6:
        out.append("해요체 문장이 부족하다")
    if s["평균 문장 길이"] > 32:
        out.append(f"문장이 길다(평균 {s['평균 문장 길이']}자, 25자 안팎으로)")
    if s["이모지 수"] != 1:
        out.append(f"이모지가 {s['이모지 수']}개다(1개로)")
    if not s["결론 줄"]:
        out.append("마지막 줄에 '오늘의 결론: …'이 없다")
    return out


results = {}
for name in ["qwen3-1.7b-q8", "qwen3-4b-q4"]:
    llm = load(name, n_ctx=4096)
    print(f"\n===== {name} =====")
    drafts = {}
    for label, system, user in [("A 지시만", "너는 블로그 글을 쓰는 비서다.", BASE),
                                ("B 문체 안내", GUIDE, BASE),
                                ("C 안내+예시", GUIDE, SHOTS + "\n\n" + BASE)]:
        t0 = time.perf_counter()
        text, _ = B.chat(llm, system, user, max_tokens=700)
        drafts[label] = text
        results[(name, label)] = show(label, text, time.perf_counter() - t0)
    # D 다듬기: C 초안에서 어긋난 점만 알려 주고 고치게 함
    c = drafts["C 안내+예시"]
    probs = issues(score(c))
    if probs:
        t0 = time.perf_counter()
        fixed, _ = B.chat(llm, GUIDE, f"[초안]\n{c}\n\n[고칠 점]\n- " + "\n- ".join(probs) +
                          "\n\n사실과 내용은 그대로 두고 고칠 점만 고쳐서 본문을 다시 써 줘.", max_tokens=700)
        results[(name, "D 다듬기")] = show("D 다듬기", fixed, time.perf_counter() - t0)
        drafts["D 다듬기"] = fixed
        print(f"  D 와 C 의 글이 글자까지 같은가: {fixed.strip() == c.strip()}")
        print("  (다듬기 요청:", "; ".join(probs), ")")
    else:
        print("  C 초안이 문체 점검을 모두 통과해 다듬기는 하지 않았습니다.")
    # 사실 점검: 초안 속 숫자가 준 사실에 있는가
    import re
    allowed = set(re.findall(r"\d[\d,]*", FACTS.replace(",", "")))
    for label, text in drafts.items():
        extra = sorted(set(re.findall(r"\d+", text.replace(",", ""))) - set(re.findall(r"\d+", FACTS.replace(",", ""))))
        print(f"  {label:<14} 준 사실에 없는 숫자: {extra if extra else '없음'}")
    past = [(p["title"], p["body"]) for p in posts]
    for label, text in drafts.items():
        (r, src, sent), hit = B.copy_sentences(text, past)
        print(f"  {label:<14} 예전 글과 가장 많이 겹친 문장 {r:4.0%}" + (f" ← 「{src[:12]}」: {sent[:36]}…" if hit else ""))
    (B.OUT / f"draft_{name}.md").write_text("\n\n=====\n\n".join(f"## {k}\n{v}" for k, v in drafts.items()), encoding="utf-8")
    if name == "qwen3-4b-q4":
        print("\n[4B C 초안 앞부분]\n" + drafts["C 안내+예시"][:260].replace("\n", " ⏎ "))
    del llm
