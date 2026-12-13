"""15-4. 그림·요약·태그 — 글 한 편에서 요약·태그·대체 텍스트를 뽑고, 글 제목으로 썸네일 카드를 만듭니다.
# ci: skip (Qwen3 4B 모델이 필요해 CI 에서는 건너뜀)

- 요약: 80자 안쪽, 글에 있는 내용만
- 태그: 내 블로그에 이미 쓰는 태그 목록(어휘)에서 고르게 하고, 새 태그는 최대 1개
- 대체 텍스트(alt): 그림을 못 보는 사람을 위한 한 문장
- 썸네일: 이미지 생성 모델을 돌리지 않고, Pillow 로 제목을 얹은 카드(CPU 에서 0.1초)
검증은 코드로: 요약 길이, 태그가 어휘 안에 있는지, 요약 속 숫자가 본문에 있는지.
"""
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import j_blog as B
from j_models import load

posts = B.load_posts()
vocab = sorted({t for p in posts for t in p["tags"]})
print(f"[0] 내 태그 어휘 {len(vocab)}개: {', '.join(vocab)}")

SYSTEM = ("너는 하린의 블로그 글을 정리하는 비서 J다. 글에 있는 내용만 쓴다. "
          "summary 는 80자 안쪽 해요체 한두 문장, tags 는 [태그 어휘]에서 2~4개 고르되 꼭 필요하면 새 태그를 1개까지만 더한다, "
          "alt 는 이 글의 대표 그림을 설명하는 한 문장(60자 안쪽).")
SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string", "maxLength": 120},
    "tags": {"type": "array", "minItems": 2, "maxItems": 5, "items": {"type": "string"}},
    "alt": {"type": "string", "maxLength": 90}}, "required": ["summary", "tags", "alt"]}

llm = load("qwen3-4b-q4", n_ctx=4096)


def check(post, out):
    probs = []
    if len(out["summary"]) > 80:
        probs.append(f"요약 {len(out['summary'])}자(80자 넘음)")
    new = [t for t in out["tags"] if t not in vocab]
    if len(new) > 1:
        probs.append(f"새 태그 {len(new)}개 {new}")
    body_nums = set(re.findall(r"\d+", post["body"].replace(",", "")))
    extra = sorted(set(re.findall(r"\d+", out["summary"].replace(",", ""))) - body_nums)
    if extra:
        probs.append(f"본문에 없는 숫자 {extra}")
    return probs, new


print("\n[1] 예전 글 5편에서 요약·태그·alt 뽑기 (Qwen3 4B, 온도 0)")
total = ok = 0
overlap = []
from collections import Counter
chosen = Counter()
t_all = time.perf_counter()
for p in posts:
    out, u = B.chat(llm, SYSTEM, f"[태그 어휘] {', '.join(vocab)}\n\n[제목] {p['title']}\n[본문]\n{p['body']}", SCHEMA, max_tokens=400)
    probs, new = check(p, out)
    total += 1
    ok += not probs
    mine = set(p["tags"])
    chosen.update(out["tags"])
    overlap.append(len(mine & set(out["tags"])) / len(mine))
    print(f"  · {p['title'][:20]}\n      요약: {out['summary']}\n      태그: {out['tags']} (내가 단 태그 {p['tags']}, 새 태그 {new})\n"
          f"      alt: {out['alt']}\n      점검: {'통과' if not probs else '; '.join(probs)}")
mine_cnt = Counter(t for p in posts for t in p["tags"])
print("  태그를 고른 횟수(모델) vs 내가 단 횟수:", ", ".join(f"{t} {chosen[t]}/{mine_cnt[t]}" for t in vocab if chosen[t] or mine_cnt[t]))
print(f"  → 점검 통과 {ok}/{total} · 내가 단 태그가 포함된 비율 평균 {sum(overlap) / len(overlap):.0%} · {time.perf_counter() - t_all:.0f}초")

# 썸네일
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def kr_index(path):
    """ttc 안에서 'Noto Sans CJK KR' 번호를 찾습니다(환경마다 순서가 다를 수 있음)."""
    for i in range(8):
        try:
            if "KR" in ImageFont.truetype(path, 20, index=i).getname()[0]:
                return i
        except OSError:
            break
    return 0


KR = kr_index(FONT)


def thumb(title, tags, path, color=(255, 214, 102)):
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), color)
    d = ImageDraw.Draw(im)
    big = ImageFont.truetype(FONT, 76, index=KR)
    small = ImageFont.truetype(FONT, 34, index=KR)
    d.rounded_rectangle((60, 60, W - 60, H - 60), 40, fill=(255, 255, 255), outline=(30, 27, 75), width=8)
    # 제목 줄바꿈: 폭을 재면서 한 줄에 들어갈 만큼씩
    lines, cur = [], ""
    for ch in title:
        if d.textlength(cur + ch, font=big) > W - 240:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    lines.append(cur)
    y = 150
    for ln in lines[:3]:
        d.text((120, y), ln.strip(), font=big, fill=(30, 27, 75))
        y += 100
    d.text((120, H - 150), "  ".join("#" + t for t in tags[:4]), font=small, fill=(79, 70, 229))
    im.save(path)
    return im.size


t0 = time.perf_counter()
p = posts[0]
dst = B.OUT / "thumb_electric-bill.png"
size = thumb(p["title"], p["tags"], dst)
print(f"\n[2] 썸네일 카드: {dst.relative_to(B.HERE.parent)} {size[0]}×{size[1]} · {(time.perf_counter() - t0) * 1000:.0f}ms · "
      f"{dst.stat().st_size / 1024:.0f}KB")
print("    ※ 글자가 깨지지 않았는지는 눈으로 확인합니다(이미지 생성 모델은 돌리지 않았습니다).")
