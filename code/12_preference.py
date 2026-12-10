"""12-4. 선호 학습(DPO) — '시간을 모르면 지어내지 말고 확인 필요라고 써 줘'를 가르치기
# ci: skip (torch·transformers·peft 와 12_lora.py 로 만든 어댑터가 필요해 CI 에서는 건너뜀)

12-3 의 LoRA 모델은 형식은 잘 지키지만, 말에 시간이 없을 때 시간을 지어낼 수 있습니다.
'좋은 답(chosen)'과 '나쁜 답(rejected)' 짝을 보여 주고 좋은 답 쪽으로 기울게 합니다.
- 기준 모델(ref): 12-3 의 결과(SFT)를 합친 모델, 학습 모델: 그 위에 새 LoRA
- DPO 손실 = -log σ( β × [ (정책 logp(좋은) - 기준 logp(좋은)) - (정책 logp(나쁜) - 기준 logp(나쁜)) ] )
"""
import json
import random
import sys
import time

import torch
import torch.nn.functional as Fn
from peft import LoraConfig, PeftModel, get_peft_model

import j_finetune as F

SFT = F.ROOT / "models" / "adapters" / "j-card-lora-v1"
# 1차: python 12_preference.py        (학습률 5e-5, 시간 없는 말 80 · 있는 말 40)
# 2차: python 12_preference.py --v2   (학습률 1e-5, 60 · 60 으로 균형)
V2 = "--v2" in sys.argv
OUT = F.ROOT / "models" / "adapters" / ("j-card-dpo-v2" if V2 else "j-card-dpo-v1")
BETA, LR, BATCH, EPOCHS = 0.1, (1e-5 if V2 else 5e-5), 4, 1
N_NOTIME, N_TIME = (60, 60) if V2 else (80, 40)
torch.manual_seed(0)
rng = random.Random(7)

tok, model = F.load_hf("Qwen3-0.6B", adapter=SFT)
test_notime, test = F.load_jsonl("test_notime.jsonl"), F.load_jsonl("test.jsonl")


def eval_set(m, rows, label):
    s = [F.score(F.generate(tok, m, ex["input"]), ex) for ex in rows]
    allok = sum(all(x.values()) for x in s) / len(s)
    tm = sum(x["시간"] for x in s) / len(s)
    print(f"  {label}: 모두 맞음 {allok:.0%} · 시간 칸 맞음 {tm:.0%}", flush=True)
    return allok, tm


print("[1] 학습 전(12-3 LoRA)")
before_nt = eval_set(model, test_notime, "시간 없는 말 20개")
ex = test_notime[0]
print("   예) 말:", ex["input"], "\n       답:", F.generate(tok, model, ex["input"]).replace("\n", " | "))

# 2) 선호 짝 만들기: 시간 없는 말 80개(좋은 답 = '확인 필요', 나쁜 답 = 지어낸 시간) + 시간 있는 말 40개(반대)
pairs = []
for _ in range(N_NOTIME):
    e = F.make_example(rng, F.NOTIME_TRAIN_TPL, notime=True)
    bad = dict(e, time=rng.choice(F.TIMES)[1])
    pairs.append((e["input"], e["output"], F.card(bad)))
for _ in range(N_TIME):
    e = F.make_example(rng, F.TRAIN_TPL)
    pairs.append((e["input"], e["output"], F.card(dict(e, time=None))))
rng.shuffle(pairs)
print(f"\n[2] 선호 짝 {len(pairs)}개 (시간 없는 말 {N_NOTIME} · 시간 있는 말 {N_TIME}) · 학습률 {LR}")
print("   좋은 답:", pairs[0][1].split("\n")[2], "/ 나쁜 답:", pairs[0][2].split("\n")[2])

# 3) SFT 를 합친 뒤 새 LoRA 로 DPO
model = model.merge_and_unload()
model = get_peft_model(model, LoraConfig(r=8, lora_alpha=16, target_modules="all-linear", task_type="CAUSAL_LM"))


def logp(m, prompt, answer):
    p = tok(prompt, add_special_tokens=False)["input_ids"]
    a = tok(answer, add_special_tokens=False)["input_ids"]
    ids = torch.tensor([p + a])
    logits = m(input_ids=ids).logits[0, len(p) - 1:-1]
    return torch.log_softmax(logits.float(), -1).gather(1, torch.tensor(a)[:, None]).sum()


opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
model.train()
t0, log, step = time.perf_counter(), [], 0
for ep in range(EPOCHS):
    for i in range(0, len(pairs), BATCH):
        losses, margins = [], []
        for q, good, bad in pairs[i:i + BATCH]:
            prompt = F.chat_ids(tok, q)
            with torch.no_grad(), model.disable_adapter():
                rg, rb = logp(model, prompt, good + tok.eos_token), logp(model, prompt, bad + tok.eos_token)
            pg, pb = logp(model, prompt, good + tok.eos_token), logp(model, prompt, bad + tok.eos_token)
            z = BETA * ((pg - rg) - (pb - rb))
            losses.append(-Fn.logsigmoid(z))
            margins.append(z.item() / BETA)
        loss = torch.stack(losses).mean()
        loss.backward()
        opt.step(), opt.zero_grad()
        step += 1
        log.append(round(loss.item(), 4))
        if step == 1 or step % 5 == 0:
            print(f"  단계 {step:>2}  손실 {loss.item():.3f}  좋은-나쁜 차이 {sum(margins) / len(margins):+.2f}  ({time.perf_counter() - t0:.0f}초)", flush=True)
took = time.perf_counter() - t0
print(f"[3] DPO {step}단계 · {took / 60:.1f}분 · 손실 {log[0]:.3f} → {sum(log[-5:]) / 5:.3f} (마지막 5단계 평균)")
model.save_pretrained(OUT)
(OUT / "train_log.json").write_text(json.dumps({"loss": log, "minutes": round(took / 60, 1), "beta": BETA, "lr": LR,
                                                "pairs": len(pairs), "base": "Qwen3-0.6B + j-card-lora-v1(merged)"}), encoding="utf-8")

model.eval()
print("\n[4] 학습 후")
after_nt = eval_set(model, test_notime, "시간 없는 말 20개")
after = eval_set(model, test, "시간 있는 말 60개(12-5 시험)")
print("   예) 말:", ex["input"], "\n       답:", F.generate(tok, model, ex["input"]).replace("\n", " | "))
print(f"\n[정리] 시간 없는 말에서 모두 맞음 {before_nt[0]:.0%} → {after_nt[0]:.0%} · 시간 있는 말 모두 맞음 {after[0]:.0%} (12-5 의 D 와 비교)")
