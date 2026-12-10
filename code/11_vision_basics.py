"""11-1. 멀티모달 모델: 사진·화면·문서를 보는 비서 — 그림 크기와 토큰·시간, 2B와 4B의 '읽기'와 '이해'를 비교합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python pillow
모델: python code/j_models.py qwen3vl-2b-q4 qwen3vl-2b-mmproj qwen3vl-4b-q4 qwen3vl-4b-mmproj  (약 4.1GB)
"""
import re

from PIL import Image

from j_vision import IMAGES, ask, load_vlm

CARD_TEXT = ["(주)케이엑스랩", "박지훈", "선임 연구원", "배터리팀", "010-2345-6789", "02-555-0142",
             "jihoon.park@kxlab.example", "서울특별시 서초구 반포대로 00, 7층"]


def tokens_for(path, max_side=None):
    """Qwen3-VL 그림 해석기가 쓰는 토큰 수 어림: 가로·세로를 32픽셀 배수로 맞춘 뒤 32×32 칸 하나가 토큰 하나
    (실행 로그: 900×520 → nx=896, ny=512 → 토큰 448개 로 확인)"""
    w, h = Image.open(path).size
    if max_side and max(w, h) > max_side:
        r = max_side / max(w, h)
        w, h = round(w * r), round(h * r)
    return max(1, round(w / 32)) * max(1, round(h / 32))


def hit(text, keys):
    t = re.sub(r"\s", "", text)
    return sum(re.sub(r"\s", "", k) in t for k in keys)


QUESTIONS = [  # (그림, 질문, 맞는 답에 들어 있어야 할 말, 들어 있으면 틀린 말)
    ("whiteboard_kx200.png", "KX-200 출시일은 언제로 정해졌어? 날짜만 짧게 답해.", ["2/24|2월24일|2월 24일"], ["3/10", "3월10일", "3월 10일"]),
    ("whiteboard_kx200.png", "할 일은 누가 무엇을 맡았어?", ["서연", "지훈"], []),
    ("card_jihoon.png", "이 명함에 팩스 번호가 있어? 없으면 '없음'이라고 답해.", ["없"], ["F.", "팩스:"]),
    ("receipt_cafe_photo.png", "이 영수증에서 아메리카노는 몇 잔이고, 합계는 얼마야?", ["2", "15,800|15800"], []),
]

for name in ["qwen3vl-2b", "qwen3vl-4b"]:
    llm = load_vlm(name)
    ask(llm, IMAGES / "card_jihoon.png", "안녕", max_tokens=1, max_side=128)  # 준비
    print(f"\n===== {name} =====")
    print("[1] 그림 크기를 줄이면: 명함(900×520)의 글자 8줄을 옮겨 적기")
    print("긴 변   그림 토큰(어림)   걸린 시간   맞게 옮긴 줄")
    for side in [256, 512, 900]:
        text, t = ask(llm, IMAGES / "card_jihoon.png", "이 그림의 글자를 그대로 모두 옮겨 적어 줘.", max_side=side)
        print(f"{side:>5}   {tokens_for(IMAGES / 'card_jihoon.png', side):>6}          {t:6.1f}초    {hit(text, CARD_TEXT)}/{len(CARD_TEXT)}")
        if side == 256:
            print("        256 에서 읽은 글:", text.replace("\n", " / ")[:120])

    print("\n[2] 읽기를 넘어 이해하기")
    for img, q, good, bad in QUESTIONS:
        a, t = ask(llm, IMAGES / img, q, max_tokens=150)
        ok = all(any(g in re.sub(r"\s", "", a) or g in a for g in alt.split("|")) for alt in good)
        wrong = any(b in a for b in bad)
        mark = "○" if ok and not wrong else "✗"
        print(f"  {mark} [{img}] {q}\n      → {a.replace(chr(10), ' ')[:160]}  ({t:.1f}초)")
    del llm
