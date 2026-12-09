"""05-1. 업스테이지 SOLAR-10.7B-Instruct 를 CPU로 실행해 보기 — 불러오기 시간, 생성 속도, 한국어 답을 확인합니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (solar-10.7b-q4, 약 6.5GB, CC-BY-NC-4.0 → 비상업적 이용만)
대화 형식(### System / ### User / ### Assistant)은 GGUF 파일 안의 채팅 템플릿을 llama-cpp-python 이 자동으로 씁니다.
"""
import time

from j_models import load

t = time.perf_counter()
llm = load("solar-10.7b-q4", n_ctx=2048)
print(f"불러오기: {time.perf_counter() - t:.1f}초")
print("채팅 템플릿 앞부분:", llm.metadata.get("tokenizer.chat_template", "(없음)")[:60].replace("\n", "\\n"), "…")

SYSTEM = "너는 개인 비서 J다. 한국어 합니다체로 짧게 답한다."
for q in ["회의록을 요약해 달라고 할 때 무엇을 함께 알려 주면 좋을까?",
          "What should I include when asking for meeting notes to be summarized? Answer briefly."]:
    t = time.perf_counter()
    r = llm.create_chat_completion(messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}],
                                   temperature=0, max_tokens=120)
    sec = time.perf_counter() - t
    u = r["usage"]
    print(f"\n🧑‍💻 {q}\n🤖 {' '.join(r['choices'][0]['message']['content'].split())}")
    print(f"   (입력 {u['prompt_tokens']}토큰 · 출력 {u['completion_tokens']}토큰 · {sec:.1f}초 · {u['completion_tokens'] / sec:.1f}토큰/초)")
