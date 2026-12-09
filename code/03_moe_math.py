"""03-4. MoE(전문가 혼합) 계산 — 전체 매개변수와 '활성' 매개변수의 차이, 그리고 장난감 라우터. 표준 라이브러리만 사용.

숫자는 각 모델 카드(Hugging Face)에 적힌 값입니다(2026-12-09 확인).
"""
import math
import random

OVERHEAD = 1.2  # 01-4 와 같은 여유분 가정


def need_gb(billion: float, bits: int = 4) -> float:
    return billion * bits / 8 * OVERHEAD


# 이름: (전체 매개변수 B, 토큰마다 쓰는 활성 매개변수 B, 종류)
MODELS = {
    "Qwen3-4B":       (4.0, 4.0, "일반(dense)"),
    "Qwen3-32B":      (32.8, 32.8, "일반(dense)"),
    "Qwen3-30B-A3B":  (30.5, 3.3, "MoE 128전문가 중 8개"),
    "gpt-oss-20b":    (21.0, 3.6, "MoE 32전문가 중 4개"),
}

print("① 메모리는 '전체', 계산량은 '활성' 매개변수를 따릅니다 (4비트 기준)")
print(f"{'모델':<15}{'종류':<22}{'전체(B)':>8}{'활성(B)':>8}{'메모리(GB)':>11}{'토큰당 계산(상대)':>16}")
base = MODELS["Qwen3-4B"][1]
for name, (total, active, kind) in MODELS.items():
    print(f"{name:<15}{kind:<22}{total:>8.1f}{active:>8.1f}{need_gb(total):>11.1f}{active / base:>16.2f}")

print("\n② 장난감 라우터: 전문가 8명 중 점수가 높은 2명만 일합니다 (top-2)")
random.seed(42)
EXPERTS = 8
for token in ["회의", "는", "목요일", "10", "시", "로", "옮겨", "졌다"]:
    scores = [random.gauss(0, 1) for _ in range(EXPERTS)]          # 실제 모델에서는 학습된 라우터가 계산
    exp = [math.exp(s) for s in scores]
    probs = [e / sum(exp) for e in exp]                              # softmax
    top = sorted(range(EXPERTS), key=lambda i: probs[i], reverse=True)[:2]
    w = [probs[i] / (probs[top[0]] + probs[top[1]]) for i in top]   # 고른 두 명의 가중치 다시 맞추기
    bar = "".join("■" if i in top else "·" for i in range(EXPERTS))
    print(f"   {token:<4} {bar}  전문가 {top[0]}({w[0]:.2f}) + 전문가 {top[1]}({w[1]:.2f})")
print(f"\n토큰마다 일하는 전문가 비율: 2/{EXPERTS} = {2 / EXPERTS:.0%}  (나머지는 메모리에 올라가 있지만 쉼)")
