"""02-4. 내 상황에 맞는 구축 패턴 고르기 — 표준 라이브러리만 사용

다섯 가지 구축 패턴(02-1)에 대해, 내 상황 질문 다섯 개의 답(0~2점)과
패턴별 적합도(0~2점)를 곱해 더한 '맞춤 점수'를 계산합니다.
점수와 가중치는 이 책이 정한 설명용 기준이며, 정답이 아니라 '대화의 출발점'입니다.
"""

# 질문: 각 답은 0(아니다) · 1(보통) · 2(매우 그렇다)
QUESTIONS = {
    "secret": "다루는 데이터가 민감한가 (밖으로 나가면 안 됨)",
    "team":   "여러 사람이 함께 쓰는가",
    "hard":   "어려운 추론·긴 글 작업이 많은가",
    "tools":  "메일·일정·파일 같은 도구를 써야 하는가",
    "mobile": "휴대폰·앱 안에서 바로 돌아가야 하는가",
}

# 패턴별 적합도: 그 질문에 '그렇다'일 때 이 패턴이 얼마나 잘 맞는가 (0~2)
PATTERNS = {
    "① 완전 로컬":     {"secret": 2, "team": 0, "hard": 0, "tools": 1, "mobile": 0},
    "② 사내 서버":     {"secret": 2, "team": 2, "hard": 1, "tools": 1, "mobile": 0},
    "③ 하이브리드":    {"secret": 1, "team": 1, "hard": 2, "tools": 1, "mobile": 0},
    "④ 에이전트형":    {"secret": 1, "team": 1, "hard": 1, "tools": 2, "mobile": 0},
    "⑤ 온디바이스":    {"secret": 2, "team": 0, "hard": 0, "tools": 0, "mobile": 2},
}

PERSONAS = {
    "하린 (회사 문서 비서)":   {"secret": 2, "team": 1, "hard": 1, "tools": 1, "mobile": 0},
    "1인 블로거":              {"secret": 0, "team": 0, "hard": 1, "tools": 2, "mobile": 0},
    "고객센터 팀 (20명)":      {"secret": 2, "team": 2, "hard": 1, "tools": 1, "mobile": 0},
    "메모 앱 개발자":          {"secret": 1, "team": 0, "hard": 0, "tools": 0, "mobile": 2},
}


def score(answers: dict, fit: dict) -> int:
    """맞춤 점수 = Σ (내 답 × 패턴 적합도)"""
    return sum(answers[q] * fit[q] for q in QUESTIONS)


def reason(answers: dict, fit: dict) -> str:
    """점수에 가장 크게 기여한 질문 두 개"""
    top = sorted(QUESTIONS, key=lambda q: answers[q] * fit[q], reverse=True)[:2]
    return ", ".join(f"{q}={answers[q]}×{fit[q]}" for q in top if answers[q] * fit[q] > 0)


print("질문 (답: 0 아니다 · 1 보통 · 2 매우 그렇다)")
for k, v in QUESTIONS.items():
    print(f"   {k:<6} {v}")

for name, ans in PERSONAS.items():
    print(f"\n■ {name}  답: " + " ".join(f"{k}={v}" for k, v in ans.items()))
    ranked = sorted(PATTERNS.items(), key=lambda kv: score(ans, kv[1]), reverse=True)
    for i, (p, fit) in enumerate(ranked, 1):
        mark = " ← 추천" if i == 1 else ""
        print(f"   {i}. {p:<8} {score(ans, fit):>2}점  ({reason(ans, fit)}){mark}")

# 하린의 계산 과정 (공식 카드 ③과 같은 숫자)
ans, fit = PERSONAS["하린 (회사 문서 비서)"], PATTERNS["② 사내 서버"]
terms = " + ".join(f"{ans[q]}×{fit[q]}" for q in QUESTIONS)
print(f"\n하린 × ② 사내 서버 = {terms} = {score(ans, fit)}")
