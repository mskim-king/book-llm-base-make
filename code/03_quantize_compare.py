"""03-2. 양자화 비교 — 같은 Qwen3-0.6B 를 16·8·4·2비트 GGUF 로 바꿔 크기·메모리·속도·답을 비교합니다. CPU만으로 실행.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python   (모델 네 개, 약 2.5GB)
모델마다 새 프로세스에서 실행해 메모리 사용량(최대 RSS)을 따로 잽니다.
"""
import json
import resource
import subprocess
import sys
import time

NAMES = ["qwen3-0.6b-bf16", "qwen3-0.6b-q8", "qwen3-0.6b-q4", "qwen3-0.6b-q2"]
QUESTION = "대한민국의 수도는 어디이고, 그 도시의 대표적인 강 이름은 무엇인가요? 한 문장으로 답하세요. /no_think"


def child(name: str) -> None:
    from j_models import load, path
    t = time.perf_counter()
    llm = load(name, n_ctx=2048)
    load_sec = time.perf_counter() - t
    t = time.perf_counter()
    r = llm.create_chat_completion(messages=[{"role": "user", "content": QUESTION}],
                                   temperature=0, max_tokens=80)
    sec = time.perf_counter() - t
    n = r["usage"]["completion_tokens"]
    raw = r["choices"][0]["message"]["content"]
    text = raw.split("</think>")[-1].strip() or f"(빈 답 — 원문 그대로: {raw!r})"
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024   # Linux: KB → GB
    print(json.dumps({"name": name, "file_gb": path(name).stat().st_size / 1e9, "rss_gb": rss,
                      "load_s": load_sec, "tok_s": n / sec, "answer": text}, ensure_ascii=False))


if len(sys.argv) > 1:
    child(sys.argv[1])
    sys.exit()

rows = []
for name in NAMES:
    out = subprocess.run([sys.executable, __file__, name], capture_output=True, text=True, check=True).stdout
    rows.append(json.loads(out.strip().splitlines()[-1]))

print(f"질문: {QUESTION.replace(' /no_think', '')}\n(같은 질문, temperature 0 으로 매번 가장 그럴듯한 낱말을 고르게 함)\n")
print(f"{'모델':<16}{'파일(GB)':>9}{'메모리(GB)':>11}{'불러오기(초)':>12}{'속도(토큰/초)':>14}")
for r in rows:
    print(f"{r['name']:<16}{r['file_gb']:>9.2f}{r['rss_gb']:>11.2f}{r['load_s']:>12.1f}{r['tok_s']:>14.1f}")
print()
for r in rows:
    print(f"[{r['name']}] {r['answer']}")
base = rows[0]
print(f"\n16비트 대비 파일 크기: " + ", ".join(f"{r['name'].split('-')[-1]} {r['file_gb'] / base['file_gb'] * 100:.0f}%" for r in rows[1:]))
