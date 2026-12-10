"""13-2. 여러 사람이 함께 쓰기 — 같은 질문 묶음을 세 가지 서버에 동시에 보내 비교
# ci: skip (서버 3개를 차례로 띄우고 모델을 불러와 몇 분 걸리므로 CI 에서는 건너뜀)

세 서버 모두 OpenAI 호환 API(/v1/chat/completions)를 엽니다. J 쪽 코드는 주소만 바꾸면 됩니다.
  1) llama.cpp 서버  : python -m llama_cpp.server  (GGUF Q8, 요청을 한 번에 하나씩 처리)
  2) transformers serve (연속 배치 끔)
  3) transformers serve --continuous-batching  (연속 배치 + 페이지 단위 KV 캐시)
동시 사용자 1·4·8명이 각각 질문 하나씩 보낸다고 보고, 전체 시간·평균 대기·초당 토큰을 잽니다.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HF = ROOT / "models" / "hf" / "Qwen3-0.6B"
GGUF = ROOT / "models" / "Qwen3-0.6B-Q8_0.gguf"
PORT = 8100
MAX_TOKENS = 64
USERS = [1, 4, 8]
QUESTIONS = [
    "회의를 짧게 끝내는 요령을 세 가지 알려 줘.",
    "내일 아침에 할 일을 정리하는 방법을 알려 줘.",
    "이메일 제목을 잘 쓰는 요령을 알려 줘.",
    "점심시간에 잠깐 할 수 있는 스트레칭을 알려 줘.",
    "보고서를 읽기 쉽게 쓰는 방법을 알려 줘.",
    "새 팀원에게 인사말을 짧게 써 줘.",
    "집중이 안 될 때 해 볼 만한 방법을 알려 줘.",
    "주간 회의 안건을 정하는 요령을 알려 줘.",
]

SERVERS = {
    "llama.cpp 서버(GGUF Q8)": ([sys.executable, "-m", "llama_cpp.server", "--model", str(GGUF), "--model_alias", "j",
                                "--n_ctx", "4096", "--n_threads", str(os.cpu_count()), "--port", str(PORT)], "j"),
    "transformers serve": (["transformers", "serve", str(HF), "--device", "cpu", "--dtype", "float32",
                            "--reasoning", "off", "--port", str(PORT), "--format", "quiet"], str(HF)),
    "transformers serve + 연속 배치": (["transformers", "serve", str(HF), "--device", "cpu", "--dtype", "float32",
                                    "--reasoning", "off", "--continuous-batching", "--port", str(PORT),
                                    "--format", "quiet"], str(HF)),
}


def ask(model, q):
    body = {"model": model, "messages": [{"role": "user", "content": q + " /no_think"}],
            "max_tokens": MAX_TOKENS, "temperature": 0}
    req = urllib.request.Request(f"http://localhost:{PORT}/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    t = time.perf_counter()
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)
    return time.perf_counter() - t, out["usage"]["completion_tokens"]


def wait_ready(proc):
    for _ in range(300):
        if proc.poll() is not None:
            raise RuntimeError("서버가 시작하지 못했습니다")
        try:
            urllib.request.urlopen(f"http://localhost:{PORT}/v1/models", timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise TimeoutError


def burst(model, n):
    res = [None] * n
    ths = [threading.Thread(target=lambda i=i: res.__setitem__(i, ask(model, QUESTIONS[i % len(QUESTIONS)])))
           for i in range(n)]
    t = time.perf_counter()
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    wall = time.perf_counter() - t
    toks = sum(r[1] for r in res)
    return wall, sum(r[0] for r in res) / n, max(r[0] for r in res), toks / wall


rows = []
for name, (cmd, model) in SERVERS.items():
    print(f"\n[{name}]", flush=True)
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_ready(proc)
        print(f"  준비까지 {time.perf_counter() - t0:.0f}초", flush=True)
        ask(model, "안녕")                                   # 첫 요청(예열)은 재지 않음
        for n in USERS:
            wall, avg, worst, tps = burst(model, n)
            rows.append((name, n, wall, avg, worst, tps))
            print(f"  동시 {n}명: 전체 {wall:5.1f}초 · 평균 대기 {avg:5.1f}초 · 가장 늦은 사람 {worst:5.1f}초 · 초당 {tps:5.1f}토큰", flush=True)
    finally:
        proc.terminate()
        proc.wait()
        time.sleep(2)

print("\n[정리] 동시 8명일 때 초당 토큰(높을수록 많이 처리)")
for name, n, wall, avg, worst, tps in rows:
    if n == 8:
        print(f"  {name:<28} {tps:5.1f}토큰/초 · 가장 늦은 사람 {worst:.1f}초")
