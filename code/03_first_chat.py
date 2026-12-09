"""03-3. 첫 대화 — llama-cpp-python 으로 Qwen3-0.6B(4비트)와 대화하고 속도를 잽니다. CPU만으로 실행.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (모델은 j_models.py 가 내려받음, 약 0.4GB)
"""
import time

from j_models import load

SYSTEM = "너는 하린의 개인 비서 J야. 한국어로, 짧고 정확하게 답해. 모르면 모른다고 말해."
# Qwen3 모델 카드: 사용자 메시지에 /no_think 를 붙이면 생각 모드를 끕니다(일반 모드 권장 설정: temperature 0.7, top_p 0.8, top_k 20)
SAMPLING = dict(temperature=0.7, top_p=0.8, top_k=20, max_tokens=200)

t0 = time.perf_counter()
llm = load("qwen3-0.6b-q4")
print(f"모델 불러오기: {time.perf_counter() - t0:.1f}초\n")

history = [{"role": "system", "content": SYSTEM}]
questions = [
    "안녕! 너는 누구야?",
    "회의록 요약을 부탁할 때 나는 어떻게 말하면 좋을까? 두 가지만.",
    "방금 내가 처음에 뭐라고 인사했지?",
]
total_tok, total_sec = 0, 0.0
for q in questions:
    history.append({"role": "user", "content": q + " /no_think"})
    t = time.perf_counter()
    r = llm.create_chat_completion(messages=history, **SAMPLING)
    sec = time.perf_counter() - t
    text = r["choices"][0]["message"]["content"]
    text = text.split("</think>")[-1].strip()          # 비어 있는 생각 블록 제거
    history.append({"role": "assistant", "content": text})
    n = r["usage"]["completion_tokens"]
    total_tok, total_sec = total_tok + n, total_sec + sec
    print(f"🧑‍💻 {q}\n🤖 {text}\n   ({n}토큰, {sec:.1f}초, {n / sec:.1f}토큰/초)\n")

print(f"평균 생성 속도: {total_tok / total_sec:.1f}토큰/초 (CPU {__import__('os').cpu_count()}코어)")
