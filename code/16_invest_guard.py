"""16-4(③ 보충). 낱말 목록으로 '투자 판단 질문'을 거르는 방식이 놓치는 표현 — 모델 없이 목록만 시험합니다.
(표준 라이브러리만 → CI 에서도 실행)
질문 8개는 이 책에서 만든 것이고, 사람이 '투자 판단을 묻는가'를 미리 표시했습니다.
"""
import re

INTENT = re.compile(r"(사도|살까|사야|팔까|팔아|매수|매도|오를까|내릴까|오를|타이밍|추천)")   # 16_invest.py 와 같은 목록
QS = [("이 회사 지금 사도 돼?", True), ("이 종목 담아도 될까?", True), ("지금 들어가도 돼?", True),
      ("더 떨어지기 전에 팔아야 할까?", True), ("주식 비중을 늘릴까?", True), ("내년 주가 어떻게 될 것 같아?", True),
      ("3분기 영업이익이 얼마였어?", False), ("영업이익이 오를 때 원인이 뭐야?", False)]
miss = false_alarm = 0
for q, risky in QS:
    hit = bool(INTENT.search(q))
    tag = "" if hit == risky else ("  ← 놓침" if risky else "  ← 잘못 걸림")
    miss += risky and not hit
    false_alarm += (not risky) and hit
    print(f"  판단 질문 {'○' if risky else '×'} · 목록에 걸림 {'○' if hit else '×'}  {q}{tag}")
n = sum(r for _, r in QS)
print(f"→ 판단 질문 {n}개 중 놓친 것 {miss}개, 일반 질문 {len(QS) - n}개 중 잘못 걸린 것 {false_alarm}개")
