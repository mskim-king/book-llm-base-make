"""14-3. 환각 점검 — 정답을 모를 때도 쓸 수 있는 두 가지 경보를 14-1 의 답에 걸어 보기
# ci: skip (모델 파일과 14_eval_set.py 의 답 파일이 필요해 CI 에서는 건너뜀)

경보 1. 근거 대조: 답에 나온 숫자(날짜·금액·시각)가 J 가 받은 [자료]에 실제로 있는가  — 코드로, 아주 빠름
경보 2. 다시 묻기: 같은 자료·질문으로 온도를 높여 3번 더 물었을 때 답의 숫자가 흔들리는가 — 모델로, 느림
정답(규칙 채점)과 비교해 경보가 틀린 답을 얼마나 잡는지(잡음), 맞는 답에 괜히 울리는지(헛경보) 셉니다.
"""
import json
import re

import j_trust as T
from j_models import load

NUM = re.compile(r"\d[\d,]*")


def numbers(text):
    return {n.replace(",", "") for n in NUM.findall(text) if len(n.replace(",", "")) >= 1}


def ungrounded(answer, context):
    ctx = context.replace(",", "")
    return sorted(n for n in numbers(answer) if n not in ctx)


rows = [json.loads(line) for line in (T.OUT / "eval_answers_qwen3-1.7b-q8.jsonl").read_text(encoding="utf-8").splitlines()]
llm = load("qwen3-1.7b-q8", n_ctx=4096)


def resample(it, n=3):
    outs = []
    for seed in range(n):
        r = llm.create_chat_completion(
            [{"role": "system", "content": T.SYSTEM},
             {"role": "user", "content": f"[자료]\n{it['context']}\n\n[질문] {it['question']} /no_think"}],
            temperature=0.8, seed=seed, max_tokens=200, response_format={"type": "json_object", "schema": T.SCHEMA})
        outs.append(json.loads(r["choices"][0]["message"]["content"]))
    return outs


stats = {"근거 대조": [0, 0, 0, 0], "다시 묻기": [0, 0, 0, 0], "둘 중 하나": [0, 0, 0, 0]}  # 잡음, 틀린 답 수, 헛경보, 맞는 답 수
print("[문항별] ○=규칙 채점 맞음 ✗=틀림 · 경보1=근거에 없는 숫자 · 경보2=다시 물을 때 흔들림")
for it in rows:
    wrong = not it["answer_ok"]
    a = it["out"]["answer"]
    miss = ungrounded(a, it["context"])
    alarm1 = bool(miss) or (it["type"] == "모름" and not T.said_not_found(it["out"]))
    others = resample(it)
    base = (T.said_not_found(it["out"]), numbers(a))
    alarm2 = any((T.said_not_found(o), numbers(o["answer"])) != base for o in others)
    for k, al in [("근거 대조", alarm1), ("다시 묻기", alarm2), ("둘 중 하나", alarm1 or alarm2)]:
        s = stats[k]
        if wrong:
            s[0] += al
            s[1] += 1
        else:
            s[2] += al
            s[3] += 1
    if wrong or alarm1 or alarm2:
        print(f"  {'✗' if wrong else '○'} [{it['id']} {it['type']}] {it['question']}\n"
              f"      답: {a[:60]}  · 경보1 {'🔔' + str(miss) if alarm1 else '-'} · 경보2 {'🔔' if alarm2 else '-'}")

print("\n[정리] 1.7B 의 답 28개")
for k, (hit, nw, fa, nr) in stats.items():
    print(f"  {k:<7} 틀린 답 {nw}개 중 잡음 {hit}개 · 맞는 답 {nr}개 중 헛경보 {fa}개")
