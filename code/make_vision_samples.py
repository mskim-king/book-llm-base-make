"""11장 예제용 가상 그림 만들기 — 영수증 2장(깨끗한 스캔·비뚤어진 사진), 명함 1장, 화이트보드 1장

결과: code/sample_docs/images/*.png 와 정답 code/sample_docs/images/answers.json
그림은 저장소에 함께 들어 있으므로 다시 만들 필요는 없습니다. (필요: pillow, Noto Sans CJK 글꼴)
가게·회사·사람·전화번호는 모두 지어낸 것입니다.
"""
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "sample_docs" / "images"
FONTS = HERE.parent / "tools" / "vendor" / "fonts"
NOTO = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
NOTO_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def noto(size, bold=False):
    path = NOTO_B if bold else NOTO
    for i in range(10):  # .ttc 안에서 한국어(KR) 글꼴 찾기
        f = ImageFont.truetype(path, size, index=i)
        if f.getname()[0].endswith("KR"):
            return f
    return ImageFont.truetype(path, size)


def receipt(shop, addr, when, items, pay, width=520):
    lines = [(shop, 34, True, "c"), (addr, 20, False, "c"), (f"일시 {when}", 22, False, "l"), ("-" * 38, 22, False, "l")]
    total = 0
    for name, qty, price in items:
        total += qty * price
        lines.append((f"{name}|{qty}|{qty * price:,}", 24, False, "row"))
    lines += [("-" * 38, 22, False, "l"), (f"합계|{total:,}원", 30, True, "sum"), (f"결제 {pay}", 22, False, "l"),
              ("감사합니다", 22, False, "c")]
    h = 60 + sum(int(s * 1.7) for _, s, _, _ in lines)
    img = Image.new("RGB", (width, h), (252, 251, 247))
    d = ImageDraw.Draw(img)
    y = 30
    for text, size, bold, align in lines:
        f = noto(size, bold)
        if align == "c":
            d.text((width / 2, y), text, font=f, fill=(20, 20, 20), anchor="ma")
        elif align == "row":
            n, q, p = text.split("|")
            d.text((30, y), n, font=f, fill=(20, 20, 20))
            d.text((330, y), q, font=f, fill=(20, 20, 20), anchor="ra")
            d.text((width - 30, y), p, font=f, fill=(20, 20, 20), anchor="ra")
        elif align == "sum":
            a, b = text.split("|")
            d.text((30, y), a, font=f, fill=(0, 0, 0))
            d.text((width - 30, y), b, font=f, fill=(0, 0, 0), anchor="ra")
        else:
            d.text((30, y), text, font=f, fill=(20, 20, 20))
        y += int(size * 1.7)
    return img, total


def as_photo(img, angle=6, seed=3):
    """사진처럼: 기울이고, 그림자·흐림·잡티를 더함"""
    rng = random.Random(seed)
    bg = Image.new("RGB", (img.width + 260, img.height + 220), (118, 104, 92))  # 나무 책상 느낌
    bg.paste(img, (130, 110))
    bg = bg.rotate(angle, resample=Image.BICUBIC, fillcolor=(118, 104, 92))
    shade = Image.new("L", bg.size, 0)
    sd = ImageDraw.Draw(shade)
    for i in range(bg.width):  # 왼쪽에서 오른쪽으로 어두워지는 빛
        sd.line([(i, 0), (i, bg.height)], fill=int(70 * i / bg.width))
    bg = Image.composite(Image.new("RGB", bg.size, (0, 0, 0)), bg, shade)
    bg = bg.filter(ImageFilter.GaussianBlur(1.2))
    px = bg.load()
    for _ in range(bg.width * bg.height // 60):
        x, y = rng.randrange(bg.width), rng.randrange(bg.height)
        v = rng.randint(-40, 40)
        r, g, b = px[x, y]
        px[x, y] = (max(0, min(255, r + v)), max(0, min(255, g + v)), max(0, min(255, b + v)))
    return bg


def card():
    img = Image.new("RGB", (900, 520), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 900, 18], fill=(30, 90, 170))
    d.text((60, 70), "(주)케이엑스랩", font=noto(30, True), fill=(30, 90, 170))
    d.text((60, 170), "박지훈", font=noto(56, True), fill=(10, 10, 10))
    d.text((260, 192), "선임 연구원 · 배터리팀", font=noto(28), fill=(60, 60, 60))
    rows = ["M. 010-2345-6789", "T. 02-555-0142", "E. jihoon.park@kxlab.example", "서울특별시 서초구 반포대로 00, 7층"]
    for i, r in enumerate(rows):
        d.text((60, 300 + i * 46), r, font=noto(27), fill=(40, 40, 40))
    return img


def handwriting(d, xy, text, size, fill):
    """한글은 개구체(Gaegu) 한글 글꼴, 숫자·영문은 라틴 글꼴로 한 글자씩"""
    ko = ImageFont.truetype(str(FONTS / "gaegu-korean-700-normal.woff2"), size)
    la = ImageFont.truetype(str(FONTS / "gaegu-latin-700-normal.woff2"), size)
    x, y = xy
    for ch in text:
        f = ko if "가" <= ch <= "힣" else la
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch)


def whiteboard():
    img = Image.new("RGB", (1100, 700), (246, 247, 244))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1099, 699], outline=(160, 160, 160), width=14)
    blue, red, black = (30, 70, 190), (200, 40, 40), (30, 30, 30)
    handwriting(d, (70, 50), "KX-200 주간회의 12/8", 64, black)
    handwriting(d, (90, 170), "출시일 2/24 로 당김", 52, blue)
    handwriting(d, (640, 170), "(3/10 X)", 52, red)
    handwriting(d, (90, 260), "배터리: 펌웨어로 +15%", 52, blue)
    handwriting(d, (90, 350), "다음 회의 12/15 10시 5층", 52, blue)
    handwriting(d, (70, 460), "할 일", 56, black)
    handwriting(d, (110, 540), "- 서연: 인증 일정표", 48, black)
    handwriting(d, (110, 610), "- 지훈: 개선안 초안", 48, black)
    d.line([(620, 205), (840, 205)], fill=red, width=4)  # '3/10' 위에 줄
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    answers = {}
    img, total = receipt("행복마트 반포점", "서울 서초구 (가상)", "2026-12-03 18:42",
                         [("우유 1L", 2, 2980), ("계란 10구", 1, 5900), ("식빵", 1, 3500), ("사과 1봉", 1, 8900)], "신용카드")
    img.save(OUT / "receipt_mart.png")
    answers["receipt_mart.png"] = {"kind": "영수증", "store": "행복마트 반포점", "date": "2026-12-03", "total": total,
                                   "items": ["우유", "계란", "식빵", "사과"], "business_no": None}
    img, total = receipt("숲속카페", "서울 강남구 (가상)", "2026-12-06 15:10",
                         [("아메리카노", 2, 4500), ("치즈케이크", 1, 6800)], "체크카드")
    as_photo(img).save(OUT / "receipt_cafe_photo.png")
    answers["receipt_cafe_photo.png"] = {"kind": "영수증", "store": "숲속카페", "date": "2026-12-06", "total": total,
                                         "items": ["아메리카노", "치즈케이크"], "business_no": None}
    card().save(OUT / "card_jihoon.png")
    answers["card_jihoon.png"] = {"kind": "명함", "name": "박지훈", "company": "케이엑스랩", "title": "선임 연구원",
                                  "mobile": "010-2345-6789", "email": "jihoon.park@kxlab.example"}
    whiteboard().save(OUT / "whiteboard_kx200.png")
    answers["whiteboard_kx200.png"] = {"kind": "화이트보드", "must": ["2/24", "15%", "12/15", "서연", "지훈"],
                                       "stale": "3/10"}
    (OUT / "answers.json").write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in sorted(OUT.glob("*.png")):
        im = Image.open(p)
        print(f"{p.name:<26} {im.width}×{im.height}  {p.stat().st_size // 1024}KB")
