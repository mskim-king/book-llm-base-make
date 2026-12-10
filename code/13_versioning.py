"""13-6. 모델 교체와 버전 관리 — 등록부(registry) + 같은 시험으로 통과해야만 교체 + 한 줄 되돌리기
# ci: skip (GGUF 모델 3개와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

- 등록부 code/out/registry.json : 모델마다 파일 sha256·크기·출처·라이선스·시험 점수를 남김
- 교체 규칙(문턱): 후보가 지금 모델보다 '모두 맞음'이 낮지 않고, 한 개당 시간이 2배를 넘지 않을 때만 교체
- 되돌리기     : current 를 이전 버전으로 바꾸는 한 줄 (기록은 history 에 남김)
시험은 12장의 처음 보는 말투 60개 중 앞 20개, 예시 3개, 요일은 코드로 다시 계산(12-5 의 결론)합니다.
"""
import hashlib
import json
import os
import re
import time
from pathlib import Path

from llama_cpp import Llama

import j_finetune as F
import j_models

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
REG = OUT / "registry.json"
N_TEST = 20
NOW = "2026-12-10"
CANDIDATES = [  # (버전 이름, j_models 이름)
    ("j-v1", "qwen3-1.7b-q8"),
    ("j-v2-small", "qwen3-0.6b-q8"),
    ("j-v2-big", "qwen3-4b-q4"),
]

test = F.load_jsonl("test.jsonl")[:N_TEST]
shots = F.load_jsonl("train.jsonl")[:3]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def evaluate(path: Path):
    llm = Llama(model_path=str(path), n_ctx=4096, n_threads=os.cpu_count(), verbose=False, seed=42)
    ok, t0 = 0, time.perf_counter()
    for ex in test:
        msgs = [{"role": "system", "content": F.SYSTEM}]
        for s in shots:
            msgs += [{"role": "user", "content": s["input"] + " /no_think"}, {"role": "assistant", "content": s["output"]}]
        msgs.append({"role": "user", "content": ex["input"] + " /no_think"})
        r = llm.create_chat_completion(msgs, max_tokens=90, temperature=0)
        text = re.sub(r"<think>.*?</think>", "", r["choices"][0]["message"]["content"], flags=re.S).strip()
        ok += all(F.score(F.fix_weekday(text), ex).values())
    sec = (time.perf_counter() - t0) / len(test)
    del llm
    return ok / len(test), sec


# 1) 등록: 파일 지문(sha256)과 출처·라이선스, 시험 점수
reg = {"current": None, "models": {}, "history": []}
print(f"[1] 등록과 시험 (처음 보는 말투 {N_TEST}개 · 예시 3개 · 요일 코드 보정)")
for ver, name in CANDIDATES:
    p = j_models.path(name)
    repo, fname, lic = j_models.FILES[name]
    acc, sec = evaluate(p)
    reg["models"][ver] = {"file": fname, "source": f"huggingface.co/{repo}", "license": lic,
                          "size_mb": round(p.stat().st_size / 2**20), "sha256": sha256(p),
                          "eval": {"all_correct": acc, "sec_per_item": round(sec, 2), "n": N_TEST, "date": NOW}}
    m = reg["models"][ver]
    print(f"  {ver:<11} {fname:<24} {m['size_mb']:>5}MB  모두 맞음 {acc:4.0%}  한 개 {sec:4.1f}초  sha256 {m['sha256'][:12]}…")


def promote(ver, reason):
    reg["history"].append({"date": NOW, "from": reg["current"], "to": ver, "reason": reason})
    reg["current"] = ver


def gate(cand):
    cur = reg["models"][reg["current"]]["eval"]
    new = reg["models"][cand]["eval"]
    if new["all_correct"] < cur["all_correct"]:
        return False, f"모두 맞음 {new['all_correct']:.0%} < 지금 {cur['all_correct']:.0%}"
    if new["sec_per_item"] > 2 * cur["sec_per_item"]:
        return False, f"한 개 {new['sec_per_item']}초 > 지금의 2배({2 * cur['sec_per_item']:.1f}초)"
    return True, f"모두 맞음 {new['all_correct']:.0%} ≥ {cur['all_correct']:.0%}, 시간 {new['sec_per_item']}초"


# 2) 교체 시도: 문턱을 넘을 때만 current 를 바꿈
promote("j-v1", "첫 배치")
print("\n[2] 교체 시도 (지금: j-v1)")
for cand in ["j-v2-small", "j-v2-big"]:
    passed, why = gate(cand)
    print(f"  {cand:<11} → {'교체' if passed else '보류'} ({why})")
    if passed:
        promote(cand, why)

# 3) 되돌리기: 문제가 생겼다고 가정하고 바로 앞 버전으로
print(f"\n[3] 지금 쓰는 버전: {reg['current']}")
if reg["current"] != "j-v1":
    prev = reg["history"][-1]["from"]
    promote(prev, "되돌리기 연습: 사용자 불만 접수(가정)")
    print(f"  되돌리기 → {reg['current']}")

# 4) 배치 직전 확인: 파일이 등록부와 같은 파일인가(지문 비교)
cur = reg["models"][reg["current"]]
same = sha256(j_models.MODELS / cur["file"]) == cur["sha256"]
print(f"\n[4] 배치 전 지문 확인: {cur['file']} 이 등록부와 같은 파일인가 → {same}")

REG.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\n[5] 기록 {REG.relative_to(F.ROOT)} · history {len(reg['history'])}건")
for h in reg["history"]:
    print(f"  {h['date']} {str(h['from']):<11} → {h['to']:<11} {h['reason']}")
