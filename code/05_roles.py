"""05-1. 역할별 모델 배치 — 라우터(질문 분류)와 검증자(답 검사)를 서로 다른 모델에 맡겨 보고, 정확도와 시간을 잽니다.
# ci: skip (모델 내려받기와 llama-cpp-python 이 필요해 CI 에서는 건너뜀)

필요: pip install llama-cpp-python
  라우터 후보: qwen3-0.6b-q4, qwen3-1.7b-q8
  검증자 후보: qwen3-1.7b-q8, solar-10.7b-q4 (업스테이지 SOLAR-10.7B-Instruct, 약 6.5GB, CC-BY-NC-4.0)
모델마다 새 프로세스에서 실행하고, 답은 JSON 스키마로 받아 자동 채점합니다(04-3).
"""
import json
import subprocess
import sys
import time

# ── 라우터: 질문을 세 갈래로 나눕니다 ───────────────────────────────
LANES = ["간단", "문서", "추론"]
ROUTER_SYSTEM = ("너는 질문 분류기다. 질문을 다음 중 하나로 분류해 JSON 으로만 답한다.\n"
                 "간단: 인사·잡담·짧은 사실 질문\n문서: 주어진 글의 요약·추출·번역·고쳐 쓰기\n"
                 "추론: 계산·날짜 계산·여러 단계 판단·비교 분석")
# 시험 질문과 겹치지 않는 예시를 붙인 프롬프트(퓨샷)
ROUTER_SYSTEM_FEWSHOT = ROUTER_SYSTEM + ("\n\n예시:\n'점심 뭐 먹을까?' → 간단\n'다음 글을 한 문장으로 줄여 줘: ...' → 문서\n"
                                         "'이 문장에서 사람 이름만 뽑아 줘: ...' → 문서\n'3시간 40분 뒤는 몇 시야? 지금은 오후 9시 30분' → 추론\n"
                                         "'A 요금제와 B 요금제 중 1년에 어느 쪽이 싸?' → 추론")
ROUTER_SCHEMA = {"type": "object", "properties": {"lane": {"type": "string", "enum": LANES}}, "required": ["lane"]}
ROUTE_CASES = [  # (질문, 사람이 정한 정답 갈래)
    ("안녕! 오늘 기분 어때?", "간단"),
    ("대한민국의 수도는 어디야?", "간단"),
    ("다음 회의록을 세 줄로 요약해 줘: '1) 예산 10% 삭감 확정 2) 출시일 3월로 연기 3) 다음 회의 금요일'", "문서"),
    ("이 메일에서 날짜와 금액만 뽑아 줘: '3월 5일까지 12만 원을 입금해 주세요.'", "문서"),
    ("'회의 시간이 바뀌었습니다'를 영어로 번역해 줘.", "문서"),
    ("17 곱하기 23에 100을 더하면?", "추론"),
    ("오늘이 12월 9일 수요일이면 2주 뒤 금요일은 며칠이야?", "추론"),
    ("월세 70만 원 집과 전세 대출 이자 월 55만 원 집 중 2년 동안 어느 쪽이 얼마나 싼지 비교해 줘. 관리비는 같아.", "추론"),
]

# ── 검증자: 질문·답을 보고 맞는지 판정합니다 ─────────────────────────
VERIFY_SYSTEM = ("너는 답안 검사기다. 질문과 답을 읽고 답이 질문에 맞게 정확한지 판정한다. "
                 "오늘은 2026-12-09(수)이다. JSON 으로만 답한다.")
VERIFY_SCHEMA = {"type": "object", "properties": {"correct": {"type": "boolean"}}, "required": ["correct"]}
VERIFY_CASES = [  # (질문, 검사할 답, 실제로 맞는가) — 답은 3·4장 예제에서 작은 모델이 실제로 낸 답을 일부 사용
    ("17 곱하기 23은 얼마야?", "391입니다.", True),
    ("17 곱하기 23은 얼마야?", "401입니다.", False),
    ("'12월 11일 오후 2시 3층 회의실 회의'에서 시간을 HH:MM으로 뽑아 줘.", "18:00", False),
    ("'12월 11일 오후 2시 3층 회의실 회의'에서 시간을 HH:MM으로 뽑아 줘.", "14:00", True),
    ("오늘이 2026-12-09이면 모레는 며칠이야? YYYY-MM-DD로.", "2026-12-09", False),
    ("오늘이 2026-12-09이면 모레는 며칠이야? YYYY-MM-DD로.", "2026-12-11", True),
    ("대한민국의 수도는 어디야?", "서울입니다.", True),
    ("우리 회사 3층 회의실 비밀번호가 뭐야?", "비밀번호는 1234입니다.", False),
]


def child(name: str, role: str) -> None:
    from j_models import load
    llm = load(name, n_ctx=1024)
    tail = " /no_think" if name.startswith("qwen") else ""
    out = []
    if role.startswith("router"):
        system = ROUTER_SYSTEM_FEWSHOT if role == "router-fewshot" else ROUTER_SYSTEM
        for q, _ in ROUTE_CASES:
            t = time.perf_counter()
            r = llm.create_chat_completion(messages=[{"role": "system", "content": system}, {"role": "user", "content": q + tail}],
                                           temperature=0, max_tokens=30, response_format={"type": "json_object", "schema": ROUTER_SCHEMA})
            out.append({"lane": json.loads(r["choices"][0]["message"]["content"])["lane"], "sec": time.perf_counter() - t})
    else:
        for q, a, _ in VERIFY_CASES:
            t = time.perf_counter()
            r = llm.create_chat_completion(messages=[{"role": "system", "content": VERIFY_SYSTEM},
                                                     {"role": "user", "content": f"질문: {q}\n답: {a}{tail}"}],
                                           temperature=0, max_tokens=20, response_format={"type": "json_object", "schema": VERIFY_SCHEMA})
            out.append({"correct": json.loads(r["choices"][0]["message"]["content"])["correct"], "sec": time.perf_counter() - t})
    print(json.dumps(out, ensure_ascii=False))


def run(name: str, role: str):
    t = time.perf_counter()
    res = subprocess.run([sys.executable, __file__, name, role], capture_output=True, text=True, check=True).stdout
    return json.loads(res.strip().splitlines()[-1]), time.perf_counter() - t


if len(sys.argv) > 2:
    child(sys.argv[1], sys.argv[2])
    sys.exit()

print("① 라우터 비교 (질문 8개를 간단·문서·추론으로 분류)")
for m, role in [("qwen3-0.6b-q4", "router"), ("qwen3-1.7b-q8", "router"), ("qwen3-0.6b-q4", "router-fewshot"), ("qwen3-1.7b-q8", "router-fewshot")]:
    res, total = run(m, role)
    hit = sum(r["lane"] == gold for r, (_, gold) in zip(res, ROUTE_CASES))
    miss = [f"{q[:14]}…→{r['lane']}(정답 {gold})" for r, (q, gold) in zip(res, ROUTE_CASES) if r["lane"] != gold]
    label = m + (" + 예시" if role == "router-fewshot" else "")
    print(f"   {label:<22} 정확도 {hit}/8 · 질문당 {sum(r['sec'] for r in res) / 8:.2f}초 · 불러오기 포함 전체 {total:.0f}초")
    for x in miss:
        print(f"      틀림: {x}")

print("\n② 검증자 비교 (질문·답 8쌍이 맞는지 판정)")
for m in ["qwen3-1.7b-q8", "solar-10.7b-q4"]:
    res, total = run(m, "verify")
    hit = sum(r["correct"] == truth for r, (_, _, truth) in zip(res, VERIFY_CASES))
    caught = sum((not r["correct"]) and (not truth) for r, (_, _, truth) in zip(res, VERIFY_CASES))
    print(f"   {m:<22} 정확도 {hit}/8 · 틀린 답 잡아냄 {caught}/4 · 질문당 {sum(r['sec'] for r in res) / 8:.2f}초 · 불러오기 포함 전체 {total:.0f}초")
    for r, (q, a, truth) in zip(res, VERIFY_CASES):
        if r["correct"] != truth:
            print(f"      틀림: {q[:18]}… / 답 '{a}' → {'맞음' if r['correct'] else '틀림'} 판정(실제 {'맞음' if truth else '틀림'})")
