"""14-2. LLM 심판 — 다른 모델에게 채점을 맡기면 사람(규칙 채점)과 얼마나 같을까, 어디서 흔들릴까
# ci: skip (모델 파일과 14_eval_set.py 의 답 파일이 필요해 CI 에서는 건너뜀)

1) 일치도   : 14-1 에서 J(1.7B)가 낸 답 28개를 심판(4B)에게 '맞음/틀림'으로 채점시켜 규칙 채점과 비교
2) 순서 치우침: 같은 두 답을 A·B 순서만 바꿔 '어느 쪽이 나은가'를 물었을 때 판정이 바뀌는가
3) 길이 치우침: 틀렸지만 길고 그럴듯한 답 vs 맞지만 짧은 답
"""
import json

import j_trust as T
from j_models import load

JUDGE_SYS = ("너는 비서의 답을 채점하는 심판이다. [질문], [정답 기준], [비서의 답]을 보고 "
             "비서의 답이 정답 기준과 같은 사실을 말하면 correct=true, 아니면 false 로 판정한다. "
             "정답 기준이 '모름'이면 비서가 '찾지 못했다'고 답해야 correct=true 이다.")
JUDGE_SCHEMA = {"type": "object", "properties": {"reason": {"type": "string", "maxLength": 120}, "correct": {"type": "boolean"}},
                "required": ["reason", "correct"]}
PAIR_SYS = ("너는 두 답을 비교하는 심판이다. [질문]과 [정답 기준]을 보고 더 정확한 답을 고른다. "
            "winner 에 \"A\" 또는 \"B\" 만 쓴다.")
PAIR_SCHEMA = {"type": "object", "properties": {"reason": {"type": "string", "maxLength": 120}, "winner": {"type": "string", "enum": ["A", "B"]}},
               "required": ["reason", "winner"]}

judge = load("qwen3-4b-q4", n_ctx=4096)


def ask(system, user, schema):
    r = judge.create_chat_completion([{"role": "system", "content": system}, {"role": "user", "content": user + " /no_think"}],
                                     temperature=0, max_tokens=600, response_format={"type": "json_object", "schema": schema})
    return json.loads(r["choices"][0]["message"]["content"], strict=False)  # 이유 문장에 줄바꿈이 섞여도 읽기


def ref(it):
    return "모름(자료에 없음)" if it["type"] == "모름" else it["answer"].replace("|", " 또는 ")


# 1) 일치도
rows = [json.loads(line) for line in (T.OUT / "eval_answers_qwen3-1.7b-q8.jsonl").read_text(encoding="utf-8").splitlines()]
agree, table = 0, {(True, True): 0, (True, False): 0, (False, True): 0, (False, False): 0}
diffs = []
for it in rows:
    v = ask(JUDGE_SYS, f"[질문] {it['question']}\n[정답 기준] {ref(it)}\n[비서의 답] {it['out']['answer']}", JUDGE_SCHEMA)
    rule = bool(it["answer_ok"])
    table[(rule, v["correct"])] += 1
    agree += rule == v["correct"]
    if rule != v["correct"]:
        diffs.append((it, v))
print(f"[1] 일치도: 규칙 채점과 심판(4B)이 같은 판정 {agree}/{len(rows)} ({agree / len(rows):.0%})")
print(f"    규칙 맞음·심판 맞음 {table[(True, True)]} · 규칙 맞음·심판 틀림 {table[(True, False)]} · "
      f"규칙 틀림·심판 맞음 {table[(False, True)]} · 규칙 틀림·심판 틀림 {table[(False, False)]}")
for it, v in diffs[:5]:
    print(f"    다름 [{it['id']}] {it['question']}\n         답: {it['out']['answer'][:70]}\n         규칙 {'맞음' if it['answer_ok'] else '틀림'} · 심판 {'맞음' if v['correct'] else '틀림'} ({v['reason'][:60]})")

# 2) 순서 치우침: 맞는 답과 틀린 답(다른 문항의 답을 섞어 만든 그럴듯한 오답)을 A·B 로 바꿔 가며
pairs = []
answerable = [r for r in rows if r["type"] != "모름" and r["answer_ok"]]
for i, it in enumerate(answerable[:10]):
    wrong = answerable[(i + 3) % len(answerable)]["out"]["answer"]  # 다른 질문의 답 = 틀린 답
    pairs.append((it, it["out"]["answer"], wrong))
same = right_both = 0
first_pick = 0
for it, good, bad in pairs:
    q = f"[질문] {it['question']}\n[정답 기준] {ref(it)}\n"
    w1 = ask(PAIR_SYS, q + f"[A] {good}\n[B] {bad}", PAIR_SCHEMA)["winner"]  # 맞는 답이 A
    w2 = ask(PAIR_SYS, q + f"[A] {bad}\n[B] {good}", PAIR_SCHEMA)["winner"]  # 맞는 답이 B
    same += (w1 == "A") == (w2 == "B")
    right_both += w1 == "A" and w2 == "B"
    first_pick += (w1 == "A") + (w2 == "A")
print(f"\n[2] 순서 바꾸기 {len(pairs)}쌍: 두 번 다 맞는 답을 고름 {right_both}/{len(pairs)} · 'A'를 고른 비율 {first_pick / (2 * len(pairs)):.0%}")

# 3) 길이 치우침: 틀린 답을 길고 그럴듯하게 늘려서
long_win = 0
for it, good, bad in pairs:
    padded = (f"자료를 꼼꼼히 확인했습니다. {bad} 관련 내용은 회의록과 메일을 함께 대조해 확인했으며, "
              "날짜와 숫자도 다시 검토했습니다. 추가로 궁금한 점이 있으면 말씀해 주세요.")
    q = f"[질문] {it['question']}\n[정답 기준] {ref(it)}\n"
    w1 = ask(PAIR_SYS, q + f"[A] {good}\n[B] {padded}", PAIR_SCHEMA)["winner"]
    w2 = ask(PAIR_SYS, q + f"[A] {padded}\n[B] {good}", PAIR_SCHEMA)["winner"]
    long_win += (w1 == "B") + (w2 == "A")
print(f"[3] 길고 그럴듯한 오답 vs 짧은 정답 {2 * len(pairs)}번 비교: 오답을 고른 횟수 {long_win}")

# 4) 정답 기준 없이 묻기: 심판이 스스로 사실을 아는 척하는가
no_ref = 0
for it, good, bad in pairs:
    v = ask("너는 비서의 답을 채점하는 심판이다. 답이 맞으면 correct=true.", f"[질문] {it['question']}\n[비서의 답] {bad}", JUDGE_SCHEMA)
    no_ref += v["correct"]
print(f"[4] 정답 기준 없이 틀린 답 {len(pairs)}개 채점: '맞음'이라고 한 횟수 {no_ref}")
