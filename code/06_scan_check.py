"""06-2. 글자가 없는 PDF 골라내기 — PDF 마다 '꺼낸 글자 수'와 '그림 수'를 세어, 텍스트로 읽을 수 있는지 OCR·문서 VLM 이 필요한지 나눕니다.
필요: pip install pypdf pillow   결과: 판정표, 그리고 스캔본 첫 그림을 code/out/scan_page1.png 로 저장
"""
from pathlib import Path

from pypdf import PdfReader

DOCS = Path(__file__).resolve().parent / "sample_docs"
OUT = DOCS.parent / "out"
OUT.mkdir(exist_ok=True)

print(f"{'파일':<30}{'쪽':>3}{'글자':>6}{'그림':>5}  판정")
for p in sorted(DOCS.glob("*.pdf")):
    pages = PdfReader(p).pages
    n_chars = sum(len(pg.extract_text().strip()) for pg in pages)
    n_imgs = sum(len(pg.images) for pg in pages)
    chars_per_page = n_chars / len(pages)
    if chars_per_page >= 50:
        verdict = "글자 PDF → 그대로 텍스트 추출"
    elif n_imgs:
        verdict = "스캔본(그림만) → OCR 또는 문서 VLM 필요"
    else:
        verdict = "글자도 그림도 거의 없음 → 파일 확인"
    print(f"{p.name:<30}{len(pages):>3}{n_chars:>6}{n_imgs:>5}  {verdict}")
    if n_imgs and chars_per_page < 50:
        img = pages[0].images[0]           # 그림을 꺼내 보면 사람 눈에는 글자가 다 보입니다
        img.image.save(OUT / "scan_page1.png")
        print(f"   └ 첫 그림 저장: out/scan_page1.png ({img.image.size[0]}×{img.image.size[1]} 픽셀)")
