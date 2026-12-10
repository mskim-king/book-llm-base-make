"""12-5. 학습 전후 비교 평가와 되돌리기 — 프롬프트만 / 예시 넣기 / 더 큰 모델 / LoRA 를 같은 시험으로
# ci: skip (torch·transformers·peft·llama-cpp-python 과 12_lora.py 로 만든 어댑터가 필요해 CI 에서는 건너뜀)

시험: 학습 때 쓰지 않은 '처음 보는 말투' 60개 (code/sample_docs/finetune/test.jsonl)
A 0.6B 지시문만 · B 0.6B 지시문 + 예시 3개 · C 1.7B(Q8, llama.cpp) 지시문 + 예시 3개 · D 0.6B + LoRA 지시문만
그다음 '일정과 상관없는 질문'에서 망가진 곳이 없는지 보고, 어댑터를 끄고 켜서 되돌리기를 확인합니다.
"""
import collections
import hashlib
import re
import time

import j_finetune as F
import j_models

ADAPTER = F.ROOT / "models" / "adapters" / "j-card-lora-v1"
test = F.load_jsonl("test.jsonl")
shots = F.load_jsonl("train.jsonl")[:3]
FIELDS = ["형식", "날짜", "시간", "참석", "준비"]
results = {}


def run(name, answer_fn):
    rows, t0, fails, outs = [], time.perf_counter(), [], []
    for ex in test:
        out = answer_fn(ex)
        outs.append(out)
        s = F.score(out, ex)
        rows.append(s)
        if not all(s.values()) and len(fails) < 2:
            fails.append((ex["input"], out))
    sec = (time.perf_counter() - t0) / len(test)
    acc = {k: sum(r[k] for r in rows) / len(rows) for k in FIELDS}
    allok = sum(all(r.values()) for r in rows) / len(rows)
    kinds = collections.Counter(F.date_error(o, ex) for o, ex in zip(outs, test))
    fixed = sum(all(F.score(F.fix_weekday(o), ex).values()) for o, ex in zip(outs, test)) / len(test)
    results[name] = (acc, allok, sec, fixed)
    print(f"\n[{name}] 모두 맞음 {allok:.0%} · " + " · ".join(f"{k} {v:.0%}" for k, v in acc.items()) + f" · 한 개 {sec:.1f}초", flush=True)
    print(f"   날짜 칸: " + " · ".join(f"{k} {v}개" for k, v in kinds.most_common()) + f" → 요일을 코드로 고치면 모두 맞음 {fixed:.0%}")
    for q, a in fails:
        print(f"   틀린 예) 말: {q}\n           답: {a.replace(chr(10), ' | ')[:200]}")


# A·B: 0.6B 원래 모델
tok, base = F.load_hf("Qwen3-0.6B")
first_base = F.generate(tok, base, test[0]["input"])  # 되돌리기 확인용: 원래 모델의 답
run("A 0.6B 지시문만", lambda ex: F.generate(tok, base, ex["input"]))
run("B 0.6B 예시 3개", lambda ex: F.generate(tok, base, ex["input"], shots=shots))

# C: 1.7B (llama.cpp, Q8)
llm = j_models.load("qwen3-1.7b-q8")


def big(ex):
    msgs = [{"role": "system", "content": F.SYSTEM}]
    for s in shots:
        msgs += [{"role": "user", "content": s["input"] + " /no_think"}, {"role": "assistant", "content": s["output"]}]
    msgs.append({"role": "user", "content": ex["input"] + " /no_think"})
    r = llm.create_chat_completion(msgs, max_tokens=90, temperature=0)
    return re.sub(r"<think>.*?</think>", "", r["choices"][0]["message"]["content"], flags=re.S).strip()


run("C 1.7B 예시 3개", big)
del llm

# D: 0.6B + LoRA
from peft import PeftModel  # noqa: E402

lora = PeftModel.from_pretrained(base, ADAPTER)
lora.eval()
run("D 0.6B + LoRA", lambda ex: F.generate(tok, lora, ex["input"]))

print("\n[정리]")
print("방법                 모두 맞음  형식  날짜  시간  참석  준비  한 개(초)  요일 코드 보정 후")
for n, (acc, allok, sec, fixed) in results.items():
    print(f"{n:<18} {allok:>7.0%} " + " ".join(f"{acc[k]:>5.0%}" for k in FIELDS) + f" {sec:>8.1f}  {fixed:>8.0%}")

# 일정과 상관없는 질문: 학습이 다른 능력을 망가뜨리지 않았나
GENERAL = ["파이썬에서 리스트를 거꾸로 뒤집는 방법을 한 줄로 알려 줘.", "대한민국의 수도는 어디야? 한 단어로.",
           "회의를 짧게 끝내는 요령 하나만 알려 줘.", "'고마워'를 영어로 하면?"]
print("\n[일정과 상관없는 질문] (지시문: '너는 친절한 비서 J다.')")


def plain(model, q):
    import torch
    msgs = [{"role": "system", "content": "너는 친절한 비서 J다."}, {"role": "user", "content": q}]
    ids = tok(tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False), return_tensors="pt")
    with torch.no_grad():
        out = model.generate(**ids, max_new_tokens=60, do_sample=False, pad_token_id=tok.eos_token_id)
    return tok.decode(out[0, ids["input_ids"].shape[1]:], skip_special_tokens=True).strip().replace("\n", " ")


cards = {"원래": 0, "LoRA": 0}
for q in GENERAL:
    with lora.disable_adapter():
        a0 = plain(lora, q)
    a1 = plain(lora, q)
    cards["원래"] += "[일정 카드]" in a0
    cards["LoRA"] += "[일정 카드]" in a1
    print(f"  Q. {q}\n     원래: {a0[:110]}\n     LoRA: {a1[:110]}")
print(f"  엉뚱하게 일정 카드로 답한 수: 원래 {cards['원래']}/{len(GENERAL)} · LoRA {cards['LoRA']}/{len(GENERAL)}")

# 되돌리기: 어댑터를 끄면 원래 모델 그대로
ex = test[0]
with lora.disable_adapter():
    off = F.generate(tok, lora, ex["input"])
on = F.generate(tok, lora, ex["input"])
f = ADAPTER / "adapter_model.safetensors"
print("\n[되돌리기]")
print(f"  어댑터 끔: {F.score(off, ex)} · 원래 모델의 답과 글자까지 같음: {off == first_base}")
print(f"  어댑터 켬: {F.score(on, ex)}")
print(f"  어댑터 파일 {f.stat().st_size / 1e6:.1f}MB · sha256 {hashlib.sha256(f.read_bytes()).hexdigest()[:16]}…  (원래 모델 파일은 바뀌지 않음)")
