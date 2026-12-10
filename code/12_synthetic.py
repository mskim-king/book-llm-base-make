"""12-2. 합성 데이터로 학습 데이터 만들기 — 틀(템플릿)로 만들고, LLM 으로 말투를 늘리고, 코드로 거르기
# ci: skip (2단계에서 llama-cpp-python 과 Qwen3-1.7B 가 필요해 CI 에서는 건너뜀)

1) 틀 + 코드: 날짜·시간·사람·회의를 무작위로 골라 말과 정답 카드를 함께 만듦 (정답은 코드가 계산)
2) LLM 다시 쓰기: 로컬 Qwen3-1.7B 에게 같은 뜻의 다른 말투로 바꿔 쓰게 함 (말투 다양성)
3) 거르기: 다시 쓴 말에서 날짜·시간·이름·회의·준비물이 하나라도 빠지거나 바뀌면 버림
결과: code/sample_docs/finetune/train.jsonl, test.jsonl, test_notime.jsonl
"""
import collections
import random
import re
import time

import j_finetune as F
import j_models

rng = random.Random(0)


def unique(rows):
    seen, out = set(), []
    for r in rows:
        if r["input"] not in seen:
            seen.add(r["input"])
            out.append(r)
    return out


# 1) 틀 + 코드
train = unique([F.make_example(rng, F.TRAIN_TPL) for _ in range(320)])[:240]
test = unique([F.make_example(random.Random(100 + i), F.TEST_TPL) for i in range(80)])[:60]
test_notime = unique([F.make_example(random.Random(200 + i), F.NOTIME_TPL, notime=True) for i in range(40)])[:20]
print(f"[1] 틀로 만든 예: 학습 {len(train)}개 · 시험 {len(test)}개(처음 보는 말투 틀 3개) · 시간 없는 시험 {len(test_notime)}개")
print("    예:", train[0]["input"])
print("   ", train[0]["output"].replace("\n", " | "))


# 2) LLM 으로 말투 늘리기
def keys(ex):
    k = [ex["say"]["d"], ex["say"]["t"], ex["topic"]] + ex["who"]
    if ex["prep"]:
        k += [ex["prep"], ex["prep_by"]]
    return [x for x in k if x]


llm = j_models.load("qwen3-1.7b-q8")
src = rng.sample(train, 60)
kept, dropped, reasons = [], [], collections.Counter()
t0 = time.perf_counter()
for ex in src:
    msg = [{"role": "user", "content": "다음 메시지를 같은 뜻의 다른 말투(친구에게 보내는 짧은 반말 메신저)로 한 문장만 다시 써. "
                                       "날짜·시간·사람 이름·회의 이름·준비물 낱말은 글자 그대로 둬. 다시 쓴 문장만 답해.\n\n" + ex["input"] + " /no_think"}]
    r = llm.create_chat_completion(msg, max_tokens=80, temperature=0.8, seed=rng.randrange(10**6))
    text = re.sub(r"<think>.*?</think>", "", r["choices"][0]["message"]["content"], flags=re.S).strip().strip('"')
    miss = [k for k in keys(ex) if k not in text]
    if miss or text == ex["input"]:
        dropped.append((ex["input"], text, miss))
        reasons["빠진 값: " + ("시간" if ex["say"]["t"] in miss else "날짜" if ex["say"]["d"] in miss else "이름·회의·준비물")
                if miss else "그대로 베낌"] += 1
    else:
        new = dict(ex, input=text, source="llm")
        kept.append(new)
took = time.perf_counter() - t0
print(f"\n[2] Qwen3-1.7B 로 다시 쓰기 {len(src)}개 → 남김 {len(kept)}개 · 버림 {len(dropped)}개 ({took:.0f}초)")
for k, v in reasons.most_common():
    print(f"    버린 까닭 {k}: {v}개")
for a, b, m in dropped[:3]:
    print(f"    ✗ 원래: {a}\n      다시 씀: {b}\n      빠짐: {m}")
for ex in kept[:3]:
    print(f"    ○ {ex['input']}")

# 3) 합치고 점검
train = unique(train + kept)
rng.shuffle(train)
overlap = {r["input"] for r in train} & {r["input"] for r in test}
print(f"\n[3] 최종 학습 {len(train)}개 (틀 {sum(1 for r in train if r.get('source') != 'llm')} + LLM {sum(1 for r in train if r.get('source') == 'llm')}) "
      f"· 학습과 시험이 겹치는 말 {len(overlap)}개")
print("    준비 칸이 있는 예:", f"{sum(1 for r in train if r['prep']) / len(train):.0%}",
      "· 두 사람 참석:", f"{sum(1 for r in train if len(r['who']) == 2) / len(train):.0%}")
dates = collections.Counter(r["say"]["d"].split()[0] if r["say"]["d"].startswith(("다음", "이번")) else
                            ("12월 N일" if "월" in r["say"]["d"] else r["say"]["d"]) for r in train)
print("    날짜 말 종류:", dict(dates.most_common()))
F.save_jsonl("train.jsonl", train)
F.save_jsonl("test.jsonl", test)
F.save_jsonl("test_notime.jsonl", test_notime)
print("    저장:", F.DATA.relative_to(F.ROOT))
