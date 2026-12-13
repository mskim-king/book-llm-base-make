"""16-5 가 15-5 의 점검을 불러 쓰도록 모아 둔 함수들 (15_review.py 와 같은 내용, 모델 없음)."""
import re

import j_blog as B

SOURCES = B.load_feed()
PAST = B.load_posts()
BAN = B.banned()
NUM = re.compile(r"(\d[\d,]*)\s*(원|%|월|일|시|kWh|km|편|개)?")


def check_banned(text):
    return [w for w, _ in BAN if w in text]


def check_copy_sentences(text, threshold=0.6):
    return B.copy_sentences(text, [(s["title"], s["text"]) for s in SOURCES] + [(p["title"], p["body"]) for p in PAST], threshold)


def number_units(text):
    return {(m.group(1).replace(",", ""), m.group(2) or "") for m in NUM.finditer(text)}


def check_numbers(text, facts):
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


def review(title, text, facts):
    """사람이 볼 곳 목록을 돌려줍니다. 비어 있으면 '걸린 것 없음'(안전하다는 뜻은 아닙니다)."""
    flags = []
    if b := check_banned(text):
        flags.append(f"금칙어 {b}")
    (r, src, sent), hit = check_copy_sentences(text)
    if hit:
        flags.append(f"문장 베낌 {r:.0%} 「{src[:10]}」 {sent[:24]}…")
    if n := check_numbers(text, facts):
        flags.append(f"근거 없는 숫자 {n}")
    flags += check_format(title, text)
    return flags
