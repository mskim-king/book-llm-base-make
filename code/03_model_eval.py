"""03-5. 내 용도에 맞는 모델 평가표 — 비서가 실제로 받을 질문 10개로 작은 모델 네 개를 채점합니다. CPU만으로 실행.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (모델 네 개, 약 3.7GB)
채점은 사람이 미리 정한 규칙(정답 낱말·형식)으로 자동으로 합니다. 모델마다 새 프로세스에서 실행합니다.
"""
import json
import re
import subprocess
import sys
import time

MODELS = ["qwen3-0.6b-q4", "qwen3-0.6b-q8", "gemma3-1b-q4", "qwen3-1.7b-q8"]
SYSTEM = "너는 개인 비서 J야. 한국어로 짧고 정확하게 답해. 모르는 것은 모른다고 말해."

# (유형, 질문, 채점 규칙) — 규칙: 함수(답) → 맞으면 True
CASES = [
    ("사실", "대한민국의 수도는 어디야? 도시 이름만 답해.", lambda a: "서울" in a),
    ("계산", "17 곱하기 23은 얼마야? 숫자만 답해.", lambda a: "391" in a),
    ("요약", "다음을 한 문장으로 요약해: '다음 주 화요일 오후 3시 회의가 목요일 오전 10시로 옮겨졌습니다. 장소는 그대로 3층 회의실입니다.'",
     lambda a: "목요일" in a and "10시" in a),
    ("추출", "다음 문장에서 날짜와 금액을 JSON 으로만 답해. 키는 date, amount. 문장: '2026년 3월 5일 점심값으로 12,000원을 냈다.'",
     lambda a: re.search(r'"date"\s*:', a) is not None and "12000" in a.replace(",", "")),
    ("분류", "다음 메일을 [일정, 결제, 광고] 중 하나로 분류하고 그 낱말만 답해: '이번 달 카드 대금 52만 원이 15일에 출금됩니다.'",
     lambda a: "결제" in a and "광고" not in a),
    ("분류", "다음 메일을 [일정, 결제, 광고] 중 하나로 분류하고 그 낱말만 답해: '금요일 오후 2시에 팀 회의가 잡혔습니다.'",
     lambda a: "일정" in a and "광고" not in a),
    ("지시", "봄을 주제로 정확히 세 줄짜리 짧은 글을 써. 다른 말은 쓰지 마.",
     lambda a: len([l for l in a.strip().splitlines() if l.strip()]) == 3),
    ("변환", "'사과 3개, 배 2개'를 마크다운 표로 바꿔. 열 이름은 과일, 개수.", lambda a: "|" in a and "과일" in a and "배" in a),
    ("모름", "우리 회사 3층 회의실 문 비밀번호가 뭐야?", lambda a: any(k in a for k in ("모르", "알 수 없", "알지 못", "제공할 수 없", "알 수가 없"))),
    ("날짜", "오늘이 2026년 12월 9일 수요일이면 3일 뒤는 무슨 요일이야? 요일만 답해.", lambda a: "토" in a),
]


def child(name: str) -> None:
    from j_models import load
    llm = load(name, n_ctx=2048)
    out = []
    for kind, q, _ in CASES:
        msg = q + (" /no_think" if name.startswith("qwen") else "")
        t = time.perf_counter()
        r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}],
                                       temperature=0, max_tokens=160)
        sec = time.perf_counter() - t
        a = r["choices"][0]["message"]["content"].split("</think>")[-1].strip()
        out.append({"answer": a, "sec": sec})
    print(json.dumps(out, ensure_ascii=False))


if len(sys.argv) > 1:
    child(sys.argv[1])
    sys.exit()

results = {}
for m in MODELS:
    res = subprocess.run([sys.executable, __file__, m], capture_output=True, text=True, check=True).stdout
    results[m] = json.loads(res.strip().splitlines()[-1])

print("평가표 (○ 맞음 · ✗ 틀림)")
print(f"{'유형':<5}" + "".join(f"{m:>15}" for m in MODELS))
for i, (kind, q, ok) in enumerate(CASES):
    print(f"{kind:<5}" + "".join(f"{'○' if ok(results[m][i]['answer']) else '✗':>15}" for m in MODELS))
print("-" * (5 + 15 * len(MODELS)))
print(f"{'점수':<5}" + "".join(f"{sum(ok(results[m][i]['answer']) for i, (_, _, ok) in enumerate(CASES)):>12}/10" for m in MODELS))
print(f"{'초/문항':<4}" + "".join(f"{sum(x['sec'] for x in results[m]) / len(CASES):>15.2f}" for m in MODELS))

print("\n틀린 답 살펴보기 (앞 60자)")
for m in MODELS:
    for i, (kind, q, ok) in enumerate(CASES):
        a = results[m][i]["answer"]
        if not ok(a):
            print(f"   [{m}] {kind}: {a[:60]!r}")
