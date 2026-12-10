"""13-4. 작은 기기 흉내 내기 — 스레드 수(코어 수)와 양자화에 따라 속도·메모리가 어떻게 바뀌나
# ci: skip (GGUF 모델이 필요해 CI 에서는 건너뜀)

NPU·애플 실리콘이 없는 이 컴퓨터에서, 코어를 1·2·4개만 쓰게 해서 '작은 기기'를 흉내 냅니다.
같은 질문에 답 64토큰을 만들 때 입력 읽기(prefill)와 답 쓰기(decode) 속도를 따로 잽니다.
"""
import os
import resource
import time

from llama_cpp import Llama

import j_models

Q = "회의를 짧게 끝내는 요령을 세 가지 알려 줘. /no_think"
MODELS = ["qwen3-0.6b-q4", "qwen3-0.6b-q8", "qwen3-1.7b-q8"]
THREADS = [1, 2, 4]


def run(name, threads):
    llm = Llama(model_path=str(j_models.path(name)), n_ctx=2048, n_threads=threads, n_threads_batch=threads,
                verbose=False, seed=42)
    msgs = [{"role": "user", "content": Q}]
    llm.create_chat_completion(msgs, max_tokens=2, temperature=0)  # 예열
    llm.reset()
    t = time.perf_counter()
    llm.create_chat_completion(msgs, max_tokens=1, temperature=0)
    first = time.perf_counter() - t
    llm.reset()
    t = time.perf_counter()
    out = llm.create_chat_completion(msgs, max_tokens=64, temperature=0)
    total = time.perf_counter() - t
    n = out["usage"]["completion_tokens"]
    del llm
    return first, (n - 1) / max(total - first, 1e-6)


print(f"이 컴퓨터: CPU {os.cpu_count()}코어 (NPU·GPU 없음)\n")
print("모델             파일 크기   코어  첫 토큰(초)  답 쓰기(토큰/초)")
for name in MODELS:
    size = j_models.path(name).stat().st_size / 2**20
    for th in THREADS:
        first, tps = run(name, th)
        print(f"{name:<15} {size:>7.0f}MB   {th:>3}   {first:>8.2f}    {tps:>10.1f}", flush=True)
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(f"\n이 실행에서 가장 많이 쓴 메모리: {peak:.0f}MB")
