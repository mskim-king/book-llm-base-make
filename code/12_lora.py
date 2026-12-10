"""12-3. LoRA 로 가볍게 학습하기 — Qwen3-0.6B 에 '일정 카드' 형식 가르치기 (CPU)
# ci: skip (torch·transformers·peft 와 모델 1.5GB 가 필요하고 CPU 로 수십 분 걸려 CI 에서는 건너뜀)

필요: pip install torch --index-url https://download.pytorch.org/whl/cpu ; pip install transformers peft
- 원래 가중치는 얼리고(freeze), 작은 행렬 A·B 만 학습합니다 (LoRA)
- 정답 카드 부분만 손실(loss)에 넣고, 지시문·사용자 말은 빼서(-100) 학습합니다
결과: models/adapters/j-card-lora-v1/ (어댑터만 저장, 원래 모델은 그대로)
"""
import json
import math
import random
import sys
import time

import torch
from peft import LoraConfig, get_peft_model

import j_finetune as F

STEPS_ONLY = "--steps" in sys.argv  # 시간만 재 보기: python 12_lora.py --steps
OUT = F.ROOT / "models" / "adapters" / "j-card-lora-v1"
EPOCHS, BATCH, LR, RANK = 2, 4, 2e-4, 8
torch.manual_seed(0)
torch.set_num_threads(torch.get_num_threads())

tok, model = F.load_hf("Qwen3-0.6B")
model.train()
total = sum(p.numel() for p in model.parameters())
cfg = LoraConfig(r=RANK, lora_alpha=16, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM")
model = get_peft_model(model, cfg)
trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
print(f"[모델] 전체 {total / 1e6:.0f}M 개 중 학습하는 값 {trainable / 1e6:.2f}M 개 ({trainable / total:.2%}) · LoRA rank {RANK}")


def encode(ex):
    prompt, answer = F.chat_ids(tok, ex["input"], answer=ex["output"])
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(answer, add_special_tokens=False)["input_ids"]
    return p_ids + a_ids, [-100] * len(p_ids) + a_ids


def batches(rows, rng):
    rows = rows[:]
    rng.shuffle(rows)
    for i in range(0, len(rows), BATCH):
        enc = [encode(r) for r in rows[i:i + BATCH]]
        n = max(len(x) for x, _ in enc)
        ids = torch.full((len(enc), n), tok.pad_token_id)
        lab = torch.full((len(enc), n), -100)
        att = torch.zeros((len(enc), n), dtype=torch.long)
        for j, (x, y) in enumerate(enc):
            ids[j, :len(x)], lab[j, :len(y)], att[j, :len(x)] = torch.tensor(x), torch.tensor(y), 1
        yield ids, att, lab


train = F.load_jsonl("train.jsonl")
x, y = encode(train[0])
print(f"[데이터] 학습 {len(train)}개 · 한 예의 토큰 {len(x)}개 중 손실에 넣는 정답 {sum(t != -100 for t in y)}개")
steps = math.ceil(len(train) / BATCH) * EPOCHS
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * max(0.0, 1 - s / steps))
rng, step, log, t0 = random.Random(0), 0, [], time.perf_counter()
for ep in range(EPOCHS):
    for ids, att, lab in batches(train, rng):
        loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
        loss.backward()
        opt.step(), sched.step(), opt.zero_grad()
        step += 1
        log.append(round(loss.item(), 4))
        if step == 1 or step % 10 == 0 or step == steps:
            print(f"  단계 {step:>3}/{steps}  손실 {loss.item():.3f}  ({time.perf_counter() - t0:.0f}초)", flush=True)
        if STEPS_ONLY and step == 3:
            print(f"한 단계 약 {(time.perf_counter() - t0) / 3:.1f}초 → 전체 약 {(time.perf_counter() - t0) / 3 * steps / 60:.0f}분")
            sys.exit()
took = time.perf_counter() - t0
print(f"[학습] {EPOCHS}바퀴 {steps}단계 · {took / 60:.1f}분 · 손실 {log[0]:.3f} → {sum(log[-10:]) / 10:.3f} (마지막 10단계 평균)")

model.save_pretrained(OUT)
(OUT / "train_log.json").write_text(json.dumps({"loss": log, "minutes": round(took / 60, 1), "epochs": EPOCHS, "batch": BATCH,
                                                "lr": LR, "rank": RANK, "train_size": len(train)}, ensure_ascii=False), encoding="utf-8")
size = sum(p.stat().st_size for p in OUT.glob("*.safetensors"))
print(f"[저장] {OUT.relative_to(F.ROOT)} · 어댑터 파일 {size / 1e6:.1f}MB (원래 모델 1,503MB 는 그대로)")

model.eval()
print("\n[맛보기] 처음 보는 말투 3개")
for ex in F.load_jsonl("test.jsonl")[:3]:
    out = F.generate(tok, model, ex["input"])
    s = F.score(out, ex)
    print(f"  말: {ex['input']}\n  답: {out.replace(chr(10), ' | ')}\n  채점: {s}")
