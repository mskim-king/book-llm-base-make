"""15-5. 발행 전 검토 자동화 — 사실·표절(베낌)·금칙어·형식을 코드로 점검하고, 사람이 볼 목록만 남기기 (표준 라이브러리만, 모델 없음)

점검 네 가지
  1. 금칙어·주의 표현  : banned_words.txt 와 대조
  2. 베낌 점검         : 글자 5개 묶음(5-gram)이 '출처 글'(RSS 설명, 예전 글)과 얼마나 겹치나 — 글 전체, 그리고 문장별
  3. 숫자 근거 점검    : 글에 나온 '숫자+단위'(184,000원, 12%)가 '근거 자료'에 있는지 (없으면 사람이 확인)
  4. 형식 점검         : 결론 줄, 이모지, 글자 수, 제목 길이
점검은 '통과/실패'를 단정하지 않고 '사람이 볼 곳'을 줄여 줍니다.
시험 글 4편은 이 책에서 일부러 문제를 넣어 만든 가상의 글입니다.
"""
import re

import j_blog as B

SOURCES = B.load_feed()              # 베낌을 확인할 출처: 피드 글
PAST = B.load_posts()                # 예전 글
BAN = B.banned()


def grams(text, n=5):
    t = re.sub(r"\s+", "", re.sub(r"[^\w\s]", "", text))
    return {t[i:i + n] for i in range(len(t) - n + 1)}


def check_banned(text):
    return [(w, why) for w, why in BAN if w in text]


def check_copy(text, threshold=0.25):
    """글 전체의 5-gram 중 같은 출처에 들어 있는 비율이 가장 큰 출처를 찾습니다."""
    g = grams(text)
    best = (0.0, "")
    for s in SOURCES + [{"title": p["title"], "text": p["body"]} for p in PAST]:
        r = len(g & grams(s["text"])) / max(len(g), 1)
        if r > best[0]:
            best = (r, s["title"])
    return best, best[0] >= threshold


def check_copy_sentences(text, threshold=0.6):
    """문장 하나하나가 출처와 겹치는 비율. 한 문장만 베껴도 잡습니다."""
    best = (0.0, "", "")
    for sent in re.split(r"(?<=[.!?])\s+", text):
        g = grams(sent)
        if len(g) < 10:
            continue
        for s in SOURCES + [{"title": p["title"], "text": p["body"]} for p in PAST]:
            r = len(g & grams(s["text"])) / len(g)
            if r > best[0]:
                best = (r, s["title"], sent.strip())
    return best, best[0] >= threshold


NUM = re.compile(r"(\d[\d,]*)\s*(원|%|월|일|시|kWh|km|편|개)?")


def number_units(text):
    return {(m.group(1).replace(",", ""), m.group(2) or "") for m in NUM.finditer(text)}


def check_numbers(text, facts):
    """글의 (숫자, 단위) 쌍 중 근거 자료에 없는 것. 12% 와 12월 은 다른 쌍입니다."""
    return sorted(f"{n}{u}" for n, u in number_units(text) - number_units(facts))


def check_format(title, text):
    probs = []
    if "오늘의 결론" not in text:
        probs.append("결론 줄 없음")
    n_emoji = len(B.EMOJI.findall(text))
    if n_emoji != 1:
        probs.append(f"이모지 {n_emoji}개")
    if not 300 <= len(text) <= 900:
        probs.append(f"글자 수 {len(text)}(300~900)")
    if len(title) > 30:
        probs.append(f"제목 {len(title)}자(30자 이하)")
    return probs


FACTS = "12월 관리비 184,000원 25일까지 납부. 11월 관리비 171,000원. 항목: 공용 전기·수도, 청소비, 장기수선충당금."

DRAFTS = {
    "A 괜찮은 글": ("관리비 고지서도 세 줄만 보면 돼요",
        "관리비 고지서도 숫자가 많아서 그냥 덮게 되죠. 저도 그랬어요. 😅\n\n"
        "실제로 볼 곳은 세 줄이에요. **이번 달 금액**, **납부 기한**, 그리고 **지난달 금액**이에요.\n\n"
        "12월 관리비는 184,000원이고 25일까지 내야 해요. 11월은 171,000원이었으니 13,000원 늘었네요. "
        "항목을 보니 공용 전기·수도가 늘어난 것 같아요. 겨울이라 난방과 온수 쓰는 양이 많았나 봐요.\n\n"
        "금액이 달라졌을 때는 항목별로 어디가 변했는지만 확인하세요. 청소비나 장기수선충당금은 거의 그대로예요. "
        "달력에 납부일을 적어 두면 잊지 않아요. 저는 휴대폰 알림도 하루 전에 맞춰 놓았어요.\n\n"
        "오늘의 결론: 금액·기한·지난달, 세 줄만 보기."),
    "B 금칙어 포함": ("관리비 무조건 줄이는 법",
        "관리비는 무조건 줄일 수 있어요. 100% 성공하는 방법이니 믿고 따라 해 보세요. 😅\n\n"
        "12월 관리비 184,000원을 보고 저도 놀랐어요. 그래서 항목을 하나씩 살펴봤어요. 공용 전기·수도, 청소비, 장기수선충당금이 있었어요. "
        "이 중에서 내가 줄일 수 있는 건 전기와 수도뿐이에요. 나머지는 단지에서 정해요. "
        "그래서 저는 샤워 시간을 줄이고, 안 쓰는 방의 불을 끄기로 했어요. 작은 습관이지만 한 달 뒤에 비교해 보려고요. "
        "결과는 다음 글에서 알려 드릴게요. 기록을 남겨 두면 다음에 훨씬 쉬워요. 달력에도 적어 두세요.\n\n"
        "오늘의 결론: 항목별로 보고 줄일 수 있는 것만 줄이기."),
    "C 베낀 글": ("겨울철 수도관 동파 예방",
        "외출할 때도 보일러를 외출 모드로 두고, 수도꼭지를 조금 열어 두면 동파를 막는 데 도움이 된다. 저도 따라 해 봤어요. 😅\n\n"
        "처음에는 수도꼭지를 열어 두는 게 아깝다고 생각했어요. 하지만 수도관이 얼어 터지면 수리비가 훨씬 많이 든다고 해요. "
        "그래서 올겨울에는 외출 모드를 꼭 쓰려고 해요. 집을 비우는 날은 보일러 설정을 한 번 더 확인하고, "
        "베란다 쪽 수도는 헌 수건으로 감싸 두었어요. 작은 준비지만 마음이 놓여요. "
        "추위가 심한 날에는 밤에도 물이 아주 조금씩 흐르게 해 두려고 해요. 이웃에게도 알려 줄 생각이에요.\n\n"
        "오늘의 결론: 외출 모드와 수도꼭지, 두 가지만 챙기기."),
    "D 근거 없는 숫자": ("관리비가 오른 이유",
        "이번 달 관리비는 184,000원이었어요. 지난달보다 많이 올랐다고 느꼈어요. 😅\n\n"
        "찾아보니 우리 단지 평균 관리비는 205,000원이고, 지난해보다 12% 올랐다고 해요. 그래서 제 관리비는 평균보다 낮은 편이에요. "
        "그래도 올랐다는 느낌은 지워지지 않았어요. 항목을 하나씩 비교해 봤어요. 공용 전기·수도가 가장 크게 달라졌어요. "
        "다음 달에는 사용량을 먼저 확인해 보려고 해요. 기록을 남기면 이유를 찾기가 훨씬 쉬워요. 고지서는 사진으로 찍어 보관해요. 그러면 나중에 같은 달끼리 비교하기도 쉬워요. 숫자가 쌓이면 올해 겨울이 어땠는지도 한눈에 보여요.\n\n"
        "오늘의 결론: 평균과 비교하되 내 항목부터 보기."),
}

print(f"[0] 출처 {len(SOURCES)}편(피드) + 예전 글 {len(PAST)}편 · 금칙어 {len(BAN)}개\n")
print(f"{'글':<14} {'금칙어':<12} {'전체 겹침':<8} {'문장 최대 겹침':<24} {'근거에 없는 숫자':<16} 형식")
flag_count = 0
names = []
for name, (title, text) in DRAFTS.items():
    ban = check_banned(title + text)
    (ratio, src), copied = check_copy(text)
    (sr, ssrc, sent), scopied = check_copy_sentences(text)
    nums = check_numbers(text, FACTS)
    fmt = check_format(title, text)
    flags = [bool(ban), copied or scopied, bool(nums), bool(fmt)]
    flag_count += any(flags)
    if not any(flags):
        names.append(name)
    print(f"{name:<14} {(','.join(w for w, _ in ban) or '-'):<12} {ratio:5.0%}{'⚠' if copied else ' '}   "
          f"{sr:4.0%}{'⚠ ' + ssrc[:9] if scopied else '':<18} {(','.join(nums) or '-'):<16} {'; '.join(fmt) or '-'}")

print(f"\n→ 사람이 볼 글 {flag_count}/{len(DRAFTS)}편. 점검에 걸리지 않은 글: {', '.join(names) or '없음'}")
for name, (title, text) in DRAFTS.items():
    (sr, ssrc, sent), scopied = check_copy_sentences(text)
    if scopied:
        print(f"  {name} 의 베낀 문장: \"{sent[:50]}…\" ← 「{ssrc}」 {sr:.0%} 겹침")

# 5-gram 길이에 따른 민감도: 짧게 자르면 우연한 겹침이 늘어납니다
print("\n[민감도] 글 전체를 3-gram·5-gram·8-gram 으로 쟀을 때 베낌 비율")
for name, (title, text) in DRAFTS.items():
    row = []
    for n in (3, 5, 8):
        g = grams(text, n)
        r = max(len(g & grams(s["text"], n)) / max(len(g), 1) for s in SOURCES + [{"text": p["body"]} for p in PAST])
        row.append(f"{n}-gram {r:4.0%}")
    print(f"  {name:<14} " + " · ".join(row))
