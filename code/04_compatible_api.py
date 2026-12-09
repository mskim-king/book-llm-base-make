"""04-5. OpenAI 호환 API로 감싸기 — 비서 코드는 OpenAI 클라이언트로 한 번만 쓰고, 주소(base_url)와 모델 이름만 바꿔 다른 모델을 씁니다.
# ci: skip (모델 내려받기와 로컬 서버 실행이 필요해 CI 에서는 건너뜀)

필요: pip install "llama-cpp-python[server]" openai
1) 터미널 두 개에서 로컬 서버를 띄웁니다(127.0.0.1 에서만 열림).
   python -m llama_cpp.server --model ../models/Qwen3-0.6B-Q4_K_M.gguf --model_alias j-small --host 127.0.0.1 --port 8001
   python -m llama_cpp.server --model ../models/Qwen3-1.7B-Q8_0.gguf  --model_alias j-base  --host 127.0.0.1 --port 8002
2) python 04_compatible_api.py
"""
import json
import time

from openai import OpenAI

# 비서 코드가 아는 것은 '주소와 모델 이름' 뿐입니다. 나중에 Ollama·사내 vLLM 서버로 바꿀 때도 이 표만 고칩니다.
BACKENDS = {
    "j-small": {"base_url": "http://127.0.0.1:8001/v1", "model": "j-small"},
    "j-base":  {"base_url": "http://127.0.0.1:8002/v1", "model": "j-base"},
}
SYSTEM = "너는 하린의 개인 비서 J다. 합니다체로 한 문장으로 답한다."
SCHEMA = {"type": "object", "properties": {"category": {"type": "string", "enum": ["일정", "결제", "광고"]}}, "required": ["category"]}


def ask(backend: str, question: str, **extra) -> tuple[str, float]:
    cfg = BACKENDS[backend]
    client = OpenAI(base_url=cfg["base_url"], api_key="local-no-key")   # 로컬 서버는 키를 검사하지 않음(형식상 값만 넣음)
    t = time.perf_counter()
    r = client.chat.completions.create(model=cfg["model"], temperature=0, max_tokens=120,
                                       messages=[{"role": "system", "content": SYSTEM},
                                                 {"role": "user", "content": question + " /no_think"}], **extra)
    return r.choices[0].message.content.split("</think>")[-1].strip(), time.perf_counter() - t


for name, cfg in BACKENDS.items():
    models = OpenAI(base_url=cfg["base_url"], api_key="local-no-key").models.list()
    print(f"{name}: {cfg['base_url']} → 서버가 알려 준 모델 {[m.id for m in models.data]}")

q1 = "회의록을 요약해 달라고 할 때 무엇을 함께 알려 주면 좋을까?"
q2 = "다음 메일을 분류해: '이번 달 카드 대금 52만 원이 15일에 출금됩니다.'"
for name in BACKENDS:
    a, sec = ask(name, q1)
    print(f"\n[{name}] {q1}\n   → {' '.join(a.split())}  ({sec:.1f}초)")
    a, sec = ask(name, q2, response_format={"type": "json_object", "schema": SCHEMA})   # 4-3의 형식 강제도 같은 방식으로
    print(f"[{name}] 메일 분류(JSON 스키마)\n   → {json.loads(a)}  ({sec:.1f}초)")
